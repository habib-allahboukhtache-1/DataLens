"""Optional GPU library detection.

Optional dependencies are imported inside guarded probes: a missing package,
an unsupported platform or a broken CUDA runtime is reported as an unavailable
backend with a human-readable reason, never raised. Results are cached per
process because imports and driver queries are relatively expensive.
"""

import logging
import os
import threading
from datetime import UTC, datetime

from app.engines.compute.hardware import detect_cpu, detect_gpu
from app.engines.compute.schemas import (
    WORKLOAD_CORRELATION,
    WORKLOAD_GRADIENT_BOOSTING,
    AccelerationBackend,
    ComputeCapabilities,
    CpuInfo,
    GpuInfo,
)

logger = logging.getLogger("dataworkbench.compute")

_lock = threading.Lock()
_cached: ComputeCapabilities | None = None


def _probe_cupy() -> AccelerationBackend:
    """CuPy is GPU-usable only with a device and a working NVRTC runtime."""
    try:
        import cupy  # type: ignore[import-not-found]
    except Exception as exc:  # noqa: BLE001 - optional dependency
        return AccelerationBackend(
            name="cupy",
            available=False,
            detail=f"CuPy is not installed ({exc.__class__.__name__}).",
            workloads=[WORKLOAD_CORRELATION],
        )
    version = getattr(cupy, "__version__", None)
    try:
        device_count = cupy.cuda.runtime.getDeviceCount()
    except Exception as exc:  # noqa: BLE001 - runtime/driver failure
        return AccelerationBackend(
            name="cupy",
            available=False,
            version=version,
            detail=f"CuPy {version} cannot reach a CUDA device: {exc.__class__.__name__}.",
            workloads=[WORKLOAD_CORRELATION],
        )
    if device_count == 0:
        return AccelerationBackend(
            name="cupy",
            available=False,
            version=version,
            detail=f"CuPy {version} is installed but no CUDA device is visible.",
            workloads=[WORKLOAD_CORRELATION],
        )
    try:
        # CuPy JIT-compiles kernels with NVRTC; without it GPU math fails.
        from cupy_backends.cuda.libs import nvrtc  # type: ignore[import-not-found]

        nvrtc.getVersion()
    except Exception as exc:  # noqa: BLE001 - missing toolkit component
        return AccelerationBackend(
            name="cupy",
            available=False,
            version=version,
            detail=(
                f"CuPy {version} found {device_count} device(s) but the NVRTC runtime is "
                f"unavailable ({exc.__class__.__name__}); install nvidia-cuda-nvrtc-cu12."
            ),
            workloads=[WORKLOAD_CORRELATION],
        )
    return AccelerationBackend(
        name="cupy",
        available=True,
        version=version,
        detail=f"CuPy {version} ready with NVRTC and {device_count} CUDA device(s).",
        workloads=[WORKLOAD_CORRELATION],
    )


def _probe_xgboost() -> AccelerationBackend:
    """XGBoost accelerates gradient boosting only when built with CUDA."""
    try:
        import xgboost  # type: ignore[import-not-found]
    except Exception as exc:  # noqa: BLE001 - optional dependency
        return AccelerationBackend(
            name="xgboost",
            available=False,
            detail=f"XGBoost is not installed ({exc.__class__.__name__}).",
            workloads=[WORKLOAD_GRADIENT_BOOSTING],
        )
    version = getattr(xgboost, "__version__", None)
    try:
        build_info = xgboost.build_info()
    except Exception:  # noqa: BLE001 - defensive against odd builds
        build_info = {}
    if not build_info.get("USE_CUDA"):
        return AccelerationBackend(
            name="xgboost",
            available=False,
            version=version,
            detail=(
                f"XGBoost {version} is installed but this build has no CUDA support; "
                "gradient boosting runs on CPU."
            ),
            workloads=[WORKLOAD_GRADIENT_BOOSTING],
        )
    cuda_version = build_info.get("CUDA_VERSION") or "unknown"
    return AccelerationBackend(
        name="xgboost",
        available=True,
        version=version,
        detail=f"XGBoost {version} built with CUDA {cuda_version}.",
        workloads=[WORKLOAD_GRADIENT_BOOSTING],
    )


def _workloads(
    gpu: GpuInfo, backends: list[AccelerationBackend]
) -> tuple[list[str], list[str]]:
    """Split workload keys into GPU-capable and CPU-capable lists."""
    cpu_workloads: list[str] = []
    gpu_workloads: list[str] = []
    for backend in backends:
        if backend.name == "xgboost" and backend.version is not None:
            # XGBoost always offers a CPU path once installed.
            cpu_workloads.append(WORKLOAD_GRADIENT_BOOSTING)
        if backend.available and gpu.available:
            gpu_workloads.extend(backend.workloads)
    return sorted(set(gpu_workloads)), sorted(set(cpu_workloads))


def detect_capabilities(refresh: bool = False) -> ComputeCapabilities:
    """Detect hardware and optional GPU backends (cached per process)."""
    global _cached
    with _lock:
        if _cached is not None and not refresh:
            return _cached
        cpu = detect_cpu()
        gpu = detect_gpu()
        backends = [_probe_cupy(), _probe_xgboost()]
        gpu_workloads, cpu_workloads = _workloads(gpu, backends)
        notes: list[str] = []
        if not gpu.available:
            notes.append(
                "No NVIDIA GPU was detected; every workload runs on CPU."
            )
        if os.name == "nt":
            notes.append(
                "RAPIDS cuDF/cuML do not ship Windows wheels, so dataframes and "
                "scikit-learn models stay on CPU here."
            )
        capabilities = ComputeCapabilities(
            cpu=cpu,
            gpu=gpu,
            backends=backends,
            gpu_workloads=gpu_workloads,
            cpu_workloads=cpu_workloads,
            recommended_backend="gpu" if gpu_workloads else "cpu",
            notes=notes,
            detected_at=datetime.now(UTC),
        )
        _cached = capabilities
        logger.info(
            "Compute capabilities: gpu=%s workloads=%s", gpu.available, gpu_workloads
        )
        return capabilities


def clear_capability_cache() -> None:
    """Drop cached probes (used by tests and after dependency changes)."""
    global _cached
    with _lock:
        _cached = None


def cpu_info() -> CpuInfo:
    return detect_capabilities().cpu
