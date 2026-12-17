"use client";

import { Search, Table2, Upload } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { DatasetList } from "@/components/datasets/dataset-list";
import { ErrorState, EmptyState } from "@/components/feedback/states";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useDatasets } from "@/lib/hooks/use-datasets";
import type { DatasetListItem } from "@/lib/api/types";
import { cn } from "@/lib/utils";

type SortKey = "newest" | "oldest" | "name" | "rows";

const SORT_OPTIONS: { value: SortKey; label: string }[] = [
  { value: "newest", label: "Newest first" },
  { value: "oldest", label: "Oldest first" },
  { value: "name", label: "Name (A–Z)" },
  { value: "rows", label: "Most rows" },
];

function sortDatasets(datasets: DatasetListItem[], sort: SortKey): DatasetListItem[] {
  const copy = [...datasets];
  switch (sort) {
    case "oldest":
      return copy.reverse();
    case "name":
      return copy.sort((a, b) => a.original_filename.localeCompare(b.original_filename));
    case "rows":
      return copy.sort((a, b) => b.row_count - a.row_count);
    case "newest":
    default:
      return copy; // backend already returns newest first
  }
}

const selectClassName = cn(
  "h-9 rounded-md border border-border bg-surface px-2.5 text-sm shadow-card",
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-1",
);

export default function DatasetsPage() {
  const { data: datasets, isPending, isError, error, refetch } = useDatasets();
  const [query, setQuery] = React.useState("");
  const [sort, setSort] = React.useState<SortKey>("newest");

  const visible = React.useMemo(() => {
    if (!datasets) return [];
    const needle = query.trim().toLowerCase();
    const filtered = needle
      ? datasets.filter((d) => d.original_filename.toLowerCase().includes(needle))
      : datasets;
    return sortDatasets(filtered, sort);
  }, [datasets, query, sort]);

  return (
    <>
      <PageHeader
        title="Datasets"
        description="All CSV datasets stored in this workspace. Select one to inspect its schema and preview its rows."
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
        <div className="space-y-3" aria-label="Loading datasets">
          <Skeleton className="h-10 w-full max-w-sm" />
          <Skeleton className="h-56 w-full" />
        </div>
      ) : isError ? (
        <ErrorState
          title="Could not load datasets"
          message={error instanceof Error ? error.message : "The dataset list could not be loaded."}
          onRetry={() => void refetch()}
        />
      ) : datasets.length === 0 ? (
        <EmptyState
          icon={Table2}
          title="No datasets uploaded yet"
          description="Upload a CSV file and it will appear here with its row count, column count and file size."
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
        <>
          <div className="mb-4 flex flex-wrap items-center gap-3">
            <div className="relative w-full max-w-xs">
              <Search
                className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
                aria-hidden
              />
              <Input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search by filename…"
                aria-label="Search datasets by filename"
                className="pl-8"
              />
            </div>
            <label className="flex items-center gap-2 text-sm text-muted-foreground">
              Sort
              <select
                value={sort}
                onChange={(event) => setSort(event.target.value as SortKey)}
                className={selectClassName}
                aria-label="Sort datasets"
              >
                {SORT_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <span className="ml-auto font-mono text-xs text-muted-foreground">
              {visible.length} of {datasets.length}
            </span>
          </div>

          {visible.length === 0 ? (
            <EmptyState
              icon={Search}
              title="No datasets match your search"
              description={`Nothing is named “${query.trim()}”. Try a different search term.`}
              action={
                <Button type="button" variant="outline" size="sm" onClick={() => setQuery("")}>
                  Clear search
                </Button>
              }
            />
          ) : (
            <DatasetList datasets={visible} />
          )}
        </>
      )}
    </>
  );
}
