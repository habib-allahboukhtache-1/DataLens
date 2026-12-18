"""API-level tests for the ML Laboratory endpoints and persistence."""

import hashlib
import json
import math
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.repositories.dataset_repository import DatasetRepository
from tests.ml_helpers import (
    classification_payload,
    make_classification_frame,
    make_regression_frame,
    make_settings,
    regression_payload,
    upload_frame,
)

CLASSIFICATION_ALGORITHMS = [
    "logistic_regression",
    "decision_tree_classifier",
    "random_forest_classifier",
    "knn_classifier",
    "svc_classifier",
    "xgboost_classifier",
]
REGRESSION_ALGORITHMS = [
    "linear_regression",
    "ridge_regression",
    "decision_tree_regressor",
    "random_forest_regressor",
    "knn_regressor",
    "svr_regressor",
    "xgboost_regressor",
]


def create_experiment(client, payload):
    response = client.post("/api/v1/ml/experiments", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def run_experiment(client, experiment_id):
    response = client.post(f"/api/v1/ml/experiments/{experiment_id}/run")
    assert response.status_code == 202, response.text
    return response.json()


def test_catalog_lists_algorithms_metrics_and_limits(client):
    response = client.get("/api/v1/ml/catalog")
    assert response.status_code == 200
    data = response.json()
    tasks = {task["task_type"]: task for task in data["tasks"]}
    assert set(tasks) == {"classification", "regression"}
    cls = tasks["classification"]
    reg = tasks["regression"]
    assert [a["algorithm"] for a in cls["algorithms"]] == CLASSIFICATION_ALGORITHMS
    assert [a["algorithm"] for a in reg["algorithms"]] == REGRESSION_ALGORITHMS
    assert [m["key"] for m in cls["metrics"]] == [
        "accuracy",
        "f1_macro",
        "f1_weighted",
        "precision_macro",
        "precision_weighted",
        "recall_macro",
        "recall_weighted",
    ]
    assert [m["key"] for m in reg["metrics"]] == ["r2", "mae", "rmse", "mse"]
    directions = {m["key"]: m["direction"] for m in reg["metrics"]}
    assert directions == {"r2": "higher", "mae": "lower", "rmse": "lower", "mse": "lower"}
    for algorithm in cls["algorithms"] + reg["algorithms"]:
        assert algorithm["label"]
        assert algorithm["description"]
        assert algorithm["params"]
        param_names = {p["name"] for p in algorithm["params"]}
        assert set(algorithm["defaults"]) == param_names
    assert data["defaults"]["split"] == {
        "test_size": 0.2,
        "random_seed": 42,
        "stratify": True,
    }
    assert data["defaults"]["preprocessing"]["numerical"]["missing_strategy"] == "mean"
    assert data["defaults"]["preprocessing"]["numerical"]["scaling"] == "standard"
    assert data["defaults"]["preprocessing"]["categorical"]["encoding"] == "onehot"
    limits = data["limits"]
    assert limits["max_models_per_experiment"] == 6
    assert limits["max_rows"] == 100_000
    assert limits["predictions_default_page_size"] == 25
    assert limits["predictions_max_page_size"] == 200


def test_validate_endpoint_valid_invalid_and_unknown_dataset(client):
    dataset = upload_frame(client, make_classification_frame())
    payload = classification_payload(dataset_id=dataset["id"])

    response = client.post("/api/v1/ml/validate", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is True
    assert data["errors"] == []
    assert data["split"]["train_rows"] + data["split"]["test_rows"] == 90
    assert data["target"]["kind"] == "categorical"
    assert len(data["features"]) == 3

    invalid = classification_payload(dataset_id=dataset["id"], target_column="nope")
    response = client.post("/api/v1/ml/validate", json=invalid)
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False
    assert any("does not exist" in message for message in data["errors"])
    assert data["split"] is None

    missing_dataset = classification_payload(dataset_id="does-not-exist")
    response = client.post("/api/v1/ml/validate", json=missing_dataset)
    assert response.status_code == 404
    assert response.json()["code"] == "dataset_not_found"

    bad_schema = classification_payload(dataset_id=dataset["id"], task_type="clustering")
    response = client.post("/api/v1/ml/validate", json=bad_schema)
    assert response.status_code == 422


def test_create_persists_pending_experiment_and_lists_it(client):
    dataset = upload_frame(client, make_classification_frame())
    payload = classification_payload(
        dataset_id=dataset["id"],
        name="  Purchases classifier  ",
        algorithms=[
            {"algorithm": "logistic_regression", "params": {"C": 0.5}},
            {"algorithm": "knn_classifier", "params": {}},
        ],
    )
    created = create_experiment(client, payload)
    experiment_id = created["id"]
    assert created["name"] == "Purchases classifier"
    assert created["status"] == "created"
    assert created["task_type"] == "classification"
    assert created["split_summary"]["total_rows"] == 90
    assert created["split"] == payload["split"]
    assert created["preprocessing"]["numerical"]["missing_strategy"] == "mean"
    assert [model["status"] for model in created["models"]] == ["pending", "pending"]
    assert created["models"][0]["config"]["params"] == {"C": 0.5, "max_iter": 1000}
    assert created["models"][0]["display_name"] == "Logistic Regression"
    assert created["models"][1]["config"]["params"] == {
        "n_neighbors": 5,
        "weights": "uniform",
    }
    assert [item["algorithm"] for item in created["algorithms"]] == [
        "logistic_regression",
        "knn_classifier",
    ]

    listed = client.get("/api/v1/ml/experiments")
    assert listed.status_code == 200
    items = listed.json()
    assert [item["id"] for item in items] == [experiment_id]
    assert items[0]["model_count"] == 2
    assert items[0]["succeeded_models"] == 0

    detail = client.get(f"/api/v1/ml/experiments/{experiment_id}")
    assert detail.status_code == 200
    assert detail.json()["id"] == experiment_id

    status = client.get(f"/api/v1/ml/experiments/{experiment_id}/status")
    assert status.status_code == 200
    status_data = status.json()
    assert status_data["status"] == "created"
    assert status_data["total_models"] == 2
    assert status_data["pending_models"] == 2
    assert status_data["completed_models"] == 0
    assert status_data["progress_fraction"] == 0.0
    assert [m["status"] for m in status_data["models"]] == ["pending", "pending"]


def test_create_rejects_invalid_configuration_with_explanation(client):
    dataset = upload_frame(client, make_classification_frame())
    payload = classification_payload(
        dataset_id=dataset["id"], target_column="label", feature_columns=["x1", "label", "ghost"]
    )
    response = client.post("/api/v1/ml/experiments", json=payload)
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "invalid_experiment_config"
    assert "cannot also be used as a feature" in body["detail"]
    assert "ghost" in body["detail"]
    assert client.get("/api/v1/ml/experiments").json() == []

    unknown = classification_payload(dataset_id="missing-dataset")
    response = client.post("/api/v1/ml/experiments", json=unknown)
    assert response.status_code == 404
    assert response.json()["code"] == "dataset_not_found"


def test_classification_experiment_end_to_end(client):
    df = make_classification_frame(n=90, seed=7, with_missing=True)
    dataset = upload_frame(client, df)
    payload = classification_payload(
        dataset_id=dataset["id"],
        name="Churn classification",
        algorithms=[
            {"algorithm": "logistic_regression", "params": {}},
            {"algorithm": "decision_tree_classifier", "params": {"max_depth": 4}},
        ],
    )
    created = create_experiment(client, payload)
    experiment_id = created["id"]

    queued = run_experiment(client, experiment_id)
    assert queued["status"] == "queued"

    status = client.get(f"/api/v1/ml/experiments/{experiment_id}/status").json()
    assert status["status"] == "completed"
    assert status["completed_models"] == 2
    assert status["succeeded_models"] == 2
    assert status["failed_models"] == 0
    assert status["pending_models"] == 0
    assert status["progress_fraction"] == 1.0
    assert status["started_at"] is not None and status["completed_at"] is not None
    assert all(m["status"] == "succeeded" for m in status["models"])
    assert all(m["duration_ms"] is not None for m in status["models"])

    detail = client.get(f"/api/v1/ml/experiments/{experiment_id}").json()
    assert detail["status"] == "completed"
    assert detail["split_summary"]["test_rows"] == 23
    models = detail["models"]
    assert len(models) == 2
    for model in models:
        assert model["status"] == "succeeded"
        assert model["error"] is None
        assert model["artifact_filename"] == f"{model['model_id']}.joblib"
        assert model["metrics"]["accuracy"] is not None
        assert 0 <= model["metrics"]["accuracy"] <= 1
        assert model["train_rows"] == 67 and model["test_rows"] == 23
        assert model["classes"] == ["no", "yes"]
        assert model["confusion_matrix"]["labels"] == ["no", "yes"]
        assert model["classification_report"]["macro avg"]["support"] == 23
        assert model["error_distribution"]["kind"] == "class_errors"

    results = client.get(f"/api/v1/ml/experiments/{experiment_id}/results").json()
    assert results["primary_metric"] == "accuracy"
    assert results["metric_direction"] == "higher"
    assert results["split"]["test_rows"] == 23
    assert results["best_model_id"] == results["comparison"][0]["model_id"]
    assert results["comparison"][0]["rank"] == 1
    assert [row["rank"] for row in results["comparison"]] == [1, 2]
    assert "not a universal best model" in results["best_model_note"]
    assert "held-out test set" in results["best_model_note"]
    for row in results["comparison"]:
        assert set(row["metrics"]) >= {
            "accuracy",
            "f1_macro",
            "f1_weighted",
            "precision_macro",
            "recall_macro",
        }
        assert row["value"] == row["metrics"]["accuracy"]

    f1_results = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/results",
        params={"primary_metric": "f1_macro"},
    ).json()
    assert f1_results["primary_metric"] == "f1_macro"
    assert all(
        row["value"] == row["metrics"]["f1_macro"] for row in f1_results["comparison"]
    )
    assert [row["rank"] for row in f1_results["comparison"]] == [1, 2]

    bad_metric = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/results",
        params={"primary_metric": "r2"},
    )
    assert bad_metric.status_code == 400
    assert bad_metric.json()["code"] == "invalid_primary_metric"

    model_id = models[0]["model_id"]
    predictions = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/predictions",
        params={"model_id": model_id, "page": 1, "page_size": 5},
    )
    assert predictions.status_code == 200
    page = predictions.json()
    assert page["total"] == 23
    assert page["filtered_total"] == 23
    assert page["page"] == 1 and page["page_size"] == 5
    assert page["total_pages"] == 5
    assert len(page["rows"]) == 5
    assert page["only_incorrect"] is False
    assert page["stats"]["total"] == 23
    assert page["stats"]["correct"] + page["stats"]["incorrect"] == 23
    assert page["stats"]["accuracy"] == pytest.approx(
        page["stats"]["correct"] / 23, abs=1e-4
    )
    assert page["target_column"] == "label"
    assert page["classes"] == ["no", "yes"]
    first_row = page["rows"][0]
    assert set(first_row) == {
        "index",
        "actual",
        "predicted",
        "correct",
        "probabilities",
        "residual",
        "abs_error",
    }
    assert first_row["probabilities"] is not None
    assert set(first_row["probabilities"]) == {"no", "yes"}
    assert first_row["correct"] == (first_row["actual"] == first_row["predicted"])

    page_two = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/predictions",
        params={"model_id": model_id, "page": 2, "page_size": 5},
    ).json()
    assert page_two["page"] == 2
    first_indices = {row["index"] for row in page["rows"]}
    second_indices = {row["index"] for row in page_two["rows"]}
    assert first_indices.isdisjoint(second_indices)
    assert page_two["rows"][0]["index"] > page["rows"][0]["index"]

    # Requesting a page past the end clamps to the last page.
    clamped = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/predictions",
        params={"model_id": model_id, "page": 999, "page_size": 5},
    ).json()
    assert clamped["page"] == 5
    assert len(clamped["rows"]) == 3

    incorrect = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/predictions",
        params={"model_id": model_id, "page": 1, "page_size": 200, "only_incorrect": True},
    ).json()
    assert incorrect["only_incorrect"] is True
    assert incorrect["filtered_total"] == page["stats"]["incorrect"]
    assert incorrect["total"] == 23
    assert all(row["correct"] is False for row in incorrect["rows"])
    assert len(incorrect["rows"]) == incorrect["filtered_total"]
    assert incorrect["total_pages"] == (1 if incorrect["filtered_total"] > 0 else 0)

    too_large = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/predictions",
        params={"model_id": model_id, "page_size": 500},
    )
    assert too_large.status_code == 422
    assert too_large.json()["code"] == "invalid_page_size"

    # Default page size comes from server settings.
    default_page = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/predictions",
        params={"model_id": model_id},
    ).json()
    assert default_page["page_size"] == 25
    assert len(default_page["rows"]) == 23
    assert default_page["total_pages"] == 1

    model_detail = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/models/{model_id}"
    ).json()
    assert model_detail["artifact_available"] is True
    assert model_detail["task_type"] == "classification"
    assert model_detail["target_column"] == "label"
    assert model_detail["feature_columns"] == ["x1", "x2", "category"]
    assert model_detail["numeric_columns"] == ["x1", "x2"]
    assert model_detail["categorical_columns"] == ["category"]
    assert model_detail["metrics"]["accuracy"] is not None

    prediction = client.post(
        f"/api/v1/ml/experiments/{experiment_id}/models/{model_id}/predict",
        json={
            "rows": [
                {"x1": 1.2, "x2": -0.4, "category": "red"},
                {"x1": None, "x2": 0.3, "category": "brand-new-category"},
            ]
        },
    )
    assert prediction.status_code == 200
    predicted = prediction.json()
    assert predicted["task_type"] == "classification"
    assert predicted["experiment_id"] == experiment_id
    assert predicted["model_id"] == model_id
    assert len(predicted["predictions"]) == 2
    for item in predicted["predictions"]:
        assert item["predicted_class"] in ("no", "yes")
        assert set(item["probabilities"]) == {"no", "yes"}
        assert sum(item["probabilities"].values()) == pytest.approx(1.0, abs=1e-3)

    invalid_input = client.post(
        f"/api/v1/ml/experiments/{experiment_id}/models/{model_id}/predict",
        json={"rows": [{"x1": "bad", "x2": 1.0, "category": "red", "extra": 2}]},
    )
    assert invalid_input.status_code == 422
    body = invalid_input.json()
    assert body["code"] == "invalid_prediction_input"
    assert "unknown column(s) extra" in body["detail"]
    assert "'x1' must be a number or null" in body["detail"]

    empty_input = client.post(
        f"/api/v1/ml/experiments/{experiment_id}/models/{model_id}/predict",
        json={"rows": []},
    )
    assert empty_input.status_code == 422

    rerun = client.post(f"/api/v1/ml/experiments/{experiment_id}/run")
    assert rerun.status_code == 409
    assert rerun.json()["code"] == "experiment_already_run"

    assert client.get("/api/v1/ml/experiments/unknown-id").status_code == 404
    assert (
        client.get("/api/v1/ml/experiments/unknown-id/results").json()["code"]
        == "experiment_not_found"
    )
    missing_model = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/models/unknown-model"
    )
    assert missing_model.status_code == 404
    assert missing_model.json()["code"] == "model_not_found"


