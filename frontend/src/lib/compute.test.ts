import { describe, expect, it } from "vitest";

import type { BenchmarkWorkloadResult } from "@/lib/api/compute";

import {
  formatBytes,
  formatMilliseconds,
  formatSpeedup,
  trialSummary,
  trialsByBackend,
  workloadLabel,
} from "./compute";

describe("compute helpers", () => {
  it("formats byte sizes with binary units", () => {
    expect(formatBytes(null)).toBe("—");
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(1536)).toBe("1.50 KiB");
    expect(formatBytes(8 * 1024 ** 3)).toBe("8.00 GiB");
  });

  it("formats durations and speedups", () => {
    expect(formatMilliseconds(null)).toBe("—");
    expect(formatMilliseconds(0.4)).toBe("<1 ms");
    expect(formatMilliseconds(42.123)).toBe("42.1 ms");
    expect(formatMilliseconds(2500)).toBe("2.50 s");
    expect(formatSpeedup(null)).toBe("—");
    expect(formatSpeedup(8.193)).toBe("8.19×");
  });

  it("describes a trial including transfer time when present", () => {
    expect(
      trialSummary({
        backend: "gpu",
        execution_ms: 10,
        transfer_ms: 2.5,
        total_ms: 12.5,
        peak_memory_bytes: null,
        gpu_memory_bytes: null,
      }),
    ).toBe("total 12.5 ms · exec 10.0 ms · transfer 2.5 ms");
    expect(
      trialSummary({
        backend: "cpu",
        execution_ms: 10,
        transfer_ms: 0,
        total_ms: 10,
        peak_memory_bytes: null,
        gpu_memory_bytes: null,
      }),
    ).toBe("total 10.0 ms · exec 10.0 ms");
  });

  it("groups trials per backend without inventing entries", () => {
    const workload = {
      trials: [
        { backend: "cpu", execution_ms: 1, transfer_ms: 0, total_ms: 1, peak_memory_bytes: null, gpu_memory_bytes: null },
        { backend: "gpu", execution_ms: 1, transfer_ms: 1, total_ms: 2, peak_memory_bytes: null, gpu_memory_bytes: 1024 },
        { backend: "cpu", execution_ms: 2, transfer_ms: 0, total_ms: 2, peak_memory_bytes: null, gpu_memory_bytes: null },
      ],
    } as unknown as BenchmarkWorkloadResult;
    const grouped = trialsByBackend(workload);
    expect(grouped.cpu).toHaveLength(2);
    expect(grouped.gpu).toHaveLength(1);
  });

  it("maps workload keys to labels", () => {
    expect(workloadLabel("correlation")).toBe("Pearson correlation");
    expect(workloadLabel("ml_gradient_boosting")).toBe("ML gradient boosting");
    expect(workloadLabel("other")).toBe("other");
  });
});
