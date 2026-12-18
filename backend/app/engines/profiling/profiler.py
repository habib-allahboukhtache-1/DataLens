"""Dataset profiler: one pass over the stored CSV produces the full profile,
quality report and correlation matrices. The service layer caches the result.

CPU-first: all computation goes through Polars (and DuckDB for duplicate
rows). The engine exposes plain Pydantic results and knows nothing about
FastAPI, so an alternative compute engine could implement the same contract.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from app.engines.csv import scan_dataset_csv
from app.engines.profiling.column_profiler import profile_column
from app.engines.profiling.correlation_analyzer import correlate
from app.engines.profiling.quality_analyzer import analyze_quality, count_duplicate_rows
from app.engines.profiling.schemas import (
    CorrelationResponse,
    DatasetOverview,
    ProfileResponse,
    QualityReport,
)

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.services.dataset_cache import DatasetFrameCache


@dataclass(frozen=True)
class ComputedProfile:
    profile: ProfileResponse
    quality: QualityReport
    correlations: CorrelationResponse


class PolarsDatasetProfiler:
    """Profiling engine contract: compute(dataset_id, path, file_size_bytes)."""

    def __init__(self, frame_cache: "DatasetFrameCache | None" = None) -> None:
        self._frame_cache = frame_cache

    def compute(
        self,
        dataset_id: str,
        path: Path,
        file_size_bytes: int,
        compute: str = "cpu",
        min_gpu_rows: int = 20_000,
    ) -> ComputedProfile:
        df = (
            self._frame_cache.read(path)
            if self._frame_cache is not None
            else scan_dataset_csv(path).collect()
        )
        columns = [profile_column(df[name], name) for name in df.columns]
        # Reuse the parsed frame instead of re-reading the CSV through DuckDB.
        duplicate_rows = count_duplicate_rows(df)

        kinds: dict[str, int] = {}
        for column in columns:
            kinds[column.kind] = kinds.get(column.kind, 0) + 1

        overview = DatasetOverview(
            rows=df.height,
            columns=df.width,
            memory_estimate_bytes=int(df.estimated_size()),
            file_size_bytes=file_size_bytes,
            numeric_columns=kinds.get("numeric", 0),
            categorical_columns=kinds.get("categorical", 0),
            datetime_columns=kinds.get("datetime", 0),
            boolean_columns=kinds.get("boolean", 0),
            columns_with_missing=sum(1 for c in columns if c.missing_values > 0),
            total_missing_cells=sum(c.missing_values for c in columns),
            duplicate_rows=duplicate_rows,
            type_distribution=kinds,
        )

        quality = analyze_quality(df, dataset_id, columns, duplicate_rows)
        correlations = correlate(
            df, dataset_id, compute=compute, min_gpu_rows=min_gpu_rows
        )

        return ComputedProfile(
            profile=ProfileResponse(
                dataset_id=dataset_id,
                generated_at=datetime.now(UTC),
                overview=overview,
                columns=columns,
            ),
            quality=quality,
            correlations=correlations,
        )