def test_regression_experiment_end_to_end(client):
    df = make_regression_frame(n=90, seed=11, with_missing=True)
    dataset = upload_frame(client, df)
    payload = regression_payload(
        dataset_id=dataset["id"],
        name="Price regression",
        algorithms=[
            {"algorithm": "linear_regression", "params": {}},
            {"algorithm": "ridge_regression", "params": {"alpha": 0.5}},
        ],
    )
    created = create_experiment(client, payload)
    experiment_id = created["id"]
    run_experiment(client, experiment_id)

    status = client.get(f"/api/v1/ml/experiments/{experiment_id}/status").json()
    assert status["status"] == "completed"
    assert status["succeeded_models"] == 2

    results = client.get(f"/api/v1/ml/experiments/{experiment_id}/results").json()
    assert results["primary_metric"] == "r2"
    assert results["metric_direction"] == "higher"
    assert results["task_type"] == "regression"
    assert results["best_model_id"] == results["comparison"][0]["model_id"]
    assert results["comparison"][0]["rank"] == 1
    for row in results["comparison"]:
        assert set(row["metrics"]) == {"r2", "mae", "rmse", "mse"}
        assert row["metrics"]["rmse"] == pytest.approx(
            math.sqrt(row["metrics"]["mse"]), abs=1e-4
        )
        assert row["value"] == row["metrics"]["r2"]

    mae_results = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/results",
        params={"primary_metric": "mae"},
    ).json()
    assert mae_results["primary_metric"] == "mae"
    assert mae_results["metric_direction"] == "lower"
    assert all(row["value"] == row["metrics"]["mae"] for row in mae_results["comparison"])
    assert mae_results["comparison"][0]["rank"] == 1
    assert "lower is better" in mae_results["best_model_note"]

    detail = client.get(f"/api/v1/ml/experiments/{experiment_id}").json()
    model_id = detail["models"][0]["model_id"]
    model = detail["models"][0]
    assert model["classification_report"] is None
    assert model["confusion_matrix"] is None
    assert model["error_distribution"]["kind"] == "residual_histogram"
    assert sum(model["error_distribution"]["counts"]) == 23

    page = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/predictions",
        params={"model_id": model_id, "page": 1, "page_size": 10},
    ).json()
    assert page["task_type"] == "regression"
    assert page["total"] == 23
    assert page["stats"]["total"] == 23
    assert page["stats"]["mean_absolute_error"] is not None
    assert page["stats"]["max_absolute_error"] is not None
    assert page["error_distribution"]["kind"] == "residual_histogram"
    assert "correct" not in page["stats"]
    row = page["rows"][0]
    assert row["correct"] is None
    assert row["probabilities"] is None
    assert row["residual"] == pytest.approx(row["actual"] - row["predicted"], abs=1e-4)
    assert row["abs_error"] == pytest.approx(abs(row["residual"]), abs=1e-4)

    # only_incorrect is classification-only and is ignored for regression.
    ignored_filter = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/predictions",
        params={"model_id": model_id, "only_incorrect": True},
    ).json()
    assert ignored_filter["only_incorrect"] is False
    assert ignored_filter["filtered_total"] == 23

    prediction = client.post(
        f"/api/v1/ml/experiments/{experiment_id}/models/{model_id}/predict",
        json={"rows": [{"x1": 1.0, "x2": None, "category": "a"}]},
    )
    assert prediction.status_code == 200
    item = prediction.json()["predictions"][0]
    assert prediction.json()["task_type"] == "regression"
    assert item["predicted_class"] is None
    assert item["probabilities"] is None
    assert isinstance(item["predicted_value"], float)

    model_detail = client.get(
        f"/api/v1/ml/experiments/{experiment_id}/models/{model_id}"
    ).json()
    assert model_detail["task_type"] == "regression"
    assert model_detail["numeric_columns"] == ["x1", "x2"]
    assert model_detail["categorical_columns"] == ["category"]
    assert model_detail["artifact_available"] is True


