"""Compute detection, backend resolution, GPU ops and benchmark measurements."""

import numpy as np
import pytest

from app.engines.compute import benchmarks, hardware
from app.engines.compute.capabilities import clear_capability_cache, detect_capabilities
from app.engines.compute.device import (
    ComputeUnavailableError,
    normalize_backend,
    resolve_backend,
)
from app.engines.compute.hardware import detect_cpu, detect_gpu
from app.engines.compute.ops import pearson_correlation_matrix
from app.engines.compute.schemas import (
    WORKLOAD_CORRELATION,
    WORKLOAD_GRADIENT_BOOSTING,
    AccelerationBackend,
    ComputeCapabilities,
    CpuInfo,
    GpuInfo,
)


def make_capabilities(
    *, gpu_available: bool, gpu_workloads: list[str] | None = None
) -> ComputeCapabilities:
    return ComputeCapabilities(
        cpu=CpuInfo(name="Test CPU", logical_cores=8, architecture="x86_64", platform="Test"),
        gpu=GpuInfo(
            available=gpu_available,
            name="Test GPU" if gpu_available else None,
            memory_total_bytes=8 * 1024**3 if gpu_available else None,
        ),
        backends=[],
        gpu_workloads=gpu_workloads if gpu_workloads is not None else (
            [WORKLOAD_CORRELATION, WORKLOAD_GRADIENT_BOOSTING] if gpu_available else []
        ),
        cpu_workloads=[WORKLOAD_GRADIENT_BOOSTING],
        recommended_backend="gpu" if gpu_available else "cpu",
    )


# ------------------------------------------------------------------- hardware
def test_detect_cpu_reports_real_values():
    cpu = detect_cpu()
    assert cpu.name
    assert cpu.architecture
    assert cpu.logical_cores is None or cpu.logical_cores >= 1


def test_detect_cpu_works_on_posix(monkeypatch):
    """Regression: importing winreg on Linux raised ModuleNotFoundError and
    broke profiling in the Linux containers."""
    monkeypatch.setattr(hardware.os, "name", "posix")
    cpu = detect_cpu()
    assert cpu.name
    assert hardware._windows_cpu_name() is None


def test_detect_gpu_without_nvidia_smi(monkeypatch):
    monkeypatch.setattr(hardware.shutil, "which", lambda _: None)
    gpu = detect_gpu()
    assert gpu.available is False
    assert gpu.name is None
    assert "nvidia-smi" in (gpu.detail or "")


def test_detect_gpu_parses_nvidia_smi(monkeypatch):
    outputs = {
        tuple(hardware._NVIDIA_SMI_QUERY): "NVIDIA GeForce RTX 4090, 24564, 24000, 555.42\n",
        (): "| NVIDIA-SMI 555.42   Driver Version: 555.42   CUDA Version: 12.5 |\n",
    }
    monkeypatch.setattr(hardware, "_run_nvidia_smi", lambda argument, timeout=5.0: outputs.get(tuple(argument)))
    gpu = detect_gpu()
    assert gpu.available is True
    assert gpu.name == "NVIDIA GeForce RTX 4090"
    assert gpu.memory_total_bytes == 24564 * 1024 * 1024
    assert gpu.driver_version == "555.42"
    assert gpu.cuda_driver_version == "12.5"


def test_detect_gpu_handles_unexpected_format(monkeypatch):
    monkeypatch.setattr(hardware, "_run_nvidia_smi", lambda argument, timeout=5.0: "garbage\n")
    gpu = detect_gpu()
    assert gpu.available is False


# --------------------------------------------------------------- capabilities
@pytest.fixture()
def fresh_capabilities():
    clear_capability_cache()
    yield
    clear_capability_cache()


