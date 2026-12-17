"""Engine-level tests for every classification and regression algorithm."""

import numpy as np
import polars as pl
import pytest
from pydantic import ValidationError
from sklearn.exceptions import NotFittedError

from app.engines.ml.engine import MLExperimentEngine
from app.engines.ml.schemas import ExperimentConfig
from app.engines.ml.training import build_estimator
from tests.ml_helpers import (
    classification_payload,
    make_classification_frame,
    make_regression_frame,
    make_settings,
    regression_payload,
)

CLASSIFICATION_ALGORITHMS = [
    ("logistic_regression", {}),
    ("decision_tree_classifier", {"max_depth": 5}),
    ("random_forest_classifier", {"n_estimators": 25}),
    ("knn_classifier", {"n_neighbors": 5}),
    ("svc_classifier", {"C": 1.0}),
]

REGRESSION_ALGORITHMS = [
    ("linear_regression", {}),
    ("ridge_regression", {"alpha": 1.0}),
    ("decision_tree_regressor", {"max_depth": 5}),
    ("random_forest_regressor", {"n_estimators": 25}),
    ("knn_regressor", {"n_neighbors": 5}),
    ("svr_regressor", {"C": 1.0, "epsilon": 0.1}),
]

CLASSIFICATION_METRIC_KEYS = {
    "accuracy",
    "precision_macro",
    "recall_macro",
    "f1_macro",
    "precision_weighted",
    "recall_weighted",
    "f1_weighted",
}
REGRESSION_METRIC_KEYS = {"r2", "mae", "rmse", "mse"}


def prepare(tmp_path, df, payload):
    engine = MLExperimentEngine(make_settings(tmp_path))
    config = ExperimentConfig(**payload)
    outcome = engine.validate(df, config)
    assert outcome.response.valid, outcome.response.errors
    data = engine.prepare(df, config)
    resolved = {item.algorithm: item.params for item in outcome.resolved_algorithms}
    return engine, data, resolved


# ------------------------------------------------------------ classification
@pytest.mark.parametrize("algorithm,params", CLASSIFICATION_ALGORITHMS)
def test_every_classification_algorithm_trains_and_evaluates(tmp_path, algorithm, params):
    df = make_classification_frame(n=90, seed=7)
    payload = classification_payload(
        algorithms=[{"algorithm": algorithm, "params": params}]
    )
    engine, data, resolved = prepare(tmp_path, df, payload)
    bundle = engine.train_single(data, algorithm, resolved[algorithm])

    assert bundle.train_rows + bundle.test_rows == 90
    assert bundle.test_rows == 23
    assert set(bundle.metrics) == CLASSIFICATION_METRIC_KEYS
    for value in bundle.metrics.values():
        assert value is not None
        assert 0.0 <= value <= 1.0
    assert bundle.metrics["accuracy"] >= 0.55
    assert bundle.classes == ["no", "yes"]
    assert bundle.confusion_matrix is not None
    matrix = np.array(bundle.confusion_matrix["matrix"])
    assert matrix.shape == (2, 2)
    assert int(matrix.sum()) == bundle.test_rows
    assert bundle.confusion_matrix["labels"] == ["no", "yes"]
    assert bundle.classification_report is not None
    assert "macro avg" in bundle.classification_report
    assert "weighted avg" in bundle.classification_report
    assert bundle.error_distribution["kind"] == "class_errors"
    assert sum(bundle.error_distribution["counts"]) == bundle.test_rows
    misclassified = sum(bundle.error_distribution["misclassified"])
    assert misclassified == round((1 - bundle.metrics["accuracy"]) * bundle.test_rows)
    assert len(bundle.predictions) == bundle.test_rows
    assert bundle.predictions[0].probabilities is not None
    assert set(bundle.predictions[0].probabilities) == {"no", "yes"}
    assert sum(bundle.predictions[0].probabilities.values()) == pytest.approx(1.0, abs=1e-3)
    assert bundle.duration_ms >= 0
    assert bundle.fitted_pipeline.named_steps["model"] is not None


