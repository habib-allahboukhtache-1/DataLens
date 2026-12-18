"use client";

import {
  ArrowLeft,
  BarChart3,
  Bot,
  ChevronLeft,
  ChevronRight,
  Columns3,
  Download,
  FileSpreadsheet,
  FlaskConical,
  Rows3,
  Wand2,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";

import { PreviewTable } from "@/components/datasets/preview-table";
import { ErrorState } from "@/components/feedback/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import { datasetDownloadUrl } from "@/lib/api/datasets";
import { useDataset, useDatasetPreview } from "@/lib/hooks/use-datasets";
import { formatBytes, formatDate, formatInt } from "@/lib/utils";

const PAGE_SIZE = 25;

function MetaCard({
  icon: Icon,
  label,
  value,
  sub,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  value: string;
  sub?: string;
}) {
  return (
    <Card>
      <CardContent className="flex items-start gap-3 p-4">
        <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-accent-soft">
          <Icon className="size-4 text-primary" aria-hidden />
        </span>
        <span className="min-w-0">
          <span className="block text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
            {label}
          </span>
          <span className="mt-0.5 block truncate font-mono text-base font-semibold text-foreground">
            {value}
          </span>
          {sub ? <span className="block text-xs text-muted-foreground">{sub}</span> : null}
        </span>
      </CardContent>
    </Card>
  );
}

export default function DatasetDetailPage() {
  const params = useParams<{ id: string }>();
  const datasetId = params.id;

  const [page, setPage] = React.useState(0);
  const offset = page * PAGE_SIZE;

  const datasetQuery = useDataset(datasetId);
  const previewQuery = useDatasetPreview(datasetId, offset, PAGE_SIZE);
  const parentQuery = useDataset(datasetQuery.data?.source_dataset_id ?? "");

  const dataset = datasetQuery.data;
  const preview = previewQuery.data;
  const totalRows = preview?.total_rows ?? dataset?.row_count ?? 0;
  const totalPages = Math.max(1, Math.ceil(totalRows / PAGE_SIZE));
  const rangeStart = totalRows === 0 ? 0 : offset + 1;
  const rangeEnd = Math.min(offset + PAGE_SIZE, totalRows);

  if (datasetQuery.isPending) {
    return (
      <div className="space-y-6" aria-label="Loading dataset">
        <Skeleton className="h-8 w-64" />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Skeleton className="h-[76px] w-full" />
          <Skeleton className="h-[76px] w-full" />
          <Skeleton className="h-[76px] w-full" />
          <Skeleton className="h-[76px] w-full" />
        </div>
        <Skeleton className="h-72 w-full" />
      </div>
    );
  }

  if (datasetQuery.isError || !dataset) {
    const notFound = datasetQuery.error instanceof ApiError && datasetQuery.error.status === 404;
    return (
      <ErrorState
        title={notFound ? "Dataset not found" : "Could not load dataset"}
        message={
          notFound
            ? "This dataset does not exist or may have been removed."
            : datasetQuery.error instanceof Error
              ? datasetQuery.error.message
              : "The dataset could not be loaded."
        }
        onRetry={notFound ? undefined : () => void datasetQuery.refetch()}
      />
    );
  }

  return (
    <>
      <div className="mb-5">
        <Button asChild variant="ghost" size="sm" className="-ml-2 px-2">
          <Link href="/datasets">
            <ArrowLeft aria-hidden />
            All datasets
          </Link>
        </Button>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h1 className="break-all text-xl font-semibold tracking-tight text-foreground sm:text-2xl">
            {dataset.original_filename}
          </h1>
          <Badge variant="secondary" className="font-mono font-normal">
            CSV
          </Badge>
          {dataset.source_dataset_id ? <Badge variant="success">Cleaned dataset</Badge> : null}
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <Button asChild variant="outline" size="sm">
              <a href={datasetDownloadUrl(dataset.id)} download>
                <Download aria-hidden />
                Download CSV
              </a>
            </Button>
            <Button asChild variant="outline" size="sm">
              <Link href={`/datasets/${dataset.id}/cleaning`}>
                <Wand2 aria-hidden />
                Clean dataset
              </Link>
            </Button>
            <Button asChild variant="outline" size="sm">
              <Link href={`/ml/new?dataset=${encodeURIComponent(dataset.id)}`}>
                <FlaskConical aria-hidden />
                Train ML model
              </Link>
            </Button>
            <Button asChild variant="outline" size="sm">
              <Link href={`/assistant?dataset=${encodeURIComponent(dataset.id)}`}>
                <Bot aria-hidden />
                Ask assistant
              </Link>
            </Button>
            <Button asChild size="sm">
              <Link href={`/datasets/${dataset.id}/analysis`}>
                <BarChart3 aria-hidden />
                Open analysis
              </Link>
            </Button>
          </div>
        </div>
        {dataset.source_dataset_id ? (
          <p className="mt-1 text-sm text-muted-foreground">
            Generated {formatDate(dataset.created_at)} by a cleaning pipeline from{" "}
            <Link
              href={`/datasets/${dataset.source_dataset_id}`}
              className="font-medium text-primary hover:underline"
            >
              {parentQuery.data?.original_filename ??
                `${dataset.source_dataset_id.slice(0, 8)}…`}
            </Link>{" "}
            · the source dataset and its file remain unchanged
          </p>
        ) : (
          <p className="mt-1 text-sm text-muted-foreground">
            Uploaded {formatDate(dataset.created_at)} · stored unchanged under a generated ID
          </p>
        )}
      </div>

      {dataset.source_dataset_id ? (
        <div className="mb-8 flex flex-wrap items-center gap-3 rounded-lg border border-primary/20 bg-accent-soft px-4 py-3 text-sm">
          <Wand2 className="size-4 shrink-0 text-primary" aria-hidden />
          <p className="min-w-0 flex-1 text-foreground">
            This cleaned dataset was generated by the Cleaning Studio. The parent dataset stays
            available and unchanged, and this dataset can be profiled, analysed or cleaned again.
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <Button asChild variant="outline" size="sm">
              <Link href={`/datasets/${dataset.source_dataset_id}`}>View source dataset</Link>
            </Button>
            {dataset.source_pipeline_id ? (
              <span className="font-mono text-[11px] text-muted-foreground">
                pipeline {dataset.source_pipeline_id.slice(0, 8)}…
              </span>
            ) : null}
          </div>
        </div>
      ) : null}

      <div className="mb-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetaCard icon={Rows3} label="Rows" value={formatInt(dataset.row_count)} />
        <MetaCard icon={Columns3} label="Columns" value={formatInt(dataset.column_count)} />
        <MetaCard icon={FileSpreadsheet} label="File size" value={formatBytes(dataset.file_size_bytes)} />
        <MetaCard
          icon={FileSpreadsheet}
          label="Dataset ID"
          value={dataset.id.slice(0, 8) + "…"}
          sub={dataset.id}
        />
      </div>

      <section aria-labelledby="schema-heading" className="mb-8">
        <h2 id="schema-heading" className="mb-3 text-base font-semibold tracking-tight">
          Schema
        </h2>
        <Card>
          <CardContent className="p-0">
            <ul className="divide-y divide-border/70">
              {dataset.columns.map((column) => (
                <li key={column.name} className="flex items-center justify-between gap-4 px-4 py-2.5">
                  <code className="min-w-0 truncate font-mono text-sm text-foreground">
                    {column.name}
                  </code>
                  <Badge variant="secondary" className="shrink-0 font-mono font-normal">
                    {column.dtype}
                  </Badge>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </section>

      <section aria-labelledby="preview-heading">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <h2 id="preview-heading" className="text-base font-semibold tracking-tight">
            Data preview
          </h2>
          <span className="font-mono text-xs text-muted-foreground">
            {totalRows === 0
              ? "0 rows"
              : `${formatInt(rangeStart)}–${formatInt(rangeEnd)} of ${formatInt(totalRows)} rows`}
          </span>
        </div>

        {previewQuery.isError ? (
          <ErrorState
            title="Could not load preview"
            message={
              previewQuery.error instanceof Error
                ? previewQuery.error.message
                : "The preview could not be loaded."
            }
            onRetry={() => void previewQuery.refetch()}
          />
        ) : previewQuery.isPending && !preview ? (
          <Skeleton className="h-64 w-full" />
        ) : preview ? (
          <>
            <div className={previewQuery.isFetching ? "opacity-60 transition-opacity" : undefined}>
              <PreviewTable columns={preview.columns} rows={preview.rows} />
            </div>

            <div className="mt-4 flex items-center justify-between">
              <span className="font-mono text-xs text-muted-foreground">
                Page {page + 1} of {totalPages}
              </span>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={page <= 0 || previewQuery.isFetching}
                  onClick={() => setPage((p) => Math.max(0, p - 1))}
                >
                  <ChevronLeft aria-hidden />
                  Previous
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={page + 1 >= totalPages || previewQuery.isFetching}
                  onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
                >
                  Next
                  <ChevronRight aria-hidden />
                </Button>
              </div>
            </div>
          </>
        ) : null}
      </section>
    </>
  );
}
