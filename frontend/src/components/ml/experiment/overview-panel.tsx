"use client";

import { ArrowRight, Trophy } from "lucide-react";

import { StatTile } from "@/components/analysis/shared";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type {
  ExperimentDetail,
  ExperimentResults,
  MLCatalogResponse,
} from "@/lib/api/ml";
import {
  categoricalSummary,
  formatDurationMs,
  formatMetricValue,
  formatNumber,
  formatParamValue,
  formatTimestamp,
  metricLabel,
  numericalSummary,
} from "@/lib/ml";
import { formatInt } from "@/lib/utils";

import { ComputeBadge, StatusBadge } from "../status-badge";

export function OverviewPanel({
  experiment,
  results,
  catalog,
  datasetName,
  onNavigate,
}: {
  experiment: ExperimentDetail;
  results: ExperimentResults | undefined;
  catalog: MLCatalogResponse | undefined;
  datasetName?: string;
  onNavigate: (tab: "comparison" | "predictions" | "details") => void;
}) {
  const split = experiment.split_summary;
  const metricSpecs =
    catalog?.tasks.find((task) => task.task_type === experiment.task_type)?.metrics ?? [];
  const primaryMetric = results?.primary_metric ?? "";
  const bestRow = results?.comparison.find((row) => row.model_id === results.best_model_id);
  const bestModel = experiment.models.find((model) => model.model_id === results?.best_model_id);
  const primaryLabel = primaryMetric ? metricLabel(primaryMetric, metricSpecs) : "Primary metric";

  return (
    <div className="space-y-5">
      {results?.best_model_id && bestRow ? (
        <section
          aria-labelledby="best-model-heading"
          className="rounded-lg border border-primary/25 bg-gradient-to-br from-accent-soft via-surface to-surface p-4 shadow-card sm:p-5"
        >
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0">
              <p className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wide text-primary">
                <Trophy className="size-3.5" aria-hidden />
                Best model for {primaryLabel}
              </p>
              <h2
                id="best-model-heading"
                className="mt-1 text-base font-semibold tracking-tight text-foreground"
              >
                {bestRow.display_name}
              </h2>
              <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                <span>
                  {primaryLabel} on held-out test set:{" "}
                  <strong className="font-mono text-foreground">
                    {formatMetricValue(primaryMetric, bestRow.value)}
                  </strong>
                </span>
                <span aria-hidden>·</span>
                <span>trained in {formatDurationMs(bestRow.duration_ms)}</span>
              </p>
              <p className="mt-2 max-w-2xl text-[11px] leading-relaxed text-muted-foreground">
                {results.best_model_note}
              </p>
            </div>
            <div className="flex shrink-0 flex-wrap gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => onNavigate("comparison")}>
                Compare models
              </Button>
              <Button type="button" size="sm" onClick={() => onNavigate("predictions")}>
                Inspect predictions
                <ArrowRight aria-hidden />
              </Button>
            </div>
          </div>
        </section>
      ) : results && experiment.status !== "failed" ? (
        <div className="rounded-lg border border-border bg-surface px-4 py-3.5 text-sm text-muted-foreground">
          No succeeded model has a finite value for{" "}
          <strong className="font-medium text-foreground">{primaryLabel}</strong>. Try a different
          primary metric in the comparison tab.
        </div>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatTile
          label="Models"
          value={`${formatInt(experiment.succeeded_models)} / ${formatInt(
            experiment.model_count,
          )} succeeded`}
          hint={
            experiment.failed_models > 0
              ? `${formatInt(experiment.failed_models)} failed`
              : "All configured models finished"
          }
          mono={false}
        />
        <StatTile
          label="Train / test rows"
          value={`${formatInt(split?.train_rows ?? 0)} / ${formatInt(split?.test_rows ?? 0)}`}
          hint={
            split
              ? `${split.strategy} split · seed ${split.random_seed}`
              : "Split summary unavailable"
          }
        />
        <StatTile
          label="Usable rows"
          value={formatInt(split?.usable_rows ?? 0)}
          hint={
            split
              ? `${formatInt(split.excluded_rows)} excluded of ${formatInt(
                  split.total_rows,
                )} total rows`
              : "Missing targets are excluded and reported"
          }
        />
        <StatTile
          label="Target"
          value={experiment.target_column}
          hint={
            experiment.task_type === "classification"
              ? `${bestModel?.classes?.length ?? 0} classes detected`
              : "Continuous numeric target"
          }
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section
          aria-labelledby="overview-config-heading"
          className="rounded-lg border border-border bg-surface p-4 shadow-card"
        >
          <h2 id="overview-config-heading" className="text-sm font-semibold tracking-tight">
            Configuration
          </h2>
          <dl className="mt-3 space-y-2 text-xs">
            <div className="flex items-baseline justify-between gap-4 border-b border-border/60 pb-2">
              <dt className="text-muted-foreground">Dataset</dt>
              <dd className="text-right font-mono text-foreground">
                {datasetName ?? experiment.dataset_id}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4 border-b border-border/60 pb-2">
              <dt className="text-muted-foreground">Task</dt>
              <dd className="text-right text-foreground">
                <Badge variant="secondary" className="capitalize">
                  {experiment.task_type}
                </Badge>
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4 border-b border-border/60 pb-2">
              <dt className="text-muted-foreground">Numeric preprocessing</dt>
              <dd className="text-right text-foreground">
                {numericalSummary(experiment.preprocessing.numerical)}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4 border-b border-border/60 pb-2">
              <dt className="text-muted-foreground">Categorical preprocessing</dt>
              <dd className="text-right text-foreground">
                {categoricalSummary(experiment.preprocessing.categorical)}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4 border-b border-border/60 pb-2">
              <dt className="text-muted-foreground">Test size / seed</dt>
              <dd className="text-right font-mono text-foreground">
                {formatNumber(experiment.split.test_size * 100, 1)}% · seed{" "}
                {experiment.split.random_seed}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4 border-b border-border/60 pb-2">
              <dt className="text-muted-foreground">Split strategy</dt>
              <dd className="text-right text-foreground">
                {split
                  ? `${split.strategy}${
                      split.stratify_requested ? " (stratified requested)" : " (random)"
                    }`
                  : "—"}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4">
              <dt className="text-muted-foreground">Started / completed</dt>
              <dd className="text-right text-foreground">
                {formatTimestamp(experiment.started_at)} →{" "}
                {formatTimestamp(experiment.completed_at)}
              </dd>
            </div>
          </dl>

          <h3 className="mt-4 text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
            Feature columns ({experiment.feature_columns.length})
          </h3>
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {experiment.feature_columns.map((column) => (
              <li
                key={column}
                className="rounded-sm border border-border bg-muted/50 px-1.5 py-0.5 font-mono text-[11px] text-foreground"
              >
                {column}
              </li>
            ))}
          </ul>
        </section>

        <section
          aria-labelledby="overview-models-heading"
          className="rounded-lg border border-border bg-surface p-4 shadow-card"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 id="overview-models-heading" className="text-sm font-semibold tracking-tight">
              Models in this experiment
            </h2>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => onNavigate("details")}
            >
              Model details
              <ArrowRight aria-hidden />
            </Button>
          </div>
          <ul className="mt-3 space-y-2">
            {experiment.models.map((model) => {
              const row = results?.comparison.find((item) => item.model_id === model.model_id);
              const rank = row?.rank ?? null;
              return (
                <li
                  key={model.model_id}
                  className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md border border-border bg-muted/20 px-3 py-2.5"
                >
                  <div className="min-w-0 flex-1 basis-40">
                    <p className="flex flex-wrap items-center gap-1.5 text-sm font-medium text-foreground">
                      {rank === 1 ? (
                        <Trophy className="size-3.5 text-primary" aria-label="Best for primary metric" />
                      ) : null}
                      <span className="truncate">{model.display_name}</span>
                    </p>
                    <p className="mt-0.5 truncate font-mono text-[10px] text-muted-foreground">
                      {Object.entries(model.config?.params ?? {})
                        .map(([name, value]) => `${name}=${formatParamValue(value)}`)
                        .join(" · ") || "default parameters"}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="font-mono text-xs font-semibold text-foreground">
                      {primaryMetric && model.metrics
                        ? formatMetricValue(primaryMetric, model.metrics[primaryMetric])
                        : "—"}
                    </p>
                    <p className="text-[10px] text-muted-foreground">
                      {primaryLabel} · {formatDurationMs(model.duration_ms)}
                    </p>
                  </div>
                  <ComputeBadge backend={model.compute_backend} />
                  <StatusBadge status={model.status} />
                </li>
              );
            })}
          </ul>
          {experiment.models.length === 0 ? (
            <p className="mt-3 text-sm text-muted-foreground">No model slots recorded yet.</p>
          ) : null}
        </section>
      </div>
    </div>
  );
}
