"use client";

import { AlertTriangle, Info } from "lucide-react";

import { ErrorState } from "@/components/feedback/states";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useQuality } from "@/lib/hooks/use-profiling";
import { formatInt } from "@/lib/utils";

import { StatTile, formatNumber, formatPercent } from "./shared";

export function QualityPanel({ datasetId }: { datasetId: string }) {
  const query = useQuality(datasetId);

  if (query.isPending) {
    return (
      <div className="space-y-4" aria-label="Loading quality report">
        <div className="grid gap-3 sm:grid-cols-4">
          <Skeleton className="h-[76px] w-full" />
          <Skeleton className="h-[76px] w-full" />
          <Skeleton className="h-[76px] w-full" />
          <Skeleton className="h-[76px] w-full" />
        </div>
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (query.isError) {
    return (
      <ErrorState
        title="Could not load the quality report"
        message={query.error instanceof Error ? query.error.message : undefined}
        onRetry={() => void query.refetch()}
      />
    );
  }

  const report = query.data;

  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatTile
          label="Missing cells"
          value={formatInt(report.total_missing_cells)}
          hint={`${formatPercent(report.missing_percentage)} of all cells`}
        />
        <StatTile
          label="Duplicate rows"
          value={report.duplicate_rows === null ? "n/a" : formatInt(report.duplicate_rows)}
          hint="Exact matches across all columns"
        />
        <StatTile
          label="Constant columns"
          value={formatInt(report.constant_columns.length)}
          hint="Single distinct value"
        />
        <StatTile
          label="Outlier candidates"
          value={formatInt(report.outlier_candidates.length)}
          hint="Columns flagged by IQR rule"
        />
      </div>

      <section aria-labelledby="quality-issues-heading">
        <h3 id="quality-issues-heading" className="mb-3 text-sm font-semibold tracking-tight">
          Indicators
        </h3>
        {report.issues.length === 0 ? (
          <p className="rounded-md border border-border bg-surface px-4 py-6 text-center text-sm text-muted-foreground">
            No quality indicators were detected in this dataset.
          </p>
        ) : (
          <ul className="space-y-2.5">
            {report.issues.map((issue, index) => (
              <li
                key={`${issue.code}-${issue.column ?? "dataset"}-${index}`}
                className="rounded-md border border-border bg-surface px-4 py-3"
              >
                <div className="flex flex-wrap items-center gap-2">
                  {issue.severity === "warning" ? (
                    <AlertTriangle className="size-4 shrink-0 text-warning" aria-hidden />
                  ) : (
                    <Info className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                  )}
                  <span className="text-sm font-medium text-foreground">{issue.message}</span>
                  <Badge
                    variant={issue.severity === "warning" ? "success" : "outline"}
                    className={
                      issue.severity === "warning"
                        ? "bg-warning/10 text-warning"
                        : undefined
                    }
                  >
                    {issue.severity}
                  </Badge>
                  <code className="ml-auto font-mono text-[11px] text-muted-foreground">
                    {issue.code}
                  </code>
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                  {issue.method}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>

      {report.columns_with_missing.length > 0 ? (
        <section aria-labelledby="missing-by-column-heading">
          <h3
            id="missing-by-column-heading"
            className="mb-3 text-sm font-semibold tracking-tight"
          >
            Missing values by column
          </h3>
          <div className="overflow-x-auto rounded-lg border border-border bg-surface">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border bg-muted/60 text-xs uppercase tracking-wide text-muted-foreground">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">Column</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Missing</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Share</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70">
                {report.columns_with_missing.map((item) => (
                  <tr key={item.column}>
                    <td className="px-3 py-2 font-mono">{item.column}</td>
                    <td className="px-3 py-2 text-right font-mono">{formatInt(item.missing_values)}</td>
                    <td className="px-3 py-2 text-right font-mono">
                      {formatPercent(item.missing_percentage)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {report.outlier_candidates.length > 0 ? (
        <section aria-labelledby="outliers-heading">
          <h3 id="outliers-heading" className="mb-3 text-sm font-semibold tracking-tight">
            Outlier candidates (Tukey IQR rule)
          </h3>
          <div className="overflow-x-auto rounded-lg border border-border bg-surface">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border bg-muted/60 text-xs uppercase tracking-wide text-muted-foreground">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">Column</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Candidates</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Share</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Lower fence</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Upper fence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70">
                {report.outlier_candidates.map((item) => (
                  <tr key={item.column}>
                    <td className="px-3 py-2 font-mono">{item.column}</td>
                    <td className="px-3 py-2 text-right font-mono">{formatInt(item.outlier_count)}</td>
                    <td className="px-3 py-2 text-right font-mono">
                      {formatPercent(item.outlier_percentage)}
                    </td>
                    <td className="px-3 py-2 text-right font-mono">
                      {formatNumber(item.lower_fence)}
                    </td>
                    <td className="px-3 py-2 text-right font-mono">
                      {formatNumber(item.upper_fence)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            Fences are Q1 − 1.5×IQR and Q3 + 1.5×IQR. Flagged values are
            statistical candidates, not confirmed errors.
          </p>
        </section>
      ) : null}
    </div>
  );
}
