import { Badge } from "@/components/ui/badge";
import type { ColumnKind } from "@/lib/api/profiling";
import { cn, formatInt } from "@/lib/utils";

const KIND_LABEL: Record<ColumnKind, string> = {
  numeric: "Numeric",
  categorical: "Categorical",
  boolean: "Boolean",
  datetime: "Date / time",
  unsupported: "Unsupported",
};

const KIND_CLASS: Record<ColumnKind, string> = {
  numeric: "bg-accent-soft text-primary",
  categorical: "bg-muted text-muted-foreground",
  boolean: "bg-success/10 text-success",
  datetime: "bg-warning/10 text-warning",
  unsupported: "bg-error/10 text-error",
};

export function KindBadge({ kind, className }: { kind: ColumnKind; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-sm px-1.5 py-0.5 text-[11px] font-medium leading-tight",
        KIND_CLASS[kind],
        className,
      )}
    >
      {KIND_LABEL[kind]}
    </span>
  );
}

interface StatTileProps {
  label: string;
  value: string;
  hint?: string;
  mono?: boolean;
}

/** Compact metric tile used across the analysis panels. */
export function StatTile({ label, value, hint, mono = true }: StatTileProps) {
  return (
    <div className="rounded-md border border-border bg-surface px-3.5 py-3">
      <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
        {label}
      </p>
      <p
        className={cn(
          "mt-1 truncate text-lg font-semibold text-foreground",
          mono && "font-mono text-base",
        )}
        title={value}
      >
        {value}
      </p>
      {hint ? <p className="mt-0.5 text-xs text-muted-foreground">{hint}</p> : null}
    </div>
  );
}

export function MetricRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-border/60 py-1.5 last:border-0">
      <span className="text-sm text-muted-foreground">{label}</span>
      <span className="font-mono text-sm text-foreground">{value}</span>
    </div>
  );
}

export function CountBadge({ value }: { value: number }) {
  return (
    <Badge variant="secondary" className="font-mono font-normal">
      {formatInt(value)}
    </Badge>
  );
}

export function formatNumber(value: number | null | undefined, digits = 4): string {
  if (value === null || value === undefined) return "—";
  if (Number.isInteger(value)) return formatInt(value);
  return Number(value.toFixed(digits)).toLocaleString("en-US", {
    maximumFractionDigits: digits,
  });
}

export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${Number(value.toFixed(2))}%`;
}
