"""Metric, comparison and prediction-helper tests with hand-checked values."""

import math

import numpy as np
import pytest

from app.engines.ml.evaluation import (
    build_comparison,
    clean_float,
    evaluate_classification,
    evaluate_regression,
    regression_error_distribution,
    resolve_primary_metric,
)
from app.engines.ml.predictions import (
    build_classification_predictions,
    build_regression_predictions,
    classification_prediction_stats,
    filter_predictions,
    filter_raw_rows,
    raw_prediction_stats,
    regression_prediction_stats,
    serialize_prediction_row,
    validate_raw_prediction_rows,
)


# ------------------------------------------------------------ classification
def test_binary_classification_metrics_match_hand_computation():
    y_true = ["yes", "yes", "no", "no", "yes", "no"]
    y_pred = ["yes", "no", "yes", "no", "yes", "no"]
    evaluation = evaluate_classification(y_true, y_pred, ["no", "yes"])

    # Accuracy: 4/6 correct.
    assert evaluation.metrics["accuracy"] == pytest.approx(4 / 6, abs=1e-6)
    # Per class: no -> TP=2, FP=1, FN=1, P=2/3, R=2/3, F1=2/3
    #            yes -> TP=2, FP=1, FN=1, P=2/3, R=2/3, F1=2/3
    assert evaluation.metrics["precision_macro"] == pytest.approx(2 / 3, abs=1e-6)
    assert evaluation.metrics["recall_macro"] == pytest.approx(2 / 3, abs=1e-6)
    assert evaluation.metrics["f1_macro"] == pytest.approx(2 / 3, abs=1e-6)
    assert evaluation.metrics["precision_weighted"] == pytest.approx(2 / 3, abs=1e-6)
    assert evaluation.metrics["recall_weighted"] == pytest.approx(2 / 3, abs=1e-6)
    assert evaluation.metrics["f1_weighted"] == pytest.approx(2 / 3, abs=1e-6)
    assert evaluation.confusion_matrix == {
        "labels": ["no", "yes"],
        "matrix": [[2, 1], [1, 2]],
    }
    assert evaluation.classes == ["no", "yes"]
    assert evaluation.error_distribution == {
        "kind": "class_errors",
        "labels": ["no", "yes"],
        "counts": [3, 3],
        "misclassified": [1, 1],
    }
    report = evaluation.report
    assert report["accuracy"] == pytest.approx(4 / 6, abs=1e-6)
    assert report["no"] == {
        "precision": 0.666667,
        "recall": 0.666667,
        "f1-score": 0.666667,
        "support": 3,
    }
    assert report["macro avg"]["support"] == 6
    assert report["weighted avg"]["support"] == 6


def test_multiclass_classification_confusion_matrix_and_report():
    y_true = ["a", "a", "b", "b", "c", "c", "c"]
    y_pred = ["a", "b", "b", "b", "c", "a", "c"]
    evaluation = evaluate_classification(y_true, y_pred, ["a", "b", "c"])
    # Accuracy: a:1/2, b:2/2, c:2/3 -> 5/7.
    assert evaluation.metrics["accuracy"] == pytest.approx(5 / 7, abs=1e-6)
    matrix = np.array(evaluation.confusion_matrix["matrix"])
    assert matrix.tolist() == [[1, 1, 0], [0, 2, 0], [1, 0, 2]]
    assert matrix.sum() == 7
    # Class a: TP=1, FP=1, FN=1 -> P=1/2, R=1/2, F1=1/2
    # Class b: TP=2, FP=1, FN=0 -> P=2/3, R=1, F1=4/5
    # Class c: TP=2, FP=0, FN=1 -> P=1, R=2/3, F1=4/5
    report = evaluation.report
    assert report["a"]["precision"] == 0.5
    assert report["b"]["recall"] == 1.0
    assert report["c"]["precision"] == 1.0
    expected_macro_recall = (0.5 + 1.0 + 2 / 3) / 3
    assert evaluation.metrics["recall_macro"] == pytest.approx(
        expected_macro_recall, abs=1e-6
    )
    # Weighted recall = accuracy for single-label multiclass.
    assert evaluation.metrics["recall_weighted"] == pytest.approx(5 / 7, abs=1e-6)
    # Labels present in the test set but absent from training classes are included.
    evaluation2 = evaluate_classification(["a", "z"], ["a", "z"], ["a"])
    assert evaluation2.classes == ["a", "z"]
    assert evaluation2.metrics["accuracy"] == 1.0


