"use client";

import { AlertTriangle, Clock3, Loader2, Play, XCircle } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { ExperimentDetail, ExperimentStatus, ModelOut, ModelStatusOut } from "@/lib/api/ml";
import { formatDurationMs, isTerminalExperimentStatus } from "@/lib/ml";
import { cn, formatInt } from "@/lib/utils";

import { ComputeBadge, StatusBadge } from "../status-badge";

type Slot =
  | Pick<ModelOut, "model_id" | "display_name" | "status" | "duration_ms" | "error" | "compute_backend">
  | ModelStatusOut;

function ModelSlots({ slots }: { slots: Slot[] }) {
  return (
    <ol className="divide-y divide-border/70 overflow-hidden rounded-lg border border-border bg-surface">
      {slots.map((slot, index) => (
        <li key={slot.model_id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3.5 py-2.5">
          <span className="font-mono text-[11px] text-muted-foreground">
            {String(index + 1).padStart(2, "0")}
          </span>
          <span className="min-w-0 flex-1 basis-40 truncate text-sm font-medium text-foreground">
            {slot.display_name}
          </span>
          {slot.duration_ms !== null ? (
            <span className="font-mono text-[11px] text-muted-foreground">
              {formatDurationMs(slot.duration_ms)}
            </span>
          ) : null}
          <ComputeBadge backend={slot.compute_backend} />
          <StatusBadge status={slot.status} />
          {slot.error ? (
            <p className="w-full basis-full rounded-sm bg-error/5 px-2 py-1.5 text-xs leading-relaxed text-error">
              {slot.error}
            </p>
          ) : null}
        </li>
      ))}
    </ol>
  );
}

/**
 * Honest training state panel. Progress is derived only from the number of
 * model slots that have genuinely finished (succeeded or failed) divided by
 * the configured total — never from simulated timers.
 */
export function TrainingProgress({
  experiment,
  status,
  onRun,
  running,
}: {
  experiment: ExperimentDetail;
  status: ExperimentStatus | undefined;
  onRun: () => void;
  running: boolean;
}) {
  const currentStatus = status?.status ?? experiment.status;
  const slots: Slot[] = status?.models ?? experiment.models;
  const total = status?.total_models ?? experiment.model_count ?? experiment.models.length;
  const completed =
    status !== undefined
      ? status.succeeded_models + status.failed_models
      : experiment.succeeded_models + experiment.failed_models;
  const succeeded = status?.succeeded_models ?? experiment.succeeded_models;
  const failed = status?.failed_models ?? experiment.failed_models;
  const queued = currentStatus === "queued";
  const active = currentStatus === "running" || queued;
  const percent = total > 0 ? Math.min(100, Math.round((completed / total) * 100)) : 0;

  if (experiment.status === "created" && !active) {
    return (
      <section
        aria-labelledby="run-ready-heading"
        className="mb-6 rounded-lg border border-primary/20 bg-gradient-to-br from-accent-soft via-surface to-surface p-5"
      >
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0">
            <h2
              id="run-ready-heading"
              className="flex items-center gap-2 text-sm font-semibold tracking-tight text-foreground"
            >
              <Clock3 className="size-4 text-primary" aria-hidden />
              Experiment is configured but not trained yet
            </h2>
            <p className="mt-1 max-w-2xl text-xs leading-relaxed text-muted-foreground sm:text-sm">
              Training fits each selected algorithm on the training split on CPU, evaluates it
              once on the held-out test set and saves the fitted pipeline for later predictions.
              {experiment.model_count > 0
                ? ` ${experiment.model_count} model${
                    experiment.model_count === 1 ? "" : "s"
                  } will be trained.`
                : ""}
            </p>
          </div>
          <Button type="button" size="sm" className="shrink-0" onClick={onRun} disabled={running}>
            {running ? (
              <Loader2 className="animate-spin" aria-hidden />
            ) : (
              <Play aria-hidden />
            )}
            {running ? "Starting…" : "Start training"}
          </Button>
        </div>
      </section>
    );
  }

  if (active) {
    return (
      <section
        aria-labelledby="training-progress-heading"
        aria-busy
        className="mb-6 rounded-lg border border-primary/25 bg-surface p-4 shadow-card sm:p-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2
              id="training-progress-heading"
              className="flex items-center gap-2 text-sm font-semibold tracking-tight text-foreground"
            >
              <Loader2 className="size-4 animate-spin text-primary" aria-hidden />
              {queued ? "Experiment queued" : "Training models"}
            </h2>
            <p className="mt-0.5 text-xs text-muted-foreground">
              {queued
                ? "Training will start as soon as the background worker picks up this experiment."
                : "Each model is fitted on the training split, then evaluated once on the held-out test split."}
            </p>
          </div>
          <span className="font-mono text-sm font-semibold text-foreground">
            {formatInt(completed)} / {formatInt(total)} models finished
          </span>
        </div>

        <div
          role="progressbar"
          aria-label="Models finished"
          aria-valuemin={0}
          aria-valuemax={total}
          aria-valuenow={completed}
          aria-valuetext={`${completed} of ${total} models finished`}
          className="mt-4 h-2 w-full overflow-hidden rounded-full bg-muted"
        >
          <div
            className="h-full rounded-full bg-primary transition-[width] duration-500"
            style={{ width: `${percent}%` }}
          />
        </div>
        <div
          aria-live="polite"
          className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground"
        >
          <span>
            {formatInt(succeeded)} succeeded · {formatInt(failed)} failed ·{" "}
            {formatInt(status?.running_models ?? (currentStatus === "running" ? 1 : 0))} running ·{" "}
            {formatInt(status?.pending_models ?? 0)} waiting
          </span>
          <span>Status refreshes automatically every second.</span>
        </div>

        <div className="mt-4">
          <ModelSlots slots={slots} />
        </div>
      </section>
    );
  }

  if (currentStatus === "failed") {
    const failedSlots = slots.filter((slot) => slot.status === "failed");
    return (
      <section
        role="alert"
        aria-labelledby="training-failed-heading"
        className="mb-6 rounded-lg border border-error/30 bg-error/5 p-4 sm:p-5"
      >
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <h2
              id="training-failed-heading"
              className="flex items-center gap-2 text-sm font-semibold text-error"
            >
              <XCircle className="size-4" aria-hidden />
              Training failed
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-foreground">
              {experiment.error ??
                "Every configured model failed during training. Check the model errors below, adjust the configuration and retry."}
            </p>
          </div>
          {experiment.status === "failed" ? (
            <Button type="button" variant="outline" size="sm" onClick={onRun} disabled={running}>
              {running ? (
                <Loader2 className="animate-spin" aria-hidden />
              ) : (
                <Play aria-hidden />
              )}
              {running ? "Retrying…" : "Retry training"}
            </Button>
          ) : null}
        </div>
        <p className="mt-2 text-[11px] text-muted-foreground">
          Retrying re-runs every configured model and replaces only this experiment&apos;s own
          artifacts.
        </p>
        {failedSlots.length > 0 ? (
          <div className="mt-4">
            <ModelSlots slots={failedSlots} />
          </div>
        ) : null}
      </section>
    );
  }

  if (currentStatus === "completed_with_errors") {
    const failedSlots = slots.filter((slot) => slot.status === "failed");
    return (
      <section
        role="status"
        aria-labelledby="partial-training-heading"
        className="mb-6 rounded-lg border border-warning/30 bg-warning/10 p-4"
      >
        <h2
          id="partial-training-heading"
          className="flex items-center gap-2 text-sm font-semibold text-warning"
        >
          <AlertTriangle className="size-4" aria-hidden />
          Completed with {failedSlots.length} failed model{failedSlots.length === 1 ? "" : "s"}
        </h2>
        <p className="mt-1 text-xs leading-relaxed text-foreground">
          Failed models did not stop the rest of the experiment. Results below cover only the
          models that finished successfully.
        </p>
        {failedSlots.length > 0 ? (
          <ul className="mt-3 space-y-1.5">
            {failedSlots.map((slot) => (
              <li
                key={slot.model_id}
                className={cn(
                  "rounded-md border border-warning/20 bg-surface px-3 py-2 text-xs",
                )}
              >
                <span className="font-medium text-foreground">{slot.display_name}:</span>{" "}
                <span className="text-muted-foreground">{slot.error ?? "Unknown error"}</span>
              </li>
            ))}
          </ul>
        ) : null}
      </section>
    );
  }

  if (isTerminalExperimentStatus(currentStatus) || currentStatus === "completed") {
    return null;
  }

  return null;
}
