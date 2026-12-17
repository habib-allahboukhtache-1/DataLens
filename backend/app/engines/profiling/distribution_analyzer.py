"""Distribution data for charts (histograms and frequency tables).

Numeric histograms use equal-width bins over the complete non-missing column -
no sampling, so bin counts are exact. The returned breakpoints are Polars'
upper bin edges; lower edges are derived from the previous breakpoint (the
first lower edge is the column minimum).
"""

from pathlib import Path

import polars as pl

from app.engines.csv import scan_dataset_csv
from app.engines.profiling.column_profiler import (
    classify_kind,
    clean_series,
    nan_count,
)
from app.engines.profiling.schemas import (
    CategoryFrequency,
    DistributionResponse,
    HistogramBin,
)

DEFAULT_BINS = 20
DEFAULT_TOP_N = 15


def _histogram(clean: pl.Series, bins: int) -> list[HistogramBin]:
    if clean.len() == 0:
        return []
    minimum = float(clean.min())  # type: ignore[arg-type]
    maximum = float(clean.max())  # type: ignore[arg-type]
    if minimum == maximum:
        return [HistogramBin(lower=minimum, upper=maximum, count=clean.len())]
    raw = clean.hist(bin_count=bins)
    result: list[HistogramBin] = []
    previous_upper = minimum
    for breakpoint, _category, count in raw.rows():
        upper = float(breakpoint)
        result.append(HistogramBin(lower=previous_upper, upper=upper, count=int(count)))
        previous_upper = upper
    return result


def _frequency_table(
    clean: pl.Series, top_n: int
) -> tuple[list[CategoryFrequency], int]:
    if clean.len() == 0:
        return [], 0
    counts = clean.value_counts(sort=True)
    head = counts.head(top_n)
    categories = [
        CategoryFrequency(
            value=str(value), count=int(count), percentage=round(count / clean.len() * 100, 4)
        )
        for value, count in head.rows()
    ]
    other = int(counts["count"].sum() - head["count"].sum())
    return categories, other


def _temporal_categories(clean: pl.Series, top_n: int) -> tuple[list[CategoryFrequency], int]:
    """Bucket date/datetime columns by month for a readable distribution."""
    if clean.len() == 0:
        return [], 0
    try:
        buckets = clean.dt.truncate("1mo")
    except (pl.exceptions.PolarsError, AttributeError, TypeError):
        buckets = clean
    counts = buckets.value_counts(name="count")
    counts = counts.sort(by=counts.columns[0])
    head = counts.head(top_n)
    categories = [
        CategoryFrequency(
            value=str(value), count=int(count), percentage=round(count / clean.len() * 100, 4)
        )
        for value, count in head.rows()
    ]
    other = int(counts["count"].sum() - head["count"].sum())
    return categories, other


def build_distribution(
    path: Path,
    dataset_id: str,
    column: str,
    bins: int = DEFAULT_BINS,
    top_n: int = DEFAULT_TOP_N,
) -> DistributionResponse:
    series = scan_dataset_csv(path).select(pl.col(column)).collect().to_series()
    kind = classify_kind(series.dtype)
    missing = series.null_count() + nan_count(series)
    clean = clean_series(series)

    response = DistributionResponse(
        dataset_id=dataset_id,
        column=column,
        kind=kind,
        total_rows=series.len(),
        non_null_values=clean.len(),
        missing_values=missing,
    )

    if kind == "numeric":
        response.histogram = _histogram(clean, bins)
        response.method = (
            f"Equal-width histogram with {bins} bins over all non-missing values; "
            "no sampling. Bins are (lower, upper] except the first, which includes its lower edge."
        )
    elif kind in ("categorical", "boolean"):
        response.categories, response.other_count = _frequency_table(clean, top_n)
        response.method = (
            f"Frequency table of the {top_n} most common values among non-missing values; "
            "no sampling."
        )
    elif kind == "datetime":
        response.categories, response.other_count = _temporal_categories(clean, top_n)
        response.method = "Counts per calendar month (UTC-naive), most recent buckets first."
    else:
        response.method = "This column type is not supported by distribution analysis."
    return response
