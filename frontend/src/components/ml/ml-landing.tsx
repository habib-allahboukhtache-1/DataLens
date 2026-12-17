"use client";

import {
  ArrowRight,
  ChevronRight,
  FlaskConical,
  Plus,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import Link from "next/link";

import { EmptyState, ErrorState } from "@/components/feedback/states";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useDatasets } from "@/lib/hooks/use-datasets";
import { useMlExperiments } from "@/lib/hooks/use-ml";
import { formatDate, formatInt } from "@/lib/utils";

import { StatusBadge, TaskBadge } from "./status-badge";

function StatCard({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <Card>
      <CardContent className="p-4">
        <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
          {label}
        </p>
        <p className="mt-1 font-mono text-2xl font-semibold tracking-tight text-foreground">
          {value}
        </p>
        <p className="mt-0.5 text-xs text-muted-foreground">{hint}</p>
      </CardContent>
    </Card>
  );
}

export function MlLanding() {
  const experimentsQuery = useMlExperiments();
  const datasetsQuery = useDatasets();
  const experiments = experimentsQuery.data ?? [];
  const datasets = datasetsQuery.data ?? [];
  const datasetNames = new Map(datasets.map((dataset) => [dataset.id, dataset.original_filename]));

  const completedCount = experiments.filter(
    (experiment) =>
      experiment.status === "completed" || experiment.status === "completed_with_errors",
  ).length;
  const activeCount = experiments.filter(
    (experiment) => experiment.status === "queued" || experiment.status === "running",
  ).length;
  const attentionCount = experiments.filter(
    (experiment) =>
      experiment.status === "failed" || experiment.status === "completed_with_errors",
  ).length;
  const trainedModels = experiments.reduce(
    (sum, experiment) => sum + experiment.succeeded_models,
    0,
  );

  return (
    <>
      <PageHeader
        title="Machine Learning Laboratory"
        description="Train classification and regression models on your datasets, compare their held-out test metrics and inspect predictions — with preprocessing fitted on the training split only."
        actions={
          <Button asChild>
            <Link href="/ml/new">
              <Plus aria-hidden />
              New experiment
            </Link>
          </Button>
        }
      />

      <div className="mb-6 flex flex-col gap-4 rounded-lg border border-primary/20 bg-gradient-to-br from-accent-soft via-surface to-surface p-5 sm:flex-row sm:items-center">
        <span className="flex size-10 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary">
          <Sparkles className="size-5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-sm font-semibold tracking-tight text-foreground">
            From configured experiment to test-set evidence
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-muted-foreground sm:text-sm">
            Pick a dataset, define the target and features, choose a reproducible train/test
            split, configure preprocessing and train up to six scikit-learn algorithms side by
            side on CPU.
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-2.5 py-1 text-[11px] font-medium text-muted-foreground">
            <ShieldCheck className="size-3.5 text-primary" aria-hidden />
            No train/test leakage
          </span>
        </div>
      </div>

      {experimentsQuery.isPending ? (
        <div className="space-y-4" aria-label="Loading experiments">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Skeleton className="h-[96px] w-full" />
            <Skeleton className="h-[96px] w-full" />
            <Skeleton className="h-[96px] w-full" />
            <Skeleton className="h-[96px] w-full" />
          </div>
          <Skeleton className="h-64 w-full" />
        </div>
      ) : experimentsQuery.isError ? (
        <ErrorState
          title="Could not load experiments"
          message={
            experimentsQuery.error instanceof Error
              ? experimentsQuery.error.message
              : "The experiment list could not be loaded."
          }
          onRetry={() => void experimentsQuery.refetch()}
        />
      ) : experiments.length === 0 ? (
        <EmptyState
          icon={FlaskConical}
          title="No ML experiments yet"
          description={
            datasets.length === 0
              ? "Upload a CSV dataset first, then configure your first classification or regression experiment."
              : "Configure your first classification or regression experiment: choose a dataset, target, features and algorithms, validate the setup and start training."
          }
          action={
            datasets.length === 0 ? (
              <Button asChild>
                <Link href="/datasets/new">
                  <Upload aria-hidden />
                  Upload a CSV
                </Link>
              </Button>
            ) : (
              <Button asChild>
                <Link href="/ml/new">
                  <Plus aria-hidden />
                  Create your first experiment
                </Link>
              </Button>
            )
          }
        />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label="Experiments"
              value={formatInt(experiments.length)}
              hint={`${formatInt(completedCount)} finished · ${formatInt(activeCount)} active`}
            />
            <StatCard
              label="Trained models"
              value={formatInt(trainedModels)}
              hint="Successfully fitted model slots"
            />
            <StatCard
              label="Needs attention"
              value={formatInt(attentionCount)}
              hint="Failed or partially completed runs"
            />
            <StatCard
              label="Datasets available"
              value={formatInt(datasets.length)}
              hint="Source files stay untouched"
            />
          </div>

          <section aria-labelledby="experiments-heading">
            <div className="mb-3 flex items-center justify-between gap-3">
              <h2 id="experiments-heading" className="text-base font-semibold tracking-tight">
                Experiments
              </h2>
              <span className="font-mono text-xs text-muted-foreground">
                {formatInt(experiments.length)} total
              </span>
            </div>
            <ul className="divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface shadow-card">
              {experiments.map((experiment) => {
                const datasetName =
                  datasetNames.get(experiment.dataset_id) ??
                  `${experiment.dataset_id.slice(0, 8)}…`;
                return (
                  <li key={experiment.id}>
                    <Link
                      href={`/ml/experiments/${experiment.id}`}
                      className="group flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3.5 transition-colors hover:bg-muted/60 sm:px-5"
                    >
                      <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-accent-soft">
                        <FlaskConical className="size-4 text-primary" aria-hidden />
                      </span>
                      <span className="min-w-0 flex-1 basis-56">
                        <span className="flex flex-wrap items-center gap-2">
                          <span className="truncate text-sm font-medium text-foreground group-hover:text-primary">
                            {experiment.name}
                          </span>
                          <TaskBadge taskType={experiment.task_type} />
                        </span>
                        <span className="mt-0.5 block truncate text-xs text-muted-foreground">
                          {datasetName} · target{" "}
                          <code className="font-mono text-[11px]">{experiment.target_column}</code>{" "}
                          · created {formatDate(experiment.created_at)}
                        </span>
                      </span>
                      <span className="flex shrink-0 flex-col items-start gap-1 sm:items-end">
                        <StatusBadge status={experiment.status} />
                        <span className="font-mono text-[11px] text-muted-foreground">
                          {experiment.succeeded_models}/{experiment.model_count} models
                          {experiment.failed_models > 0
                            ? ` · ${experiment.failed_models} failed`
                            : ""}
                        </span>
                      </span>
                      <ChevronRight
                        className="size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5"
                        aria-hidden
                      />
                    </Link>
                  </li>
                );
              })}
            </ul>
          </section>

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface px-4 py-3 text-xs text-muted-foreground">
            <span>
              Experiments and artifacts persist in SQLite and local storage, so runs can be
              reopened after a refresh or restart.
            </span>
            <Button asChild variant="ghost" size="sm">
              <Link href="/ml/new">
                Configure another experiment
                <ArrowRight aria-hidden />
              </Link>
            </Button>
          </div>
        </div>
      )}
    </>
  );
}
