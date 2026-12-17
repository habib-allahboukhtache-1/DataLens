"use client";

import { BarChart3, Check, FileSpreadsheet, Upload } from "lucide-react";
import Link from "next/link";

import { EmptyState, ErrorState } from "@/components/feedback/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { DatasetDetail, DatasetListItem } from "@/lib/api/types";
import { dtypeLabel } from "@/lib/ml";
import { cn, formatBytes, formatDate, formatInt } from "@/lib/utils";

export function StepDataset({
  datasets,
  isPending,
  isError,
  errorMessage,
  onRetry,
  selectedId,
  onSelect,
  detail,
  detailLoading,
  detailError,
  onRetryDetail,
}: {
  datasets: DatasetListItem[];
  isPending: boolean;
  isError: boolean;
  errorMessage?: string;
  onRetry: () => void;
  selectedId: string;
  onSelect: (id: string) => void;
  detail: DatasetDetail | null | undefined;
  detailLoading: boolean;
  detailError?: string;
  onRetryDetail: () => void;
}) {
  if (isPending) {
    return (
      <div className="space-y-3" aria-label="Loading datasets">
        <Skeleton className="h-[86px] w-full" />
        <Skeleton className="h-[86px] w-full" />
        <Skeleton className="h-[86px] w-full" />
      </div>
    );
  }

  if (isError) {
    return (
      <ErrorState
        title="Could not load datasets"
        message={errorMessage}
        onRetry={onRetry}
      />
    );
  }

  if (datasets.length === 0) {
    return (
      <EmptyState
        icon={FileSpreadsheet}
        title="No datasets yet"
        description="Upload a CSV dataset before creating a machine learning experiment. Uploaded datasets and cleaned datasets both work."
        action={
          <Button asChild>
            <Link href="/datasets/new">
              <Upload aria-hidden />
              Upload a CSV
            </Link>
          </Button>
        }
      />
    );
  }

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-sm font-semibold tracking-tight">Choose a dataset</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Training reads a snapshot of the stored CSV. The original dataset and its file are
          never modified.
        </p>
      </div>

      <ul className="space-y-2" role="radiogroup" aria-label="Datasets">
        {datasets.map((dataset) => {
          const selected = dataset.id === selectedId;
          return (
            <li key={dataset.id}>
              <button
                type="button"
                role="radio"
                aria-checked={selected}
                onClick={() => onSelect(dataset.id)}
                className={cn(
                  "flex w-full items-center gap-3.5 rounded-lg border px-4 py-3 text-left transition-colors",
                  selected
                    ? "border-primary bg-accent-soft shadow-card"
                    : "border-border bg-surface hover:border-primary/30 hover:bg-muted/40",
                )}
              >
                <span
                  className={cn(
                    "flex size-9 shrink-0 items-center justify-center rounded-md",
                    selected ? "bg-primary text-primary-foreground" : "bg-muted text-primary",
                  )}
                >
                  {selected ? (
                    <Check className="size-4" aria-hidden />
                  ) : (
                    <FileSpreadsheet className="size-4" aria-hidden />
                  )}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="truncate text-sm font-medium text-foreground">
                      {dataset.original_filename}
                    </span>
                    {dataset.source_dataset_id ? (
                      <Badge variant="success">Cleaned</Badge>
                    ) : null}
                  </span>
                  <span className="mt-0.5 block text-xs text-muted-foreground">
                    {formatInt(dataset.row_count)} rows × {formatInt(dataset.column_count)}{" "}
                    columns · {formatBytes(dataset.file_size_bytes)} · uploaded{" "}
                    {formatDate(dataset.created_at)}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>

      {selectedId ? (
        detailLoading ? (
          <Skeleton className="h-32 w-full" />
        ) : detailError ? (
          <ErrorState
            title="Could not load dataset columns"
            message={detailError}
            onRetry={onRetryDetail}
          />
        ) : detail ? (
          <div className="rounded-lg border border-border bg-surface p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold tracking-tight">Dataset schema</h3>
                <p className="mt-0.5 text-xs text-muted-foreground">
                  {formatInt(detail.row_count)} rows · {formatInt(detail.columns.length)}{" "}
                  columns available as target or features
                </p>
              </div>
              <Button asChild variant="ghost" size="sm">
                <Link href={`/datasets/${detail.id}/analysis`}>
                  <BarChart3 aria-hidden />
                  Open dataset analysis
                </Link>
              </Button>
            </div>
            <ul className="mt-3 flex flex-wrap gap-2">
              {detail.columns.map((column) => (
                <li
                  key={column.name}
                  className="flex items-center gap-2 rounded-md border border-border bg-muted/40 px-2.5 py-1.5"
                >
                  <code className="font-mono text-xs text-foreground">{column.name}</code>
                  <span className="text-[10px] uppercase tracking-wide text-muted-foreground">
                    {dtypeLabel(column.dtype)}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        ) : null
      ) : (
        <p className="rounded-md border border-dashed border-border px-4 py-3 text-sm text-muted-foreground">
          Select a dataset above to inspect its columns and continue.
        </p>
      )}
    </div>
  );
}
