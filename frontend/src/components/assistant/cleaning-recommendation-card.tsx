"use client";

import { ArrowRight, ShieldAlert, Sparkles, Wand2, X } from "lucide-react";
import { useRouter } from "next/navigation";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { stashCleaningPrefill } from "@/lib/assistant";

import type { CleaningRecommendationPayload } from "./markdown";

/**
 * A structured cleaning suggestion from the model. Accepting only preloads the
 * operations into the Cleaning Studio - the user still reviews, previews and
 * applies there with the existing confirmation dialog.
 */
export function CleaningRecommendationCard({
  payload,
  datasetId,
}: {
  payload: CleaningRecommendationPayload;
  datasetId?: string;
}) {
  const router = useRouter();
  const [dismissed, setDismissed] = React.useState(false);
  const operations = Array.isArray(payload.operations)
    ? payload.operations.filter(
        (operation) => operation && typeof operation.type === "string" && operation.type,
      )
    : [];
  const columns = Array.isArray(payload.columns) ? payload.columns : [];

  if (dismissed) {
    return (
      <div className="my-2 rounded-lg border border-dashed border-border px-3 py-2 text-xs text-muted-foreground">
        Recommendation dismissed.
        <button
          type="button"
          onClick={() => setDismissed(false)}
          className="ml-2 font-medium text-primary hover:underline"
        >
          Show again
        </button>
      </div>
    );
  }

  const accept = () => {
    if (!datasetId || operations.length === 0) return;
    if (!stashCleaningPrefill(datasetId, operations)) return;
    router.push(`/datasets/${datasetId}/cleaning`);
  };

  return (
    <section
      aria-label="Cleaning recommendation"
      className="my-2 rounded-lg border border-primary/25 bg-gradient-to-br from-accent-soft/70 via-surface to-surface p-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wide text-primary">
          <Sparkles className="size-3.5" aria-hidden />
          Suggested cleaning
        </p>
        <button
          type="button"
          onClick={() => setDismissed(true)}
          className="rounded-sm p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
          aria-label="Dismiss recommendation"
        >
          <X className="size-3.5" aria-hidden />
        </button>
      </div>

      {payload.issue ? (
        <h3 className="mt-1 text-sm font-semibold tracking-tight text-foreground">
          {payload.issue}
        </h3>
      ) : null}

      {columns.length > 0 ? (
        <p className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
          Affected columns:
          {columns.map((column) => (
            <code
              key={column}
              className="rounded-sm bg-muted px-1.5 py-0.5 font-mono text-[11px] text-foreground"
            >
              {column}
            </code>
          ))}
        </p>
      ) : null}

      {payload.evidence ? (
        <p className="mt-2 text-xs leading-relaxed text-foreground">
          <span className="font-medium">Evidence: </span>
          {payload.evidence}
        </p>
      ) : null}

      <div className="mt-2.5 rounded-md border border-border bg-surface px-3 py-2.5">
        <p className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
          <Wand2 className="size-3" aria-hidden />
          Proposed operations ({operations.length})
        </p>
        <ol className="mt-1.5 space-y-1.5">
          {operations.map((operation, index) => (
            <li key={index} className="text-xs">
              <code className="rounded-sm bg-muted px-1.5 py-0.5 font-mono text-[11px] text-foreground">
                {operation.type}
              </code>
              {operation.columns && operation.columns.length > 0 ? (
                <span className="ml-1.5 text-muted-foreground">
                  on {operation.columns.join(", ")}
                </span>
              ) : null}
              {operation.config && Object.keys(operation.config).length > 0 ? (
                <span className="ml-1.5 font-mono text-[10px] text-muted-foreground">
                  {Object.entries(operation.config)
                    .map(([key, value]) => `${key}=${String(value)}`)
                    .join(", ")}
                </span>
              ) : null}
            </li>
          ))}
        </ol>
      </div>

      <div className="mt-2 grid gap-1.5 text-xs sm:grid-cols-2">
        {payload.expected_impact ? (
          <p className="rounded-md bg-success/5 px-2.5 py-2 leading-relaxed text-foreground">
            <span className="font-medium text-success">Expected impact: </span>
            {payload.expected_impact}
          </p>
        ) : null}
        {payload.risks ? (
          <p className="rounded-md bg-warning/10 px-2.5 py-2 leading-relaxed text-foreground">
            <span className="inline-flex items-center gap-1 font-medium text-warning">
              <ShieldAlert className="size-3" aria-hidden />
              Risks:{" "}
            </span>
            {payload.risks}
          </p>
        ) : null}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button
          type="button"
          size="sm"
          onClick={accept}
          disabled={!datasetId || operations.length === 0}
          title={
            !datasetId
              ? "Open the assistant from a dataset conversation to preload operations"
              : undefined
          }
        >
          Review in Cleaning Studio
          <ArrowRight aria-hidden />
        </Button>
        <Button type="button" variant="outline" size="sm" onClick={() => setDismissed(true)}>
          Reject
        </Button>
        <span className="text-[11px] text-muted-foreground">
          Nothing is applied automatically - preview and confirm in the studio.
        </span>
      </div>
    </section>
  );
}
