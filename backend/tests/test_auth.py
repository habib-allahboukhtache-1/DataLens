"""Owner authentication: setup, sessions, rate limits, CSRF and migration safety."""

import io
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.repositories.auth_repository import AuthRepository

PASSWORD = "correct-horse-battery"
WEAK = "short"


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
def secure_client(tmp_path):
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as client:
        yield client


def setup_owner(client, username="owner", password=PASSWORD):
    response = client.post(
        "/api/v1/auth/setup", json={"username": username, "password": password}
    )
    assert response.status_code == 201, response.text
    return response


def test_status_before_setup_and_protected_api(secure_client):
    status = secure_client.get("/api/v1/auth/status").json()
    assert status == {
        "auth_required": True,
        "owner_exists": False,
        "authenticated": False,
        "username": None,
        "role": None,
        "registration_allowed": True,
    }
    assert secure_client.get("/api/v1/health").status_code == 200
    blocked = secure_client.get("/api/v1/datasets")
    assert blocked.status_code == 401
    assert blocked.json()["code"] == "not_authenticated"


def test_setup_creates_owner_logs_in_and_is_single_use(secure_client):
    response = setup_owner(secure_client)
    body = response.json()
    assert body["authenticated"] is True
    assert body["owner_exists"] is True
    assert body["username"] == "owner"
    assert body["expires_in_seconds"] > 0
    cookie_header = response.headers["set-cookie"].lower()
    assert "httponly" in cookie_header
    assert "samesite=lax" in cookie_header
    assert "path=/" in cookie_header

    # The new session grants access immediately.
    assert secure_client.get("/api/v1/datasets").status_code == 200

    again = secure_client.post(
        "/api/v1/auth/setup", json={"username": "other", "password": PASSWORD}
    )
    assert again.status_code == 409
    assert again.json()["code"] == "owner_exists"


@pytest.mark.parametrize(
    "payload",
    [
        {"username": "owner", "password": WEAK},
        {"username": "o", "password": PASSWORD},
        {"username": "bad name", "password": PASSWORD},
        {"username": "owner", "password": "owner"},
        {"username": "owner", "password": "aaaaaaaaaaaa"},
    ],
)
def test_setup_rejects_invalid_credentials(secure_client, payload):
    response = secure_client.post("/api/v1/auth/setup", json=payload)
    assert response.status_code == 422, response.text


def test_login_logout_and_invalid_credentials(secure_client):
    setup_owner(secure_client)
    secure_client.post("/api/v1/auth/logout")
    assert secure_client.get("/api/v1/datasets").status_code == 401

    wrong = secure_client.post(
        "/api/v1/auth/login", json={"username": "owner", "password": "wrong-password"}
    )
    assert wrong.status_code == 401
    assert wrong.json()["code"] == "invalid_credentials"

    unknown = secure_client.post(
        "/api/v1/auth/login", json={"username": "ghost", "password": PASSWORD}
    )
    assert unknown.status_code == 401

    good = secure_client.post(
        "/api/v1/auth/login", json={"username": "owner", "password": PASSWORD}
    )
    assert good.status_code == 200
    assert good.json()["authenticated"] is True
    assert secure_client.get("/api/v1/datasets").status_code == 200

    secure_client.post("/api/v1/auth/logout")
    assert secure_client.get("/api/v1/datasets").status_code == 401


def test_failed_logins_are_rate_limited(secure_client):
    setup_owner(secure_client)
    secure_client.post("/api/v1/auth/logout")
    for _ in range(5):
        response = secure_client.post(
            "/api/v1/auth/login", json={"username": "owner", "password": "nope-nope-nope"}
        )
        assert response.status_code == 401
    limited = secure_client.post(
        "/api/v1/auth/login", json={"username": "owner", "password": PASSWORD}
    )
    assert limited.status_code == 429
    assert limited.json()["code"] == "login_rate_limited"
    assert "seconds" in limited.json()["detail"]


def test_session_survives_app_restart(tmp_path):
    settings = make_settings(tmp_path)
    with TestClient(create_app(settings)) as first:
        setup_owner(first)
        token = first.cookies.get("dw_session")
        assert token
    # A brand-new app instance over the same database accepts the same session.
    with TestClient(create_app(settings)) as second:
        second.cookies.set("dw_session", token)
        assert second.get("/api/v1/datasets").status_code == 200
        me = second.get("/api/v1/auth/status").json()
        assert me["authenticated"] is True
        assert me["username"] == "owner"


def test_logout_invalidates_the_server_side_session(secure_client):
    setup_owner(secure_client)
    token = secure_client.cookies.get("dw_session")
    secure_client.post("/api/v1/auth/logout")
    secure_client.cookies.set("dw_session", token)
    assert secure_client.get("/api/v1/datasets").status_code == 401


