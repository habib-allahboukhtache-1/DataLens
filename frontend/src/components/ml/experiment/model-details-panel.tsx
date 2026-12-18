"use client";

import { CheckCircle2, FileArchive, ShieldAlert } from "lucide-react";

import { EmptyState, ErrorState } from "@/components/feedback/states";
import { Skeleton } from "@/components/ui/skeleton";
import type { MLCatalogResponse, ModelOut } from "@/lib/api/ml";
import { useMlModelDetail } from "@/lib/hooks/use-ml";
import {
  formatDurationMs,
  formatMetricValue,
  formatParamValue,
  formatTimestamp,
  metricLabel,
} from "@/lib/ml";
import { formatInt } from "@/lib/utils";

import { ComputeBadge, StatusBadge } from "../status-badge";
import { SavedPredictionForm } from "./saved-prediction-form";

export function ModelDetailsPanel({
  experimentId,
  model,
  catalog,
  maxBatchSize,
}: {
  experimentId: string;
  model: ModelOut | undefined;
  catalog: MLCatalogResponse | undefined;
  maxBatchSize: number;
}) {
  const detailQuery = useMlModelDetail(experimentId, model?.model_id ?? "");

  if (!model) {
    return (
      <EmptyState
        title="No trained model selected"
        description="Select a succeeded model to inspect its configuration, artifacts and saved-model prediction."
      />
    );
  }

  if (detailQuery.isPending) {
    return (
      <div className="space-y-4" aria-label="Loading model details">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-48 w-full" />
        <Skeleton className="h-56 w-full" />
      </div>
    );
  }

  if (detailQuery.isError || !detailQuery.data) {
    return (
      <ErrorState
        title="Could not load model details"
        message={
          detailQuery.error instanceof Error
            ? detailQuery.error.message
            : "The model detail request failed."
        }
        onRetry={() => void detailQuery.refetch()}
      />
    );
  }

  const detail = detailQuery.data;
  const metricSpecs =
    catalog?.tasks.find((task) => task.task_type === detail.task_type)?.metrics ?? [];
  const metricEntries = Object.entries(detail.metrics ?? {});
  const params = detail.config?.params ?? {};

  return (
    <div className="space-y-5">
      <section
        aria-labelledby="model-details-heading"
        className="rounded-lg border border-border bg-surface p-4 shadow-card"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 id="model-details-heading" className="text-base font-semibold tracking-tight">
              {detail.display_name}
            </h2>
            <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">
              {detail.algorithm} · model id {detail.model_id}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <ComputeBadge backend={detail.compute_backend} />
            <StatusBadge status={detail.status} />
            {detail.status === "succeeded" ? (
              detail.artifact_available ? (
                <span className="inline-flex items-center gap-1 rounded-full border border-success/20 bg-success/10 px-2 py-0.5 text-[11px] font-medium text-success">
                  <CheckCircle2 className="size-3" aria-hidden />
                  Artifact available
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-full border border-warning/20 bg-warning/10 px-2 py-0.5 text-[11px] font-medium text-warning">
                  <ShieldAlert className="size-3" aria-hidden />
                  Artifact unavailable
                </span>
              )
            ) : null}
          </div>
        </div>

        <dl className="mt-4 grid grid-cols-2 gap-x-5 gap-y-2.5 text-xs sm:grid-cols-3 lg:grid-cols-4">
          <div>
            <dt className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
              Train rows
            </dt>
            <dd className="mt-0.5 font-mono text-foreground">
              {detail.train_rows !== null ? formatInt(detail.train_rows) : "—"}
            </dd>
          </div>
          <div>
            <dt className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
              Test rows
            </dt>
            <dd className="mt-0.5 font-mono text-foreground">
              {detail.test_rows !== null ? formatInt(detail.test_rows) : "—"}
            </dd>
          </div>
          <div>
            <dt className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
              Training duration
            </dt>
            <dd className="mt-0.5 font-mono text-foreground">
              {formatDurationMs(detail.duration_ms)}
            </dd>
          </div>
          <div>
            <dt className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
              Artifact file
            </dt>
            <dd
              className="mt-0.5 flex items-center gap-1 truncate font-mono text-foreground"
              title={detail.artifact_filename ?? undefined}
            >
              <FileArchive className="size-3 shrink-0 text-muted-foreground" aria-hidden />
              {detail.artifact_filename ?? "—"}
            </dd>
          </div>
          <div>
            <dt className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
              Created
            </dt>
            <dd className="mt-0.5 text-foreground">{formatTimestamp(detail.created_at)}</dd>
          </div>
          <div>
            <dt className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
              Completed
            </dt>
            <dd className="mt-0.5 text-foreground">{formatTimestamp(detail.completed_at)}</dd>
          </div>
          <div>
            <dt className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
              Target column
            </dt>
            <dd className="mt-0.5 truncate font-mono text-foreground">{detail.target_column}</dd>
          </div>
          <div>
            <dt className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
              Task type
            </dt>
            <dd className="mt-0.5 capitalize text-foreground">{detail.task_type}</dd>
          </div>
        </dl>

        {detail.error ? (
          <p className="mt-4 whitespace-pre-wrap break-words rounded-md border border-error/30 bg-error/5 px-3.5 py-2.5 text-xs text-error">
            {detail.error}
          </p>
        ) : null}
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <section
          aria-labelledby="model-params-heading"
          className="rounded-lg border border-border bg-surface p-4 shadow-card"
        >
          <h3 id="model-params-heading" className="text-sm font-semibold tracking-tight">
            Hyperparameters and features
          </h3>
          <dl className="mt-3 space-y-2 text-xs">
            {Object.keys(params).length === 0 ? (
              <div className="text-muted-foreground">No hyperparameters stored.</div>
            ) : (
              Object.entries(params).map(([name, value]) => (
                <div
                  key={name}
                  className="flex items-baseline justify-between gap-4 border-b border-border/60 pb-2 last:border-0"
                >
                  <dt className="font-mono text-muted-foreground">{name}</dt>
                  <dd className="font-mono text-foreground">{formatParamValue(value)}</dd>
                </div>
              ))
            )}
          </dl>

          <h4 className="mt-4 text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
            Feature columns ({detail.feature_columns.length})
          </h4>
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {detail.feature_columns.map((column) => (
              <li
                key={column}
                className="rounded-sm border border-border bg-muted/50 px-1.5 py-0.5 font-mono text-[11px] text-foreground"
              >
                {column}
                <span className="ml-1 text-[9px] uppercase text-muted-foreground">
                  {detail.numeric_columns.includes(column) ? "num" : "cat"}
                </span>
              </li>
            ))}
          </ul>
        </section>

        <section
          aria-labelledby="model-metrics-heading"
          className="rounded-lg border border-border bg-surface p-4 shadow-card"
        >
          <h3 id="model-metrics-heading" className="text-sm font-semibold tracking-tight">
            Metrics on held-out test set
          </h3>
          {metricEntries.length === 0 ? (
            <p className="mt-3 text-sm text-muted-foreground">
              No metrics recorded for this model
              {detail.status !== "succeeded" ? " because it did not finish successfully." : "."}
            </p>
          ) : (
            <dl className="mt-3 grid grid-cols-2 gap-2.5">
              {metricEntries.map(([key, value]) => (
                <div
                  key={key}
                  className="rounded-md border border-border bg-muted/25 px-3 py-2"
                >
                  <dt className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
                    {metricLabel(key, metricSpecs)}
                  </dt>
                  <dd className="mt-0.5 font-mono text-sm font-semibold text-foreground">
                    {formatMetricValue(key, value)}
                  </dd>
                </div>
              ))}
            </dl>
          )}
        </section>
      </div>

      <section
        aria-labelledby="saved-prediction-heading"
        className="rounded-lg border border-border bg-surface p-4 shadow-card sm:p-5"
      >
        <h3 id="saved-prediction-heading" className="sr-only">
          Saved-model prediction
        </h3>
        {detail.status === "succeeded" ? (
          <SavedPredictionForm
            experimentId={experimentId}
            model={detail}
            maxBatchSize={maxBatchSize}
          />
        ) : (
          <p className="text-sm text-muted-foreground">
            Saved-model prediction is available only for models that trained successfully.
          </p>
        )}
      </section>
    </div>
  );
}