def test_failed_model_does_not_stop_other_models(tmp_path):
    settings = make_settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        df = make_classification_frame(n=12, seed=2)
        dataset = upload_frame(client, df)
        payload = classification_payload(
            dataset_id=dataset["id"],
            split={"test_size": 0.5, "random_seed": 1, "stratify": True},
            algorithms=[
                {"algorithm": "knn_classifier", "params": {"n_neighbors": 50}},
                {"algorithm": "logistic_regression", "params": {}},
            ],
        )
        created = create_experiment(client, payload)
        experiment_id = created["id"]
        run_experiment(client, experiment_id)

        status = client.get(f"/api/v1/ml/experiments/{experiment_id}/status").json()
        assert status["status"] == "completed_with_errors"
        assert status["succeeded_models"] == 1
        assert status["failed_models"] == 1
        assert status["completed_models"] == 2
        assert status["progress_fraction"] == 1.0

        detail = client.get(f"/api/v1/ml/experiments/{experiment_id}").json()
        failed_model = detail["models"][0]
        succeeded_model = detail["models"][1]
        assert failed_model["algorithm"] == "knn_classifier"
        assert failed_model["status"] == "failed"
        assert failed_model["error"] and "n_neighbors" in failed_model["error"]
        assert failed_model["metrics"] is None
        assert failed_model["artifact_filename"] is None
        assert succeeded_model["status"] == "succeeded"
        assert succeeded_model["metrics"]["accuracy"] is not None

        results = client.get(f"/api/v1/ml/experiments/{experiment_id}/results").json()
        assert results["status"] == "completed_with_errors"
        assert results["best_model_id"] == succeeded_model["model_id"]
        assert results["comparison"][0]["model_id"] == succeeded_model["model_id"]
        last = results["comparison"][-1]
        assert last["model_id"] == failed_model["model_id"]
        assert last["rank"] is None and last["value"] is None and last["status"] == "failed"

        predictions = client.get(
            f"/api/v1/ml/experiments/{experiment_id}/predictions",
            params={"model_id": failed_model["model_id"]},
        )
        assert predictions.status_code == 409
        assert predictions.json()["code"] == "model_not_ready"

        failed_detail = client.get(
            f"/api/v1/ml/experiments/{experiment_id}/models/{failed_model['model_id']}"
        ).json()
        assert failed_detail["artifact_available"] is False

        predict_failed = client.post(
            f"/api/v1/ml/experiments/{experiment_id}/models/{failed_model['model_id']}/predict",
            json={"rows": [{"x1": 1.0, "x2": 1.0, "category": "red"}]},
        )
        assert predict_failed.status_code == 409
        assert predict_failed.json()["code"] == "model_not_ready"

        # Artifacts exist only for the succeeded model.
        experiment_dir = settings.ml_artifacts_dir / experiment_id
        assert (experiment_dir / f"{succeeded_model['model_id']}.joblib").is_file()
        assert not (experiment_dir / f"{failed_model['model_id']}.joblib").exists()