def test_classification_zero_division_is_handled():
    evaluation = evaluate_classification(["a", "a"], ["a", "b"], ["a", "b"])
    # Class b has no true examples: precision undefined -> 0 (zero_division=0).
    assert evaluation.metrics["accuracy"] == 0.5
    assert evaluation.report["b"]["precision"] == 0.0
    assert evaluation.report["b"]["recall"] == 0.0


def test_classification_without_classes_rejected():
    with pytest.raises(ValueError):
        evaluate_classification([], [], [])


# ---------------------------------------------------------------- regression
def test_regression_metrics_match_hand_computation():
    y_true = [3.0, -0.5, 2.0, 7.0]
    y_pred = [2.5, 0.0, 2.0, 8.0]
    evaluation = evaluate_regression(y_true, y_pred)
    errors = np.array([0.5, 0.5, 0.0, 1.0])
    mse = float(np.mean(errors**2))  # (0.25 + 0.25 + 0 + 1) / 4 = 0.375
    mae = float(np.mean(errors))  # 0.5
    # R² = 1 - SS_res / SS_tot; mean(y_true) = 2.875
    ss_res = float(np.sum(errors**2))
    ss_tot = float(np.sum((np.array(y_true) - np.mean(y_true)) ** 2))
    r2 = 1 - ss_res / ss_tot
    assert evaluation.metrics["mae"] == pytest.approx(mae, abs=1e-6)
    assert evaluation.metrics["mse"] == pytest.approx(mse, abs=1e-6)
    assert evaluation.metrics["rmse"] == pytest.approx(math.sqrt(mse), abs=1e-6)
    assert evaluation.metrics["r2"] == pytest.approx(r2, abs=1e-6)
    distribution = evaluation.error_distribution
    assert distribution["kind"] == "residual_histogram"
    assert sum(distribution["counts"]) == 4
    # residuals = actual - predicted = [0.5, -0.5, 0, -1.0], mean = -0.25
    assert distribution["mean_residual"] == pytest.approx(-0.25, abs=1e-6)
    assert len(distribution["edges"]) == len(distribution["counts"]) + 1


