import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"]
    assert body["timestamp"]
    checks = body["checks"]
    assert checks["database"]["status"] == "ok"
    assert checks["storage"]["status"] == "ok"
    # Optional capabilities are reported but never required.
    assert checks["gpu"]["required"] is False
    assert checks["assistant_provider"]["required"] is False


def test_health_is_public_even_with_auth_required(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data",
        database_path=tmp_path / "data" / "test.db",
        datasets_dir=tmp_path / "storage" / "datasets",
        ml_artifacts_dir=tmp_path / "storage" / "ml_artifacts",
        dataset_cache_dir=tmp_path / "storage" / "cache",
        assistant_secrets_path=tmp_path / "data" / "assistant_secrets.json",
        auth_required=True,
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/datasets").status_code == 401


def test_health_reports_degraded_database(client, tmp_path):
    # The app fails fast at startup on a broken database path (tested below),
    # so degrade an already-running app to exercise the readiness report.
    settings = client.app.state.settings
    broken_db_dir = tmp_path / "broken.db"
    broken_db_dir.mkdir()  # a directory cannot be opened as a SQLite database
    original = settings.database_path
    settings.database_path = broken_db_dir
    try:
        response = client.get("/api/v1/health")
    finally:
        settings.database_path = original
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"]["database"]["status"] == "error"
    assert body["checks"]["storage"]["status"] == "ok"


def test_health_reports_unwritable_storage(client, tmp_path):
    settings = client.app.state.settings
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("file", encoding="utf-8")
    original = settings.datasets_dir
    settings.datasets_dir = blocker / "datasets"
    try:
        response = client.get("/api/v1/health")
    finally:
        settings.datasets_dir = original
    assert response.status_code == 503
    body = response.json()
    assert body["checks"]["storage"]["status"] == "error"
    assert body["checks"]["database"]["status"] == "ok"


def test_startup_fails_fast_on_unusable_storage(tmp_path):
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("file", encoding="utf-8")
    settings = Settings(
        data_dir=tmp_path / "data",
        database_path=tmp_path / "data" / "test.db",
        datasets_dir=blocker / "datasets",
        ml_artifacts_dir=tmp_path / "storage" / "ml_artifacts",
        dataset_cache_dir=tmp_path / "storage" / "cache",
        assistant_secrets_path=tmp_path / "data" / "assistant_secrets.json",
        auth_required=False,
    )
    with pytest.raises((FileExistsError, NotADirectoryError, OSError)):
        create_app(settings)


def test_openapi_generated(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/v1/health" in paths
    assert "/api/v1/datasets/upload" in paths
    assert "/api/v1/datasets/{dataset_id}/preview" in paths
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/assistant/conversations" in paths
    assert "/api/v1/compute/capabilities" in paths
