"""Compute capability, settings and benchmark routes."""

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field

from app.api.deps import get_compute_service
from app.engines.compute.schemas import (
    BenchmarkRunDetail,
    BenchmarkRunSummary,
    BenchmarkSuiteInfo,
    ComputeCapabilities,
    ComputeSettingsOut,
    ComputeSettingsUpdate,
)
from app.services.compute_service import ComputeService

router = APIRouter(tags=["compute"])


class BenchmarkRunRequest(BaseModel):
    suite: str = Field(min_length=1, description="Benchmark suite id, e.g. 'correlation'.")
    trials: int = Field(default=2, ge=1, le=5, description="Measured repetitions per backend.")
    sizes: list[int] | None = Field(
        default=None,
        description="Optional row counts to benchmark; defaults come from the suite.",
    )


@router.get(
    "/compute/capabilities",
    response_model=ComputeCapabilities,
    summary="Detect compute hardware and GPU backends",
    description=(
        "Reports CPU information, NVIDIA GPU details when present and the "
        "optional acceleration libraries that are actually importable."
    ),
)
def get_compute_capabilities(
    refresh: bool = Query(default=False, description="Re-probe instead of using the cached result."),
    service: ComputeService = Depends(get_compute_service),
) -> ComputeCapabilities:
    return service.capabilities(refresh=refresh)


@router.get(
    "/compute/settings",
    response_model=ComputeSettingsOut,
    summary="Get the compute preference and its effective backend",
)
def get_compute_settings(
    service: ComputeService = Depends(get_compute_service),
) -> ComputeSettingsOut:
    return service.get_settings()


@router.put(
    "/compute/settings",
    response_model=ComputeSettingsOut,
    summary="Update the compute preference",
    description=(
        "Persists 'auto', 'cpu' or 'gpu' plus the CPU fallback flag. Explicit "
        "GPU requests still fail when no GPU backend exists and fallback is off."
    ),
)
def update_compute_settings(
    payload: ComputeSettingsUpdate,
    service: ComputeService = Depends(get_compute_service),
) -> ComputeSettingsOut:
    return service.update_settings(payload)


@router.get(
    "/compute/benchmark-suites",
    response_model=list[BenchmarkSuiteInfo],
    summary="List available benchmark suites",
)
def get_benchmark_suites(
    service: ComputeService = Depends(get_compute_service),
) -> list[BenchmarkSuiteInfo]:
    return service.list_suites()


@router.get(
    "/compute/benchmarks",
    response_model=list[BenchmarkRunSummary],
    summary="List persisted benchmark runs (newest first)",
)
def get_benchmarks(
    limit: int = Query(default=50, ge=1, le=200),
    service: ComputeService = Depends(get_compute_service),
) -> list[BenchmarkRunSummary]:
    return service.list_benchmarks(limit=limit)


@router.post(
    "/compute/benchmarks/run",
    response_model=BenchmarkRunDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Run a benchmark suite and persist the result",
    description=(
        "Executes CPU (and GPU when supported) workloads with warm-up, "
        "synchronization and repeated trials, then stores raw trials, medians "
        "and the hardware snapshot."
    ),
)
def run_benchmark(
    payload: BenchmarkRunRequest,
    service: ComputeService = Depends(get_compute_service),
) -> BenchmarkRunDetail:
    return service.run_benchmark(payload.suite, trials=payload.trials, sizes=payload.sizes)


@router.get(
    "/compute/benchmarks/{benchmark_id}",
    response_model=BenchmarkRunDetail,
    summary="Get one benchmark run with full results",
)
def get_benchmark(
    benchmark_id: str,
    service: ComputeService = Depends(get_compute_service),
) -> BenchmarkRunDetail:
    return service.get_benchmark(benchmark_id)
