"""Per-column statistics.

Missing values are defined as null cells, plus NaN for float columns (NaN is
treated as missing so statistics are not silently poisoned). Unique counts
exclude missing values and percentages are relative to non-missing values.
"""

import math

import polars as pl

from app.engines.profiling.schemas import (
    BooleanStatistics,
    CategoryFrequency,
    ColumnKind,
    ColumnProfile,
    DatetimeStatistics,
    NumericStatistics,
)

TOP_CATEGORIES = 10


def finite_or_none(value: object) -> float | None:
    """Coerce to a JSON-safe finite float (NaN/inf -> None)."""
    if value is None:
        return None
    try:
        result = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def classify_kind(dtype: pl.DataType) -> ColumnKind:
    if dtype == pl.Boolean:
        return "boolean"
    if dtype.is_numeric():
        return "numeric"
    if dtype.is_temporal():
        return "datetime"
    if dtype in (pl.String, pl.Categorical, pl.Enum):
        return "categorical"
    return "unsupported"


def nan_count(series: pl.Series) -> int:
    return int(series.is_nan().sum()) if series.dtype.is_float() else 0


def clean_series(series: pl.Series) -> pl.Series:
    """Drop missing values (nulls, and NaN for floats)."""
    cleaned = series.drop_nulls()
    if series.dtype.is_float():
        cleaned = cleaned.drop_nans()
    return cleaned


def _iso(value: object) -> str | None:
    if value is None:
        return None
    isoformat = getattr(value, "isoformat", None)
    return isoformat() if callable(isoformat) else str(value)


def _numeric_stats(clean: pl.Series) -> NumericStatistics:
    if clean.len() == 0:
        return NumericStatistics(
            mean=None, median=None, std=None, variance=None, min=None, max=None,
            q1=None, q3=None, iqr=None, skewness=None, zero_count=0, negative_count=0,
        )
    q1 = finite_or_none(clean.quantile(0.25, interpolation="linear"))
    q3 = finite_or_none(clean.quantile(0.75, interpolation="linear"))
    return NumericStatistics(
        mean=finite_or_none(clean.mean()),
        median=finite_or_none(clean.median()),
        std=finite_or_none(clean.std()),
        variance=finite_or_none(clean.var()),
        min=finite_or_none(clean.min()),
        max=finite_or_none(clean.max()),
        q1=q1,
        q3=q3,
        iqr=(q3 - q1) if q1 is not None and q3 is not None else None,
        skewness=finite_or_none(clean.skew()),
        zero_count=int((clean == 0).sum()),
        negative_count=int((clean < 0).sum()),
    )


def _top_categories(clean: pl.Series, limit: int = TOP_CATEGORIES) -> list[CategoryFrequency]:
    if clean.len() == 0:
        return []
    counts = clean.value_counts(sort=True).head(limit)
    return [
        CategoryFrequency(value=str(value), count=int(count), percentage=round(count / clean.len() * 100, 4))
        for value, count in counts.rows()
    ]


def _boolean_stats(series: pl.Series) -> BooleanStatistics:
    clean = series.drop_nulls()
    true_count = int(clean.sum()) if clean.len() else 0
    return BooleanStatistics(
        true_count=true_count,
        false_count=clean.len() - true_count,
        missing_count=series.null_count(),
    )


def _datetime_stats(series: pl.Series, clean: pl.Series) -> DatetimeStatistics:
    minimum = clean.min() if clean.len() else None
    maximum = clean.max() if clean.len() else None
    range_days: float | None = None
    if minimum is not None and maximum is not None:
        try:
            delta = maximum - minimum
            if hasattr(delta, "total_seconds"):
                range_days = delta.total_seconds() / 86400
            elif hasattr(delta, "days"):
                range_days = float(delta.days)
        except (TypeError, AttributeError):
            range_days = None
    return DatetimeStatistics(
        min=_iso(minimum),
        max=_iso(maximum),
        range_days=finite_or_none(range_days),
        missing_count=series.null_count(),
    )


def profile_column(series: pl.Series, name: str) -> ColumnProfile:
    kind = classify_kind(series.dtype)
    missing = series.null_count() + nan_count(series)
    total = series.len()
    clean = clean_series(series)
    non_missing = clean.len()
    unique = int(clean.n_unique()) if non_missing else 0

    profile = ColumnProfile(
        name=name,
        dtype=str(series.dtype),
        kind=kind,
        total_values=total,
        missing_values=missing,
        missing_percentage=round(missing / total * 100, 4) if total else 0.0,
        unique_values=int(unique),
        unique_percentage=round(unique / non_missing * 100, 4) if non_missing else 0.0,
    )

    if kind == "numeric":
        profile.numeric_stats = _numeric_stats(clean)
    elif kind == "boolean":
        profile.boolean_stats = _boolean_stats(series)
    elif kind == "datetime":
        profile.datetime_stats = _datetime_stats(series, clean)
    elif kind == "categorical":
        profile.top_categories = _top_categories(clean)
    return profile
