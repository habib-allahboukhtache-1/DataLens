"""Pydantic models for the profiling engine and its API responses.

These models are the single source of truth for the JSON returned by the
profiling endpoints. All values are computed from the stored dataset - never
synthesised.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ColumnKind = Literal["numeric", "categorical", "boolean", "datetime", "unsupported"]
Severity = Literal["info", "warning"]


class CategoryFrequency(BaseModel):
    value: str = Field(description="Category value rendered as text.")
    count: int = Field(description="Number of rows with this value.")
    percentage: float = Field(description="Share of non-missing values, 0-100.")


class NumericStatistics(BaseModel):
    mean: float | None
    median: float | None
    std: float | None = Field(description="Sample standard deviation (ddof=1).")
    variance: float | None = Field(description="Sample variance (ddof=1).")
    min: float | None
    max: float | None
    q1: float | None = Field(description="25th percentile (linear interpolation).")
    q3: float | None = Field(description="75th percentile (linear interpolation).")
    iqr: float | None = Field(description="Interquartile range: q3 - q1.")
    skewness: float | None = Field(description="Fisher-Pearson skewness; undefined for n < 3.")
    zero_count: int
    negative_count: int


class BooleanStatistics(BaseModel):
    true_count: int
    false_count: int
    missing_count: int


class DatetimeStatistics(BaseModel):
    min: str | None = Field(description="Earliest value, ISO 8601.")
    max: str | None = Field(description="Latest value, ISO 8601.")
    range_days: float | None = Field(description="max - min in days, when computable.")
    missing_count: int


class ColumnProfile(BaseModel):
    name: str
    dtype: str = Field(description="Physical Polars data type.")
    kind: ColumnKind = Field(description="Semantic kind used by the UI and analysers.")
    total_values: int = Field(description="Rows in the dataset (includes missing).")
    missing_values: int = Field(description="Null cells plus NaN for float columns.")
    missing_percentage: float
    unique_values: int = Field(description="Distinct non-missing values.")
    unique_percentage: float = Field(
        description="Distinct non-missing values as a share of non-missing values."
    )
    numeric_stats: NumericStatistics | None = None
    boolean_stats: BooleanStatistics | None = None
    datetime_stats: DatetimeStatistics | None = None
    top_categories: list[CategoryFrequency] = Field(default_factory=list)


class DatasetOverview(BaseModel):
    rows: int
    columns: int
    memory_estimate_bytes: int = Field(
        description="In-memory size of the parsed dataframe; not the CSV file size."
    )
    file_size_bytes: int = Field(description="Original stored CSV size on disk.")
    numeric_columns: int
    categorical_columns: int
    datetime_columns: int
    boolean_columns: int
    columns_with_missing: int
    total_missing_cells: int
    duplicate_rows: int | None = Field(
        description="Rows identical to an earlier row across all columns; null if unsupported."
    )
    type_distribution: dict[str, int]


class ProfileResponse(BaseModel):
    dataset_id: str
    generated_at: datetime
    overview: DatasetOverview
    columns: list[ColumnProfile]


class MissingColumnSummary(BaseModel):
    column: str
    missing_values: int
    missing_percentage: float


class OutlierCandidate(BaseModel):
    column: str
    outlier_count: int
    outlier_percentage: float
    lower_fence: float
    upper_fence: float
    iqr: float


class QualityIssue(BaseModel):
    code: str = Field(description="Stable machine-readable identifier.")
    severity: Severity
    column: str | None = None
    message: str
    method: str = Field(description="How the indicator is computed and how to read it.")
    metrics: dict[str, float | int | str | None] = Field(default_factory=dict)


class QualityReport(BaseModel):
    dataset_id: str
    generated_at: datetime
    duplicate_rows: int | None
    total_missing_cells: int
    missing_percentage: float
    columns_with_missing: list[MissingColumnSummary]
    constant_columns: list[str]
    high_cardinality_columns: list[str]
    outlier_candidates: list[OutlierCandidate]
    issues: list[QualityIssue]


class HistogramBin(BaseModel):
    lower: float
    upper: float
    count: int


class DistributionResponse(BaseModel):
    dataset_id: str
    column: str
    kind: ColumnKind
    total_rows: int
    non_null_values: int
    missing_values: int
    histogram: list[HistogramBin] = Field(default_factory=list)
    categories: list[CategoryFrequency] = Field(default_factory=list)
    other_count: int | None = Field(
        default=None, description="Non-missing values outside the returned categories."
    )
    method: str | None = Field(default=None, description="How the distribution was computed.")


class CorrelationResponse(BaseModel):
    dataset_id: str
    columns: list[str]
    pearson: list[list[float | None]]
    spearman: list[list[float | None]]
    min_pair_observations: int
    truncated: bool = Field(
        description="True when the numeric-column cap was reached and some columns were omitted."
    )
    compute_backend: str = Field(
        default="cpu",
        description="Backend that actually computed the Pearson matrices ('cpu' or 'gpu').",
    )
    method_notes: str
