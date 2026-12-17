"use client";

import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Eye,
  Info,
  Loader2,
  Play,
} from "lucide-react";
import * as React from "react";

import { PreviewTable } from "@/components/datasets/preview-table";
import { ErrorState } from "@/components/feedback/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  toColumnInfo,
  type ColumnSnapshot,
  type PreviewResponse,
  type RowPreview,
  type TableSummary,
} from "@/lib/api/cleaning";
import { cn, formatInt } from "@/lib/utils";

const selectClassName = cn(
  "h-8 rounded-md border border-border bg-surface px-2 text-xs shadow-card",
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-1 disabled:opacity-50",
);

const PREVIEW_ROW_OPTIONS = [10, 20, 50, 100];

function formatDelta(delta: number): string {
  if (delta === 0) return "No change";
  return `${delta > 0 ? "+" : "−"}${formatInt(Math.abs(delta))} vs original`;
}

function CompareTile({
  label,
  before,
  after,
  delta,
}: {
  label: string;
  before: number;
  after: number;
  delta: number;
}) {
  return (
    <div className="rounded-md border border-border bg-surface px-3.5 py-3">
      <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
        {label}
      </p>
      <p className="mt-1 flex flex-wrap items-center gap-1.5 font-mono text-base font-semibold text-foreground">
        <span className={cn(delta !== 0 && "text-muted-foreground")}>{formatInt(before)}</span>
        <ArrowRight className="size-3.5 text-muted-foreground" aria-hidden />
        <span>{formatInt(after)}</span>
      </p>
      <p
        className={cn(
          "mt-0.5 text-xs",
          delta === 0 ? "text-muted-foreground" : "font-medium text-primary",
        )}
      >
        {formatDelta(delta)}
      </p>
    </div>
  );
}

function SimpleTile({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-md border border-border bg-surface px-3.5 py-3">
      <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
        {label}
      </p>
      <p className="mt-1 font-mono text-base font-semibold text-foreground">{formatInt(value)}</p>
    </div>
  );
}

function SampleTable({
  title,
  note,
  columns,
  preview,
}: {
  title: string;
  note: string;
  columns: ColumnSnapshot[];
  preview: RowPreview;
}) {
  return (
    <figure className="min-w-0">
      <figcaption className="mb-1.5 space-y-0.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-semibold text-foreground">{title}</span>
          <span className="font-mono text-[11px] text-muted-foreground">
            {preview.returned === 0
              ? "0 rows"
              : `Showing ${formatInt(preview.returned)} of ${formatInt(preview.total_rows)} row${
                  preview.total_rows === 1 ? "" : "s"
                }`}
            {preview.truncated ? " · sample" : ""}
          </span>
        </div>
        <p className="text-[11px] text-muted-foreground">{note}</p>
      </figcaption>
      <PreviewTable columns={toColumnInfo(columns)} rows={preview.rows} />
      {preview.truncated ? (
        <p className="mt-1.5 text-[11px] text-muted-foreground">
          Sample only — the full dataset has {formatInt(preview.total_rows)} rows. Counts and
          statistics above are exact over the full dataset.
        </p>
      ) : null}
    </figure>
  );
}

function BeforeSummary({ before }: { before: TableSummary }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <SimpleTile label="Rows" value={before.rows} />
      <SimpleTile label="Columns" value={before.columns} />
      <SimpleTile label="Missing cells" value={before.missing_cells} />
      <SimpleTile label="Duplicate rows" value={before.duplicate_rows} />
    </div>
  );
}

interface PreviewPanelProps {
  preview: PreviewResponse | null;
  stale: boolean;
  pending: boolean;
  error: string | null;
  previewLimit: number;
  onLimitChange: (limit: number) => void;
  onRun: () => void;
  canRun: boolean;
  hasOperations: boolean;
}

/**
 * Preview panel: exact before/after aggregate statistics over the full
 * dataset, detected schema/dtype changes, operation results, warnings and
 * clearly-labelled limited row samples of the original and transformed data.
 */
