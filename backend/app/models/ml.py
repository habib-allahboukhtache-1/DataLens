"""Domain models for persisted ML experiments and trained models."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

EXPERIMENT_STATUSES = (
    "created",
    "queued",
    "running",
    "completed",
    "completed_with_errors",
    "failed",
)
TERMINAL_EXPERIMENT_STATUSES = frozenset({"completed", "completed_with_errors", "failed"})
MODEL_STATUSES = ("pending", "running", "succeeded", "failed")


@dataclass
class MLExperimentRecord:
    """Metadata for one saved ML experiment (config + execution state)."""

    id: str
    name: str
    dataset_id: str
    task_type: str
    target_column: str
    feature_columns: list[str]
    split_config: dict[str, Any]
    preprocessing_config: dict[str, Any]
    algorithms: list[dict[str, Any]]
    split_summary: dict[str, Any] | None = None
    numeric_columns: list[str] | None = None
    categorical_columns: list[str] | None = None
    status: str = "created"
    error: str | None = None
    created_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    # Requested compute preference ("auto" | "cpu" | "gpu").
    compute_backend: str = "auto"
    # Account that owns this experiment (NULL for pre-multi-user data).
    owner_id: str | None = None


@dataclass
class MLModelRecord:
    """One model slot inside an experiment (pending → running → succeeded/failed)."""

    id: str
    experiment_id: str
    algorithm: str
    display_name: str
    status: str = "pending"
    position: int = 0
    config: dict[str, Any] = field(default_factory=dict)
    duration_ms: float | None = None
    train_rows: int | None = None
    test_rows: int | None = None
    metrics: dict[str, float | None] | None = None
    classification_report: dict[str, Any] | None = None
    confusion_matrix: dict[str, Any] | None = None
    classes: list[str] | None = None
    error_distribution: dict[str, Any] | None = None
    # Backend that actually fitted this model ("cpu" | "gpu"), once known.
    compute_backend: str | None = None
    error: str | None = None
    artifact_filename: str | None = None
    created_at: datetime | None = None
    completed_at: datetime | None = None
