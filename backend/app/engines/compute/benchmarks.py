"""Reproducible CPU/GPU benchmark suites.

Protocol for every workload:

* deterministic synthetic data (fixed seed),
* a warm-up run per backend (CUDA context / XGBoost initialisation, NVRTC
  kernel cache) that is never measured,
* several measured trials; GPU work is synchronized before stopping the timer,
* data transfer and computation are timed separately where the operation
  exposes them, and the reported total includes both,
* median and interquartile range are reported instead of a best-case number,
* a speedup is only reported when both backends actually ran the same
  workload - never fabricated.

CPU is always measured; GPU runs only when the detected capabilities include a
working backend for the workload.
"""

import platform
import time
import tracemalloc
from dataclasses import dataclass

import numpy as np

from app.engines.compute.device import ComputeUnavailableError
from app.engines.compute.ops import pearson_correlation_matrix
from app.engines.compute.schemas import (
    WORKLOAD_CORRELATION,
    WORKLOAD_GRADIENT_BOOSTING,
    BenchmarkSuiteInfo,
    BenchmarkSuiteResult,
    BenchmarkTrial,
    BenchmarkWorkloadResult,
    ComputeCapabilities,
)

_CORRELATION_COLUMNS = 24
_DEFAULT_TRIALS = 2


@dataclass(frozen=True)
class SuiteDefinition:
    id: str
    label: str
    description: str
    default_sizes: tuple[int, ...]
    estimate_seconds: float


SUITES: dict[str, SuiteDefinition] = {
    "correlation": SuiteDefinition(
        id="correlation",
        label="Pairwise Pearson correlation",
        description=(
            "24 numeric columns with 5% missing cells; measures the pairwise-mask "
            "sufficient-statistics kernel (transfer timed separately from compute)."
        ),
        default_sizes=(5_000, 200_000),
        estimate_seconds=8.0,
    ),
    "gradient_boosting": SuiteDefinition(
        id="gradient_boosting",
        label="Gradient boosting (XGBoost)",
        description=(
            "Binary classification with 20 features; compares the XGBoost CPU "
            "histogram method against the CUDA device when the build supports it."
        ),
        default_sizes=(10_000, 80_000),
        estimate_seconds=40.0,
    ),
}


def list_suites() -> list[BenchmarkSuiteInfo]:
    return [
        BenchmarkSuiteInfo(
            id=definition.id,
            label=definition.label,
            description=definition.description,
            workloads=[definition.id],
            estimate_seconds=definition.estimate_seconds,
        )
        for definition in SUITES.values()
    ]


def _hardware_snapshot(capabilities: ComputeCapabilities) -> dict:
    cpu = capabilities.cpu
    gpu = capabilities.gpu
    return {
        "platform": platform.platform(),
        "cpu": cpu.name,
        "physical_cores": cpu.physical_cores,
        "logical_cores": cpu.logical_cores,
        "memory_bytes": cpu.total_memory_bytes,
        "gpu": gpu.name,
        "gpu_memory_bytes": gpu.memory_total_bytes,
        "gpu_driver": gpu.driver_version,
        "cuda_driver": gpu.cuda_driver_version,
        "backends": [
            {"name": backend.name, "available": backend.available, "version": backend.version}
            for backend in capabilities.backends
        ],
    }


def _median(values: list[float]) -> float | None:
    return float(np.median(values)) if values else None


def _iqr(values: list[float]) -> float | None:
    if len(values) < 2:
        return None
    q1, q3 = np.percentile(values, [25, 75])
    return float(q3 - q1)


def _gpu_pool_used_bytes() -> int | None:
    try:
        import cupy  # type: ignore[import-not-found]

        return int(cupy.get_default_memory_pool().used_bytes())
    except Exception:  # noqa: BLE001 - optional dependency
        return None


def _new_workload(
    workload: str,
    label: str,
    rows: int,
    columns: int,
    supported: list[str],
    note: str | None = None,
    skipped_reason: str | None = None,
) -> BenchmarkWorkloadResult:
    return BenchmarkWorkloadResult(
        workload=workload,
        label=label,
        supported_backends=supported,  # type: ignore[arg-type]
        rows=rows,
        columns=columns,
        trials=[],
        note=note,
        skipped_reason=skipped_reason,
    )


