"""Profiling, quality, distribution, correlation and statistic tools.

Every number returned here comes from the real profiling engine or a Polars
computation over the stored dataset - the assistant is never asked to estimate.
"""

import math
from typing import Any

import polars as pl
from pydantic import BaseModel, ConfigDict, Field

from app.engines.assistant.safety.validators import ToolError, truncate
from app.engines.assistant.tools.tool_registry import ToolContext, ToolRegistry, ToolSpec
from app.engines.csv import scan_dataset_csv

MAX_PROFILE_COLUMNS = 60
MAX_QUALITY_ISSUES = 25
MAX_OUTLIERS = 15
MAX_CORRELATION_PAIRS = 20
MAX_MISSING_COLUMNS = 20


class _DatasetArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str | None = Field(
        default=None,
        description="Dataset id; defaults to the dataset bound to this conversation.",
    )


class _DistributionArgs(_DatasetArgs):
    column: str = Field(min_length=1, max_length=200, description="Column name.")
    bins: int = Field(default=20, ge=2, le=100, description="Histogram bins for numeric columns.")
    top_n: int = Field(default=10, ge=1, le=50, description="Top categories for categorical columns.")


STATISTICS = (
    "mean",
    "median",
    "min",
    "max",
    "std",
    "sum",
    "missing",
    "unique",
    "quantile",
)
NUMERIC_STATISTICS = {"mean", "median", "min", "max", "std", "sum", "quantile"}


class _StatisticArgs(_DatasetArgs):
    column: str = Field(min_length=1, max_length=200, description="Column name.")
    statistic: str = Field(description="One of: " + ", ".join(STATISTICS) + ".")
    quantile: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Quantile level (0-1) when statistic=quantile."
    )


def _round(value: float | None, digits: int = 6) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return round(number, digits)


def get_dataset_profile(args: _DatasetArgs, context: ToolContext) -> dict[str, Any]:
    profile = context.profiling_service.profile(args.dataset_id)
    overview = profile.overview
    columns: list[dict[str, Any]] = []
    for column in profile.columns[:MAX_PROFILE_COLUMNS]:
        entry: dict[str, Any] = {
            "name": column.name,
            "dtype": column.dtype,
            "kind": str(column.kind),
            "missing": column.missing_values,
            "missing_pct": _round(column.missing_percentage, 2),
            "unique": column.unique_values,
        }
        if column.numeric_stats is not None:
            stats = column.numeric_stats
            entry["numeric"] = {
                key: _round(getattr(stats, key))
                for key in ("mean", "median", "std", "min", "max", "q1", "q3", "skewness")
            }
        if column.datetime_stats is not None:
            entry["datetime"] = {
                "min": column.datetime_stats.min,
                "max": column.datetime_stats.max,
                "range_days": _round(column.datetime_stats.range_days, 2),
            }
        if column.top_categories:
            entry["top_categories"] = [
                {"value": truncate(category.value, 60), "count": category.count}
                for category in column.top_categories[:5]
            ]
        columns.append(entry)
    return {
        "dataset_id": profile.dataset_id,
        "overview": {
            "rows": overview.rows,
            "columns": overview.columns,
            "file_size_bytes": overview.file_size_bytes,
            "memory_estimate_bytes": overview.memory_estimate_bytes,
            "duplicate_rows": overview.duplicate_rows,
            "columns_with_missing": overview.columns_with_missing,
            "total_missing_cells": overview.total_missing_cells,
            "type_distribution": overview.type_distribution,
        },
        "column_details": columns,
        "truncated": len(profile.columns) > MAX_PROFILE_COLUMNS,
        "generated_at": profile.generated_at.isoformat(),
    }


def get_data_quality_report(args: _DatasetArgs, context: ToolContext) -> dict[str, Any]:
    report = context.profiling_service.quality(args.dataset_id)
    return {
        "dataset_id": report.dataset_id,
        "duplicate_rows": report.duplicate_rows,
        "total_missing_cells": report.total_missing_cells,
        "missing_percentage": _round(report.missing_percentage, 2),
        "columns_with_missing": [
            {
                "column": item.column,
                "missing": item.missing_values,
                "pct": _round(item.missing_percentage, 2),
            }
            for item in report.columns_with_missing[:MAX_MISSING_COLUMNS]
        ],
        "constant_columns": report.constant_columns[:MAX_MISSING_COLUMNS],
        "high_cardinality_columns": report.high_cardinality_columns[:MAX_MISSING_COLUMNS],
        "outlier_candidates": [
            {
                "column": candidate.column,
                "outliers": candidate.outlier_count,
                "pct": _round(candidate.outlier_percentage, 2),
                "lower_fence": _round(candidate.lower_fence),
                "upper_fence": _round(candidate.upper_fence),
            }
            for candidate in report.outlier_candidates[:MAX_OUTLIERS]
        ],
        "issues": [
            {
                "code": issue.code,
                "severity": str(issue.severity),
                "column": issue.column,
                "message": truncate(issue.message, 220),
            }
            for issue in report.issues[:MAX_QUALITY_ISSUES]
        ],
        "issues_truncated": len(report.issues) > MAX_QUALITY_ISSUES,
        "generated_at": report.generated_at.isoformat(),
    }


def get_column_distribution(args: _DistributionArgs, context: ToolContext) -> dict[str, Any]:
    distribution = context.profiling_service.distribution(
        args.dataset_id, args.column, args.bins, args.top_n
    )
    return {
        "dataset_id": distribution.dataset_id,
        "column": distribution.column,
        "kind": str(distribution.kind),
        "total_rows": distribution.total_rows,
        "non_null_values": distribution.non_null_values,
        "missing_values": distribution.missing_values,
        "histogram": [
            {"lower": _round(bin.lower), "upper": _round(bin.upper), "count": bin.count}
            for bin in distribution.histogram
        ],
        "categories": [
            {"value": truncate(category.value, 60), "count": category.count}
            for category in distribution.categories
        ],
        "other_count": distribution.other_count,
        "method": truncate(distribution.method or "", 200) or None,
    }


