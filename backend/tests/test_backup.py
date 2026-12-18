"""Backup and restore: archive contents, verification and safety."""

import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.assistant_secrets import AssistantSecretStore
from app.services.backup_service import (
    ARTIFACTS_ENTRY,
    DATABASE_ENTRY,
    DATASETS_ENTRY,
    SECRETS_ENTRY,
    BackupError,
    BackupService,
)
from tests.ml_helpers import make_classification_frame, make_settings, upload_frame


def backup_settings(root):
    """Settings for this suite: auth off so helpers can upload directly."""
    return make_settings(root, auth_required=False)


def populate(settings, tmp_path):
    """Create a database with a dataset plus artifact and secret files."""
    app = create_app(settings)
    with TestClient(app) as client:
        dataset = upload_frame(client, make_classification_frame())
    artifact_dir = settings.ml_artifacts_dir / "exp-1"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    (artifact_dir / "model.joblib").write_bytes(b"artifact-bytes")
    AssistantSecretStore(settings.assistant_secrets_path).set("user-a", "sk-test-secret")
    return dataset


def restored_settings(target):
    return make_settings(
        target,
        database_path=target / DATABASE_ENTRY,
        datasets_dir=target / DATASETS_ENTRY,
        ml_artifacts_dir=target / ARTIFACTS_ENTRY,
        assistant_secrets_path=target / SECRETS_ENTRY,
        auth_required=False,
    )


def test_backup_and_restore_roundtrip(tmp_path):
    source_root = tmp_path / "source"
    source_root.mkdir()
    settings = backup_settings(source_root)
    dataset = populate(settings, tmp_path)

    archive = BackupService(settings).create(tmp_path / "backups")
    assert archive.is_file()
    with zipfile.ZipFile(archive) as bundle:
        names = set(bundle.namelist())
        manifest = json.loads(bundle.read("manifest.json"))
    assert "workbench.db" in names
    assert any(name.startswith("datasets/") for name in names)
    assert "ml_artifacts/exp-1/model.joblib" in names
    assert "assistant_secrets.json" in names
    assert manifest["format_version"] == 1
    assert all(entry["sha256"] for entry in manifest["files"])

    target = tmp_path / "restored"
    manifest = BackupService(settings).restore(archive, target)
    assert (target / "workbench.db").is_file()
    assert (target / "ml_artifacts" / "exp-1" / "model.joblib").read_bytes() == b"artifact-bytes"
    assert (
        AssistantSecretStore(target / "assistant_secrets.json").get("user-a")
        == "sk-test-secret"
    )

    # The restored database serves the original dataset.
    with TestClient(create_app(restored_settings(target))) as client:
        listed = client.get("/api/v1/datasets").json()
        assert [item["id"] for item in listed] == [dataset["id"]]


def test_backup_can_exclude_secrets(tmp_path):
    settings = backup_settings(tmp_path / "source")
    populate(settings, tmp_path)
    archive = BackupService(settings).create(tmp_path / "backups", include_secrets=False)
    with zipfile.ZipFile(archive) as bundle:
        assert "assistant_secrets.json" not in bundle.namelist()


def test_backup_requires_an_existing_database(tmp_path):
    settings = backup_settings(tmp_path / "empty")
    with pytest.raises(BackupError, match="does not exist"):
        BackupService(settings).create(tmp_path / "backups")


def test_restore_refuses_to_overwrite_without_force(tmp_path):
    settings = backup_settings(tmp_path / "source")
    populate(settings, tmp_path)
    archive = BackupService(settings).create(tmp_path / "backups")

    target = tmp_path / "restored"
    target.mkdir()
    (target / "workbench.db").write_bytes(b"existing")
    service = BackupService(settings)
    with pytest.raises(BackupError, match="already exists"):
        service.restore(archive, target)
    assert (target / "workbench.db").read_bytes() == b"existing"
    service.restore(archive, target, force=True)
    assert (target / "workbench.db").read_bytes() != b"existing"


def test_restore_rejects_corrupted_archives(tmp_path):
    settings = backup_settings(tmp_path / "source")
    populate(settings, tmp_path)
    archive = BackupService(settings).create(tmp_path / "backups")

    corrupted = tmp_path / "corrupted.zip"
    with zipfile.ZipFile(archive) as original, zipfile.ZipFile(corrupted, "w") as broken:
        for name in original.namelist():
            data = original.read(name)
            if name == DATABASE_ENTRY:
                data = data[:-10] + b"corruption"
            broken.writestr(name, data)

    target = tmp_path / "restored"
    with pytest.raises(BackupError, match="Checksum mismatch"):
        BackupService(settings).restore(corrupted, target)
    assert not (target / DATABASE_ENTRY).exists()


def test_restore_rejects_path_traversal(tmp_path):
    settings = backup_settings(tmp_path / "source")
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as bundle:
        bundle.writestr(
            "manifest.json", json.dumps({"created_at": "now", "format_version": 1, "files": []})
        )
        bundle.writestr("../escape.txt", b"owned")
    with pytest.raises(BackupError, match="escapes the target"):
        BackupService(settings).restore(evil, tmp_path / "restored")
    assert not (tmp_path / "escape.txt").exists()


def test_restore_rejects_non_backup_archives(tmp_path):
    settings = backup_settings(tmp_path / "source")
    not_a_backup = tmp_path / "plain.zip"
    with zipfile.ZipFile(not_a_backup, "w") as bundle:
        bundle.writestr("hello.txt", b"hi")
    with pytest.raises(BackupError, match="Not a valid DataLens backup"):
        BackupService(settings).restore(not_a_backup, tmp_path / "restored")
    broken = tmp_path / "broken.zip"
    broken.write_bytes(b"this is not a zip")
    with pytest.raises(BackupError):
        BackupService(settings).restore(broken, tmp_path / "restored")


def test_backup_snapshot_is_consistent(tmp_path):
    """The DB snapshot is made with VACUUM INTO, so it is a valid standalone DB."""
    import sqlite3

    settings = backup_settings(tmp_path / "source")
    populate(settings, tmp_path)
    archive = BackupService(settings).create(tmp_path / "backups")
    target = tmp_path / "restored"
    BackupService(settings).restore(archive, target)
    with sqlite3.connect(target / DATABASE_ENTRY) as connection:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        count = connection.execute("SELECT COUNT(*) FROM datasets").fetchone()[0]
    assert {"datasets", "ml_experiments", "assistant_conversations"} <= tables
    assert count == 1


def test_manifest_helpers(tmp_path):
    settings = backup_settings(tmp_path / "source")
    populate(settings, tmp_path)
    archive = BackupService(settings).create(tmp_path / "backups")
    target = tmp_path / "restored"
    manifest = BackupService(settings).restore(archive, target)
    assert manifest.total_bytes > 0
    assert manifest.created_at
