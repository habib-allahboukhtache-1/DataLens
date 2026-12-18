"""SQLite persistence for the owner account and login sessions."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from app.core.database import connect as connect_database
from app.models.auth import SessionRecord, UserRecord

_SCHEMA = """
CREATE TABLE IF NOT EXISTS auth_users (
    id            TEXT PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'member'
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    token_hash   TEXT PRIMARY KEY,
    user_id      TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    expires_at   TEXT NOT NULL,
    last_used_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_auth_sessions_user ON auth_sessions (user_id);
CREATE INDEX IF NOT EXISTS idx_auth_sessions_expiry ON auth_sessions (expires_at);
"""


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _to_user(row: sqlite3.Row) -> UserRecord:
    return UserRecord(
        id=row["id"],
        username=row["username"],
        password_hash=row["password_hash"],
        created_at=_parse(row["created_at"]),
        role=row["role"],
    )


def _to_session(row: sqlite3.Row) -> SessionRecord:
    return SessionRecord(
        token_hash=row["token_hash"],
        user_id=row["user_id"],
        created_at=_parse(row["created_at"]),
        expires_at=_parse(row["expires_at"]),
        last_used_at=_parse(row["last_used_at"]),
    )


class AuthRepository:
    def __init__(self, db_path: Path) -> None:
        self._db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        return connect_database(self._db_path)

    def init(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            self._migrate(conn)

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """Add the role column to databases created before multi-user support."""
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(auth_users)")}
        if "role" not in existing:
            conn.execute(
                "ALTER TABLE auth_users ADD COLUMN role TEXT NOT NULL DEFAULT 'member'"
            )
            conn.execute(
                "UPDATE auth_users SET role = 'admin' WHERE id = "
                "(SELECT id FROM auth_users ORDER BY created_at ASC LIMIT 1)"
            )

    # ------------------------------------------------------------------ users
    def user_count(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM auth_users").fetchone()
        return int(row[0])

    def get_user_by_username(self, username: str) -> UserRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM auth_users WHERE username = ?", (username,)
            ).fetchone()
        return _to_user(row) if row else None

    def get_user(self, user_id: str) -> UserRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM auth_users WHERE id = ?", (user_id,)).fetchone()
        return _to_user(row) if row else None

    def create_first_user(self, user: UserRecord) -> bool:
        """Atomically create the admin account only when none exists yet."""
        now = user.created_at or datetime.now(UTC)
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO auth_users (id, username, password_hash, created_at, role) "
                "SELECT ?, ?, ?, ?, 'admin' WHERE NOT EXISTS (SELECT 1 FROM auth_users)",
                (user.id, user.username, user.password_hash, _iso(now)),
            )
        return cursor.rowcount > 0

    def create_user(self, user: UserRecord) -> bool:
        """Create a regular account; False when the username is taken."""
        now = user.created_at or datetime.now(UTC)
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO auth_users (id, username, password_hash, created_at, role) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (user.id, user.username, user.password_hash, _iso(now), user.role),
                )
        except sqlite3.IntegrityError:
            return False
        return True

    def list_users(self) -> list[UserRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM auth_users ORDER BY created_at ASC").fetchall()
        return [_to_user(row) for row in rows]

    def update_password_hash(self, user_id: str, password_hash: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE auth_users SET password_hash = ? WHERE id = ?",
                (password_hash, user_id),
            )

    # --------------------------------------------------------------- sessions
    def create_session(self, session: SessionRecord) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO auth_sessions (token_hash, user_id, created_at, expires_at, "
                "last_used_at) VALUES (?, ?, ?, ?, ?)",
                (
                    session.token_hash,
                    session.user_id,
                    _iso(session.created_at),
                    _iso(session.expires_at),
                    _iso(session.last_used_at),
                ),
            )

    def get_session(self, token_hash: str) -> SessionRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM auth_sessions WHERE token_hash = ?", (token_hash,)
            ).fetchone()
        return _to_session(row) if row else None

    def touch_session(
        self, token_hash: str, *, expires_at: datetime, last_used_at: datetime
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE auth_sessions SET expires_at = ?, last_used_at = ? WHERE token_hash = ?",
                (_iso(expires_at), _iso(last_used_at), token_hash),
            )

    def delete_session(self, token_hash: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM auth_sessions WHERE token_hash = ?", (token_hash,))

    def delete_user_sessions(self, user_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM auth_sessions WHERE user_id = ?", (user_id,))

    def delete_expired_sessions(self, now: datetime) -> int:
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM auth_sessions WHERE expires_at <= ?", (_iso(now),)
            )
        return cursor.rowcount
