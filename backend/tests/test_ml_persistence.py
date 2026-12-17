"""Artifact store and SQLite repository tests (persistence, isolation, safety)."""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sklearn.linear_model import LogisticRegression

from app.models.ml import MLExperimentRecord, MLModelRecord
from app.repositories.ml_repository import MLRepository
from app.services.ml_artifacts import ArtifactError, MLArtifactStore

EXP_A = "11111111-1111-4111-8111-111111111111"
EXP_B = "22222222-2222-4222-8222-222222222222"
MODEL_A1 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
MODEL_A2 = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
MODEL_B1 = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"


def model_payload(model_id: str = MODEL_A1) -> dict:
    pipeline = LogisticRegression().fit([[0.0], [1.0]], ["no", "yes"])
    return {
        "pipeline": pipeline,
        "experiment_id": EXP_A,
        "model_id": model_id,
        "task_type": "classification",
        "target_column": "label",
        "feature_columns": ["x"],
        "numeric_columns": ["x"],
        "categorical_columns": [],
        "classes": ["no", "yes"],
    }


def predictions_payload(model_id: str = MODEL_A1) -> dict:
    return {
        "experiment_id": EXP_A,
        "model_id": model_id,
        "task_type": "classification",
        "rows": [
            {
                "index": 0,
                "actual": "no",
                "predicted": "no",
                "correct": True,
                "probabilities": {"no": 0.9, "yes": 0.1},
                "residual": None,
                "abs_error": None,
            }
        ],
    }


@pytest.fixture()
def store(tmp_path):
    return MLArtifactStore(tmp_path / "ml_artifacts")


# ------------------------------------------------------------- artifact store
def test_model_and_predictions_roundtrip(store):
    filename = store.save_model(EXP_A, MODEL_A1, model_payload())
    assert filename == f"{MODEL_A1}.joblib"
    preds_name = store.save_predictions(EXP_A, MODEL_A1, predictions_payload())
    assert preds_name == f"{MODEL_A1}.predictions.json"
    assert store.model_exists(EXP_A, MODEL_A1) is True
    assert store.model_exists(EXP_A, MODEL_A2) is False

    loaded_model = store.load_model(EXP_A, MODEL_A1)
    assert loaded_model["task_type"] == "classification"
    assert loaded_model["feature_columns"] == ["x"]
    assert list(loaded_model["pipeline"].predict([[0.0], [1.0]])) == ["no", "yes"]
    loaded_preds = store.load_predictions(EXP_A, MODEL_A1)
    assert loaded_preds["rows"][0]["probabilities"] == {"no": 0.9, "yes": 0.1}

    # No temporary files are left behind after atomic writes.
    experiment_dir = store.root / EXP_A
    assert sorted(path.name for path in experiment_dir.iterdir()) == sorted(
        [f"{MODEL_A1}.joblib", f"{MODEL_A1}.predictions.json"]
    )


def test_save_overwrites_only_its_own_artifact(store):
    store.save_model(EXP_A, MODEL_A1, model_payload(MODEL_A1))
    store.save_model(EXP_A, MODEL_A2, model_payload(MODEL_A2))
    first = store.load_model(EXP_A, MODEL_A1)
    updated_payload = model_payload(MODEL_A1)
    updated_payload["feature_columns"] = ["x", "y"]
    store.save_model(EXP_A, MODEL_A1, updated_payload)
    assert store.load_model(EXP_A, MODEL_A1)["feature_columns"] == ["x", "y"]
    # Sibling artifact untouched.
    assert store.load_model(EXP_A, MODEL_A2)["model_id"] == MODEL_A2
    assert first["model_id"] == MODEL_A1


@pytest.mark.parametrize(
    "bad_id",
    [
        "",
        "not-a-uuid",
        "../escape",
        "../../etc/passwd",
        f"{EXP_A}/../{EXP_B}",
        str(Path("/absolute")),
        "AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA",
        "11111111111141118111111111111111",
    ],
)
def test_invalid_identifiers_are_rejected(store, bad_id):
    with pytest.raises(ArtifactError):
        store.save_model(bad_id, MODEL_A1, model_payload())
    with pytest.raises(ArtifactError):
        store.save_model(EXP_A, bad_id, model_payload())
    with pytest.raises(ArtifactError):
        store.load_model(EXP_A, bad_id)
    with pytest.raises(ArtifactError):
        store.load_predictions(bad_id, MODEL_A1)
    with pytest.raises(ArtifactError):
        store.model_path(bad_id, MODEL_A1)


