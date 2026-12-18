import { apiGet, apiPost } from "./client";

/** Types and data access for the ML Laboratory (see backend/app/schemas/ml.py). */

export type TaskType = "classification" | "regression";

export type ExperimentStatusValue =
  | "created"
  | "queued"
  | "running"
  | "completed"
  | "completed_with_errors"
  | "failed";

export type ModelStatusValue = "pending" | "running" | "succeeded" | "failed";

export interface AlgorithmParamOption {
  value: string;
  label: string;
}

export type AlgorithmParamKind =
  | "integer"
  | "optional_integer"
  | "number"
  | "boolean"
  | "select";

export interface AlgorithmParamSpec {
  name: string;
  label: string;
  kind: AlgorithmParamKind;
  default: unknown;
  min: number | null;
  max: number | null;
  step: number | null;
  options: AlgorithmParamOption[] | null;
  description: string;
}

export interface AlgorithmSpec {
  algorithm: string;
  label: string;
  description: string;
  params: AlgorithmParamSpec[];
  defaults: Record<string, unknown>;
  /** True when a GPU backend exists for this algorithm (XGBoost today). */
  supports_gpu: boolean;
}

export interface MetricSpec {
  key: string;
  label: string;
  direction: "higher" | "lower";
  description: string;
}

export interface TaskSpec {
  task_type: TaskType;
  label: string;
  description: string;
  target_kind: "categorical" | "numeric";
  algorithms: AlgorithmSpec[];
  metrics: MetricSpec[];
}

export interface SplitConfig {
  test_size: number;
  random_seed: number;
  stratify: boolean;
}

export interface NumericalPreprocessing {
  missing_strategy: "mean" | "median" | "constant";
  fill_value: number;
  scaling: "standard" | "minmax" | "none";
}

export interface CategoricalPreprocessing {
  missing_strategy: "most_frequent" | "constant";
  fill_value: string;
  encoding: "onehot";
}

export interface PreprocessingConfig {
  numerical: NumericalPreprocessing;
  categorical: CategoricalPreprocessing;
}

export interface MLDefaults {
  split: SplitConfig;
  preprocessing: PreprocessingConfig;
}

export interface MLLimits {
  max_models_per_experiment: number;
  max_rows: number;
  min_rows: number;
  max_feature_columns: number;
  min_test_size: number;
  max_test_size: number;
  max_estimators: number;
  max_neighbors: number;
  max_training_seconds: number;
  predictions_default_page_size: number;
  predictions_max_page_size: number;
  predict_max_batch_size: number;
}

export interface MLCatalogResponse {
  tasks: TaskSpec[];
  defaults: MLDefaults;
  limits: MLLimits;
}

export interface AlgorithmSelection {
  algorithm: string;
  params: Record<string, unknown>;
}

export type MLComputeBackend = "auto" | "cpu" | "gpu";

export interface ExperimentConfigPayload {
  name: string;
  dataset_id: string;
  task_type: TaskType;
  target_column: string;
  feature_columns: string[];
  split: SplitConfig;
  preprocessing: PreprocessingConfig;
  algorithms: AlgorithmSelection[];
  /** "auto" follows the global compute preference; cpu/gpu override it. */
  compute_backend: MLComputeBackend;
}

export interface ComputePlan {
  requested: string;
  effective: "cpu" | "gpu";
  fallback: boolean;
  reason: string;
  gpu_algorithms: string[];
}

export interface TargetInfo {
  column: string;
  dtype: string;
  kind: "numeric" | "categorical";
  n_unique: number;
  class_counts: Record<string, number> | null;
}

export interface FeatureInfo {
  column: string;
  dtype: string;
  kind: "numeric" | "categorical";
  missing_count: number;
}

export interface SplitSummary {
  total_rows: number;
  usable_rows: number;
  excluded_rows: number;
  train_rows: number;
  test_rows: number;
  test_fraction: number;
  random_seed: number;
  stratify_requested: boolean;
  strategy: "stratified" | "random";
}

export interface ValidationResponse {
  valid: boolean;
  errors: string[];
  warnings: string[];
  task_type: TaskType | null;
  target: TargetInfo | null;
  features: FeatureInfo[];
  split: SplitSummary | null;
  available_classes: number | null;
  compute: ComputePlan | null;
}

