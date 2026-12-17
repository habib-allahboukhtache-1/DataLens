"use client";

import { ChevronLeft, ChevronRight, Loader2 } from "lucide-react";
import * as React from "react";

import { Chart } from "@/components/analysis/chart";
import { StatTile } from "@/components/analysis/shared";
import { EmptyState, ErrorState } from "@/components/feedback/states";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api/client";
import type { ModelOut, PredictionStats, TaskType } from "@/lib/api/ml";
import { useMlPredictions } from "@/lib/hooks/use-ml";
import {
  asErrorDistribution,
  formatMetricValue,
  formatNumber,
  formatProbability,
  formatSigned,
  topProbabilities,
} from "@/lib/ml";
import { errorDistributionOption } from "@/lib/ml-charts";
import { cn, formatInt } from "@/lib/utils";

const PAGE_SIZES = [10, 25, 50, 100];

function rowTone(correct: boolean | null): string {
  if (correct === null) return "";
  return correct ? "" : "bg-error/5";
}

export function PredictionsPanel({
  experimentId,
  model,
  taskType,
}: {
  experimentId: string;
  model: ModelOut | undefined;
  taskType: TaskType;
}) {
  const [page, setPage] = React.useState(1);
  const [pageSize, setPageSize] = React.useState(25);
  const [onlyIncorrect, setOnlyIncorrect] = React.useState(false);

  const query = React.useMemo(
    () =>
      model
        ? { modelId: model.model_id, page, pageSize, onlyIncorrect: taskType === "classification" && onlyIncorrect }
        : null,
    [model, page, pageSize, onlyIncorrect, taskType],
  );
  const predictionsQuery = useMlPredictions(experimentId, query);

  const distribution = React.useMemo(
    () => asErrorDistribution(predictionsQuery.data?.error_distribution),
    [predictionsQuery.data?.error_distribution],
  );
  const distributionOption = React.useMemo(
    () => errorDistributionOption(distribution, taskType),
    [distribution, taskType],
  );

  if (!model) {
    return (
      <EmptyState
        title="No trained model selected"
        description="Select a succeeded model to inspect its held-out test predictions."
      />
    );
  }

  if (predictionsQuery.isPending) {
    return (
      <div className="space-y-4" aria-label="Loading predictions">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="h-[76px] animate-pulse rounded-md bg-muted" />
          <div className="h-[76px] animate-pulse rounded-md bg-muted" />
          <div className="h-[76px] animate-pulse rounded-md bg-muted" />
          <div className="h-[76px] animate-pulse rounded-md bg-muted" />
        </div>
        <div className="h-64 animate-pulse rounded-lg bg-muted" />
      </div>
    );
  }

  if (predictionsQuery.isError) {
    const error = predictionsQuery.error;
    const artifactUnavailable = error instanceof ApiError && error.code === "artifact_unavailable";
    return (
      <ErrorState
        title={artifactUnavailable ? "Prediction artifact unavailable" : "Could not load predictions"}
        message={
          artifactUnavailable
            ? `${error.message} Predictions are stored as artifacts outside SQLite, so a missing or corrupted file cannot be reconstructed without retraining.`
            : error instanceof Error
              ? error.message
              : "The predictions request failed."
        }
        onRetry={() => void predictionsQuery.refetch()}
      />
    );
  }

  const data = predictionsQuery.data;
  if (!data || data.model_id !== model.model_id) {
    return (
      <div className="space-y-4" aria-label="Loading predictions for the selected model">
        <div className="h-64 animate-pulse rounded-lg bg-muted" />
      </div>
    );
  }

  const stats = data.stats;
  const isClassification = data.task_type === "classification";
  const updating = predictionsQuery.isFetching;
  const totalPages = data.total_pages;
  const pageNumber = data.page;

  const resetPage = () => setPage(1);

  const statsTiles = isClassification
    ? (() => {
        const typed = stats as Extract<PredictionStats, { accuracy: number | null }>;
        return [
          {
            label: "Test rows",
            value: formatInt(typed.total),
            hint: "All held-out rows (unfiltered)",
            mono: true,
          },
          {
            label: "Correct",
            value: formatInt(typed.correct),
            hint: `${formatInt(typed.incorrect)} incorrect`,
            mono: true,
          },
          {
            label: "Incorrect",
            value: formatInt(typed.incorrect),
            hint: "Misclassified test rows",
            mono: true,
          },
          {
            label: "Accuracy",
            value: formatMetricValue("accuracy", typed.accuracy),
            hint: "Held-out test set",
            mono: true,
          },
        ];
      })()
    : (() => {
        const typed = stats as Extract<PredictionStats, { mean_absolute_error: number | null }>;
        return [
          {
            label: "Test rows",
            value: formatInt(typed.total),
            hint: "All held-out rows (unfiltered)",
            mono: true,
          },
          {
            label: "Mean |error|",
            value: formatNumber(typed.mean_absolute_error, 4),
            hint: "Absolute residual average",
            mono: true,
          },
          {
            label: "Max |error|",
            value: formatNumber(typed.max_absolute_error, 4),
            hint: "Largest absolute residual",
            mono: true,
          },
          {
            label: "Mean residual",
            value: formatSigned(typed.mean_residual, 4),
            hint: "Actual − predicted",
            mono: true,
          },
        ];
      })();

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4 shadow-card sm:flex-row sm:flex-wrap sm:items-end sm:justify-between">
        <div>
          <h2 className="text-base font-semibold tracking-tight">{data.display_name}</h2>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Held-out test predictions for target{" "}
            <code className="font-mono text-foreground">{data.target_column}</code> ·{" "}
            {formatInt(data.total)} rows total. Only one page of rows is loaded per request.
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          {isClassification ? (
            <label className="flex cursor-pointer items-center gap-2 pb-1.5 text-sm text-foreground">
              <input
                type="checkbox"
                checked={onlyIncorrect}
                onChange={(event) => {
                  setOnlyIncorrect(event.target.checked);
                  resetPage();
                }}
                className="size-4 accent-[var(--color-primary)]"
              />
              Show incorrect only
            </label>
          ) : null}
          <div className="space-y-1">
            <label
              htmlFor="predictions-page-size"
              className="block text-[10px] font-medium uppercase tracking-wide text-muted-foreground"
            >
              Rows per page
            </label>
            <select
              id="predictions-page-size"
              value={pageSize}
              onChange={(event) => {
                setPageSize(Number(event.target.value));
                resetPage();
              }}
              className="h-9 rounded-md border border-border bg-surface px-3 text-sm text-foreground shadow-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              {PAGE_SIZES.map((size) => (
                <option key={size} value={size}>
                  {size} rows
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {statsTiles.map((tile) => (
          <StatTile
            key={tile.label}
            label={tile.label}
            value={tile.value}
            hint={tile.hint}
          />
        ))}
      </div>

      {distributionOption ? (
        <section
          aria-labelledby="predictions-distribution-heading"
          className="rounded-lg border border-border bg-surface p-4 shadow-card"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <h3 id="predictions-distribution-heading" className="text-sm font-semibold tracking-tight">
                {isClassification ? "Correct vs misclassified rows by class" : "Residual distribution"}
              </h3>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {isClassification
                  ? "Computed over the full held-out test set, not just the visible page."
                  : "Residual = actual − predicted over the full held-out test set."}
              </p>
            </div>
          </div>
          <div className="mt-3">
            <Chart
              option={distributionOption}
              height={280}
              ariaLabel={
                isClassification
                  ? `Correct and misclassified rows per class for ${data.display_name}`
                  : `Residual distribution for ${data.display_name}`
              }
            />
          </div>
        </section>
      ) : null}

      <div className="overflow-hidden rounded-lg border border-border bg-surface shadow-card">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
          <div>
            <h3 className="text-sm font-semibold tracking-tight">Prediction rows</h3>
            <p className="mt-0.5 text-xs text-muted-foreground">
              {formatInt(data.filtered_total)} matching{" "}
              {data.filtered_total === 1 ? "row" : "rows"}
              {data.only_incorrect ? " (incorrect only)" : ""}
              {updating ? (
                <span className="ml-2 inline-flex items-center gap-1 text-primary">
                  <Loader2 className="size-3 animate-spin" aria-hidden />
                  Updating…
                </span>
              ) : null}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setPage(Math.max(1, pageNumber - 1))}
              disabled={updating || totalPages === 0 || pageNumber <= 1}
              aria-label="Previous page"
            >
              <ChevronLeft aria-hidden />
              Previous
            </Button>
            <span className="min-w-[92px] text-center font-mono text-xs text-muted-foreground">
              {totalPages === 0 ? "Page 0 of 0" : `Page ${pageNumber} of ${totalPages}`}
            </span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setPage(Math.min(Math.max(totalPages, 1), pageNumber + 1))}
              disabled={updating || totalPages === 0 || pageNumber >= totalPages}
              aria-label="Next page"
            >
              Next
              <ChevronRight aria-hidden />
            </Button>
          </div>
        </div>

        {data.rows.length === 0 ? (
          <div className="px-4 py-10 text-center text-sm text-muted-foreground">
            {data.total === 0
              ? "This model has no stored test predictions."
              : data.only_incorrect
                ? "No incorrect predictions on the held-out test set — every row was classified correctly."
                : "No prediction rows matched the current filter."}
          </div>
        ) : isClassification ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] border-collapse text-left text-xs">
              <caption className="sr-only">
                Paginated held-out test predictions for {data.display_name}
              </caption>
              <thead className="bg-muted/50 text-[10px] uppercase tracking-wide text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-2 font-medium">
                    Test index
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Actual
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Predicted
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Correct
                  </th>
                  <th scope="col" className="px-4 py-2 font-medium">
                    Probabilities
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70">
                {data.rows.map((row) => {
                  const top = topProbabilities(row.probabilities, 2);
                  return (
                    <tr key={row.index} className={cn(rowTone(row.correct))}>
                      <td className="px-4 py-2 font-mono text-muted-foreground">#{row.index}</td>
                      <td className="px-3 py-2 font-mono text-foreground">{String(row.actual)}</td>
                      <td className="px-3 py-2 font-mono font-medium text-foreground">
                        {String(row.predicted)}
                      </td>
                      <td className="px-3 py-2">
                        <span
                          className={cn(
                            "inline-flex rounded-full border px-2 py-0.5 text-[10px] font-medium",
                            row.correct
                              ? "border-success/20 bg-success/10 text-success"
                              : "border-error/20 bg-error/10 text-error",
                          )}
                        >
                          {row.correct ? "Correct" : "Incorrect"}
                        </span>
                      </td>
                      <td className="px-4 py-2">
                        {top.length > 0 ? (
                          <span
                            className="flex flex-wrap gap-x-3 gap-y-0.5 font-mono text-[11px] text-muted-foreground"
                            title={Object.entries(row.probabilities ?? {})
                              .sort((a, b) => b[1] - a[1])
                              .map(([label, value]) => `${label}: ${formatProbability(value)}`)
                              .join(" · ")}
                          >
                            {top.map(([label, value]) => (
                              <span key={label}>
                                <span className="text-foreground">{label}</span>{" "}
                                {formatProbability(value)}
                              </span>
                            ))}
                          </span>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] border-collapse text-left text-xs">
              <caption className="sr-only">
                Paginated held-out test predictions for {data.display_name}
              </caption>
              <thead className="bg-muted/50 text-[10px] uppercase tracking-wide text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-2 font-medium">
                    Test index
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">
                    Actual
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">
                    Predicted
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">
                    Residual
                  </th>
                  <th scope="col" className="px-4 py-2 text-right font-medium">
                    |Error|
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70">
                {data.rows.map((row) => (
                  <tr key={row.index}>
                    <td className="px-4 py-2 font-mono text-muted-foreground">#{row.index}</td>
                    <td className="px-3 py-2 text-right font-mono text-foreground">
                      {formatNumber(Number(row.actual), 4)}
                    </td>
                    <td className="px-3 py-2 text-right font-mono text-foreground">
                      {formatNumber(Number(row.predicted), 4)}
                    </td>
                    <td
                      className={cn(
                        "px-3 py-2 text-right font-mono",
                        row.residual !== null && row.residual > 0
                          ? "text-warning"
                          : "text-foreground",
                      )}
                    >
                      {formatSigned(row.residual, 4)}
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-muted-foreground">
                      {formatNumber(row.abs_error, 4)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-4 py-2.5 text-[11px] text-muted-foreground">
          <span>
            Showing {data.rows.length === 0 ? 0 : (pageNumber - 1) * data.page_size + 1}–
            {data.rows.length === 0
              ? 0
              : Math.min(pageNumber * data.page_size, data.filtered_total)}{" "}
            of {formatInt(data.filtered_total)} rows
          </span>
          <span>Full test predictions stay on the server; only this page is sent to the browser.</span>
        </div>
      </div>
    </div>
  );
}
