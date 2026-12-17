"""Data-quality indicators.

Every indicator carries the method used to compute it so the API (and the UI)
can explain itself. Nothing here mutates the stored data - these are
observations only.

Methodology
-----------
- Missing values: null cells, plus NaN for float columns.
- Duplicate rows: exact duplicates across all columns, counted with DuckDB
  over the raw CSV (one row per repeated occurrence beyond the first).
- Constant columns: at least one non-missing value and exactly one distinct
  non-missing value.
- High cardinality: string-like columns where >= 95% of non-missing values
  are distinct and there are >= 20 distinct values (typical of identifiers).
- Outlier candidates: Tukey's IQR rule, values outside
  [Q1 - 1.5*IQR, Q3 + 1.5*IQR]. This flags statistical candidates, not
  confirmed errors, and is only computed when IQR > 0.
"""

import logging
from datetime import UTC, datetime
from pathlib import Path

import polars as pl

from app.engines.profiling.column_profiler import clean_series
from app.engines.profiling.schemas import (
    ColumnProfile,
    MissingColumnSummary,
    OutlierCandidate,
    QualityIssue,
    QualityReport,
)

logger = logging.getLogger("dataworkbench.profiling")

IQR_MULTIPLIER = 1.5
HIGH_CARDINALITY_MIN_UNIQUE = 20
HIGH_CARDINALITY_RATIO = 0.95
HIGH_MISSING_THRESHOLD = 50.0


def count_duplicate_rows(source: pl.DataFrame | Path) -> int | None:
    """Count rows identical to an earlier row across all columns.

    Accepts an already-parsed frame (preferred: no second CSV parse) or a CSV
    path for standalone use. Missing values compare equal, matching the
    previous DuckDB implementation.
    """
    try:
        if isinstance(source, pl.DataFrame):
            # Rows repeated beyond their first occurrence (same definition as
            # COUNT(*) - COUNT(DISTINCT *)). is_duplicated() would also flag the
            # first occurrence of every repeated row.
            return int(source.height - source.unique().height)
        import duckdb

        with duckdb.connect() as con:
            result = con.execute(
                "SELECT (SELECT COUNT(*) FROM read_csv_auto(?)) - "
                "(SELECT COUNT(*) FROM (SELECT DISTINCT * FROM read_csv_auto(?)))",
                [str(source), str(source)],
            ).fetchone()
        return int(result[0]) if result else None
    except Exception:
        logger.exception("Duplicate-row detection failed for %s", source)
        return None


def _outlier_candidate(df: pl.DataFrame, column: ColumnProfile) -> OutlierCandidate | None:
    stats = column.numeric_stats
    if stats is None or stats.iqr is None or stats.iqr <= 0 or stats.q1 is None or stats.q3 is None:
        return None
    lower = stats.q1 - IQR_MULTIPLIER * stats.iqr
    upper = stats.q3 + IQR_MULTIPLIER * stats.iqr
    clean = clean_series(df[column.name])
    if clean.len() == 0:
        return None
    count = int(((clean < lower) | (clean > upper)).sum())
    if count == 0:
        return None
    return OutlierCandidate(
        column=column.name,
        outlier_count=count,
        outlier_percentage=round(count / clean.len() * 100, 4),
        lower_fence=lower,
        upper_fence=upper,
        iqr=stats.iqr,
    )


