"""Cleaning catalog, pipeline validation and real preview tools.

The assistant can inspect and preview - never apply. Applying a pipeline
remains an explicit user action in the Cleaning Studio with its own
confirmation dialog.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.engines.assistant.safety.validators import truncate
from app.engines.assistant.tools.tool_registry import ToolContext, ToolRegistry, ToolSpec
from app.engines.cleaning.catalog import OPERATION_SPECS
from app.engines.cleaning.schemas import CleaningOperation

MAX_PIPELINE_OPERATIONS = 20
MAX_REPORTED_ERRORS = 10


class _DatasetArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str | None = Field(
        default=None,
        description="Dataset id; defaults to the dataset bound to this conversation.",
    )


class OperationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str = Field(
        min_length=1, max_length=64, description="Operation type from the catalog."
    )
    columns: list[str] = Field(default_factory=list, max_length=50)
    config: dict[str, Any] = Field(default_factory=dict)


class _PipelineArgs(_DatasetArgs):
    operations: list[OperationInput] = Field(
        min_length=1,
        max_length=MAX_PIPELINE_OPERATIONS,
        description="Ordered cleaning operations to validate or preview.",
    )
    preview_limit: int = Field(
        default=5, ge=1, le=20, description="Sample rows computed per preview table (max 20)."
    )


def _to_operations(inputs: list[OperationInput]) -> list[CleaningOperation]:
    return [
        CleaningOperation(
            id=f"op{index + 1}",
            type=item.type,
            columns=list(item.columns),
            config=dict(item.config),
        )
        for index, item in enumerate(inputs)
    ]


def _operation_summaries(operations: list[Any], limit: int = MAX_PIPELINE_OPERATIONS) -> list[dict]:
    summaries = []
    for operation in operations[:limit]:
        entry: dict[str, Any] = {
            "operation": operation.operation_type,
            "status": str(operation.status),
            "summary": truncate(operation.summary, 160),
        }
        if operation.errors:
            entry["errors"] = [truncate(error, 200) for error in operation.errors[:3]]
        if operation.warnings:
            entry["warnings"] = [truncate(warning, 200) for warning in operation.warnings[:3]]
        if operation.impact:
            entry["impact"] = truncate(operation.impact, 200)
        summaries.append(entry)
    return summaries


def get_available_cleaning_operations(_args: _DatasetArgs, _context: ToolContext) -> dict:
    operations = []
    for spec in OPERATION_SPECS:
        operations.append(
            {
                "type": spec.type,
                "label": spec.label,
                "category": str(spec.category),
                "description": truncate(spec.description, 160),
                "columns_mode": spec.columns_mode,
                "fields": [
                    {
                        "name": field.name,
                        "kind": field.kind,
                        "required": field.required,
                        "default": field.default,
                        "options": [option.value for option in field.options],
                    }
                    for field in spec.fields
                ],
            }
        )
    return {
        "operations": operations,
        "note": (
            "Operations run in order. Column names refer to the schema produced by "
            "earlier operations."
        ),
    }


def validate_cleaning_pipeline(args: _PipelineArgs, context: ToolContext) -> dict:
    operations = _to_operations(args.operations)
    response = context.cleaning_service.validate(args.dataset_id, operations)
    return {
        "dataset_id": response.dataset_id,
        "valid": response.valid,
        "errors": [truncate(error, 240) for error in response.errors[:MAX_REPORTED_ERRORS]],
        "warnings": [truncate(warning, 240) for warning in response.warnings[:MAX_REPORTED_ERRORS]],
        "operations": _operation_summaries(response.operations),
        "result_columns": [column.name for column in (response.result_columns or [])],
        "note": "Validation only - nothing was executed or saved.",
    }


def preview_cleaning_pipeline(args: _PipelineArgs, context: ToolContext) -> dict:
    operations = _to_operations(args.operations)
    response = context.cleaning_service.preview(
        args.dataset_id, operations, preview_limit=args.preview_limit
    )
    before = response.before
    after = response.after
    payload: dict[str, Any] = {
        "dataset_id": response.dataset_id,
        "valid": response.valid,
        "errors": [truncate(error, 240) for error in response.errors[:MAX_REPORTED_ERRORS]],
        "warnings": [truncate(warning, 240) for warning in response.warnings[:MAX_REPORTED_ERRORS]],
        "before": {
            "rows": before.rows,
            "columns": before.columns,
            "missing_cells": before.missing_cells,
            "duplicate_rows": before.duplicate_rows,
        },
        "after": (
            {
                "rows": after.rows,
                "columns": after.columns,
                "missing_cells": after.missing_cells,
                "duplicate_rows": after.duplicate_rows,
            }
            if after is not None
            else None
        ),
        "changes": response.changes.model_dump() if response.changes is not None else None,
        "execution": [
            {
                "operation": item.operation_type,
                "summary": truncate(item.summary, 160),
                "affected_rows": item.affected_rows,
                "affected_values": item.affected_values,
            }
            for item in response.execution[:MAX_PIPELINE_OPERATIONS]
        ],
        "operations": _operation_summaries(response.operations),
        "preview_limit": response.preview_limit,
        "aggregate_scope": response.aggregate_scope,
        "note": (
            "Temporary in-memory preview - the source dataset is unchanged and nothing "
            "was saved. Row sample tables are available in the Cleaning Studio UI and are "
            "intentionally omitted here."
        ),
    }
    return payload


def register_cleaning_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolSpec(
            name="get_available_cleaning_operations",
            label="Listing cleaning operations",
            description="All supported cleaning operation types with their configurable fields.",
            args_model=_DatasetArgs,
            handler=get_available_cleaning_operations,
        )
    )
    registry.register(
        ToolSpec(
            name="validate_cleaning_pipeline",
            label="Validating a cleaning pipeline",
            description=(
                "Validate an ordered list of cleaning operations against the real data "
                "schema without executing them."
            ),
            args_model=_PipelineArgs,
            handler=validate_cleaning_pipeline,
            dataset_scoped=True,
        )
    )
    registry.register(
        ToolSpec(
            name="preview_cleaning_pipeline",
            label="Previewing a cleaning pipeline",
            description=(
                "Execute a cleaning pipeline in memory and return exact aggregate "
                "before/after statistics and detected changes. Never saves anything."
            ),
            args_model=_PipelineArgs,
            handler=preview_cleaning_pipeline,
            dataset_scoped=True,
        )
    )
