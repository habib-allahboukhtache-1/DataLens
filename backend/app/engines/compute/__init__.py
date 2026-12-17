"""Compute capability detection and backend selection (CPU always, GPU optional)."""

from app.engines.compute.hardware import detect_cpu, detect_gpu
from app.engines.compute.schemas import (
    AccelerationBackend,
    BackendResolution,
    BenchmarkRunDetail,
    BenchmarkRunSummary,
    BenchmarkSuiteInfo,
    BenchmarkSuiteResult,
    BenchmarkTrial,
    BenchmarkWorkloadResult,
    ComputeBackendName,
    ComputeCapabilities,
    ComputeSettingsOut,
    ComputeSettingsUpdate,
    CpuInfo,
    EffectiveBackendName,
    GpuInfo,
)

__all__ = [
    "AccelerationBackend",
    "BackendResolution",
    "BenchmarkRunDetail",
    "BenchmarkRunSummary",
    "BenchmarkSuiteInfo",
    "BenchmarkSuiteResult",
    "BenchmarkTrial",
    "BenchmarkWorkloadResult",
    "ComputeBackendName",
    "ComputeCapabilities",
    "ComputeSettingsOut",
    "ComputeSettingsUpdate",
    "CpuInfo",
    "EffectiveBackendName",
    "GpuInfo",
    "detect_cpu",
    "detect_gpu",
]
