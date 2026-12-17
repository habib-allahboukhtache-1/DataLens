"use client";

import { Search } from "lucide-react";
import * as React from "react";

import { EmptyState } from "@/components/feedback/states";
import { Input } from "@/components/ui/input";
import type { ColumnProfile, ProfileResponse } from "@/lib/api/profiling";
import { cn, formatInt } from "@/lib/utils";

import { KindBadge, MetricRow, formatNumber, formatPercent } from "./shared";

function CategoryBars({
  entries,
}: {
  entries: ColumnProfile["top_categories"];
}) {
  const max = Math.max(...entries.map((entry) => entry.count), 1);
  return (
    <ul className="space-y-2">
      {entries.map((entry) => (
        <li key={entry.value}>
          <div className="flex items-baseline justify-between gap-3 text-sm">
            <span className="truncate text-foreground" title={entry.value}>
              {entry.value}
            </span>
            <span className="shrink-0 font-mono text-xs text-muted-foreground">
              {formatInt(entry.count)} · {formatPercent(entry.percentage)}
            </span>
          </div>
          <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-muted">
            <div
              className="h-full rounded-full bg-primary"
              style={{ width: `${(entry.count / max) * 100}%` }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}

function ColumnDetail({ column }: { column: ColumnProfile }) {
  const nonMissing = column.total_values - column.missing_values;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="break-all font-mono text-base font-semibold text-foreground">
          {column.name}
        </h3>
        <KindBadge kind={column.kind} />
        <span className="rounded-sm border border-border px-1.5 py-0.5 font-mono text-[11px] text-muted-foreground">
          {column.dtype}
        </span>
      </div>

      <div>
        <h4 className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
          Coverage
        </h4>
        <MetricRow label="Total values" value={formatInt(column.total_values)} />
        <MetricRow label="Non-missing" value={formatInt(nonMissing)} />
        <MetricRow
          label="Missing"
          value={`${formatInt(column.missing_values)} (${formatPercent(column.missing_percentage)})`}
        />
        <MetricRow
          label="Unique"
          value={`${formatInt(column.unique_values)} (${formatPercent(column.unique_percentage)} of non-missing)`}
        />
      </div>

      {column.numeric_stats ? (
        <div>
          <h4 className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Numeric statistics
          </h4>
          <div className="grid gap-x-6 sm:grid-cols-2">
            <MetricRow label="Mean" value={formatNumber(column.numeric_stats.mean)} />
            <MetricRow label="Median" value={formatNumber(column.numeric_stats.median)} />
            <MetricRow label="Std (sample)" value={formatNumber(column.numeric_stats.std)} />
            <MetricRow label="Variance" value={formatNumber(column.numeric_stats.variance)} />
            <MetricRow label="Min" value={formatNumber(column.numeric_stats.min)} />
            <MetricRow label="Max" value={formatNumber(column.numeric_stats.max)} />
            <MetricRow label="Q1" value={formatNumber(column.numeric_stats.q1)} />
            <MetricRow label="Q3" value={formatNumber(column.numeric_stats.q3)} />
            <MetricRow label="IQR" value={formatNumber(column.numeric_stats.iqr)} />
            <MetricRow label="Skewness" value={formatNumber(column.numeric_stats.skewness)} />
            <MetricRow label="Zeros" value={formatInt(column.numeric_stats.zero_count)} />
            <MetricRow label="Negatives" value={formatInt(column.numeric_stats.negative_count)} />
          </div>
        </div>
      ) : null}

      {column.boolean_stats ? (
        <div>
          <h4 className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Boolean counts
          </h4>
          <MetricRow label="True" value={formatInt(column.boolean_stats.true_count)} />
          <MetricRow label="False" value={formatInt(column.boolean_stats.false_count)} />
          <MetricRow label="Missing" value={formatInt(column.boolean_stats.missing_count)} />
        </div>
      ) : null}

      {column.datetime_stats ? (
        <div>
          <h4 className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Date / time
          </h4>
          <MetricRow label="Earliest" value={column.datetime_stats.min ?? "—"} />
          <MetricRow label="Latest" value={column.datetime_stats.max ?? "—"} />
          <MetricRow
            label="Range"
            value={
              column.datetime_stats.range_days !== null
                ? `${formatNumber(column.datetime_stats.range_days, 2)} days`
                : "—"
            }
          />
          <MetricRow label="Missing" value={formatInt(column.datetime_stats.missing_count)} />
        </div>
      ) : null}

      {column.kind === "categorical" ? (
        <div>
          <h4 className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Most frequent values
          </h4>
          {column.top_categories.length ? (
            <CategoryBars entries={column.top_categories} />
          ) : (
            <p className="text-sm text-muted-foreground">No non-missing values.</p>
          )}
        </div>
      ) : null}

      {column.kind === "unsupported" ? (
        <p className="rounded-md border border-border bg-muted/40 px-3 py-2.5 text-sm text-muted-foreground">
          This column type is not analysed yet. It is reported for completeness
          but excluded from statistics.
        </p>
      ) : null}
    </div>
  );
}

export function ColumnsPanel({ profile }: { profile: ProfileResponse }) {
  const [query, setQuery] = React.useState("");
  const [selectedName, setSelectedName] = React.useState<string | null>(
    profile.columns[0]?.name ?? null,
  );

  const filtered = React.useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return profile.columns;
    return profile.columns.filter((column) => column.name.toLowerCase().includes(needle));
  }, [profile.columns, query]);

  const selected =
    profile.columns.find((column) => column.name === selectedName) ?? null;

  if (profile.columns.length === 0) {
    return <EmptyState title="No columns" description="The dataset has no columns." />;
  }

  return (
    <div className="grid gap-5 lg:grid-cols-[280px_1fr]">
      <div className="flex flex-col rounded-lg border border-border bg-surface">
        <div className="border-b border-border p-3">
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden
            />
            <Input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search columns…"
              aria-label="Search columns"
              className="pl-8"
            />
          </div>
        </div>
        <ul className="max-h-[560px] flex-1 overflow-y-auto p-1.5" aria-label="Columns">
          {filtered.map((column) => {
            const active = column.name === selectedName;
            return (
              <li key={column.name}>
                <button
                  type="button"
                  onClick={() => setSelectedName(column.name)}
                  aria-pressed={active}
                  className={cn(
                    "flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-sm transition-colors",
                    active
                      ? "bg-accent-soft font-medium text-primary"
                      : "text-foreground hover:bg-muted",
                  )}
                >
                  <span className="min-w-0 flex-1 truncate font-mono" title={column.name}>
                    {column.name}
                  </span>
                  {column.missing_values > 0 ? (
                    <span
                      className="shrink-0 rounded-sm bg-warning/10 px-1 py-0.5 text-[10px] font-medium text-warning"
                      title={`${formatInt(column.missing_values)} missing values`}
                    >
                      {formatPercent(column.missing_percentage)}
                    </span>
                  ) : null}
                  <span className="shrink-0 text-[10px] uppercase tracking-wide text-muted-foreground">
                    {column.kind}
                  </span>
                </button>
              </li>
            );
          })}
          {filtered.length === 0 ? (
            <li className="px-3 py-6 text-center text-sm text-muted-foreground">
              No columns match “{query.trim()}”.
            </li>
          ) : null}
        </ul>
      </div>

      <div className="min-w-0 rounded-lg border border-border bg-surface p-5">
        {selected ? (
          <ColumnDetail column={selected} />
        ) : (
          <p className="text-sm text-muted-foreground">Select a column to inspect it.</p>
        )}
      </div>
    </div>
  );
}
