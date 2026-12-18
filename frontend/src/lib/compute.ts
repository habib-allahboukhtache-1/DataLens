import type {
  BenchmarkTrial,
  BenchmarkWorkloadResult,
  ComputeBackendName,
  EffectiveBackendName,
} from "@/lib/api/compute";

/** UI helpers for compute capabilities and benchmark formatting. */

export const BACKEND_LABELS: Record<ComputeBackendName, string> = {
  auto: "Automatic",
  cpu: "CPU only",
  gpu: "GPU (CUDA)",
};

export const BACKEND_SHORT_LABELS: Record<EffectiveBackendName, string> = {
  cpu: "CPU",
  gpu: "GPU",
};

export const WORKLOAD_LABELS: Record<string, string> = {
  correlation: "Pearson correlation",
  ml_gradient_boosting: "ML gradient boosting",
};

export function workloadLabel(workload: string): string {
  return WORKLOAD_LABELS[workload] ?? workload;
}

export function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes)) return "—";
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KiB", "MiB", "GiB", "TiB"];
  let value = bytes / 1024;
  let unit = units[0];
  for (let index = 1; index < units.length && value >= 1024; index += 1) {
    value /= 1024;
    unit = units[index];
  }
  return `${value >= 10 ? value.toFixed(1) : value.toFixed(2)} ${unit}`;
}

export function formatMilliseconds(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  if (value < 1) return "<1 ms";
  if (value < 1000) return `${value.toFixed(1)} ms`;
  return `${(value / 1000).toFixed(2)} s`;
}

export function formatSpeedup(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${value.toFixed(2)}×`;
}

export function trialSummary(trial: BenchmarkTrial): string {
  const parts = [`total ${formatMilliseconds(trial.total_ms)}`];
  parts.push(`exec ${formatMilliseconds(trial.execution_ms)}`);
  if (trial.transfer_ms !== null && trial.transfer_ms > 0) {
    parts.push(`transfer ${formatMilliseconds(trial.transfer_ms)}`);
  }
  return parts.join(" · ");
}

/** Trials grouped per backend, in supported order. */
export function trialsByBackend(
  workload: BenchmarkWorkloadResult,
): Record<EffectiveBackendName, BenchmarkTrial[]> {
  const grouped: Record<EffectiveBackendName, BenchmarkTrial[]> = { cpu: [], gpu: [] };
  for (const trial of workload.trials) {
    grouped[trial.backend].push(trial);
  }
  return grouped;
}

export function suiteDurationLabel(seconds: number): string {
  if (seconds < 60) return `~${Math.round(seconds)} s`;
  return `~${Math.round(seconds / 60)} min`;
}
