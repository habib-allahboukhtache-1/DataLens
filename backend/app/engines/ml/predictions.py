"""Prediction row builders and prediction statistics.

Prediction rows are stored in a JSON artifact per model and served to the
browser page by page; the full test prediction array is never sent in one
response.
"""

import math
from collections.abc import Sequence
from typing import Any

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


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def validate_raw_prediction_rows(
    task_type: str, raw_rows: Any
) -> list[dict[str, Any]]:
    """Validate the structure of prediction rows loaded from an artifact.

    Raises ``ValueError`` when the payload is malformed (e.g. a truncated or
    hand-edited file) so callers can surface an ``artifact_unavailable`` error
    rather than a 500 response.
    """
    if not isinstance(raw_rows, list):
        raise TypeError("Prediction rows must be a list.")
    normalized: list[dict[str, Any]] = []
    for position, raw in enumerate(raw_rows):
        if not isinstance(raw, dict):
            raise TypeError(f"Prediction row {position} is not an object.")
        index = raw.get("index")
        if isinstance(index, bool) or not isinstance(index, int):
            raise TypeError(f"Prediction row {position} has an invalid index.")
        if "actual" not in raw or "predicted" not in raw:
            raise ValueError(f"Prediction row {position} is missing actual/predicted values.")
        if task_type == "classification":
            correct = raw.get("correct")
            if not isinstance(correct, bool):
                raise ValueError(f"Prediction row {position} has an invalid correctness flag.")
            probabilities = raw.get("probabilities")
            if probabilities is not None:
                if not isinstance(probabilities, dict):
                    raise ValueError(f"Prediction row {position} has invalid probabilities.")
                for key, value in probabilities.items():
                    if not isinstance(key, str) or not _is_number(value):
                        raise ValueError(
                            f"Prediction row {position} has invalid probabilities."
                        )
            normalized.append(
                {
                    "index": index,
                    "actual": str(raw["actual"]),
                    "predicted": str(raw["predicted"]),
                    "correct": correct,
                    "probabilities": probabilities,
                    "residual": None,
                    "abs_error": None,
                }
            )
        else:
            actual, predicted = raw["actual"], raw["predicted"]
            if not (_is_number(actual) and _is_number(predicted)):
                raise ValueError(
                    f"Prediction row {position} has non-numeric actual/predicted values."
                )
            for key in ("residual", "abs_error"):
                value = raw.get(key)
                if value is not None and not _is_number(value):
                    raise ValueError(f"Prediction row {position} has an invalid {key}.")
            normalized.append(
                {
                    "index": index,
                    "actual": float(actual),
                    "predicted": float(predicted),
                    "correct": None,
                    "probabilities": None,
                    "residual": raw.get("residual"),
                    "abs_error": raw.get("abs_error"),
                }
            )
    return normalized


def filter_raw_rows(
    rows: Sequence[dict[str, Any]], task_type: str, only_incorrect: bool
) -> list[dict[str, Any]]:
    if only_incorrect and task_type == "classification":
        return [row for row in rows if row["correct"] is False]
    return list(rows)


def raw_prediction_stats(task_type: str, rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    if task_type == "classification":
        correct = sum(1 for row in rows if row["correct"] is True)
        return {
            "total": total,
            "correct": correct,
            "incorrect": total - correct,
            "accuracy": clean_float(correct / total) if total else None,
        }
    if total == 0:
        return {
            "total": 0,
            "mean_absolute_error": None,
            "max_absolute_error": None,
            "mean_residual": None,
        }
    abs_errors = [float(row["abs_error"] or 0.0) for row in rows]
    residuals = [float(row["residual"] or 0.0) for row in rows]
    return {
        "total": total,
        "mean_absolute_error": clean_float(float(np.mean(abs_errors))),
        "max_absolute_error": clean_float(float(np.max(abs_errors))),
        "mean_residual": clean_float(float(np.mean(residuals))),
    }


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