def test_all_models_failing_marks_experiment_failed_and_allows_retry(tmp_path):
    settings = make_settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        df = make_classification_frame(n=12, seed=2)
        dataset = upload_frame(client, df)
        payload = classification_payload(
            dataset_id=dataset["id"],
            split={"test_size": 0.5, "random_seed": 1, "stratify": True},
            algorithms=[{"algorithm": "knn_classifier", "params": {"n_neighbors": 50}}],
        )
        created = create_experiment(client, payload)
        experiment_id = created["id"]
        run_experiment(client, experiment_id)

        status = client.get(f"/api/v1/ml/experiments/{experiment_id}/status").json()
        assert status["status"] == "failed"
        assert status["failed_models"] == 1
        assert status["error"] and "All selected models failed" in status["error"]

        results = client.get(f"/api/v1/ml/experiments/{experiment_id}/results").json()
        assert results["status"] == "failed"
        assert results["best_model_id"] is None
        assert "No trained model" in results["best_model_note"]
        assert results["comparison"][0]["rank"] is None

        # Failed experiments can be retried; artifacts are cleared first.
        retried = client.post(f"/api/v1/ml/experiments/{experiment_id}/run")
        assert retried.status_code == 202
        assert retried.json()["status"] == "queued"
        assert all(model["status"] == "pending" for model in retried.json()["models"])
        again = client.get(f"/api/v1/ml/experiments/{experiment_id}/status").json()
        assert again["status"] == "failed"
        assert again["failed_models"] == 1
        experiment_dir = settings.ml_artifacts_dir / experiment_id
        assert not experiment_dir.exists() or list(experiment_dir.iterdir()) == []


