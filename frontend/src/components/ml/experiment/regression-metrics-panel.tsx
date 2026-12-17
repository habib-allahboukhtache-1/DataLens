"use client";

import * as React from "react";

import { Chart } from "@/components/analysis/chart";
import { StatTile } from "@/components/analysis/shared";
import { EmptyState } from "@/components/feedback/states";
import type { ModelOut } from "@/lib/api/ml";
import {
  asErrorDistribution,
  formatDurationMs,
  formatMetricValue,
  formatNumber,
} from "@/lib/ml";
import { errorDistributionOption } from "@/lib/ml-charts";
import { formatInt } from "@/lib/utils";

const REGRESSION_TILES = [
  {
    key: "r2",
    label: "R²",
    hint: "Higher is better · undefined shows as —",
  },
  {
    key: "mae",
    label: "MAE",
    hint: "Mean absolute error · lower is better",
  },
  {
    key: "rmse",
    label: "RMSE",
    hint: "Root mean squared error · lower is better",
  },
  {
    key: "mse",
    label: "MSE",
    hint: "Mean squared error · lower is better",
  },
];

export function RegressionMetricsPanel({ model }: { model: ModelOut | undefined }) {
  const distribution = React.useMemo(
    () => asErrorDistribution(model?.error_distribution),
    [model?.error_distribution],
  );
  const chartOption = React.useMemo(
    () => errorDistributionOption(distribution, "regression"),
    [distribution],
  );

  if (!model) {
    return (
      <EmptyState
        title="No trained model selected"
        description="Select a succeeded model to inspect its regression metrics."
      />
    );
  }

  if (model.status !== "succeeded" || !model.metrics) {
    return (
      <EmptyState
        title="Model did not finish training"
        description={
          model.error ?? "Metrics are only available for models that trained successfully."
        }
      />
    );
  }

  const meanResidual =
    distribution && distribution.kind === "residual_histogram"
      ? distribution.mean_residual
      : null;
  const residualRows =
    distribution && distribution.kind === "residual_histogram"
      ? distribution.counts.reduce((sum, value) => sum + value, 0)
      : 0;

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-base font-semibold tracking-tight">{model.display_name}</h2>
        <p className="mt-0.5 text-xs text-muted-foreground">
          Regression metrics on {formatInt(model.test_rows ?? 0)} held-out test rows · trained in{" "}
          {formatDurationMs(model.duration_ms)}
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {REGRESSION_TILES.map((tile) => (
          <StatTile
            key={tile.key}
            label={tile.label}
            value={formatMetricValue(tile.key, model.metrics?.[tile.key])}
            hint={tile.hint}
          />
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-5">
        <section
          aria-labelledby="residual-chart-heading"
          className="rounded-lg border border-border bg-surface p-4 shadow-card lg:col-span-3"
        >
          <h3 id="residual-chart-heading" className="text-sm font-semibold tracking-tight">
            Residual distribution
          </h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Histogram over all held-out test rows. Residual = actual − predicted; positive values
            mean the model under-predicted.
          </p>
          {chartOption ? (
            <div className="mt-3">
              <Chart
                option={chartOption}
                height={300}
                ariaLabel={`Residual distribution histogram for ${model.display_name}`}
              />
            </div>
          ) : (
            <p className="mt-4 text-sm text-muted-foreground">
              No residual distribution was stored for this model.
            </p>
          )}
        </section>

        <section
          aria-labelledby="residual-stats-heading"
          className="rounded-lg border border-border bg-surface p-4 shadow-card lg:col-span-2"
        >
          <h3 id="residual-stats-heading" className="text-sm font-semibold tracking-tight">
            Test-set summary
          </h3>
          <dl className="mt-3 space-y-2 text-xs">
            <div className="flex items-baseline justify-between gap-4 border-b border-border/60 pb-2">
              <dt className="text-muted-foreground">Test rows evaluated</dt>
              <dd className="font-mono text-foreground">
                {formatInt(model.test_rows ?? residualRows)}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4 border-b border-border/60 pb-2">
              <dt className="text-muted-foreground">Mean residual</dt>
              <dd className="font-mono text-foreground">
                {formatNumber(meanResidual, 4)}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4 border-b border-border/60 pb-2">
              <dt className="text-muted-foreground">Training rows used</dt>
              <dd className="font-mono text-foreground">
                {formatInt(model.train_rows ?? 0)}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4 border-b border-border/60 pb-2">
              <dt className="text-muted-foreground">Training duration</dt>
              <dd className="font-mono text-foreground">
                {formatDurationMs(model.duration_ms)}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4">
              <dt className="text-muted-foreground">R² availability</dt>
              <dd className="text-right text-muted-foreground">
                {model.metrics.r2 === null || model.metrics.r2 === undefined
                  ? "Undefined — reported as null on this test split"
                  : "Defined on this test split"}
              </dd>
            </div>
          </dl>
          <p className="mt-3 text-[11px] leading-relaxed text-muted-foreground">
            Residuals and metrics are computed from real test-split predictions only; training
            rows are never included in evaluation.
          </p>
        </section>
      </div>
    </div>
  );
}
