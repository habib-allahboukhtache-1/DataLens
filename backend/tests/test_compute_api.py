"""Compute HTTP API: capabilities, settings persistence and benchmarks."""

from pathlib import Path

from app.repositories.compute_repository import ComputeRepository


def test_capabilities_endpoint(client):
    response = client.get("/api/v1/compute/capabilities")
    assert response.status_code == 200
    body = response.json()
    assert body["cpu"]["name"]
    assert "available" in body["gpu"]
    assert isinstance(body["backends"], list)
    assert body["recommended_backend"] in {"cpu", "gpu"}
    if body["gpu"]["available"]:
        assert body["gpu"]["name"]
    else:
        assert body["gpu_workloads"] == []
    for backend in body["backends"]:
        assert set(backend) >= {"name", "available", "detail", "workloads"}


def test_compute_settings_defaults_update_and_validation(client):
    capabilities = client.get("/api/v1/compute/capabilities").json()

    initial = client.get("/api/v1/compute/settings")
    assert initial.status_code == 200
    body = initial.json()
    assert body["compute_backend"] == "auto"
    assert body["fallback_to_cpu"] is True
    assert body["source"] == "environment"
    assert body["gpu_available"] == capabilities["gpu"]["available"]
    assert body["effective_backend"] in {"cpu", "gpu"}

    updated = client.put(
        "/api/v1/compute/settings", json={"compute_backend": "cpu", "fallback_to_cpu": False}
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["compute_backend"] == "cpu"
    assert body["fallback_to_cpu"] is False
    assert body["source"] == "database"
    assert body["effective_backend"] == "cpu"
    assert body["updated_at"] is not None

    persisted = client.get("/api/v1/compute/settings").json()
    assert persisted["compute_backend"] == "cpu"
    assert persisted["fallback_to_cpu"] is False

    invalid = client.put("/api/v1/compute/settings", json={"compute_backend": "tpu"})
    assert invalid.status_code == 422
    # No partial write on an invalid request.
    assert client.get("/api/v1/compute/settings").json()["compute_backend"] == "cpu"


def test_compute_settings_repository_persists_across_instances(tmp_path):
    db = tmp_path / "compute.db"
    first = ComputeRepository(db)
    first.init()
    assert first.get_settings() is None
    from app.models.compute import ComputeSettingsRecord

    first.save_settings(ComputeSettingsRecord(compute_backend="gpu", fallback_to_cpu=True))
    second = ComputeRepository(db)
    second.init()
    stored = second.get_settings()
    assert stored is not None
    assert stored.compute_backend == "gpu"
    assert stored.fallback_to_cpu is True


def test_benchmark_suites_and_run_cycle(client):
    suites = client.get("/api/v1/compute/benchmark-suites")
    assert suites.status_code == 200
    suite_ids = {suite["id"] for suite in suites.json()}
    assert {"correlation", "gradient_boosting"} <= suite_ids

    run = client.post(
        "/api/v1/compute/benchmarks/run",
        json={"suite": "correlation", "trials": 1, "sizes": [400]},
    )
    assert run.status_code == 201, run.text
    detail = run.json()
    assert detail["status"] == "completed"
    assert detail["suite"] == "correlation"
    assert detail["result"]["workloads"][0]["rows"] == 400
    assert detail["result"]["hardware"]["cpu"]
    benchmark_id = detail["id"]

    listing = client.get("/api/v1/compute/benchmarks")
    assert listing.status_code == 200
    ids = [item["id"] for item in listing.json()]
    assert benchmark_id in ids
    assert listing.json()[0]["workload_count"] == 1

    fetched = client.get(f"/api/v1/compute/benchmarks/{benchmark_id}")
    assert fetched.status_code == 200
    assert fetched.json()["result"]["suite"] == "correlation"

    missing = client.get("/api/v1/compute/benchmarks/does-not-exist")
    assert missing.status_code == 404
    assert missing.json()["code"] == "benchmark_not_found"

    invalid = client.post(
        "/api/v1/compute/benchmarks/run", json={"suite": "not-a-suite", "trials": 1}
    )
    assert invalid.status_code == 400
    assert invalid.json()["code"] == "invalid_benchmark"

    bad_trials = client.post(
        "/api/v1/compute/benchmarks/run", json={"suite": "correlation", "trials": 0}
    )
    assert bad_trials.status_code == 422


def test_benchmarks_are_persisted_in_sqlite(client):
    run = client.post(
        "/api/v1/compute/benchmarks/run",
        json={"suite": "correlation", "trials": 1, "sizes": [300]},
    )
    assert run.status_code == 201
    # A fresh repository over the same database file sees the stored run.
    database_path = client.app.state.settings.database_path
    repository = ComputeRepository(database_path)
    repository.init()
    stored = repository.list_benchmarks()
    assert len(stored) == 1
    assert stored[0].id == run.json()["id"]
    result = stored[0].result
    assert result is not None
    assert "workloads" in result
