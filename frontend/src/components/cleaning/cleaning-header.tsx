"use client";

import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  BarChart3,
  CheckCircle2,
  Eye,
  Loader2,
} from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { DatasetDetail } from "@/lib/api/types";
import { useDataset } from "@/lib/hooks/use-datasets";
import { cn, formatDate, formatInt } from "@/lib/utils";

export type CleaningValidationState =
  | "empty"
  | "checking"
  | "valid"
  | "invalid"
  | "error";

export type CleaningPreviewState = "none" | "stale" | "fresh" | "invalid";

function StatusPill({
  tone,
  icon: Icon,
  label,
  spinning = false,
}: {
  tone: "neutral" | "success" | "error" | "warning";
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  spinning?: boolean;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium",
        tone === "neutral" && "border-border bg-surface text-muted-foreground",
        tone === "success" && "border-success/25 bg-success/10 text-success",
        tone === "error" && "border-error/25 bg-error/10 text-error",
        tone === "warning" && "border-warning/25 bg-warning/10 text-warning",
      )}
    >
      <Icon className={cn("size-3.5", spinning && "animate-spin")} aria-hidden />
      {label}
    </span>
  );
}

interface CleaningHeaderProps {
  dataset: DatasetDetail;
  operationCount: number;
  validationState: CleaningValidationState;
  previewState: CleaningPreviewState;
}

/**
 * Cleaning Studio workspace header: dataset identity, provenance (source
 * dataset for generated outputs), and live validation/preview status.
 */
export function CleaningHeader({
  dataset,
  operationCount,
  validationState,
  previewState,
}: CleaningHeaderProps) {
  const generated = Boolean(dataset.source_dataset_id);
  const parentQuery = useDataset(dataset.source_dataset_id ?? "");
  const parent = parentQuery.data;

  const validationPill =
    validationState === "empty" ? (
      <StatusPill tone="neutral" icon={Eye} label="No operations yet" />
    ) : validationState === "checking" ? (
      <StatusPill tone="neutral" icon={Loader2} label="Validating pipeline…" spinning />
    ) : validationState === "valid" ? (
      <StatusPill
        tone="success"
        icon={CheckCircle2}
        label={`Pipeline valid · ${operationCount} operation${
          operationCount === 1 ? "" : "s"
        }`}
      />
    ) : validationState === "invalid" ? (
      <StatusPill tone="error" icon={AlertCircle} label="Pipeline has errors" />
    ) : (
      <StatusPill tone="error" icon={AlertCircle} label="Validation unavailable" />
    );

  const previewPill =
    previewState === "fresh" ? (
      <StatusPill tone="success" icon={Eye} label="Preview up to date — temporary" />
    ) : previewState === "stale" ? (
      <StatusPill tone="warning" icon={AlertTriangle} label="Preview out of date" />
    ) : previewState === "invalid" ? (
      <StatusPill tone="warning" icon={AlertTriangle} label="Last preview: invalid pipeline" />
    ) : (
      <StatusPill tone="neutral" icon={Eye} label="No preview yet" />
    );

  return (
    <div className="mb-5">
      <Button asChild variant="ghost" size="sm" className="-ml-2 px-2">
        <Link href={`/datasets/${dataset.id}`}>
          <ArrowLeft aria-hidden />
          Dataset details
        </Link>
      </Button>

      <div className="mt-2 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="break-all text-xl font-semibold tracking-tight text-foreground sm:text-2xl">
              {dataset.original_filename}
            </h1>
            <Badge variant="secondary" className="font-mono font-normal">
              CSV
            </Badge>
            {generated ? (
              <Badge variant="success">Cleaned dataset</Badge>
            ) : (
              <Badge variant="secondary">Source dataset</Badge>
            )}
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Cleaning Studio · {formatInt(dataset.row_count)} rows ×{" "}
            {formatInt(dataset.column_count)} columns · {generated ? "generated" : "uploaded"}{" "}
            {formatDate(dataset.created_at)}
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <Button asChild variant="outline" size="sm">
            <Link href={`/datasets/${dataset.id}/analysis`}>
              <BarChart3 aria-hidden />
              Open analysis
            </Link>
          </Button>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2" aria-live="polite">
        {validationPill}
        {previewPill}
      </div>

      {generated ? (
        <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
          Source:{" "}
          {dataset.source_dataset_id ? (
            <Link
              href={`/datasets/${dataset.source_dataset_id}`}
              className="font-medium text-primary hover:underline"
            >
              {parent?.original_filename ?? `${dataset.source_dataset_id.slice(0, 8)}…`}
            </Link>
          ) : (
            "—"
          )}
          {dataset.source_pipeline_id ? (
            <>
              {" "}
              · pipeline{" "}
              <span className="font-mono">{dataset.source_pipeline_id.slice(0, 8)}…</span>
            </>
          ) : null}{" "}
          · derived from an earlier dataset; the source file is never modified.
        </p>
      ) : (
        <p className="mt-2 text-xs text-muted-foreground">
          The source file is read-only in the Cleaning Studio. Preview executes in memory; apply
          creates a new cleaned dataset and leaves this one untouched.
        </p>
      )}
    </div>
  );
}
