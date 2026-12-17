"use client";

import { Check } from "lucide-react";

import { cn } from "@/lib/utils";
import { WIZARD_STEPS, type WizardStepId } from "@/lib/ml-wizard";

export function WizardStepper({
  current,
  onSelect,
}: {
  current: WizardStepId;
  onSelect: (step: WizardStepId) => void;
}) {
  const currentIndex = WIZARD_STEPS.findIndex((step) => step.id === current);

  return (
    <nav aria-label="Experiment wizard steps">
      <ol className="flex gap-1.5 overflow-x-auto pb-1">
        {WIZARD_STEPS.map((step, index) => {
          const active = step.id === current;
          const done = index < currentIndex;
          return (
            <li key={step.id} className="min-w-[118px] flex-1">
              <button
                type="button"
                onClick={() => onSelect(step.id)}
                aria-current={active ? "step" : undefined}
                className={cn(
                  "flex w-full items-center gap-2 rounded-md border px-2.5 py-2 text-left text-xs transition-colors",
                  active
                    ? "border-primary/40 bg-accent-soft text-foreground shadow-card"
                    : "border-border bg-surface text-muted-foreground hover:bg-muted/60 hover:text-foreground",
                )}
              >
                <span
                  className={cn(
                    "flex size-5 shrink-0 items-center justify-center rounded-full font-mono text-[10px] font-semibold",
                    active
                      ? "bg-primary text-primary-foreground"
                      : done
                        ? "bg-success/15 text-success"
                        : "bg-muted text-muted-foreground",
                  )}
                  aria-hidden
                >
                  {done ? <Check className="size-3" /> : index + 1}
                </span>
                <span className="min-w-0">
                  <span className="block truncate font-medium">{step.title}</span>
                  <span className="block text-[10px] text-muted-foreground">
                    Step {index + 1} of {WIZARD_STEPS.length}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
