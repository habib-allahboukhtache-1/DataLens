"""Database access: SQLite (default) or PostgreSQL through ``DATABASE_URL``.

Repositories talk to the small SQLite-like interface returned by :func:`connect`
(``execute`` / ``executescript`` / context-manager transactions / dict-like
rows). For PostgreSQL the :class:`PgConnection` adapter translates that subset
onto pg8000, so no repository needs engine-specific code:

- ``?`` placeholders become ``%s`` (literal ``%`` is escaped),
- ``PRAGMA table_info(x)`` maps to ``information_schema.columns`` and other
  ``PRAGMA`` statements become no-ops,
- unique violations raise ``sqlite3.IntegrityError`` so existing error handling
  keeps working.

This is deliberately a compatibility layer, not an ORM. PostgreSQL support is
optional: install the ``postgres`` extra (``pg8000``).
"""

import logging
import re
import sqlite3
from pathlib import Path
from typing import Self
from urllib.parse import urlparse

logger = logging.getLogger("datalens.database")

POSTGRES_SCHEMES = ("postgresql", "postgres")
_PRAGMA_TABLE_INFO = re.compile(
    r"^\s*PRAGMA\s+table_info\(\s*(\w+)\s*\)\s*$", re.IGNORECASE
)


def is_postgres_target(target: Path | str | None) -> bool:
    return isinstance(target, str) and target.split(":", 1)[0].lower() in POSTGRES_SCHEMES


def connect(target: Path | str, *, timeout: float = 15.0):
    """Open a SQLite connection (path) or a PostgreSQL adapter (URL)."""
    if is_postgres_target(target):
        return _connect_postgres(str(target))
    return _connect_sqlite(Path(target), timeout=timeout)


def _connect_sqlite(db_path: Path, *, timeout: float) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, timeout=timeout)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    connection.execute("PRAGMA busy_timeout = 15000")
    return connection


def _connect_postgres(url: str) -> "PgConnection":
    try:
        import pg8000.dbapi as pg8000
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise RuntimeError(
            "PostgreSQL support requires the 'postgres' extra: pip install -e '.[postgres]'"
        ) from exc
    parsed = urlparse(url)
    if not parsed.hostname or not parsed.path:
        raise RuntimeError("DATABASE_URL must look like postgresql://user:pass@host:5432/dbname")
    raw = pg8000.connect(
        user=parsed.username or "postgres",
        password=parsed.password or "",
        host=parsed.hostname,
        port=parsed.port or 5432,
        database=parsed.path.lstrip("/"),
    )
    return PgConnection(raw)


# ---------------------------------------------------------------- PostgreSQL
def _translate(sql: str) -> str:
    statement = sql.strip()
    pragma = _PRAGMA_TABLE_INFO.match(statement)
    if pragma:
        table = pragma.group(1)
        return (
            "SELECT column_name AS name, data_type AS type "
            "FROM information_schema.columns "
            f"WHERE table_name = '{table}' ORDER BY ordinal_position"
        )
    if statement.upper().startswith("PRAGMA"):
        return "SELECT 1"
    # '%' has no meaning in SQLite SQL, but it is a placeholder marker in pg8000.
    translated = statement.replace("%", "%%").replace("?", "%s")
    if re.match(r"^\s*INSERT\s+OR\s+IGNORE", translated, re.IGNORECASE):
        translated = re.sub(
            r"^\s*INSERT\s+OR\s+IGNORE", "INSERT", translated, flags=re.IGNORECASE
        )
        translated += " ON CONFLICT DO NOTHING"
    return translated


def _split_script(script: str) -> list[str]:
    # Our DDL contains no string literals with semicolons.
    return [part for part in (chunk.strip() for chunk in script.split(";")) if part]


class PgRow:
    """sqlite3.Row-like row: index or column-name access plus keys()."""

    __slots__ = ("_keys", "_values")

    def __init__(self, values: tuple, keys: tuple[str, ...]) -> None:
        self._values = values
        self._keys = keys

    def __getitem__(self, key: int | str):
        if isinstance(key, int):
            return self._values[key]
        return self._values[self._keys.index(key)]

    def __iter__(self):
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def keys(self) -> list[str]:
        return list(self._keys)


class PgCursor:
    def __init__(self, cursor) -> None:
        self._cursor = cursor
        description = cursor.description or ()
        self._keys = tuple(column[0] for column in description)

    @property
    def rowcount(self) -> int:
        return self._cursor.rowcount

    def fetchone(self) -> PgRow | None:
        row = self._cursor.fetchone()
        return PgRow(tuple(row), self._keys) if row is not None else None

    def fetchall(self) -> list[PgRow]:
        return [PgRow(tuple(row), self._keys) for row in self._cursor.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


class PgConnection:
    def __init__(self, raw) -> None:
        self._raw = raw

    def execute(self, sql: str, params=()) -> PgCursor:
        cursor = self._raw.cursor()
        try:
            cursor.execute(_translate(str(sql)), tuple(params or ()))
        except Exception as exc:
            # Map unique violations onto the SQLite exception existing code catches.
            if "23505" in str(exc) or "unique" in str(exc).lower():
                raise sqlite3.IntegrityError(str(exc)) from exc
            raise
        return PgCursor(cursor)

    def executescript(self, script: str) -> None:
        for statement in _split_script(script):
            self.execute(statement)

    def commit(self) -> None:
        self._raw.commit()

    def rollback(self) -> None:
        self._raw.rollback()

    def close(self) -> None:
        self._raw.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        try:
            if exc_type is None:
                self.commit()
            else:
                self.rollback()
        finally:
            self.close()
        return False
