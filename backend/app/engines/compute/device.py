"""Compute backend selection: explicit CPU, explicit GPU, or automatic.

The resolution always returns the backend that will *actually* execute an
operation. A GPU request that cannot be honoured is either reported as an
error (``fallback_to_cpu=False``) or resolved to CPU with ``fallback=True`` and
an explanatory reason - it is never silently reported as GPU execution.
"""

from app.engines.compute.schemas import (
    BackendResolution,
    ComputeBackendName,
    ComputeCapabilities,
    EffectiveBackendName,
)

VALID_BACKENDS: tuple[str, ...] = ("auto", "cpu", "gpu")


class ComputeUnavailableError(RuntimeError):
    """Raised when an explicit GPU request cannot be satisfied and fallback is off."""


def normalize_backend(value: str | None) -> ComputeBackendName:
    candidate = (value or "auto").strip().lower()
    if candidate not in VALID_BACKENDS:
        raise ValueError(
            f"Unknown compute backend '{value}'. Choose one of: {', '.join(VALID_BACKENDS)}."
        )
    return candidate  # type: ignore[return-value]


def resolve_backend(
    requested: ComputeBackendName | str | None,
    capabilities: ComputeCapabilities,
    *,
    workload: str | None = None,
    fallback_to_cpu: bool = True,
    rows: int | None = None,
    min_gpu_rows: int | None = None,
) -> BackendResolution:
    """Choose the backend that will really execute ``workload``.

    ``rows``/``min_gpu_rows`` implement the small-data rule: below the
    threshold, automatic mode stays on CPU because PCIe transfer and kernel
    launch overhead dominate.
    """
    backend = normalize_backend(requested)
    gpu_available = capabilities.gpu.available
    workload_supported = workload is None or workload in capabilities.gpu_workloads

    def _cpu(reason: str, fallback: bool = False) -> BackendResolution:
        return BackendResolution(
            requested=backend,
            effective="cpu",
            fallback=fallback,
            fallback_allowed=fallback_to_cpu,
            reason=reason,
            workload=workload,
        )

    def _gpu(reason: str) -> BackendResolution:
        return BackendResolution(
            requested=backend,
            effective="gpu",
            fallback=False,
            fallback_allowed=fallback_to_cpu,
            reason=reason,
            workload=workload,
        )

    if backend == "cpu":
        return _cpu("CPU was requested explicitly.")

    if backend == "gpu":
        if not gpu_available:
            if not fallback_to_cpu:
                raise ComputeUnavailableError(
                    "GPU execution was requested but no NVIDIA GPU is available. "
                    "Retry on CPU or enable CPU fallback."
                )
            return _cpu("GPU requested, but no NVIDIA GPU was detected; using CPU fallback.", True)
        if not workload_supported:
            if not fallback_to_cpu:
                raise ComputeUnavailableError(
                    f"GPU execution was requested, but no GPU backend supports "
                    f"'{workload}'. Retry on CPU or enable CPU fallback."
                )
            return _cpu(
                f"GPU requested, but no GPU backend supports '{workload}'; using CPU fallback.",
                True,
            )
        if rows is not None and min_gpu_rows is not None and rows < min_gpu_rows:
            return _gpu(
                f"GPU requested explicitly; note that {rows} rows is below the "
                f"{min_gpu_rows}-row guidance and may be slower than CPU."
            )
        return _gpu("GPU requested explicitly and a compatible backend is available.")

    # Automatic mode: only use the GPU when it is genuinely supported.
    if not gpu_available:
        return _cpu("Automatic: no NVIDIA GPU detected, using CPU.")
    if not workload_supported:
        label = f"'{workload}'" if workload else "this workload"
        return _cpu(f"Automatic: no GPU backend supports {label}, using CPU.")
    if rows is not None and min_gpu_rows is not None and rows < min_gpu_rows:
        return _cpu(
            f"Automatic: {rows} rows is below the {min_gpu_rows}-row GPU threshold; "
            "CPU avoids transfer overhead."
        )
    return _gpu(
        "Automatic: a compatible GPU backend is available"
        + (f" for '{workload}'." if workload else ".")
    )


def effective_backend(resolution: BackendResolution) -> EffectiveBackendName:
    return resolution.effective
