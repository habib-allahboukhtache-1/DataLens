"""Single-user owner authentication: account setup, login, sessions.

Design
------
* One owner account stored in SQLite; the password is an Argon2id hash.
* Sessions are server-side rows keyed by the SHA-256 hash of a random cookie
  token, so the database never contains a usable token.
* Cookies are HttpOnly, SameSite=Lax and Secure outside debug mode.
* Failed logins are rate limited per client + username in-process.
* ``AUTH_REQUIRED=false`` is an explicit local-development switch; the default
  is True so production cannot accidentally start unauthenticated.
"""

import hashlib
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.core.errors import ApiError
from app.engines.auth import (
    AttemptLimiter,
    hash_password,
    needs_rehash,
    validate_password_strength,
    verify_password,
)
from app.models.auth import SessionRecord, UserRecord
from app.repositories.auth_repository import AuthRepository
from app.schemas.auth import AuthStatusOut, CredentialsIn, SetupIn

logger = logging.getLogger("datalens.auth")

SESSION_TOKEN_BYTES = 32
TOUCH_INTERVAL = timedelta(minutes=5)
USERNAME_PATTERN = r"^[A-Za-z0-9_.\-]{3,64}$"

# Verified against when the username does not exist, so failures take the same
# time whether or not the account exists (reduces user enumeration).
_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


def _validate_username(username: str) -> str:
    import re

    cleaned = username.strip()
    if not re.match(USERNAME_PATTERN, cleaned):
        raise ApiError(
            422,
            "invalid_username",
            "Username must be 3-64 characters: letters, digits, dot, dash or underscore.",
        )
    return cleaned


