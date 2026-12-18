"""Shared test fixtures: isolated settings, temp storage, TestClient."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture()
def client(tmp_path):
    settings = Settings(
        data_dir=tmp_path / "data",
        database_path=tmp_path / "data" / "test.db",
        datasets_dir=tmp_path / "storage" / "datasets",
        ml_artifacts_dir=tmp_path / "storage" / "ml_artifacts",
        dataset_cache_dir=tmp_path / "storage" / "cache",
        assistant_secrets_path=tmp_path / "data" / "assistant_secrets.json",
        auth_required=False,  # existing tests exercise the API directly; auth has its own suite
        max_upload_bytes=1024 * 1024,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


SAMPLE_CSV = b"id,name,score\n1,alice,9.5\n2,bob,7.0\n3,carol,8.25\n"
