import type { EChartsCoreOption } from "echarts/core";

import type {
  ComparisonRow,
  ErrorDistribution,
  MetricSpec,
  ModelOut,
} from "@/lib/api/ml";
import {
  METRIC_FALLBACK_LABELS,
  formatMetricValue,
  formatNumber,
  metricLabel,
} from "@/lib/ml";

/** Chart option builders using only real backend values. */

const COLOR_PRIMARY = "#635BDB";
const COLOR_PRIMARY_SOFT = "#A5A0F0";
const COLOR_SUCCESS = "#16A37A";
const COLOR_ERROR = "#DC2626";
const COLOR_WARNING = "#D97706";
const COLOR_SLATE = "#64748B";
const AXIS_LABEL = { fontSize: 10, color: "#52627A" };

function truncate(value: string, max = 22): string {
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

/** Ranked horizontal bars for the selected comparison metric. */
export function comparisonBarOption(
  rows: ComparisonRow[],
  primaryMetric: string,
  specs?: MetricSpec[],
): EChartsCoreOption | null {
  const scored = rows
    .filter((row) => row.value !== null && row.status === "succeeded")
    .sort((a, b) => (a.rank ?? Number.MAX_SAFE_INTEGER) - (b.rank ?? Number.MAX_SAFE_INTEGER));
  if (scored.length === 0) return null;
  // Reverse so rank 1 appears at the top of the horizontal category axis.
  const ordered = [...scored].reverse();
  const label = metricLabel(primaryMetric, specs);
  return {
    grid: { left: 148, right: 42, top: 16, bottom: 28 },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const list = params as { dataIndex: number }[];
        const row = ordered[list[0]?.dataIndex ?? 0];
        if (!row) return "";
        return `${row.display_name}<br/><b>${label}: ${formatMetricValue(primaryMetric, row.value)}</b>`;
      },
    },
    xAxis: {
      type: "value",
      axisLabel: AXIS_LABEL,
      splitLine: { lineStyle: { color: "#E2E8F0" } },
    },
    yAxis: {
      type: "category",
      data: ordered.map((row) => truncate(row.display_name)),
      axisLabel: AXIS_LABEL,
    },
    series: [
      {
        type: "bar",
        data: ordered.map((row) => ({
          value: row.value,
          itemStyle: {
            color: row.rank === 1 ? COLOR_PRIMARY : COLOR_PRIMARY_SOFT,
            borderRadius: [0, 3, 3, 0],
          },
        })),
        label: {
          show: true,
          position: "right",
          fontSize: 10,
          color: "#111827",
          formatter: (params: { value?: unknown }) =>
            formatMetricValue(primaryMetric, typeof params.value === "number" ? params.value : null),
        },
      },
    ],
  };
}

/** Training duration per attempted model. */
export function durationBarOption(rows: ComparisonRow[]): EChartsCoreOption | null {
  const measured = rows.filter((row) => row.duration_ms !== null);
  if (measured.length === 0) return null;
  const ordered = [...measured].reverse();
  return {
    grid: { left: 148, right: 36, top: 16, bottom: 28 },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const list = params as { dataIndex: number }[];
        const row = ordered[list[0]?.dataIndex ?? 0];
        if (!row) return "";
        return `${row.display_name}<br/><b>Training time: ${formatNumber(row.duration_ms, 2)} ms</b>`;
      },
    },
    xAxis: {
      type: "value",
      axisLabel: { ...AXIS_LABEL, formatter: "{value} ms" },
      splitLine: { lineStyle: { color: "#E2E8F0" } },
    },
    yAxis: {
      type: "category",
      data: ordered.map((row) => truncate(row.display_name)),
      axisLabel: AXIS_LABEL,
    },
    series: [
      {
        type: "bar",
        data: ordered.map((row) => ({
          value: row.duration_ms,
          itemStyle: {
            color: row.status === "succeeded" ? COLOR_SLATE : COLOR_WARNING,
            borderRadius: [0, 3, 3, 0],
          },
        })),
      },
    ],
  };
}

