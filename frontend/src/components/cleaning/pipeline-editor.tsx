"use client";

import {
  AlertCircle,
  CheckCircle2,
  ListChecks,
  Loader2,
  Trash2,
} from "lucide-react";
import * as React from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type {
  ColumnSnapshot,
  PipelineValidationResponse,
} from "@/lib/api/cleaning";
import type { EditableOperation, SpecMap } from "@/lib/cleaning";

import { OperationCard } from "./operation-card";

interface PipelineEditorProps {
  operations: EditableOperation[];
  specMap: SpecMap;
  columnsBefore: (index: number, operationId: string) => ColumnSnapshot[];
  validation: PipelineValidationResponse | null;
  validating: boolean;
  onUpdate: (id: string, next: EditableOperation) => void;
  onMove: (index: number, delta: -1 | 1) => void;
  onRemove: (id: string) => void;
  onClear: () => void;
}

/**
 * Ordered pipeline editor. Every card renders live validation feedback from
 * the backend (stateful: each step is checked against the schema produced by
 * the steps above it).
 */
export function PipelineEditor({
  operations,
  specMap,
  columnsBefore,
  validation,
  validating,
  onUpdate,
  onMove,
  onRemove,
  onClear,
}: PipelineEditorProps) {
  const validationById = React.useMemo(() => {
    const map = new Map<string, PipelineValidationResponse["operations"][number]>();
    if (validation) {
      for (const result of validation.operations) map.set(result.operation_id, result);
    }
    return map;
  }, [validation]);

  const validCount = validation?.operations.filter((op) => op.status === "valid").length ?? 0;
  const problemCount = validation ? validation.operations.length - validCount : 0;

  return (
    <section aria-labelledby="pipeline-heading">
      <div className="rounded-lg border border-border bg-surface shadow-card">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-4 py-3.5 sm:px-5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="pipeline-heading" className="text-base font-semibold tracking-tight">
              Pipeline
            </h2>
            <Badge variant="secondary" className="font-mono font-normal">
              {operations.length} operation{operations.length === 1 ? "" : "s"}
            </Badge>
            {validating ? (
              <span className="inline-flex items-center gap-1 text-[11px] text-muted-foreground">
                <Loader2 className="size-3 animate-spin" aria-hidden />
                Validating…
              </span>
            ) : null}
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onClear}
            disabled={operations.length === 0}
          >
            <Trash2 aria-hidden />
            Clear pipeline
          </Button>
        </div>

        <div className="p-4 sm:p-5">
          {operations.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border px-6 py-10 text-center">
              <span className="flex size-10 items-center justify-center rounded-md bg-muted">
                <ListChecks className="size-5 text-muted-foreground" aria-hidden />
              </span>
              <h3 className="mt-3 text-sm font-semibold text-foreground">
                Your pipeline is empty
              </h3>
              <p className="mt-1 max-w-md text-sm text-muted-foreground">
                Add operations from the panel. Steps run in order from top to bottom, and each
                step is validated against the columns and data produced by the steps above it.
              </p>
            </div>
          ) : (
            <ol aria-label="Cleaning pipeline steps" className="space-y-3">
              {operations.map((op, index) => (
                <OperationCard
                  key={op.id}
                  op={op}
                  index={index}
                  total={operations.length}
                  spec={specMap[op.type]}
                  columnsBefore={columnsBefore(index, op.id)}
                  validation={validationById.get(op.id) ?? null}
                  checking={validating}
                  onChange={(next) => onUpdate(op.id, next)}
                  onMove={(delta) => onMove(index, delta)}
                  onRemove={() => onRemove(op.id)}
                />
              ))}
            </ol>
          )}

          {operations.length > 0 ? (
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-border pt-3 text-xs">
              {validating ? (
                <p className="inline-flex items-center gap-1.5 text-muted-foreground">
                  <Loader2 className="size-3.5 animate-spin" aria-hidden />
                  Validating pipeline against the dataset…
                </p>
              ) : !validation ? (
                <p className="text-muted-foreground">
                  Validation result unavailable. See the error above and try again.
                </p>
              ) : validation.valid ? (
                <p className="inline-flex items-center gap-1.5 font-medium text-success">
                  <CheckCircle2 className="size-3.5" aria-hidden />
                  Pipeline valid — all {validCount} operation
                  {validCount === 1 ? "" : "s"} can be previewed and applied.
                </p>
              ) : (
                <p className="inline-flex items-center gap-1.5 font-medium text-error">
                  <AlertCircle className="size-3.5" aria-hidden />
                  Pipeline invalid — {problemCount} operation{problemCount === 1 ? "" : "s"} need
                  attention before applying.
                </p>
              )}
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}