export interface AlgorithmConfig {
  algorithm: string;
  display_name: string;
  params: Record<string, unknown>;
}

export interface ModelOut {
  model_id: string;
  experiment_id: string;
  algorithm: string;
  display_name: string;
  status: ModelStatusValue;
  position: number;
  config: {
    algorithm?: string;
    display_name?: string;
    params?: Record<string, unknown>;
  };
  duration_ms: number | null;
  train_rows: number | null;
  test_rows: number | null;
  metrics: Record<string, number | null> | null;
  classification_report: Record<string, unknown> | null;
  confusion_matrix: { labels: string[]; matrix: number[][] } | null;
  classes: string[] | null;
  error_distribution: Record<string, unknown> | null;
  error: string | null;
  artifact_filename: string | null;
  created_at: string | null;
  completed_at: string | null;
  /** Backend that actually fitted the model ("cpu" | "gpu"), once trained. */
  compute_backend: string | null;
}

export interface ExperimentSummary {
  id: string;
  name: string;
  dataset_id: string;
  task_type: TaskType;
  target_column: string;
  status: ExperimentStatusValue;
  error: string | null;
  created_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  model_count: number;
  succeeded_models: number;
  failed_models: number;
  /** Requested compute preference ("auto" | "cpu" | "gpu"). */
  compute_backend: string;
}

export interface ExperimentDetail extends ExperimentSummary {
  feature_columns: string[];
  split: SplitConfig;
  preprocessing: PreprocessingConfig;
  split_summary: SplitSummary | null;
  algorithms: AlgorithmConfig[];
  models: ModelOut[];
}

export interface ModelStatusOut {
  model_id: string;
  algorithm: string;
  display_name: string;
  status: ModelStatusValue;
  duration_ms: number | null;
  error: string | null;
  compute_backend: string | null;
}

export interface ExperimentStatus {
  experiment_id: string;
  status: ExperimentStatusValue;
  error: string | null;
  created_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  total_models: number;
  completed_models: number;
  succeeded_models: number;
  failed_models: number;
  pending_models: number;
  running_models: number;
  progress_fraction: number;
  models: ModelStatusOut[];
}

export interface ComparisonRow {
  rank: number | null;
  model_id: string;
  display_name: string;
  algorithm: string;
  status: ModelStatusValue;
  value: number | null;
  metrics: Record<string, number | null>;
  duration_ms: number | null;
  train_rows: number | null;
  test_rows: number | null;
  error: string | null;
  compute_backend: string | null;
}

export interface ExperimentResults {
  experiment_id: string;
  name: string;
  task_type: TaskType;
  status: ExperimentStatusValue;
  split: SplitSummary | null;
  primary_metric: string;
  metric_direction: "higher" | "lower";
  best_model_id: string | null;
  best_model_note: string;
  comparison: ComparisonRow[];
}

export interface PredictionRow {
  index: number;
  actual: string | number;
  predicted: string | number;
  correct: boolean | null;
  probabilities: Record<string, number> | null;
  residual: number | null;
  abs_error: number | null;
}

export interface ClassErrorDistribution {
  kind: "class_errors";
  labels: string[];
  counts: number[];
  misclassified: number[];
}

export interface ResidualHistogram {
  kind: "residual_histogram";
  edges: number[];
  counts: number[];
  mean_residual: number | null;
}

export type ErrorDistribution = ClassErrorDistribution | ResidualHistogram;

export type PredictionStats =
  | {
      total: number;
      correct: number;
      incorrect: number;
      accuracy: number | null;
    }
  | {
      total: number;
      mean_absolute_error: number | null;
      max_absolute_error: number | null;
      mean_residual: number | null;
    };

export interface PredictionPage {
  experiment_id: string;
  model_id: string;
  display_name: string;
  task_type: TaskType;
  target_column: string;
  classes: string[] | null;
  total: number;
  filtered_total: number;
  page: number;
  page_size: number;
  total_pages: number;
  only_incorrect: boolean;
  stats: PredictionStats;
  error_distribution: ErrorDistribution | null;
  rows: PredictionRow[];
}