def analyze_quality(
    df: pl.DataFrame,
    dataset_id: str,
    columns: list[ColumnProfile],
    duplicate_rows: int | None,
) -> QualityReport:
    rows, width = df.shape
    total_cells = rows * width
    total_missing = sum(column.missing_values for column in columns)

    missing_columns = [
        MissingColumnSummary(
            column=column.name,
            missing_values=column.missing_values,
            missing_percentage=column.missing_percentage,
        )
        for column in columns
        if column.missing_values > 0
    ]
    missing_columns.sort(key=lambda item: item.missing_values, reverse=True)

    constant_columns = [
        column.name
        for column in columns
        if column.kind != "unsupported"
        and (column.total_values - column.missing_values) > 0
        and column.unique_values <= 1
    ]

    high_cardinality = [
        column.name
        for column in columns
        if column.kind == "categorical"
        and column.unique_values >= HIGH_CARDINALITY_MIN_UNIQUE
        and column.unique_percentage >= HIGH_CARDINALITY_RATIO * 100
    ]

    outliers = [
        candidate
        for column in columns
        if column.kind == "numeric"
        for candidate in [_outlier_candidate(df, column)]
        if candidate is not None
    ]

    issues: list[QualityIssue] = []

    if total_missing:
        issues.append(
            QualityIssue(
                code="missing_values",
                severity="info",
                message=f"{total_missing} missing cells across {len(missing_columns)} columns.",
                method=(
                    "Null cells plus NaN for float columns, counted per column. "
                    "Percentages are of all cells in that column."
                ),
                metrics={
                    "total_missing_cells": total_missing,
                    "missing_percentage": round(total_missing / total_cells * 100, 4)
                    if total_cells
                    else 0.0,
                },
            )
        )
        for item in missing_columns:
            if item.missing_percentage >= HIGH_MISSING_THRESHOLD:
                issues.append(
                    QualityIssue(
                        code="high_missing_column",
                        severity="warning",
                        column=item.column,
                        message=(
                            f"Column '{item.column}' is {item.missing_percentage:.1f}% missing."
                        ),
                        method=(
                            f"A column with {HIGH_MISSING_THRESHOLD:.0f}% or more missing cells "
                            "is usually unreliable for statistics or modelling without "
                            "imputation or exclusion."
                        ),
                        metrics={
                            "missing_values": item.missing_values,
                            "missing_percentage": item.missing_percentage,
                        },
                    )
                )

    if duplicate_rows:
        issues.append(
            QualityIssue(
                code="duplicate_rows",
                severity="warning",
                message=f"{duplicate_rows} duplicate rows detected.",
                method=(
                    "Rows identical across every column, counted with DuckDB GROUP BY over "
                    "the raw CSV. Each repeated occurrence beyond the first is counted. "
                    "Review before deduplicating - identical rows can be legitimate."
                ),
                metrics={"duplicate_rows": duplicate_rows},
            )
        )

    for name in constant_columns:
        issues.append(
            QualityIssue(
                code="constant_column",
                severity="warning",
                column=name,
                message=f"Column '{name}' has a single distinct value.",
                method=(
                    "A column whose non-missing values are all identical has zero variance "
                    "and carries no analytical information."
                ),
                metrics={"unique_values": 1},
            )
        )

    for name in high_cardinality:
        column = next(item for item in columns if item.name == name)
        issues.append(
            QualityIssue(
                code="high_cardinality",
                severity="info",
                column=name,
                message=f"Column '{name}' looks like an identifier ({column.unique_values} distinct values).",
                method=(
                    f"String-like columns with at least {HIGH_CARDINALITY_MIN_UNIQUE} distinct "
                    f"values where >= {HIGH_CARDINALITY_RATIO * 100:.0f}% of non-missing values "
                    "are distinct. Often an identifier rather than a meaningful category; "
                    "not an error by itself."
                ),
                metrics={"unique_values": column.unique_values},
            )
        )

    for candidate in outliers:
        issues.append(
            QualityIssue(
                code="outlier_candidates",
                severity="info",
                column=candidate.column,
                message=(
                    f"Column '{candidate.column}' has {candidate.outlier_count} potential outliers "
                    f"({candidate.outlier_percentage:.2f}%)."
                ),
                method=(
                    "Tukey's IQR rule: values below Q1 - 1.5*IQR or above Q3 + 1.5*IQR are "
                    "flagged as candidates. This is a statistical heuristic - extreme values "
                    "may be genuine, and are not confirmed errors."
                ),
                metrics={
                    "outlier_count": candidate.outlier_count,
                    "lower_fence": candidate.lower_fence,
                    "upper_fence": candidate.upper_fence,
                },
            )
        )

    for column in columns:
        if column.kind == "unsupported":
            issues.append(
                QualityIssue(
                    code="unsupported_column",
                    severity="info",
                    column=column.name,
                    message=f"Column '{column.name}' ({column.dtype}) is not analytically supported yet.",
                    method="The column type has no registered analyser, so it is excluded from statistics.",
                )
            )

    return QualityReport(
        dataset_id=dataset_id,
        generated_at=datetime.now(UTC),
        duplicate_rows=duplicate_rows,
        total_missing_cells=total_missing,
        missing_percentage=round(total_missing / total_cells * 100, 4) if total_cells else 0.0,
        columns_with_missing=missing_columns,
        constant_columns=constant_columns,
        high_cardinality_columns=high_cardinality,
        outlier_candidates=outliers,
        issues=issues,
    )
