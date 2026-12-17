"""Pydantic models for the cleaning engine, its API and the operation catalog.

Operations are client-supplied definitions:

    {"id": "op_1", "type": "fill_missing", "columns": ["age"],
     "config": {"strategy": "mean"}}

``type`` is deliberately a plain string at the schema level: the engine
validates operation types and configurations so that an unknown/invalid
operation is reported per-operation in the validation response instead of
failing the whole request with a generic 422.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

OperationCategory = Literal[
    "Missing values",
    "Duplicates",
    "Data types",
    "Columns",
    "Text",
    "Numerical",
]

OperationStatus = Literal["valid", "invalid", "skipped"]
PipelineStatus = Literal["succeeded", "failed"]


class CleaningOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Client-generated unique operation identifier.")
    type: str = Field(description="Operation type, see GET /api/v1/cleaning/operations.")
    columns: list[str] = Field(
        default_factory=list,
        description="Target column(s). Empty where the operation does not use columns.",
    )
    config: dict[str, Any] = Field(
        default_factory=dict, description="Operation-specific configuration."
    )


class PipelineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operations: list[CleaningOperation] = Field(
        default_factory=list, max_length=200
    )


class ColumnSnapshot(BaseModel):
    name: str
    dtype: str


class OperationValidationResult(BaseModel):
    operation_id: str
    operation_type: str
    status: OperationStatus
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    summary: str = ""
    impact: str | None = Field(
        default=None, description="Human-readable, data-derived estimate of what changes."
    )
    estimated_affected: int | None = Field(
        default=None, description="Estimated number of affected rows/values/columns."
    )
    columns: list[str] = Field(default_factory=list)
    columns_before: list[ColumnSnapshot] = Field(
        default_factory=list,
        description=(
            "Schema produced by the preceding valid operations, i.e. the columns "
            "this operation was validated against."
        ),
    )
    resolved: dict[str, Any] = Field(
        default_factory=dict,
        description="Normalized parameters computed during validation (e.g. imputation values).",
    )


class OperationResult(BaseModel):
    operation_id: str
    operation_type: str
    status: Literal["succeeded"] = "succeeded"
    summary: str
    affected_rows: int = 0
    affected_values: int = 0
    affected_columns: int = 0
    details: dict[str, Any] = Field(default_factory=dict)


class PipelineValidationResponse(BaseModel):
    dataset_id: str
    valid: bool
    operations: list[OperationValidationResult]
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_columns: list[ColumnSnapshot] = Field(default_factory=list)
    result_columns: list[ColumnSnapshot] | None = Field(
        default=None, description="Projected schema when the pipeline is valid."
    )
    checked_at: datetime


class TableSummary(BaseModel):
    rows: int
    columns: int
    missing_cells: int
    columns_with_missing: int
    duplicate_rows: int = Field(description="Rows duplicated across all columns.")
    column_schema: list[ColumnSnapshot] = Field(default_factory=list)


class RowPreview(BaseModel):
    rows: list[dict[str, Any]] = Field(default_factory=list)
    returned: int
    total_rows: int
    truncated: bool


class RenamedColumn(BaseModel):
    from_name: str
    to_name: str


class DtypeChange(BaseModel):
    column: str
    before: str
    after: str


class PreviewChanges(BaseModel):
    row_delta: int
    column_delta: int
    missing_cells_delta: int
    duplicate_rows_delta: int
    added_columns: list[str] = Field(default_factory=list)
    removed_columns: list[str] = Field(default_factory=list)
    renamed_columns: list[RenamedColumn] = Field(default_factory=list)
    dtype_changes: list[DtypeChange] = Field(default_factory=list)


class PreviewResponse(BaseModel):
    dataset_id: str
    valid: bool
    operations: list[OperationValidationResult]
    execution: list[OperationResult] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    before: TableSummary
    after: TableSummary | None = None
    changes: PreviewChanges | None = None
    original_preview: RowPreview
    transformed_preview: RowPreview | None = None
    aggregate_scope: Literal["full_dataset"] = Field(
        default="full_dataset",
        description=(
            "Aggregate statistics (row/column counts, missing cells, duplicates, "
            "dtype changes) are computed exactly over the full dataset. Row previews "
            "are limited samples and never claim to be the full dataset."
        ),
    )
    preview_limit: int
    notes: list[str] = Field(default_factory=list)


# ----------------------------------------------------------------- operation catalog
class OperationFieldOption(BaseModel):
    value: str
    label: str


class OperationFieldSpec(BaseModel):
    name: str
    label: str
    kind: Literal["select", "text", "number"]
    required: bool = True
    options: list[OperationFieldOption] = Field(default_factory=list)
    placeholder: str | None = None
    default: str | float | None = None
    help: str | None = None


class OperationSpec(BaseModel):
    """UI/API metadata for one operation type (single source of truth)."""

    type: str
    category: OperationCategory
    label: str
    description: str
    columns_mode: Literal["required", "optional", "single", "none"]
    fields: list[OperationFieldSpec] = Field(default_factory=list)
    notes: str | None = Field(
        default=None, description="Mathematical / behavioural notes shown in the UI."
    )
