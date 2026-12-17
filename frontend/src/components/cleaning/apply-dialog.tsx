"use client";

import {
  AlertCircle,
  BarChart3,
  CheckCircle2,
  Download,
  Info,
  Loader2,
  Sparkles,
  X,
} from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { datasetDownloadUrl } from "@/lib/api/datasets";
import type {
  ApplyResponse,
  CleaningOperation,
  PipelineValidationResponse,
} from "@/lib/api/cleaning";
import type { DatasetDetail } from "@/lib/api/types";
import { describeOperationConfig, type SpecMap } from "@/lib/cleaning";
import { formatBytes, formatDate, formatInt } from "@/lib/utils";

interface ApplyDialogProps {
  open: boolean;
  dataset: DatasetDetail;
  operations: CleaningOperation[];
  specMap: SpecMap;
  validation: PipelineValidationResponse | null;
  pending: boolean;
  error: string | null;
  result: ApplyResponse | null;
  onClose: () => void;
  onConfirm: () => void;
}

/**
 * Apply workflow dialog: confirms the source dataset and ordered operations,
 * explains that a new dataset will be created, and on success links to the
 * generated dataset's detail page, analysis workspace and CSV download.
 */
export function ApplyDialog({
  open,
  dataset,
  operations,
  specMap,
  validation,
  pending,
  error,
  result,
  onClose,
  onConfirm,
}: ApplyDialogProps) {
  const dialogRef = React.useRef<HTMLDivElement>(null);
  const onCloseRef = React.useRef(onClose);
  const pendingRef = React.useRef(pending);
  onCloseRef.current = onClose;
  pendingRef.current = pending;

  React.useEffect(() => {
    if (!open) return;
    const previouslyFocused =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const focusTimer = window.setTimeout(() => dialogRef.current?.focus(), 0);

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !pendingRef.current) {
        event.preventDefault();
        onCloseRef.current();
      }
      if (event.key === "Tab" && dialogRef.current) {
        const focusable = dialogRef.current.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])',
        );
        if (focusable.length === 0) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        const active = document.activeElement;
        if (event.shiftKey && (active === first || active === dialogRef.current)) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && active === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.clearTimeout(focusTimer);
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = previousOverflow;
      previouslyFocused?.focus?.();
    };
  }, [open]);

  if (!open) return null;

  const validationById = new Map(
    (validation?.operations ?? []).map((item) => [item.operation_id, item]),
  );

  return (
    <div className="fixed inset-0 z-[70] flex items-end justify-center sm:items-center sm:p-6">
      <div
        className="absolute inset-0 bg-foreground/40"
        aria-hidden
        onClick={() => {
          if (!pendingRef.current) onCloseRef.current();
        }}
      />
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="apply-dialog-title"
        tabIndex={-1}
        className="relative max-h-[92vh] w-full max-w-xl overflow-y-auto rounded-t-lg border border-border bg-surface p-5 shadow-xl focus-visible:outline-none sm:rounded-lg sm:p-6"
      >
        {result ? (
          <>
            <div className="flex items-start gap-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-md bg-success/10">
                <CheckCircle2 className="size-5 text-success" aria-hidden />
              </span>
              <div className="min-w-0 flex-1">
                <h2
                  id="apply-dialog-title"
                  className="text-lg font-semibold tracking-tight text-foreground"
                >
                  Cleaned dataset created
                </h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  The pipeline ran successfully and produced a new dataset. Your original dataset
                  and its file are unchanged.
                </p>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="-mr-1 -mt-1 size-8 shrink-0"
                aria-label="Close dialog"
                onClick={onClose}
              >
                <X aria-hidden />
              </Button>
            </div>

            <div className="mt-5 rounded-md border border-border bg-muted/40 p-4">
              <div className="flex flex-wrap items-center gap-2">
                <p className="min-w-0 flex-1 truncate text-sm font-medium text-foreground">
                  {result.dataset.original_filename}
                </p>
                <Badge variant="success" className="gap-1">
                  <CheckCircle2 className="size-3" aria-hidden />
                  Generated
                </Badge>
              </div>
              <p className="mt-1 font-mono text-xs text-muted-foreground">
                {formatInt(result.dataset.row_count)} rows ×{" "}
                {formatInt(result.dataset.column_count)} columns ·{" "}
                {formatBytes(result.dataset.file_size_bytes)}
              </p>
              <dl className="mt-3 grid gap-1.5 text-xs">
                <div className="flex flex-wrap gap-x-2">
                  <dt className="shrink-0 text-muted-foreground">Dataset ID</dt>
                  <dd className="min-w-0 break-all font-mono text-foreground">
                    {result.dataset.id}
                  </dd>
                </div>
                <div className="flex flex-wrap gap-x-2">
                  <dt className="shrink-0 text-muted-foreground">Pipeline</dt>
                  <dd className="min-w-0 break-all font-mono text-foreground">
                    {result.pipeline.id}
                  </dd>
                </div>
                <div className="flex flex-wrap gap-x-2">
                  <dt className="shrink-0 text-muted-foreground">Status</dt>
                  <dd className="text-foreground">
                    {result.pipeline.status} · {result.pipeline.operations.length} operation
                    {result.pipeline.operations.length === 1 ? "" : "s"} executed
                    {result.pipeline.executed_at
                      ? ` · ${formatDate(result.pipeline.executed_at)}`
                      : ""}
                  </dd>
                </div>
                <div className="flex flex-wrap gap-x-2">
                  <dt className="shrink-0 text-muted-foreground">Source</dt>
                  <dd className="min-w-0 truncate text-foreground">
                    {dataset.original_filename} (unchanged)
                  </dd>
                </div>
              </dl>
            </div>

            <div className="mt-5 flex flex-wrap gap-2">
              <Button asChild>
                <Link href={`/datasets/${result.dataset.id}`}>
                  <CheckCircle2 aria-hidden />
                  Open dataset
                </Link>
              </Button>
              <Button asChild variant="outline">
                <Link href={`/datasets/${result.dataset.id}/analysis`}>
                  <BarChart3 aria-hidden />
                  Open analysis
                </Link>
              </Button>
              <Button asChild variant="outline">
                <a href={datasetDownloadUrl(result.dataset.id)} download>
                  <Download aria-hidden />
                  Download CSV
                </a>
              </Button>
            </div>

            <div className="mt-4 flex justify-end border-t border-border pt-4">
              <Button type="button" variant="ghost" onClick={onClose}>
                Close
              </Button>
            </div>
          </>
        ) : (
          <>
            <div className="flex items-start gap-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-md bg-accent-soft">
                <Sparkles className="size-5 text-primary" aria-hidden />
              </span>
              <div className="min-w-0 flex-1">
                <h2
                  id="apply-dialog-title"
                  className="text-lg font-semibold tracking-tight text-foreground"
                >
                  Apply cleaning pipeline?
                </h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  Review what will happen before a new cleaned dataset is created.
                </p>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="-mr-1 -mt-1 size-8 shrink-0"
                aria-label="Close dialog"
                disabled={pending}
                onClick={onClose}
              >
                <X aria-hidden />
              </Button>
            </div>

            <div className="mt-4 space-y-3">
              <section
                aria-label="Source dataset"
                className="rounded-md border border-border p-3.5"
              >
                <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
                  Source dataset (read-only, never modified)
                </p>
                <p className="mt-1 break-all text-sm font-medium text-foreground">
                  {dataset.original_filename}
                </p>
                <p className="mt-0.5 break-all font-mono text-[11px] text-muted-foreground">
                  {dataset.id}
                </p>
                <p className="mt-1 font-mono text-xs text-muted-foreground">
                  {formatInt(dataset.row_count)} rows × {formatInt(dataset.column_count)} columns
                </p>
              </section>

              <section aria-label="Operations to apply">
                <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
                  Operations to execute ({operations.length}) — top to bottom
                </p>
                <ol className="mt-2 max-h-56 space-y-1.5 overflow-y-auto pr-1">
                  {operations.map((op, index) => {
                    const spec = specMap[op.type];
                    const opValidation = validationById.get(op.id);
                    const configSummary = describeOperationConfig(op, spec);
                    return (
                      <li
                        key={op.id}
                        className="flex items-start gap-2.5 rounded-md border border-border bg-muted/30 px-2.5 py-2"
                      >
                        <span className="mt-0.5 font-mono text-[11px] text-muted-foreground">
                          {index + 1}
                        </span>
                        <div className="min-w-0 flex-1">
                          <p className="text-xs font-medium text-foreground">
                            {spec?.label ?? op.type}
                          </p>
                          {configSummary ? (
                            <p className="mt-0.5 break-words text-[11px] text-muted-foreground">
                              {configSummary}
                            </p>
                          ) : null}
                          {opValidation?.impact ? (
                            <p className="mt-0.5 text-[11px] text-muted-foreground">
                              {opValidation.impact}
                            </p>
                          ) : null}
                        </div>
                      </li>
                    );
                  })}
                </ol>
              </section>

              <div className="flex items-start gap-2 rounded-md border border-primary/25 bg-accent-soft px-3 py-2.5 text-xs leading-relaxed text-foreground">
                <Info className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
                <p>
                  This creates a <strong>new dataset</strong> as a cleaned copy and stores the
                  pipeline definition so the result is reproducible. The source dataset is never
                  modified and stays available. The generated dataset can be opened in Dataset
                  details and Analysis, profiled, and downloaded as CSV.
                </p>
              </div>
            </div>

            {error ? (
              <div
                role="alert"
                className="mt-3 flex items-start gap-2 rounded-md border border-error/30 bg-error/5 px-3 py-2.5 text-xs text-error"
              >
                <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
                <span className="min-w-0 break-words">{error}</span>
              </div>
            ) : null}

            <div className="mt-5 flex flex-col-reverse gap-2 border-t border-border pt-4 sm:flex-row sm:justify-end">
              <Button type="button" variant="outline" onClick={onClose} disabled={pending}>
                Cancel
              </Button>
              <Button type="button" onClick={onConfirm} disabled={pending}>
                {pending ? (
                  <Loader2 className="animate-spin" aria-hidden />
                ) : (
                  <Sparkles aria-hidden />
                )}
                {pending ? "Applying pipeline…" : "Apply & create dataset"}
              </Button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
