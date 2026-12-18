"use client";

import { AlertCircle, Loader2, Play, Sparkles } from "lucide-react";
import * as React from "react";

import { ErrorState } from "@/components/feedback/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  previewCleaningPipeline,
  validateCleaningPipeline,
  type CleaningOperation,
  type ColumnSnapshot,
  type OperationSpec,
  type PipelineValidationResponse,
  type PreviewResponse,
} from "@/lib/api/cleaning";
import type { DatasetDetail } from "@/lib/api/types";
import {
  buildOperationPayload,
  createEditableOperation,
  projectSchema,
  toSpecMap,
  type EditableOperation,
} from "@/lib/cleaning";
import { useApplyPipeline, useCleaningOperations } from "@/lib/hooks/use-cleaning";

import { ApplyDialog } from "./apply-dialog";
import {
  CleaningHeader,
  type CleaningPreviewState,
  type CleaningValidationState,
} from "./cleaning-header";
import { OperationsPanel } from "./operations-panel";
import { PipelineEditor } from "./pipeline-editor";
import { PipelineHistory } from "./pipeline-history";
import { PreviewPanel } from "./preview-panel";

const VALIDATE_DEBOUNCE_MS = 350;
const MAX_OPERATIONS = 200;

export function CleaningWorkspace({ dataset }: { dataset: DatasetDetail }) {
  const datasetId = dataset.id;
  const catalogQuery = useCleaningOperations();
  const specs = React.useMemo<OperationSpec[]>(
    () => catalogQuery.data ?? [],
    [catalogQuery.data],
  );
  const specMap = React.useMemo(() => toSpecMap(specs), [specs]);
  const sourceSchema = React.useMemo<ColumnSnapshot[]>(
    () =>
      dataset.columns.map((column) => ({ name: column.name, dtype: column.dtype })),
    [dataset.columns],
  );

  // ---------------------------------------------------------------- pipeline state
  const [operations, setOperations] = React.useState<EditableOperation[]>([]);
  const counterRef = React.useRef(0);

  const payload = React.useMemo<CleaningOperation[]>(
    () => buildOperationPayload(operations, specMap),
    [operations, specMap],
  );
  const signature = React.useMemo(() => JSON.stringify(payload), [payload]);
  const latestSignatureRef = React.useRef(signature);
  latestSignatureRef.current = signature;

  // ------------------------------------------------------------------- validation
  const [validation, setValidation] = React.useState<PipelineValidationResponse | null>(
    null,
  );
  const [validationSignature, setValidationSignature] = React.useState<string | null>(null);
  const [validating, setValidating] = React.useState(false);
  const [validationError, setValidationError] = React.useState<string | null>(null);
  const [validationNonce, setValidationNonce] = React.useState(0);
  const validationSeqRef = React.useRef(0);

  React.useEffect(() => {
    const seq = ++validationSeqRef.current;
    if (operations.length === 0) {
      setValidation(null);
      setValidationSignature(null);
      setValidationError(null);
      setValidating(false);
      return;
    }
    setValidating(true);
    setValidationError(null);
    const timer = window.setTimeout(() => {
      validateCleaningPipeline(datasetId, payload)
        .then((result) => {
          if (seq !== validationSeqRef.current) return;
          setValidation(result);
          setValidationSignature(signature);
        })
        .catch((error: unknown) => {
          if (seq !== validationSeqRef.current) return;
          setValidation(null);
          setValidationSignature(null);
          setValidationError(
            error instanceof Error ? error.message : "The validation request failed.",
          );
        })
        .finally(() => {
          if (seq === validationSeqRef.current) setValidating(false);
        });
    }, VALIDATE_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [datasetId, payload, signature, validationNonce, operations.length]);

  const freshValidation =
    validation && validationSignature === signature && !validating ? validation : null;

  // ---------------------------------------------------------------------- preview
  const [preview, setPreview] = React.useState<PreviewResponse | null>(null);
  const [previewSignature, setPreviewSignature] = React.useState<string | null>(null);
  const [previewPending, setPreviewPending] = React.useState(false);
  const [previewError, setPreviewError] = React.useState<string | null>(null);
  const [previewLimit, setPreviewLimit] = React.useState(20);
  const previewSeqRef = React.useRef(0);

  React.useEffect(() => {
    if (operations.length === 0) {
      previewSeqRef.current += 1;
      setPreview(null);
      setPreviewSignature(null);
      setPreviewError(null);
      setPreviewPending(false);
    }
  }, [operations.length]);

  const runPreview = React.useCallback(
    async (limitOverride?: number) => {
      if (operations.length === 0) return;
      const limit = limitOverride ?? previewLimit;
      const requestSignature = signature;
      const snapshot = payload;
      const seq = ++previewSeqRef.current;
      setPreviewPending(true);
      setPreviewError(null);
      try {
        const result = await previewCleaningPipeline(datasetId, snapshot, limit);
        if (seq !== previewSeqRef.current) return;
        if (requestSignature !== latestSignatureRef.current) return; // pipeline changed mid-flight
        setPreview(result);
        setPreviewSignature(requestSignature);
      } catch (error: unknown) {
        if (seq !== previewSeqRef.current) return;
        setPreview(null);
        setPreviewSignature(null);
        setPreviewError(
          error instanceof Error ? error.message : "The preview request failed.",
        );
      } finally {
        if (seq === previewSeqRef.current) setPreviewPending(false);
      }
    },
    [datasetId, operations.length, payload, previewLimit, signature],
  );

  const handleLimitChange = (limit: number) => {
    setPreviewLimit(limit);
    if (preview && operations.length > 0) {
      void runPreview(limit);
    }
  };

  // ------------------------------------------------------------------------ apply
  const applyMutation = useApplyPipeline(datasetId);
  const [applyOpen, setApplyOpen] = React.useState(false);

  const openApply = () => {
    applyMutation.reset();
    setApplyOpen(true);
  };
  const closeApply = React.useCallback(() => {
    setApplyOpen(false);
    applyMutation.reset();
  }, [applyMutation]);
  const confirmApply = () => {
    if (applyMutation.isPending) return;
    applyMutation.mutate(payload);
  };

  // ------------------------------------------------------------- pipeline editing
  const addOperation = (spec: OperationSpec) => {
    if (operations.length >= MAX_OPERATIONS) return;
    const projected =
      freshValidation && freshValidation.result_columns
        ? freshValidation.result_columns
        : projectSchema(sourceSchema, operations, operations.length);
    let id = "";
    do {
      counterRef.current += 1;
      id = `op-${counterRef.current}`;
    } while (operations.some((op) => op.id === id));
    setOperations((previous) => [
      ...previous,
      createEditableOperation(id, spec, projected),
    ]);
  };

  const updateOperation = React.useCallback((id: string, next: EditableOperation) => {
    setOperations((previous) => previous.map((op) => (op.id === id ? next : op)));
  }, []);

  const moveOperation = React.useCallback((index: number, delta: -1 | 1) => {
    setOperations((previous) => {
      const target = index + delta;
      if (target < 0 || target >= previous.length) return previous;
      const copy = [...previous];
      const [item] = copy.splice(index, 1);
      copy.splice(target, 0, item);
      return copy;
    });
  }, []);

  const removeOperation = React.useCallback((id: string) => {
    setOperations((previous) => previous.filter((op) => op.id !== id));
  }, []);

  const clearPipeline = React.useCallback(() => {
    setOperations([]);
  }, []);

  // -------------------------------------------------- assistant operation hand-off
  // The AI Assistant can preload *suggested* operations through sessionStorage.
  // Nothing is applied here: the user reviews, previews and applies explicitly.
  const [assistantPrefillCount, setAssistantPrefillCount] = React.useState(0);
  const prefillAppliedRef = React.useRef(false);
  React.useEffect(() => {
    if (prefillAppliedRef.current || specs.length === 0) return;
    prefillAppliedRef.current = true;
    let raw: string | null = null;
    try {
      raw = window.sessionStorage.getItem("dw.cleaning.prefill");
    } catch {
      return;
    }
    if (!raw) return;
    try {
      window.sessionStorage.removeItem("dw.cleaning.prefill");
    } catch {
      // ignore storage failures
    }
    let stored:
      | {
          datasetId?: string;
          operations?: { type: string; columns?: string[]; config?: Record<string, unknown> }[];
        }
      | null = null;
    try {
      stored = JSON.parse(raw);
    } catch {
      return;
    }
    if (!stored || stored.datasetId !== datasetId || !Array.isArray(stored.operations)) return;
    const preloaded: EditableOperation[] = [];
    for (const operation of stored.operations.slice(0, MAX_OPERATIONS)) {
      const spec = specMap[operation.type];
      if (!spec) continue;
      counterRef.current += 1;
      const base = createEditableOperation(
        `op-${counterRef.current}`,
        spec,
        projectSchema(sourceSchema, preloaded, preloaded.length),
      );
      preloaded.push({
        ...base,
        columns: [...(operation.columns ?? [])],
        config: { ...base.config, ...(operation.config ?? {}) },
      });
    }
    if (preloaded.length > 0) {
      setOperations(preloaded);
      setAssistantPrefillCount(preloaded.length);
    }
  }, [datasetId, specs.length, specMap, sourceSchema]);

  const columnsBefore = React.useCallback(
    (index: number, operationId: string): ColumnSnapshot[] => {
      if (freshValidation) {
        const entry = freshValidation.operations.find(
          (item) => item.operation_id === operationId,
        );
        if (entry && entry.columns_before.length > 0) return entry.columns_before;
      }
      return projectSchema(sourceSchema, operations, index);
    },
    [freshValidation, operations, sourceSchema],
  );

  // ------------------------------------------------------------------ derived UI
  const validationState: CleaningValidationState =
    operations.length === 0
      ? "empty"
      : validating || (!freshValidation && !validationError)
        ? "checking"
        : validationError
          ? "error"
          : freshValidation?.valid
            ? "valid"
            : "invalid";

  const previewState: CleaningPreviewState =
    preview === null
      ? "none"
      : previewSignature !== signature
        ? "stale"
        : preview.valid
          ? "fresh"
          : "invalid";

  const previewStale = preview !== null && previewSignature !== signature;
  const canPreview = operations.length > 0 && !previewPending;
  const canApply =
    operations.length > 0 && freshValidation?.valid === true && !validating;

  const actionHint =
    operations.length === 0
      ? "Add operations from the panel to build a pipeline."
      : validating || !freshValidation
        ? "Checking pipeline validity against the dataset…"
        : !freshValidation.valid
          ? "Fix the invalid operations to enable Apply."
          : "Apply creates a new dataset; the source dataset is never modified.";

  // --------------------------------------------------------------- catalog states
  if (catalogQuery.isPending) {
    return (
      <>
        <CleaningHeader
          dataset={dataset}
          operationCount={0}
          validationState="empty"
          previewState="none"
        />
        <div className="grid gap-5 lg:grid-cols-[272px_minmax(0,1fr)]" aria-label="Loading cleaning studio">
          <Skeleton className="h-[420px] w-full" />
          <div className="space-y-4">
            <Skeleton className="h-44 w-full" />
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-64 w-full" />
          </div>
        </div>
      </>
    );
  }

  if (catalogQuery.isError) {
    return (
      <>
        <CleaningHeader
          dataset={dataset}
          operationCount={0}
          validationState="error"
          previewState="none"
        />
        <ErrorState
          title="Could not load cleaning operations"
          message={
            catalogQuery.error instanceof Error
              ? catalogQuery.error.message
              : "The operation catalog could not be loaded."
          }
          onRetry={() => void catalogQuery.refetch()}
        />
      </>
    );
  }

  return (
    <>
      <CleaningHeader
        dataset={dataset}
        operationCount={operations.length}
        validationState={validationState}
        previewState={previewState}
      />

      {assistantPrefillCount > 0 ? (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-lg border border-primary/20 bg-accent-soft px-4 py-3 text-sm">
          <Sparkles className="size-4 shrink-0 text-primary" aria-hidden />
          <p className="min-w-0 flex-1 text-foreground">
            Loaded <strong>{assistantPrefillCount}</strong> operation(s) suggested by the AI
            Assistant. Nothing has been changed yet - review each step, run a preview and apply
            only if the result looks right.
          </p>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setAssistantPrefillCount(0)}
          >
            Dismiss
          </Button>
        </div>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-[272px_minmax(0,1fr)] lg:items-start">
        <OperationsPanel
          specs={specs}
          onAdd={addOperation}
          disabled={operations.length >= MAX_OPERATIONS}
        />

        <div className="min-w-0 space-y-4">
          {validationError ? (
            <div
              role="alert"
              className="flex flex-wrap items-center gap-3 rounded-lg border border-error/30 bg-error/5 px-4 py-3 text-sm text-error"
            >
              <AlertCircle className="size-4 shrink-0" aria-hidden />
              <span className="min-w-0 flex-1">
                Could not validate the pipeline: {validationError}
              </span>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setValidationNonce((value) => value + 1)}
              >
                Try again
              </Button>
            </div>
          ) : null}

          <PipelineEditor
            operations={operations}
            specMap={specMap}
            columnsBefore={columnsBefore}
            validation={freshValidation}
            validating={validating}
            onUpdate={updateOperation}
            onMove={moveOperation}
            onRemove={removeOperation}
            onClear={clearPipeline}
          />

          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-xs text-muted-foreground" aria-live="polite">
              {actionHint}
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => void runPreview()}
                disabled={!canPreview}
              >
                {previewPending ? (
                  <Loader2 className="animate-spin" aria-hidden />
                ) : (
                  <Play aria-hidden />
                )}
                Preview changes
              </Button>
              <Button type="button" onClick={openApply} disabled={!canApply}>
                <Sparkles aria-hidden />
                Apply pipeline
              </Button>
            </div>
          </div>

          <PreviewPanel
            preview={preview}
            stale={previewStale}
            pending={previewPending}
            error={previewError}
            previewLimit={previewLimit}
            onLimitChange={handleLimitChange}
            onRun={() => void runPreview()}
            canRun={canPreview}
            hasOperations={operations.length > 0}
          />

          <PipelineHistory datasetId={datasetId} specMap={specMap} />
        </div>
      </div>

      <ApplyDialog
        open={applyOpen}
        dataset={dataset}
        operations={payload}
        specMap={specMap}
        validation={freshValidation}
        pending={applyMutation.isPending}
        error={
          applyMutation.error instanceof Error ? applyMutation.error.message : null
        }
        result={applyMutation.data ?? null}
        onClose={closeApply}
        onConfirm={confirmApply}
      />
    </>
  );
}