def test_capabilities_without_gpu_report_cpu_only(monkeypatch, fresh_capabilities):
    monkeypatch.setattr(
        "app.engines.compute.capabilities.detect_gpu",
        lambda: GpuInfo(available=False, detail="no gpu"),
    )
    monkeypatch.setattr(
        "app.engines.compute.capabilities._probe_cupy",
        lambda: AccelerationBackend(name="cupy", available=False, detail="missing"),
    )
    monkeypatch.setattr(
        "app.engines.compute.capabilities._probe_xgboost",
        lambda: AccelerationBackend(
            name="xgboost", available=False, version="3.4", detail="no cuda", workloads=[]
        ),
    )
    capabilities = detect_capabilities(refresh=True)
    assert capabilities.gpu_available if False else capabilities.gpu.available is False
    assert capabilities.gpu_workloads == []
    assert capabilities.recommended_backend == "cpu"
    assert any("No NVIDIA GPU" in note for note in capabilities.notes)


def test_capabilities_with_gpu_and_backends(monkeypatch, fresh_capabilities):
    monkeypatch.setattr(
        "app.engines.compute.capabilities.detect_gpu",
        lambda: GpuInfo(available=True, name="Fake GPU", memory_total_bytes=1),
    )
    monkeypatch.setattr(
        "app.engines.compute.capabilities._probe_cupy",
        lambda: AccelerationBackend(
            name="cupy", available=True, version="14", detail="ok", workloads=[WORKLOAD_CORRELATION]
        ),
    )
    monkeypatch.setattr(
        "app.engines.compute.capabilities._probe_xgboost",
        lambda: AccelerationBackend(
            name="xgboost",
            available=True,
            version="3.4",
            detail="cuda",
            workloads=[WORKLOAD_GRADIENT_BOOSTING],
        ),
    )
    capabilities = detect_capabilities(refresh=True)
    assert capabilities.gpu.available is True
    assert set(capabilities.gpu_workloads) == {WORKLOAD_CORRELATION, WORKLOAD_GRADIENT_BOOSTING}
    assert capabilities.cpu_workloads == [WORKLOAD_GRADIENT_BOOSTING]
    assert capabilities.recommended_backend == "gpu"


def test_capabilities_cache_is_reused(monkeypatch, fresh_capabilities):
    calls = {"count": 0}

    def fake_gpu():
        calls["count"] += 1
        return GpuInfo(available=False, detail="none")

    monkeypatch.setattr("app.engines.compute.capabilities.detect_gpu", fake_gpu)
    detect_capabilities(refresh=True)
    detect_capabilities()
    assert calls["count"] == 1


# --------------------------------------------------------------------- device
def test_normalize_backend_rejects_unknown():
    assert normalize_backend(None) == "auto"
    assert normalize_backend("GPU") == "gpu"
    with pytest.raises(ValueError, match="Unknown compute backend"):
        normalize_backend("tpu")


def test_resolve_cpu_is_always_explicit():
    resolution = resolve_backend("cpu", make_capabilities(gpu_available=True))
    assert resolution.effective == "cpu"
    assert resolution.fallback is False


def test_resolve_gpu_when_available():
    resolution = resolve_backend("gpu", make_capabilities(gpu_available=True))
    assert resolution.effective == "gpu"
    assert resolution.fallback is False


def test_resolve_gpu_falls_back_when_unavailable():
    resolution = resolve_backend("gpu", make_capabilities(gpu_available=False))
    assert resolution.effective == "cpu"
    assert resolution.fallback is True
    assert "fallback" in resolution.reason.lower()


def test_resolve_gpu_without_fallback_raises():
    with pytest.raises(ComputeUnavailableError, match="no NVIDIA GPU"):
        resolve_backend("gpu", make_capabilities(gpu_available=False), fallback_to_cpu=False)


