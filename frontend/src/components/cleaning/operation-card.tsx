"use client";

import {
  AlertCircle,
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  Check,
  CheckCircle2,
  Info,
  Loader2,
  RotateCcw,
  Trash2,
} from "lucide-react";
import * as React from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type {
  ColumnSnapshot,
  OperationSpec,
  OperationValidationResult,
} from "@/lib/api/cleaning";
import type { EditableOperation } from "@/lib/cleaning";
import { cn } from "@/lib/utils";

const selectClassName = cn(
  "flex h-9 w-full rounded-md border border-border bg-surface px-2.5 text-sm shadow-card",
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-1",
);

interface OperationCardProps {
  op: EditableOperation;
  index: number;
  total: number;
  spec?: OperationSpec;
  columnsBefore: ColumnSnapshot[];
  /** Fresh validation result for this operation, or null while checking. */
  validation: OperationValidationResult | null;
  checking: boolean;
  onChange: (next: EditableOperation) => void;
  onMove: (delta: -1 | 1) => void;
  onRemove: () => void;
}

function StatusBadge({
  validation,
  checking,
}: {
  validation: OperationValidationResult | null;
  checking: boolean;
}) {
  if (validation) {
    if (validation.status === "valid") {
      return (
        <Badge variant="success" className="gap-1">
          <CheckCircle2 className="size-3" aria-hidden />
          Valid
        </Badge>
      );
    }
    if (validation.status === "invalid") {
      return (
        <Badge variant="secondary" className="gap-1 border-transparent bg-error/10 text-error">
          <AlertCircle className="size-3" aria-hidden />
          Invalid
        </Badge>
      );
    }
    return (
      <Badge variant="secondary" className="gap-1 border-transparent bg-warning/10 text-warning">
        <AlertTriangle className="size-3" aria-hidden />
        Skipped
      </Badge>
    );
  }
  return (
    <Badge variant="outline" className="gap-1">
      {checking ? (
        <Loader2 className="size-3 animate-spin" aria-hidden />
      ) : (
        <Info className="size-3" aria-hidden />
      )}
      {checking ? "Checking…" : "Pending"}
    </Badge>
  );
}

function ColumnPicker({
  op,
  label,
  spec,
  columnsBefore,
  onChange,
}: {
  op: EditableOperation;
  label: string;
  spec: OperationSpec;
  columnsBefore: ColumnSnapshot[];
  onChange: (next: EditableOperation) => void;
}) {
  const known = new Map(columnsBefore.map((column) => [column.name, column.dtype]));
  const options: { name: string; dtype: string | null }[] = columnsBefore.map((column) => ({
    name: column.name,
    dtype: column.dtype,
  }));
  for (const selected of op.columns) {
    if (!known.has(selected)) options.push({ name: selected, dtype: null });
  }

  const groupLabel = `Columns for ${label}`;

  if (spec.columns_mode === "none") return null;

  if (spec.columns_mode === "single") {
    const selected = op.columns[0] ?? "";
    const selectId = `op-${op.id}-column`;
    return (
      <div className="space-y-1.5">
        <label
          htmlFor={selectId}
          className="block text-xs font-medium text-muted-foreground"
        >
          Column
        </label>
        <select
          id={selectId}
          value={selected}
          onChange={(event) =>
            onChange({
              ...op,
              columns: event.target.value ? [event.target.value] : [],
            })
          }
          className={cn(selectClassName, "max-w-xs")}
        >
          <option value="">Select a column…</option>
          {options.map((option) => (
            <option key={option.name} value={option.name}>
              {option.name}
              {option.dtype ? ` (${option.dtype})` : " (not in schema)"}
            </option>
          ))}
        </select>
        <p className="text-[11px] text-muted-foreground">
          Columns available at this step in the pipeline.
        </p>
      </div>
    );
  }

  const toggle = (name: string) => {
    const selected = op.columns.includes(name);
    onChange({
      ...op,
      columns: selected ? op.columns.filter((column) => column !== name) : [...op.columns, name],
    });
  };

  return (
    <div className="space-y-1.5">
      <p className="text-xs font-medium text-muted-foreground">
        {spec.columns_mode === "optional" ? (
          <>
            Columns <span className="font-normal">(optional — leave empty for all columns)</span>
          </>
        ) : (
          "Columns"
        )}
      </p>
      {options.length === 0 ? (
        <p className="rounded-md border border-dashed border-border px-2.5 py-2 text-xs text-muted-foreground">
          No columns are available at this point in the pipeline.
        </p>
      ) : (
        <div role="group" aria-label={groupLabel} className="flex flex-wrap gap-1.5">
          {options.map((option) => {
            const selected = op.columns.includes(option.name);
            const stale = option.dtype === null;
            return (
              <button
                key={option.name}
                type="button"
                aria-pressed={selected}
                onClick={() => toggle(option.name)}
                title={
                  stale
                    ? "Not present in the schema before this operation — click to remove"
                    : `Toggle ${option.name}`
                }
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs transition-colors",
                  selected && !stale
                    ? "border-primary bg-accent-soft font-medium text-primary"
                    : stale
                      ? "border-error/50 bg-error/5 text-error"
                      : "border-border bg-surface text-muted-foreground hover:border-primary/40 hover:text-foreground",
                )}
              >
                <span className="font-mono">{option.name}</span>
                {option.dtype ? (
                  <span className="font-mono text-[10px] opacity-70">{option.dtype}</span>
                ) : null}
                {selected ? <Check className="size-3" aria-hidden /> : null}
              </button>
            );
          })}
        </div>
      )}
      <p className="text-[11px] text-muted-foreground">
        {spec.columns_mode === "optional"
          ? "When no columns are selected, the operation applies to every column at this step."
          : "Select one or more columns. Choices reflect earlier renames, drops and conversions."}
      </p>
    </div>
  );
}

