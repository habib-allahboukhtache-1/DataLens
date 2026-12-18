"use client";

import { Gauge, Loader2, Play, Zap } from "lucide-react";
import * as React from "react";

import { EmptyState, ErrorState } from "@/components/feedback/states";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useBenchmark,
  useBenchmarks,
  useBenchmarkSuites,
  useRunBenchmark,
} from "@/lib/hooks/use-compute";
import { suiteDurationLabel } from "@/lib/compute";
import { cn, formatDate } from "@/lib/utils";

import { BenchmarkDetailPanel } from "./benchmark-detail";

export function BenchmarksDashboard() {
  const suitesQuery = useBenchmarkSuites();
  const historyQuery = useBenchmarks();
  const runMutation = useRunBenchmark();
  const [selectedId, setSelectedId] = React.useState("");
  const [trials, setTrials] = React.useState(2);
  const [runError, setRunError] = React.useState<string | null>(null);
  const detailQuery = useBenchmark(selectedId);

  const history = historyQuery.data ?? [];

  const run = async (suite: string) => {
    setRunError(null);
    try {
      const detail = await runMutation.mutateAsync({ suite, trials });
      setSelectedId(detail.id);
    } catch (error) {
      setRunError(error instanceof Error ? error.message : "The benchmark could not run.");
    }
  };

  return (
    <>
      <PageHeader
        title="Benchmarks"
        description="Reproducible CPU vs GPU measurements for supported workloads on this machine: warm-up, synchronized GPU timing, repeated trials and median with variability."
      />

      <div className="mb-6 flex flex-wrap items-center justify-end gap-2">
        <label
          htmlFor="benchmark-trials"
          className="text-xs font-medium text-muted-foreground"
        >
          Measured trials per backend
        </label>
        <select
          id="benchmark-trials"
          value={trials}
          onChange={(event) => setTrials(Number(event.target.value))}
          disabled={runMutation.isPending}
          className="h-9 rounded-md border border-border bg-surface px-3 text-sm text-foreground shadow-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          {[1, 2, 3].map((value) => (
            <option key={value} value={value}>
              {value} trial{value === 1 ? "" : "s"}
            </option>
          ))}
        </select>
      </div>

      {runError ? (
        <div role="alert" className="mb-4 rounded-md border border-error/30 bg-error/5 px-4 py-3 text-sm text-error">
          {runError}
        </div>
      ) : null}

      <section aria-labelledby="suites-heading" className="mb-6">
        <h2 id="suites-heading" className="mb-3 text-base font-semibold tracking-tight">
          Benchmark suites
        </h2>
        {suitesQuery.isPending ? (
          <div className="grid gap-4 md:grid-cols-2" aria-label="Loading suites">
            <Skeleton className="h-36 w-full" />
            <Skeleton className="h-36 w-full" />
          </div>
        ) : suitesQuery.isError ? (
          <ErrorState
            title="Could not load benchmark suites"
            message={
              suitesQuery.error instanceof Error ? suitesQuery.error.message : undefined
            }
            onRetry={() => void suitesQuery.refetch()}
          />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {(suitesQuery.data ?? []).map((suite) => {
              const running = runMutation.isPending && runMutation.variables?.suite === suite.id;
              return (
                <article
                  key={suite.id}
                  className="flex flex-col rounded-lg border border-border bg-surface p-4 shadow-card"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h3 className="flex items-center gap-2 text-sm font-semibold tracking-tight">
                        <Gauge className="size-4 text-primary" aria-hidden />
                        {suite.label}
                      </h3>
                      <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                        {suite.description}
                      </p>
                    </div>
                  </div>
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-[11px] text-muted-foreground">
                      {suite.id} · {suiteDurationLabel(suite.estimate_seconds)}
                    </span>
                    <Button
                      type="button"
                      size="sm"
                      onClick={() => void run(suite.id)}
                      disabled={runMutation.isPending}
                    >
                      {running ? (
                        <Loader2 className="animate-spin" aria-hidden />
                      ) : (
                        <Play aria-hidden />
                      )}
                      {running ? "Running…" : "Run suite"}
                    </Button>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      <div className="grid gap-5 lg:grid-cols-3">
        <section
          aria-labelledby="history-heading"
          className="lg:col-span-1"
        >
          <div className="mb-3 flex items-center justify-between gap-2">
            <h2 id="history-heading" className="text-base font-semibold tracking-tight">
              History
            </h2>
            <span className="font-mono text-xs text-muted-foreground">
              {history.length} run{history.length === 1 ? "" : "s"}
            </span>
          </div>
          {historyQuery.isPending ? (
            <div className="space-y-2" aria-label="Loading history">
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
            </div>
          ) : historyQuery.isError ? (
            <ErrorState
              title="Could not load history"
              message={historyQuery.error instanceof Error ? historyQuery.error.message : undefined}
              onRetry={() => void historyQuery.refetch()}
            />
          ) : history.length === 0 ? (
            <EmptyState
              className="py-8"
              icon={Gauge}
              title="No benchmark runs yet"
              description="Run a suite above to store real CPU/GPU measurements."
            />
          ) : (
            <ul className="space-y-2">
              {history.map((item) => {
                const selected = item.id === selectedId;
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedId(item.id)}
                      aria-pressed={selected}
                      className={cn(
                        "w-full rounded-lg border px-3.5 py-2.5 text-left transition-colors",
                        selected
                          ? "border-primary bg-accent-soft shadow-card"
                          : "border-border bg-surface hover:bg-muted/50",
                      )}
                    >
                      <span className="flex flex-wrap items-center justify-between gap-1.5">
                        <span className="text-sm font-medium text-foreground">{item.label}</span>
                        {item.gpu_used ? (
                          <span className="inline-flex items-center gap-1 rounded-full border border-primary/20 bg-surface px-1.5 py-0.5 text-[10px] font-medium text-primary">
                            <Zap className="size-2.5" aria-hidden />
                            GPU
                          </span>
                        ) : null}
                      </span>
                      <span className="mt-0.5 block truncate text-[11px] text-muted-foreground">
                        {formatDate(item.created_at)} · {item.workload_count} workload
                        {item.workload_count === 1 ? "" : "s"}
                      </span>
                      <span className="mt-0.5 block truncate text-[10px] text-muted-foreground">
                        {item.hardware_summary}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section aria-labelledby="detail-heading" className="lg:col-span-2">
          <h2 id="detail-heading" className="mb-3 text-base font-semibold tracking-tight">
            Run details
          </h2>
          {!selectedId ? (
            <EmptyState
              className="py-10"
              icon={Gauge}
              title="No run selected"
              description="Pick a run from the history (or execute a suite) to inspect trials, medians, variability and speedups."
            />
          ) : detailQuery.isPending ? (
            <div className="space-y-3" aria-label="Loading benchmark detail">
              <Skeleton className="h-64 w-full" />
              <Skeleton className="h-40 w-full" />
            </div>
          ) : detailQuery.isError || !detailQuery.data ? (
            <ErrorState
              title="Could not load the benchmark"
              message={
                detailQuery.error instanceof Error ? detailQuery.error.message : undefined
              }
              onRetry={() => void detailQuery.refetch()}
            />
          ) : (
            <BenchmarkDetailPanel detail={detailQuery.data} />
          )}
        </section>
      </div>
    </>
  );
}