export function PreviewPanel({
  preview,
  stale,
  pending,
  error,
  previewLimit,
  onLimitChange,
  onRun,
  canRun,
  hasOperations,
}: PreviewPanelProps) {
  const validResult =
    preview && preview.valid && preview.after && preview.changes && preview.transformed_preview
      ? {
          after: preview.after,
          changes: preview.changes,
          transformed: preview.transformed_preview,
        }
      : null;

  const hasSchemaChanges =
    validResult !== null &&
    (validResult.changes.dtype_changes.length > 0 ||
      validResult.changes.renamed_columns.length > 0 ||
      validResult.changes.removed_columns.length > 0 ||
      validResult.changes.added_columns.length > 0);

  return (
    <section aria-labelledby="preview-heading">
      <div className="rounded-lg border border-border bg-surface shadow-card">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border px-4 py-3.5 sm:px-5">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 id="preview-heading" className="text-base font-semibold tracking-tight">
                Preview
              </h2>
              <Badge variant="secondary">Temporary — not saved</Badge>
              <Badge variant="outline">Stats: full dataset</Badge>
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              Runs the real pipeline in memory against the source dataset. Nothing is written
              until you apply.
            </p>
          </div>
          <label className="flex shrink-0 items-center gap-2 text-xs text-muted-foreground">
            Preview rows
            <select
              value={previewLimit}
              onChange={(event) => onLimitChange(Number(event.target.value))}
              disabled={pending}
              className={selectClassName}
              aria-label="Rows shown in each sample table"
            >
              {PREVIEW_ROW_OPTIONS.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="space-y-5 p-4 sm:p-5">
          {error ? (
            <ErrorState
              title="Preview failed"
              message={error}
              onRetry={hasOperations ? onRun : undefined}
            />
          ) : null}

          {pending && !preview ? (
            <div
              className="flex items-center justify-center gap-2 rounded-md border border-border bg-muted/40 px-4 py-10 text-sm text-muted-foreground"
              role="status"
            >
              <Loader2 className="size-4 animate-spin" aria-hidden />
              Running the pipeline on the full dataset…
            </div>
          ) : null}

          {!preview && !pending && !error ? (
            <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border px-6 py-9 text-center">
              <span className="flex size-10 items-center justify-center rounded-md bg-muted">
                <Eye className="size-5 text-muted-foreground" aria-hidden />
              </span>
              <h3 className="mt-3 text-sm font-semibold text-foreground">No preview yet</h3>
              <p className="mt-1 max-w-lg text-sm text-muted-foreground">
                Run a preview to execute the pipeline without saving anything. Row, column,
                missing-value, duplicate and dtype changes are computed exactly over the full
                dataset, alongside limited sample tables of the original and transformed rows.
              </p>
              {hasOperations ? (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="mt-4"
                  onClick={onRun}
                  disabled={!canRun}
                >
                  {pending ? (
                    <Loader2 className="animate-spin" aria-hidden />
                  ) : (
                    <Play aria-hidden />
                  )}
                  Preview changes
                </Button>
              ) : null}
            </div>
          ) : null}

          {preview ? (
            <div className={cn("space-y-5", pending && "opacity-60 transition-opacity")}>
              {stale ? (
                <div className="flex flex-wrap items-center gap-3 rounded-md border border-warning/30 bg-warning/5 px-3 py-2.5 text-xs text-warning">
                  <AlertTriangle className="size-4 shrink-0" aria-hidden />
                  <span className="min-w-0 flex-1">
                    The pipeline changed after this preview was produced, so these results no
                    longer match the current pipeline.
                  </span>
                  {hasOperations ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={onRun}
                      disabled={pending || !canRun}
                    >
                      {pending ? (
                        <Loader2 className="animate-spin" aria-hidden />
                      ) : (
                        <Play aria-hidden />
                      )}
                      Run preview again
                    </Button>
                  ) : null}
                </div>
              ) : null}

              {validResult ? (
                <>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    <CompareTile
                      label="Rows"
                      before={preview.before.rows}
                      after={validResult.after.rows}
                      delta={validResult.changes.row_delta}
                    />
                    <CompareTile
                      label="Columns"
                      before={preview.before.columns}
                      after={validResult.after.columns}
                      delta={validResult.changes.column_delta}
                    />
                    <CompareTile
                      label="Missing cells"
                      before={preview.before.missing_cells}
                      after={validResult.after.missing_cells}
                      delta={validResult.changes.missing_cells_delta}
                    />
                    <CompareTile
                      label="Duplicate rows"
                      before={preview.before.duplicate_rows}
                      after={validResult.after.duplicate_rows}
                      delta={validResult.changes.duplicate_rows_delta}
                    />
                  </div>

                  <div className="rounded-md border border-border bg-muted/30 p-3.5">
                    <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      Detected changes
                    </h3>
                    {hasSchemaChanges ? (
                      <div className="mt-2 space-y-2.5 text-xs">
                        {validResult.changes.renamed_columns.length > 0 ? (
                          <div>
                            <p className="font-medium text-foreground">Renamed columns</p>
                            <ul className="mt-1 space-y-1">
                              {validResult.changes.renamed_columns.map((rename) => (
                                <li
                                  key={`${rename.from_name}->${rename.to_name}`}
                                  className="flex flex-wrap items-center gap-1.5"
                                >
                                  <code className="font-mono text-muted-foreground line-through">
                                    {rename.from_name}
                                  </code>
                                  <ArrowRight
                                    className="size-3 text-muted-foreground"
                                    aria-hidden
                                  />
                                  <code className="font-mono font-medium text-foreground">
                                    {rename.to_name}
                                  </code>
                                </li>
                              ))}
                            </ul>
                          </div>
                        ) : null}

                        {validResult.changes.dtype_changes.length > 0 ? (
                          <div>
                            <p className="font-medium text-foreground">Data type changes</p>
                            <ul className="mt-1 space-y-1">
                              {validResult.changes.dtype_changes.map((change) => (
                                <li
                                  key={change.column}
                                  className="flex flex-wrap items-center gap-1.5"
                                >
                                  <code className="font-mono text-foreground">
                                    {change.column}
                                  </code>
                                  <Badge variant="secondary" className="font-mono font-normal">
                                    {change.before}
                                  </Badge>
                                  <ArrowRight
                                    className="size-3 text-muted-foreground"
                                    aria-hidden
                                  />
                                  <Badge
                                    variant="secondary"
                                    className="border-primary/30 bg-accent-soft font-mono font-normal text-primary"
                                  >
                                    {change.after}
                                  </Badge>
                                </li>
                              ))}
                            </ul>
                          </div>
                        ) : null}

                        {validResult.changes.removed_columns.length > 0 ? (
                          <div className="flex flex-wrap items-center gap-1.5">
                            <p className="font-medium text-foreground">Removed columns:</p>
                            {validResult.changes.removed_columns.map((name) => (
                              <Badge
                                key={name}
                                variant="secondary"
                                className="font-mono font-normal text-error line-through"
                              >
                                {name}
                              </Badge>
                            ))}
                          </div>
                        ) : null}

                        {validResult.changes.added_columns.length > 0 ? (
                          <div className="flex flex-wrap items-center gap-1.5">
                            <p className="font-medium text-foreground">Added columns:</p>
                            {validResult.changes.added_columns.map((name) => (
                              <Badge
                                key={name}
                                variant="secondary"
                                className="font-mono font-normal text-success"
                              >
                                {name}
                              </Badge>
                            ))}
                          </div>
                        ) : null}
                      </div>
                    ) : (
                      <p className="mt-2 text-xs text-muted-foreground">
                        No column or dtype changes. Value-level edits are reported in the
                        operation results below.
                      </p>
                    )}
                  </div>

                  {preview.warnings.length > 0 ? (
                    <div className="rounded-md border border-warning/30 bg-warning/5 p-3.5">
                      <h3 className="flex items-center gap-1.5 text-xs font-semibold text-warning">
                        <AlertTriangle className="size-3.5" aria-hidden />
                        Warnings ({preview.warnings.length})
                      </h3>
                      <ul className="mt-2 list-disc space-y-1 pl-4 text-xs leading-relaxed text-foreground">
                        {preview.warnings.map((warning, index) => (
                          <li key={`${warning}-${index}`}>{warning}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  {preview.execution.length > 0 ? (
                    <div>
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                        Operation results
                      </h3>
                      <ol className="mt-2 divide-y divide-border overflow-hidden rounded-md border border-border">
                        {preview.execution.map((result, index) => {
                          const metrics: string[] = [];
                          if (result.affected_rows > 0) {
                            metrics.push(
                              `${formatInt(result.affected_rows)} row${
                                result.affected_rows === 1 ? "" : "s"
                              }`,
                            );
                          }
                          if (result.affected_values > 0) {
                            metrics.push(
                              `${formatInt(result.affected_values)} value${
                                result.affected_values === 1 ? "" : "s"
                              }`,
                            );
                          }
                          if (result.affected_columns > 0) {
                            metrics.push(
                              `${formatInt(result.affected_columns)} column${
                                result.affected_columns === 1 ? "" : "s"
                              }`,
                            );
                          }
                          return (
                            <li
                              key={result.operation_id}
                              className="flex flex-wrap items-start gap-x-3 gap-y-1 px-3 py-2.5"
                            >
                              <span className="mt-0.5 font-mono text-[11px] text-muted-foreground">
                                {index + 1}
                              </span>
                              <div className="min-w-0 flex-1">
                                <p className="text-sm text-foreground">{result.summary}</p>
                                <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">
                                  {metrics.length > 0
                                    ? `Affected: ${metrics.join(" · ")}`
                                    : "No values changed"}
                                </p>
                              </div>
                              <CheckCircle2
                                className="mt-0.5 size-4 shrink-0 text-success"
                                aria-hidden
                              />
                            </li>
                          );
                        })}
                      </ol>
                    </div>
                  ) : null}

                  <div>
                    <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                        Row samples
                      </h3>
                      <p className="text-[11px] text-muted-foreground">
                        Sample tables are limited slices. The statistics above cover all rows.
                      </p>
                    </div>
                    <div className="grid gap-4 xl:grid-cols-2">
                      <SampleTable
                        title="Original dataset (read-only)"
                        note="Source data as stored, unchanged."
                        columns={preview.before.column_schema}
                        preview={preview.original_preview}
                      />
                      <SampleTable
                        title="Transformed preview (temporary)"
                        note="Result of running this pipeline in memory; not saved."
                        columns={validResult.after.column_schema}
                        preview={validResult.transformed}
                      />
                    </div>
                  </div>
                </>
              ) : (
                <>
                  <div
                    role="alert"
                    className="flex items-start gap-2 rounded-md border border-error/30 bg-error/5 px-3.5 py-3 text-xs text-error"
                  >
                    <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
                    <div className="min-w-0">
                      <p className="font-semibold">
                        The pipeline is invalid, so no transformed preview was produced.
                      </p>
                      {preview.errors.length > 0 ? (
                        <ul className="mt-1.5 list-disc space-y-1 pl-4 leading-relaxed">
                          {preview.errors.map((message, index) => (
                            <li key={`${message}-${index}`}>{message}</li>
                          ))}
                        </ul>
                      ) : null}
                    </div>
                  </div>

                  {preview.warnings.length > 0 ? (
                    <div className="rounded-md border border-warning/30 bg-warning/5 p-3.5">
                      <h3 className="flex items-center gap-1.5 text-xs font-semibold text-warning">
                        <AlertTriangle className="size-3.5" aria-hidden />
                        Warnings ({preview.warnings.length})
                      </h3>
                      <ul className="mt-2 list-disc space-y-1 pl-4 text-xs leading-relaxed text-foreground">
                        {preview.warnings.map((warning, index) => (
                          <li key={`${warning}-${index}`}>{warning}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  <div>
                    <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      Original dataset
                    </h3>
                    <BeforeSummary before={preview.before} />
                  </div>

                  <SampleTable
                    title="Original dataset (read-only)"
                    note="Source data as stored, unchanged."
                    columns={preview.before.column_schema}
                    preview={preview.original_preview}
                  />
                </>
              )}

              {preview.notes.length > 0 ? (
                <div className="flex items-start gap-2 rounded-md bg-muted/50 px-3 py-2.5 text-[11px] leading-relaxed text-muted-foreground">
                  <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                  <ul className="list-disc space-y-0.5 pl-3">
                    {preview.notes.map((note, index) => (
                      <li key={`${note}-${index}`}>{note}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}