def test_training_budget_skips_remaining_models(tmp_path):
    settings = make_settings(tmp_path, ml_max_training_seconds=0.0)
    with TestClient(create_app(settings)) as client:
        dataset = upload_frame(client, make_classification_frame(n=40))
        payload = classification_payload(
            dataset_id=dataset["id"],
            algorithms=[
                {"algorithm": "logistic_regression", "params": {}},
                {"algorithm": "decision_tree_classifier", "params": {}},
            ],
        )
        experiment_id = create_experiment(client, payload)["id"]
        run_experiment(client, experiment_id)
        detail = client.get(f"/api/v1/ml/experiments/{experiment_id}").json()
        assert detail["status"] == "failed"
        assert all(model["status"] == "failed" for model in detail["models"])
        assert all("training budget" in model["error"] for model in detail["models"])
        assert detail["error"] and "All selected models failed" in detail["error"]


def test_missing_dataset_file_marks_experiment_failed(tmp_path):
    settings = make_settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        dataset = upload_frame(client, make_classification_frame(n=40))
        payload = classification_payload(dataset_id=dataset["id"])
        experiment_id = create_experiment(client, payload)["id"]
        # Remove the stored CSV after the experiment was created.
        record = DatasetRepository(settings.database_path).get(dataset["id"])
        assert record is not None
        stored_path = settings.datasets_dir / record.stored_filename
        assert stored_path.is_file()
        stored_path.unlink()

        response = client.post(f"/api/v1/ml/experiments/{experiment_id}/run")
        assert response.status_code == 202
        status = client.get(f"/api/v1/ml/experiments/{experiment_id}/status").json()
        assert status["status"] == "failed"
        assert "dataset file is missing" in status["error"].lower()
        assert status["failed_models"] == 1
        assert status["models"][0]["status"] == "failed"
        assert status["models"][0]["error"]


