"use client";

import { Input } from "@/components/ui/input";
import type { MLLimits, SplitConfig, TaskType } from "@/lib/api/ml";
import { formatRatio } from "@/lib/ml";

export function StepSplit({
  split,
  onChange,
  limits,
  taskType,
}: {
  split: SplitConfig;
  onChange: (next: SplitConfig) => void;
  limits: MLLimits;
  taskType: TaskType;
}) {
  const percent = Math.round(split.test_size * 100);
  const canStratify = taskType === "classification";

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-sm font-semibold tracking-tight">Train / test split</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Rows are split once before training. The held-out test set is used only for final
          evaluation, never for fitting preprocessing or model parameters.
        </p>
      </div>

      <div className="space-y-2">
        <div className="flex items-center justify-between gap-3">
          <label htmlFor="test-size" className="text-sm font-medium text-foreground">
            Test set size
          </label>
          <span className="rounded-sm bg-accent-soft px-2 py-0.5 font-mono text-xs font-medium text-primary">
            {percent}% test · {100 - percent}% train
          </span>
        </div>
        <input
          id="test-size"
          type="range"
          min={limits.min_test_size}
          max={limits.max_test_size}
          step={0.05}
          value={split.test_size}
          onChange={(event) => onChange({ ...split, test_size: Number(event.target.value) })}
          className="h-2 w-full cursor-pointer accent-[var(--color-primary)]"
        />
        <div className="flex justify-between font-mono text-[10px] text-muted-foreground">
          <span>{Math.round(limits.min_test_size * 100)}% minimum</span>
          <span>{Math.round(limits.max_test_size * 100)}% maximum</span>
        </div>
        <div className="flex h-2.5 overflow-hidden rounded-full bg-muted" aria-hidden>
          <span
            className="h-full bg-primary"
            style={{ width: `${100 - percent}%` }}
          />
          <span className="h-full bg-primary/30" style={{ width: `${percent}%` }} />
        </div>
        <p className="text-xs text-muted-foreground">
          The exact train and test row counts are computed against the usable rows (rows with a
          present target) and shown in the review step. Rows with a missing target are excluded
          and reported.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <label htmlFor="random-seed" className="block text-sm font-medium text-foreground">
            Random seed
          </label>
          <Input
            id="random-seed"
            type="number"
            min={0}
            max={4294967295}
            step={1}
            value={Number.isFinite(split.random_seed) ? split.random_seed : ""}
            onChange={(event) => {
              const value = event.target.value;
              onChange({
                ...split,
                random_seed: value === "" ? Number.NaN : Math.trunc(Number(value)),
              });
            }}
          />
          <p className="text-xs text-muted-foreground">
            Reusing the same seed and test size reproduces the same row split.
          </p>
        </div>

        <div className="rounded-lg border border-border bg-surface p-4">
          <label className="flex items-start gap-2.5">
            <input
              type="checkbox"
              checked={canStratify ? split.stratify : false}
              disabled={!canStratify}
              onChange={(event) => onChange({ ...split, stratify: event.target.checked })}
              className="mt-0.5 size-4 accent-[var(--color-primary)] disabled:opacity-50"
            />
            <span>
              <span className="block text-sm font-medium text-foreground">
                Stratified split
              </span>
              <span className="mt-0.5 block text-xs leading-relaxed text-muted-foreground">
                {canStratify
                  ? `Preserves class proportions (currently ${formatRatio(
                      split.test_size,
                    )} test). If the split is too small to cover every class, validation asks for a larger test set.`
                  : "Stratification applies to classification only. Regression experiments always use a random split."}
              </span>
            </span>
          </label>
        </div>
      </div>
    </div>
  );
}
