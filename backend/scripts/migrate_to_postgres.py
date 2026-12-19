"""Migrate the SQLite database to PostgreSQL (stop the application first).

Usage (from backend/):
    .\\.venv\\Scripts\\python.exe scripts\\migrate_to_postgres.py `
        --target-url "postgresql://user:password@host:5432/datalens"
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings
from app.services.migration_service import (
    MigrationError,
    migrate_sqlite_to_postgres,
)


def main() -> int:
    settings = Settings()
    parser = argparse.ArgumentParser(description="Copy the SQLite database into PostgreSQL.")
    parser.add_argument(
        "--target-url",
        default=settings.database_url,
        help="PostgreSQL URL (defaults to DATABASE_URL).",
    )
    parser.add_argument(
        "--database-path",
        type=Path,
        default=settings.database_path,
        help="Source SQLite file (defaults to DATABASE_PATH).",
    )
    args = parser.parse_args()
    if not args.target_url:
        print("A PostgreSQL target is required (--target-url or DATABASE_URL).", file=sys.stderr)
        return 1
    try:
        counts = migrate_sqlite_to_postgres(args.database_path, args.target_url)
    except MigrationError as exc:
        print(f"Migration failed: {exc}", file=sys.stderr)
        return 1
    total = sum(counts.values())
    print(f"Migrated {total} rows across {len(counts)} tables:")
    for table, count in counts.items():
        print(f"  {table}: {count}")
    print("Now set DATABASE_URL in the deployment and restart the application.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