def test_corrupted_or_missing_artifacts_are_handled_gracefully(tmp_path):
    settings = make_settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        dataset = upload_frame(client, make_classification_frame(n=60))
        payload = classification_payload(
            dataset_id=dataset["id"],
            algorithms=[
                {"algorithm": "logistic_regression", "params": {}},
                {"algorithm": "decision_tree_classifier", "params": {"max_depth": 3}},
            ],
        )
        experiment_id = create_experiment(client, payload)["id"]
        run_experiment(client, experiment_id)
        models = client.get(f"/api/v1/ml/experiments/{experiment_id}").json()["models"]
        model_one, model_two = models[0]["model_id"], models[1]["model_id"]
        experiment_dir = settings.ml_artifacts_dir / experiment_id

        # 1) Missing predictions artifact.
        (experiment_dir / f"{model_one}.predictions.json").unlink()
        response = client.get(
            f"/api/v1/ml/experiments/{experiment_id}/predictions",
            params={"model_id": model_one},
        )
        assert response.status_code == 409
        assert response.json()["code"] == "artifact_unavailable"
        assert "missing" in response.json()["detail"].lower()

        # 2) Corrupted predictions artifact.
        (experiment_dir / f"{model_two}.predictions.json").write_text(
            "{broken json", encoding="utf-8"
        )
        response = client.get(
            f"/api/v1/ml/experiments/{experiment_id}/predictions",
            params={"model_id": model_two},
        )
        assert response.status_code == 409
        assert response.json()["code"] == "artifact_unavailable"

        # 3) Wrong model identity inside the artifact.
        other_predictions = {
            "experiment_id": experiment_id,
            "model_id": model_one,
            "task_type": "classification",
            "rows": [],
        }
        (experiment_dir / f"{model_two}.predictions.json").write_text(
            json.dumps(other_predictions), encoding="utf-8"
        )
        response = client.get(
            f"/api/v1/ml/experiments/{experiment_id}/predictions",
            params={"model_id": model_two},
        )
        assert response.status_code == 409
        assert "does not match" in response.json()["detail"]

        # 4) Structurally corrupted prediction rows.
        other_predictions["model_id"] = model_two
        other_predictions["rows"] = [{"index": "oops"}]
        (experiment_dir / f"{model_two}.predictions.json").write_text(
            json.dumps(other_predictions), encoding="utf-8"
        )
        response = client.get(
            f"/api/v1/ml/experiments/{experiment_id}/predictions",
            params={"model_id": model_two},
        )
        assert response.status_code == 409
        assert response.json()["code"] == "artifact_unavailable"

        # 5) Corrupted model artifact.
        (experiment_dir / f"{model_one}.joblib").write_bytes(b"garbage")
        detail = client.get(
            f"/api/v1/ml/experiments/{experiment_id}/models/{model_one}"
        ).json()
        assert detail["artifact_available"] is True  # file exists; corruption found on load
        response = client.post(
            f"/api/v1/ml/experiments/{experiment_id}/models/{model_one}/predict",
            json={"rows": [{"x1": 0.5, "x2": 0.5, "category": "red"}]},
        )
        assert response.status_code == 409
        assert response.json()["code"] == "artifact_unavailable"

        # 6) Missing model artifact.
        (experiment_dir / f"{model_two}.joblib").unlink()
        detail = client.get(
            f"/api/v1/ml/experiments/{experiment_id}/models/{model_two}"
        ).json()
        assert detail["artifact_available"] is False
        response = client.post(
            f"/api/v1/ml/experiments/{experiment_id}/models/{model_two}/predict",
            json={"rows": [{"x1": 0.5, "x2": 0.5, "category": "red"}]},
        )
        assert response.status_code == 409
        assert response.json()["code"] == "artifact_unavailable"

        # 7) Model slots are bound to their experiment: another experiment's model id is not found.
        other_payload = classification_payload(dataset_id=dataset["id"])
        other_experiment = create_experiment(client, other_payload)
        response = client.get(
            f"/api/v1/ml/experiments/{other_experiment['id']}/predictions",
            params={"model_id": model_one},
        )
        assert response.status_code == 404
        assert response.json()["code"] == "model_not_found"
        response = client.post(
            f"/api/v1/ml/experiments/{other_experiment['id']}/models/{model_one}/predict",
            json={"rows": [{"x1": 0.5, "x2": 0.5, "category": "red"}]},
        )
        assert response.status_code == 404
        assert response.json()["code"] == "model_not_found"