def test_clear_experiment_only_removes_its_own_directory(store):
    store.save_model(EXP_A, MODEL_A1, model_payload(MODEL_A1))
    store.save_predictions(EXP_A, MODEL_A1, predictions_payload(MODEL_A1))
    store.save_model(EXP_B, MODEL_B1, model_payload(MODEL_B1))
    unrelated = store.root / "keep-me.txt"
    unrelated.write_text("unrelated", encoding="utf-8")

    store.clear_experiment(EXP_A)

    assert not (store.root / EXP_A).exists()
    assert (store.root / EXP_B / f"{MODEL_B1}.joblib").is_file()
    assert unrelated.read_text(encoding="utf-8") == "unrelated"
    # Clearing again is a harmless no-op; invalid ids do not raise.
    store.clear_experiment(EXP_A)
    store.clear_experiment("../escape")


def test_delete_model_artifacts_leaves_siblings(store):
    store.save_model(EXP_A, MODEL_A1, model_payload(MODEL_A1))
    store.save_predictions(EXP_A, MODEL_A1, predictions_payload(MODEL_A1))
    store.save_model(EXP_A, MODEL_A2, model_payload(MODEL_A2))
    store.delete_model_artifacts(EXP_A, MODEL_A1)
    assert store.model_exists(EXP_A, MODEL_A1) is False
    assert not (store.root / EXP_A / f"{MODEL_A1}.predictions.json").exists()
    assert store.model_exists(EXP_A, MODEL_A2) is True


def test_missing_artifacts_raise_artifact_error(store):
    with pytest.raises(ArtifactError, match="missing"):
        store.load_model(EXP_A, MODEL_A1)
    with pytest.raises(ArtifactError, match="missing"):
        store.load_predictions(EXP_A, MODEL_A1)


def test_corrupted_model_artifacts_raise_artifact_error(store):
    experiment_dir = store.root / EXP_A
    experiment_dir.mkdir(parents=True, exist_ok=True)
    path = experiment_dir / f"{MODEL_A1}.joblib"

    path.write_bytes(b"not a joblib file")
    with pytest.raises(ArtifactError, match="corrupted"):
        store.load_model(EXP_A, MODEL_A1)

    import joblib

    joblib.dump(["not", "a", "dict"], path)
    with pytest.raises(ArtifactError, match="unexpected format"):
        store.load_model(EXP_A, MODEL_A1)

    joblib.dump({"pipeline": "something"}, path)
    with pytest.raises(ArtifactError, match="incomplete"):
        store.load_model(EXP_A, MODEL_A1)


def test_corrupted_predictions_artifacts_raise_artifact_error(store):
    experiment_dir = store.root / EXP_A
    experiment_dir.mkdir(parents=True, exist_ok=True)
    path = experiment_dir / f"{MODEL_A1}.predictions.json"

    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ArtifactError, match="corrupted"):
        store.load_predictions(EXP_A, MODEL_A1)

    path.write_text(json.dumps(["rows"]), encoding="utf-8")
    with pytest.raises(ArtifactError, match="unexpected format"):
        store.load_predictions(EXP_A, MODEL_A1)

    path.write_text(json.dumps({"rows": "bad"}), encoding="utf-8")
    with pytest.raises(ArtifactError, match="unexpected format"):
        store.load_predictions(EXP_A, MODEL_A1)


def test_predictions_write_is_valid_json_and_never_writes_nan(store):
    payload = predictions_payload()
    with pytest.raises(ValueError):
        payload["rows"][0]["probabilities"]["no"] = float("nan")
        store.save_predictions(EXP_A, MODEL_A1, payload)
    # Failed write leaves no file and no temp file behind.
    assert not (store.root / EXP_A / f"{MODEL_A1}.predictions.json").exists()
    assert not (store.root / EXP_A / f"{MODEL_A1}.predictions.json.tmp").exists()


