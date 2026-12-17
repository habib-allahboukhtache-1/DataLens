"""Validation tests for ML experiment configurations (engine level)."""

import polars as pl
import pytest
from pydantic import ValidationError

from app.engines.ml.schemas import ExperimentConfig
from app.engines.ml.validators import validate_experiment_config
from tests.ml_helpers import (
    classification_payload,
    make_classification_frame,
    make_regression_frame,
    make_settings,
    regression_payload,
)


def validate(df: pl.DataFrame, payload: dict, tmp_path, **settings_overrides):
    settings = make_settings(tmp_path, **settings_overrides)
    config = ExperimentConfig(**payload)
    return validate_experiment_config(df, config, settings)


def test_valid_classification_configuration(tmp_path):
    df = make_classification_frame()
    outcome = validate(df, classification_payload(), tmp_path)
    response = outcome.response
    assert response.valid is True
    assert response.errors == []
    assert response.target is not None
    assert response.target.kind == "categorical"
    assert response.target.n_unique == 2
    assert set(response.target.class_counts or {}) == {"no", "yes"}
    assert response.split is not None
    assert response.split.total_rows == 90
    assert response.split.usable_rows == 90
    assert response.split.excluded_rows == 0
    assert response.split.train_rows + response.split.test_rows == 90
    assert response.split.test_rows == 23  # ceil(90 * 0.25)
    assert response.split.strategy == "stratified"
    assert response.split.random_seed == 42
    assert [feature.kind for feature in response.features] == [
        "numeric",
        "numeric",
        "categorical",
    ]
    assert outcome.numeric_features == ["x1", "x2"]
    assert outcome.categorical_features == ["category"]
    assert [a.algorithm for a in outcome.resolved_algorithms] == ["logistic_regression"]
    assert outcome.resolved_algorithms[0].params == {"C": 1.0, "max_iter": 1000}


def test_valid_regression_configuration(tmp_path):
    df = make_regression_frame()
    outcome = validate(df, regression_payload(), tmp_path)
    response = outcome.response
    assert response.valid is True
    assert response.target is not None
    assert response.target.kind == "numeric"
    assert response.split is not None
    assert response.split.strategy == "random"
    assert response.available_classes is None


def test_missing_target_column_is_explained(tmp_path):
    df = make_classification_frame()
    outcome = validate(df, classification_payload(target_column="missing"), tmp_path)
    assert outcome.response.valid is False
    assert any("does not exist" in message and "missing" in message for message in outcome.response.errors)


def test_target_cannot_be_a_feature(tmp_path):
    df = make_classification_frame()
    payload = classification_payload(feature_columns=["x1", "label"])
    outcome = validate(df, payload, tmp_path)
    assert outcome.response.valid is False
    assert any("cannot also be used as a feature" in m for m in outcome.response.errors)


def test_missing_and_duplicate_features(tmp_path):
    df = make_classification_frame()
    payload = classification_payload(feature_columns=["x1", "x1", "nope"])
    outcome = validate(df, payload, tmp_path)
    errors = " ".join(outcome.response.errors)
    assert "duplicates" in errors and "x1" in errors
    assert "not found in the dataset" in errors and "nope" in errors


def test_empty_dataset_rejected(tmp_path):
    df = make_classification_frame().clear()
    outcome = validate(df, classification_payload(), tmp_path)
    assert outcome.response.valid is False
    assert any("empty" in message.lower() for message in outcome.response.errors)


def test_classification_rejects_float_target(tmp_path):
    df = make_regression_frame()
    payload = classification_payload(target_column="target")
    outcome = validate(df, payload, tmp_path)
    assert outcome.response.valid is False
    assert any("categorical target" in message for message in outcome.response.errors)


def test_regression_rejects_text_target(tmp_path):
    df = make_classification_frame()
    payload = regression_payload(target_column="label")
    outcome = validate(df, payload, tmp_path)
    assert outcome.response.valid is False
    assert any("numeric target" in message for message in outcome.response.errors)


def test_classification_requires_two_classes(tmp_path):
    df = make_classification_frame().with_columns(pl.lit("same").alias("label"))
    outcome = validate(df, classification_payload(), tmp_path)
    assert outcome.response.valid is False
    assert any("at least two classes" in message for message in outcome.response.errors)


def test_classification_class_with_single_example_rejected(tmp_path):
    df = make_classification_frame()
    labels = df["label"].to_list()
    labels[0] = "rare"
    df = df.with_columns(pl.Series("label", labels, dtype=pl.String))
    outcome = validate(df, classification_payload(), tmp_path)
    assert outcome.response.valid is False
    assert any("rare" in message and "at least 2 examples" in message for message in outcome.response.errors)


def test_classification_test_split_must_cover_all_classes(tmp_path):
    df = make_classification_frame(n=12, n_classes=3)
    payload = classification_payload(
        split={"test_size": 0.1, "random_seed": 1, "stratify": True}
    )
    outcome = validate(df, payload, tmp_path, ml_min_test_size=0.05)
    assert outcome.response.valid is False
    assert any("fewer than the 3 classes" in message for message in outcome.response.errors)


