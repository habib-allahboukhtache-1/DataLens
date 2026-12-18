"""GPU-accelerated numeric operations with exact CPU semantics.

Each operation is implemented twice from the same pairwise-deletion formula -
once with NumPy (CPU, always available) and once with CuPy (GPU, optional) - so
results can be compared numerically. Memory is bounded by accumulating the
sufficient statistics over row chunks instead of materialising k×k×n tensors.

Currently supported: Pearson correlation matrices over numeric columns with
missing values, using pairwise-complete rows per cell (the same semantics as
the existing profiling correlation analyzer).
"""

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from app.engines.compute.device import ComputeUnavailableError
from app.engines.compute.schemas import EffectiveBackendName

DEFAULT_CHUNK_ROWS = 65_536


@dataclass
class CorrelationOutcome:
    """Correlation matrix plus the backend and timings that produced it."""

    matrix: list[list[float | None]]
    backend: EffectiveBackendName
    execution_ms: float
    transfer_ms: float
    device_name: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


def _cupy():
    try:
        import cupy  # type: ignore[import-not-found]
    except Exception as exc:
        raise ComputeUnavailableError(
            "GPU execution was requested but CuPy is not available. "
            "Install the GPU extra or retry on CPU."
        ) from exc
    try:
        device_count = cupy.cuda.runtime.getDeviceCount()
    except Exception as exc:
        raise ComputeUnavailableError(
            f"GPU execution was requested but the CUDA runtime failed: {exc.__class__.__name__}."
        ) from exc
    if device_count == 0:
        raise ComputeUnavailableError(
            "GPU execution was requested but no CUDA device is visible."
        )
    return cupy


def _accumulate(xp, values, valid, chunk_rows: int):
    """Sum sufficient statistics for pairwise-complete correlations."""
    rows, columns = values.shape
    counts = xp.zeros((columns, columns), dtype=xp.float64)
    sums_i = xp.zeros((columns, columns), dtype=xp.float64)
    cross = xp.zeros((columns, columns), dtype=xp.float64)
    squares_i = xp.zeros((columns, columns), dtype=xp.float64)

    # Centre each column once over its valid values for numerical stability.
    valid_counts = valid.sum(axis=0)
    safe_counts = xp.maximum(valid_counts, 1)
    means = xp.where(valid_counts > 0, (xp.where(valid, values, 0.0).sum(axis=0)) / safe_counts, 0.0)

    for start in range(0, rows, chunk_rows):
        stop = min(start + chunk_rows, rows)
        block_values = values[start:stop]
        block_valid = valid[start:stop]
        centred = xp.where(block_valid, block_values - means, 0.0)
        block_valid_f = block_valid.astype(xp.float64, copy=False)
        counts += block_valid_f.T @ block_valid_f
        sums_i += centred.T @ block_valid_f
        cross += centred.T @ centred
        squares_i += (centred * centred).T @ block_valid_f
    return counts, sums_i, cross, squares_i


def _finalize(xp, counts, sums_i, cross, squares_i, min_observations: int):
    """Turn sufficient statistics into a correlation matrix with NaN holes."""
    with np.errstate(divide="ignore", invalid="ignore"):
        safe_n = xp.maximum(counts, 1.0)
        shift_i = sums_i / safe_n
        shift_j = shift_i.T
        covariance = cross - counts * shift_i * shift_j
        ss_i = squares_i - counts * shift_i * shift_i
        ss_j = squares_i.T - counts * shift_j * shift_j
        denominator = xp.sqrt(xp.maximum(ss_i * ss_j, 0.0))
        matrix = xp.where(denominator > 0, covariance / xp.maximum(denominator, 1e-300), xp.nan)
    matrix = xp.clip(matrix, -1.0, 1.0)
    valid = (
        (counts >= max(min_observations, 2))
        & (ss_i > 0)
        & (ss_j > 0)
        & xp.isfinite(matrix)
    )
    matrix = xp.where(valid, matrix, xp.nan)
    # The diagonal is exactly 1 when the column has variance, matching the
    # existing profiler semantics.
    diagonal_valid = (counts.diagonal() >= max(min_observations, 2)) & (
        squares_i.diagonal() > 0
    )
    diagonal_values = xp.where(diagonal_valid, 1.0, xp.nan)
    eye = xp.eye(matrix.shape[0], dtype=bool)
    return xp.where(eye, diagonal_values[:, None], matrix)


def _to_python(matrix) -> list[list[float | None]]:
    return [
        [None if not np.isfinite(value) else float(value) for value in row]
        for row in np.asarray(matrix)
    ]


def pearson_correlation_matrix(
    values: np.ndarray,
    valid: np.ndarray,
    *,
    backend: EffectiveBackendName = "cpu",
    min_observations: int = 3,
    chunk_rows: int = DEFAULT_CHUNK_ROWS,
) -> CorrelationOutcome:
    """Pairwise-complete Pearson correlation for a float matrix.

    ``values`` holds NaN (or any placeholder) where data is missing and
    ``valid`` is the boolean mask of present cells. Cells with fewer than
    ``min_observations`` pairs or a zero-variance column are ``None``.
    """
    values = np.ascontiguousarray(values, dtype=np.float64)
    valid = np.ascontiguousarray(valid, dtype=bool)
    if values.shape != valid.shape:
        raise ValueError("values and valid must have the same shape")
    if values.ndim != 2:
        raise ValueError("values must be a 2-D matrix")
    if values.shape[1] == 0:
        return CorrelationOutcome(matrix=[], backend="cpu", execution_ms=0.0, transfer_ms=0.0)

    if backend == "gpu":
        cupy = _cupy()
        try:
            transfer_start = time.perf_counter()
            gpu_values = cupy.asarray(values)
            gpu_valid = cupy.asarray(valid)
            cupy.cuda.Stream.null.synchronize()
            transfer_ms = (time.perf_counter() - transfer_start) * 1000
            execution_start = time.perf_counter()
            counts, sums_i, cross, squares_i = _accumulate(
                cupy, gpu_values, gpu_valid, chunk_rows
            )
            matrix = _finalize(cupy, counts, sums_i, cross, squares_i, min_observations)
            cupy.cuda.Stream.null.synchronize()
            execution_ms = (time.perf_counter() - execution_start) * 1000
            back_start = time.perf_counter()
            host_matrix = cupy.asnumpy(matrix)
            transfer_ms += (time.perf_counter() - back_start) * 1000
            device_name = cupy.cuda.runtime.getDeviceProperties(0)["name"].decode()
        except ComputeUnavailableError:
            raise
        except Exception as exc:
            raise ComputeUnavailableError(
                f"GPU execution failed ({exc.__class__.__name__}). Retry on CPU."
            ) from exc
        return CorrelationOutcome(
            matrix=_to_python(host_matrix),
            backend="gpu",
            execution_ms=execution_ms,
            transfer_ms=transfer_ms,
            device_name=device_name,
        )

    execution_start = time.perf_counter()
    counts, sums_i, cross, squares_i = _accumulate(np, values, valid, chunk_rows)
    matrix = _finalize(np, counts, sums_i, cross, squares_i, min_observations)
    execution_ms = (time.perf_counter() - execution_start) * 1000
    return CorrelationOutcome(
        matrix=_to_python(matrix),
        backend="cpu",
        execution_ms=execution_ms,
        transfer_ms=0.0,
    )
