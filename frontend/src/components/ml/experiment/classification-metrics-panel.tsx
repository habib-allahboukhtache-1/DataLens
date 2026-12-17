"use client";

import * as React from "react";

import { Chart } from "@/components/analysis/chart";
import { StatTile } from "@/components/analysis/shared";
import { EmptyState } from "@/components/feedback/states";
import type { ModelOut } from "@/lib/api/ml";
import { formatDurationMs, formatMetricValue } from "@/lib/ml";
import { classificationMetricsBarOption } from "@/lib/ml-charts";
import { formatInt } from "@/lib/utils";

const SPECIAL_REPORT_KEYS = new Set(["accuracy", "macro avg", "weighted avg"]);

interface ReportRow {
  precision: number | null;
  recall: number | null;
  f1: number | null;
  support: number | null;
}

function toNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function parseReportRow(value: unknown): ReportRow | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const record = value as Record<string, unknown>;
  return {
    precision: toNumber(record.precision),
    recall: toNumber(record.recall),
    f1: toNumber(record["f1-score"] ?? record.f1),
    support: toNumber(record.support),
  };
}

function formatReportScore(value: number | null): string {
  return value === null ? "—" : value.toFixed(4);
}

function formatSupport(value: number | null): string {
  if (value === null) return "—";
  return Number.isInteger(value) ? formatInt(value) : value.toFixed(1);
}

const CLASSIFICATION_TILES = [
  { key: "accuracy", label: "Accuracy" },
  { key: "precision_macro", label: "Precision (macro)" },
  { key: "recall_macro", label: "Recall (macro)" },
  { key: "f1_macro", label: "F1 (macro)" },
  { key: "precision_weighted", label: "Precision (weighted)" },
  { key: "recall_weighted", label: "Recall (weighted)" },
  { key: "f1_weighted", label: "F1 (weighted)" },
];

export function ClassificationMetricsPanel({ model }: { model: ModelOut | undefined }) {
  const chartOption = React.useMemo(
    () => (model ? classificationMetricsBarOption(model) : null),
    [model],
  );

  if (!model) {
    return (
      <EmptyState
        title="No trained model selected"
        description="Select a succeeded model to inspect its classification metrics."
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

  const report =
    model.classification_report && typeof model.classification_report === "object"
      ? model.classification_report
      : {};
  const classLabels =
    model.classes ??
    Object.keys(report).filter((key) => !SPECIAL_REPORT_KEYS.has(key));
  const macro = parseReportRow(report["macro avg"]);
  const weighted = parseReportRow(report["weighted avg"]);
  const accuracyValue =
    typeof report.accuracy === "number" ? report.accuracy : model.metrics.accuracy ?? null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold tracking-tight">{model.display_name}</h2>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Classification metrics on {formatInt(model.test_rows ?? 0)} held-out test rows ·{" "}
            {classLabels.length} classes · trained in {formatDurationMs(model.duration_ms)}
          </p>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {CLASSIFICATION_TILES.map((tile) => (
          <StatTile
            key={tile.key}
            label={tile.label}
            value={formatMetricValue(tile.key, model.metrics?.[tile.key])}
            hint="Held-out test set"
          />
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-5">
        <section
          aria-labelledby="classification-chart-heading"
          className="rounded-lg border border-border bg-surface p-4 shadow-card lg:col-span-2"
        >
          <h3 id="classification-chart-heading" className="text-sm font-semibold tracking-tight">
            Metric profile
          </h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Macro and weighted averages across classes (0–1 scale).
          </p>
          {chartOption ? (
            <div className="mt-3">
              <Chart
                option={chartOption}
                height={280}
                ariaLabel={`Bar chart of classification metrics for ${model.display_name}`}
              />
            </div>
          ) : (
            <p className="mt-4 text-sm text-muted-foreground">No metrics available.</p>
          )}
        </section>

        <section
          aria-labelledby="classification-report-heading"
          className="overflow-hidden rounded-lg border border-border bg-surface shadow-card lg:col-span-3"
        >
          <div className="px-4 pt-4">
            <h3 id="classification-report-heading" className="text-sm font-semibold tracking-tight">
              Per-class classification report
            </h3>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Precision, recall and F1-score per class on the test split, with support (actual
              test rows per class).
            </p>
          </div>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[460px] border-collapse text-left text-xs">
              <thead className="bg-muted/50 text-[10px] uppercase tracking-wide text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-2 font-medium">
                    Class
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">
                    Precision
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">
                    Recall
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">
                    F1-score
                  </th>
                  <th scope="col" className="px-4 py-2 text-right font-medium">
                    Support
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70">
                {classLabels.map((label) => {
                  const row = parseReportRow(report[label]);
                  return (
                    <tr key={label}>
                      <th scope="row" className="max-w-[180px] truncate px-4 py-2 font-mono font-medium text-foreground" title={label}>
                        {label}
                      </th>
                      <td className="px-3 py-2 text-right font-mono">
                        {formatReportScore(row?.precision ?? null)}
                      </td>
                      <td className="px-3 py-2 text-right font-mono">
                        {formatReportScore(row?.recall ?? null)}
                      </td>
                      <td className="px-3 py-2 text-right font-mono">
                        {formatReportScore(row?.f1 ?? null)}
                      </td>
                      <td className="px-4 py-2 text-right font-mono">
                        {formatSupport(row?.support ?? null)}
                      </td>
                    </tr>
                  );
                })}
                {accuracyValue !== null ? (
                  <tr className="bg-muted/20">
                    <th scope="row" className="px-4 py-2 font-medium text-foreground">
                      Accuracy
                    </th>
                    <td className="px-3 py-2 text-right font-mono text-muted-foreground">—</td>
                    <td className="px-3 py-2 text-right font-mono text-muted-foreground">—</td>
                    <td className="px-3 py-2 text-right font-mono font-semibold text-foreground">
                      {accuracyValue.toFixed(4)}
                    </td>
                    <td className="px-4 py-2 text-right font-mono">
                      {formatInt(model.test_rows ?? 0)}
                    </td>
                  </tr>
                ) : null}
                {macro ? (
                  <tr>
                    <th scope="row" className="px-4 py-2 font-medium text-foreground">
                      Macro avg
                    </th>
                    <td className="px-3 py-2 text-right font-mono">
                      {formatReportScore(macro.precision)}
                    </td>
                    <td className="px-3 py-2 text-right font-mono">
                      {formatReportScore(macro.recall)}
                    </td>
                    <td className="px-3 py-2 text-right font-mono">
                      {formatReportScore(macro.f1)}
                    </td>
                    <td className="px-4 py-2 text-right font-mono">
                      {formatSupport(macro.support)}
                    </td>
                  </tr>
                ) : null}
                {weighted ? (
                  <tr>
                    <th scope="row" className="px-4 py-2 font-medium text-foreground">
                      Weighted avg
                    </th>
                    <td className="px-3 py-2 text-right font-mono">
                      {formatReportScore(weighted.precision)}
                    </td>
                    <td className="px-3 py-2 text-right font-mono">
                      {formatReportScore(weighted.recall)}
                    </td>
                    <td className="px-3 py-2 text-right font-mono">
                      {formatReportScore(weighted.f1)}
                    </td>
                    <td className="px-4 py-2 text-right font-mono">
                      {formatSupport(weighted.support)}
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
