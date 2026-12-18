"""ML experiment listing, results and model detail tools.

All values come from persisted experiment records - the assistant never
retrains, edits or deletes experiments.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.engines.assistant.safety.validators import ToolError, truncate
from app.engines.assistant.tools.tool_registry import ToolContext, ToolRegistry, ToolSpec

MAX_LISTED_EXPERIMENTS = 20
MAX_COMPARISON_ROWS = 12


class _NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _ResultsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    experiment_id: str = Field(min_length=1, max_length=64)
    primary_metric: str | None = Field(
        default=None, max_length=64, description="Optional metric key to rank by."
    )


class _ModelArgs(_ResultsArgs):
    model_id: str = Field(min_length=1, max_length=64)


def _ensure_experiment_scope(context: ToolContext, experiment_id: str) -> Any:
    """Fetch the experiment and enforce the conversation's dataset boundary."""
    experiment = context.ml_service.get_experiment(experiment_id)
    if context.dataset_id is not None and experiment.dataset_id != context.dataset_id:
        raise ToolError(
            "experiment_out_of_scope",
            "This conversation is bound to a different dataset; its experiments "
            "cannot be inspected here.",
        )
    return experiment


def list_ml_experiments(_args: _NoArgs, context: ToolContext) -> dict:
    experiments = context.ml_service.list_experiments()
    if context.dataset_id is not None:
        experiments = [
            experiment for experiment in experiments if experiment.dataset_id == context.dataset_id
        ]
    items = [
        {
            "id": experiment.id,
            "name": experiment.name,
            "task_type": experiment.task_type,
            "target": experiment.target_column,
            "status": experiment.status,
            "models": experiment.model_count,
            "succeeded": experiment.succeeded_models,
            "failed": experiment.failed_models,
            "compute_backend": experiment.compute_backend,
        }
        for experiment in experiments[:MAX_LISTED_EXPERIMENTS]
    ]
    return {"experiments": items, "total": len(experiments), "truncated": len(experiments) > len(items)}


def get_experiment_results(args: _ResultsArgs, context: ToolContext) -> dict:
    _ensure_experiment_scope(context, args.experiment_id)
    results = context.ml_service.get_results(args.experiment_id, args.primary_metric)
    split = results.split
    comparison = []
    for row in results.comparison[:MAX_COMPARISON_ROWS]:
        comparison.append(
            {
                "rank": row.rank,
                "model_id": row.model_id,
                "model": row.display_name,
                "algorithm": row.algorithm,
                "status": row.status,
                "value": row.value,
                "metrics": row.metrics,
                "duration_ms": row.duration_ms,
                "train_rows": row.train_rows,
                "test_rows": row.test_rows,
                "error": truncate(row.error, 160) if row.error else None,
                "compute_backend": row.compute_backend,
            }
        )
    return {
        "experiment_id": results.experiment_id,
        "name": results.name,
        "task_type": results.task_type,
        "status": results.status,
        "primary_metric": results.primary_metric,
        "metric_direction": results.metric_direction,
        "best_model_id": results.best_model_id,
        "best_model_note": truncate(results.best_model_note, 300),
        "comparison": comparison,
        "comparison_truncated": len(results.comparison) > MAX_COMPARISON_ROWS,
        "split": (
            {
                "train_rows": split.train_rows,
                "test_rows": split.test_rows,
                "excluded_rows": split.excluded_rows,
                "test_fraction": split.test_fraction,
                "strategy": split.strategy,
            }
            if split is not None
            else None
        ),
        "note": "Metrics are computed on the held-out test split of this experiment.",
    }


def get_model_details(args: _ModelArgs, context: ToolContext) -> dict:
    _ensure_experiment_scope(context, args.experiment_id)
    detail = context.ml_service.get_model_detail(args.experiment_id, args.model_id)
    return {
        "model_id": detail.model_id,
        "display_name": detail.display_name,
        "algorithm": detail.algorithm,
        "status": detail.status,
        "task_type": detail.task_type,
        "target_column": detail.target_column,
        "metrics": detail.metrics,
        "duration_ms": detail.duration_ms,
        "train_rows": detail.train_rows,
        "test_rows": detail.test_rows,
        "artifact_available": detail.artifact_available,
        "compute_backend": detail.compute_backend,
        "params": (detail.config or {}).get("params"),
        "error": truncate(detail.error, 300) if detail.error else None,
    }


def register_ml_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolSpec(
            name="list_ml_experiments",
            label="Listing ML experiments",
            description="List stored ML experiments with status and model counts.",
            args_model=_NoArgs,
            handler=list_ml_experiments,
        )
    )
    registry.register(
        ToolSpec(
            name="get_experiment_results",
            label="Retrieving experiment results",
            description="Ranked model comparison and best-model summary for one experiment.",
            args_model=_ResultsArgs,
            handler=get_experiment_results,
        )
    )
    registry.register(
        ToolSpec(
            name="get_model_details",
            label="Retrieving model details",
            description="Metrics, hyperparameters, backend and artifact status for one model.",
            args_model=_ModelArgs,
            handler=get_model_details,
        )
    )
