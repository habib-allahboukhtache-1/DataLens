"use client";

import { CheckCircle2, Loader2, Wrench, XCircle } from "lucide-react";

import { cn } from "@/lib/utils";

export interface ToolActivityEntry {
  id: string;
  toolName: string;
  label: string;
  status: "running" | "ok" | "error";
  error?: string | null;
  durationMs?: number | null;
}

/** One real backend tool execution (never fabricated progress). */
export function ToolActivity({ entry }: { entry: ToolActivityEntry }) {
  return (
    <div
      className={cn(
        "flex flex-wrap items-center gap-x-2.5 gap-y-1 rounded-md border px-3 py-2 text-xs",
        entry.status === "running"
          ? "border-primary/25 bg-accent-soft/60"
          : entry.status === "ok"
            ? "border-border bg-muted/30"
            : "border-error/30 bg-error/5",
      )}
    >
      {entry.status === "running" ? (
        <Loader2 className="size-3.5 shrink-0 animate-spin text-primary" aria-hidden />
      ) : entry.status === "ok" ? (
        <CheckCircle2 className="size-3.5 shrink-0 text-success" aria-hidden />
      ) : (
        <XCircle className="size-3.5 shrink-0 text-error" aria-hidden />
      )}
      <span className="min-w-0 flex-1 truncate font-medium text-foreground">
        {entry.label}
      </span>
      <code className="shrink-0 rounded-sm bg-surface px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
        <Wrench className="mr-1 inline size-2.5" aria-hidden />
        {entry.toolName}
      </code>
      <span className="shrink-0 text-[10px] text-muted-foreground">
        {entry.status === "running"
          ? "running…"
          : entry.status === "ok"
            ? entry.durationMs != null
              ? `done · ${entry.durationMs.toFixed(0)} ms`
              : "done"
            : "failed"}
      </span>
      {entry.status === "error" && entry.error ? (
        <p className="w-full basis-full text-[11px] leading-relaxed text-error">{entry.error}</p>
      ) : null}
    </div>
  );
}
