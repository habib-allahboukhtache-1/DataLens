"""Preview helpers: full-dataset summaries, row samples and change tracking.

Aggregates (rows, columns, missing cells, duplicate rows, schema/dtype
changes) are computed from the actually transformed Polars DataFrame. Row
previews are sliced to a caller-provided limit so the full dataset is never
transferred to the browser.
"""

import math
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

import polars as pl

from app.engines.cleaning.operations import missing_count
from app.engines.cleaning.schemas import (
    ColumnSnapshot,
    DtypeChange,
    OperationResult,
    PreviewChanges,
    RenamedColumn,
    RowPreview,
    TableSummary,
)


def summarize_frame(df: pl.DataFrame) -> TableSummary:
    missing_per_column = [missing_count(df[column]) for column in df.columns]
    duplicate_rows = df.height - df.unique(maintain_order=False).height
    return TableSummary(
        rows=df.height,
        columns=df.width,
        missing_cells=int(sum(missing_per_column)),
        columns_with_missing=sum(1 for count in missing_per_column if count > 0),
        duplicate_rows=int(duplicate_rows),
        column_schema=[
            ColumnSnapshot(name=name, dtype=str(dtype))
            for name, dtype in df.schema.items()
        ],
    )


def sanitize_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return None if (math.isnan(value) or math.isinf(value)) else value
    if isinstance(value, int):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.isoformat()
    if isinstance(value, Decimal):
        result = float(value)
        return None if (math.isnan(result) or math.isinf(result)) else result
    if isinstance(value, str):
        return value
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, (list, tuple)):
        return [sanitize_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): sanitize_value(item) for key, item in value.items()}
    return str(value)


def serialize_rows(df: pl.DataFrame, limit: int) -> RowPreview:
    head = df.head(limit)
    rows = [
        {key: sanitize_value(value) for key, value in row.items()}
        for row in head.to_dicts()
    ]
    return RowPreview(
        rows=rows,
        returned=len(rows),
        total_rows=df.height,
        truncated=df.height > len(rows),
    )


def build_changes(
    original_df: pl.DataFrame,
    result_df: pl.DataFrame,
    before: TableSummary,
    after: TableSummary,
    execution: list[OperationResult],
) -> PreviewChanges:
    # Track where each original column ended up, following applied renames.
    current_of_original: dict[str, str] = {name: name for name in original_df.columns}
    for step in execution:
        if step.operation_type != "rename_column":
            continue
        old = step.details.get("from")
        new = step.details.get("to")
        if not isinstance(old, str) or not isinstance(new, str) or old == new:
            continue
        for original_name, current_name in list(current_of_original.items()):
            if current_name == old:
                current_of_original[original_name] = new

    after_names = list(result_df.columns)
    after_name_set = set(after_names)
    current_names = list(current_of_original.values())
    current_name_set = set(current_names)

    renamed = [
        RenamedColumn(from_name=original_name, to_name=current_name)
        for original_name, current_name in current_of_original.items()
        if current_name != original_name and current_name in after_name_set
    ]
    removed = [current for current in current_names if current not in after_name_set]
    added = [name for name in after_names if name not in current_name_set]

    dtype_changes: list[DtypeChange] = []
    for original_name, current_name in current_of_original.items():
        if current_name not in after_name_set:
            continue
        before_dtype = str(original_df.schema[original_name])
        after_dtype = str(result_df.schema[current_name])
        if before_dtype != after_dtype:
            dtype_changes.append(
                DtypeChange(column=current_name, before=before_dtype, after=after_dtype)
            )

    return PreviewChanges(
        row_delta=after.rows - before.rows,
        column_delta=after.columns - before.columns,
        missing_cells_delta=after.missing_cells - before.missing_cells,
        duplicate_rows_delta=after.duplicate_rows - before.duplicate_rows,
        added_columns=added,
        removed_columns=removed,
        renamed_columns=renamed,
        dtype_changes=dtype_changes,
    )
