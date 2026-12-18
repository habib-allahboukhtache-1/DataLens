"use client";

import { AlertTriangle, CheckCircle2, Info, Loader2, RefreshCw, ShieldCheck } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { AssistantProviderSettings } from "@/components/assistant/provider-settings";
import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState } from "@/components/feedback/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ComputeBackendName } from "@/lib/api/compute";
import {
  useComputeCapabilities,
  useComputeSettings,
  useUpdateComputeSettings,
} from "@/lib/hooks/use-compute";
import { BACKEND_LABELS, workloadLabel } from "@/lib/compute";
import { cn } from "@/lib/utils";

import { DeviceCards } from "./device-cards";

const BACKEND_OPTIONS: ComputeBackendName[] = ["auto", "cpu", "gpu"];

const BACKEND_DESCRIPTIONS: Record<ComputeBackendName, string> = {
  auto: "Use the GPU only for supported workloads on large enough datasets; CPU otherwise.",
  cpu: "Force every operation onto the CPU, even when a GPU backend exists.",
  gpu: "Prefer the GPU for supported workloads. Falls back to CPU when allowed.",
};

export function ComputeSettingsPage() {
  const capabilitiesQuery = useComputeCapabilities();
  const settingsQuery = useComputeSettings();
  const updateMutation = useUpdateComputeSettings();
  const [draftBackend, setDraftBackend] = React.useState<ComputeBackendName | null>(null);
  const [draftFallback, setDraftFallback] = React.useState<boolean | null>(null);
  const [saved, setSaved] = React.useState(false);
  const [saveError, setSaveError] = React.useState<string | null>(null);

  const settings = settingsQuery.data;
  const capabilities = capabilitiesQuery.data;
  const backend = draftBackend ?? settings?.compute_backend ?? "auto";
  const fallback = draftFallback ?? settings?.fallback_to_cpu ?? true;
  const gpuAvailable = Boolean(capabilities?.gpu.available && capabilities?.gpu_workloads?.length);
  const dirty =
    settings !== undefined &&
    (backend !== settings.compute_backend || fallback !== settings.fallback_to_cpu);

  const save = async () => {
    setSaved(false);
    setSaveError(null);
    try {
      await updateMutation.mutateAsync({ compute_backend: backend, fallback_to_cpu: fallback });
      setSaved(true);
      setDraftBackend(null);
      setDraftFallback(null);
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : "The settings could not be saved.");
    }
  };

  const refresh = async () => {
    await capabilitiesQuery.refetch();
  };

  const loading = capabilitiesQuery.isPending || settingsQuery.isPending;
  const error =
    capabilitiesQuery.isError || settingsQuery.isError
      ? capabilitiesQuery.error instanceof Error
        ? capabilitiesQuery.error.message
        : settingsQuery.error instanceof Error
          ? settingsQuery.error.message
          : "Compute information could not be loaded."
      : null;

  return (
    <>
      <PageHeader
        title="Settings"
        description="Compute devices available to DataWorkbench, installed acceleration backends and the backend used for new work."
        actions={
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void refresh()}
            disabled={capabilitiesQuery.isFetching}
          >
            {capabilitiesQuery.isFetching ? (
              <Loader2 className="animate-spin" aria-hidden />
            ) : (
              <RefreshCw aria-hidden />
            )}
            Re-detect hardware
          </Button>
        }
      />

      {error ? (
        <ErrorState
          title="Could not load compute information"
          message={error}
          onRetry={() => {
            void capabilitiesQuery.refetch();
            void settingsQuery.refetch();
          }}
        />
      ) : (
        <div className="space-y-6">
          <section aria-labelledby="devices-heading">
            <h2 id="devices-heading" className="mb-3 text-base font-semibold tracking-tight">
              Available compute
            </h2>
            <DeviceCards
              capabilities={capabilities}
              settings={settings}
              loading={loading}
              error={null}
            />
            {capabilities?.notes?.length ? (
              <ul className="mt-3 space-y-1.5">
                {capabilities.notes.map((note) => (
                  <li
                    key={note}
                    className="flex items-start gap-1.5 text-xs leading-relaxed text-muted-foreground"
                  >
                    <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                    {note}
                  </li>
                ))}
              </ul>
            ) : null}
          </section>

          <div className="grid gap-4 lg:grid-cols-5">
            <section
              aria-labelledby="backend-heading"
              className="rounded-lg border border-border bg-surface p-4 shadow-card lg:col-span-3"
            >
              <h2 id="backend-heading" className="text-base font-semibold tracking-tight">
                Execution backend
              </h2>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Applies to new operations and experiments. Already-recorded runs keep the
                backend they actually used.
              </p>

              {settingsQuery.isPending ? (
                <Skeleton className="mt-4 h-40 w-full" />
              ) : (
                <>
                  <div
                    role="radiogroup"
                    aria-label="Compute backend"
                    className="mt-4 space-y-2"
                  >
                    {BACKEND_OPTIONS.map((option) => {
                      const disabled = option === "gpu" && !gpuAvailable;
                      const selected = backend === option;
                      return (
                        <label
                          key={option}
                          className={cn(
                            "flex cursor-pointer items-start gap-3 rounded-md border px-3.5 py-3 transition-colors",
                            selected
                              ? "border-primary bg-accent-soft shadow-card"
                              : "border-border bg-surface hover:bg-muted/40",
                            disabled && "cursor-not-allowed opacity-55 hover:bg-surface",
                          )}
                        >
                          <input
                            type="radio"
                            name="compute-backend"
                            value={option}
                            checked={selected}
                            disabled={disabled}
                            onChange={() => {
                              setDraftBackend(option);
                              setSaved(false);
                            }}
                            className="mt-0.5 size-4 accent-[var(--color-primary)]"
                          />
                          <span className="min-w-0">
                            <span className="flex flex-wrap items-center gap-2 text-sm font-medium text-foreground">
                              {BACKEND_LABELS[option]}
                              {option === "gpu" && !gpuAvailable ? (
                                <span className="rounded-sm bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                                  unavailable
                                </span>
                              ) : null}
                            </span>
                            <span className="mt-0.5 block text-xs leading-relaxed text-muted-foreground">
                              {BACKEND_DESCRIPTIONS[option]}
                            </span>
                          </span>
                        </label>
                      );
                    })}
                  </div>

                  <label className="mt-4 flex items-start gap-2.5 rounded-md border border-border bg-muted/20 px-3.5 py-3">
                    <input
                      type="checkbox"
                      checked={fallback}
                      onChange={(event) => {
                        setDraftFallback(event.target.checked);
                        setSaved(false);
                      }}
                      className="mt-0.5 size-4 accent-[var(--color-primary)]"
                    />
                    <span>
                      <span className="block text-sm font-medium text-foreground">
                        Fall back to CPU when the GPU is unavailable
                      </span>
                      <span className="mt-0.5 block text-xs leading-relaxed text-muted-foreground">
                        When disabled, an explicit GPU request fails with a clear error instead
                        of silently using the CPU. The actual backend is always recorded.
                      </span>
                    </span>
                  </label>

                  <div className="mt-4 flex flex-wrap items-center gap-3">
                    <Button type="button" onClick={() => void save()} disabled={!dirty || updateMutation.isPending}>
                      {updateMutation.isPending ? (
                        <Loader2 className="animate-spin" aria-hidden />
                      ) : (
                        <ShieldCheck aria-hidden />
                      )}
                      {updateMutation.isPending ? "Saving…" : "Save compute settings"}
                    </Button>
                    {saved ? (
                      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-success" role="status">
                        <CheckCircle2 className="size-3.5" aria-hidden />
                        Saved
                      </span>
                    ) : null}
                    {settings ? (
                      <span className="text-xs text-muted-foreground">
                        Effective now:{" "}
                        <strong className="font-medium text-foreground">
                          {settings.effective_backend === "gpu" ? "GPU (CUDA)" : "CPU"}
                        </strong>
                      </span>
                    ) : null}
                  </div>

                  {saveError ? (
                    <p role="alert" className="mt-3 rounded-md border border-error/30 bg-error/5 px-3 py-2 text-xs text-error">
                      {saveError}
                    </p>
                  ) : null}

                  {settings ? (
                    <p className="mt-3 flex items-start gap-1.5 text-xs leading-relaxed text-muted-foreground">
                      {settings.effective_backend === "cpu" && settings.compute_backend !== "cpu" ? (
                        <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-warning" aria-hidden />
                      ) : (
                        <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                      )}
                      {settings.resolution_reason}
                    </p>
                  ) : null}
                </>
              )}
            </section>

            <section
              aria-labelledby="backends-heading"
              className="rounded-lg border border-border bg-surface p-4 shadow-card lg:col-span-2"
            >
              <h2 id="backends-heading" className="text-base font-semibold tracking-tight">
                Acceleration backends
              </h2>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Optional GPU libraries detected at runtime. CPU operation never depends on them.
              </p>
              {capabilitiesQuery.isPending ? (
                <Skeleton className="mt-3 h-32 w-full" />
              ) : capabilities?.backends.length ? (
                <ul className="mt-3 space-y-2.5">
                  {capabilities.backends.map((item) => (
                    <li key={item.name} className="rounded-md border border-border bg-muted/20 px-3 py-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono text-sm font-medium text-foreground">
                          {item.name}
                          {item.version ? (
                            <span className="ml-1.5 text-xs font-normal text-muted-foreground">
                              {item.version}
                            </span>
                          ) : null}
                        </span>
                        <span
                          className={cn(
                            "rounded-full border px-2 py-0.5 text-[10px] font-medium",
                            item.available
                              ? "border-success/20 bg-success/10 text-success"
                              : "border-border bg-muted text-muted-foreground",
                          )}
                        >
                          {item.available ? "available" : "unavailable"}
                        </span>
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{item.detail}</p>
                      {item.available && item.workloads.length > 0 ? (
                        <p className="mt-1 font-mono text-[10px] text-muted-foreground">
                          {item.workloads.map(workloadLabel).join(" · ")}
                        </p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyState
                  className="mt-3 py-8"
                  title="No acceleration backends"
                  description="Everything runs on CPU."
                />
              )}
              <p className="mt-3 text-[11px] leading-relaxed text-muted-foreground">
                Need GPU numbers? Compare CPU and GPU on{" "}
                <Link href="/benchmarks" className="font-medium text-primary hover:underline">
                  Benchmarks
                </Link>
                .
              </p>
            </section>
          </div>

          <AssistantProviderSettings />
        </div>
      )}
    </>
  );
}
