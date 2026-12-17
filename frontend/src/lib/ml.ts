import type {
  ErrorDistribution,
  MetricSpec,
  ModelOut,
  PreprocessingConfig,
  TaskType,
} from "@/lib/api/ml";

export type StatusTone = "neutral" | "info" | "success" | "warning" | "error";

export interface StatusMeta {
  label: string;
  tone: StatusTone;
}

export const STATUS_META: Record<string, StatusMeta> = {
  created: { label: "Ready to train", tone: "neutral" },
  queued: { label: "Queued", tone: "info" },
  running: { label: "Training", tone: "info" },
  completed: { label: "Completed", tone: "success" },
  completed_with_errors: { label: "Completed with errors", tone: "warning" },
  failed: { label: "Failed", tone: "error" },
  pending: { label: "Pending", tone: "neutral" },
  succeeded: { label: "Succeeded", tone: "success" },
};

export function statusMeta(status: string): StatusMeta {
  return STATUS_META[status] ?? { label: status, tone: "neutral" };
}

export function isActiveStatus(status: string | null | undefined): boolean {
  return status === "queued" || status === "running" || status === "pending";
}

export function isTerminalExperimentStatus(status: string | null | undefined): boolean {
  return (
    status === "completed" || status === "completed_with_errors" || status === "failed"
  );
}

export const TASK_META: Record<
  TaskType,
  { label: string; description: string; targetKind: string }
> = {
  classification: {
    label: "Classification",
    description: "Predict a discrete class label (binary or multiclass).",
    targetKind: "Categorical target",
  },
  regression: {
    label: "Regression",
    description: "Predict a continuous numeric value.",
    targetKind: "Numeric target",
  },
};

export const METRIC_FALLBACK_LABELS: Record<string, string> = {
  accuracy: "Accuracy",
  f1_macro: "F1 (macro)",
  f1_weighted: "F1 (weighted)",
  precision_macro: "Precision (macro)",
  precision_weighted: "Precision (weighted)",
  recall_macro: "Recall (macro)",
  recall_weighted: "Recall (weighted)",
  r2: "R²",
  mae: "MAE",
  rmse: "RMSE",
  mse: "MSE",
};

export const TASK_DEFAULT_METRIC: Record<TaskType, string> = {
  classification: "accuracy",
  regression: "r2",
};

export function metricLabel(key: string, specs?: MetricSpec[]): string {
  return specs?.find((metric) => metric.key === key)?.label ?? METRIC_FALLBACK_LABELS[key] ?? key;
}

export function formatMetricValue(key: string, value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  if (key === "accuracy") return value.toFixed(4);
  if (Math.abs(value) >= 1000) return value.toLocaleString("en-US", { maximumFractionDigits: 2 });
  return value.toFixed(4);
}

export function formatNumber(value: number | null | undefined, digits = 4): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  if (Number.isInteger(value)) return value.toLocaleString("en-US");
  return value.toLocaleString("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits: digits,
  });
}

export function formatSigned(value: number | null | undefined, digits = 4): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const formatted = Number(value.toFixed(digits)).toLocaleString("en-US", {
    maximumFractionDigits: digits,
  });
  return value > 0 ? `+${formatted}` : formatted;
}

export function formatDurationMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || !Number.isFinite(ms)) return "—";
  if (ms < 1) return "<1 ms";
  if (ms < 1000) return `${Math.round(ms).toLocaleString("en-US")} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

export function formatPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatRatio(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${Math.round(value * 100)}%`;
}

export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(date);
}

