"use client";

import { ChevronRight, FileSpreadsheet } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import type { DatasetListItem } from "@/lib/api/types";
import { formatBytes, formatDate, formatInt } from "@/lib/utils";

function MetaCell({ label, value }: { label: string; value: string }) {
  return (
    <span className="flex flex-col">
      <span className="text-[11px] uppercase tracking-wide text-muted-foreground">{label}</span>
      <span className="font-mono text-sm text-foreground">{value}</span>
    </span>
  );
}

/** Real dataset rows linked to their detail pages. Purely presentational. */
export function DatasetList({
  datasets,
  hrefSuffix = "",
}: {
  datasets: DatasetListItem[];
  hrefSuffix?: string;
}) {
  return (
    <ul className="divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface shadow-card">
      {datasets.map((dataset) => (
        <li key={dataset.id}>
          <Link
            href={`/datasets/${dataset.id}${hrefSuffix}`}
            className="group flex items-center gap-4 px-4 py-3.5 transition-colors hover:bg-muted/60 sm:px-5"
          >
            <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-accent-soft">
              <FileSpreadsheet className="size-4 text-primary" aria-hidden />
            </span>

            <span className="min-w-0 flex-1">
              <span className="flex min-w-0 items-center gap-2">
                <span className="truncate text-sm font-medium text-foreground group-hover:text-primary">
                  {dataset.original_filename}
                </span>
                {dataset.source_dataset_id ? (
                  <Badge variant="success" className="shrink-0">
                    Cleaned
                  </Badge>
                ) : null}
              </span>
              <span className="mt-0.5 block text-xs text-muted-foreground">
                {dataset.source_dataset_id
                  ? `Generated ${formatDate(dataset.created_at)} from a cleaning pipeline`
                  : `Uploaded ${formatDate(dataset.created_at)}`}
              </span>
            </span>

            <span className="hidden items-center gap-6 md:flex">
              <MetaCell label="Rows" value={formatInt(dataset.row_count)} />
              <MetaCell label="Columns" value={formatInt(dataset.column_count)} />
              <MetaCell label="Size" value={formatBytes(dataset.file_size_bytes)} />
            </span>

            <span className="flex items-center gap-3 md:hidden">
              <span className="font-mono text-xs text-muted-foreground">
                {formatInt(dataset.row_count)} rows
              </span>
            </span>

            <ChevronRight
              className="size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5"
              aria-hidden
            />
          </Link>
        </li>
      ))}
    </ul>
  );
}