def test_resolve_gpu_unsupported_workload_falls_back():
    capabilities = make_capabilities(gpu_available=True, gpu_workloads=[])
    resolution = resolve_backend("gpu", capabilities, workload=WORKLOAD_CORRELATION)
    assert resolution.effective == "cpu"
    assert resolution.fallback is True
    with pytest.raises(ComputeUnavailableError, match="no GPU backend supports"):
        resolve_backend(
            "gpu",
            capabilities,
            workload=WORKLOAD_CORRELATION,
            fallback_to_cpu=False,
        )


def test_resolve_auto_only_uses_supported_gpu():
    capabilities = make_capabilities(gpu_available=True)
    supported = resolve_backend("auto", capabilities, workload=WORKLOAD_CORRELATION)
    assert supported.effective == "gpu"
    unsupported = resolve_backend("auto", capabilities, workload="unknown_workload")
    assert unsupported.effective == "cpu"
    assert "no GPU backend supports" in unsupported.reason


def test_resolve_auto_respects_small_data_threshold():
    capabilities = make_capabilities(gpu_available=True)
    small = resolve_backend(
        "auto", capabilities, workload=WORKLOAD_CORRELATION, rows=500, min_gpu_rows=20_000
    )
    assert small.effective == "cpu"
    assert "threshold" in small.reason
    large = resolve_backend(
        "auto", capabilities, workload=WORKLOAD_CORRELATION, rows=50_000, min_gpu_rows=20_000
    )
    assert large.effective == "gpu"


# ------------------------------------------------------------------------ ops
def _correlation_input(rows=400, columns=5, missing=0.1, seed=11):
    rng = np.random.default_rng(seed)
    data = rng.normal(size=(rows, columns)) * np.arange(1, columns + 1) + 50
    mask = rng.random((rows, columns)) > missing
    return np.where(mask, data, np.nan), mask


def _manual_pairwise(values, mask, i, j):
    pair_mask = mask[:, i] & mask[:, j]
    a = values[pair_mask, i]
    b = values[pair_mask, j]
    if len(a) < 3 or a.std(ddof=1) == 0 or b.std(ddof=1) == 0:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def test_cpu_correlation_matches_manual_pairwise():
    values, mask = _correlation_input()
    outcome = pearson_correlation_matrix(values, mask, backend="cpu")
    assert outcome.backend == "cpu"
    assert outcome.transfer_ms == 0.0
    for i in range(values.shape[1]):
        for j in range(values.shape[1]):
            expected = _manual_pairwise(values, mask, i, j) if i != j else (
                1.0 if values[mask[:, i], i].std(ddof=1) > 0 else None
            )
            actual = outcome.matrix[i][j]
            if expected is None:
                assert actual is None
            else:
                assert actual == pytest.approx(expected, abs=1e-9)


def test_correlation_chunking_is_irrelevant():
    values, mask = _correlation_input(rows=500)
    a = pearson_correlation_matrix(values, mask, backend="cpu", chunk_rows=37)
    b = pearson_correlation_matrix(values, mask, backend="cpu", chunk_rows=10_000)
    for row_a, row_b in zip(a.matrix, b.matrix, strict=True):
        for value_a, value_b in zip(row_a, row_b, strict=True):
            if value_a is None:
                assert value_b is None
            else:
                assert value_b == pytest.approx(value_a, abs=1e-12)


def test_correlation_constant_and_insufficient_pairs():
    values = np.array(
        [[1.0, 5.0, 9.0], [1.0, 6.0, np.nan], [1.0, 7.0, np.nan], [1.0, np.nan, np.nan]],
        dtype=np.float64,
    )
    mask = ~np.isnan(values)
    outcome = pearson_correlation_matrix(values, mask)
    assert outcome.matrix[0][0] is None  # constant column
    assert outcome.matrix[1][1] == 1.0  # 3 valid rows with variance
    assert outcome.matrix[2][2] is None  # a single valid row is never enough
    assert outcome.matrix[0][1] is None  # correlation with a constant column is undefined
    assert outcome.matrix[1][2] is None  # fewer than min_observations pairs


