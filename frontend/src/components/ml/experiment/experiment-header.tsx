"use client";

import { ArrowLeft, BarChart3, Loader2, Play, RefreshCw } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import type { ExperimentDetail } from "@/lib/api/ml";
import { formatTimestamp, runActionLabel } from "@/lib/ml";

import { StatusBadge, TaskBadge } from "../status-badge";

export function ExperimentHeader({
  experiment,
  datasetName,
  onRun,
  running,
  runError,
}: {
  experiment: ExperimentDetail;
  datasetName?: string;
  onRun: () => void;
  running: boolean;
  runError: string | null;
}) {
  const actionLabel = runActionLabel(experiment.status);
  const isRetry = experiment.status === "failed";
  const meta: { label: string; value: React.ReactNode }[] = [
    {
      label: "Dataset",
      value: (
        <Link
          href={`/datasets/${experiment.dataset_id}/analysis`}
          className="text-primary underline-offset-2 hover:underline"
        >
          {datasetName ?? `${experiment.dataset_id.slice(0, 8)}…`}
        </Link>
      ),
    },
    {
      label: "Target",
      value: <code className="font-mono">{experiment.target_column}</code>,
    },
    {
      label: "Features",
      value: `${experiment.feature_columns.length} column${
        experiment.feature_columns.length === 1 ? "" : "s"
      }`,
    },
    { label: "Models", value: `${experiment.model_count} configured` },
    { label: "Created", value: formatTimestamp(experiment.created_at) },
    {
      label: "Completed",
      value: formatTimestamp(experiment.completed_at),
    },
  ];

  return (
    <div className="mb-6">
      <Button asChild variant="ghost" size="sm" className="-ml-2 px-2">
        <Link href="/ml">
          <ArrowLeft aria-hidden />
          ML Laboratory
        </Link>
      </Button>

      <div className="mt-2 flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight text-foreground sm:text-2xl">
              {experiment.name}
            </h1>
            <TaskBadge taskType={experiment.task_type} />
            <StatusBadge status={experiment.status} />
          </div>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
            {experiment.task_type === "classification"
              ? "Supervised classification experiment"
              : "Supervised regression experiment"}{" "}
            · test-set metrics are reported on held-out rows only.
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <Button asChild variant="outline" size="sm">
            <Link href={`/datasets/${experiment.dataset_id}/analysis`}>
              <BarChart3 aria-hidden />
              Dataset analysis
            </Link>
          </Button>
          {actionLabel ? (
            <Button type="button" size="sm" onClick={onRun} disabled={running}>
              {running ? (
                <Loader2 className="animate-spin" aria-hidden />
              ) : isRetry ? (
                <RefreshCw aria-hidden />
              ) : (
                <Play aria-hidden />
              )}
              {running
                ? isRetry
                  ? "Retrying…"
                  : "Starting…"
                : actionLabel}
            </Button>
          ) : null}
        </div>
      </div>

      {runError ? (
        <div
          role="alert"
          className="mt-4 rounded-md border border-error/30 bg-error/5 px-3.5 py-2.5 text-sm text-error"
        >
          {runError}
        </div>
      ) : null}

      <dl className="mt-4 grid grid-cols-2 gap-x-5 gap-y-2.5 rounded-lg border border-border bg-surface px-4 py-3 shadow-card sm:grid-cols-3 lg:grid-cols-6">
        {meta.map((item) => (
          <div key={item.label} className="min-w-0">
            <dt className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
              {item.label}
            </dt>
            <dd className="mt-0.5 truncate text-xs text-foreground" title={String(item.label)}>
              {item.value}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
