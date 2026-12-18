"""Compact ML experiment context for prompts."""

from typing import Any

from app.services.ml_service import MLService


class ExperimentContextBuilder:
    def __init__(self, ml_service: MLService, limit: int = 10) -> None:
        self._ml = ml_service
        self._limit = limit

    def summary(self, dataset_id: str | None = None) -> list[dict[str, Any]]:
        experiments = self._ml.list_experiments()
        if dataset_id is not None:
            experiments = [
                experiment for experiment in experiments if experiment.dataset_id == dataset_id
            ]
        compact: list[dict[str, Any]] = []
        for experiment in experiments[: self._limit]:
            compact.append(
                {
                    "id": experiment.id,
                    "name": experiment.name,
                    "task_type": experiment.task_type,
                    "target_column": experiment.target_column,
                    "status": experiment.status,
                    "models": experiment.model_count,
                    "succeeded_models": experiment.succeeded_models,
                    "failed_models": experiment.failed_models,
                    "compute_backend": experiment.compute_backend,
                    "created_at": (
                        experiment.created_at.isoformat() if experiment.created_at else None
                    ),
                }
            )
        return compact
