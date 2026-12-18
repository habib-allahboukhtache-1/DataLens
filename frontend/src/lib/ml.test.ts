import { describe, expect, it } from "vitest";

import {
  asErrorDistribution,
  dtypeCategory,
  formatDurationMs,
  formatMetricValue,
  formatProbability,
  metricLabel,
  statusMeta,
  topProbabilities,
} from "./ml";

describe("ML display helpers", () => {
  it("maps known statuses and falls back for unknown ones", () => {
    expect(statusMeta("completed").label).toBe("Completed");
    expect(statusMeta("failed").tone).toBe("error");
    expect(statusMeta("mystery")).toEqual({ label: "mystery", tone: "neutral" });
  });

  it("formats metrics without inventing numbers", () => {
    expect(formatMetricValue("accuracy", null)).toBe("—");
    expect(formatMetricValue("accuracy", Number.NaN)).toBe("—");
    expect(formatMetricValue("accuracy", 0.81234)).toBe("0.8123");
    expect(formatMetricValue("r2", 0.5)).toBe("0.5000");
    expect(formatMetricValue("mae", 12345.678)).toBe("12,345.68");
  });

  it("labels metrics from specs or the fallback map", () => {
    expect(metricLabel("f1_macro")).toBe("F1 (macro)");
    expect(
      metricLabel("custom", [
        { key: "custom", label: "Custom metric", direction: "higher", description: "" },
      ]),
    ).toBe("Custom metric");
    expect(metricLabel("unknown_key")).toBe("unknown_key");
  });

  it("formats durations and probabilities", () => {
    expect(formatDurationMs(null)).toBe("—");
    expect(formatDurationMs(0.5)).toBe("<1 ms");
    expect(formatDurationMs(1500)).toBe("1.50 s");
    expect(formatProbability(0.42)).toBe("42.0%");
    expect(formatProbability(null)).toBe("—");
  });

  it("returns the most likely classes in order", () => {
    expect(topProbabilities({ no: 0.2, yes: 0.8, maybe: 0.5 })).toEqual([
      ["yes", 0.8],
      ["maybe", 0.5],
    ]);
    expect(topProbabilities(null)).toEqual([]);
  });

  it("classifies dtypes", () => {
    expect(dtypeCategory("Float64")).toBe("numeric");
    expect(dtypeCategory("Int32")).toBe("numeric");
    expect(dtypeCategory("Boolean")).toBe("boolean");
    expect(dtypeCategory("Datetime")).toBe("datetime");
    expect(dtypeCategory("String")).toBe("categorical");
  });

  it("narrows error distributions defensively", () => {
    expect(asErrorDistribution(null)).toBeNull();
    expect(asErrorDistribution({ kind: "class_errors", labels: ["a"], counts: [1] })).toBeNull();
    expect(
      asErrorDistribution({ kind: "class_errors", labels: ["a"], counts: [1], misclassified: [0] }),
    ).not.toBeNull();
    expect(
      asErrorDistribution({ kind: "residual_histogram", edges: [0, 1], counts: [2], mean_residual: 0 }),
    ).not.toBeNull();
    expect(asErrorDistribution({ kind: "other" })).toBeNull();
  });
});
