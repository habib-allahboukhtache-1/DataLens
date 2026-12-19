"""PostgreSQL backend integration tests (skipped without a server).

Run locally with a Postgres instance, e.g.:

    docker run -d --name pg -e POSTGRES_PASSWORD=testpass -e POSTGRES_USER=testuser `
        -e POSTGRES_DB=datalens_admin -p 55432:5432 postgres:16-alpine
    $env:TEST_DATABASE_ADMIN_URL="postgresql://testuser:testpass@127.0.0.1:55432/datalens_admin"
    python -m pytest tests/test_postgres.py -q

Each test gets its own throwaway database. CI skips these (no Postgres service).
"""

import os
import uuid
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.backup_service import BackupError, BackupService
from tests.assistant_helpers import FakeProvider, install_fake_provider, tool_call
from tests.ml_helpers import (
    classification_payload,
    make_classification_frame,
    upload_frame,
)

PASSWORD = "correct-horse-battery"


def _admin_connection(admin_url: str):
    import pg8000.dbapi

    parsed = urlparse(admin_url)
    connection = pg8000.dbapi.connect(
        user=parsed.username or "postgres",
        password=parsed.password or "",
        host=parsed.hostname or "127.0.0.1",
        port=parsed.port or 5432,
        database=parsed.path.lstrip("/") or "postgres",
    )
    connection.autocommit = True
    return connection


@pytest.fixture()
def pg_database_url():
    admin_url = os.environ.get("TEST_DATABASE_ADMIN_URL")
    if not admin_url:
        pytest.skip("TEST_DATABASE_ADMIN_URL is not set; PostgreSQL tests skipped")
    try:
        admin = _admin_connection(admin_url)
    except Exception as exc:  # noqa: BLE001 - driver errors vary
        pytest.skip(f"PostgreSQL is not reachable ({exc.__class__.__name__})")
    name = f"datalens_test_{uuid.uuid4().hex[:12]}"
    cursor = admin.cursor()
    cursor.execute(f'CREATE DATABASE "{name}"')
    parsed = urlparse(admin_url)
    url = (
        f"postgresql://{parsed.username}:{parsed.password}@"
        f"{parsed.hostname}:{parsed.port}/{name}"
    )
    try:
        yield url
    finally:
        try:
            cursor.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        finally:
            admin.close()