def get_correlations(args: _DatasetArgs, context: ToolContext) -> dict[str, Any]:
    response = context.profiling_service.correlations(args.dataset_id)
    pairs: list[dict[str, Any]] = []
    for i, a in enumerate(response.columns):
        for j in range(i + 1, len(response.columns)):
            pearson = response.pearson[i][j]
            spearman = response.spearman[i][j]
            if pearson is None and spearman is None:
                continue
            pairs.append(
                {
                    "a": a,
                    "b": response.columns[j],
                    "pearson": _round(pearson),
                    "spearman": _round(spearman),
                }
            )
    pairs.sort(key=lambda item: abs(item["pearson"] or 0.0), reverse=True)
    return {
        "dataset_id": response.dataset_id,
        "columns": response.columns,
        "strongest_pairs": pairs[:MAX_CORRELATION_PAIRS],
        "total_pairs_with_values": len(pairs),
        "truncated": len(pairs) > MAX_CORRELATION_PAIRS,
        "compute_backend": response.compute_backend,
        "truncated_columns": response.truncated,
        "method_notes": truncate(response.method_notes, 300),
    }


def calculate_statistic(args: _StatisticArgs, context: ToolContext) -> dict[str, Any]:
    if args.statistic not in STATISTICS:
        raise ToolError(
            "invalid_statistic",
            f"Unknown statistic '{args.statistic}'. Choose one of: {', '.join(STATISTICS)}.",
        )
    if args.statistic == "quantile" and args.quantile is None:
        raise ToolError("invalid_statistic", "quantile requires a level between 0 and 1.")
    record, path = context.dataset_service.download(args.dataset_id)
    known = {column.name: column.dtype for column in record.columns}
    if args.column not in known:
        raise ToolError(
            "column_not_found",
            f"Column '{args.column}' does not exist. Available columns: "
            + ", ".join(sorted(known)[:40]),
        )
    try:
        series = scan_dataset_csv(path).select(pl.col(args.column)).collect().to_series()
    except pl.exceptions.PolarsError as exc:
        raise ToolError("column_unreadable", f"The column could not be read: {exc}") from exc

    missing = series.null_count()
    clean = series.drop_nulls()
    if clean.dtype.is_float():
        missing += int(clean.is_nan().sum())
        clean = clean.drop_nans()

    def _numeric() -> pl.Series:
        if not clean.dtype.is_numeric() or clean.dtype == pl.Boolean:
            raise ToolError(
                "requires_numeric",
                f"Statistic '{args.statistic}' requires a numeric column; "
                f"'{args.column}' is {clean.dtype}.",
            )
        return clean.cast(pl.Float64)

    if args.statistic == "missing":
        value: Any = int(missing)
    elif args.statistic == "unique":
        value = int(clean.n_unique())
    elif args.statistic == "mean":
        value = _numeric().mean()
    elif args.statistic == "median":
        value = _numeric().median()
    elif args.statistic == "min":
        value = _numeric().min()
    elif args.statistic == "max":
        value = _numeric().max()
    elif args.statistic == "std":
        value = _numeric().std()
    elif args.statistic == "sum":
        value = _numeric().sum()
    else:  # quantile
        value = _numeric().quantile(float(args.quantile or 0.0), interpolation="linear")
    if isinstance(value, float):
        value = _round(value)
    return {
        "dataset_id": record.id,
        "column": args.column,
        "statistic": args.statistic,
        "quantile": args.quantile,
        "value": value,
        "non_missing_values": clean.len(),
        "missing_values": int(missing),
        "method": f"Computed with Polars over all {record.row_count} rows of the stored dataset.",
    }


def register_profiling_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolSpec(
            name="get_dataset_profile",
            label="Retrieving the dataset profile",
            description=(
                "Full per-column statistical profile: types, missing values, numeric "
                "statistics, top categories, duplicates."
            ),
            args_model=_DatasetArgs,
            handler=get_dataset_profile,
            dataset_scoped=True,
        )
    )
    registry.register(
        ToolSpec(
            name="get_data_quality_report",
            label="Retrieving the data quality report",
            description=(
                "Quality indicators: missing values, duplicates, constant and "
                "high-cardinality columns, outlier candidates and issues."
            ),
            args_model=_DatasetArgs,
            handler=get_data_quality_report,
            dataset_scoped=True,
        )
    )
    registry.register(
        ToolSpec(
            name="get_column_distribution",
            label="Computing a column distribution",
            description="Histogram (numeric) or category frequencies (categorical) for one column.",
            args_model=_DistributionArgs,
            handler=get_column_distribution,
            dataset_scoped=True,
        )
    )
    registry.register(
        ToolSpec(
            name="get_correlations",
            label="Computing correlations",
            description="Pearson/Spearman correlation matrices; strongest pairs first.",
            args_model=_DatasetArgs,
            handler=get_correlations,
            dataset_scoped=True,
        )
    )
    registry.register(
        ToolSpec(
            name="calculate_statistic",
            label="Calculating a column statistic",
            description=(
                "Exact statistic over the full stored dataset: mean, median, min, max, "
                "std, sum, missing, unique or quantile of one column."
            ),
            args_model=_StatisticArgs,
            handler=calculate_statistic,
            dataset_scoped=True,
        )
    )
