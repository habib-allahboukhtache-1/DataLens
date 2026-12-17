"use client";

import { ArrowRight, Database, FileSpreadsheet, Rows3, Upload } from "lucide-react";
import Link from "next/link";

import { DatasetList } from "@/components/datasets/dataset-list";
import { ErrorState, EmptyState } from "@/components/feedback/states";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useDatasets } from "@/lib/hooks/use-datasets";
import { formatBytes, formatInt } from "@/lib/utils";

function StatCard({
  icon: Icon,
  label,
  value,
  hint,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  value: string;
  hint: string;
}) {
  return (
    <Card>
      <CardContent className="flex items-start gap-3.5 p-5">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-accent-soft">
          <Icon className="size-4 text-primary" aria-hidden />
        </span>
        <span className="min-w-0">
          <span className="block text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
            {label}
          </span>
          <span className="mt-0.5 block font-mono text-2xl font-semibold tracking-tight text-foreground">
            {value}
          </span>
          <span className="mt-0.5 block text-xs text-muted-foreground">{hint}</span>
        </span>
      </CardContent>
    </Card>
  );
}

export default function OverviewPage() {
  const { data: datasets, isPending, isError, error, refetch } = useDatasets();

  const totalRows = datasets?.reduce((sum, d) => sum + d.row_count, 0) ?? 0;
  const totalBytes = datasets?.reduce((sum, d) => sum + d.file_size_bytes, 0) ?? 0;
  const recent = datasets?.slice(0, 5) ?? [];

  return (
    <>
      <PageHeader
        title="Welcome to DataWorkbench"
        description="Your workspace at a glance. Upload a CSV dataset to start exploring, profiling and analysis."
        actions={
          <Button asChild>
            <Link href="/datasets/new">
              <Upload aria-hidden />
              Upload dataset
            </Link>
          </Button>
        }
      />

      {isPending ? (
        <div className="space-y-6" aria-label="Loading overview">
          <div className="grid gap-4 sm:grid-cols-3">
            <Skeleton className="h-[104px] w-full" />
            <Skeleton className="h-[104px] w-full" />
            <Skeleton className="h-[104px] w-full" />
          </div>
          <Skeleton className="h-64 w-full" />
        </div>
      ) : isError ? (
        <ErrorState
          title="Could not load your workspace"
          message={
            error instanceof Error
              ? error.message
              : "The dataset list could not be loaded."
          }
          onRetry={() => void refetch()}
        />
      ) : datasets.length === 0 ? (
        <EmptyState
          icon={FileSpreadsheet}
          title="No datasets yet"
          description="Upload your first CSV file to see it listed here and available for exploration. DataWorkbench currently supports CSV uploads."
          action={
            <Button asChild>
              <Link href="/datasets/new">
                <Upload aria-hidden />
                Upload your first dataset
              </Link>
            </Button>
          }
        />
      ) : (
        <div className="space-y-8">
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard
              icon={Database}
              label="Datasets"
              value={formatInt(datasets.length)}
              hint="Stored in this workspace"
            />
            <StatCard
              icon={Rows3}
              label="Rows ingested"
              value={formatInt(totalRows)}
              hint="Across all uploaded datasets"
            />
            <StatCard
              icon={FileSpreadsheet}
              label="Storage used"
              value={formatBytes(totalBytes)}
              hint="Original files, stored unchanged"
            />
          </div>

          <section aria-labelledby="recent-datasets-heading">
            <div className="mb-3 flex items-center justify-between">
              <h2 id="recent-datasets-heading" className="text-base font-semibold tracking-tight">
                Recent datasets
              </h2>
              <Button asChild variant="ghost" size="sm">
                <Link href="/datasets">
                  View all
                  <ArrowRight aria-hidden />
                </Link>
              </Button>
            </div>
            <DatasetList datasets={recent} />
          </section>
        </div>
      )}
    </>
  );
}