def test_correlation_empty_matrix():
    outcome = pearson_correlation_matrix(np.empty((5, 0)), np.empty((5, 0), dtype=bool))
    assert outcome.matrix == []


def test_correlation_rejects_mismatched_shapes():
    with pytest.raises(ValueError, match="same shape"):
        pearson_correlation_matrix(np.zeros((3, 2)), np.zeros((2, 3), dtype=bool))


def test_gpu_correlation_matches_cpu():
    pytest.importorskip("cupy")
    values, mask = _correlation_input(rows=2_000)
    cpu = pearson_correlation_matrix(values, mask, backend="cpu")
    try:
        gpu = pearson_correlation_matrix(values, mask, backend="gpu")
    except ComputeUnavailableError as exc:
        pytest.skip(f"GPU runtime unavailable: {exc}")
    assert gpu.backend == "gpu"
    assert gpu.transfer_ms >= 0
    for row_cpu, row_gpu in zip(cpu.matrix, gpu.matrix, strict=True):
        for value_cpu, value_gpu in zip(row_cpu, row_gpu, strict=True):
            if value_cpu is None:
                assert value_gpu is None
            else:
                assert value_gpu == pytest.approx(value_cpu, abs=1e-9)


def test_gpu_correlation_without_cupy_raises(monkeypatch):
    def unavailable():
        raise ComputeUnavailableError("GPU execution was requested but CuPy is not available.")

    monkeypatch.setattr("app.engines.compute.ops._cupy", unavailable)
    values, mask = _correlation_input(rows=50)
    with pytest.raises(ComputeUnavailableError):
        pearson_correlation_matrix(values, mask, backend="gpu")


# ----------------------------------------------------------------- benchmarks
def test_list_suites_exposes_definitions():
    suites = {suite.id: suite for suite in benchmarks.list_suites()}
    assert set(suites) == {"correlation", "gradient_boosting"}
    assert suites["correlation"].estimate_seconds > 0


def test_run_correlation_suite_records_trials_and_medians():
    capabilities = make_capabilities(gpu_available=False)
    result = benchmarks.run_suite(
        "correlation", capabilities, trials=1, sizes=[500]
    )
    assert result.suite == "correlation"
    assert result.trials == 1
    workload = result.workloads[0]
    assert workload.rows == 500
    assert workload.supported_backends == ["cpu"]
    assert [trial.backend for trial in workload.trials] == ["cpu"]
    trial = workload.trials[0]
    assert trial.total_ms == pytest.approx(trial.execution_ms + (trial.transfer_ms or 0.0))
    assert workload.median_ms["cpu"] is not None
    assert workload.iqr_ms["cpu"] is None  # single trial has no variability
    assert workload.speedup_gpu_vs_cpu is None  # no fabricated GPU comparison
    assert result.hardware["cpu"]


def test_run_correlation_suite_never_claims_gpu_without_backend():
    capabilities = make_capabilities(gpu_available=True, gpu_workloads=[])
    result = benchmarks.run_suite("correlation", capabilities, trials=1, sizes=[300])
    workload = result.workloads[0]
    assert all(trial.backend == "cpu" for trial in workload.trials)


def test_run_gradient_boosting_suite_reports_supported_backends():
    capabilities = make_capabilities(gpu_available=False)
    result = benchmarks.run_suite(
        "gradient_boosting", capabilities, trials=1, sizes=[300]
    )
    workload = result.workloads[0]
    for trial in workload.trials:
        assert trial.backend in workload.supported_backends
    if workload.skipped_reason:
        assert workload.trials == []


def test_run_suite_validates_inputs():
    capabilities = make_capabilities(gpu_available=False)
    with pytest.raises(ValueError, match="Unknown benchmark suite"):
        benchmarks.run_suite("nope", capabilities)
    with pytest.raises(ValueError, match="at least one value"):
        benchmarks.run_suite("correlation", capabilities, sizes=[10])
