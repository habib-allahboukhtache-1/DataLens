"use client";

import type { ProfileResponse } from "@/lib/api/profiling";
import { formatBytes, formatInt } from "@/lib/utils";

import { KindBadge, StatTile, formatPercent } from "./shared";

export function OverviewPanel({ profile }: { profile: ProfileResponse }) {
  const overview = profile.overview;
  const totalCells = overview.rows * overview.columns;
  const typeEntries = Object.entries(overview.type_distribution).sort(
    (a, b) => b[1] - a[1],
  );

  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatTile label="Rows" value={formatInt(overview.rows)} />
        <StatTile label="Columns" value={formatInt(overview.columns)} />
        <StatTile
          label="Memory estimate"
          value={formatBytes(overview.memory_estimate_bytes)}
          hint="Parsed in-memory size"
        />
        <StatTile
          label="File size"
          value={formatBytes(overview.file_size_bytes)}
          hint="Original CSV on disk"
        />
        <StatTile
          label="Missing cells"
          value={formatInt(overview.total_missing_cells)}
          hint={
            totalCells
              ? `${formatPercent((overview.total_missing_cells / totalCells) * 100)} of cells`
              : "No cells"
          }
        />
        <StatTile
          label="Duplicate rows"
          value={overview.duplicate_rows === null ? "n/a" : formatInt(overview.duplicate_rows)}
          hint="Identical across all columns"
        />
        <StatTile
          label="Columns with missing"
          value={formatInt(overview.columns_with_missing)}
        />
        <StatTile
          label="Distinct types"
          value={formatInt(typeEntries.length)}
          hint="Semantic column kinds"
        />
      </div>

      <section aria-labelledby="type-distribution-heading">
        <h3 id="type-distribution-heading" className="mb-3 text-sm font-semibold tracking-tight">
          Column type distribution
        </h3>
        {typeEntries.length === 0 ? (
          <p className="text-sm text-muted-foreground">No columns detected.</p>
        ) : (
          <ul className="flex flex-wrap gap-2">
            {typeEntries.map(([kind, count]) => (
              <li
                key={kind}
                className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-1.5"
              >
                <KindBadge kind={kind as never} />
                <span className="font-mono text-sm text-foreground">{formatInt(count)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <p className="rounded-md border border-border bg-muted/40 px-3.5 py-2.5 text-xs leading-relaxed text-muted-foreground">
        The memory estimate reflects the parsed dataframe held by the backend
        (including inferred types), not the CSV file size. Missing cells count
        null values and NaN in float columns. Duplicate rows are exact matches
        across every column.
      </p>
    </div>
  );
}