def _summarize(workload: BenchmarkWorkloadResult) -> BenchmarkWorkloadResult:
    by_backend: dict[str, list[float]] = {}
    for trial in workload.trials:
        by_backend.setdefault(trial.backend, []).append(trial.total_ms)
    workload.median_ms = {backend: _median(times) for backend, times in by_backend.items()}
    workload.iqr_ms = {backend: _iqr(times) for backend, times in by_backend.items()}
    cpu = workload.median_ms.get("cpu")
    gpu = workload.median_ms.get("gpu")
    if cpu is not None and gpu is not None and gpu > 0:
        workload.speedup_gpu_vs_cpu = round(cpu / gpu, 3)
    return workload


def _correlation_workload(
    rows: int, trials: int, capabilities: ComputeCapabilities, seed: int
) -> BenchmarkWorkloadResult:
    rng = np.random.default_rng(seed + rows)
    columns = _CORRELATION_COLUMNS
    latent = rng.normal(size=(rows, 4))
    weights = rng.normal(size=(4, columns))
    data = latent @ weights + rng.normal(0, 0.5, size=(rows, columns))
    mask = rng.random((rows, columns)) > 0.05
    values = np.where(mask, data, np.nan)

    gpu_supported = WORKLOAD_CORRELATION in capabilities.gpu_workloads
    supported: list[str] = ["cpu"] + (["gpu"] if gpu_supported else [])
    workload = _new_workload(
        WORKLOAD_CORRELATION,
        f"Pearson correlation · {rows:,} rows × {columns} cols",
        rows,
        columns,
        supported,
        note=None if gpu_supported else "GPU backend unavailable for this workload.",
    )

    warm_rows = min(rows, 2_000)
    pearson_correlation_matrix(values[:warm_rows], mask[:warm_rows], backend="cpu")
    if gpu_supported:
        try:
            pearson_correlation_matrix(values[:warm_rows], mask[:warm_rows], backend="gpu")
        except ComputeUnavailableError:
            gpu_supported = False
            workload.supported_backends = ["cpu"]
            workload.note = "GPU backend failed during warm-up; CPU only."

    for backend in ("cpu", "gpu"):
        if backend == "gpu" and not gpu_supported:
            continue
        for _ in range(trials):
            tracemalloc.start()
            pool_before = _gpu_pool_used_bytes()
            outcome = pearson_correlation_matrix(
                values, mask, backend="gpu" if backend == "gpu" else "cpu"
            )
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            pool_after = _gpu_pool_used_bytes()
            gpu_memory = (
                max(pool_after - pool_before, 0)
                if backend == "gpu" and pool_before is not None and pool_after is not None
                else None
            )
            workload.trials.append(
                BenchmarkTrial(
                    backend=backend,  # type: ignore[arg-type]
                    execution_ms=round(outcome.execution_ms, 3),
                    transfer_ms=round(outcome.transfer_ms, 3),
                    total_ms=round(outcome.execution_ms + outcome.transfer_ms, 3),
                    peak_memory_bytes=int(peak) if peak > 0 and backend == "cpu" else None,
                    gpu_memory_bytes=gpu_memory,
                )
            )
    return _summarize(workload)


def _xgboost_available(capabilities: ComputeCapabilities) -> tuple[bool, bool]:
    """Return (cpu_available, gpu_available) for XGBoost."""
    backend = next((b for b in capabilities.backends if b.name == "xgboost"), None)
    if backend is None or backend.version is None:
        return False, False
    gpu = backend.available and WORKLOAD_GRADIENT_BOOSTING in capabilities.gpu_workloads
    return True, gpu


