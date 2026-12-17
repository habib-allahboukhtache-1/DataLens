"use client";

import {
  ArrowDownAZ,
  Columns3,
  CopyX,
  Search,
  Sigma,
  Type,
  Eraser,
  Plus,
  X,
} from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { OperationCategory, OperationSpec } from "@/lib/api/cleaning";
import { cn } from "@/lib/utils";

export const CATEGORY_ORDER: OperationCategory[] = [
  "Missing values",
  "Duplicates",
  "Data types",
  "Columns",
  "Text",
  "Numerical",
];

const CATEGORY_ICON: Record<
  OperationCategory,
  React.ComponentType<{ className?: string }>
> = {
  "Missing values": Eraser,
  Duplicates: CopyX,
  "Data types": ArrowDownAZ,
  Columns: Columns3,
  Text: Type,
  Numerical: Sigma,
};

interface OperationsPanelProps {
  specs: OperationSpec[];
  onAdd: (spec: OperationSpec) => void;
  disabled?: boolean;
}

/**
 * Searchable, categorised palette of cleaning operations. Clicking an
 * operation appends it to the pipeline with sensible default configuration.
 */
export function OperationsPanel({ specs, onAdd, disabled = false }: OperationsPanelProps) {
  const [query, setQuery] = React.useState("");

  const grouped = React.useMemo(() => {
    const needle = query.trim().toLowerCase();
    const visible = needle
      ? specs.filter((spec) =>
          [spec.label, spec.description, spec.category, spec.type]
            .join(" ")
            .toLowerCase()
            .includes(needle),
        )
      : specs;
    return CATEGORY_ORDER.map((category) => ({
      category,
      items: visible.filter((spec) => spec.category === category),
    })).filter((group) => group.items.length > 0);
  }, [specs, query]);

  return (
    <aside
      aria-label="Cleaning operations"
      className="lg:sticky lg:top-20 lg:max-h-[calc(100vh-6rem)] lg:overflow-y-auto"
    >
      <div className="rounded-lg border border-border bg-surface shadow-card">
        <div className="border-b border-border p-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold tracking-tight text-foreground">Operations</h2>
            <span className="font-mono text-[11px] text-muted-foreground">{specs.length}</span>
          </div>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Click an operation to append it to the pipeline.
          </p>
          <div className="relative mt-3">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground"
              aria-hidden
            />
            <Input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search operations…"
              aria-label="Search cleaning operations"
              className="h-8 pl-8 pr-8 text-xs"
            />
            {query ? (
              <button
                type="button"
                onClick={() => setQuery("")}
                aria-label="Clear operation search"
                className="absolute right-2 top-1/2 flex size-5 -translate-y-1/2 items-center justify-center rounded-sm text-muted-foreground hover:bg-muted hover:text-foreground"
              >
                <X className="size-3.5" aria-hidden />
              </button>
            ) : null}
          </div>
        </div>

        <div className="p-2">
          {disabled ? (
            <p className="mb-1 rounded-md border border-warning/30 bg-warning/5 px-2.5 py-2 text-xs text-warning">
              Pipeline limit reached. Remove an operation to add another.
            </p>
          ) : null}

          {grouped.length === 0 ? (
            <div className="px-3 py-8 text-center">
              <p className="text-sm font-medium text-foreground">No matching operations</p>
              <p className="mt-1 text-xs text-muted-foreground">
                Nothing matches “{query.trim()}”. Try another word.
              </p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="mt-3"
                onClick={() => setQuery("")}
              >
                Clear search
              </Button>
            </div>
          ) : (
            grouped.map((group) => {
              const Icon = CATEGORY_ICON[group.category];
              return (
                <div key={group.category} className="mb-1 last:mb-0">
                  <p className="flex items-center gap-1.5 px-2.5 pb-1 pt-2 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
                    <Icon className="size-3.5" aria-hidden />
                    {group.category}
                    <span className="ml-auto font-mono font-normal normal-case tracking-normal">
                      {group.items.length}
                    </span>
                  </p>
                  <ul>
                    {group.items.map((spec) => (
                      <li key={spec.type}>
                        <button
                          type="button"
                          onClick={() => onAdd(spec)}
                          disabled={disabled}
                          className={cn(
                            "group flex w-full items-start gap-2 rounded-md px-2.5 py-2 text-left transition-colors",
                            "hover:bg-accent-soft focus-visible:bg-accent-soft disabled:pointer-events-none disabled:opacity-50",
                          )}
                        >
                          <Plus
                            className="mt-0.5 size-3.5 shrink-0 text-muted-foreground group-hover:text-primary"
                            aria-hidden
                          />
                          <span className="min-w-0 flex-1">
                            <span className="block text-sm font-medium leading-snug text-foreground group-hover:text-primary">
                              {spec.label}
                            </span>
                            <span className="mt-0.5 block text-xs leading-snug text-muted-foreground">
                              {spec.description}
                            </span>
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              );
            })
          )}
        </div>
      </div>
    </aside>
  );
}