# ------------------------------------------------------------------ repository
def make_experiment(experiment_id: str = EXP_A) -> tuple[MLExperimentRecord, list[MLModelRecord]]:
    experiment = MLExperimentRecord(
        id=experiment_id,
        name="Repo experiment",
        dataset_id="dataset-1",
        task_type="classification",
        target_column="label",
        feature_columns=["x1", "cat"],
        split_config={"test_size": 0.2, "random_seed": 42, "stratify": True},
        preprocessing_config={"numerical": {}, "categorical": {}},
        algorithms=[{"algorithm": "logistic_regression", "display_name": "Logistic Regression", "params": {}}],
        split_summary={"total_rows": 10, "usable_rows": 10},
        numeric_columns=["x1"],
        categorical_columns=["cat"],
    )
    first_model_id = MODEL_A1 if experiment_id == EXP_A else MODEL_B1
    second_model_id = (
        MODEL_A2 if experiment_id == EXP_A else "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
    )
    models = [
        MLModelRecord(
            id=first_model_id,
            experiment_id=experiment_id,
            algorithm="logistic_regression",
            display_name="Logistic Regression",
            config={"algorithm": "logistic_regression", "params": {}},
        ),
        MLModelRecord(
            id=second_model_id,
            experiment_id=experiment_id,
            algorithm="decision_tree_classifier",
            display_name="Decision Tree Classifier",
            config={"algorithm": "decision_tree_classifier", "params": {}},
        ),
    ]
    return experiment, models


@pytest.fixture()
def repo(tmp_path):
    repository = MLRepository(tmp_path / "test.db")
    repository.init()
    return repository


def test_repository_creates_and_reads_experiment_with_models(repo):
    experiment, models = make_experiment()
    repo.create_experiment(experiment, models)
    stored = repo.get_experiment(EXP_A)
    assert stored is not None
    assert stored.name == "Repo experiment"
    assert stored.status == "created"
    assert stored.feature_columns == ["x1", "cat"]
    assert stored.split_summary == {"total_rows": 10, "usable_rows": 10}
    assert stored.numeric_columns == ["x1"] and stored.categorical_columns == ["cat"]
    assert stored.created_at is not None
    assert stored.started_at is None

    loaded_models = repo.list_models(EXP_A)
    assert [m.id for m in loaded_models] == [MODEL_A1, MODEL_A2]
    assert [m.position for m in loaded_models] == [0, 1]
    assert all(m.status == "pending" for m in loaded_models)
    assert loaded_models[0].config["algorithm"] == "logistic_regression"

    listed = repo.list_experiments()
    assert [item.id for item in listed] == [EXP_A]
    assert repo.get_experiment(EXP_B) is None


def test_repository_rejects_model_from_another_experiment(repo):
    experiment, models = make_experiment()
    repo.create_experiment(experiment, models)
    assert repo.get_model(EXP_A, MODEL_A1) is not None
    assert repo.get_model(EXP_B, MODEL_A1) is None
    assert repo.get_model(EXP_A, MODEL_B1) is None


def test_repository_updates_experiment_and_models(repo):
    experiment, models = make_experiment()
    repo.create_experiment(experiment, models)
    now = datetime.now(UTC)
    repo.update_experiment(EXP_A, status="running", started_at=now)
    stored = repo.get_experiment(EXP_A)
    assert stored is not None
    assert stored.status == "running"
    assert stored.started_at is not None

    repo.update_model(
        MODEL_A1,
        status="succeeded",
        duration_ms=12.5,
        train_rows=64,
        test_rows=16,
        metrics_json=json.dumps({"accuracy": 0.9}),
        classes_json=json.dumps(["no", "yes"]),
        error_distribution_json=json.dumps({"kind": "class_errors"}),
        artifact_filename=f"{MODEL_A1}.joblib",
        completed_at=now,
    )
    repo.update_model(
        MODEL_A2,
        status="failed",
        error="boom",
        duration_ms=3.0,
        completed_at=now,
    )
    loaded = {m.id: m for m in repo.list_models(EXP_A)}
    assert loaded[MODEL_A1].status == "succeeded"
    assert loaded[MODEL_A1].metrics == {"accuracy": 0.9}
    assert loaded[MODEL_A1].classes == ["no", "yes"]
    assert loaded[MODEL_A1].train_rows == 64
    assert loaded[MODEL_A2].status == "failed"
    assert loaded[MODEL_A2].error == "boom"


