"use client";

import { ArrowLeft, Check } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import type { ColumnInfo } from "@/lib/api/types";
import type { MLCatalogResponse, TaskType } from "@/lib/api/ml";
import { TASK_META, dtypeLabel } from "@/lib/ml";
import { cn } from "@/lib/utils";

export function StepTask({
  catalog,
  name,
  onNameChange,
  taskType,
  onTaskTypeChange,
  targetColumn,
  onTargetChange,
  featureColumns,
  onFeaturesChange,
  columns,
  columnsLoading,
  columnsError,
  onRetryColumns,
}: {
  catalog: MLCatalogResponse;
  name: string;
  onNameChange: (value: string) => void;
  taskType: TaskType;
  onTaskTypeChange: (value: TaskType) => void;
  targetColumn: string;
  onTargetChange: (value: string) => void;
  featureColumns: string[];
  onFeaturesChange: (value: string[]) => void;
  columns: ColumnInfo[];
  columnsLoading: boolean;
  columnsError?: string;
  onRetryColumns: () => void;
}) {
  const featureSet = new Set(featureColumns);
  const availableFeatures = columns.filter((column) => column.name !== targetColumn);
  const allSelected =
    availableFeatures.length > 0 &&
    availableFeatures.every((column) => featureSet.has(column.name));

  const toggleFeature = (column: string) => {
    if (featureSet.has(column)) {
      onFeaturesChange(featureColumns.filter((item) => item !== column));
    } else {
      onFeaturesChange([...featureColumns, column]);
    }
  };

  return (
    <div className="space-y-5">
      <div className="space-y-1.5">
        <label htmlFor="experiment-name" className="block text-sm font-medium text-foreground">
          Experiment name
        </label>
        <Input
          id="experiment-name"
          value={name}
          maxLength={120}
          placeholder="e.g. Churn prediction — baseline"
          onChange={(event) => onNameChange(event.target.value)}
          aria-describedby="experiment-name-help"
        />
        <p id="experiment-name-help" className="text-xs text-muted-foreground">
          A short label to recognise this run in the ML Laboratory. Up to 120 characters.
        </p>
      </div>

      <fieldset>
        <legend className="text-sm font-medium text-foreground">Task type</legend>
        <div className="mt-2 grid gap-3 sm:grid-cols-2">
          {catalog.tasks.map((task) => {
            const selected = task.task_type === taskType;
            return (
              <button
                key={task.task_type}
                type="button"
                aria-pressed={selected}
                onClick={() => onTaskTypeChange(task.task_type)}
                className={cn(
                  "rounded-lg border p-4 text-left transition-colors",
                  selected
                    ? "border-primary bg-accent-soft shadow-card"
                    : "border-border bg-surface hover:border-primary/30 hover:bg-muted/40",
                )}
              >
                <span className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-foreground">{task.label}</span>
                  {selected ? (
                    <span className="flex size-5 items-center justify-center rounded-full bg-primary text-primary-foreground">
                      <Check className="size-3" aria-hidden />
                    </span>
                  ) : null}
                </span>
                <span className="mt-1 block text-xs leading-relaxed text-muted-foreground">
                  {task.description}
                </span>
                <span className="mt-2 inline-block rounded-sm bg-muted px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
                  {TASK_META[task.task_type].targetKind}
                </span>
              </button>
            );
          })}
        </div>
      </fieldset>

      {columnsLoading ? (
        <div className="space-y-3" aria-label="Loading columns">
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-40 w-full" />
        </div>
      ) : columnsError ? (
        <div className="rounded-md border border-error/30 bg-error/5 px-4 py-3 text-sm text-error">
          <p>{columnsError}</p>
          <Button type="button" variant="outline" size="sm" className="mt-2" onClick={onRetryColumns}>
            Try again
          </Button>
        </div>
      ) : (
        <>
          <div className="space-y-1.5">
            <label htmlFor="target-column" className="block text-sm font-medium text-foreground">
              Target column <span className="text-error">*</span>
            </label>
            <select
              id="target-column"
              value={targetColumn}
              onChange={(event) => onTargetChange(event.target.value)}
              className="h-9 w-full rounded-md border border-border bg-surface px-3 text-sm text-foreground shadow-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <option value="">Select the column to predict…</option>
              {columns.map((column) => (
                <option key={column.name} value={column.name}>
                  {column.name} ({dtypeLabel(column.dtype)})
                </option>
              ))}
            </select>
            <p className="text-xs text-muted-foreground">
              {taskType === "classification"
                ? "Classification needs a categorical target with at least two classes (and at least two examples per class)."
                : "Regression needs a numeric target with finite values."}
            </p>
          </div>

          <fieldset>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <legend className="text-sm font-medium text-foreground">
                Feature columns <span className="font-normal text-muted-foreground">({featureColumns.length} selected)</span>
              </legend>
              <div className="flex items-center gap-1.5">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={availableFeatures.length === 0 || allSelected}
                  onClick={() =>
                    onFeaturesChange(availableFeatures.map((column) => column.name))
                  }
                >
                  Select all
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={featureColumns.length === 0}
                  onClick={() => onFeaturesChange([])}
                >
                  Clear
                </Button>
              </div>
            </div>
            {columns.length === 0 ? (
              <p className="text-sm text-muted-foreground">This dataset has no columns.</p>
            ) : (
              <div className="max-h-72 overflow-y-auto rounded-lg border border-border bg-surface">
                <ul className="grid divide-y divide-border/70 sm:grid-cols-2 sm:divide-y-0">
                  {columns.map((column) => {
                    const isTarget = column.name === targetColumn;
                    const checked = featureSet.has(column.name) && !isTarget;
                    return (
                      <li key={column.name} className="border-b border-border/70 last:border-b-0 sm:[&:nth-last-child(-n+2)]:border-b-0">
                        <label
                          className={cn(
                            "flex items-center gap-2.5 px-3 py-2.5 text-sm",
                            isTarget
                              ? "cursor-not-allowed bg-muted/40 text-muted-foreground"
                              : "cursor-pointer hover:bg-muted/40",
                          )}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            disabled={isTarget}
                            onChange={() => toggleFeature(column.name)}
                            className="size-4 shrink-0 accent-[var(--color-primary)]"
                          />
                          <span className="min-w-0 flex-1 truncate font-mono text-xs text-foreground">
                            {column.name}
                          </span>
                          <span className="shrink-0 rounded-sm bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                            {isTarget ? "Target" : dtypeLabel(column.dtype)}
                          </span>
                        </label>
                      </li>
                    );
                  })}
                </ul>
              </div>
            )}
            <p className="mt-2 text-xs text-muted-foreground">
              The target column is excluded from features automatically. Numeric features are
              imputed and scaled; categorical features are imputed and one-hot encoded.
            </p>
          </fieldset>

          {!targetColumn && featureColumns.length === 0 ? (
            <div className="flex items-start gap-2 rounded-md border border-border bg-muted/40 px-3.5 py-2.5 text-xs text-muted-foreground">
              <ArrowLeft className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              Select the target first, then tick the columns the model may use as inputs.
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}