def test_missing_targets_are_excluded_with_warning(tmp_path):
    df = make_classification_frame()
    labels = df["label"].to_list()
    labels[0] = None
    labels[1] = None
    labels[2] = None
    df = df.with_columns(pl.Series("label", labels, dtype=pl.String))
    outcome = validate(df, classification_payload(), tmp_path)
    response = outcome.response
    assert response.valid is True
    assert response.split is not None
    assert response.split.total_rows == 90
    assert response.split.usable_rows == 87
    assert response.split.excluded_rows == 3
    assert any("3 row(s) with a missing target" in w for w in response.warnings)


def test_too_many_missing_targets_rejected(tmp_path):
    df = make_classification_frame(n=40)
    labels = [None] * 20 + df["label"].to_list()[20:]
    df = df.with_columns(pl.Series("label", labels, dtype=pl.String))
    outcome = validate(df, classification_payload(), tmp_path)
    assert outcome.response.valid is False
    assert any("Too many rows have a missing target" in m for m in outcome.response.errors)


def test_nan_regression_targets_are_missing(tmp_path):
    df = make_regression_frame()
    values = df["target"].to_list()
    values[0] = float("nan")
    df = df.with_columns(pl.Series("target", values, dtype=pl.Float64))
    outcome = validate(df, regression_payload(), tmp_path)
    assert outcome.response.valid is True
    assert outcome.response.split is not None
    assert outcome.response.split.excluded_rows == 1


def test_all_missing_targets_rejected(tmp_path):
    df = make_classification_frame()
    df = df.with_columns(pl.lit(None, dtype=pl.String).alias("label"))
    outcome = validate(df, classification_payload(), tmp_path)
    assert outcome.response.valid is False
    assert any("missing" in message.lower() for message in outcome.response.errors)


def test_minimum_rows_enforced(tmp_path):
    df = make_classification_frame(n=8)
    outcome = validate(df, classification_payload(), tmp_path)
    assert outcome.response.valid is False
    assert any("At least 10 rows" in message for message in outcome.response.errors)


def test_maximum_rows_enforced(tmp_path):
    df = make_classification_frame(n=60)
    outcome = validate(
        df, classification_payload(), tmp_path, ml_max_rows=50
    )
    assert outcome.response.valid is False
    assert any("exceeding the training limit" in message for message in outcome.response.errors)


def test_feature_column_limit_enforced(tmp_path):
    df = make_classification_frame()
    outcome = validate(
        df, classification_payload(), tmp_path, ml_max_feature_columns=2
    )
    assert outcome.response.valid is False
    assert any("Too many feature columns" in message for message in outcome.response.errors)


def test_all_null_feature_rejected(tmp_path):
    df = make_classification_frame()
    df = df.with_columns(pl.lit(None, dtype=pl.Float64).alias("empty"))
    payload = classification_payload(feature_columns=["x1", "empty"])
    outcome = validate(df, payload, tmp_path)
    assert outcome.response.valid is False
    assert any("'empty' has no non-null values" in message for message in outcome.response.errors)


def test_infinite_feature_value_rejected(tmp_path):
    df = make_classification_frame()
    values = df["x1"].to_list()
    values[0] = float("inf")
    df = df.with_columns(pl.Series("x1", values, dtype=pl.Float64))
    outcome = validate(df, classification_payload(), tmp_path)
    assert outcome.response.valid is False
    assert any("infinite values" in message for message in outcome.response.errors)


def test_missing_feature_values_generate_warning(tmp_path):
    df = make_classification_frame(with_missing=True)
    outcome = validate(df, classification_payload(), tmp_path)
    assert outcome.response.valid is True
    assert any("contain missing values" in w for w in outcome.response.warnings)
    assert any("training split only" in w for w in outcome.response.warnings)


def test_test_size_bounds(tmp_path):
    df = make_classification_frame()
    for bad in (0.05, 0.75):
        payload = classification_payload(
            split={"test_size": bad, "random_seed": 1, "stratify": True}
        )
        outcome = validate(df, payload, tmp_path)
        assert outcome.response.valid is False
        assert any("Test size must be between" in m for m in outcome.response.errors)


@pytest.mark.parametrize(
    "test_size,stratify",
    [
        (0.1, True),
        (0.2, True),
        (0.2, False),
        (0.5, True),
    ],
)
def test_split_preview_is_consistent(tmp_path, test_size, stratify):
    df = make_classification_frame()
    payload = classification_payload(
        split={"test_size": test_size, "random_seed": 3, "stratify": stratify}
    )
    outcome = validate(df, payload, tmp_path)
    assert outcome.response.valid is True
    split = outcome.response.split
    assert split is not None
    assert split.stratify_requested is stratify
    assert split.strategy == ("stratified" if stratify else "random")
    assert split.train_rows + split.test_rows == split.usable_rows


def test_algorithm_for_wrong_task_rejected(tmp_path):
    df = make_classification_frame()
    payload = classification_payload(algorithms=[{"algorithm": "linear_regression", "params": {}}])
    outcome = validate(df, payload, tmp_path)
    assert outcome.response.valid is False
    assert any("not supported for classification" in m for m in outcome.response.errors)


