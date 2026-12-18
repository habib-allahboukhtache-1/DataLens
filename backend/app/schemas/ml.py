"""HTTP response schemas for the ML Laboratory API."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.engines.ml.schemas import (
    PredictionRow,
    SplitConfig,
    SplitSummary,
    TaskType,
)
from app.models.ml import MLExperimentRecord, MLModelRecord


class AlgorithmConfig(BaseModel):
    algorithm: str
    display_name: str
    params: dict[str, Any] = Field(default_factory=dict)


class ModelOut(BaseModel):
    model_id: str
    experiment_id: str
    algorithm: str
    display_name: str
    status: str
    position: int
    config: dict[str, Any] = Field(default_factory=dict)
    duration_ms: float | None = None
    train_rows: int | None = None
    test_rows: int | None = None
    metrics: dict[str, float | None] | None = None
    classification_report: dict[str, Any] | None = None
    confusion_matrix: dict[str, Any] | None = None
    classes: list[str] | None = None
    error_distribution: dict[str, Any] | None = None
    error: str | None = None
    artifact_filename: str | None = None
    created_at: datetime | None = None
    completed_at: datetime | None = None
    # Backend that actually fitted the model ("cpu" | "gpu"), once trained.
    compute_backend: str | None = None


class ExperimentSummary(BaseModel):
    id: str
    name: str
    dataset_id: str
    task_type: TaskType
    target_column: str
    status: str
    error: str | None = None
    created_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    model_count: int = 0
    succeeded_models: int = 0
    failed_models: int = 0
    # Requested compute preference for this experiment ("auto" | "cpu" | "gpu").
    compute_backend: str = "auto"


class ExperimentDetail(ExperimentSummary):
    feature_columns: list[str]
    split: SplitConfig
    preprocessing: dict[str, Any]
    split_summary: SplitSummary | None = None
    algorithms: list[AlgorithmConfig] = Field(default_factory=list)
    models: list[ModelOut] = Field(default_factory=list)


class ModelStatusOut(BaseModel):
    model_id: str
    algorithm: str
    display_name: str
    status: str
    duration_ms: float | None = None
    error: str | None = None
    compute_backend: str | None = None


class ExperimentStatus(BaseModel):
    experiment_id: str
    status: str
    error: str | None = None
    created_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    total_models: int
    completed_models: int
    succeeded_models: int
    failed_models: int
    pending_models: int
    running_models: int
    progress_fraction: float
    models: list[ModelStatusOut]


class ComparisonRow(BaseModel):
    rank: int | None = None
    model_id: str
    display_name: str
    algorithm: str
    status: str
    value: float | None = None
    metrics: dict[str, float | None] = Field(default_factory=dict)
    duration_ms: float | None = None
    train_rows: int | None = None
    test_rows: int | None = None
    error: str | None = None
    compute_backend: str | None = None


class ExperimentResults(BaseModel):
    experiment_id: str
    name: str
    task_type: TaskType
    status: str
    split: SplitSummary | None = None
    primary_metric: str
    metric_direction: Literal["higher", "lower"]
    best_model_id: str | None = None
    best_model_note: str
    comparison: list[ComparisonRow]


class PredictionPage(BaseModel):
    experiment_id: str
    model_id: str
    display_name: str
    task_type: TaskType
    target_column: str
    classes: list[str] | None = None
    total: int
    filtered_total: int
    page: int
    page_size: int
    total_pages: int
    only_incorrect: bool
    stats: dict[str, Any]
    error_distribution: dict[str, Any] | None = None
    rows: list[PredictionRow]


class ModelDetail(ModelOut):
    task_type: TaskType
    target_column: str
    feature_columns: list[str]
    numeric_columns: list[str]
    categorical_columns: list[str]
    artifact_available: bool


def to_model_out(record: MLModelRecord) -> ModelOut:
    return ModelOut(
        model_id=record.id,
        experiment_id=record.experiment_id,
        algorithm=record.algorithm,
        display_name=record.display_name,
        status=record.status,
        position=record.position,
        config=record.config,
        duration_ms=record.duration_ms,
        train_rows=record.train_rows,
        test_rows=record.test_rows,
        metrics=record.metrics,
        classification_report=record.classification_report,
        confusion_matrix=record.confusion_matrix,
        classes=record.classes,
        error_distribution=record.error_distribution,
        error=record.error,
        artifact_filename=record.artifact_filename,
        created_at=record.created_at,
        completed_at=record.completed_at,
        compute_backend=record.compute_backend,
    )


def to_experiment_summary(
    record: MLExperimentRecord, models: list[MLModelRecord]
) -> ExperimentSummary:
    succeeded = sum(1 for model in models if model.status == "succeeded")
    failed = sum(1 for model in models if model.status == "failed")
    return ExperimentSummary(
        id=record.id,
        name=record.name,
        dataset_id=record.dataset_id,
        task_type=record.task_type,  # type: ignore[arg-type]
        target_column=record.target_column,
        status=record.status,
        error=record.error,
        created_at=record.created_at,
        started_at=record.started_at,
        completed_at=record.completed_at,
        model_count=len(models),
        succeeded_models=succeeded,
        failed_models=failed,
        compute_backend=record.compute_backend,
    )


def to_experiment_detail(
    record: MLExperimentRecord, models: list[MLModelRecord]
) -> ExperimentDetail:
    summary = to_experiment_summary(record, models)
    return ExperimentDetail(
        **summary.model_dump(),
        feature_columns=record.feature_columns,
        split=SplitConfig(**record.split_config),
        preprocessing=record.preprocessing_config,
        split_summary=SplitSummary(**record.split_summary)
        if record.split_summary is not None
        else None,
        algorithms=[AlgorithmConfig(**item) for item in record.algorithms],
        models=[to_model_out(model) for model in models],
    )
