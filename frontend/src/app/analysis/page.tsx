"use client";

import { Upload } from "lucide-react";
import Link from "next/link";

import { DatasetList } from "@/components/datasets/dataset-list";
import { EmptyState, ErrorState } from "@/components/feedback/states";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useDatasets } from "@/lib/hooks/use-datasets";

export default function AnalysisIndexPage() {
  const { data: datasets, isPending, isError, error, refetch } = useDatasets();

  return (
    <>
      <PageHeader
        title="Analysis"
        description="Choose a dataset to open its analysis workspace: column statistics, data quality, distributions and correlations."
        actions={
          <Button asChild variant="outline">
            <Link href="/datasets/new">
              <Upload aria-hidden />
              Upload dataset
            </Link>
          </Button>
        }
      />

      {isPending ? (
        <Skeleton className="h-56 w-full" />
      ) : isError ? (
        <ErrorState
          title="Could not load datasets"
          message={error instanceof Error ? error.message : undefined}
          onRetry={() => void refetch()}
        />
      ) : datasets.length === 0 ? (
        <EmptyState
          title="Nothing to analyse yet"
          description="Upload a CSV dataset first, then open it here to see its statistical profile."
          action={
            <Button asChild>
              <Link href="/datasets/new">
                <Upload aria-hidden />
                Upload a CSV
              </Link>
            </Button>
          }
        />
      ) : (
        <DatasetList datasets={datasets} hrefSuffix="/analysis" />
      )}
    </>
  );
}
