"""Password hashing and policy for the owner account.

Passwords are hashed with Argon2id (argon2-cffi, a maintained library with
sane defaults). Plaintext passwords are never stored or logged.
"""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 200


def validate_password_strength(password: str, username: str | None = None) -> None:
    """Raise ``ValueError`` with a user-facing message for weak passwords."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at most {MAX_PASSWORD_LENGTH} characters long.")
    if password.strip() != password:
        raise ValueError("Password cannot start or end with whitespace.")
    if username and password.lower() == username.lower():
        raise ValueError("Password cannot be the same as the username.")
    if len(set(password)) < 4:
        raise ValueError("Password is too repetitive; use more distinct characters.")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Constant-time Argon2 verification; malformed hashes count as a mismatch."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True
