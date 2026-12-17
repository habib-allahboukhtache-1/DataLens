"use client";

import { useParams } from "next/navigation";

import { CleaningWorkspace } from "@/components/cleaning/cleaning-workspace";
import { ErrorState } from "@/components/feedback/states";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import { useDataset } from "@/lib/hooks/use-datasets";

export default function DatasetCleaningPage() {
  const params = useParams<{ id: string }>();
  const datasetId = params.id;
  const datasetQuery = useDataset(datasetId);

  if (datasetQuery.isPending) {
    return (
      <div className="space-y-5" aria-label="Loading cleaning studio">
        <Skeleton className="h-8 w-72" />
        <Skeleton className="h-10 w-full max-w-xl" />
        <div className="grid gap-5 lg:grid-cols-[272px_minmax(0,1fr)]">
          <Skeleton className="h-[420px] w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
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

  return <CleaningWorkspace dataset={datasetQuery.data} />;
}
