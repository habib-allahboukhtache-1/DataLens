"use client";

import type { EChartsCoreOption } from "echarts/core";
import * as React from "react";

import { ErrorState } from "@/components/feedback/states";
import { Skeleton } from "@/components/ui/skeleton";
import type { ColumnProfile, DistributionResponse } from "@/lib/api/profiling";
import { useDistribution } from "@/lib/hooks/use-profiling";
import { cn, formatInt } from "@/lib/utils";

import { Chart } from "./chart";

const BIN_OPTIONS = [10, 20, 50];
const CHART_COLOR = "#635BDB";

function truncate(value: string, max = 28): string {
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

function histogramOption(dist: DistributionResponse): EChartsCoreOption {
  const labels = dist.histogram.map((bin) => bin.lower.toFixed(2));
  return {
    grid: { left: 52, right: 16, top: 20, bottom: 52 },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const list = params as { dataIndex: number }[];
        const bin = dist.histogram[list[0]?.dataIndex ?? 0];
        if (!bin) return "";
        return `${bin.lower.toFixed(3)} – ${bin.upper.toFixed(3)}<br/><b>${formatInt(bin.count)}</b> rows`;
      },
    },
    xAxis: {
      type: "category",
      data: labels,
      axisLabel: { fontSize: 10, rotate: 30 },
      axisTick: { alignWithLabel: true },
    },
    yAxis: { type: "value", minInterval: 1, axisLabel: { fontSize: 10 } },
    series: [
      {
        type: "bar",
        data: dist.histogram.map((bin) => bin.count),
        itemStyle: { color: CHART_COLOR, borderRadius: [2, 2, 0, 0] },
      },
    ],
  };
}

function categoryOption(dist: DistributionResponse): EChartsCoreOption {
  const items = [...dist.categories].reverse();
  return {
    grid: { left: 130, right: 28, top: 16, bottom: 28 },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const list = params as { dataIndex: number }[];
        const item = items[list[0]?.dataIndex ?? 0];
        if (!item) return "";
        return `${item.value}<br/><b>${formatInt(item.count)}</b> rows (${item.percentage.toFixed(2)}%)`;
      },
    },
    xAxis: { type: "value", minInterval: 1, axisLabel: { fontSize: 10 } },
    yAxis: {
      type: "category",
      data: items.map((item) => truncate(item.value)),
      axisLabel: { fontSize: 10 },
    },
    series: [
      {
        type: "bar",
        data: items.map((item) => item.count),
        itemStyle: { color: CHART_COLOR, borderRadius: [0, 2, 2, 0] },
      },
    ],
  };
}

export function DistributionsPanel({
  datasetId,
  columns,
}: {
  datasetId: string;
  columns: ColumnProfile[];
}) {
  const [column, setColumn] = React.useState<string | null>(columns[0]?.name ?? null);
  const [bins, setBins] = React.useState(20);
  const query = useDistribution(datasetId, column, bins);

  const option = React.useMemo(() => {
    if (!query.data) return null;
    return query.data.kind === "numeric"
      ? histogramOption(query.data)
      : categoryOption(query.data);
  }, [query.data]);

  if (columns.length === 0) {
    return <p className="text-sm text-muted-foreground">The dataset has no columns.</p>;
  }

  const dist = query.data;
  const isNumeric = dist?.kind === "numeric";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">
          Column
          <select
            value={column ?? ""}
            onChange={(event) => setColumn(event.target.value)}
            className="h-9 min-w-52 rounded-md border border-border bg-surface px-2.5 text-sm text-foreground shadow-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            {columns.map((item) => (
              <option key={item.name} value={item.name}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        {isNumeric ? (
          <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">
            Bins
            <select
              value={bins}
              onChange={(event) => setBins(Number(event.target.value))}
              className="h-9 rounded-md border border-border bg-surface px-2.5 text-sm text-foreground shadow-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              {BIN_OPTIONS.map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        <span className="ml-auto font-mono text-xs text-muted-foreground">
          {dist
            ? `${formatInt(dist.non_null_values)} of ${formatInt(dist.total_rows)} values · ${formatInt(dist.missing_values)} missing`
            : ""}
        </span>
      </div>

      {query.isPending ? (
        <Skeleton className="h-[300px] w-full" />
      ) : query.isError ? (
        <ErrorState
          title="Could not load the distribution"
          message={query.error instanceof Error ? query.error.message : undefined}
          onRetry={() => void query.refetch()}
        />
      ) : dist && option ? (
        <div
          className={cn(
            "rounded-lg border border-border bg-surface p-4",
            query.isFetching && "opacity-60 transition-opacity",
          )}
        >
          {dist.kind === "unsupported" ? (
            <p className="py-10 text-center text-sm text-muted-foreground">{dist.method}</p>
          ) : (
            <Chart
              option={option}
              height={dist.kind === "categorical" || dist.kind === "boolean" ? 320 : 300}
              ariaLabel={`${dist.kind} distribution of ${dist.column}`}
            />
          )}
          {dist.method ? (
            <p className="mt-2 border-t border-border/60 pt-2 text-xs leading-relaxed text-muted-foreground">
              {dist.method}
            </p>
          ) : null}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">No distribution data.</p>
      )}
    </div>
  );
}
