"""Dataset profiling engine (CPU, Polars + DuckDB)."""

from app.engines.profiling.distribution_analyzer import build_distribution
from app.engines.profiling.profiler import ComputedProfile, PolarsDatasetProfiler

__all__ = ["ComputedProfile", "PolarsDatasetProfiler", "build_distribution"]