function ReorderEditor({
  op,
  columnsBefore,
  onChange,
}: {
  op: EditableOperation;
  columnsBefore: ColumnSnapshot[];
  onChange: (next: EditableOperation) => void;
}) {
  const order = Array.isArray(op.config.order)
    ? op.config.order.filter((item): item is string => typeof item === "string")
    : [];
  const currentNames = columnsBefore.map((column) => column.name);
  const dtypeByName = new Map(columnsBefore.map((column) => [column.name, column.dtype]));
  const missing = currentNames.filter((name) => !order.includes(name));
  const unknown = order.filter((name) => !dtypeByName.has(name));
  const stale = missing.length > 0 || unknown.length > 0;
  const matchesCurrent =
    order.length === currentNames.length &&
    order.every((name, index) => name === currentNames[index]);

  const setOrder = (next: string[]) => onChange({ ...op, config: { ...op.config, order: next } });

  const move = (from: number, delta: -1 | 1) => {
    const to = from + delta;
    if (to < 0 || to >= order.length) return;
    const copy = [...order];
    const [item] = copy.splice(from, 1);
    copy.splice(to, 0, item);
    setOrder(copy);
  };

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs font-medium text-muted-foreground" id={`order-label-${op.id}`}>
          Column order (top to bottom)
        </p>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => setOrder(currentNames)}
          disabled={matchesCurrent}
        >
          <RotateCcw aria-hidden />
          Reset to current columns
        </Button>
      </div>

      {stale ? (
        <p className="rounded-md border border-warning/30 bg-warning/5 px-2.5 py-2 text-xs text-warning">
          The schema changed before this step.
          {missing.length > 0 ? ` Not in order: ${missing.join(", ")}.` : ""}
          {unknown.length > 0 ? ` No longer in schema: ${unknown.join(", ")}.` : ""}{" "}
          Use “Reset to current columns” to rebuild the order.
        </p>
      ) : null}

      {order.length === 0 ? (
        <p className="rounded-md border border-dashed border-border px-2.5 py-2 text-xs text-muted-foreground">
          No column order set yet. Use “Reset to current columns” to start from this step&apos;s
          schema.
        </p>
      ) : (
        <ol
          aria-labelledby={`order-label-${op.id}`}
          className="divide-y divide-border overflow-hidden rounded-md border border-border"
        >
          {order.map((name, position) => {
            const dtype = dtypeByName.get(name);
            return (
              <li key={`${name}-${position}`} className="flex items-center gap-2 px-2.5 py-1.5">
                <span className="w-5 shrink-0 text-right font-mono text-[11px] text-muted-foreground">
                  {position + 1}
                </span>
                <span className="min-w-0 flex-1 truncate font-mono text-xs text-foreground">
                  {name}
                </span>
                {dtype ? (
                  <Badge variant="secondary" className="shrink-0 font-mono font-normal">
                    {dtype}
                  </Badge>
                ) : (
                  <Badge
                    variant="secondary"
                    className="shrink-0 border-error/40 bg-transparent text-error"
                  >
                    not in schema
                  </Badge>
                )}
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="size-7 shrink-0"
                  aria-label={`Move ${name} up`}
                  disabled={position === 0}
                  onClick={() => move(position, -1)}
                >
                  <ArrowUp aria-hidden />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="size-7 shrink-0"
                  aria-label={`Move ${name} down`}
                  disabled={position === order.length - 1}
                  onClick={() => move(position, 1)}
                >
                  <ArrowDown aria-hidden />
                </Button>
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}

/**
 * One editable pipeline step: target columns, config fields, reorder UI,
 * move/remove controls and live validation feedback.
 */
export function OperationCard({
  op,
  index,
  total,
  spec,
  columnsBefore,
  validation,
  checking,
  onChange,
  onMove,
  onRemove,
}: OperationCardProps) {
  const label = spec?.label ?? op.type;
  const status = validation?.status ?? null;

  const updateConfig = (name: string, value: unknown) => {
    onChange({ ...op, config: { ...op.config, [name]: value } });
  };

  const visibleFields = (spec?.fields ?? []).filter(
    (field) =>
      !(
        op.type === "fill_missing" &&
        field.name === "value" &&
        op.config.strategy !== "constant"
      ),
  );

  return (
    <li
      className={cn(
        "rounded-lg border bg-surface p-4 shadow-card transition-colors",
        status === "invalid"
          ? "border-error/50"
          : status === "skipped"
            ? "border-dashed border-border"
            : "border-border",
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 items-start gap-2.5">
          <span className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-md bg-accent-soft font-mono text-xs font-semibold text-primary">
            {index + 1}
          </span>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-semibold tracking-tight text-foreground">{label}</h3>
              <StatusBadge validation={validation} checking={checking} />
            </div>
            <p className="mt-0.5 text-[11px] text-muted-foreground">
              {spec?.category ?? "Operation"}
              <span className="font-mono"> · {op.type}</span>
            </p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-0.5">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="size-7"
            aria-label={`Move ${label} up`}
            disabled={index === 0}
            onClick={() => onMove(-1)}
          >
            <ArrowUp aria-hidden />
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="size-7"
            aria-label={`Move ${label} down`}
            disabled={index === total - 1}
            onClick={() => onMove(1)}
          >
            <ArrowDown aria-hidden />
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="size-7 text-muted-foreground hover:text-error"
            aria-label={`Remove ${label}`}
            onClick={onRemove}
          >
            <Trash2 aria-hidden />
          </Button>
        </div>
      </div>

      <div className="mt-4 space-y-3">
        {op.type === "reorder_columns" ? (
          <ReorderEditor op={op} columnsBefore={columnsBefore} onChange={onChange} />
        ) : spec ? (
          <ColumnPicker
            op={op}
            label={label}
            spec={spec}
            columnsBefore={columnsBefore}
            onChange={onChange}
          />
        ) : null}

        {visibleFields.length > 0 ? (
          <div className="grid gap-3 sm:grid-cols-2">
            {visibleFields.map((field) => {
              const inputId = `op-${op.id}-${field.name}`;
              const helpId = field.help ? `${inputId}-help` : undefined;
              const raw = op.config[field.name];
              const value = raw === undefined || raw === null ? "" : String(raw);
              return (
                <div
                  key={field.name}
                  className={cn("space-y-1.5", field.kind === "text" && "sm:col-span-2")}
                >
                  <label
                    htmlFor={inputId}
                    className="block text-xs font-medium text-muted-foreground"
                  >
                    {field.label}
                    {!field.required ? (
                      <span className="font-normal"> (optional)</span>
                    ) : null}
                  </label>
                  {field.kind === "select" ? (
                    <select
                      id={inputId}
                      value={value}
                      onChange={(event) => updateConfig(field.name, event.target.value)}
                      aria-describedby={helpId}
                      className={selectClassName}
                    >
                      {field.options.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <Input
                      id={inputId}
                      type={field.kind === "number" ? "number" : "text"}
                      step={field.kind === "number" ? "any" : undefined}
                      inputMode={field.kind === "number" ? "decimal" : undefined}
                      value={value}
                      placeholder={field.placeholder ?? undefined}
                      onChange={(event) => updateConfig(field.name, event.target.value)}
                      aria-describedby={helpId}
                      autoComplete="off"
                      spellCheck={false}
                    />
                  )}
                  {field.help ? (
                    <p id={helpId} className="text-[11px] leading-snug text-muted-foreground">
                      {field.help}
                    </p>
                  ) : null}
                </div>
              );
            })}
          </div>
        ) : null}

        {spec?.notes ? (
          <div className="flex items-start gap-2 rounded-md bg-muted/60 px-3 py-2 text-xs leading-relaxed text-muted-foreground">
            <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            <p>{spec.notes}</p>
          </div>
        ) : null}

        {validation ? (
          <div
            className="space-y-1.5"
            role={validation.errors.length > 0 ? "alert" : undefined}
          >
            {validation.errors.map((error, errorIndex) => (
              <p
                key={`error-${errorIndex}`}
                className="flex items-start gap-1.5 text-xs leading-snug text-error"
              >
                <AlertCircle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                <span>{error}</span>
              </p>
            ))}
            {validation.warnings.map((warning, warningIndex) => (
              <p
                key={`warning-${warningIndex}`}
                className="flex items-start gap-1.5 text-xs leading-snug text-warning"
              >
                <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                <span>{warning}</span>
              </p>
            ))}
            {validation.status === "valid" ? (
              <p className="text-xs leading-relaxed text-muted-foreground">
                {validation.summary ? (
                  <span className="font-medium text-foreground">{validation.summary}</span>
                ) : null}
                {validation.summary && validation.impact ? " — " : null}
                {validation.impact}
              </p>
            ) : null}
          </div>
        ) : null}
      </div>
    </li>
  );
}