def _gradient_boosting_workload(
    rows: int, trials: int, capabilities: ComputeCapabilities, seed: int
) -> BenchmarkWorkloadResult:
    cpu_available, gpu_available = _xgboost_available(capabilities)
    supported: list[str] = (["cpu"] if cpu_available else []) + (
        ["gpu"] if gpu_available else []
    )
    workload = _new_workload(
        WORKLOAD_GRADIENT_BOOSTING,
        f"XGBoost binary classification · {rows:,} rows × 20 features",
        rows,
        20,
        supported,
        note=(
            "GPU memory is not reported: XGBoost allocates outside the CuPy pool."
            if gpu_available
            else "CUDA build of XGBoost unavailable; CPU only."
        ),
        skipped_reason=None if cpu_available else "XGBoost is not installed.",
    )
    if not cpu_available:
        return workload

    from xgboost import XGBClassifier  # type: ignore[import-not-found]

    rng = np.random.default_rng(seed + rows)
    X = rng.normal(size=(rows, 20)).astype(np.float32)
    signal = X[:, 0] * 1.4 - X[:, 1] * 0.9 + X[:, 2] * 0.6 + rng.normal(0, 0.4, rows)
    y = (signal > 0).astype(np.int8)

    def make(device: str) -> "XGBClassifier":
        params: dict = {
            "n_estimators": 80,
            "max_depth": 5,
            "learning_rate": 0.15,
            "tree_method": "hist",
            "eval_metric": "logloss",
            "random_state": 7,
        }
        if device == "cpu":
            params["n_jobs"] = -1
            params["device"] = "cpu"
        else:
            params["device"] = "cuda"
        return XGBClassifier(**params)

    warm_rows = min(rows, 1_500)
    try:
        make("cpu").fit(X[:warm_rows], y[:warm_rows])
    except Exception as exc:  # noqa: BLE001 - defensive: optional dependency
        workload.skipped_reason = f"XGBoost CPU warm-up failed: {exc.__class__.__name__}"
        return workload
    if gpu_available:
        try:
            make("cuda").fit(X[:warm_rows], y[:warm_rows])
        except Exception as exc:  # noqa: BLE001 - runtime/driver failure
            gpu_available = False
            workload.supported_backends = ["cpu"]
            workload.note = f"GPU warm-up failed ({exc.__class__.__name__}); CPU only."

    for backend, device in (("cpu", "cpu"), ("gpu", "cuda")):
        if backend == "gpu" and not gpu_available:
            continue
        for _ in range(trials):
            model = make(device)
            tracemalloc.start()
            start = time.perf_counter()
            model.fit(X, y)
            elapsed_ms = (time.perf_counter() - start) * 1000
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            workload.trials.append(
                BenchmarkTrial(
                    backend=backend,  # type: ignore[arg-type]
                    execution_ms=round(elapsed_ms, 3),
                    transfer_ms=None,
                    total_ms=round(elapsed_ms, 3),
                    peak_memory_bytes=int(peak) if peak > 0 and backend == "cpu" else None,
                    gpu_memory_bytes=None,
                )
            )
    return _summarize(workload)


def run_suite(
    suite: str,
    capabilities: ComputeCapabilities,
    *,
    trials: int = _DEFAULT_TRIALS,
    sizes: list[int] | None = None,
    seed: int = 7,
) -> BenchmarkSuiteResult:
    """Run one suite and return raw trials plus median/IQR summaries."""
    definition = SUITES.get(suite)
    if definition is None:
        raise ValueError(
            f"Unknown benchmark suite '{suite}'. Available: {', '.join(SUITES)}."
        )
    trials = max(1, min(int(trials), 5))
    requested_sizes = sizes or list(definition.default_sizes)
    cleaned = sorted({int(size) for size in requested_sizes if int(size) >= 100})
    if not cleaned:
        raise ValueError("Benchmark sizes must contain at least one value >= 100 rows.")

    started = time.perf_counter()
    workloads: list[BenchmarkWorkloadResult] = []
    for rows in cleaned:
        if suite == "correlation":
            workloads.append(_correlation_workload(rows, trials, capabilities, seed))
        elif suite == "gradient_boosting":
            workloads.append(_gradient_boosting_workload(rows, trials, capabilities, seed))
    duration_ms = (time.perf_counter() - started) * 1000

    return BenchmarkSuiteResult(
        suite=definition.id,
        label=definition.label,
        description=definition.description,
        trials=trials,
        workloads=workloads,
        hardware=_hardware_snapshot(capabilities),
        capabilities=capabilities,
        notes=[
            "Median and IQR are computed over measured trials after a warm-up run.",
            "GPU totals include host↔device transfer time; CPU totals do not.",
            "Small workloads can be slower on GPU - that is reported as measured.",
        ],
        duration_ms=round(duration_ms, 1),
    )
