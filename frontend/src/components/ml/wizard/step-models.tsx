"use client";

import { Check, SlidersHorizontal } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type {
  AlgorithmParamSpec,
  AlgorithmSpec,
  MLCatalogResponse,
  TaskType,
} from "@/lib/api/ml";
import { hasParamValue, parseParamInput } from "@/lib/ml-wizard";
import { cn } from "@/lib/utils";

const SELECT_CLASS =
  "h-9 w-full rounded-md border border-border bg-surface px-3 text-sm text-foreground shadow-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";

function ParamField({
  algorithm,
  spec,
  value,
  onChange,
}: {
  algorithm: string;
  spec: AlgorithmParamSpec;
  value: unknown;
  onChange: (value: unknown) => void;
}) {
  const inputId = `param-${algorithm}-${spec.name}`;
  const label = (
    <label htmlFor={inputId} className="block text-sm font-medium text-foreground">
      {spec.label}
    </label>
  );

  if (spec.kind === "boolean") {
    return (
      <div className="space-y-1.5">
        {label}
        <select
          id={inputId}
          value={value === true ? "true" : "false"}
          onChange={(event) => onChange(parseParamInput("boolean", event.target.value))}
          className={SELECT_CLASS}
        >
          <option value="true">Yes (true)</option>
          <option value="false">No (false)</option>
        </select>
        {spec.description ? (
          <p className="text-xs text-muted-foreground">{spec.description}</p>
        ) : null}
      </div>
    );
  }

  if (spec.kind === "select") {
    return (
      <div className="space-y-1.5">
        {label}
        <select
          id={inputId}
          value={typeof value === "string" ? value : ""}
          onChange={(event) => onChange(parseParamInput("select", event.target.value))}
          className={SELECT_CLASS}
        >
          {(spec.options ?? []).map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        {spec.description ? (
          <p className="text-xs text-muted-foreground">{spec.description}</p>
        ) : null}
      </div>
    );
  }

  const numericValue = hasParamValue(value) && typeof value === "number" ? value : "";
  return (
    <div className="space-y-1.5">
      {label}
      <Input
        id={inputId}
        type="number"
        min={spec.min ?? undefined}
        max={spec.max ?? undefined}
        step={spec.step ?? (spec.kind === "number" ? "any" : 1)}
        value={numericValue}
        placeholder={spec.kind === "optional_integer" ? "Unlimited" : undefined}
        onChange={(event) => onChange(parseParamInput(spec.kind, event.target.value))}
      />
      {spec.description ? (
        <p className="text-xs text-muted-foreground">{spec.description}</p>
      ) : null}
      {spec.min !== null || spec.max !== null ? (
        <p className="font-mono text-[10px] text-muted-foreground">
          Range: {spec.min ?? "—"} to {spec.max ?? "—"}
          {spec.kind === "optional_integer" ? " (or leave empty for unlimited)" : ""}
        </p>
      ) : null}
    </div>
  );
}

function AlgorithmCard({
  spec,
  selected,
  disabled,
  params,
  onToggle,
  onParamChange,
}: {
  spec: AlgorithmSpec;
  selected: boolean;
  disabled: boolean;
  params: Record<string, unknown>;
  onToggle: () => void;
  onParamChange: (name: string, value: unknown) => void;
}) {
  return (
    <div
      className={cn(
        "rounded-lg border transition-colors",
        selected
          ? "border-primary/40 bg-surface shadow-card"
          : "border-border bg-surface",
      )}
    >
      <label
        className={cn(
          "flex items-start gap-3 p-4",
          disabled ? "cursor-not-allowed opacity-60" : "cursor-pointer",
        )}
      >
        <input
          type="checkbox"
          checked={selected}
          disabled={disabled}
          onChange={onToggle}
          className="mt-0.5 size-4 shrink-0 accent-[var(--color-primary)]"
          aria-describedby={`algorithm-description-${spec.algorithm}`}
        />
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-semibold text-foreground">{spec.label}</span>
            {selected ? (
              <span className="inline-flex items-center gap-1 rounded-sm bg-success/10 px-1.5 py-0.5 text-[10px] font-medium text-success">
                <Check className="size-3" aria-hidden />
                Selected
              </span>
            ) : null}
          </span>
          <span
            id={`algorithm-description-${spec.algorithm}`}
            className="mt-1 block text-xs leading-relaxed text-muted-foreground"
          >
            {spec.description}
          </span>
        </span>
      </label>

      {selected ? (
        <div className="border-t border-border bg-muted/20 px-4 py-4">
          <p className="mb-3 flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
            <SlidersHorizontal className="size-3.5" aria-hidden />
            Hyperparameters
          </p>
          <div className="grid gap-4 sm:grid-cols-2">
            {spec.params.map((param) => (
              <ParamField
                key={param.name}
                algorithm={spec.algorithm}
                spec={param}
                value={params[param.name]}
                onChange={(value) => onParamChange(param.name, value)}
              />
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}

export function StepModels({
  catalog,
  taskType,
  selectedAlgorithms,
  algorithmParams,
  onToggle,
  onParamChange,
  onClear,
  maxModels,
}: {
  catalog: MLCatalogResponse;
  taskType: TaskType;
  selectedAlgorithms: string[];
  algorithmParams: Record<string, Record<string, unknown>>;
  onToggle: (algorithm: string) => void;
  onParamChange: (algorithm: string, name: string, value: unknown) => void;
  onClear: () => void;
  maxModels: number;
}) {
  const task = catalog.tasks.find((item) => item.task_type === taskType);
  const algorithms = task?.algorithms ?? [];
  const atLimit = selectedAlgorithms.length >= maxModels;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold tracking-tight">
            Choose {task?.label.toLowerCase() ?? taskType} algorithms
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Each selected algorithm is trained independently on the same split and evaluated on
            the same held-out test rows.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="font-mono text-xs text-muted-foreground">
            {selectedAlgorithms.length} / {maxModels} selected
          </span>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={selectedAlgorithms.length === 0}
            onClick={onClear}
          >
            Clear
          </Button>
        </div>
      </div>

      {atLimit ? (
        <p className="rounded-md border border-warning/30 bg-warning/10 px-3.5 py-2.5 text-xs text-warning">
          You have reached the limit of {maxModels} models per experiment. Deselect an
          algorithm to choose a different one.
        </p>
      ) : null}

      <div className="space-y-3">
        {algorithms.map((spec) => {
          const selected = selectedAlgorithms.includes(spec.algorithm);
          const params = algorithmParams[spec.algorithm] ?? spec.defaults;
          return (
            <AlgorithmCard
              key={spec.algorithm}
              spec={spec}
              selected={selected}
              disabled={!selected && atLimit}
              params={params}
              onToggle={() => onToggle(spec.algorithm)}
              onParamChange={(name, value) => onParamChange(spec.algorithm, name, value)}
            />
          );
        })}
      </div>

      {algorithms.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          No algorithms are available for this task.
        </p>
      ) : (
        <p className="text-xs leading-relaxed text-muted-foreground">
          Hyperparameters are validated by the backend before training. Defaults are a sensible
          starting point; all metrics will be computed on the real held-out test set.
        </p>
      )}
    </div>
  );
}
