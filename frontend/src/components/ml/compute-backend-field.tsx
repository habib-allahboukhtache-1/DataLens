"use client";

import { AlertTriangle, Cpu, Info, Zap } from "lucide-react";

import type { ComputeCapabilities, ComputeBackendName } from "@/lib/api/compute";
import type { MLComputeBackend } from "@/lib/api/ml";
import { BACKEND_LABELS } from "@/lib/compute";
import { cn } from "@/lib/utils";

/**
 * Compute backend selector for ML experiments. GPU is only offered when the
 * detected capabilities include a GPU workload; otherwise it is disabled with
 * an explanation instead of pretending to be available.
 */
export function ComputeBackendField({
  value,
  onChange,
  capabilities,
  capabilitiesLoading,
  gpuCapableAlgorithms,
}: {
  value: MLComputeBackend;
  onChange: (value: MLComputeBackend) => void;
  capabilities: ComputeCapabilities | undefined;
  capabilitiesLoading: boolean;
  gpuCapableAlgorithms: string[];
}) {
  const gpuAvailable = Boolean(capabilities?.gpu.available && capabilities?.gpu_workloads?.length);
  const gpuAlgorithmSupported = gpuCapableAlgorithms.length > 0;
  const options: ComputeBackendName[] = ["auto", "cpu", "gpu"];

  const hint = (() => {
    if (capabilitiesLoading) return "Detecting compute devices…";
    if (!capabilities) return "Compute detection is unavailable; everything runs on CPU.";
    if (!gpuAvailable) {
      return capabilities.gpu.available
        ? "An NVIDIA GPU is present but no GPU backend is installed for this workload; models run on CPU."
        : "No NVIDIA GPU detected; models run on CPU.";
    }
    if (value === "gpu" && !gpuAlgorithmSupported) {
      return "GPU requested, but none of the selected algorithms has a GPU implementation; models will run on CPU.";
    }
    if (value === "gpu") return "GPU requested; XGBoost models will train on the GPU.";
    if (value === "auto") {
      return "Automatic: uses the GPU only for supported algorithms on large enough datasets.";
    }
    return "CPU only: every model runs on the CPU.";
  })();

  return (
    <fieldset className="rounded-lg border border-border bg-surface p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <legend className="text-sm font-semibold tracking-tight">Compute backend</legend>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Overrides the global compute preference for this experiment only.
          </p>
        </div>
        {capabilities?.gpu.available ? (
          <span className="inline-flex items-center gap-1 rounded-full border border-success/20 bg-success/10 px-2 py-0.5 text-[11px] font-medium text-success">
            <Zap className="size-3" aria-hidden />
            {capabilities.gpu.name}
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 rounded-full border border-border bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
            <Cpu className="size-3" aria-hidden />
            CPU only
          </span>
        )}
      </div>

      <div
        role="radiogroup"
        aria-label="Compute backend"
        className="mt-3 grid gap-2 sm:grid-cols-3"
      >
        {options.map((option) => {
          const disabled = option === "gpu" && !gpuAvailable;
          const selected = value === option;
          return (
            <button
              key={option}
              type="button"
              role="radio"
              aria-checked={selected}
              disabled={disabled}
              onClick={() => onChange(option)}
              className={cn(
                "rounded-md border px-3 py-2 text-left text-sm transition-colors",
                selected
                  ? "border-primary bg-accent-soft font-medium text-foreground shadow-card"
                  : "border-border bg-surface text-muted-foreground hover:bg-muted/50 hover:text-foreground",
                disabled && "cursor-not-allowed opacity-50 hover:bg-surface hover:text-muted-foreground",
              )}
            >
              {BACKEND_LABELS[option]}
              {option === "gpu" && !gpuAvailable ? (
                <span className="mt-0.5 block text-[10px] font-normal">Unavailable here</span>
              ) : null}
            </button>
          );
        })}
      </div>

      <p
        className={cn(
          "mt-2.5 flex items-start gap-1.5 text-xs leading-relaxed",
          value === "gpu" && !gpuAlgorithmSupported && gpuAvailable
            ? "text-warning"
            : "text-muted-foreground",
        )}
      >
        {value === "gpu" && (!gpuAvailable || !gpuAlgorithmSupported) ? (
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
        ) : (
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
        )}
        {hint}
      </p>
    </fieldset>
  );
}
