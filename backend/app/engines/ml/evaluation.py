"""Evaluation metrics and model comparison for ML experiments.

Every metric is computed from actual predictions on the held-out test split.
Undefined metrics (e.g. R² with fewer than two test rows) are reported as
``None`` instead of NaN so responses remain valid JSON.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    mean_absolute_error,
    mean_squared_error,
    precision_recall_fscore_support,
    r2_score,
)

from app.engines.ml.catalog import metric_keys_for_task
from app.engines.ml.schemas import DEFAULT_PRIMARY_METRIC, LOWER_IS_BETTER


def clean_float(value: Any, digits: int = 6) -> float | None:
    """Round a metric to 6 decimals; convert non-finite values to ``None``."""
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return round(number, digits)


def _clean_report(node: Any) -> Any:
    if isinstance(node, dict):
        return {str(key): _clean_report(value) for key, value in node.items()}
    if isinstance(node, (float, np.floating)):
        return clean_float(node)
    if isinstance(node, (int, np.integer)):
        return int(node)
    return node


@dataclass
class ClassificationEvaluation:
    classes: list[str]
    metrics: dict[str, float | None]
    report: dict[str, Any]
    confusion_matrix: dict[str, Any]
    error_distribution: dict[str, Any]


@dataclass
class RegressionEvaluation:
    metrics: dict[str, float | None]
    error_distribution: dict[str, Any]


def evaluate_classification(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    classes: Sequence[str],
) -> ClassificationEvaluation:
    true_list = [str(value) for value in y_true]
    pred_list = [str(value) for value in y_pred]
    labels = sorted({str(value) for value in classes} | set(true_list))
    if not labels:
        raise ValueError("Cannot evaluate classification without any classes.")
    accuracy = accuracy_score(true_list, pred_list)
    precision_macro, recall_macro, f1_macro, _ = precision_recall_fscore_support(
        true_list, pred_list, labels=labels, average="macro", zero_division=0
    )
    precision_weighted, recall_weighted, f1_weighted, _ = precision_recall_fscore_support(
        true_list, pred_list, labels=labels, average="weighted", zero_division=0
    )
    metrics: dict[str, float | None] = {
        "accuracy": clean_float(accuracy),
        "precision_macro": clean_float(precision_macro),
        "recall_macro": clean_float(recall_macro),
        "f1_macro": clean_float(f1_macro),
        "precision_weighted": clean_float(precision_weighted),
        "recall_weighted": clean_float(recall_weighted),
        "f1_weighted": clean_float(f1_weighted),
    }
    raw_report = classification_report(
        true_list,
        pred_list,
        labels=labels,
        output_dict=True,
        zero_division=0,
    )
    report = _clean_report(raw_report)
    matrix = confusion_matrix(true_list, pred_list, labels=labels)
    matrix_payload = {
        "labels": labels,
        "matrix": [[int(value) for value in row] for row in matrix.tolist()],
    }
    totals = {label: true_list.count(label) for label in labels}
    correct_by_class = {
        label: sum(
            1
            for actual, predicted in zip(true_list, pred_list, strict=True)
            if actual == label and predicted == label
        )
        for label in labels
    }
    error_distribution = {
        "kind": "class_errors",
        "labels": labels,
        "counts": [totals[label] for label in labels],
        "misclassified": [totals[label] - correct_by_class[label] for label in labels],
    }
    return ClassificationEvaluation(
        classes=labels,
        metrics=metrics,
        report=report,  # type: ignore[arg-type]
        confusion_matrix=matrix_payload,
        error_distribution=error_distribution,
    )


def regression_error_distribution(residuals: np.ndarray) -> dict[str, Any]:
    """Histogram of residuals (actual - predicted) over the held-out test rows."""
    count = int(residuals.size)
    if count == 0:
        return {
            "kind": "residual_histogram",
            "edges": [],
            "counts": [],
            "mean_residual": None,
        }
    low = float(np.min(residuals))
    high = float(np.max(residuals))
    if high - low <= 1e-12:
        low -= 0.5
        high += 0.5
    bins = min(20, max(1, count))
    counts, edges = np.histogram(residuals, bins=bins, range=(low, high))
    return {
        "kind": "residual_histogram",
        "edges": [clean_float(edge) for edge in edges.tolist()],
        "counts": [int(value) for value in counts.tolist()],
        "mean_residual": clean_float(float(np.mean(residuals))),
    }


def evaluate_regression(
    y_true: Sequence[float], y_pred: Sequence[float]
) -> RegressionEvaluation:
    true_arr = np.asarray([float(value) for value in y_true], dtype=float)
    pred_arr = np.asarray([float(value) for value in y_pred], dtype=float)
    if true_arr.size == 0:
        raise ValueError("Cannot evaluate regression without test rows.")
    mae = mean_absolute_error(true_arr, pred_arr)
    mse = mean_squared_error(true_arr, pred_arr)
    rmse = math.sqrt(mse) if mse >= 0 else float("nan")
    r2: float | None
    if true_arr.size < 2:
        r2 = None
    else:
        try:
            r2 = clean_float(r2_score(true_arr, pred_arr))
        except ValueError:
            r2 = None
    metrics: dict[str, float | None] = {
        "r2": r2,
        "mae": clean_float(mae),
        "rmse": clean_float(rmse),
        "mse": clean_float(mse),
    }
    residuals = true_arr - pred_arr
    return RegressionEvaluation(
        metrics=metrics,
        error_distribution=regression_error_distribution(residuals),
    )


@dataclass
class ComparisonEntry:
    model_id: str
    status: str
    value: float | None
    rank: int | None


@dataclass
class ComparisonResult:
    primary_metric: str
    direction: str
    best_model_id: str | None
    entries: list[ComparisonEntry] = field(default_factory=list)


def resolve_primary_metric(task_type: str, requested: str | None) -> str:
    allowed = metric_keys_for_task(task_type)
    if requested is None or requested == "":
        return DEFAULT_PRIMARY_METRIC[task_type]
    if requested not in allowed:
        raise ValueError(
            f"Unknown primary metric '{requested}' for {task_type}. "
            f"Allowed metrics: {', '.join(allowed)}."
        )
    return requested


def build_comparison(
    task_type: str,
    models: Sequence[dict[str, Any]],
    primary_metric: str,
) -> ComparisonResult:
    """Rank evaluated models by a single user-selected metric.

    Models without a finite value for that metric are listed after ranked ones
    and keep ``rank = None``. The model with rank 1 is the best *for that
    metric only* — no universal best model is implied.
    """
    direction = "lower" if primary_metric in LOWER_IS_BETTER else "higher"
    scored: list[tuple[int, float, dict[str, Any]]] = []
    unscored: list[ComparisonEntry] = []
    for index, model in enumerate(models):
        metrics = model.get("metrics") or {}
        raw_value = metrics.get(primary_metric) if isinstance(metrics, dict) else None
        value = clean_float(raw_value) if raw_value is not None else None
        if model.get("status") != "succeeded" or value is None:
            unscored.append(
                ComparisonEntry(
                    model_id=str(model["model_id"]),
                    status=str(model.get("status", "unknown")),
                    value=None,
                    rank=None,
                )
            )
            continue
        scored.append((index, value, model))
    if direction == "higher":
        scored.sort(key=lambda item: (-item[1], item[0]))
    else:
        scored.sort(key=lambda item: (item[1], item[0]))
    entries: list[ComparisonEntry] = []
    best_model_id: str | None = None
    for rank, (_, value, model) in enumerate(scored, start=1):
        model_id = str(model["model_id"])
        if rank == 1:
            best_model_id = model_id
        entries.append(
            ComparisonEntry(model_id=model_id, status="succeeded", value=value, rank=rank)
        )
    entries.extend(unscored)
    return ComparisonResult(
        primary_metric=primary_metric,
        direction=direction,
        best_model_id=best_model_id,
        entries=entries,
    )
