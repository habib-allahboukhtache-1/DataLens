"""ML integration with the compute layer: catalog, plans, recorded backends."""

import pytest

from app.engines.compute.capabilities import detect_capabilities
from app.engines.compute.schemas import WORKLOAD_GRADIENT_BOOSTING
from tests.ml_helpers import (
    classification_payload,
    make_classification_frame,
    upload_frame,
)


def _gpu_xgboost_available() -> bool:
    try:
        return WORKLOAD_GRADIENT_BOOSTING in detect_capabilities().gpu_workloads
    except Exception:  # pragma: no cover - defensive
        return False


def _dataset_id(client) -> str:
    dataset = upload_frame(client, make_classification_frame())
    return dataset["id"]


def test_catalog_marks_gpu_capable_algorithms(client):
    catalog = client.get("/api/v1/ml/catalog").json()
    tasks = {task["task_type"]: task for task in catalog["tasks"]}
    gpu_algorithms = {
        algorithm["algorithm"]
        for task in tasks.values()
        for algorithm in task["algorithms"]
        if algorithm["supports_gpu"]
    }
    assert gpu_algorithms == {"xgboost_classifier", "xgboost_regressor"}


def test_validate_reports_compute_plan_and_fallback_warning(client):
    dataset_id = _dataset_id(client)
    payload = classification_payload(
        dataset_id,
        algorithms=[{"algorithm": "logistic_regression", "params": {}}],
        compute_backend="gpu",
    )
    response = client.post("/api/v1/ml/validate", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    plan = body["compute"]
    assert plan is not None
    assert plan["requested"] == "gpu"
    assert plan["effective"] == "cpu"
    assert plan["fallback"] is True
    assert plan["gpu_algorithms"] == []
    assert any("Compute:" in warning for warning in body["warnings"])


def test_validate_compute_plan_never_claims_unsupported_gpu(client):
    dataset_id = _dataset_id(client)
    payload = classification_payload(
        dataset_id,
        algorithms=[{"algorithm": "xgboost_classifier", "params": {"n_estimators": 20}}],
        compute_backend="gpu",
    )
    body = client.post("/api/v1/ml/validate", json=payload).json()
    plan = body["compute"]
    assert plan["gpu_algorithms"] == ["xgboost_classifier"]
    assert plan["effective"] in {"cpu", "gpu"}
    if plan["effective"] == "gpu":
        assert _gpu_xgboost_available()
    else:
        assert plan["fallback"] is True


def test_xgboost_trains_on_cpu_and_is_recorded(client):
    dataset_id = _dataset_id(client)
    payload = classification_payload(
        dataset_id,
        algorithms=[{"algorithm": "xgboost_classifier", "params": {"n_estimators": 20}}],
        compute_backend="cpu",
    )
    created = client.post("/api/v1/ml/experiments", json=payload)
    assert created.status_code == 201, created.text
    experiment = created.json()
    assert experiment["compute_backend"] == "cpu"
    run = client.post(f"/api/v1/ml/experiments/{experiment['id']}/run")
    assert run.status_code == 202, run.text

    detail = client.get(f"/api/v1/ml/experiments/{experiment['id']}").json()
    assert detail["status"] == "completed"
    model = detail["models"][0]
    assert model["algorithm"] == "xgboost_classifier"
    assert model["status"] == "succeeded", model["error"]
    assert model["compute_backend"] == "cpu"
    assert model["metrics"]["accuracy"] is not None

    status = client.get(f"/api/v1/ml/experiments/{experiment['id']}/status").json()
    assert status["models"][0]["compute_backend"] == "cpu"

    # The saved artifact must load and predict without a GPU.
    detail_model = client.get(
        f"/api/v1/ml/experiments/{experiment['id']}/models/{model['model_id']}"
    ).json()
    assert detail_model["artifact_available"] is True
    predict = client.post(
        f"/api/v1/ml/experiments/{experiment['id']}/models/{model['model_id']}/predict",
        json={"rows": [{"x1": 0.5, "x2": -0.2, "category": "red"}]},
    )
    assert predict.status_code == 200, predict.text
    assert predict.json()["predictions"][0]["predicted_class"] in {"yes", "no"}


@pytest.mark.skipif(
    not _gpu_xgboost_available(), reason="CUDA-enabled XGBoost with an NVIDIA GPU is required"
)
def test_xgboost_trains_on_gpu_when_available(client):
    dataset_id = _dataset_id(client)
    payload = classification_payload(
        dataset_id,
        algorithms=[{"algorithm": "xgboost_classifier", "params": {"n_estimators": 20}}],
        compute_backend="gpu",
    )
    created = client.post("/api/v1/ml/experiments", json=payload)
    assert created.status_code == 201, created.text
    experiment = created.json()
    run = client.post(f"/api/v1/ml/experiments/{experiment['id']}/run")
    assert run.status_code == 202, run.text
    detail = client.get(f"/api/v1/ml/experiments/{experiment['id']}").json()
    model = detail["models"][0]
    assert model["status"] == "succeeded", model["error"]
    assert model["compute_backend"] == "gpu"


def test_gpu_request_without_gpu_backend_returns_409(monkeypatch, client):
    """Explicit GPU + disabled fallback must produce a useful error."""
    from app.services import compute_service as compute_service_module

    real = compute_service_module.detect_capabilities

    def fake_capabilities(refresh: bool = False):
        capabilities = real(refresh=refresh)
        return capabilities.model_copy(
            update={"gpu_workloads": [], "gpu": capabilities.gpu.model_copy(update={"available": False})}
        )

    monkeypatch.setattr(compute_service_module, "detect_capabilities", fake_capabilities)
    client.put(
        "/api/v1/compute/settings",
        json={"compute_backend": "gpu", "fallback_to_cpu": False},
    )
    dataset_id = _dataset_id(client)
    payload = classification_payload(
        dataset_id,
        algorithms=[{"algorithm": "xgboost_classifier", "params": {"n_estimators": 20}}],
        compute_backend="auto",
    )
    response = client.post("/api/v1/ml/validate", json=payload)
    assert response.status_code == 409, response.text
    assert response.json()["code"] == "gpu_unavailable"
    # Restore the default preference for the shared in-memory app.
    client.put(
        "/api/v1/compute/settings",
        json={"compute_backend": "auto", "fallback_to_cpu": True},
    )
