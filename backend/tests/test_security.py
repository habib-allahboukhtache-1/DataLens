"""Security hardening: provider URL validation, body limits and trusted hosts."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.engines.assistant.llm.urls import ProviderUrlError, validate_provider_base_url
from app.main import create_app


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/models",
        "gopher://example.com",
        "http://169.254.169.254/latest/meta-data",
        "http://[fe80::1]/",
        "http://0.0.0.0:11434",
        "http://user:secret@example.com/v1",
        "http://example.com:not-a-port/v1",
        "http://metadata.google.internal/computeMetadata/v1",
        "http://",
    ],
)
def test_provider_urls_are_rejected(url):
    with pytest.raises(ProviderUrlError):
        validate_provider_base_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:11434",
        "http://localhost:11434/v1",
        "https://api.openai.com/v1",
        "http://192.168.1.20:8000/v1",
    ],
)
def test_private_provider_urls_allowed_in_local_first_mode(url):
    assert validate_provider_base_url(url, allow_private=True) == url


@pytest.mark.parametrize(
    "url",
    ["http://127.0.0.1:11434", "http://localhost:11434", "http://192.168.1.20/v1", "http://[::1]/"],
)
def test_private_provider_urls_blocked_when_configured(url):
    with pytest.raises(ProviderUrlError):
        validate_provider_base_url(url, allow_private=False)


def test_metadata_address_is_blocked_even_in_local_mode():
    with pytest.raises(ProviderUrlError, match="link-local"):
        validate_provider_base_url("http://169.254.169.254/", allow_private=True)


def test_empty_url_is_allowed():
    assert validate_provider_base_url(None) is None
    assert validate_provider_base_url("   ") is None


def test_assistant_settings_reject_bad_base_url(client):
    response = client.put(
        "/api/v1/assistant/settings",
        json={"base_url": "file:///etc/passwd", "model": "m"},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_provider_url"


def test_json_body_limit(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data",
        database_path=tmp_path / "data" / "test.db",
        datasets_dir=tmp_path / "storage" / "datasets",
        ml_artifacts_dir=tmp_path / "storage" / "ml_artifacts",
        dataset_cache_dir=tmp_path / "storage" / "cache",
        assistant_secrets_path=tmp_path / "data" / "assistant_secrets.json",
        auth_required=False,
        max_json_body_bytes=200,
    )
    with TestClient(create_app(settings)) as client:
        small = client.post("/api/v1/assistant/conversations", json={"title": "ok"})
        assert small.status_code == 201
        large = client.post(
            "/api/v1/assistant/conversations", json={"title": "x" * 500}
        )
        assert large.status_code == 413
        assert large.json()["code"] == "request_too_large"
        # Multipart uploads are not affected by the JSON limit.
        upload = client.post(
            "/api/v1/datasets/upload",
            files={"file": ("small.csv", b"a,b\n1,2\n", "text/csv")},
        )
        assert upload.status_code == 201


def test_trusted_hosts_are_enforced(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data",
        database_path=tmp_path / "data" / "test.db",
        datasets_dir=tmp_path / "storage" / "datasets",
        ml_artifacts_dir=tmp_path / "storage" / "ml_artifacts",
        dataset_cache_dir=tmp_path / "storage" / "cache",
        assistant_secrets_path=tmp_path / "data" / "assistant_secrets.json",
        auth_required=False,
        trusted_hosts="example.com",
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/health").status_code == 400
        allowed = client.get("/api/v1/health", headers={"host": "example.com"})
        assert allowed.status_code == 200


def test_request_id_header_is_returned(client):
    response = client.get("/api/v1/health")
    assert response.headers.get("X-Request-ID")
    supplied = client.get("/api/v1/health", headers={"X-Request-ID": "abc123"})
    assert supplied.headers["X-Request-ID"] == "abc123"
