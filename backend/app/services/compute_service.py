"""Compute capability, settings and benchmark orchestration."""

import logging
import uuid

from app.core.config import Settings
from app.core.errors import ApiError
from app.engines.compute.benchmarks import list_suites, run_suite
from app.engines.compute.capabilities import detect_capabilities
from app.engines.compute.device import (
    ComputeUnavailableError,
    normalize_backend,
    resolve_backend,
)
from app.engines.compute.schemas import (
    BackendResolution,
    BenchmarkRunDetail,
    BenchmarkRunSummary,
    BenchmarkSuiteInfo,
    ComputeCapabilities,
    ComputeSettingsOut,
    ComputeSettingsUpdate,
)
from app.models.compute import BenchmarkRecord, ComputeSettingsRecord
from app.repositories.compute_repository import ComputeRepository

logger = logging.getLogger("dataworkbench.compute")


class ComputeService:
    def __init__(self, settings: Settings, repository: ComputeRepository) -> None:
        self._settings = settings
        self._repo = repository

    # ------------------------------------------------------------ capabilities
    def capabilities(self, refresh: bool = False) -> ComputeCapabilities:
        return detect_capabilities(refresh=refresh)

    # ---------------------------------------------------------------- settings
    def _requested(self) -> tuple[str, bool, str, object]:
        record = self._repo.get_settings()
        if record is not None:
            return (
                normalize_backend(record.compute_backend),
                record.fallback_to_cpu,
                "database",
                record.updated_at,
            )
        return (
            normalize_backend(self._settings.compute_backend),
            self._settings.compute_fallback_to_cpu,
            "environment",
            None,
        )

    def get_settings(self) -> ComputeSettingsOut:
        backend, fallback, source, updated_at = self._requested()
        capabilities = self.capabilities()
        effective = "cpu"
        reason = ""
        try:
            resolution = resolve_backend(
                backend,
                capabilities,
                fallback_to_cpu=fallback,
                min_gpu_rows=self._settings.gpu_min_rows,
            )
            effective = resolution.effective
            reason = resolution.reason
        except ComputeUnavailableError as exc:
            reason = f"{exc} Requests will fail until CPU fallback is enabled."
        return ComputeSettingsOut(
            compute_backend=backend,  # type: ignore[arg-type]
            fallback_to_cpu=fallback,
            effective_backend=effective,  # type: ignore[arg-type]
            source=source,  # type: ignore[arg-type]
            updated_at=updated_at,  # type: ignore[arg-type]
            gpu_available=capabilities.gpu.available,
            resolution_reason=reason,
        )

    def update_settings(self, payload: ComputeSettingsUpdate) -> ComputeSettingsOut:
        backend, fallback, _, _ = self._requested()
        if payload.compute_backend is not None:
            backend = normalize_backend(payload.compute_backend)
        if payload.fallback_to_cpu is not None:
            fallback = payload.fallback_to_cpu
        self._repo.save_settings(
            ComputeSettingsRecord(compute_backend=backend, fallback_to_cpu=fallback)
        )
        return self.get_settings()

    def requested_backend(self) -> str:
        """The global compute preference ('auto' | 'cpu' | 'gpu')."""
        backend, _, _, _ = self._requested()
        return backend

    def resolve(
        self,
        *,
        workload: str | None = None,
        rows: int | None = None,
        requested: str | None = None,
        fallback_to_cpu: bool | None = None,
    ) -> BackendResolution:
        """Resolve a backend for one operation, honouring the global preference.

        ``requested="auto"`` (or None) follows the global compute setting; an
        explicit ``cpu``/``gpu`` overrides it for that operation.
        """
        global_backend, global_fallback, _, _ = self._requested()
        backend = global_backend if requested in (None, "auto") else normalize_backend(requested)
        fallback = global_fallback if fallback_to_cpu is None else fallback_to_cpu
        return resolve_backend(
            backend,
            self.capabilities(),
            workload=workload,
            fallback_to_cpu=fallback,
            rows=rows,
            min_gpu_rows=self._settings.gpu_min_rows,
        )

    # --------------------------------------------------------------- benchmarks
    def list_suites(self) -> list[BenchmarkSuiteInfo]:
        return list_suites()

    def run_benchmark(
        self, suite: str, trials: int = 2, sizes: list[int] | None = None
    ) -> BenchmarkRunDetail:
        capabilities = self.capabilities(refresh=True)
        try:
            result = run_suite(suite, capabilities, trials=trials, sizes=sizes)
        except ValueError as exc:
            raise ApiError(400, "invalid_benchmark", str(exc)) from exc
        record = BenchmarkRecord(
            id=str(uuid.uuid4()),
            suite=result.suite,
            label=result.label,
            status="completed",
            config={"trials": result.trials, "sizes": [w.rows for w in result.workloads]},
            hardware=result.hardware,
            result=result.model_dump(mode="json"),
            duration_ms=result.duration_ms,
        )
        self._repo.save_benchmark(record)
        logger.info("Benchmark %s (%s) finished in %.1f ms", record.id, suite, result.duration_ms)
        return self._detail(record)

    def list_benchmarks(self, limit: int = 50) -> list[BenchmarkRunSummary]:
        return [self._summary(record) for record in self._repo.list_benchmarks(limit)]

    def get_benchmark(self, benchmark_id: str) -> BenchmarkRunDetail:
        record = self._repo.get_benchmark(benchmark_id)
        if record is None:
            raise ApiError(404, "benchmark_not_found", "Benchmark run not found.")
        return self._detail(record)

    @staticmethod
    def _summary(record: BenchmarkRecord) -> BenchmarkRunSummary:
        hardware = record.hardware
        gpu = hardware.get("gpu")
        summary = f"{hardware.get('cpu', 'CPU')} · {gpu or 'CPU only'}"
        result = record.result or {}
        workloads = result.get("workloads") or []
        gpu_used = any(
            trial.get("backend") == "gpu"
            for workload in workloads
            for trial in workload.get("trials", [])
        )
        return BenchmarkRunSummary(
            id=record.id,
            suite=record.suite,
            label=record.label,
            status=record.status,
            created_at=record.created_at,
            duration_ms=record.duration_ms,
            hardware_summary=summary,
            workload_count=len(workloads),
            gpu_used=gpu_used,
        )

    def _detail(self, record: BenchmarkRecord) -> BenchmarkRunDetail:
        summary = self._summary(record)
        return BenchmarkRunDetail(
            **summary.model_dump(),
            result=record.result,
            error=record.error,
        )
