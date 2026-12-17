"""Pipeline orchestration for the cleaning engine.

The engine validates and executes operations strictly in their configured
order. Each operation is validated against the schema and data produced by
the preceding valid operations, then executed by Polars. Execution of an
invalid pipeline stops at the first invalid operation; subsequent operations
are reported as ``skipped`` rather than cascading confusing errors.

The engine is framework-independent: routes and services pass a Polars
DataFrame and receive plain Pydantic/dataclass results.
"""

from dataclasses import dataclass

import polars as pl

from app.engines.cleaning.catalog import SPECS_BY_TYPE
from app.engines.cleaning.operations import apply_operation
from app.engines.cleaning.schemas import (
    CleaningOperation,
    ColumnSnapshot,
    OperationResult,
    OperationValidationResult,
)
from app.engines.cleaning.validators import validate_operation

MAX_OPERATIONS = 200


@dataclass
class CleaningOutcome:
    valid: bool
    validations: list[OperationValidationResult]
    executions: list[OperationResult]
    result_df: pl.DataFrame | None
    errors: list[str]
    warnings: list[str]


class PolarsCleaningEngine:
    """CPU transformation engine: validate + execute a pipeline on a DataFrame."""

    def run(self, df: pl.DataFrame, operations: list[CleaningOperation]) -> CleaningOutcome:
        if not operations:
            return CleaningOutcome(
                valid=False,
                validations=[],
                executions=[],
                result_df=None,
                errors=["Add at least one operation to the pipeline."],
                warnings=[],
            )
        if len(operations) > MAX_OPERATIONS:
            return CleaningOutcome(
                valid=False,
                validations=[],
                executions=[],
                result_df=None,
                errors=[f"A pipeline may contain at most {MAX_OPERATIONS} operations."],
                warnings=[],
            )

        validations: list[OperationValidationResult] = []
        executions: list[OperationResult] = []
        errors: list[str] = []
        warnings: list[str] = []
        current = df
        seen_ids: set[str] = set()
        failed = False

        for op in operations:
            schema_before = [
                ColumnSnapshot(name=name, dtype=str(dtype))
                for name, dtype in current.schema.items()
            ]
            if failed:
                validations.append(
                    OperationValidationResult(
                        operation_id=op.id,
                        operation_type=op.type,
                        status="skipped",
                        warnings=["Not evaluated because an earlier operation is invalid."],
                        summary=SPECS_BY_TYPE[op.type].label if op.type in SPECS_BY_TYPE else op.type,
                        columns=list(op.columns),
                        columns_before=schema_before,
                    )
                )
                continue

            base_errors: list[str] = []
            if not op.id or not op.id.strip():
                base_errors.append("Operation id must not be empty.")
            elif len(op.id) > 100:
                base_errors.append("Operation id must be at most 100 characters.")
            if op.id in seen_ids:
                base_errors.append(
                    f"Operation id '{op.id}' is duplicated; every operation id must be unique."
                )
            seen_ids.add(op.id)

            if base_errors:
                validation = OperationValidationResult(
                    operation_id=op.id,
                    operation_type=op.type,
                    status="invalid",
                    errors=base_errors,
                    summary=SPECS_BY_TYPE[op.type].label if op.type in SPECS_BY_TYPE else op.type,
                    columns=list(op.columns),
                    columns_before=schema_before,
                )
            else:
                validation = validate_operation(op, current)
                validation = validation.model_copy(update={"columns_before": schema_before})

            if validation.errors:
                validations.append(validation)
                for message in validation.errors:
                    errors.append(f"Operation '{op.id}' ({op.type}): {message}")
                for message in validation.warnings:
                    warnings.append(f"Operation '{op.id}' ({op.type}): {message}")
                failed = True
                continue

            validations.append(validation)
            for message in validation.warnings:
                warnings.append(f"Operation '{op.id}' ({op.type}): {message}")

            try:
                new_df, execution = apply_operation(current, op, validation.resolved)
            except Exception as exc:  # noqa: BLE001 - execution must fail cleanly, not partially
                message = f"Execution failed: {exc}"
                validations[-1] = validation.model_copy(
                    update={"status": "invalid", "errors": [*validation.errors, message]}
                )
                errors.append(f"Operation '{op.id}' ({op.type}): {message}")
                failed = True
                continue

            executions.append(execution)
            current = new_df

        return CleaningOutcome(
            valid=not failed,
            validations=validations,
            executions=executions,
            result_df=None if failed else current,
            errors=errors,
            warnings=warnings,
        )
