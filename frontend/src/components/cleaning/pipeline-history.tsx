"use client";

import { ArrowRight, Download, ExternalLink, History } from "lucide-react";
import Link from "next/link";

import { ErrorState } from "@/components/feedback/states";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { datasetDownloadUrl } from "@/lib/api/datasets";
import type { SpecMap } from "@/lib/cleaning";
import { useDatasetPipelines } from "@/lib/hooks/use-cleaning";
import { cn, formatDate, formatInt } from "@/lib/utils";

/** Persisted pipeline runs for a dataset, with links to generated outputs. */
export function PipelineHistory({
  datasetId,
  specMap,
}: {
  datasetId: string;
  specMap: SpecMap;
}) {
  const query = useDatasetPipelines(datasetId);

  return (
    <section aria-labelledby="history-heading">
      <div className="rounded-lg border border-border bg-surface shadow-card">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3.5 sm:px-5">
          <div className="flex items-center gap-2">
            <History className="size-4 text-muted-foreground" aria-hidden />
            <h2 id="history-heading" className="text-base font-semibold tracking-tight">
              Pipeline history
            </h2>
          </div>
          <span className="text-[11px] text-muted-foreground">
            Stored runs for this source dataset
          </span>
        </div>

        <div className="p-4 sm:p-5">
          {query.isPending ? (
            <div className="space-y-3" aria-label="Loading pipeline history">
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
            </div>
          ) : query.isError ? (
            <ErrorState
              title="Could not load pipeline history"
              message={query.error instanceof Error ? query.error.message : undefined}
              onRetry={() => void query.refetch()}
            />
          ) : query.data.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No pipelines have been applied to this dataset yet. Applying a pipeline creates a
              new cleaned dataset and stores its definition here for reproducibility.
            </p>
          ) : (
            <ul className="divide-y divide-border overflow-hidden rounded-md border border-border">
              {query.data.map((pipeline) => {
                const succeeded = pipeline.status === "succeeded";
                const opLabels = pipeline.operations
                  .map((op) => specMap[op.type]?.label ?? op.type)
                  .join(" → ");
                return (
                  <li key={pipeline.id} className="px-3.5 py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge
                        variant={succeeded ? "success" : "secondary"}
                        className={cn(
                          !succeeded && "border-transparent bg-error/10 text-error",
                        )}
                      >
                        {succeeded ? "Succeeded" : "Failed"}
                      </Badge>
                      <span className="text-sm font-medium text-foreground">
                        {formatInt(pipeline.operations.length)} operation
                        {pipeline.operations.length === 1 ? "" : "s"}
                      </span>
                      <span className="font-mono text-[11px] text-muted-foreground">
                        {pipeline.id.slice(0, 8)}…
                      </span>
                      <span className="ml-auto text-xs text-muted-foreground">
                        {formatDate(pipeline.executed_at ?? pipeline.created_at)}
                      </span>
                    </div>
                    {opLabels ? (
                      <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">{opLabels}</p>
                    ) : null}
                    {succeeded && pipeline.result_dataset_id ? (
                      <p className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
                        <span className="text-muted-foreground">
                          Generated{" "}
                          <span className="font-mono">
                            {pipeline.result_dataset_id.slice(0, 8)}…
                          </span>
                        </span>
                        <Link
                          href={`/datasets/${pipeline.result_dataset_id}`}
                          className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
                        >
                          Open dataset
                          <ArrowRight className="size-3" aria-hidden />
                        </Link>
                        <Link
                          href={`/datasets/${pipeline.result_dataset_id}/analysis`}
                          className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
                        >
                          Open analysis
                          <ExternalLink className="size-3" aria-hidden />
                        </Link>
                        <a
                          href={datasetDownloadUrl(pipeline.result_dataset_id)}
                          download
                          className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
                        >
                          <Download className="size-3" aria-hidden />
                          CSV
                        </a>
                      </p>
                    ) : null}
                    {!succeeded && pipeline.error ? (
                      <p className="mt-1.5 break-words text-xs text-error">{pipeline.error}</p>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}
