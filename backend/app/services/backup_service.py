"""Backup and restore of the application's persistent state.

A backup archive is a ZIP containing:

```
manifest.json            format version, timestamp, per-file sha256 + size
workbench.db             consistent SQLite snapshot (VACUUM INTO)
datasets/<uuid>.csv      uploaded and generated datasets
ml_artifacts/...         trained model pipelines and prediction artifacts
assistant_secrets.json   optional (sensitive) provider API key store
```

Caches and temporary files are excluded. Restores are verified against the
manifest checksums and extracted to a staging directory first, so a corrupted
archive never partially overwrites existing data.
"""

import hashlib
import json
import logging
import shutil
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import Settings
from app.core.database import is_postgres_target

logger = logging.getLogger("datalens.backup")

FORMAT_VERSION = 1
MANIFEST_NAME = "manifest.json"
DATABASE_ENTRY = "workbench.db"
DATASETS_ENTRY = "datasets"
ARTIFACTS_ENTRY = "ml_artifacts"
SECRETS_ENTRY = "assistant_secrets.json"


class BackupError(RuntimeError):
    """A backup/restore problem with a user-facing message."""


@dataclass
class BackupManifest:
    created_at: str
    format_version: int = FORMAT_VERSION
    include_secrets: bool = False
    files: list[dict] = field(default_factory=list)

    @property
    def total_bytes(self) -> int:
        return sum(int(entry.get("size", 0)) for entry in self.files)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class BackupService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    # ------------------------------------------------------------------ backup
    def create(self, output_dir: Path, include_secrets: bool = True) -> Path:
        """Write a timestamped backup archive and return its path."""
        if is_postgres_target(self._settings.database_target):
            raise BackupError(
                "PostgreSQL backups are handled by the database provider: use pg_dump or "
                "the provider's snapshot/backup feature (see docs/deployment.md). The "
                "SQLite archive tool only applies to file databases."
            )
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        archive_path = output_dir / f"datalens-backup-{stamp}.zip"
        manifest = BackupManifest(
            created_at=datetime.now(UTC).isoformat(), include_secrets=include_secrets
        )

        with tempfile.TemporaryDirectory(prefix="dw-backup-") as temp_dir:
            staging = Path(temp_dir)
            database_copy = staging / DATABASE_ENTRY
            if not self._settings.database_path.is_file():
                raise BackupError("The database file does not exist; nothing to back up.")
            try:
                with sqlite3.connect(self._settings.database_path) as source:
                    source.execute("VACUUM INTO ?", (str(database_copy),))
            except sqlite3.Error as exc:
                raise BackupError(f"The database could not be snapshotted: {exc}") from exc

            entries: list[tuple[Path, str]] = [(database_copy, DATABASE_ENTRY)]
            datasets_dir = Path(self._settings.datasets_dir)
            if datasets_dir.is_dir():
                for file in sorted(datasets_dir.rglob("*")):
                    if file.is_file():
                        entries.append(
                            (file, f"{DATASETS_ENTRY}/{file.relative_to(datasets_dir).as_posix()}")
                        )
            artifacts_dir = Path(self._settings.ml_artifacts_dir)
            if artifacts_dir.is_dir():
                for file in sorted(artifacts_dir.rglob("*")):
                    if file.is_file():
                        entries.append(
                            (file, f"{ARTIFACTS_ENTRY}/{file.relative_to(artifacts_dir).as_posix()}")
                        )
            secrets_path = Path(self._settings.assistant_secrets_path)
            if include_secrets and secrets_path.is_file():
                entries.append((secrets_path, SECRETS_ENTRY))

            for source, arcname in entries:
                manifest.files.append(
                    {"path": arcname, "size": source.stat().st_size, "sha256": _sha256(source)}
                )

            with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(
                    MANIFEST_NAME, json.dumps(manifest.__dict__, indent=1)
                )
                for source, arcname in entries:
                    archive.write(source, arcname)

        logger.info("Backup written to %s (%s files)", archive_path, len(manifest.files))
        return archive_path

    # ----------------------------------------------------------------- restore
    def restore(self, archive_path: Path, target_dir: Path, force: bool = False) -> BackupManifest:
        """Verify and restore an archive into ``target_dir``.

        Refuses to overwrite an existing database unless ``force`` is set. The
        application should be stopped while restoring.
        """
        archive_path = Path(archive_path)
        target_dir = Path(target_dir)
        if not archive_path.is_file():
            raise BackupError(f"Backup archive not found: {archive_path}")
        target_dir.mkdir(parents=True, exist_ok=True)
        database_target = target_dir / DATABASE_ENTRY
        if database_target.exists() and not force:
            raise BackupError(
                f"{database_target} already exists. Stop the application and pass "
                "--force to overwrite it."
            )
        with tempfile.TemporaryDirectory(prefix="dw-restore-") as temp_dir:
            staging = Path(temp_dir)
            try:
                with zipfile.ZipFile(archive_path) as archive:
                    manifest = BackupManifest(
                        **json.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
                    )
                    # Path traversal guard for hostile archives.
                    for member in archive.namelist():
                        resolved = (staging / member).resolve()
                        if staging.resolve() not in resolved.parents and resolved != staging.resolve():
                            raise BackupError(f"Archive member escapes the target: {member}")
                    archive.extractall(staging)
            except (zipfile.BadZipFile, KeyError, ValueError) as exc:
                raise BackupError(f"Not a valid DataLens backup: {exc}") from exc

            for entry in manifest.files:
                path = staging / entry["path"]
                if not path.is_file():
                    raise BackupError(f"Archive is missing {entry['path']}.")
                if _sha256(path) != entry["sha256"]:
                    raise BackupError(f"Checksum mismatch for {entry['path']}; aborting restore.")

            for name in (DATABASE_ENTRY, DATASETS_ENTRY, ARTIFACTS_ENTRY, SECRETS_ENTRY):
                source = staging / name
                if not source.exists():
                    continue
                destination = target_dir / name
                if destination.is_dir():
                    shutil.rmtree(destination)
                elif destination.exists():
                    destination.unlink()
                if source.is_dir():
                    shutil.copytree(source, destination)
                else:
                    shutil.copy2(source, destination)
        logger.info("Backup %s restored into %s", archive_path.name, target_dir)
        return manifest