@pytest.mark.parametrize("algorithm,params", CLASSIFICATION_ALGORITHMS)
def test_multiclass_classification_for_every_algorithm(tmp_path, algorithm, params):
    df = make_classification_frame(n=120, seed=13, n_classes=3)
    payload = classification_payload(
        algorithms=[{"algorithm": algorithm, "params": params}]
    )
    engine, data, resolved = prepare(tmp_path, df, payload)
    bundle = engine.train_single(data, algorithm, resolved[algorithm])
    assert bundle.classes == ["high", "low", "mid"]
    assert bundle.metrics["accuracy"] >= 0.4
    matrix = np.array(bundle.confusion_matrix["matrix"])
    assert matrix.shape == (3, 3)
    assert int(matrix.sum()) == bundle.test_rows
    row = bundle.predictions[0]
    assert row.correct in (True, False)
    assert set(row.probabilities or {}) == {"high", "low", "mid"}
    assert set(bundle.classification_report) >= {"high", "low", "mid"}


def test_classification_handles_missing_features_and_categories(tmp_path):
    df = make_classification_frame(n=100, seed=3, with_missing=True)
    payload = classification_payload(
        algorithms=[{"algorithm": "logistic_regression", "params": {}}]
    )
    engine, data, resolved = prepare(tmp_path, df, payload)
    bundle = engine.train_single(data, "logistic_regression", resolved["logistic_regression"])
    assert bundle.metrics["accuracy"] is not None
    assert len(bundle.predictions) == bundle.test_rows


def test_classification_excludes_missing_target_rows_from_split(tmp_path):
    df = make_classification_frame(n=100, seed=4)
    labels = df["label"].to_list()
    labels[0] = None
    labels[1] = None
    df = df.with_columns(pl.Series("label", labels, dtype=pl.String))
    payload = classification_payload()
    _engine, data, _ = prepare(tmp_path, df, payload)
    assert data.split.total_rows == 100
    assert data.split.usable_rows == 98
    assert data.split.excluded_rows == 2
    assert data.split.train_rows + data.split.test_rows == 98
    assert all(0 <= index < 100 for index in data.test_original_indices)
    assert 0 not in data.test_original_indices
    assert 1 not in data.test_original_indices


# ---------------------------------------------------------------- regression
@pytest.mark.parametrize("algorithm,params", REGRESSION_ALGORITHMS)
def test_every_regression_algorithm_trains_and_evaluates(tmp_path, algorithm, params):
    df = make_regression_frame(n=90, seed=11)
    payload = regression_payload(
        algorithms=[{"algorithm": algorithm, "params": params}]
    )
    engine, data, resolved = prepare(tmp_path, df, payload)
    bundle = engine.train_single(data, algorithm, resolved[algorithm])

    assert bundle.train_rows + bundle.test_rows == 90
    assert set(bundle.metrics) == REGRESSION_METRIC_KEYS
    for value in bundle.metrics.values():
        assert value is not None
    assert bundle.metrics["r2"] >= 0.5
    assert bundle.metrics["mae"] >= 0
    assert bundle.metrics["mse"] >= 0
    assert bundle.metrics["rmse"] == pytest.approx(
        bundle.metrics["mse"] ** 0.5, abs=1e-4
    )
    assert bundle.classification_report is None
    assert bundle.confusion_matrix is None
    assert bundle.classes is None
    distribution = bundle.error_distribution
    assert distribution["kind"] == "residual_histogram"
    assert sum(distribution["counts"]) == bundle.test_rows
    assert len(distribution["edges"]) == len(distribution["counts"]) + 1
    assert distribution["mean_residual"] is not None
    assert len(bundle.predictions) == bundle.test_rows
    first = bundle.predictions[0]
    assert first.correct is None and first.probabilities is None
    assert first.residual == pytest.approx(first.actual - first.predicted, abs=1e-5)
    assert first.abs_error == pytest.approx(abs(first.residual), abs=1e-5)