def test_repository_rejects_unknown_update_fields(repo):
    experiment, models = make_experiment()
    repo.create_experiment(experiment, models)
    with pytest.raises(ValueError):
        repo.update_experiment(EXP_A, name="hacked")
    with pytest.raises(ValueError):
        repo.update_model(MODEL_A1, experiment_id=EXP_B)
    repo.update_experiment(EXP_A)  # no-op with no fields
    repo.update_model(MODEL_A1)


def test_repository_queue_transition_is_atomic_and_retryable(repo):
    experiment, models = make_experiment()
    repo.create_experiment(experiment, models)
    assert repo.try_queue_experiment(EXP_A) is True
    assert repo.get_experiment(EXP_A).status == "queued"
    assert repo.try_queue_experiment(EXP_A) is False  # already queued
    repo.update_experiment(EXP_A, status="running")
    assert repo.try_queue_experiment(EXP_A) is False
    repo.update_experiment(EXP_A, status="failed", error="nope")
    assert repo.try_queue_experiment(EXP_A) is True  # failed experiments can retry
    stored = repo.get_experiment(EXP_A)
    assert stored.status == "queued" and stored.error is None
    repo.update_experiment(EXP_A, status="completed")
    assert repo.try_queue_experiment(EXP_A) is False
    repo.update_experiment(EXP_A, status="completed_with_errors")
    assert repo.try_queue_experiment(EXP_A) is False


def test_repository_reset_models_clears_results(repo):
    experiment, models = make_experiment()
    repo.create_experiment(experiment, models)
    now = datetime.now(UTC)
    repo.update_model(
        MODEL_A1,
        status="succeeded",
        duration_ms=10.0,
        train_rows=5,
        test_rows=2,
        metrics_json=json.dumps({"accuracy": 1.0}),
        classification_report_json="{}",
        confusion_matrix_json="{}",
        classes_json='["no","yes"]',
        error_distribution_json="{}",
        artifact_filename="a.joblib",
        completed_at=now,
    )
    repo.update_model(MODEL_A2, status="failed", error="bad", duration_ms=2.0, completed_at=now)
    repo.reset_models(EXP_A)
    for model in repo.list_models(EXP_A):
        assert model.status == "pending"
        assert model.duration_ms is None
        assert model.train_rows is None and model.test_rows is None
        assert model.metrics is None
        assert model.classification_report is None
        assert model.confusion_matrix is None
        assert model.classes is None
        assert model.error_distribution is None
        assert model.error is None
        assert model.artifact_filename is None
        assert model.completed_at is None


def test_repository_data_persists_across_instances(tmp_path):
    db_path = tmp_path / "persist.db"
    first = MLRepository(db_path)
    first.init()
    experiment, models = make_experiment()
    first.create_experiment(experiment, models)
    second = MLRepository(db_path)
    second.init()
    assert second.get_experiment(EXP_A) is not None
    assert len(second.list_models(EXP_A)) == 2
    # Creating a second experiment for the same dataset is allowed.
    other, other_models = make_experiment(EXP_B)
    second.create_experiment(other, other_models)
    assert len(second.list_experiments()) == 2


def test_predictions_are_not_stored_in_sqlite(tmp_path):
    database_path = tmp_path / "test.db"
    repository = MLRepository(database_path)
    repository.init()
    experiment, models = make_experiment()
    repository.create_experiment(experiment, models)
    with sqlite3.connect(database_path) as conn:
        experiment_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(ml_experiments)")
        }
        model_columns = {row[1] for row in conn.execute("PRAGMA table_info(ml_models)")}
    assert "predictions_json" not in model_columns
    assert "predictions" not in experiment_columns
    assert {"metrics_json", "confusion_matrix_json", "artifact_filename"} <= model_columns
    assert not any("prediction" in column for column in model_columns)