def test_regression_perfect_predictions_and_undefined_r2():
    perfect = evaluate_regression([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
    assert perfect.metrics == {"r2": 1.0, "mae": 0.0, "rmse": 0.0, "mse": 0.0}
    single = evaluate_regression([5.0], [4.0])
    assert single.metrics["r2"] is None
    assert single.metrics["mae"] == 1.0
    assert single.metrics["mae"] is not None
    constant = evaluate_regression([2.0, 2.0, 2.0], [2.0, 2.0, 3.0])
    assert constant.metrics["r2"] == 0.0  # sklearn force_finite behaviour
    assert constant.metrics["mae"] is not None


def test_regression_metrics_never_return_nan_or_inf():
    evaluation = evaluate_regression([1.0, 2.0], [1.0, 2.0])
    for value in evaluation.metrics.values():
        assert value is None or math.isfinite(value)
    constant_residuals = regression_error_distribution(np.zeros(5))
    assert sum(constant_residuals["counts"]) == 5
    assert len(constant_residuals["edges"]) == len(constant_residuals["counts"]) + 1


def test_regression_empty_input_rejected():
    with pytest.raises(ValueError):
        evaluate_regression([], [])


def test_clean_float_handles_non_finite_and_rounds():
    assert clean_float(float("nan")) is None
    assert clean_float(float("inf")) is None
    assert clean_float(None) is None
    assert clean_float("not-a-number") is None
    assert clean_float(1 / 3) == 0.333333
    assert clean_float(np.float64(2.0)) == 2.0
    assert clean_float(2) == 2.0


# ---------------------------------------------------------------- comparison
def models_fixture():
    return [
        {"model_id": "m1", "status": "succeeded", "metrics": {"accuracy": 0.80, "mae": 0.4}},
        {"model_id": "m2", "status": "succeeded", "metrics": {"accuracy": 0.90, "mae": 0.2}},
        {"model_id": "m3", "status": "failed", "metrics": None},
        {"model_id": "m4", "status": "succeeded", "metrics": {"accuracy": 0.90, "mae": 0.3}},
        {"model_id": "m5", "status": "succeeded", "metrics": {"accuracy": None, "mae": 0.1}},
    ]


def test_comparison_ranks_higher_is_better_with_stable_ties():
    comparison = build_comparison("classification", models_fixture(), "accuracy")
    assert comparison.direction == "higher"
    assert comparison.primary_metric == "accuracy"
    assert comparison.best_model_id == "m2"
    ranked = [(entry.model_id, entry.rank, entry.value) for entry in comparison.entries]
    assert ranked == [
        ("m2", 1, 0.9),
        ("m4", 2, 0.9),
        ("m1", 3, 0.8),
        ("m3", None, None),
        ("m5", None, None),
    ]
    # Failed and un-scored models keep their relative order at the end.
    assert comparison.entries[-2].status == "failed"
    assert comparison.entries[-1].status == "succeeded"


def test_comparison_ranks_lower_is_better():
    comparison = build_comparison("regression", models_fixture(), "mae")
    assert comparison.direction == "lower"
    assert comparison.best_model_id == "m5"
    ranked = [(entry.model_id, entry.rank, entry.value) for entry in comparison.entries]
    assert ranked[:4] == [("m5", 1, 0.1), ("m2", 2, 0.2), ("m4", 3, 0.3), ("m1", 4, 0.4)]
    assert ranked[4] == ("m3", None, None)


def test_comparison_without_scored_models_has_no_best():
    models = [
        {"model_id": "a", "status": "failed", "metrics": None},
        {"model_id": "b", "status": "succeeded", "metrics": {"accuracy": None}},
    ]
    comparison = build_comparison("classification", models, "accuracy")
    assert comparison.best_model_id is None
    assert all(entry.rank is None for entry in comparison.entries)


def test_comparison_best_model_changes_with_metric():
    models = [
        {"model_id": "m1", "status": "succeeded", "metrics": {"accuracy": 0.8, "f1_macro": 0.9}},
        {"model_id": "m2", "status": "succeeded", "metrics": {"accuracy": 0.9, "f1_macro": 0.6}},
    ]
    assert build_comparison("classification", models, "accuracy").best_model_id == "m2"
    assert build_comparison("classification", models, "f1_macro").best_model_id == "m1"


def test_resolve_primary_metric_defaults_and_validation():
    assert resolve_primary_metric("classification", None) == "accuracy"
    assert resolve_primary_metric("classification", "") == "accuracy"
    assert resolve_primary_metric("regression", None) == "r2"
    assert resolve_primary_metric("regression", "rmse") == "rmse"
    with pytest.raises(ValueError):
        resolve_primary_metric("classification", "r2")
    with pytest.raises(ValueError):
        resolve_primary_metric("regression", "accuracy")
    with pytest.raises(ValueError):
        resolve_primary_metric("classification", "unknown")


# --------------------------------------------------------------- prediction
def test_classification_prediction_rows_and_stats():
    probabilities = np.array([[0.9, 0.1], [0.3, 0.7], [0.6, 0.4]])
    rows = build_classification_predictions(
        original_indices=[2, 5, 9],
        y_true=["no", "yes", "no"],
        y_pred=["no", "yes", "yes"],
        classes=["no", "yes"],
        probabilities=probabilities,
    )
    assert [row.index for row in rows] == [2, 5, 9]
    assert [row.correct for row in rows] == [True, True, False]
    assert rows[0].probabilities == {"no": 0.9, "yes": 0.1}
    assert rows[0].residual is None and rows[0].abs_error is None
    assert classification_prediction_stats(rows) == {
        "total": 3,
        "correct": 2,
        "incorrect": 1,
        "accuracy": pytest.approx(2 / 3, abs=1e-6),
    }
    filtered = filter_predictions(rows, "classification", True)
    assert [row.index for row in filtered] == [9]
    assert filter_predictions(rows, "classification", False) == rows
    # Regression ignores only_incorrect.
    assert filter_predictions(rows, "regression", True) == rows


def test_classification_predictions_without_probabilities():
    rows = build_classification_predictions(
        original_indices=[0],
        y_true=["a"],
        y_pred=["b"],
        classes=["a", "b"],
        probabilities=None,
    )
    assert rows[0].probabilities is None
    assert rows[0].correct is False


def test_regression_prediction_rows_and_stats():
    rows = build_regression_predictions(
        original_indices=[4, 7],
        y_true=[10.0, 3.0],
        y_pred=[8.5, 4.0],
    )
    assert rows[0].residual == pytest.approx(1.5)
    assert rows[0].abs_error == pytest.approx(1.5)
    assert rows[1].residual == pytest.approx(-1.0)
    assert rows[1].abs_error == pytest.approx(1.0)
    assert rows[0].correct is None and rows[0].probabilities is None
    stats = regression_prediction_stats(rows)
    assert stats["total"] == 2
    assert stats["mean_absolute_error"] == pytest.approx(1.25)
    assert stats["max_absolute_error"] == pytest.approx(1.5)
    assert stats["mean_residual"] == pytest.approx(0.25)
    assert regression_prediction_stats([]) == {
        "total": 0,
        "mean_absolute_error": None,
        "max_absolute_error": None,
        "mean_residual": None,
    }


def test_serialize_and_validate_raw_prediction_rows_roundtrip():
    cls_rows = build_classification_predictions(
        original_indices=[1, 2],
        y_true=["no", "yes"],
        y_pred=["no", "no"],
        classes=["no", "yes"],
        probabilities=np.array([[0.8, 0.2], [0.4, 0.6]]),
    )
    serialized = [serialize_prediction_row(row) for row in cls_rows]
    raw = validate_raw_prediction_rows("classification", serialized)
    assert raw[0]["correct"] is True and raw[1]["correct"] is False
    assert raw_prediction_stats("classification", raw)["incorrect"] == 1
    assert [row["index"] for row in filter_raw_rows(raw, "classification", True)] == [2]

    reg_rows = build_regression_predictions(
        original_indices=[0, 1], y_true=[1.0, 2.0], y_pred=[1.5, 2.0]
    )
    serialized_reg = [serialize_prediction_row(row) for row in reg_rows]
    raw_reg = validate_raw_prediction_rows("regression", serialized_reg)
    stats = raw_prediction_stats("regression", raw_reg)
    assert stats["total"] == 2
    assert stats["mean_absolute_error"] == pytest.approx(0.25)
    assert stats["mean_residual"] == pytest.approx(-0.25)


@pytest.mark.parametrize(
    "task_type,payload",
    [
        ("classification", "not-a-list"),
        ("classification", ["not-an-object"]),
        ("classification", [{"index": "x", "actual": "a", "predicted": "b", "correct": True}]),
        ("classification", [{"index": 0, "actual": "a", "predicted": "b", "correct": "yes"}]),
        ("classification", [{"index": 0, "actual": "a", "predicted": "b", "correct": True, "probabilities": {"a": "high"}}]),
        ("regression", [{"index": 0, "actual": "x", "predicted": 1.0}]),
        ("regression", [{"index": 0, "actual": 1.0, "predicted": 2.0, "residual": "bad"}]),
        ("regression", [{"index": 0, "actual": float("nan"), "predicted": 2.0}]),
    ],
)
def test_validate_raw_prediction_rows_rejects_corrupted_payloads(task_type, payload):
    with pytest.raises((ValueError, TypeError)):
        validate_raw_prediction_rows(task_type, payload)
