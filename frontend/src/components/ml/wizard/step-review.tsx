"use client";

import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Database,
  FlaskConical,
  Layers,
  Loader2,
  Pencil,
  Scissors,
  SlidersHorizontal,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { MLCatalogResponse, ValidationResponse } from "@/lib/api/ml";
import { BACKEND_LABELS } from "@/lib/compute";
import {
  TASK_META,
  categoricalSummary,
  formatNumber,
  formatParamValue,
  formatRatio,
  numericalSummary,
} from "@/lib/ml";
import {
  algorithmSpecFor,
  buildExperimentPayload,
  type WizardState,
  type WizardStepId,
} from "@/lib/ml-wizard";
import { formatInt } from "@/lib/utils";

function SummarySection({
  icon: Icon,
  title,
  onEdit,
  children,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  onEdit: () => void;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-lg border border-border bg-surface p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 text-sm font-semibold tracking-tight">
          <Icon className="size-4 text-primary" aria-hidden />
          {title}
        </h3>
        <Button type="button" variant="ghost" size="sm" onClick={onEdit}>
          <Pencil aria-hidden />
          Edit
        </Button>
      </div>
      <div className="mt-3">{children}</div>
    </section>
  );
}

function SummaryRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-border/60 py-1.5 last:border-0">
      <span className="shrink-0 text-xs text-muted-foreground">{label}</span>
      <span className="min-w-0 break-words text-right font-mono text-xs text-foreground">
        {value}
      </span>
    </div>
  );
}