const CLASSIFICATION_METRIC_ORDER = [
  "accuracy",
  "precision_macro",
  "recall_macro",
  "f1_macro",
  "precision_weighted",
  "recall_weighted",
  "f1_weighted",
];

export function classificationMetricsBarOption(model: ModelOut): EChartsCoreOption | null {
  if (!model.metrics) return null;
  const keys = CLASSIFICATION_METRIC_ORDER.filter((key) => key in (model.metrics ?? {}));
  if (keys.length === 0) return null;
  return {
    grid: { left: 52, right: 16, top: 20, bottom: 62 },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const list = params as { dataIndex: number }[];
        const key = keys[list[0]?.dataIndex ?? 0];
        if (!key) return "";
        return `${METRIC_FALLBACK_LABELS[key] ?? key}<br/><b>${formatMetricValue(key, model.metrics?.[key])}</b>`;
      },
    },
    xAxis: {
      type: "category",
      data: keys.map((key) => METRIC_FALLBACK_LABELS[key] ?? key),
      axisLabel: { fontSize: 10, rotate: 28 },
      axisTick: { alignWithLabel: true },
    },
    yAxis: {
      type: "value",
      min: 0,
      max: 1,
      axisLabel: AXIS_LABEL,
      splitLine: { lineStyle: { color: "#E2E8F0" } },
    },
    series: [
      {
        type: "bar",
        data: keys.map((key) => model.metrics?.[key] ?? null),
        itemStyle: { color: COLOR_PRIMARY, borderRadius: [2, 2, 0, 0] },
        barMaxWidth: 42,
      },
    ],
  };
}

/** Confusion-matrix heatmap: rows are actual classes, columns predicted. */
export function confusionHeatmapOption(
  matrix: number[][],
  labels: string[],
): EChartsCoreOption | null {
  if (labels.length === 0) return null;
  const max = Math.max(1, ...matrix.flat());
  const data: [number, number, number][] = [];
  labels.forEach((_, actualIndex) => {
    labels.forEach((__, predictedIndex) => {
      data.push([predictedIndex, actualIndex, matrix[actualIndex]?.[predictedIndex] ?? 0]);
    });
  });
  const shortLabels = labels.map((label) => truncate(label, 14));
  return {
    grid: { left: 96, right: 32, top: 36, bottom: 78 },
    tooltip: {
      position: "top",
      formatter: (params: unknown) => {
        const item = params as { value?: [number, number, number] };
        const [predictedIndex, actualIndex, count] = item.value ?? [0, 0, 0];
        return `Actual: <b>${labels[actualIndex] ?? ""}</b><br/>Predicted: <b>${
          labels[predictedIndex] ?? ""
        }</b><br/>Rows: <b>${count}</b>`;
      },
    },
    xAxis: {
      type: "category",
      name: "Predicted",
      nameLocation: "middle",
      nameGap: 42,
      data: shortLabels,
      axisLabel: { fontSize: 10, rotate: labels.length > 4 ? 30 : 0 },
      splitArea: { show: true },
    },
    yAxis: {
      type: "category",
      name: "Actual",
      nameLocation: "middle",
      nameGap: 68,
      data: shortLabels,
      axisLabel: { fontSize: 10 },
      splitArea: { show: true },
    },
    visualMap: {
      min: 0,
      max,
      calculable: false,
      orient: "horizontal",
      left: "center",
      bottom: 0,
      itemWidth: 10,
      itemHeight: 90,
      textStyle: { fontSize: 10, color: "#52627A" },
      inRange: { color: ["#F1F5F9", "#C7C4F5", "#635BDB"] },
    },
    series: [
      {
        type: "heatmap",
        data,
        label: { show: true, fontSize: 10, color: "#111827" },
        emphasis: { itemStyle: { shadowBlur: 6, shadowColor: "rgba(17,24,39,0.2)" } },
      },
    ],
  };
}

