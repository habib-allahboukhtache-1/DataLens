"""Prediction row builders and prediction statistics.

Prediction rows are stored in a JSON artifact per model and served to the
browser page by page; the full test prediction array is never sent in one
response.
"""

from typing import Any, Sequence

import numpy as np

from app.engines.ml.evaluation import clean_float
from app.engines.ml.schemas import PredictionRow


def build_classification_predictions(
    *,
    original_indices: Sequence[int],
    y_true: Sequence[str],
    y_pred: Sequence[str],
    classes: Sequence[str],
    probabilities: np.ndarray | None,
) -> list[PredictionRow]:
    class_list = [str(label) for label in classes]
    rows: list[PredictionRow] = []
    for position, index in enumerate(original_indices):
        actual = str(y_true[position])
        predicted = str(y_pred[position])
        probability_map: dict[str, float] | None = None
        if probabilities is not None:
            probability_map = {}
            for class_position, label in enumerate(class_list):
                value = clean_float(probabilities[position, class_position])
                probability_map[label] = value if value is not None else 0.0
        rows.append(
            PredictionRow(
                index=int(index),
                actual=actual,
                predicted=predicted,
                correct=actual == predicted,
                probabilities=probability_map,
            )
        )
    return rows


def build_regression_predictions(
    *,
    original_indices: Sequence[int],
    y_true: Sequence[float],
    y_pred: Sequence[float],
) -> list[PredictionRow]:
    rows: list[PredictionRow] = []
    for position, index in enumerate(original_indices):
        actual = float(y_true[position])
        predicted = float(y_pred[position])
        # Residual = actual - predicted (positive means the model under-predicted).
        residual = actual - predicted
        rows.append(
            PredictionRow(
                index=int(index),
                actual=clean_float(actual),
                predicted=clean_float(predicted),
                residual=clean_float(residual),
                abs_error=clean_float(abs(residual)),
            )
        )
    return rows


def classification_prediction_stats(rows: Sequence[PredictionRow]) -> dict[str, Any]:
    total = len(rows)
    correct = sum(1 for row in rows if row.correct)
    incorrect = total - correct
    return {
        "total": total,
        "correct": correct,
        "incorrect": incorrect,
        "accuracy": clean_float(correct / total) if total else None,
    }


def regression_prediction_stats(rows: Sequence[PredictionRow]) -> dict[str, Any]:
    total = len(rows)
    if total == 0:
        return {
            "total": 0,
            "mean_absolute_error": None,
            "max_absolute_error": None,
            "mean_residual": None,
        }
    abs_errors = [float(row.abs_error or 0.0) for row in rows]
    residuals = [float(row.residual or 0.0) for row in rows]
    return {
        "total": total,
        "mean_absolute_error": clean_float(float(np.mean(abs_errors))),
        "max_absolute_error": clean_float(float(np.max(abs_errors))),
        "mean_residual": clean_float(float(np.mean(residuals))),
    }


def prediction_stats(task_type: str, rows: Sequence[PredictionRow]) -> dict[str, Any]:
    if task_type == "classification":
        return classification_prediction_stats(rows)
    return regression_prediction_stats(rows)


def filter_predictions(
    rows: Sequence[PredictionRow],
    task_type: str,
    only_incorrect: bool,
) -> list[PredictionRow]:
    if not only_incorrect:
        return list(rows)
    if task_type == "classification":
        return [row for row in rows if row.correct is False]
    # For regression, "incorrect" is not a binary notion; the API ignores the
    # flag for regression and the UI hides the filter.
    return list(rows)


def serialize_prediction_row(row: PredictionRow) -> dict[str, Any]:
    if row.correct is not None:
        return {
            "index": row.index,
            "actual": row.actual,
            "predicted": row.predicted,
            "correct": row.correct,
            "probabilities": row.probabilities,
            "residual": row.residual,
            "abs_error": row.abs_error,
        }
    return {
        "index": row.index,
        "actual": row.actual,
        "predicted": row.predicted,
        "correct": row.correct,
        "probabilities": row.probabilities,
        "residual": row.residual,
        "abs_error": row.abs_error,
    }
