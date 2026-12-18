"""Pydantic schemas shared by the ML engine, validators and services.

Request configuration schemas live here (rather than only in the HTTP layer)
so the engine and validators can be tested without FastAPI.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TaskType = Literal["classification", "regression"]
ComputeBackendPreference = Literal["auto", "cpu", "gpu"]

CLASSIFICATION_ALGORITHMS: tuple[str, ...] = (
    "logistic_regression",
    "decision_tree_classifier",
    "random_forest_classifier",
    "knn_classifier",
    "svc_classifier",
    "xgboost_classifier",
)

REGRESSION_ALGORITHMS: tuple[str, ...] = (
    "linear_regression",
    "ridge_regression",
    "decision_tree_regressor",
    "random_forest_regressor",
    "knn_regressor",
    "svr_regressor",
    "xgboost_regressor",
)

ALGORITHMS_BY_TASK: dict[str, tuple[str, ...]] = {
    "classification": CLASSIFICATION_ALGORITHMS,
    "regression": REGRESSION_ALGORITHMS,
}

CLASSIFICATION_METRICS: tuple[str, ...] = (
    "accuracy",
    "f1_macro",
    "f1_weighted",
    "precision_macro",
    "precision_weighted",
    "recall_macro",
    "recall_weighted",
)

REGRESSION_METRICS: tuple[str, ...] = ("r2", "mae", "rmse", "mse")

# Metrics where a lower value is better.
LOWER_IS_BETTER: frozenset[str] = frozenset({"mae", "rmse", "mse"})

DEFAULT_PRIMARY_METRIC: dict[str, str] = {
    "classification": "accuracy",
    "regression": "r2",
}


class NumericalPreprocessing(BaseModel):
    model_config = ConfigDict(extra="forbid")

    missing_strategy: Literal["mean", "median", "constant"] = "mean"
    fill_value: float = 0.0
    scaling: Literal["standard", "minmax", "none"] = "standard"


class CategoricalPreprocessing(BaseModel):
    model_config = ConfigDict(extra="forbid")

    missing_strategy: Literal["most_frequent", "constant"] = "most_frequent"
    fill_value: str = "missing"
    encoding: Literal["onehot"] = "onehot"


class PreprocessingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    numerical: NumericalPreprocessing = Field(default_factory=NumericalPreprocessing)
    categorical: CategoricalPreprocessing = Field(default_factory=CategoricalPreprocessing)


class SplitConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_size: float = 0.2
    random_seed: int = Field(default=42, ge=0, le=2**32 - 1)
    stratify: bool = True


class AlgorithmSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    algorithm: str = Field(min_length=1, max_length=64)
    params: dict[str, Any] = Field(default_factory=dict)


class ExperimentConfig(BaseModel):
    """User-supplied experiment definition validated against a dataset."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    dataset_id: str = Field(min_length=1)
    task_type: TaskType
    target_column: str = Field(min_length=1)
    feature_columns: list[str] = Field(min_length=1)
    split: SplitConfig = Field(default_factory=SplitConfig)
    preprocessing: PreprocessingConfig = Field(default_factory=PreprocessingConfig)
    algorithms: list[AlgorithmSelection] = Field(min_length=1)
    # "auto" follows the global compute preference; cpu/gpu override it.
    compute_backend: ComputeBackendPreference = "auto"

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Experiment name cannot be blank.")
        return cleaned


class SplitSummary(BaseModel):
    total_rows: int
    usable_rows: int
    excluded_rows: int
    train_rows: int
    test_rows: int
    test_fraction: float
    random_seed: int
    stratify_requested: bool
    strategy: Literal["stratified", "random"]


class TargetInfo(BaseModel):
    column: str
    dtype: str
    kind: Literal["numeric", "categorical"]
    n_unique: int
    class_counts: dict[str, int] | None = None


class FeatureInfo(BaseModel):
    column: str
    dtype: str
    kind: Literal["numeric", "categorical"]
    missing_count: int


class ComputePlan(BaseModel):
    """How the requested compute backend resolves for this experiment."""

    requested: str
    effective: Literal["cpu", "gpu"]
    fallback: bool = False
    reason: str
    gpu_algorithms: list[str] = Field(default_factory=list)


class ValidationResponse(BaseModel):
    valid: bool
    errors: list[str]
    warnings: list[str]
    task_type: TaskType | None = None
    target: TargetInfo | None = None
    features: list[FeatureInfo] = Field(default_factory=list)
    split: SplitSummary | None = None
    available_classes: int | None = None
    compute: ComputePlan | None = None


class ResolvedAlgorithm(BaseModel):
    model_id: str
    algorithm: str
    display_name: str
    params: dict[str, Any]


class ModelOutcome(BaseModel):
    """Result of training (or failing to train) one model."""

    model_id: str
    algorithm: str
    display_name: str
    status: Literal["pending", "running", "succeeded", "failed"]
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


class PredictionRow(BaseModel):
    """One held-out test row prediction (paged in API responses)."""

    index: int
    actual: Any
    predicted: Any
    correct: bool | None = None
    probabilities: dict[str, float] | None = None
    residual: float | None = None
    abs_error: float | None = None


class PredictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rows: list[dict[str, Any]] = Field(min_length=1)


class PredictionResult(BaseModel):
    predicted_class: str | None = None
    predicted_value: float | None = None
    probabilities: dict[str, float] | None = None


class PredictResponse(BaseModel):
    experiment_id: str
    model_id: str
    task_type: TaskType
    predictions: list[PredictionResult]
