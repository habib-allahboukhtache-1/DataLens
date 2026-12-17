"use client";

import { Upload, Wand2 } from "lucide-react";
import Link from "next/link";

import { DatasetList } from "@/components/datasets/dataset-list";
import { EmptyState, ErrorState } from "@/components/feedback/states";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useDatasets } from "@/lib/hooks/use-datasets";

export default function CleaningIndexPage() {
  const { data: datasets, isPending, isError, error, refetch } = useDatasets();

  return (
    <>
      <PageHeader
        title="Cleaning Studio"
        description="Choose a dataset to open its cleaning workspace: build a validated pipeline, preview exact changes and apply it to generate a new cleaned dataset."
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
          icon={Wand2}
          title="Nothing to clean yet"
          description="Upload a CSV dataset first, then open it here to build and preview cleaning pipelines."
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
        <DatasetList datasets={datasets} hrefSuffix="/cleaning" />
      )}
    </>
  );
}
