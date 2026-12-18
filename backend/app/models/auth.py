"""Domain models for the single-user owner account and its sessions."""

from dataclasses import dataclass
from datetime import datetime


@dataclass
class UserRecord:
    id: str
    username: str
    password_hash: str
    created_at: datetime | None = None
    # "admin" for the first account, "member" for everyone registered later.
    role: str = "member"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


@dataclass
class SessionRecord:
    """Server-side session; only the SHA-256 hash of the cookie token is stored."""

    token_hash: str
    user_id: str
    created_at: datetime | None = None
    expires_at: datetime | None = None
    last_used_at: datetime | None = None
