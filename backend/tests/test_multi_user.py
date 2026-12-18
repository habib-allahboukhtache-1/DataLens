"""Multi-user isolation: datasets, ML, cleaning, assistant and settings."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.ml_helpers import classification_payload, make_classification_frame, upload_frame

PASSWORD = "correct-horse-battery"


def make_settings(tmp_path, **overrides) -> Settings:
    values = {
        "data_dir": tmp_path / "data",
        "database_path": tmp_path / "data" / "test.db",
        "datasets_dir": tmp_path / "storage" / "datasets",
        "ml_artifacts_dir": tmp_path / "storage" / "ml_artifacts",
        "dataset_cache_dir": tmp_path / "storage" / "cache",
        "assistant_secrets_path": tmp_path / "data" / "assistant_secrets.json",
        "auth_required": True,
        "auth_cookie_secure": False,
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture()
def app_client(tmp_path):
    with TestClient(create_app(make_settings(tmp_path))) as client:
        yield client


def login(client, username: str, password: str = PASSWORD) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text


def create_accounts(client) -> None:
    setup = client.post(
        "/api/v1/auth/setup", json={"username": "admin", "password": PASSWORD}
    )
    assert setup.status_code == 201, setup.text
    for name in ("member1", "member2"):
        created = client.post(
            "/api/v1/auth/register", json={"username": name, "password": PASSWORD}
        )
        assert created.status_code == 201, created.text


def test_datasets_are_isolated_between_users(app_client):
    create_accounts(app_client)

    login(app_client, "admin")
    admin_dataset = upload_frame(app_client, make_classification_frame(seed=1))
    login(app_client, "member1")
    member_dataset = upload_frame(app_client, make_classification_frame(seed=2))

    listed = app_client.get("/api/v1/datasets").json()
    assert [item["id"] for item in listed] == [member_dataset["id"]]
    assert app_client.get(f"/api/v1/datasets/{admin_dataset['id']}").status_code == 404
    assert app_client.get(
        f"/api/v1/datasets/{admin_dataset['id']}/profile"
    ).status_code == 404
    assert app_client.get(
        f"/api/v1/datasets/{admin_dataset['id']}/preview"
    ).status_code == 404
    assert app_client.post(
        f"/api/v1/datasets/{admin_dataset['id']}/cleaning/validate",
        json={"operations": []},
    ).status_code in (404, 422)

    login(app_client, "admin")
    assert [item["id"] for item in app_client.get("/api/v1/datasets").json()] == [
        admin_dataset["id"]
    ]


def test_ml_experiments_are_isolated(app_client):
    create_accounts(app_client)
    login(app_client, "admin")
    dataset = upload_frame(app_client, make_classification_frame())
    created = app_client.post(
        "/api/v1/ml/experiments",
        json=classification_payload(
            dataset["id"], algorithms=[{"algorithm": "logistic_regression", "params": {}}]
        ),
    )
    assert created.status_code == 201
    experiment_id = created.json()["id"]

    login(app_client, "member1")
    assert app_client.get("/api/v1/ml/experiments").json() == []
    assert app_client.get(f"/api/v1/ml/experiments/{experiment_id}").status_code == 404
    assert app_client.get(
        f"/api/v1/ml/experiments/{experiment_id}/results"
    ).status_code == 404


def test_cleaning_pipelines_follow_dataset_ownership(app_client):
    create_accounts(app_client)
    login(app_client, "admin")
    dataset = upload_frame(app_client, make_classification_frame(with_missing=True))
    applied = app_client.post(
        f"/api/v1/datasets/{dataset['id']}/cleaning/apply",
        json={
            "operations": [
                {
                    "id": "op1",
                    "type": "fill_missing",
                    "columns": ["x1"],
                    "config": {"strategy": "mean"},
                }
            ]
        },
    )
    assert applied.status_code == 201, applied.text
    pipeline_id = applied.json()["pipeline"]["id"]

    login(app_client, "member1")
    assert app_client.get(f"/api/v1/cleaning/pipelines/{pipeline_id}").status_code == 404
    assert app_client.get(
        f"/api/v1/datasets/{dataset['id']}/cleaning/pipelines"
    ).status_code == 404


def test_assistant_conversations_and_settings_are_per_user(app_client):
    create_accounts(app_client)
    login(app_client, "admin")
    conversation = app_client.post("/api/v1/assistant/conversations", json={"title": "Admin chat"})
    assert conversation.status_code == 201
    conversation_id = conversation.json()["id"]
    saved = app_client.put(
        "/api/v1/assistant/settings", json={"provider": "ollama", "model": "admin-model"}
    )
    assert saved.status_code == 200

    login(app_client, "member1")
    assert app_client.get("/api/v1/assistant/conversations").json() == []
    assert app_client.get(
        f"/api/v1/assistant/conversations/{conversation_id}"
    ).status_code == 404
    settings_out = app_client.get("/api/v1/assistant/settings").json()
    assert settings_out["model"] != "admin-model"

    member_conversation = app_client.post(
        "/api/v1/assistant/conversations", json={"title": "Member chat"}
    ).json()
    login(app_client, "admin")
    admin_titles = [item["title"] for item in app_client.get("/api/v1/assistant/conversations").json()]
    assert admin_titles == ["Admin chat"]
    login(app_client, "member1")
    assert app_client.get(
        f"/api/v1/assistant/conversations/{member_conversation['id']}"
    ).status_code == 200


def test_legacy_unowned_data_is_visible_to_the_admin_only(tmp_path):
    # Data created before multi-user support exists in the database first.
    settings_before = make_settings(tmp_path, auth_required=False)
    with TestClient(create_app(settings_before)) as client:
        legacy_dataset = upload_frame(client, make_classification_frame())

    # Then the admin account is created and a member registers.
    with TestClient(create_app(make_settings(tmp_path))) as client:
        setup = client.post(
            "/api/v1/auth/setup", json={"username": "admin", "password": PASSWORD}
        )
        assert setup.status_code == 201
        assert [item["id"] for item in client.get("/api/v1/datasets").json()] == [
            legacy_dataset["id"]
        ]
        client.post(
            "/api/v1/auth/register", json={"username": "member1", "password": PASSWORD}
        )
        login(client, "member1")
        assert client.get("/api/v1/datasets").json() == []
        assert client.get(f"/api/v1/datasets/{legacy_dataset['id']}").status_code == 404


def test_upload_and_preview_still_work_for_a_member(app_client):
    create_accounts(app_client)
    login(app_client, "member1")
    dataset = upload_frame(app_client, make_classification_frame())
    preview = app_client.get(f"/api/v1/datasets/{dataset['id']}/preview")
    assert preview.status_code == 200
    assert preview.json()["rows"]
    download = app_client.get(f"/api/v1/datasets/{dataset['id']}/download")
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("text/csv")


def test_admin_and_member_roles(app_client):
    create_accounts(app_client)
    # Registration leaves the last created member signed in.
    login(app_client, "admin")
    admin_status = app_client.get("/api/v1/auth/status").json()
    assert admin_status["role"] == "admin"
    login(app_client, "member1")
    member_status = app_client.get("/api/v1/auth/status").json()
    assert member_status["role"] == "member"
    assert member_status["registration_allowed"] is True