def test_regression_handles_missing_numeric_and_categorical_values(tmp_path):
    df = make_regression_frame(n=100, seed=17, with_missing=True)
    payload = regression_payload(
        algorithms=[{"algorithm": "ridge_regression", "params": {}}]
    )
    engine, data, resolved = prepare(tmp_path, df, payload)
    bundle = engine.train_single(data, "ridge_regression", resolved["ridge_regression"])
    assert bundle.metrics["r2"] is not None
    assert np.isfinite(bundle.metrics["rmse"])


# -------------------------------------------------------------- reproducibility
@pytest.mark.parametrize(
    "algorithm,params",
    [
        ("random_forest_classifier", {"n_estimators": 20}),
        ("decision_tree_classifier", {"max_depth": 4}),
        ("svc_classifier", {"C": 1.0}),
    ],
)
def test_classification_training_is_reproducible(tmp_path, algorithm, params):
    df = make_classification_frame(n=90, seed=7)
    payload = classification_payload(
        algorithms=[{"algorithm": algorithm, "params": params}]
    )
    engine, data, resolved = prepare(tmp_path, df, payload)
    first = engine.train_single(data, algorithm, resolved[algorithm])
    engine2, data2, resolved2 = prepare(tmp_path / "again", df, payload)
    second = engine2.train_single(data2, algorithm, resolved2[algorithm])
    assert first.metrics == second.metrics
    assert np.array_equal(data.X_train.shape, data2.X_train.shape)
    assert [p.predicted for p in first.predictions] == [
        p.predicted for p in second.predictions
    ]
    assert [p.actual for p in first.predictions] == [p.actual for p in second.predictions]


def test_split_and_training_reproducible_across_engine_instances(tmp_path):
    df = make_regression_frame(n=100, seed=19)
    payload = regression_payload(
        algorithms=[
            {"algorithm": "random_forest_regressor", "params": {"n_estimators": 20}}
        ]
    )
    engine_a, data_a, resolved_a = prepare(tmp_path / "a", df, payload)
    engine_b, data_b, resolved_b = prepare(tmp_path / "b", df, payload)
    assert np.array_equal(data_a.X_test.astype(str), data_b.X_test.astype(str))
    assert np.array_equal(data_a.y_train, data_b.y_train)
    bundle_a = engine_a.train_single(
        data_a, "random_forest_regressor", resolved_a["random_forest_regressor"]
    )
    bundle_b = engine_b.train_single(
        data_b, "random_forest_regressor", resolved_b["random_forest_regressor"]
    )
    assert bundle_a.metrics == bundle_b.metrics


def test_different_split_seed_changes_test_rows(tmp_path):
    df = make_classification_frame(n=90, seed=7)
    payload_a = classification_payload(
        split={"test_size": 0.25, "random_seed": 1, "stratify": True}
    )
    payload_b = classification_payload(
        split={"test_size": 0.25, "random_seed": 2, "stratify": True}
    )
    _, data_a, _ = prepare(tmp_path / "a", df, payload_a)
    _, data_b, _ = prepare(tmp_path / "b", df, payload_b)
    assert data_a.test_original_indices != data_b.test_original_indices


# ----------------------------------------------------------- saved inference
@pytest.mark.parametrize("algorithm,params", CLASSIFICATION_ALGORITHMS)
def test_saved_classification_pipeline_predicts_rows(tmp_path, algorithm, params):
    df = make_classification_frame(n=90, seed=7)
    payload = classification_payload(
        algorithms=[{"algorithm": algorithm, "params": params}]
    )
    engine, data, resolved = prepare(tmp_path, df, payload)
    bundle = engine.train_single(data, algorithm, resolved[algorithm])
    results = engine.predict_rows(
        bundle.fitted_pipeline,
        task_type="classification",
        feature_columns=data.feature_columns,
        numeric_columns=data.numeric_columns,
        classes=bundle.classes,
        rows=[
            {"x1": 2.0, "x2": -1.0, "category": "red"},
            {"x1": None, "x2": 0.5, "category": "never-seen-category"},
        ],
    )
    assert len(results) == 2
    for item in results:
        assert item.predicted_class in ("no", "yes")
        assert item.predicted_value is None
        assert item.probabilities is not None
        assert set(item.probabilities) == {"no", "yes"}
        assert sum(item.probabilities.values()) == pytest.approx(1.0, abs=1e-3)
        assert 0.0 <= max(item.probabilities.values()) <= 1.0


