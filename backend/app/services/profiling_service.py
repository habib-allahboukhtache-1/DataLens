"""Profiling orchestration: dataset lookup, safe path resolution, caching.

Caching model
-------------
Stored dataset files are immutable (uploads are written once under a UUID
name and never modified), so a profile keyed by dataset id plus the file's
size/mtime fingerprint can never go stale. The fingerprint is included
anyway so replaced files are re-profiled. Caches are bounded LRU caches;
nothing is persisted across restarts.
"""

import logging
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from app.core.config import Settings
from app.core.errors import ApiError
from app.engines.profiling import ComputedProfile, PolarsDatasetProfiler, build_distribution
from app.engines.profiling.schemas import (
    CorrelationResponse,
    DistributionResponse,
    ProfileResponse,
    QualityReport,
)
from app.repositories.dataset_repository import DatasetRepository
from app.services.compute_service import ComputeService
from app.services.storage import DatasetStorage

logger = logging.getLogger("dataworkbench.profiling")


class ProfilingService:
    def __init__(
        self,
        settings: Settings,
        repository: DatasetRepository,
        storage: DatasetStorage,
        profiler: PolarsDatasetProfiler,
        compute_service: ComputeService | None = None,
    ) -> None:
        self._settings = settings
        self._repo = repository
        self._storage = storage
        self._profiler = profiler
        self._compute_service = compute_service
        # Per-instance bounded caches (see module docstring).
        self._compute_cached = lru_cache(maxsize=settings.profile_cache_size)(self._compute)
        self._distribution_cached = lru_cache(maxsize=settings.distribution_cache_size)(
            self._distribution
        )

    # ------------------------------------------------------------- internals
    def _path_for(self, dataset_id: str) -> tuple[Path, int]:
        record = self._repo.get(dataset_id)
        if record is None:
            raise ApiError(404, "dataset_not_found", "Dataset not found.")
        path = self._storage.path_for(record.stored_filename)
        if not path.is_file():
            raise ApiError(404, "dataset_file_missing", "Dataset file is missing.")
        return path, record.file_size_bytes

    def _compute(
        self, dataset_id: str, path_str: str, size: int, mtime_ns: int, file_size_bytes: int
    ) -> ComputedProfile:
        logger.info(
            "Profiling dataset id=%s path=%s bytes=%s", dataset_id, path_str, file_size_bytes
        )
        requested = self._compute_service.requested_backend() if self._compute_service else "cpu"
        try:
            return self._profiler.compute(
                dataset_id,
                Path(path_str),
                file_size_bytes,
                compute=requested,
                min_gpu_rows=self._settings.gpu_min_rows,
            )
        except Exception as exc:
            logger.exception("Profiling failed for %s", dataset_id)
            raise ApiError(
                422,
                "profiling_failed",
                "The dataset could not be profiled. It may be corrupted or unsupported.",
            ) from exc

    def _distribution(
        self,
        dataset_id: str,
        path_str: str,
        size: int,
        mtime_ns: int,
        column: str,
        bins: int,
        top_n: int,
    ) -> DistributionResponse:
        try:
            return build_distribution(
                Path(path_str), dataset_id, column, bins=bins, top_n=top_n
            )
        except Exception as exc:
            logger.exception("Distribution failed for %s column %s", dataset_id, column)
            raise ApiError(
                422, "distribution_failed", "The column distribution could not be computed."
            ) from exc

    def _computed(self, dataset_id: str) -> ComputedProfile:
        path, file_size = self._path_for(dataset_id)
        stat = path.stat()
        return self._compute_cached(
            dataset_id, str(path), stat.st_size, stat.st_mtime_ns, file_size
        )

    # ---------------------------------------------------------------- public
    def profile(self, dataset_id: str) -> ProfileResponse:
        computed = self._computed(dataset_id)
        return computed.profile.model_copy(update={"generated_at": datetime.now(UTC)})

    def quality(self, dataset_id: str) -> QualityReport:
        computed = self._computed(dataset_id)
        return computed.quality.model_copy(update={"generated_at": datetime.now(UTC)})

    def correlations(self, dataset_id: str) -> CorrelationResponse:
        return self._computed(dataset_id).correlations

    def distribution(
        self, dataset_id: str, column: str, bins: int, top_n: int
    ) -> DistributionResponse:
        computed = self._computed(dataset_id)
        known = {item.name for item in computed.profile.columns}
        if column not in known:
            raise ApiError(404, "column_not_found", f"Column '{column}' not found.")

        effective_bins = min(max(bins, 2), self._settings.max_histogram_bins)
        effective_top_n = min(max(top_n, 1), self._settings.max_distribution_categories)
        path, _ = self._path_for(dataset_id)
        stat = path.stat()
        return self._distribution_cached(
            dataset_id,
            str(path),
            stat.st_size,
            stat.st_mtime_ns,
            column,
            effective_bins,
            effective_top_n,
        )