def test_unknown_algorithm_rejected(tmp_path):
    df = make_classification_frame()
    payload = classification_payload(algorithms=[{"algorithm": "xgboost", "params": {}}])
    outcome = validate(df, payload, tmp_path)
    assert outcome.response.valid is False
    assert any("xgboost" in m and "not supported" in m for m in outcome.response.errors)


def test_duplicate_algorithm_rejected(tmp_path):
    df = make_classification_frame()
    payload = classification_payload(
        algorithms=[
            {"algorithm": "logistic_regression", "params": {}},
            {"algorithm": "logistic_regression", "params": {}},
        ]
    )
    outcome = validate(df, payload, tmp_path)
    assert outcome.response.valid is False
    assert any("selected more than once" in m for m in outcome.response.errors)


def test_too_many_algorithms_rejected(tmp_path):
    df = make_classification_frame()
    payload = classification_payload(
        algorithms=[
            {"algorithm": "logistic_regression", "params": {}},
            {"algorithm": "decision_tree_classifier", "params": {}},
            {"algorithm": "knn_classifier", "params": {}},
        ]
    )
    outcome = validate(
        df, payload, tmp_path, ml_max_models_per_experiment=2
    )
    assert outcome.response.valid is False
    assert any("at most 2 algorithms" in m for m in outcome.response.errors)


def test_hyperparameter_validation_errors(tmp_path):
    df = make_classification_frame()
    payload = classification_payload(
        algorithms=[
            {"algorithm": "logistic_regression", "params": {"C": -1, "bogus": 2}},
            {"algorithm": "knn_classifier", "params": {"n_neighbors": 999}},
            {"algorithm": "decision_tree_classifier", "params": {"max_depth": 0}},
            {"algorithm": "svc_classifier", "params": {"kernel": "poly"}},
            {"algorithm": "random_forest_classifier", "params": {"n_estimators": True}},
        ]
    )
    outcome = validate(df, payload, tmp_path)
    errors = " ".join(outcome.response.errors)
    assert outcome.response.valid is False
    assert "unknown parameter(s) bogus" in errors
    assert "must be between 0.001 and 1000" in errors
    assert "Neighbours (k)' must be between 1 and 50" in errors
    assert "Max depth' must be between 1 and 50" in errors
    assert "must be one of: rbf, linear" in errors
    assert "Number of trees' must be a whole number" in errors


def test_hyperparameters_resolved_with_defaults_and_bounds(tmp_path):
    df = make_classification_frame()
    payload = classification_payload(
        algorithms=[
            {"algorithm": "random_forest_classifier", "params": {"n_estimators": 30}},
            {"algorithm": "knn_classifier", "params": {"n_neighbors": 50, "weights": "distance"}},
            {"algorithm": "svc_classifier", "params": {"C": 0.001, "kernel": "linear"}},
        ]
    )
    outcome = validate(df, payload, tmp_path)
    assert outcome.response.valid is True
    resolved = {item.algorithm: item.params for item in outcome.resolved_algorithms}
    assert resolved["random_forest_classifier"]["n_estimators"] == 30
    assert resolved["random_forest_classifier"]["max_depth"] is None
    assert resolved["knn_classifier"] == {"n_neighbors": 50, "weights": "distance"}
    assert resolved["svc_classifier"]["kernel"] == "linear"
    assert resolved["svc_classifier"]["gamma"] == "scale"


def test_regression_algorithm_params_resolved(tmp_path):
    df = make_regression_frame()
    payload = regression_payload(
        algorithms=[
            {"algorithm": "linear_regression", "params": {}},
            {"algorithm": "ridge_regression", "params": {"alpha": 0.5}},
            {"algorithm": "decision_tree_regressor", "params": {"criterion": "absolute_error"}},
            {"algorithm": "random_forest_regressor", "params": {"n_estimators": 20}},
            {"algorithm": "knn_regressor", "params": {"n_neighbors": 3}},
            {"algorithm": "svr_regressor", "params": {"epsilon": 0.2, "gamma": "auto"}},
        ]
    )
    outcome = validate(df, payload, tmp_path)
    assert outcome.response.valid is True
    resolved = {item.algorithm: item.params for item in outcome.resolved_algorithms}
    assert resolved["ridge_regression"] == {"alpha": 0.5, "fit_intercept": True}
    assert resolved["svr_regressor"]["epsilon"] == 0.2
    assert resolved["svr_regressor"]["gamma"] == "auto"
    assert len(resolved) == 6


def test_unknown_metric_and_schema_fields_rejected():
    with pytest.raises(ValidationError):
        ExperimentConfig(
            **classification_payload(),
            extra_field="nope",
        )
    with pytest.raises(ValidationError):
        ExperimentConfig(**classification_payload(name="   "))
    with pytest.raises(ValidationError):
        ExperimentConfig(**classification_payload(feature_columns=[]))
    with pytest.raises(ValidationError):
        ExperimentConfig(**classification_payload(algorithms=[]))
    with pytest.raises(ValidationError):
        ExperimentConfig(
            **classification_payload(task_type="clustering"),
        )