def make_settings(tmp_path, database_url: str, **overrides) -> Settings:
    values = {
        "data_dir": tmp_path / "data",
        "database_url": database_url,
        "datasets_dir": tmp_path / "storage" / "datasets",
        "ml_artifacts_dir": tmp_path / "storage" / "ml_artifacts",
        "dataset_cache_dir": tmp_path / "storage" / "cache",
        "assistant_secrets_path": tmp_path / "data" / "assistant_secrets.json",
        "auth_required": True,
        "auth_cookie_secure": False,
        "max_upload_bytes": 1024 * 1024,
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture()
def pg_client(tmp_path, pg_database_url):
    with TestClient(create_app(make_settings(tmp_path, pg_database_url))) as client:
        yield client


def sign_in(client) -> None:
    response = client.post(
        "/api/v1/auth/setup", json={"username": "admin", "password": PASSWORD}
    )
    assert response.status_code == 201, response.text


def test_health_reports_postgres_ok(pg_client):
    response = pg_client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["database"]["status"] == "ok"


def test_complete_workflow_on_postgres(pg_client):
    sign_in(pg_client)
    dataset = upload_frame(pg_client, make_classification_frame(with_missing=True))
    dataset_id = dataset["id"]

    assert pg_client.get(f"/api/v1/datasets/{dataset_id}").status_code == 200
    preview = pg_client.get(f"/api/v1/datasets/{dataset_id}/preview")
    assert preview.status_code == 200 and preview.json()["rows"]
    profile = pg_client.get(f"/api/v1/datasets/{dataset_id}/profile")
    assert profile.status_code == 200
    assert profile.json()["overview"]["rows"] == 90
    assert pg_client.get(f"/api/v1/datasets/{dataset_id}/quality").status_code == 200
    assert pg_client.get(f"/api/v1/datasets/{dataset_id}/correlations").status_code == 200

    operations = [
        {"id": "op1", "type": "fill_missing", "columns": ["x1"], "config": {"strategy": "mean"}}
    ]
    validated = pg_client.post(
        f"/api/v1/datasets/{dataset_id}/cleaning/validate", json={"operations": operations}
    )
    assert validated.status_code == 200 and validated.json()["valid"] is True
    assert pg_client.post(
        f"/api/v1/datasets/{dataset_id}/cleaning/preview", json={"operations": operations}
    ).status_code == 200
    applied = pg_client.post(
        f"/api/v1/datasets/{dataset_id}/cleaning/apply", json={"operations": operations}
    )
    assert applied.status_code == 201, applied.text
    derived_id = applied.json()["dataset"]["id"]
    pipeline_id = applied.json()["pipeline"]["id"]
    assert pg_client.get(f"/api/v1/cleaning/pipelines/{pipeline_id}").status_code == 200

    created = pg_client.post(
        "/api/v1/ml/experiments",
        json=classification_payload(
            dataset_id, algorithms=[{"algorithm": "logistic_regression", "params": {}}]
        ),
    )
    assert created.status_code == 201, created.text
    experiment_id = created.json()["id"]
    assert pg_client.post(f"/api/v1/ml/experiments/{experiment_id}/run").status_code == 202
    detail = pg_client.get(f"/api/v1/ml/experiments/{experiment_id}").json()
    assert detail["status"] == "completed"
    model_id = detail["models"][0]["model_id"]
    results = pg_client.get(f"/api/v1/ml/experiments/{experiment_id}/results").json()
    assert results["comparison"][0]["metrics"]
    assert pg_client.get(
        f"/api/v1/ml/experiments/{experiment_id}/predictions",
        params={"model_id": model_id},
    ).status_code == 200
    predict = pg_client.post(
        f"/api/v1/ml/experiments/{experiment_id}/models/{model_id}/predict",
        json={"rows": [{"x1": 0.0, "x2": 0.0, "category": "red"}]},
    )
    assert predict.status_code == 200

    install_fake_provider(
        pg_client,
        FakeProvider([tool_call("get_dataset_info", {}), "The dataset has 90 rows."]),
    )
    conversation = pg_client.post(
        "/api/v1/assistant/conversations", json={"dataset_id": dataset_id}
    )
    assert conversation.status_code == 201
    reply = pg_client.post(
        f"/api/v1/assistant/conversations/{conversation.json()['id']}/messages",
        json={"content": "how many rows?"},
    )
    assert reply.status_code == 200, reply.text
    assert reply.json()["tool_messages"][0]["tool_result"]["rows"] == 90

    assert pg_client.get("/api/v1/compute/settings").status_code == 200
    listed = {item["id"] for item in pg_client.get("/api/v1/datasets").json()}
    assert listed == {dataset_id, derived_id}


def test_multi_user_isolation_on_postgres(pg_client):
    sign_in(pg_client)
    admin_dataset = upload_frame(pg_client, make_classification_frame(seed=1))
    registered = pg_client.post(
        "/api/v1/auth/register", json={"username": "member1", "password": PASSWORD}
    )
    assert registered.status_code == 201
    assert pg_client.get("/api/v1/datasets").json() == []
    assert pg_client.get(f"/api/v1/datasets/{admin_dataset['id']}").status_code == 404
    member_dataset = upload_frame(pg_client, make_classification_frame(seed=2))
    assert [item["id"] for item in pg_client.get("/api/v1/datasets").json()] == [
        member_dataset["id"]
    ]


def test_session_and_data_survive_restart_on_postgres(tmp_path, pg_database_url):
    settings = make_settings(tmp_path, pg_database_url)
    with TestClient(create_app(settings)) as first:
        sign_in(first)
        token = first.cookies.get("dw_session")
        dataset = upload_frame(first, make_classification_frame())
    with TestClient(create_app(make_settings(tmp_path, pg_database_url))) as second:
        second.cookies.set("dw_session", token)
        assert second.get("/api/v1/auth/status").json()["authenticated"] is True
        assert [item["id"] for item in second.get("/api/v1/datasets").json()] == [
            dataset["id"]
        ]


def test_backup_archive_refuses_postgres(pg_client, tmp_path):
    settings = pg_client.app.state.settings
    with pytest.raises(BackupError, match="pg_dump"):
        BackupService(settings).create(tmp_path / "backups")


def test_repository_init_is_idempotent_on_postgres(tmp_path, pg_database_url):
    settings = make_settings(tmp_path, pg_database_url)
    create_app(settings)
    create_app(settings)  # second startup must not fail on existing tables


def test_sqlite_data_migrates_to_postgres_without_loss(tmp_path, pg_database_url):
    from app.services.migration_service import migrate_sqlite_to_postgres

    sqlite_settings = make_settings(
        tmp_path,
        None,
        database_path=tmp_path / "legacy.db",
        auth_required=False,
    )
    with TestClient(create_app(sqlite_settings)) as client:
        dataset = upload_frame(client, make_classification_frame())
        conversation = client.post(
            "/api/v1/assistant/conversations", json={"title": "Legacy chat"}
        ).json()

    counts = migrate_sqlite_to_postgres(sqlite_settings.database_path, pg_database_url)
    assert counts["datasets"] == 1
    assert counts["assistant_conversations"] == 1

    restored_settings = make_settings(tmp_path, pg_database_url, auth_required=False)
    with TestClient(create_app(restored_settings)) as client:
        listed = client.get("/api/v1/datasets").json()
        assert [item["id"] for item in listed] == [dataset["id"]]
        conversations = client.get("/api/v1/assistant/conversations").json()
        assert [item["id"] for item in conversations] == [conversation["id"]]
        # The source SQLite database is untouched.
        assert sqlite_settings.database_path.is_file()

    # A second migration into the same (now populated) target refuses to merge.
    from app.services.migration_service import MigrationError

    with pytest.raises(MigrationError, match="not empty"):
        migrate_sqlite_to_postgres(sqlite_settings.database_path, pg_database_url)
