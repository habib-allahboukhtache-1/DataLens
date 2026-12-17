import { apiGet, apiPost } from "./client";
import type { ColumnInfo, DatasetDetail } from "./types";

/** Types mirroring backend/app/engines/cleaning/schemas.py and app/schemas/cleaning.py. */

export type OperationCategory =
  | "Missing values"
  | "Duplicates"
  | "Data types"
  | "Columns"
  | "Text"
  | "Numerical";

export interface OperationFieldOption {
  value: string;
  label: string;
}

export interface OperationFieldSpec {
  name: string;
  label: string;
  kind: "select" | "text" | "number";
  required: boolean;
  options: OperationFieldOption[];
  placeholder: string | null;
  default: string | number | null;
  help: string | null;
}

export interface OperationSpec {
  type: string;
  category: OperationCategory;
  label: string;
  description: string;
  columns_mode: "required" | "optional" | "single" | "none";
  fields: OperationFieldSpec[];
  notes: string | null;
}

export interface CleaningOperation {
  id: string;
  type: string;
  columns: string[];
  config: Record<string, unknown>;
}

export interface ColumnSnapshot {
  name: string;
  dtype: string;
}

export type OperationStatus = "valid" | "invalid" | "skipped";

export interface OperationValidationResult {
  operation_id: string;
  operation_type: string;
  status: OperationStatus;
  errors: string[];
  warnings: string[];
  summary: string;
  impact: string | null;
  estimated_affected: number | null;
  columns: string[];
  columns_before: ColumnSnapshot[];
  resolved: Record<string, unknown>;
}

export interface OperationResult {
  operation_id: string;
  operation_type: string;
  status: "succeeded";
  summary: string;
  affected_rows: number;
  affected_values: number;
  affected_columns: number;
  details: Record<string, unknown>;
}

export interface PipelineValidationResponse {
  dataset_id: string;
  valid: boolean;
  operations: OperationValidationResult[];
  errors: string[];
  warnings: string[];
  source_columns: ColumnSnapshot[];
  result_columns: ColumnSnapshot[] | null;
  checked_at: string;
}

export interface TableSummary {
  rows: number;
  columns: number;
  missing_cells: number;
  columns_with_missing: number;
  duplicate_rows: number;
  column_schema: ColumnSnapshot[];
}

export interface RowPreview {
  rows: Record<string, unknown>[];
  returned: number;
  total_rows: number;
  truncated: boolean;
}

export interface RenamedColumn {
  from_name: string;
  to_name: string;
}

export interface DtypeChange {
  column: string;
  before: string;
  after: string;
}

export interface PreviewChanges {
  row_delta: number;
  column_delta: number;
  missing_cells_delta: number;
  duplicate_rows_delta: number;
  added_columns: string[];
  removed_columns: string[];
  renamed_columns: RenamedColumn[];
  dtype_changes: DtypeChange[];
}

export interface PreviewResponse {
  dataset_id: string;
  valid: boolean;
  operations: OperationValidationResult[];
  execution: OperationResult[];
  errors: string[];
  warnings: string[];
  before: TableSummary;
  after: TableSummary | null;
  changes: PreviewChanges | null;
  original_preview: RowPreview;
  transformed_preview: RowPreview | null;
  aggregate_scope: "full_dataset";
  preview_limit: number;
  notes: string[];
}

export interface CleaningPipeline {
  id: string;
  source_dataset_id: string;
  operations: CleaningOperation[];
  status: "succeeded" | "failed";
  created_at: string | null;
  executed_at: string | null;
  result_dataset_id: string | null;
  error: string | null;
}

export interface ApplyResponse {
  pipeline: CleaningPipeline;
  dataset: DatasetDetail;
}

export function fetchCleaningOperations(signal?: AbortSignal): Promise<OperationSpec[]> {
  return apiGet<OperationSpec[]>("/api/v1/cleaning/operations", signal);
}

export function validateCleaningPipeline(
  datasetId: string,
  operations: CleaningOperation[],
  signal?: AbortSignal,
): Promise<PipelineValidationResponse> {
  return apiPost<PipelineValidationResponse>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/cleaning/validate`,
    { operations },
    signal,
  );
}

export function previewCleaningPipeline(
  datasetId: string,
  operations: CleaningOperation[],
  previewLimit: number,
  signal?: AbortSignal,
): Promise<PreviewResponse> {
  const params = new URLSearchParams({ preview_limit: String(previewLimit) });
  return apiPost<PreviewResponse>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/cleaning/preview?${params.toString()}`,
    { operations },
    signal,
  );
}

export function applyCleaningPipeline(
  datasetId: string,
  operations: CleaningOperation[],
  signal?: AbortSignal,
): Promise<ApplyResponse> {
  return apiPost<ApplyResponse>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/cleaning/apply`,
    { operations },
    signal,
  );
}

export function fetchDatasetPipelines(
  datasetId: string,
  signal?: AbortSignal,
): Promise<CleaningPipeline[]> {
  return apiGet<CleaningPipeline[]>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/cleaning/pipelines`,
    signal,
  );
}

export function fetchCleaningPipeline(
  pipelineId: string,
  signal?: AbortSignal,
): Promise<CleaningPipeline> {
  return apiGet<CleaningPipeline>(
    `/api/v1/cleaning/pipelines/${encodeURIComponent(pipelineId)}`,
    signal,
  );
}

/** Column snapshots (for preview tables) from a list of columns or schema snapshots. */
export function toColumnInfo(columns: (ColumnInfo | ColumnSnapshot)[]): ColumnInfo[] {
  return columns.map((column) => ({ name: column.name, dtype: column.dtype }));
}