def test_invalid_prediction_inputs_return_422(client):
    dataset = upload_frame(client, make_regression_frame(n=60))
    payload = regression_payload(dataset_id=dataset["id"])
    experiment_id = create_experiment(client, payload)["id"]
    run_experiment(client, experiment_id)
    model_id = client.get(f"/api/v1/ml/experiments/{experiment_id}").json()["models"][0][
        "model_id"
    ]
    url = f"/api/v1/ml/experiments/{experiment_id}/models/{model_id}/predict"

    too_many = client.post(
        url,
        json={"rows": [{"x1": 1.0, "x2": 2.0, "category": "a"}] * 201},
    )
    assert too_many.status_code == 422
    assert too_many.json()["code"] == "too_many_rows"

    non_finite = client.post(
        url,
        json={"rows": [{"x1": 1.0, "x2": 2.0, "category": "a"}], "unexpected": True},
    )
    assert non_finite.status_code == 422  # schema extra="forbid"

    non_scalar = client.post(
        url,
        json={"rows": [{"x1": 1.0, "x2": 2.0, "category": ["a", "b"]}]},
    )
    assert non_scalar.status_code == 422
    assert non_scalar.json()["code"] == "invalid_prediction_input"
    assert "single value" in non_scalar.json()["detail"]

    bool_numeric = client.post(
        url,
        json={"rows": [{"x1": True, "x2": 2.0, "category": "a"}]},
    )
    assert bool_numeric.status_code == 422
    assert "'x1' must be a number or null" in bool_numeric.json()["detail"]


def test_training_leaves_source_dataset_untouched_and_artifacts_separate(tmp_path):
    settings = make_settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        df = make_classification_frame(n=60)
        dataset = upload_frame(client, df)
        record = DatasetRepository(settings.database_path).get(dataset["id"])
        assert record is not None
        stored_path = settings.datasets_dir / record.stored_filename
        hash_before = hashlib.sha256(stored_path.read_bytes()).hexdigest()
        mtime_before = stored_path.stat().st_mtime_ns

        payload = classification_payload(dataset_id=dataset["id"])
        experiment_id = create_experiment(client, payload)["id"]
        run_experiment(client, experiment_id)
        assert (
            client.get(f"/api/v1/ml/experiments/{experiment_id}/status").json()["status"]
            == "completed"
        )

        assert hashlib.sha256(stored_path.read_bytes()).hexdigest() == hash_before
        assert stored_path.stat().st_mtime_ns == mtime_before
        detail = client.get(f"/api/v1/datasets/{dataset['id']}").json()
        assert detail["row_count"] == 60
        assert [column["name"] for column in detail["columns"]] == [
            "x1",
            "x2",
            "category",
            "label",
        ]

        # No model artifacts were written into the datasets directory.
        dataset_files = sorted(path.name for path in settings.datasets_dir.iterdir())
        assert dataset_files == [record.stored_filename]
        # Artifacts live in their own directory, scoped by experiment id.
        artifact_dir = settings.ml_artifacts_dir / experiment_id
        model_id = detail_model_id = client.get(
            f"/api/v1/ml/experiments/{experiment_id}"
        ).json()["models"][0]["model_id"]
        assert (artifact_dir / f"{model_id}.joblib").is_file()
        assert (artifact_dir / f"{model_id}.predictions.json").is_file()
        assert detail_model_id == model_id

        # SQLite stores lightweight metadata + metrics only, never prediction arrays.
        with sqlite3.connect(settings.database_path) as conn:
            model_columns = {
                row[1] for row in conn.execute("PRAGMA table_info(ml_models)")
            }
            row = conn.execute(
                "SELECT * FROM ml_models WHERE id = ?", (model_id,)
            ).fetchone()
            experiment_row = conn.execute(
                "SELECT * FROM ml_experiments WHERE id = ?", (experiment_id,)
            ).fetchone()
        assert not any("prediction" in column for column in model_columns)
        assert "predictions" not in " ".join(str(value) for value in row)
        assert "predictions" not in " ".join(str(value) for value in experiment_row)
        stored_predictions = json.loads(
            (artifact_dir / f"{model_id}.predictions.json").read_text(encoding="utf-8")
        )
        assert len(stored_predictions["rows"]) == 15