/** Error distribution chart for classification (class errors) or regression (residuals). */
export function errorDistributionOption(
  distribution: ErrorDistribution | null,
  taskType: "classification" | "regression",
): EChartsCoreOption | null {
  if (!distribution) return null;
  if (distribution.kind === "residual_histogram") {
    const counts = distribution.counts;
    if (counts.length === 0) return null;
    const labels = counts.map((_, index) => {
      const lower = distribution.edges[index];
      const upper = distribution.edges[index + 1];
      if (lower === undefined || upper === undefined) return "";
      return `${formatNumber(lower, 2)}…${formatNumber(upper, 2)}`;
    });
    return {
      grid: { left: 48, right: 18, top: 20, bottom: 72 },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (params: unknown) => {
          const list = params as { dataIndex: number }[];
          const index = list[0]?.dataIndex ?? 0;
          const lower = distribution.edges[index];
          const upper = distribution.edges[index + 1];
          return `Residual ${
            lower !== undefined && upper !== undefined
              ? `${formatNumber(lower, 3)} to ${formatNumber(upper, 3)}`
              : ""
          }<br/><b>${counts[index] ?? 0}</b> rows`;
        },
      },
      xAxis: {
        type: "category",
        name: "Residual (actual − predicted)",
        nameLocation: "middle",
        nameGap: 48,
        data: labels,
        axisLabel: { fontSize: 9, rotate: labels.length > 8 ? 35 : 0 },
        axisTick: { alignWithLabel: true },
      },
      yAxis: {
        type: "value",
        minInterval: 1,
        axisLabel: AXIS_LABEL,
        splitLine: { lineStyle: { color: "#E2E8F0" } },
      },
      series: [
        {
          type: "bar",
          data: counts,
          itemStyle: { color: COLOR_PRIMARY, borderRadius: [2, 2, 0, 0] },
        },
      ],
    };
  }

  if (distribution.labels.length === 0) return null;
  const correct = distribution.counts.map((count, index) => count - (distribution.misclassified[index] ?? 0));
  return {
    grid: { left: 52, right: 18, top: 30, bottom: 48 },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const list = params as { dataIndex: number; seriesName: string; value: number }[];
        const index = list[0]?.dataIndex ?? 0;
        const total = distribution.counts[index] ?? 0;
        const wrong = distribution.misclassified[index] ?? 0;
        return `<b>${distribution.labels[index]}</b><br/>Rows: ${total}<br/>Correct: ${
          total - wrong
        }<br/>Misclassified: ${wrong}`;
      },
    },
    legend: {
      top: 0,
      textStyle: { fontSize: 10, color: "#52627A" },
      itemWidth: 10,
      itemHeight: 10,
    },
    xAxis: {
      type: "category",
      data: distribution.labels.map((label) => truncate(label)),
      axisLabel: AXIS_LABEL,
      axisTick: { alignWithLabel: true },
    },
    yAxis: {
      type: "value",
      minInterval: 1,
      axisLabel: AXIS_LABEL,
      splitLine: { lineStyle: { color: "#E2E8F0" } },
    },
    series: [
      {
        name: "Correct",
        type: "bar",
        stack: "rows",
        data: correct,
        itemStyle: { color: COLOR_SUCCESS },
        barMaxWidth: 42,
      },
      {
        name: "Misclassified",
        type: "bar",
        stack: "rows",
        data: distribution.misclassified,
        itemStyle: { color: COLOR_ERROR, borderRadius: [2, 2, 0, 0] },
        barMaxWidth: 42,
      },
    ],
  };
}

export const CHART_COLORS = {
  primary: COLOR_PRIMARY,
  success: COLOR_SUCCESS,
  error: COLOR_ERROR,
  warning: COLOR_WARNING,
  slate: COLOR_SLATE,
};

export { metricLabel };