def test_expired_sessions_are_rejected_and_deleted(tmp_path):
    settings = make_settings(tmp_path)
    repository = AuthRepository(settings.database_path)
    repository.init()
    with TestClient(create_app(settings)) as client:
        setup_owner(client)
        token = client.cookies.get("dw_session")
        # Force the stored session into the past.
        import hashlib

        token_hash = hashlib.sha256(token.encode()).hexdigest()
        past = datetime.now(UTC) - timedelta(hours=1)
        with repository._connect() as conn:
            conn.execute(
                "UPDATE auth_sessions SET expires_at = ? WHERE token_hash = ?",
                (past.isoformat(), token_hash),
            )
        assert client.get("/api/v1/datasets").status_code == 401
        assert repository.get_session(token_hash) is None


def test_tokens_are_stored_hashed(tmp_path):
    settings = make_settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        setup_owner(client)
        token = client.cookies.get("dw_session")
    repository = AuthRepository(settings.database_path)
    with repository._connect() as conn:
        rows = conn.execute("SELECT token_hash FROM auth_sessions").fetchall()
        user = conn.execute("SELECT password_hash FROM auth_users").fetchone()
    assert rows and all(row["token_hash"] != token for row in rows)
    assert user["password_hash"].startswith("$argon2id$")


def test_password_change_invalidates_other_sessions(secure_client):
    setup_owner(secure_client)
    old_token = secure_client.cookies.get("dw_session")

    wrong = secure_client.post(
        "/api/v1/auth/password",
        json={"current_password": "wrong", "new_password": "another-strong-pass"},
    )
    assert wrong.status_code == 401

    changed = secure_client.post(
        "/api/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": "another-strong-pass"},
    )
    assert changed.status_code == 200
    assert changed.json()["authenticated"] is True

    secure_client.cookies.set("dw_session", old_token)
    assert secure_client.get("/api/v1/datasets").status_code == 401

    secure_client.cookies.clear()
    login = secure_client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "another-strong-pass"},
    )
    assert login.status_code == 200


def test_cross_origin_state_changing_request_is_rejected(secure_client):
    setup_owner(secure_client)
    blocked = secure_client.post(
        "/api/v1/assistant/conversations",
        json={"title": "x"},
        headers={"Origin": "http://evil.example"},
    )
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "csrf_origin_mismatch"

    allowed = secure_client.post(
        "/api/v1/assistant/conversations",
        json={"title": "x"},
        headers={"Origin": "http://localhost:3000"},
    )
    assert allowed.status_code == 201


def test_existing_data_survives_enabling_auth(tmp_path):
    settings = make_settings(tmp_path, auth_required=False)
    with TestClient(create_app(settings)) as open_client:
        upload = open_client.post(
            "/api/v1/datasets/upload",
            files={"file": ("keep.csv", io.BytesIO(b"a,b\n1,2\n3,4\n"), "text/csv")},
        )
        assert upload.status_code == 201
        dataset_id = upload.json()["id"]

    with TestClient(create_app(make_settings(tmp_path))) as secure:
        assert secure.get("/api/v1/datasets").status_code == 401
        setup_owner(secure)
        listed = secure.get("/api/v1/datasets").json()
        assert [item["id"] for item in listed] == [dataset_id]
        assert secure.get(f"/api/v1/datasets/{dataset_id}").status_code == 200


def test_registration_creates_member_accounts(secure_client):
    # No admin yet: registration is refused until the first account exists.
    early = secure_client.post(
        "/api/v1/auth/register", json={"username": "member1", "password": PASSWORD}
    )
    assert early.status_code == 409
    assert early.json()["code"] == "owner_required"

    setup_owner(secure_client, username="admin")
    secure_client.post("/api/v1/auth/logout")

    created = secure_client.post(
        "/api/v1/auth/register", json={"username": "member1", "password": PASSWORD}
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["authenticated"] is True
    assert body["username"] == "member1"
    assert body["role"] == "member"
    assert secure_client.get("/api/v1/datasets").status_code == 200

    duplicate = secure_client.post(
        "/api/v1/auth/register", json={"username": "member1", "password": PASSWORD}
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "username_taken"


def test_registration_can_be_disabled(tmp_path):
    app = create_app(make_settings(tmp_path, allow_registration=False))
    with TestClient(app) as client:
        setup_owner(client, username="admin")
        client.post("/api/v1/auth/logout")
        blocked = client.post(
            "/api/v1/auth/register", json={"username": "member1", "password": PASSWORD}
        )
        assert blocked.status_code == 403
        assert blocked.json()["code"] == "registration_disabled"


def test_auth_disabled_mode_stays_open(client):
    # The shared `client` fixture is explicitly configured with auth off.
    status = client.get("/api/v1/auth/status").json()
    assert status["auth_required"] is False
    assert client.get("/api/v1/datasets").status_code == 200
