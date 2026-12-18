"""Typed models for compute capability detection, backend selection and benchmarks.

These models are transport-agnostic: the API layer reuses them directly for
responses, while engines exchange the same shapes internally.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ComputeBackendName = Literal["auto", "cpu", "gpu"]
EffectiveBackendName = Literal["cpu", "gpu"]

# Workload keys shared between capability detection, ML integration and benchmarks.
WORKLOAD_GRADIENT_BOOSTING = "ml_gradient_boosting"
WORKLOAD_CORRELATION = "correlation"


class CpuInfo(BaseModel):
    name: str
    physical_cores: int | None = None
    logical_cores: int | None = None
    architecture: str
    platform: str
    total_memory_bytes: int | None = None


class GpuInfo(BaseModel):
    available: bool = False
    name: str | None = None
    memory_total_bytes: int | None = None
    memory_free_bytes: int | None = None
    driver_version: str | None = None
    cuda_driver_version: str | None = None
    detail: str | None = None


class AccelerationBackend(BaseModel):
    """One optional GPU-capable library and the workloads it can serve."""

    name: str
    available: bool
    version: str | None = None
    detail: str
    workloads: list[str] = Field(default_factory=list)


class ComputeCapabilities(BaseModel):
    cpu: CpuInfo
    gpu: GpuInfo
    backends: list[AccelerationBackend]
    gpu_workloads: list[str] = Field(default_factory=list)
    cpu_workloads: list[str] = Field(default_factory=list)
    recommended_backend: EffectiveBackendName = "cpu"
    notes: list[str] = Field(default_factory=list)
    detected_at: datetime | None = None


class ComputeSettingsOut(BaseModel):
    """Requested compute preference plus the backend it resolves to right now."""

    compute_backend: ComputeBackendName
    fallback_to_cpu: bool
    effective_backend: EffectiveBackendName
    source: Literal["database", "environment"]
    updated_at: datetime | None = None
    gpu_available: bool
    resolution_reason: str


class ComputeSettingsUpdate(BaseModel):
    compute_backend: ComputeBackendName | None = None
    fallback_to_cpu: bool | None = None


class BackendResolution(BaseModel):
    requested: ComputeBackendName
    effective: EffectiveBackendName
    fallback: bool = False
    fallback_allowed: bool = True
    reason: str
    workload: str | None = None


class BenchmarkTrial(BaseModel):
    """One measured repetition of a benchmark workload."""

    backend: EffectiveBackendName
    execution_ms: float
    transfer_ms: float | None = None
    total_ms: float
    peak_memory_bytes: int | None = None
    gpu_memory_bytes: int | None = None


class BenchmarkWorkloadResult(BaseModel):
    workload: str
    label: str
    supported_backends: list[EffectiveBackendName]
    rows: int
    columns: int
    trials: list[BenchmarkTrial]
    median_ms: dict[str, float | None] = Field(default_factory=dict)
    iqr_ms: dict[str, float | None] = Field(default_factory=dict)
    speedup_gpu_vs_cpu: float | None = None
    note: str | None = None
    skipped_reason: str | None = None


class BenchmarkSuiteResult(BaseModel):
    """Aggregate result of running one benchmark suite."""

    suite: str
    label: str
    description: str
    trials: int
    workloads: list[BenchmarkWorkloadResult]
    hardware: dict[str, Any]
    capabilities: ComputeCapabilities | None = None
    notes: list[str] = Field(default_factory=list)
    duration_ms: float


class BenchmarkRunSummary(BaseModel):
    id: str
    suite: str
    label: str
    status: str
    created_at: datetime | None = None
    duration_ms: float | None = None
    hardware_summary: str | None = None
    workload_count: int = 0
    gpu_used: bool = False


class BenchmarkRunDetail(BenchmarkRunSummary):
    result: BenchmarkSuiteResult | None = None
    error: str | None = None


class BenchmarkSuiteInfo(BaseModel):
    id: str
    label: str
    description: str
    workloads: list[str]
    estimate_seconds: float