export function StepReview({
  catalog,
  state,
  datasetName,
  validation,
  validating,
  validationError,
  missing,
  validatingPossible,
  onEdit,
}: {
  catalog: MLCatalogResponse;
  state: WizardState;
  datasetName?: string;
  validation: ValidationResponse | null;
  validating: boolean;
  validationError: string | null;
  missing: string[];
  validatingPossible: boolean;
  onEdit: (step: WizardStepId) => void;
}) {
  const payload = buildExperimentPayload(state);
  const task = TASK_META[state.taskType];
  const split = validation?.split ?? null;

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-sm font-semibold tracking-tight">Review the experiment</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Check every setting below. The configuration is validated against the dataset before
          the experiment can be created; training starts on the held-out split you configured.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-4">
          <SummarySection
            icon={FlaskConical}
            title="Experiment"
            onEdit={() => onEdit("task")}
          >
            <p className="text-sm font-medium text-foreground">{state.name.trim() || "—"}</p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <Badge variant="secondary">{task.label}</Badge>
              <span className="text-xs text-muted-foreground">{task.targetKind}</span>
            </div>
            <div className="mt-3">
              <SummaryRow
                label="Dataset"
                value={datasetName ?? state.datasetId.slice(0, 8)}
              />
              <SummaryRow label="Target" value={state.targetColumn || "—"} />
              <SummaryRow
                label="Features"
                value={`${state.featureColumns.length} selected`}
              />
            </div>
            {state.featureColumns.length > 0 ? (
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {state.featureColumns.map((column) => (
                  <span
                    key={column}
                    className="rounded-sm bg-muted px-1.5 py-0.5 font-mono text-[11px] text-muted-foreground"
                  >
                    {column}
                  </span>
                ))}
              </div>
            ) : null}
          </SummarySection>

          <SummarySection icon={Scissors} title="Split" onEdit={() => onEdit("split")}>
            <SummaryRow
              label="Configured test size"
              value={formatRatio(payload.split.test_size)}
            />
            <SummaryRow label="Random seed" value={String(payload.split.random_seed)} />
            <SummaryRow
              label="Stratification"
              value={
                payload.split.stratify
                  ? "Requested (classification)"
                  : state.taskType === "regression"
                    ? "Not applicable (regression)"
                    : "Off (random split)"
              }
            />
            {split ? (
              <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
                {[
                  { label: "Total rows", value: formatInt(split.total_rows) },
                  { label: "Usable rows", value: formatInt(split.usable_rows) },
                  { label: "Excluded", value: formatInt(split.excluded_rows) },
                  { label: "Train rows", value: formatInt(split.train_rows) },
                  { label: "Test rows", value: formatInt(split.test_rows) },
                  { label: "Applied strategy", value: split.strategy },
                ].map((item) => (
                  <div key={item.label} className="rounded-md border border-border bg-muted/30 px-2.5 py-2">
                    <p className="text-[10px] uppercase tracking-wide text-muted-foreground">
                      {item.label}
                    </p>
                    <p className="mt-0.5 font-mono text-sm font-semibold text-foreground">
                      {item.value}
                    </p>
                  </div>
                ))}
              </div>
            ) : null}
          </SummarySection>
        </div>

        <div className="space-y-4">
          <SummarySection icon={Cpu} title="Compute" onEdit={() => onEdit("models")}>
            <SummaryRow label="Requested" value={BACKEND_LABELS[state.computeBackend]} />
            {validation?.compute ? (
              <>
                <SummaryRow
                  label="Effective backend"
                  value={validation.compute.effective === "gpu" ? "GPU (CUDA)" : "CPU"}
                />
                <SummaryRow
                  label="GPU-capable models"
                  value={validation.compute.gpu_algorithms.join(", ") || "none"}
                />
                <p
                  className={
                    validation.compute.fallback
                      ? "mt-2 text-xs leading-relaxed text-warning"
                      : "mt-2 text-xs leading-relaxed text-muted-foreground"
                  }
                >
                  {validation.compute.reason}
                </p>
              </>
            ) : (
              <p className="text-xs text-muted-foreground">
                Backend resolution is shown once validation runs. Every backend keeps a CPU
                fallback.
              </p>
            )}
          </SummarySection>

          <SummarySection
            icon={SlidersHorizontal}
            title="Preprocessing"
            onEdit={() => onEdit("preprocessing")}
          >
            <SummaryRow label="Numeric" value={numericalSummary(state.preprocessing.numerical)} />
            <SummaryRow
              label="Categorical"
              value={categoricalSummary(state.preprocessing.categorical)}
            />
            <p className="mt-2.5 text-xs leading-relaxed text-muted-foreground">
              Imputers, scalers and one-hot encoders are fitted on the training split only and
              saved with each trained model.
            </p>
          </SummarySection>

          <SummarySection icon={Layers} title="Models" onEdit={() => onEdit("models")}>
            {state.selectedAlgorithms.length === 0 ? (
              <p className="text-sm text-muted-foreground">No algorithms selected yet.</p>
            ) : (
              <ul className="space-y-2.5">
                {state.selectedAlgorithms.map((algorithm) => {
                  const spec = algorithmSpecFor(catalog, state.taskType, algorithm);
                  const params =
                    state.algorithmParams[algorithm] ?? spec?.defaults ?? {};
                  return (
                    <li
                      key={algorithm}
                      className="rounded-md border border-border bg-muted/20 px-3 py-2.5"
                    >
                      <p className="text-sm font-medium text-foreground">
                        {spec?.label ?? algorithm}
                      </p>
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        {Object.entries(params).map(([name, value]) => (
                          <span
                            key={name}
                            className="rounded-sm border border-border bg-surface px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground"
                          >
                            {name}={formatParamValue(value)}
                          </span>
                        ))}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </SummarySection>
        </div>
      </div>

      <div aria-live="polite">
        {missing.length > 0 ? (
          <div className="rounded-lg border border-warning/30 bg-warning/10 px-4 py-3.5">
            <p className="flex items-center gap-2 text-sm font-medium text-warning">
              <AlertTriangle className="size-4" aria-hidden />
              Complete these settings before validation
            </p>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-foreground">
              {missing.map((issue) => (
                <li key={issue}>{issue}</li>
              ))}
            </ul>
          </div>
        ) : validating || (validatingPossible && !validation && !validationError) ? (
          <div
            role="status"
            className="flex items-center gap-2 rounded-lg border border-border bg-surface px-4 py-3.5 text-sm text-muted-foreground"
          >
            <Loader2 className="size-4 animate-spin text-primary" aria-hidden />
            Validating configuration against the dataset…
          </div>
        ) : validationError ? (
          <div
            role="alert"
            className="rounded-lg border border-error/30 bg-error/5 px-4 py-3.5"
          >
            <p className="flex items-center gap-2 text-sm font-medium text-error">
              <AlertCircle className="size-4" aria-hidden />
              Validation request failed
            </p>
            <p className="mt-1.5 text-xs text-foreground">{validationError}</p>
          </div>
        ) : validation ? (
          validation.valid ? (
            <div className="rounded-lg border border-success/30 bg-success/5 px-4 py-3.5">
              <p className="flex items-center gap-2 text-sm font-medium text-success">
                <CheckCircle2 className="size-4" aria-hidden />
                Configuration is valid and ready to create
              </p>
              <p className="mt-1.5 text-xs text-muted-foreground">
                {validation.target
                  ? `Target “${validation.target.column}” is ${validation.target.kind} with ${
                      validation.available_classes !== null
                        ? `${validation.available_classes} classes`
                        : `${validation.target.n_unique} distinct values`
                    }. `
                  : ""}
                {validation.split
                  ? `${formatInt(validation.split.train_rows)} train · ${formatInt(
                      validation.split.test_rows,
                    )} test rows (${validation.split.strategy} split, seed ${validation.split.random_seed}).`
                  : ""}
              </p>
              {validation.warnings.length > 0 ? (
                <ul className="mt-3 space-y-1.5">
                  {validation.warnings.map((warning) => (
                    <li key={warning} className="flex items-start gap-1.5 text-xs text-warning">
                      <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                      {warning}
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : (
            <div role="alert" className="rounded-lg border border-error/30 bg-error/5 px-4 py-3.5">
              <p className="flex items-center gap-2 text-sm font-medium text-error">
                <AlertCircle className="size-4" aria-hidden />
                Configuration needs attention ({validation.errors.length}{" "}
                {validation.errors.length === 1 ? "issue" : "issues"})
              </p>
              <ul className="mt-2 space-y-1.5">
                {validation.errors.map((issue) => (
                  <li key={issue} className="flex items-start gap-1.5 text-xs text-foreground">
                    <span aria-hidden className="mt-1.5 size-1 shrink-0 rounded-full bg-error" />
                    {issue}
                  </li>
                ))}
              </ul>
              {validation.warnings.length > 0 ? (
                <ul className="mt-3 space-y-1.5 border-t border-error/20 pt-2.5">
                  {validation.warnings.map((warning) => (
                    <li key={warning} className="flex items-start gap-1.5 text-xs text-warning">
                      <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                      {warning}
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          )
        ) : (
          <div className="flex items-center gap-2 rounded-lg border border-dashed border-border bg-surface px-4 py-3.5 text-sm text-muted-foreground">
            <Database className="size-4" aria-hidden />
            Validation has not run yet.
          </div>
        )}
      </div>

      {validation?.valid && validation.split ? (
        <p className="text-[11px] leading-relaxed text-muted-foreground">
          Note: “excluded” rows are rows with a missing target that cannot be used for supervised
          learning. Feature missing values are imputed inside each model pipeline. Evaluation
          metrics will be computed only on the {formatInt(validation.split.test_rows)} held-out
          test rows ({formatNumber(validation.split.test_fraction * 100, 1)}% test set).
        </p>
      ) : null}
    </div>
  );
}
