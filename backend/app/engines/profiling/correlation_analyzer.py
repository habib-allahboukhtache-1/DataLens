"""Correlation analysis between numeric columns.

Correlations are computed pairwise on complete observations (rows where both
values are present), which is why each cell can have a different sample size.
They are descriptive only - correlation does not imply causation.
"""

import polars as pl

from app.engines.profiling.column_profiler import finite_or_none
from app.engines.profiling.schemas import CorrelationResponse

MAX_CORRELATION_COLUMNS = 50
MIN_PAIR_OBSERVATIONS = 3


def numeric_columns(df: pl.DataFrame) -> list[str]:
    return [
        name
        for name, dtype in df.schema.items()
        if dtype.is_numeric() and dtype != pl.Boolean
    ]


def _pair(series_a: pl.Series, series_b: pl.Series) -> pl.DataFrame:
    pair = pl.DataFrame({series_a.name: series_a, series_b.name: series_b}).drop_nulls()
    for column in pair.columns:
        if pair.schema[column].is_float():
            pair = pair.with_columns(pl.col(column).drop_nans())
    return pair


def _corr(pair: pl.DataFrame, a: str, b: str, method: str) -> float | None:
    if len(pair) < max(MIN_PAIR_OBSERVATIONS, 2):
        return None
    # A constant column has zero variance, so correlation is undefined.
    if pair[a].std() == 0 or pair[b].std() == 0:
        return None
    try:
        value = pair.select(pl.corr(a, b, method=method)).item()  # type: ignore[arg-type]
    except (pl.exceptions.PolarsError, TypeError, ZeroDivisionError):
        return None
    return finite_or_none(value)


def correlate(
    df: pl.DataFrame, dataset_id: str, min_observations: int = MIN_PAIR_OBSERVATIONS
) -> CorrelationResponse:
    available = numeric_columns(df)
    columns = available[:MAX_CORRELATION_COLUMNS]
    size = len(columns)

    pearson: list[list[float | None]] = [[None] * size for _ in range(size)]
    spearman: list[list[float | None]] = [[None] * size for _ in range(size)]

    for i in range(size):
        # Diagonal: defined only for non-constant columns with enough values.
        values = df[columns[i]].drop_nulls()
        if values.dtype.is_float():
            values = values.drop_nans()
        if len(values) >= min_observations and values.std() != 0:
            pearson[i][i] = spearman[i][i] = 1.0
        for j in range(i + 1, size):
            pair = _pair(df[columns[i]], df[columns[j]])
            if len(pair) < min_observations:
                continue
            p = _corr(pair, columns[i], columns[j], "pearson")
            s = _corr(pair, columns[i], columns[j], "spearman")
            pearson[i][j] = pearson[j][i] = p
            spearman[i][j] = spearman[j][i] = s

    return CorrelationResponse(
        dataset_id=dataset_id,
        columns=columns,
        pearson=pearson,
        spearman=spearman,
        min_pair_observations=min_observations,
        truncated=len(available) > MAX_CORRELATION_COLUMNS,
        method_notes=(
            "Pearson measures linear association; Spearman measures monotonic association "
            "on ranks. Each cell uses pairwise-complete rows for its two columns, so sample "
            "sizes vary. Cells are null when either column is constant or has too few pairs. "
            "Correlation is descriptive and does not imply causation."
        ),
    )
