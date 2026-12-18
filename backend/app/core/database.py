"""Shared SQLite connection factory.

Every repository uses the same pragmas so concurrent readers/writers behave
consistently: WAL journaling (readers never block the writer), a busy timeout
instead of immediate ``database is locked`` errors, foreign keys and NORMAL
synchronous mode (durable across application crashes, slightly faster than
FULL under WAL).
"""

import sqlite3
from pathlib import Path


def connect(db_path: Path | str, *, timeout: float = 15.0) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=timeout)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    connection.execute("PRAGMA busy_timeout = 15000")
    return connection
