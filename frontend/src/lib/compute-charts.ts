import type { EChartsCoreOption } from "echarts/core";

import type { BenchmarkSuiteResult } from "@/lib/api/compute";

/** Grouped bar chart of median total time per backend for each workload size. */
export function benchmarkMedianOption(
  result: BenchmarkSuiteResult,
): EChartsCoreOption | null {
  const workloads = result.workloads.filter(
    (workload) => workload.median_ms.cpu != null || workload.median_ms.gpu != null,
  );
  if (workloads.length === 0) return null;
  const categories = workloads.map((workload) => `${workload.rows.toLocaleString("en-US")} rows`);
  const hasGpu = workloads.some((workload) => workload.median_ms.gpu != null);
  const series = [
    {
      name: "CPU",
      type: "bar",
      barMaxWidth: 36,
      itemStyle: { color: "#64748B", borderRadius: [2, 2, 0, 0] },
      data: workloads.map((workload) => workload.median_ms.cpu ?? null),
    },
  ];
  if (hasGpu) {
    series.push({
      name: "GPU",
      type: "bar",
      barMaxWidth: 36,
      itemStyle: { color: "#635BDB", borderRadius: [2, 2, 0, 0] },
      data: workloads.map((workload) => workload.median_ms.gpu ?? null),
    });
  }
  return {
    grid: { left: 56, right: 18, top: 36, bottom: 32 },
    legend: {
      top: 0,
      textStyle: { fontSize: 10, color: "#52627A" },
      itemWidth: 10,
      itemHeight: 10,
    },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const list = params as { dataIndex: number; seriesName: string; value: number | null }[];
        const workload = workloads[list[0]?.dataIndex ?? 0];
        if (!workload) return "";
        const lines = list
          .filter((item) => item.value !== null)
          .map((item) => `${item.seriesName}: <b>${Number(item.value).toFixed(1)} ms</b>`)
          .join("<br/>");
        return `${workload.label}<br/>${lines}`;
      },
    },
    xAxis: {
      type: "category",
      data: categories,
      axisLabel: { fontSize: 10, color: "#52627A" },
      axisTick: { alignWithLabel: true },
    },
    yAxis: {
      type: "value",
      name: "median ms",
      nameTextStyle: { fontSize: 10, color: "#52627A" },
      axisLabel: { fontSize: 10, color: "#52627A" },
      splitLine: { lineStyle: { color: "#E2E8F0" } },
    },
    series,
  };
}
