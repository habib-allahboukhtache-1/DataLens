"use client";

import type { EChartsCoreOption } from "echarts/core";
import * as React from "react";

import { EmptyState, ErrorState } from "@/components/feedback/states";
import { Skeleton } from "@/components/ui/skeleton";
import { useCorrelations } from "@/lib/hooks/use-profiling";
import { cn } from "@/lib/utils";

import { Chart } from "./chart";

type Method = "pearson" | "spearman";

const HEATMAP_COLORS = ["#DC2626", "#F1F5F9", "#635BDB"];

function heatmapOption(
  columns: string[],
  matrix: (number | null)[][],
  method: Method,
): EChartsCoreOption {
  const cells: [number, number, number][] = [];
  matrix.forEach((row, rowIndex) => {
    row.forEach((value, columnIndex) => {
      if (value !== null) cells.push([columnIndex, rowIndex, value]);
    });
  });

  return {
    grid: { left: 90, right: 24, top: 20, bottom: 110 },
    tooltip: {
      position: "top",
      formatter: (params: unknown) => {
        const point = params as { value: [number, number, number] };
        const [x, y, value] = point.value;
        return `${columns[y]} × ${columns[x]}<br/>${method} r = <b>${value.toFixed(3)}</b>`;
      },
    },
    xAxis: {
      type: "category",
      data: columns,
      axisLabel: { rotate: 40, fontSize: 10 },
      splitArea: { show: true },
    },
    yAxis: {
      type: "category",
      data: columns,
      axisLabel: { fontSize: 10 },
      splitArea: { show: true },
    },
    visualMap: {
      min: -1,
      max: 1,
      calculable: true,
      orient: "horizontal",
      left: "center",
      bottom: 0,
      precision: 1,
      inRange: { color: HEATMAP_COLORS },
      text: ["+1 (positive)", "−1 (negative)"],
      textStyle: { fontSize: 10 },
    },
    series: [
      {
        type: "heatmap",
        data: cells,
        label: {
          show: columns.length <= 12,
          fontSize: 9,
          formatter: (params: unknown) =>
            ((params as { value: [number, number, number] }).value[2] ?? 0).toFixed(2),
        },
        itemStyle: { borderColor: "#FFFFFF", borderWidth: 1 },
        emphasis: {
          itemStyle: { shadowBlur: 6, shadowColor: "rgba(17, 24, 39, 0.3)" },
        },
      },
    ],
  };
}

export function CorrelationsPanel({ datasetId }: { datasetId: string }) {
  const query = useCorrelations(datasetId);
  const [method, setMethod] = React.useState<Method>("pearson");

  if (query.isPending) {
    return <Skeleton className="h-[420px] w-full" />;
  }
  if (query.isError) {
    return (
      <ErrorState
        title="Could not load correlations"
        message={query.error instanceof Error ? query.error.message : undefined}
        onRetry={() => void query.refetch()}
      />
    );
  }

  const data = query.data;
  if (data.columns.length < 2) {
    return (
      <EmptyState
        title="Not enough numeric columns"
        description="Correlation needs at least two numeric columns. This dataset has fewer."
      />
    );
  }

  const matrix = method === "pearson" ? data.pearson : data.spearman;
  const option = heatmapOption(data.columns, matrix, method);
  const height = Math.min(760, Math.max(360, data.columns.length * 34 + 190));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <div
          className="inline-flex rounded-md border border-border bg-surface p-0.5"
          role="group"
          aria-label="Correlation method"
        >
          {(["pearson", "spearman"] as const).map((value) => (
            <button
              key={value}
              type="button"
              onClick={() => setMethod(value)}
              aria-pressed={method === value}
              className={cn(
                "rounded px-3 py-1 text-sm capitalize transition-colors",
                method === value
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {value}
            </button>
          ))}
        </div>
        <span className="font-mono text-xs text-muted-foreground">
          {data.columns.length} numeric columns · min {data.min_pair_observations} pair observations
        </span>
        {data.truncated ? (
          <span className="text-xs text-warning">
            Showing the first 50 numeric columns only.
          </span>
        ) : null}
      </div>

      <div className="rounded-lg border border-border bg-surface p-4">
        <Chart
          option={option}
          height={height}
          ariaLabel={`${method} correlation heatmap for ${data.columns.join(", ")}`}
        />
        <p className="mt-2 border-t border-border/60 pt-2 text-xs leading-relaxed text-muted-foreground">
          {data.method_notes}
        </p>
      </div>
    </div>
  );
}
