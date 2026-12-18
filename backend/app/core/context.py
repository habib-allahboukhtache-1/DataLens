"""Per-request context (currently the authenticated user).

Repositories use ``current_owner_id()`` to scope queries to the signed-in
user without threading an owner argument through every service call. The auth
middleware sets it for each request; background workers run without it and thus
get system (unscoped) access to records they were already authorized for.
"""

from contextvars import ContextVar, Token

from app.models.auth import UserRecord

_current_user: ContextVar[UserRecord | None] = ContextVar("current_user", default=None)


def set_current_user(user: UserRecord | None) -> Token:
    return _current_user.set(user)


def reset_current_user(token: Token) -> None:
    _current_user.reset(token)


def get_current_user() -> UserRecord | None:
    return _current_user.get()


def current_owner_id() -> str | None:
    """The signed-in user's id, or None for system/background context."""
    user = _current_user.get()
    return user.id if user is not None else None


def current_user_is_admin() -> bool:
    user = _current_user.get()
    return user is not None and user.is_admin


def owner_scope(column: str = "owner_id") -> tuple[str, list[str]]:
    """SQL fragment + params that scope a query to the signed-in user.

    System context (background workers, auth disabled) gets no filter. A
    signed-in user sees their own rows; the admin also sees legacy rows with a
    NULL owner (data created before multi-user support). Nobody sees another
    user's rows.
    """
    user = _current_user.get()
    if user is None:
        return "", []
    if user.is_admin:
        return f" AND ({column} = ? OR {column} IS NULL)", [user.id]
    return f" AND {column} = ?", [user.id]
