import { apiGet, apiPost, apiPut } from "./client";

/** Types and data access for compute capabilities, settings and benchmarks. */

export type ComputeBackendName = "auto" | "cpu" | "gpu";
export type EffectiveBackendName = "cpu" | "gpu";

export interface CpuInfo {
  name: string;
  physical_cores: number | null;
  logical_cores: number | null;
  architecture: string;
  platform: string;
  total_memory_bytes: number | null;
}

export interface GpuInfo {
  available: boolean;
  name: string | null;
  memory_total_bytes: number | null;
  memory_free_bytes: number | null;
  driver_version: string | null;
  cuda_driver_version: string | null;
  detail: string | null;
}

export interface AccelerationBackend {
  name: string;
  available: boolean;
  version: string | null;
  detail: string;
  workloads: string[];
}

export interface ComputeCapabilities {
  cpu: CpuInfo;
  gpu: GpuInfo;
  backends: AccelerationBackend[];
  gpu_workloads: string[];
  cpu_workloads: string[];
  recommended_backend: EffectiveBackendName;
  notes: string[];
  detected_at: string | null;
}

export interface ComputeSettings {
  compute_backend: ComputeBackendName;
  fallback_to_cpu: boolean;
  effective_backend: EffectiveBackendName;
  source: "database" | "environment";
  updated_at: string | null;
  gpu_available: boolean;
  resolution_reason: string;
}

export interface ComputeSettingsUpdate {
  compute_backend?: ComputeBackendName;
  fallback_to_cpu?: boolean;
}

export interface BenchmarkSuiteInfo {
  id: string;
  label: string;
  description: string;
  workloads: string[];
  estimate_seconds: number;
}

export interface BenchmarkTrial {
  backend: EffectiveBackendName;
  execution_ms: number;
  transfer_ms: number | null;
  total_ms: number;
  peak_memory_bytes: number | null;
  gpu_memory_bytes: number | null;
}

export interface BenchmarkWorkloadResult {
  workload: string;
  label: string;
  supported_backends: EffectiveBackendName[];
  rows: number;
  columns: number;
  trials: BenchmarkTrial[];
  median_ms: Record<string, number | null>;
  iqr_ms: Record<string, number | null>;
  speedup_gpu_vs_cpu: number | null;
  note: string | null;
  skipped_reason: string | null;
}

export interface BenchmarkSuiteResult {
  suite: string;
  label: string;
  description: string;
  trials: number;
  workloads: BenchmarkWorkloadResult[];
  hardware: Record<string, unknown>;
  capabilities: ComputeCapabilities | null;
  notes: string[];
  duration_ms: number;
}

export interface BenchmarkRunSummary {
  id: string;
  suite: string;
  label: string;
  status: string;
  created_at: string | null;
  duration_ms: number | null;
  hardware_summary: string | null;
  workload_count: number;
  gpu_used: boolean;
}

export interface BenchmarkRunDetail extends BenchmarkRunSummary {
  result: BenchmarkSuiteResult | null;
  error: string | null;
}

export interface BenchmarkRunRequest {
  suite: string;
  trials?: number;
  sizes?: number[];
}

export function fetchComputeCapabilities(
  refresh = false,
  signal?: AbortSignal,
): Promise<ComputeCapabilities> {
  return apiGet<ComputeCapabilities>(
    `/api/v1/compute/capabilities${refresh ? "?refresh=true" : ""}`,
    signal,
  );
}

export function fetchComputeSettings(signal?: AbortSignal): Promise<ComputeSettings> {
  return apiGet<ComputeSettings>("/api/v1/compute/settings", signal);
}

export function updateComputeSettings(
  payload: ComputeSettingsUpdate,
  signal?: AbortSignal,
): Promise<ComputeSettings> {
  return apiPut<ComputeSettings>("/api/v1/compute/settings", payload, signal);
}

export function fetchBenchmarkSuites(signal?: AbortSignal): Promise<BenchmarkSuiteInfo[]> {
  return apiGet<BenchmarkSuiteInfo[]>("/api/v1/compute/benchmark-suites", signal);
}

export function fetchBenchmarks(signal?: AbortSignal): Promise<BenchmarkRunSummary[]> {
  return apiGet<BenchmarkRunSummary[]>("/api/v1/compute/benchmarks", signal);
}

export function fetchBenchmark(
  id: string,
  signal?: AbortSignal,
): Promise<BenchmarkRunDetail> {
  return apiGet<BenchmarkRunDetail>(
    `/api/v1/compute/benchmarks/${encodeURIComponent(id)}`,
    signal,
  );
}

export function runBenchmark(
  payload: BenchmarkRunRequest,
  signal?: AbortSignal,
): Promise<BenchmarkRunDetail> {
  return apiPost<BenchmarkRunDetail>("/api/v1/compute/benchmarks/run", payload, signal);
}