def test_experiments_survive_app_restart(tmp_path):
    settings = make_settings(tmp_path)
    df = make_classification_frame(n=60, seed=5)
    with TestClient(create_app(settings)) as first_client:
        dataset = upload_frame(first_client, df)
        payload = classification_payload(dataset_id=dataset["id"])
        experiment_id = create_experiment(first_client, payload)["id"]
        run_experiment(first_client, experiment_id)
        before_detail = first_client.get(
            f"/api/v1/ml/experiments/{experiment_id}"
        ).json()
        model_id = before_detail["models"][0]["model_id"]
        before_results = first_client.get(
            f"/api/v1/ml/experiments/{experiment_id}/results"
        ).json()
        before_predictions = first_client.get(
            f"/api/v1/ml/experiments/{experiment_id}/predictions",
            params={"model_id": model_id, "page_size": 5},
        ).json()
        before_predict = first_client.post(
            f"/api/v1/ml/experiments/{experiment_id}/models/{model_id}/predict",
            json={"rows": [{"x1": 0.2, "x2": -0.1, "category": "red"}]},
        ).json()

    # New app instance over the same database and artifact directory.
    with TestClient(create_app(settings)) as second_client:
        listed = second_client.get("/api/v1/ml/experiments").json()
        assert [item["id"] for item in listed] == [experiment_id]
        assert listed[0]["status"] == "completed"
        detail = second_client.get(f"/api/v1/ml/experiments/{experiment_id}").json()
        assert detail["models"][0]["metrics"] == before_detail["models"][0]["metrics"]
        assert detail["split_summary"] == before_detail["split_summary"]
        results = second_client.get(
            f"/api/v1/ml/experiments/{experiment_id}/results"
        ).json()
        assert results == before_results
        predictions = second_client.get(
            f"/api/v1/ml/experiments/{experiment_id}/predictions",
            params={"model_id": model_id, "page_size": 5},
        ).json()
        assert predictions == before_predictions
        predict = second_client.post(
            f"/api/v1/ml/experiments/{experiment_id}/models/{model_id}/predict",
            json={"rows": [{"x1": 0.2, "x2": -0.1, "category": "red"}]},
        ).json()
        assert predict == before_predict


def test_run_conflicts_while_experiment_is_queued_or_running(client):
    dataset = upload_frame(client, make_classification_frame(n=40))
    created = create_experiment(client, classification_payload(dataset_id=dataset["id"]))
    experiment_id = created["id"]
    repository = client.app.state.ml_service._repo
    for active_status in ("queued", "running"):
        repository.update_experiment(experiment_id, status=active_status)
        response = client.post(f"/api/v1/ml/experiments/{experiment_id}/run")
        assert response.status_code == 409
        assert response.json()["code"] == "experiment_already_running"
    # A completed experiment cannot be re-run either.
    repository.update_experiment(experiment_id, status="completed")
    response = client.post(f"/api/v1/ml/experiments/{experiment_id}/run")
    assert response.status_code == 409
    assert response.json()["code"] == "experiment_already_run"
    # Unknown experiments still 404.
    assert client.post("/api/v1/ml/experiments/nope/run").status_code == 404


def test_uploaded_dataset_is_visible_to_ml_and_cleaning_still_works(tmp_path):
    """Ensure ML additions do not break the existing cleaning flow."""
    settings = make_settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        dataset = upload_frame(client, make_classification_frame(n=40))
        # Existing cleaning endpoint still validates.
        pipeline = [
            {
                "id": "op1",
                "type": "drop_columns",
                "columns": ["category"],
                "config": {},
            }
        ]
        validation = client.post(
            f"/api/v1/datasets/{dataset['id']}/cleaning/validate",
            json={"operations": pipeline},
        )
        assert validation.status_code == 200
        assert validation.json()["valid"] is True
        # The source dataset still exists and has its original columns.
        detail = client.get(f"/api/v1/datasets/{dataset['id']}").json()
        assert [c["name"] for c in detail["columns"]] == [
            "x1",
            "x2",
            "category",
            "label",
        ]
