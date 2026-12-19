"""Copy an existing SQLite database into PostgreSQL.

This is the data-preserving upgrade path for moving a deployment from the
default SQLite file to a managed PostgreSQL database (e.g. Render Postgres or
Supabase):

1. stop the application,
2. run ``scripts/migrate_to_postgres.py --target-url postgresql://...``,
3. set ``DATABASE_URL`` in the deployment and restart.

The dataset/artifact files are not in the database and are not touched - the
deployment must keep pointing at the same DATASETS_DIR / ML_ARTIFACTS_DIR. The
source SQLite file is only read, never modified.
"""

import logging
from pathlib import Path

from app.core.database import connect, is_postgres_target

logger = logging.getLogger("datalens.migration")


class MigrationError(RuntimeError):
    """A migration problem with a user-facing message."""


def _table_names(connection) -> list[str]:
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [str(row[0]) for row in rows]


def _column_names(connection, table: str) -> list[str]:
    return [str(row["name"]) for row in connection.execute(f"PRAGMA table_info({table})")]


def ensure_postgres_schema(target_url: str) -> None:
    """Create every application table in the target database."""
    from app.repositories.assistant_repository import AssistantRepository
    from app.repositories.auth_repository import AuthRepository
    from app.repositories.compute_repository import ComputeRepository
    from app.repositories.dataset_repository import DatasetRepository
    from app.repositories.ml_repository import MLRepository

    for repository_class in (
        DatasetRepository,
        MLRepository,
        ComputeRepository,
        AssistantRepository,
        AuthRepository,
    ):
        repository_class(target_url).init()


def migrate_sqlite_to_postgres(source_path: Path | str, target_url: str) -> dict[str, int]:
    """Copy every table row from SQLite into an empty PostgreSQL database.

    Returns a per-table row count. Raises ``MigrationError`` if the source is
    missing or a target table already contains rows (refuses to merge).
    """
    source_path = Path(source_path)
    if not source_path.is_file():
        raise MigrationError(f"SQLite database not found: {source_path}")
    if not is_postgres_target(target_url):
        raise MigrationError("The target must be a postgresql:// URL.")

    ensure_postgres_schema(target_url)
    counts: dict[str, int] = {}
    source = connect(source_path)
    try:
        target = connect(target_url)
    except Exception as exc:
        source.close()
        raise MigrationError(f"Could not connect to PostgreSQL: {exc}") from exc

    try:
        with target:
            for table in _table_names(source):
                target_columns = set(_column_names(target, table))
                columns = [column for column in _column_names(source, table) if column in target_columns]
                if not columns:
                    continue
                existing = target.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
                if existing is not None and int(existing[0]) > 0:
                    raise MigrationError(
                        f"Target table '{table}' is not empty. Point the migration at a "
                        "fresh database (or drop its tables first)."
                    )
                rows = source.execute(
                    f"SELECT {', '.join(columns)} FROM {table}"
                ).fetchall()
                placeholders = ", ".join("?" for _ in columns)
                insert = (
                    f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
                )
                for row in rows:
                    target.execute(insert, tuple(row))
                counts[table] = len(rows)
                logger.info("Migrated %s rows from table %s", len(rows), table)
    finally:
        source.close()
    return counts