export function formatProbability(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${(value * 100).toFixed(1)}%`;
}

/** Top probabilities for compact display in the predictions table. */
export function topProbabilities(
  probabilities: Record<string, number> | null | undefined,
  limit = 2,
): [string, number][] {
  if (!probabilities) return [];
  return Object.entries(probabilities)
    .sort((a, b) => b[1] - a[1])
    .slice(0, limit);
}

export function dtypeCategory(
  dtype: string,
): "numeric" | "boolean" | "datetime" | "categorical" {
  if (/^(u?int|float|decimal)/i.test(dtype)) return "numeric";
  if (/^bool/i.test(dtype)) return "boolean";
  if (/^(date|datetime|time)/i.test(dtype)) return "datetime";
  return "categorical";
}

export function dtypeLabel(dtype: string): string {
  const category = dtypeCategory(dtype);
  if (category === "numeric") return "Numeric";
  if (category === "boolean") return "Boolean";
  if (category === "datetime") return "Date / time";
  return "Categorical";
}

export function numericalSummary(config: PreprocessingConfig["numerical"]): string {
  const missing =
    config.missing_strategy === "mean"
      ? "Mean imputation"
      : config.missing_strategy === "median"
        ? "Median imputation"
        : `Constant fill (${config.fill_value})`;
  const scaling =
    config.scaling === "standard"
      ? "Standard scaling"
      : config.scaling === "minmax"
        ? "Min–max scaling"
        : "No scaling";
  return `${missing} · ${scaling}`;
}

export function categoricalSummary(config: PreprocessingConfig["categorical"]): string {
  const missing =
    config.missing_strategy === "most_frequent"
      ? "Most-frequent imputation"
      : `Constant fill (“${config.fill_value}”)`;
  return `${missing} · One-hot encoding`;
}

export function modelParams(model: Pick<ModelOut, "config">): Record<string, unknown> {
  return model.config?.params ?? {};
}

export function formatParamValue(value: unknown): string {
  if (value === null || value === undefined) return "unlimited";
  if (typeof value === "boolean") return value ? "true" : "false";
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : String(value);
  return String(value);
}

/** Safely narrow the loosely typed error_distribution from the backend. */
export function asErrorDistribution(value: unknown): ErrorDistribution | null {
  if (!value || typeof value !== "object") return null;
  const candidate = value as Partial<ErrorDistribution> & Record<string, unknown>;
  if (
    candidate.kind === "class_errors" &&
    Array.isArray(candidate.labels) &&
    Array.isArray(candidate.counts) &&
    Array.isArray(candidate.misclassified)
  ) {
    return candidate as ErrorDistribution;
  }
  if (
    candidate.kind === "residual_histogram" &&
    Array.isArray(candidate.edges) &&
    Array.isArray(candidate.counts)
  ) {
    return candidate as ErrorDistribution;
  }
  return null;
}

export function modelLabel(model: Pick<ModelOut, "display_name" | "algorithm">): string {
  return model.display_name || model.algorithm;
}

export function pluralize(count: number, singular: string, plural?: string): string {
  return count === 1 ? singular : (plural ?? `${singular}s`);
}

/** Human-readable status label for experiment action buttons. */
export function runActionLabel(status: string): string | null {
  if (status === "created") return "Start training";
  if (status === "failed") return "Retry training";
  return null;
}

/**
 * Local metric descriptions used only while the catalog request is still in
 * flight (or if it failed). The backend catalog is the source of truth.
 */
export function fallbackMetricSpecs(taskType: TaskType): MetricSpec[] {
  if (taskType === "classification") {
    const entries: [string, string][] = [
      ["accuracy", "Share of held-out test rows classified correctly."],
      ["f1_macro", "Unweighted mean F1 across classes; treats every class equally."],
      ["f1_weighted", "Mean F1 weighted by each class's support in the test split."],
      ["precision_macro", "Unweighted mean precision across classes."],
      ["precision_weighted", "Mean precision weighted by class support."],
      ["recall_macro", "Unweighted mean recall across classes."],
      ["recall_weighted", "Mean recall weighted by class support."],
    ];
    return entries.map(([key, description]) => ({
      key,
      label: METRIC_FALLBACK_LABELS[key] ?? key,
      direction: "higher" as const,
      description,
    }));
  }
  const entries: [string, string, "lower" | "higher"][] = [
    ["r2", "Coefficient of determination; 1 is perfect, lower can be negative.", "higher"],
    ["mae", "Mean absolute error in target units.", "lower"],
    ["rmse", "Root mean squared error in target units.", "lower"],
    ["mse", "Mean squared error in squared target units.", "lower"],
  ];
  return entries.map(([key, description, direction]) => ({
    key,
    label: METRIC_FALLBACK_LABELS[key] ?? key,
    direction,
    description,
  }));
}
