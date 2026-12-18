"use client";

import { Info, Trophy } from "lucide-react";
import * as React from "react";

import { Chart } from "@/components/analysis/chart";
import type { BenchmarkRunDetail } from "@/lib/api/compute";
import { benchmarkMedianOption } from "@/lib/compute-charts";
import {
  formatMilliseconds,
  formatSpeedup,
  trialSummary,
} from "@/lib/compute";
import { formatDate } from "@/lib/utils";

export function BenchmarkDetailPanel({ detail }: { detail: BenchmarkRunDetail }) {
  const result = detail.result;
  const option = React.useMemo(
    () => (result ? benchmarkMedianOption(result) : null),
    [result],
  );

  if (!result) {
    return (
      <div className="rounded-lg border border-border bg-surface px-4 py-8 text-center text-sm text-muted-foreground">
        This benchmark run has no stored result.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-border bg-surface p-4 shadow-card">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 className="text-base font-semibold tracking-tight">{result.label}</h3>
            <p className="mt-0.5 text-xs text-muted-foreground">{result.description}</p>
          </div>
          <div className="text-right text-xs text-muted-foreground">
            <p className="font-mono text-foreground">{formatDate(detail.created_at)}</p>
            <p>
              {result.trials} trial{result.trials === 1 ? "" : "s"} per backend ·{" "}
              {(result.duration_ms / 1000).toFixed(1)} s total
            </p>
            <p>
              {String(result.hardware.cpu ?? "CPU")}
              {result.hardware.gpu ? ` · ${String(result.hardware.gpu)}` : " · CPU only"}
            </p>
          </div>
        </div>

        {option ? (
          <div className="mt-4">
            <Chart
              option={option}
              height={300}
              ariaLabel={`Median execution time per backend for ${result.label}`}
            />
          </div>
        ) : null}

        <ul className="mt-2 space-y-1">
          {result.notes.map((note) => (
            <li
              key={note}
              className="flex items-start gap-1.5 text-[11px] leading-relaxed text-muted-foreground"
            >
              <Info className="mt-0.5 size-3 shrink-0" aria-hidden />
              {note}
            </li>
          ))}
        </ul>
      </div>

      {result.workloads.map((workload, index) => (
        <section
          key={`${workload.workload}-${workload.rows}-${index}`}
          aria-labelledby={`benchmark-workload-${index}`}
          className="overflow-hidden rounded-lg border border-border bg-surface shadow-card"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
            <div>
              <h4 id={`benchmark-workload-${index}`} className="text-sm font-semibold tracking-tight">
                {workload.label}
              </h4>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {workload.rows.toLocaleString("en-US")} rows × {workload.columns} columns ·{" "}
                backends compared: {workload.supported_backends.join(", ")}
              </p>
            </div>
            {workload.speedup_gpu_vs_cpu !== null ? (
              <span
                className={
                  workload.speedup_gpu_vs_cpu >= 1
                    ? "inline-flex items-center gap-1 rounded-full border border-success/20 bg-success/10 px-2.5 py-1 text-xs font-medium text-success"
                    : "inline-flex items-center gap-1 rounded-full border border-warning/20 bg-warning/10 px-2.5 py-1 text-xs font-medium text-warning"
                }
              >
                <Trophy className="size-3" aria-hidden />
                {workload.speedup_gpu_vs_cpu >= 1 ? "GPU" : "CPU"} faster ·{" "}
                {formatSpeedup(workload.speedup_gpu_vs_cpu)}
              </span>
            ) : (
              <span className="rounded-full border border-border bg-muted px-2.5 py-1 text-xs text-muted-foreground">
                CPU only
              </span>
            )}
          </div>

          {workload.trials.length === 0 ? (
            <p className="px-4 py-5 text-sm text-muted-foreground">
              {workload.skipped_reason ?? "No trials recorded."}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[620px] border-collapse text-left text-xs">
                <thead className="bg-muted/50 text-[10px] uppercase tracking-wide text-muted-foreground">
                  <tr>
                    <th scope="col" className="px-4 py-2 font-medium">
                      Backend
                    </th>
                    <th scope="col" className="px-3 py-2 font-medium">
                      Trials
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Median
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      IQR
                    </th>
                    <th scope="col" className="px-4 py-2 text-right font-medium">
                      Peak memory
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70">
                  {workload.supported_backends
                    .filter((backend) =>
                      workload.trials.some((trial) => trial.backend === backend),
                    )
                    .map((backend) => {
                      const trials = workload.trials.filter((trial) => trial.backend === backend);
                      const peak = trials.find((trial) => trial.peak_memory_bytes)?.peak_memory_bytes;
                      const gpuMemory = trials.find((trial) => trial.gpu_memory_bytes)?.gpu_memory_bytes;
                      return (
                        <tr key={backend}>
                          <td className="px-4 py-2.5 font-mono font-medium uppercase text-foreground">
                            {backend}
                          </td>
                          <td className="px-3 py-2.5 text-muted-foreground">
                            <ul className="space-y-0.5">
                              {trials.map((trial, trialIndex) => (
                                <li key={trialIndex} className="font-mono text-[11px]">
                                  {trialSummary(trial)}
                                </li>
                              ))}
                            </ul>
                          </td>
                          <td className="px-3 py-2.5 text-right font-mono font-semibold text-foreground">
                            {formatMilliseconds(workload.median_ms[backend])}
                          </td>
                          <td className="px-3 py-2.5 text-right font-mono text-muted-foreground">
                            {workload.iqr_ms[backend] != null
                              ? formatMilliseconds(workload.iqr_ms[backend])
                              : "—"}
                          </td>
                          <td className="px-4 py-2.5 text-right font-mono text-muted-foreground">
                            {peak
                              ? `${(peak / 1024 ** 2).toFixed(1)} MiB`
                              : gpuMemory
                                ? `${(gpuMemory / 1024 ** 2).toFixed(1)} MiB GPU`
                                : "—"}
                          </td>
                        </tr>
                      );
                    })}
                </tbody>
              </table>
            </div>
          )}
          {workload.note ? (
            <p className="border-t border-border px-4 py-2 text-[11px] text-muted-foreground">
              {workload.note}
            </p>
          ) : null}
        </section>
      ))}
    </div>
  );
}
