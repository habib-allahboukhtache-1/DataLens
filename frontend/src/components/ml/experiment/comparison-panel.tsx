"use client";

import { Info, Trophy } from "lucide-react";
import * as React from "react";

import { Chart } from "@/components/analysis/chart";
import { EmptyState } from "@/components/feedback/states";
import { Button } from "@/components/ui/button";
import type { ExperimentResults, MetricSpec } from "@/lib/api/ml";
import {
  formatDurationMs,
  formatMetricValue,
  metricLabel,
} from "@/lib/ml";
import { comparisonBarOption, durationBarOption } from "@/lib/ml-charts";
import { cn, formatInt } from "@/lib/utils";

import { ComputeBadge, StatusBadge } from "../status-badge";

export function ComparisonPanel({
  results,
  metricSpecs,
  primaryMetric,
  onPrimaryMetricChange,
  onInspectModel,
}: {
  results: ExperimentResults;
  metricSpecs: MetricSpec[];
  primaryMetric: string;
  onPrimaryMetricChange: (metric: string) => void;
  onInspectModel: (modelId: string) => void;
}) {
  const selectedSpec = metricSpecs.find((spec) => spec.key === primaryMetric);
  const metricOption = React.useMemo(
    () => comparisonBarOption(results.comparison, primaryMetric, metricSpecs),
    [results.comparison, primaryMetric, metricSpecs],
  );
  const durationOption = React.useMemo(
    () => durationBarOption(results.comparison),
    [results.comparison],
  );

  const succeededCount = results.comparison.filter((row) => row.status === "succeeded").length;

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-4 rounded-lg border border-border bg-surface p-4 shadow-card sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0 flex-1">
          <label
            htmlFor="primary-metric"
            className="block text-[11px] font-medium uppercase tracking-wide text-muted-foreground"
          >
            Primary comparison metric
          </label>
          <select
            id="primary-metric"
            value={primaryMetric}
            onChange={(event) => onPrimaryMetricChange(event.target.value)}
            className="mt-1 h-9 w-full max-w-xs rounded-md border border-border bg-surface px-3 text-sm text-foreground shadow-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            {metricSpecs.map((spec) => (
              <option key={spec.key} value={spec.key}>
                {spec.label} ({spec.direction === "higher" ? "higher is better" : "lower is better"})
              </option>
            ))}
          </select>
        </div>
        <p className="max-w-md text-xs leading-relaxed text-muted-foreground">
          {selectedSpec?.description ??
            "Models are ranked by the selected metric only. Other metrics are listed for context."}
          {selectedSpec
            ? ` ${selectedSpec.direction === "higher" ? "Higher" : "Lower"} is better.`
            : ""}
        </p>
      </div>

      {results.best_model_id ? (
        <div className="flex items-start gap-3 rounded-lg border border-primary/25 bg-accent-soft px-4 py-3">
          <Trophy className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
          <div className="min-w-0">
            <p className="text-sm font-medium text-foreground">
              Best for {metricLabel(primaryMetric, metricSpecs)} only:{" "}
              {results.comparison.find((row) => row.model_id === results.best_model_id)?.display_name ??
                "—"}
            </p>
            <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">
              {results.best_model_note}
            </p>
          </div>
        </div>
      ) : (
        <div className="flex items-start gap-2.5 rounded-md border border-border bg-muted/40 px-4 py-3 text-xs text-muted-foreground">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          No succeeded model has a finite value for{" "}
          {metricLabel(primaryMetric, metricSpecs)}. Rows without a value are listed after ranked
          models.
        </div>
      )}

      {succeededCount === 0 ? (
        <EmptyState
          title="No successful models to compare"
          description="Every model in this experiment failed. Check the model errors and retry training."
        />
      ) : (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            <section
              aria-labelledby="comparison-chart-heading"
              className="rounded-lg border border-border bg-surface p-4 shadow-card"
            >
              <h2 id="comparison-chart-heading" className="text-sm font-semibold tracking-tight">
                {metricLabel(primaryMetric, metricSpecs)} by model
              </h2>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Held-out test set · {selectedSpec?.direction === "lower" ? "lower is better" : "higher is better"}
              </p>
              {metricOption ? (
                <div className="mt-3">
                  <Chart
                    option={metricOption}
                    height={Math.max(220, results.comparison.length * 46 + 60)}
                    ariaLabel={`Bar chart comparing ${metricLabel(primaryMetric, metricSpecs)} across models`}
                  />
                </div>
              ) : (
                <p className="mt-4 text-sm text-muted-foreground">
                  No finite values for this metric.
                </p>
              )}
            </section>

            <section
              aria-labelledby="duration-chart-heading"
              className="rounded-lg border border-border bg-surface p-4 shadow-card"
            >
              <h2 id="duration-chart-heading" className="text-sm font-semibold tracking-tight">
                Training duration by model
              </h2>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Wall-clock pipeline fit time on this machine (milliseconds).
              </p>
              {durationOption ? (
                <div className="mt-3">
                  <Chart
                    option={durationOption}
                    height={Math.max(220, results.comparison.length * 46 + 60)}
                    ariaLabel="Bar chart comparing training duration across models"
                  />
                </div>
              ) : (
                <p className="mt-4 text-sm text-muted-foreground">
                  No durations recorded.
                </p>
              )}
            </section>
          </div>

          <div className="overflow-hidden rounded-lg border border-border bg-surface shadow-card">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] border-collapse text-left text-xs">
                <caption className="sr-only">
                  Model comparison table evaluated on the held-out test set
                </caption>
                <thead className="bg-muted/50 text-[10px] uppercase tracking-wide text-muted-foreground">
                  <tr>
                    <th scope="col" className="px-3 py-2.5 font-medium">
                      Rank
                    </th>
                    <th scope="col" className="px-3 py-2.5 font-medium">
                      Model
                    </th>
                    <th scope="col" className="px-3 py-2.5 font-medium">
                      Status
                    </th>
                    {metricSpecs.map((spec) => (
                      <th
                        key={spec.key}
                        scope="col"
                        aria-sort={
                          spec.key === primaryMetric
                            ? results.metric_direction === "higher"
                              ? "descending"
                              : "ascending"
                            : undefined
                        }
                        className={cn(
                          "px-3 py-2.5 text-right font-medium",
                          spec.key === primaryMetric && "bg-accent-soft text-primary",
                        )}
                      >
                        {spec.label}
                      </th>
                    ))}
                    <th scope="col" className="px-3 py-2.5 text-right font-medium">
                      Duration
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-right font-medium">
                      Train / test
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-right font-medium">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70">
                  {results.comparison.map((row) => (
                    <tr
                      key={row.model_id}
                      className={cn(
                        row.model_id === results.best_model_id && "bg-accent-soft/40",
                      )}
                    >
                      <td className="px-3 py-2.5 font-mono text-muted-foreground">
                        {row.rank !== null ? `#${row.rank}` : "—"}
                      </td>
                      <td className="px-3 py-2.5">
                        <p className="flex items-center gap-1.5 font-medium text-foreground">
                          {row.rank === 1 ? (
                            <Trophy
                              className="size-3.5 shrink-0 text-primary"
                              aria-label="Ranked first for the selected metric"
                            />
                          ) : null}
                          {row.display_name}
                        </p>
                        {row.error ? (
                          <p className="mt-1 max-w-sm whitespace-pre-wrap break-words text-[11px] leading-relaxed text-error">
                            {row.error}
                          </p>
                        ) : (
                          <p className="mt-0.5 font-mono text-[10px] text-muted-foreground">
                            {row.algorithm}
                          </p>
                        )}
                      </td>
                      <td className="px-3 py-2.5">
                        <span className="flex flex-wrap items-center gap-1.5">
                          <StatusBadge status={row.status} />
                          <ComputeBadge backend={row.compute_backend} />
                        </span>
                      </td>
                      {metricSpecs.map((spec) => (
                        <td
                          key={spec.key}
                          className={cn(
                            "px-3 py-2.5 text-right font-mono text-foreground",
                            spec.key === primaryMetric && "bg-accent-soft/40 font-semibold",
                          )}
                        >
                          {row.status === "succeeded"
                            ? formatMetricValue(spec.key, row.metrics[spec.key])
                            : "—"}
                        </td>
                      ))}
                      <td className="px-3 py-2.5 text-right font-mono text-muted-foreground">
                        {formatDurationMs(row.duration_ms)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono text-muted-foreground">
                        {row.train_rows !== null && row.test_rows !== null
                          ? `${formatInt(row.train_rows)} / ${formatInt(row.test_rows)}`
                          : "—"}
                      </td>
                      <td className="px-3 py-2.5 text-right">
                        {row.status === "succeeded" ? (
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            onClick={() => onInspectModel(row.model_id)}
                          >
                            Inspect
                          </Button>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="border-t border-border px-3.5 py-2.5 text-[11px] text-muted-foreground">
              All metrics are computed from actual predictions on the held-out test split. A lower
              rank does not mean a model is universally worse outside this split and metric.
            </p>
          </div>
        </>
      )}
    </div>
  );
}