class AuthService:
    def __init__(
        self,
        settings: Settings,
        repository: AuthRepository,
        limiter: AttemptLimiter | None = None,
    ) -> None:
        self._settings = settings
        self._repo = repository
        self._limiter = limiter or AttemptLimiter(
            settings.auth_max_login_attempts, settings.auth_login_window_seconds
        )

    # ------------------------------------------------------------------ config
    @property
    def cookie_secure(self) -> bool:
        if self._settings.auth_cookie_secure is not None:
            return self._settings.auth_cookie_secure
        return not self._settings.debug

    @property
    def session_ttl(self) -> timedelta:
        return timedelta(hours=self._settings.auth_session_ttl_hours)

    @property
    def session_ttl_seconds(self) -> int:
        return int(self.session_ttl.total_seconds())

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    # ------------------------------------------------------------------ status
    def status(self, token: str | None) -> AuthStatusOut:
        user = self.user_for_token(token)
        return AuthStatusOut(
            auth_required=self._settings.auth_required,
            owner_exists=self._repo.user_count() > 0,
            authenticated=user is not None,
            username=user.username if user is not None else None,
            role=user.role if user is not None else None,
            registration_allowed=self._settings.allow_registration,
        )

    # ---------------------------------------------------------------- sessions
    def _create_session(self, user_id: str) -> str:
        token = secrets.token_urlsafe(SESSION_TOKEN_BYTES)
        now = datetime.now(UTC)
        self._repo.create_session(
            SessionRecord(
                token_hash=self._hash_token(token),
                user_id=user_id,
                created_at=now,
                expires_at=now + self.session_ttl,
                last_used_at=now,
            )
        )
        return token

    def user_for_token(self, token: str | None) -> UserRecord | None:
        if not token:
            return None
        token_hash = self._hash_token(token)
        session = self._repo.get_session(token_hash)
        if session is None:
            return None
        now = datetime.now(UTC)
        if session.expires_at is not None and session.expires_at <= now:
            self._repo.delete_session(token_hash)
            return None
        user = self._repo.get_user(session.user_id)
        if user is None:
            self._repo.delete_session(token_hash)
            return None
        if session.last_used_at is None or now - session.last_used_at > TOUCH_INTERVAL:
            self._repo.touch_session(
                token_hash, expires_at=now + self.session_ttl, last_used_at=now
            )
        return user

    def logout(self, token: str | None) -> None:
        if token:
            self._repo.delete_session(self._hash_token(token))

    # ------------------------------------------------------------------- setup
    def setup_owner(self, payload: SetupIn) -> tuple[AuthStatusOut, str]:
        if self._repo.user_count() > 0:
            raise ApiError(
                409, "owner_exists", "The owner account already exists; sign in instead."
            )
        username = _validate_username(payload.username)
        try:
            validate_password_strength(payload.password, username)
        except ValueError as exc:
            raise ApiError(422, "weak_password", str(exc)) from exc
        user = UserRecord(
            id=str(uuid.uuid4()),
            username=username,
            password_hash=hash_password(payload.password),
            created_at=datetime.now(UTC),
        )
        if not self._repo.create_first_user(user):
            raise ApiError(
                409, "owner_exists", "The owner account already exists; sign in instead."
            )
        logger.info("Owner account %s created", username)
        token = self._create_session(user.id)
        return self.status(token), token

    # -------------------------------------------------------------- registration
    def register(self, payload: SetupIn, client_key: str) -> tuple[AuthStatusOut, str]:
        """Create a regular member account (when registration is allowed)."""
        if not self._settings.allow_registration:
            raise ApiError(
                403, "registration_disabled", "New accounts are disabled on this deployment."
            )
        if self._repo.user_count() == 0:
            raise ApiError(
                409,
                "owner_required",
                "Create the first (admin) account before registering members.",
            )
        limiter_key = f"register:{client_key}"
        retry_after = self._limiter.retry_after(limiter_key)
        if retry_after is not None:
            raise ApiError(
                429,
                "registration_rate_limited",
                f"Too many accounts created recently. Try again in {int(retry_after) + 1} seconds.",
            )
        username = _validate_username(payload.username)
        try:
            validate_password_strength(payload.password, username)
        except ValueError as exc:
            raise ApiError(422, "weak_password", str(exc)) from exc
        user = UserRecord(
            id=str(uuid.uuid4()),
            username=username,
            password_hash=hash_password(payload.password),
            created_at=datetime.now(UTC),
            role="member",
        )
        if not self._repo.create_user(user):
            raise ApiError(409, "username_taken", "That username is already in use.")
        self._limiter.record_failure(limiter_key)
        logger.info("Member account %s registered", username)
        token = self._create_session(user.id)
        return self.status(token), token

    # ------------------------------------------------------------------- login
    def login(
        self, payload: CredentialsIn, client_key: str
    ) -> tuple[AuthStatusOut, str]:
        limiter_key = f"{client_key}:{payload.username.strip().lower()}"
        retry_after = self._limiter.retry_after(limiter_key)
        if retry_after is not None:
            raise ApiError(
                429,
                "login_rate_limited",
                f"Too many failed attempts. Try again in {int(retry_after) + 1} seconds.",
            )
        user = self._repo.get_user_by_username(payload.username.strip())
        if user is None:
            verify_password(_DUMMY_HASH, payload.password)
            self._limiter.record_failure(limiter_key)
            raise ApiError(401, "invalid_credentials", "Incorrect username or password.")
        if not verify_password(user.password_hash, payload.password):
            self._limiter.record_failure(limiter_key)
            raise ApiError(401, "invalid_credentials", "Incorrect username or password.")
        self._limiter.reset(limiter_key)
        if needs_rehash(user.password_hash):
            self._repo.update_password_hash(user.id, hash_password(payload.password))
        token = self._create_session(user.id)
        return self.status(token), token

    # -------------------------------------------------------- password change
    def change_password(
        self, user: UserRecord, current_password: str, new_password: str
    ) -> tuple[AuthStatusOut, str]:
        if not verify_password(user.password_hash, current_password):
            raise ApiError(401, "invalid_credentials", "The current password is incorrect.")
        try:
            validate_password_strength(new_password, user.username)
        except ValueError as exc:
            raise ApiError(422, "weak_password", str(exc)) from exc
        self._repo.update_password_hash(user.id, hash_password(new_password))
        # Invalidate every session, then start a fresh one for this browser.
        self._repo.delete_user_sessions(user.id)
        token = self._create_session(user.id)
        logger.info("Password changed for owner %s", user.username)
        return self.status(token), token
