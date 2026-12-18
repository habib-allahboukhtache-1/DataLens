"""Restore a DataWorkbench backup archive.

Stop the application first. The archive is verified (sha256 manifest) before
anything is written.

Usage (from backend/):
    .\\.venv\\Scripts\\python.exe scripts\\restore.py C:\\backups\\dataworkbench-backup-....zip --target C:\\restored
    .\\.venv\\Scripts\\python.exe scripts\\restore.py archive.zip --target C:\\restored --force
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings
from app.services.backup_service import BackupError, BackupService


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore a DataWorkbench backup.")
    parser.add_argument("archive", type=Path, help="Backup .zip produced by backup.py.")
    parser.add_argument(
        "--target",
        type=Path,
        required=True,
        help="Directory that receives workbench.db, datasets/, ml_artifacts/ and secrets.",
    )
    parser.add_argument(
        "--force", action="store_true", help="Overwrite an existing database in the target."
    )
    args = parser.parse_args()
    try:
        manifest = BackupService(Settings()).restore(
            args.archive, args.target, force=args.force
        )
    except BackupError as exc:
        print(f"Restore failed: {exc}", file=sys.stderr)
        return 1
    print(
        f"Restored {len(manifest.files)} file(s) from {args.archive.name} into {args.target}"
    )
    print(
        "Point the deployment at this directory (DATABASE_PATH/DATASETS_DIR/"
        "ML_ARTIFACTS_DIR/ASSISTANT_SECRETS_PATH) and restart the application."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
