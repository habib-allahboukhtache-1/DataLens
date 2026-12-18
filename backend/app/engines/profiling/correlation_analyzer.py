"""Correlation analysis between numeric columns.

Correlations are computed pairwise on complete observations (rows where both
values are present), which is why each cell can have a different sample size.
They are descriptive only - correlation does not imply causation.
"""

import logging

import numpy as np
import polars as pl

from app.engines.compute.capabilities import detect_capabilities
from app.engines.compute.device import ComputeUnavailableError, resolve_backend
from app.engines.compute.ops import pearson_correlation_matrix
from app.engines.compute.schemas import WORKLOAD_CORRELATION
from app.engines.profiling.column_profiler import finite_or_none
from app.engines.profiling.schemas import CorrelationResponse

logger = logging.getLogger("dataworkbench.profiling")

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


def _numeric_matrix(
    df: pl.DataFrame, columns: list[str]
) -> tuple[np.ndarray, np.ndarray]:
    """Float matrix (NaN for missing) plus the boolean mask of present cells."""
    width = len(columns)
    height = df.height
    values = np.full((height, width), np.nan, dtype=np.float64)
    valid = np.zeros((height, width), dtype=bool)
    for index, name in enumerate(columns):
        series = df[name].cast(pl.Float64)
        array = series.to_numpy(allow_copy=True)
        mask = ~(np.isnan(array) | series.is_null().to_numpy())
        values[:, index] = np.where(mask, array, np.nan)
        valid[:, index] = mask
    return values, valid


def _resolve_pearson_backend(compute: str, rows: int, min_gpu_rows: int) -> str:
    """Pick the backend for the Pearson kernel; GPU only when it truly helps."""
    if compute == "cpu":
        return "cpu"
    try:
        resolution = resolve_backend(
            compute,
            detect_capabilities(),
            workload=WORKLOAD_CORRELATION,
            rows=rows,
            min_gpu_rows=min_gpu_rows,
        )
    except ComputeUnavailableError:
        return "cpu"
    return resolution.effective


def correlate(
    df: pl.DataFrame,
    dataset_id: str,
    min_observations: int = MIN_PAIR_OBSERVATIONS,
    compute: str = "cpu",
    min_gpu_rows: int = 20_000,
) -> CorrelationResponse:
    available = numeric_columns(df)
    columns = available[:MAX_CORRELATION_COLUMNS]
    size = len(columns)

    spearman: list[list[float | None]] = [[None] * size for _ in range(size)]
    pearson: list[list[float | None]] = [[None] * size for _ in range(size)]
    compute_backend = "cpu"

    if size > 0:
        values, valid = _numeric_matrix(df, columns)
        backend = _resolve_pearson_backend(compute, df.height, min_gpu_rows)
        try:
            outcome = pearson_correlation_matrix(values, valid, backend=backend)  # type: ignore[arg-type]
        except ComputeUnavailableError:
            logger.warning(
                "GPU correlation failed for %s; retrying on CPU.", dataset_id
            )
            outcome = pearson_correlation_matrix(values, valid, backend="cpu")
        pearson = outcome.matrix
        compute_backend = outcome.backend

    for i in range(size):
        # Spearman diagonal: defined only for non-constant columns with enough values.
        values_i = df[columns[i]].drop_nulls()
        if values_i.dtype.is_float():
            values_i = values_i.drop_nans()
        if len(values_i) >= min_observations and values_i.std() != 0:
            spearman[i][i] = 1.0
        for j in range(i + 1, size):
            pair = _pair(df[columns[i]], df[columns[j]])
            if len(pair) < min_observations:
                continue
            s = _corr(pair, columns[i], columns[j], "spearman")
            spearman[i][j] = spearman[j][i] = s

    return CorrelationResponse(
        dataset_id=dataset_id,
        columns=columns,
        pearson=pearson,
        spearman=spearman,
        min_pair_observations=min_observations,
        compute_backend=compute_backend,
        truncated=len(available) > MAX_CORRELATION_COLUMNS,
        method_notes=(
            "Pearson measures linear association; Spearman measures monotonic association "
            "on ranks. Each cell uses pairwise-complete rows for its two columns, so sample "
            "sizes vary. Cells are null when either column is constant or has too few pairs. "
            "Correlation is descriptive and does not imply causation."
        ),
    )
