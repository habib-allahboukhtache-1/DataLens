"use client";

import * as React from "react";

import { Chart } from "@/components/analysis/chart";
import { EmptyState } from "@/components/feedback/states";
import type { ModelOut } from "@/lib/api/ml";
import { formatInt } from "@/lib/utils";
import { confusionHeatmapOption } from "@/lib/ml-charts";

export function ConfusionMatrixPanel({ model }: { model: ModelOut | undefined }) {
  const matrix = model?.confusion_matrix ?? null;
  const option = React.useMemo(
    () => (matrix ? confusionHeatmapOption(matrix.matrix, matrix.labels) : null),
    [matrix],
  );

  if (!model) {
    return (
      <EmptyState
        title="No trained model selected"
        description="Select a succeeded model to inspect its confusion matrix."
      />
    );
  }

  if (model.status !== "succeeded" || !matrix) {
    return (
      <EmptyState
        title="No confusion matrix available"
        description={
          model.error ??
          (model.status === "succeeded"
            ? "This model has no stored confusion matrix."
            : "Metrics are only available for models that trained successfully.")
        }
      />
    );
  }

  const labels = matrix.labels;
  const size = labels.length;

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-base font-semibold tracking-tight">{model.display_name}</h2>
        <p className="mt-0.5 text-xs text-muted-foreground">
          Counts of actual vs predicted classes on the held-out test split (
          {formatInt(model.test_rows ?? 0)} rows, {size} classes). The diagonal holds correct
          predictions.
        </p>
      </div>

      <section
        aria-labelledby="confusion-chart-heading"
        className="rounded-lg border border-border bg-surface p-4 shadow-card"
      >
        <h3 id="confusion-chart-heading" className="text-sm font-semibold tracking-tight">
          Confusion matrix heatmap
        </h3>
        <p className="mt-0.5 text-xs text-muted-foreground">
          Rows are actual classes; columns are predicted classes.
        </p>
        {option ? (
          <div className="mt-3">
            <Chart
              option={option}
              height={Math.max(320, size * 44 + 150)}
              ariaLabel={`Confusion matrix heatmap for ${model.display_name}`}
            />
          </div>
        ) : (
          <p className="mt-4 text-sm text-muted-foreground">Matrix is empty.</p>
        )}
      </section>

      <section
        aria-labelledby="confusion-table-heading"
        className="overflow-hidden rounded-lg border border-border bg-surface shadow-card"
      >
        <div className="px-4 pt-4">
          <h3 id="confusion-table-heading" className="text-sm font-semibold tracking-tight">
            Confusion matrix table
          </h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Accessible tabular view of the same counts. Row totals equal actual test rows per
            class; column totals equal predicted rows per class.
          </p>
        </div>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="bg-muted/50 text-[10px] uppercase tracking-wide text-muted-foreground">
              <tr>
                <th scope="col" className="sticky left-0 bg-muted/80 px-4 py-2 font-medium">
                  Actual ↓ / Predicted →
                </th>
                {labels.map((label) => (
                  <th
                    key={label}
                    scope="col"
                    className="whitespace-nowrap px-3 py-2 text-right font-mono font-medium"
                    title={label}
                  >
                    {label}
                  </th>
                ))}
                <th scope="col" className="px-4 py-2 text-right font-medium">
                  Total
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/70">
              {labels.map((actual, actualIndex) => {
                const row = matrix.matrix[actualIndex] ?? [];
                const rowTotal = row.reduce((sum, value) => sum + (Number(value) || 0), 0);
                return (
                  <tr key={actual}>
                    <th
                      scope="row"
                      className="sticky left-0 max-w-[200px] truncate bg-surface px-4 py-2 font-mono font-medium text-foreground"
                      title={actual}
                    >
                      {actual}
                    </th>
                    {labels.map((predicted, predictedIndex) => {
                      const value = Number(row[predictedIndex] ?? 0);
                      const diagonal = actualIndex === predictedIndex;
                      return (
                        <td
                          key={predicted}
                          className={
                            diagonal
                              ? "px-3 py-2 text-right font-mono font-semibold text-primary"
                              : "px-3 py-2 text-right font-mono text-foreground"
                          }
                        >
                          {formatInt(value)}
                        </td>
                      );
                    })}
                    <td className="px-4 py-2 text-right font-mono text-muted-foreground">
                      {formatInt(rowTotal)}
                    </td>
                  </tr>
                );
              })}
              <tr className="bg-muted/20">
                <th
                  scope="row"
                  className="sticky left-0 bg-muted/40 px-4 py-2 font-medium text-foreground"
                >
                  Predicted total
                </th>
                {labels.map((predicted, predictedIndex) => {
                  const columnTotal = labels.reduce(
                    (sum, _, actualIndex) =>
                      sum + Number(matrix.matrix[actualIndex]?.[predictedIndex] ?? 0),
                    0,
                  );
                  return (
                    <td
                      key={predicted}
                      className="px-3 py-2 text-right font-mono text-muted-foreground"
                    >
                      {formatInt(columnTotal)}
                    </td>
                  );
                })}
                <td className="px-4 py-2 text-right font-mono font-semibold text-foreground">
                  {formatInt(model.test_rows ?? 0)}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
