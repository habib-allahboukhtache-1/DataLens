"""Create a DataWorkbench backup archive (database + datasets + artifacts).

Usage (from backend/):
    .\\.venv\\Scripts\\python.exe scripts\\backup.py --output C:\\backups
    .\\.venv\\Scripts\\python.exe scripts\\backup.py --output C:\\backups --exclude-secrets
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings
from app.services.backup_service import BackupError, BackupService


def main() -> int:
    parser = argparse.ArgumentParser(description="Back up DataWorkbench state.")
    parser.add_argument(
        "--output", type=Path, default=Path("backups"), help="Directory for the archive."
    )
    parser.add_argument(
        "--exclude-secrets",
        action="store_true",
        help="Do not include the assistant API key file.",
    )
    args = parser.parse_args()
    try:
        archive = BackupService(Settings()).create(
            args.output, include_secrets=not args.exclude_secrets
        )
    except BackupError as exc:
        print(f"Backup failed: {exc}", file=sys.stderr)
        return 1
    print(f"Backup written: {archive}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