export interface ModelDetail extends ModelOut {
  task_type: TaskType;
  target_column: string;
  feature_columns: string[];
  numeric_columns: string[];
  categorical_columns: string[];
  artifact_available: boolean;
}

export interface PredictionResult {
  predicted_class: string | null;
  predicted_value: number | null;
  probabilities: Record<string, number> | null;
}

export interface PredictResponse {
  experiment_id: string;
  model_id: string;
  task_type: TaskType;
  predictions: PredictionResult[];
}

// -------------------------------------------------------------------- catalog
export function fetchMlCatalog(signal?: AbortSignal): Promise<MLCatalogResponse> {
  return apiGet<MLCatalogResponse>("/api/v1/ml/catalog", signal);
}

export function validateMlExperiment(
  payload: ExperimentConfigPayload,
  signal?: AbortSignal,
): Promise<ValidationResponse> {
  return apiPost<ValidationResponse>("/api/v1/ml/validate", payload, signal);
}

// ---------------------------------------------------------------- experiments
export function fetchMlExperiments(signal?: AbortSignal): Promise<ExperimentSummary[]> {
  return apiGet<ExperimentSummary[]>("/api/v1/ml/experiments", signal);
}

export function createMlExperiment(
  payload: ExperimentConfigPayload,
  signal?: AbortSignal,
): Promise<ExperimentDetail> {
  return apiPost<ExperimentDetail>("/api/v1/ml/experiments", payload, signal);
}

export function fetchMlExperiment(id: string, signal?: AbortSignal): Promise<ExperimentDetail> {
  return apiGet<ExperimentDetail>(
    `/api/v1/ml/experiments/${encodeURIComponent(id)}`,
    signal,
  );
}

export function runMlExperiment(id: string, signal?: AbortSignal): Promise<ExperimentDetail> {
  return apiPost<ExperimentDetail>(
    `/api/v1/ml/experiments/${encodeURIComponent(id)}/run`,
    {},
    signal,
  );
}

export function fetchMlExperimentStatus(
  id: string,
  signal?: AbortSignal,
): Promise<ExperimentStatus> {
  return apiGet<ExperimentStatus>(
    `/api/v1/ml/experiments/${encodeURIComponent(id)}/status`,
    signal,
  );
}

export function fetchMlExperimentResults(
  id: string,
  primaryMetric?: string,
  signal?: AbortSignal,
): Promise<ExperimentResults> {
  const params = new URLSearchParams();
  if (primaryMetric) params.set("primary_metric", primaryMetric);
  const query = params.toString();
  return apiGet<ExperimentResults>(
    `/api/v1/ml/experiments/${encodeURIComponent(id)}/results${query ? `?${query}` : ""}`,
    signal,
  );
}

export interface PredictionsQuery {
  modelId: string;
  page?: number;
  pageSize?: number;
  onlyIncorrect?: boolean;
}

export function fetchMlPredictions(
  experimentId: string,
  query: PredictionsQuery,
  signal?: AbortSignal,
): Promise<PredictionPage> {
  const params = new URLSearchParams({ model_id: query.modelId });
  if (query.page !== undefined) params.set("page", String(query.page));
  if (query.pageSize !== undefined) params.set("page_size", String(query.pageSize));
  if (query.onlyIncorrect) params.set("only_incorrect", "true");
  return apiGet<PredictionPage>(
    `/api/v1/ml/experiments/${encodeURIComponent(experimentId)}/predictions?${params.toString()}`,
    signal,
  );
}

export function fetchMlModelDetail(
  experimentId: string,
  modelId: string,
  signal?: AbortSignal,
): Promise<ModelDetail> {
  return apiGet<ModelDetail>(
    `/api/v1/ml/experiments/${encodeURIComponent(experimentId)}/models/${encodeURIComponent(modelId)}`,
    signal,
  );
}

export function predictWithMlModel(
  experimentId: string,
  modelId: string,
  rows: Record<string, unknown>[],
  signal?: AbortSignal,
): Promise<PredictResponse> {
  return apiPost<PredictResponse>(
    `/api/v1/ml/experiments/${encodeURIComponent(experimentId)}/models/${encodeURIComponent(modelId)}/predict`,
    { rows },
    signal,
  );
}