@pytest.mark.parametrize("algorithm,params", REGRESSION_ALGORITHMS)
def test_saved_regression_pipeline_predicts_rows(tmp_path, algorithm, params):
    df = make_regression_frame(n=90, seed=11)
    payload = regression_payload(
        algorithms=[{"algorithm": algorithm, "params": params}]
    )
    engine, data, resolved = prepare(tmp_path, df, payload)
    bundle = engine.train_single(data, algorithm, resolved[algorithm])
    results = engine.predict_rows(
        bundle.fitted_pipeline,
        task_type="regression",
        feature_columns=data.feature_columns,
        numeric_columns=data.numeric_columns,
        classes=None,
        rows=[
            {"x1": 1.0, "x2": -0.5, "category": "a"},
            {"x1": None, "x2": None, "category": "unknown"},
        ],
    )
    assert len(results) == 2
    for item in results:
        assert item.predicted_class is None
        assert item.probabilities is None
        assert isinstance(item.predicted_value, float)
        assert np.isfinite(item.predicted_value)


# -------------------------------------------------------------- failure paths
def test_knn_fails_when_neighbors_exceed_training_rows(tmp_path):
    # 10 usable rows, 50% test split -> 5 training rows; k=50 cannot predict.
    df = make_classification_frame(n=10, seed=2)
    payload = classification_payload(
        split={"test_size": 0.5, "random_seed": 1, "stratify": True},
        algorithms=[{"algorithm": "knn_classifier", "params": {"n_neighbors": 50}}],
    )
    engine, data, resolved = prepare(tmp_path, df, payload)
    assert data.X_train.shape[0] == 5
    with pytest.raises(ValueError):
        engine.train_single(data, "knn_classifier", resolved["knn_classifier"])


def test_unknown_algorithm_is_rejected(tmp_path):
    df = make_classification_frame()
    engine = MLExperimentEngine(make_settings(tmp_path))
    config = ExperimentConfig(**classification_payload())
    data = engine.prepare(df, config)
    with pytest.raises(ValueError, match="Unknown algorithm"):
        engine.train_single(data, "mystery", {})


def test_build_estimator_rejects_mismatched_task():
    with pytest.raises(ValueError):
        build_estimator("classification", "ridge_regression", {"alpha": 1.0, "fit_intercept": True}, 42)
    with pytest.raises(ValueError):
        build_estimator("regression", "logistic_regression", {"C": 1.0, "max_iter": 1000}, 42)
    with pytest.raises(ValueError):
        build_estimator("clustering", "knn_classifier", {}, 42)


def test_unfitted_pipeline_predict_raises(tmp_path):
    from app.engines.ml.preprocessing import build_preprocessor
    from app.engines.ml.schemas import PreprocessingConfig
    from app.engines.ml.training import build_model_pipeline

    pipeline = build_model_pipeline(
        build_preprocessor(PreprocessingConfig(), ["x"], ["x"], []),
        build_estimator("regression", "linear_regression", {"fit_intercept": True}, 1),
    )
    with pytest.raises(NotFittedError):
        pipeline.predict(np.array([[1.0]]))


def test_invalid_preprocessing_config_rejected_by_schema():
    with pytest.raises(ValidationError):
        ExperimentConfig(
            **classification_payload(
                preprocessing={
                    "numerical": {"missing_strategy": "mode", "fill_value": 0.0, "scaling": "standard"},
                    "categorical": {"missing_strategy": "most_frequent", "fill_value": "missing", "encoding": "onehot"},
                }
            )
        )
