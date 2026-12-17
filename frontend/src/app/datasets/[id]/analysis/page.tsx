"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";

import { AnalysisWorkspace } from "@/components/analysis/analysis-workspace";
import { ErrorState } from "@/components/feedback/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import { useDataset } from "@/lib/hooks/use-datasets";
import { formatInt } from "@/lib/utils";

export default function DatasetAnalysisPage() {
  const params = useParams<{ id: string }>();
  const datasetId = params.id;
  const datasetQuery = useDataset(datasetId);

  if (datasetQuery.isPending) {
    return (
      <div className="space-y-5" aria-label="Loading analysis">
        <Skeleton className="h-8 w-72" />
        <Skeleton className="h-10 w-full max-w-xl" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (datasetQuery.isError || !datasetQuery.data) {
    const notFound =
      datasetQuery.error instanceof ApiError && datasetQuery.error.status === 404;
    return (
      <ErrorState
        title={notFound ? "Dataset not found" : "Could not load dataset"}
        message={
          notFound
            ? "This dataset does not exist or may have been removed."
            : datasetQuery.error instanceof Error
              ? datasetQuery.error.message
              : undefined
        }
        onRetry={notFound ? undefined : () => void datasetQuery.refetch()}
      />
    );
  }

  const dataset = datasetQuery.data;

  return (
    <>
      <div className="mb-5">
        <Button asChild variant="ghost" size="sm" className="-ml-2 px-2">
          <Link href={`/datasets/${dataset.id}`}>
            <ArrowLeft aria-hidden />
            Dataset details
          </Link>
        </Button>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h1 className="break-all text-xl font-semibold tracking-tight text-foreground sm:text-2xl">
            {dataset.original_filename}
          </h1>
          <Badge variant="secondary" className="font-mono font-normal">
            CSV
          </Badge>
        </div>
        <p className="mt-1 text-sm text-muted-foreground">
          Analysis workspace · {formatInt(dataset.row_count)} rows ×{" "}
          {formatInt(dataset.column_count)} columns
        </p>
      </div>

      <AnalysisWorkspace datasetId={datasetId} />
    </>
  );
}
