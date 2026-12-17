/**
 * Profiling API types and fetchers.
 * Types mirror the backend Pydantic schemas (backend/app/engines/profiling/schemas.py).
 */

import { apiGet } from "./client";

export type ColumnKind = "numeric" | "categorical" | "boolean" | "datetime" | "unsupported";

export interface CategoryFrequency {
  value: string;
  count: number;
  percentage: number;
}

export interface NumericStatistics {
  mean: number | null;
  median: number | null;
  std: number | null;
  variance: number | null;
  min: number | null;
  max: number | null;
  q1: number | null;
  q3: number | null;
  iqr: number | null;
  skewness: number | null;
  zero_count: number;
  negative_count: number;
}

export interface BooleanStatistics {
  true_count: number;
  false_count: number;
  missing_count: number;
}

export interface DatetimeStatistics {
  min: string | null;
  max: string | null;
  range_days: number | null;
  missing_count: number;
}

export interface ColumnProfile {
  name: string;
  dtype: string;
  kind: ColumnKind;
  total_values: number;
  missing_values: number;
  missing_percentage: number;
  unique_values: number;
  unique_percentage: number;
  numeric_stats: NumericStatistics | null;
  boolean_stats: BooleanStatistics | null;
  datetime_stats: DatetimeStatistics | null;
  top_categories: CategoryFrequency[];
}

export interface DatasetOverview {
  rows: number;
  columns: number;
  memory_estimate_bytes: number;
  file_size_bytes: number;
  numeric_columns: number;
  categorical_columns: number;
  datetime_columns: number;
  boolean_columns: number;
  columns_with_missing: number;
  total_missing_cells: number;
  duplicate_rows: number | null;
  type_distribution: Record<string, number>;
}

export interface ProfileResponse {
  dataset_id: string;
  generated_at: string;
  overview: DatasetOverview;
  columns: ColumnProfile[];
}

export interface MissingColumnSummary {
  column: string;
  missing_values: number;
  missing_percentage: number;
}

export interface OutlierCandidate {
  column: string;
  outlier_count: number;
  outlier_percentage: number;
  lower_fence: number;
  upper_fence: number;
  iqr: number;
}

export interface QualityIssue {
  code: string;
  severity: "info" | "warning";
  column: string | null;
  message: string;
  method: string;
  metrics: Record<string, number | string | null>;
}

export interface QualityReport {
  dataset_id: string;
  generated_at: string;
  duplicate_rows: number | null;
  total_missing_cells: number;
  missing_percentage: number;
  columns_with_missing: MissingColumnSummary[];
  constant_columns: string[];
  high_cardinality_columns: string[];
  outlier_candidates: OutlierCandidate[];
  issues: QualityIssue[];
}

export interface HistogramBin {
  lower: number;
  upper: number;
  count: number;
}

export interface DistributionResponse {
  dataset_id: string;
  column: string;
  kind: ColumnKind;
  total_rows: number;
  non_null_values: number;
  missing_values: number;
  histogram: HistogramBin[];
  categories: CategoryFrequency[];
  other_count: number | null;
  method: string | null;
}

export interface CorrelationResponse {
  dataset_id: string;
  columns: string[];
  pearson: (number | null)[][];
  spearman: (number | null)[][];
  min_pair_observations: number;
  truncated: boolean;
  method_notes: string;
}

function datasetPath(id: string): string {
  return `/api/v1/datasets/${encodeURIComponent(id)}`;
}

export function fetchProfile(id: string, signal?: AbortSignal): Promise<ProfileResponse> {
  return apiGet<ProfileResponse>(`${datasetPath(id)}/profile`, signal);
}

export function fetchQuality(id: string, signal?: AbortSignal): Promise<QualityReport> {
  return apiGet<QualityReport>(`${datasetPath(id)}/quality`, signal);
}

export function fetchDistribution(
  id: string,
  column: string,
  bins: number,
  topN: number,
  signal?: AbortSignal,
): Promise<DistributionResponse> {
  const params = new URLSearchParams({ bins: String(bins), top_n: String(topN) });
  return apiGet<DistributionResponse>(
    `${datasetPath(id)}/columns/${encodeURIComponent(column)}/distribution?${params.toString()}`,
    signal,
  );
}

export function fetchCorrelations(id: string, signal?: AbortSignal): Promise<CorrelationResponse> {
  return apiGet<CorrelationResponse>(`${datasetPath(id)}/correlations`, signal);
}
