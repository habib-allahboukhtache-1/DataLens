"use client";

import { AlertCircle, CheckCircle2, Loader2, Plus, Trash2 } from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { ModelDetail, PredictResponse } from "@/lib/api/ml";
import { usePredictWithMlModel } from "@/lib/hooks/use-ml";
import { formatNumber, formatProbability } from "@/lib/ml";
import { formatInt } from "@/lib/utils";

type RowValues = Record<string, string>;

function emptyRow(featureColumns: string[]): RowValues {
  const row: RowValues = {};
  for (const column of featureColumns) row[column] = "";
  return row;
}

function buildPayloadRow(
  values: RowValues,
  featureColumns: string[],
  numericColumns: Set<string>,
): Record<string, unknown> {
  const payload: Record<string, unknown> = {};
  for (const column of featureColumns) {
    const raw = values[column] ?? "";
    if (raw.trim() === "") {
      payload[column] = null;
      continue;
    }
    if (numericColumns.has(column)) {
      const parsed = Number(raw);
      payload[column] = Number.isFinite(parsed) ? parsed : raw;
    } else {
      payload[column] = raw;
    }
  }
  return payload;
}

export function SavedPredictionForm({
  experimentId,
  model,
  maxBatchSize,
}: {
  experimentId: string;
  model: ModelDetail;
  maxBatchSize: number;
}) {
  const [rows, setRows] = React.useState<RowValues[]>(() => [emptyRow(model.feature_columns)]);
  const [result, setResult] = React.useState<PredictResponse | null>(null);
  const [localError, setLocalError] = React.useState<string | null>(null);
  const mutation = usePredictWithMlModel(experimentId);

  const numericSet = React.useMemo(() => new Set(model.numeric_columns), [model.numeric_columns]);

  const updateCell = (rowIndex: number, column: string, value: string) => {
    setRows((previous) =>
      previous.map((row, index) => (index === rowIndex ? { ...row, [column]: value } : row)),
    );
    setLocalError(null);
  };

  const addRow = () => {
    setRows((previous) =>
      previous.length >= maxBatchSize ? previous : [...previous, emptyRow(model.feature_columns)],
    );
    setLocalError(null);
  };

  const removeRow = (rowIndex: number) => {
    setRows((previous) => previous.filter((_, index) => index !== rowIndex));
    setLocalError(null);
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setLocalError(null);
    if (rows.length === 0) {
      setLocalError("Add at least one row to predict.");
      return;
    }
    if (rows.length > maxBatchSize) {
      setLocalError(`At most ${formatInt(maxBatchSize)} rows can be predicted at once.`);
      return;
    }
    try {
      const response = await mutation.mutateAsync({
        modelId: model.model_id,
        rows: rows.map((row) => buildPayloadRow(row, model.feature_columns, numericSet)),
      });
      setResult(response);
    } catch (error) {
      setResult(null);
      setLocalError(
        error instanceof Error ? error.message : "The prediction request could not be completed.",
      );
    }
  };

  if (!model.artifact_available) {
    return (
      <div className="rounded-lg border border-warning/30 bg-warning/10 px-4 py-3.5 text-xs leading-relaxed text-foreground">
        <span className="font-medium">Saved-model prediction is unavailable:</span> the fitted
        pipeline artifact for this model is missing or unreadable. Retrain the experiment to
        regenerate this model/artifact.
      </div>
    );
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="space-y-4" noValidate>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold tracking-tight">Test the saved model</h3>
          <p className="mt-0.5 max-w-xl text-xs leading-relaxed text-muted-foreground">
            Enter up to {formatInt(maxBatchSize)} new row{maxBatchSize === 1 ? "" : "s"}. Blank
            fields are treated as missing and imputed by the saved preprocessing pipeline fitted
            on the training split. Preview only — nothing is written to the dataset.
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={addRow}
          disabled={rows.length >= maxBatchSize}
        >
          <Plus aria-hidden />
          Add row ({rows.length}/{formatInt(maxBatchSize)})
        </Button>
      </div>

      <div className="space-y-3">
        {rows.map((row, rowIndex) => (
          <fieldset
            key={rowIndex}
            className="rounded-lg border border-border bg-muted/20 p-3.5"
          >
            <legend className="flex items-center gap-2 px-1 text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
              Row {rowIndex + 1}
              {rows.length > 1 ? (
                <button
                  type="button"
                  onClick={() => removeRow(rowIndex)}
                  className="inline-flex items-center gap-1 rounded-sm px-1.5 py-0.5 text-[10px] font-medium normal-case tracking-normal text-error hover:bg-error/10"
                  aria-label={`Remove row ${rowIndex + 1}`}
                >
                  <Trash2 className="size-3" aria-hidden />
                  Remove
                </button>
              ) : null}
            </legend>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {model.feature_columns.map((column) => {
                const isNumeric = numericSet.has(column);
                const inputId = `predict-row-${rowIndex}-${column.replace(/[^a-zA-Z0-9_-]/g, "_")}`;
                return (
                  <div key={column} className="space-y-1">
                    <label
                      htmlFor={inputId}
                      className="flex items-baseline justify-between gap-2 text-xs font-medium text-foreground"
                    >
                      <span className="truncate font-mono">{column}</span>
                      <span className="shrink-0 text-[10px] font-normal text-muted-foreground">
                        {isNumeric ? "number" : "category"}
                      </span>
                    </label>
                    <Input
                      id={inputId}
                      type={isNumeric ? "number" : "text"}
                      step={isNumeric ? "any" : undefined}
                      value={row[column] ?? ""}
                      placeholder="blank = missing"
                      onChange={(event) => updateCell(rowIndex, column, event.target.value)}
                      className="font-mono text-xs"
                    />
                  </div>
                );
              })}
            </div>
          </fieldset>
        ))}
      </div>

      {localError ? (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-error/30 bg-error/5 px-3.5 py-2.5 text-xs text-error"
        >
          <AlertCircle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          <span className="break-words">{localError}</span>
        </div>
      ) : null}

      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={mutation.isPending}>
          {mutation.isPending ? (
            <Loader2 className="animate-spin" aria-hidden />
          ) : (
            <CheckCircle2 aria-hidden />
          )}
          {mutation.isPending ? "Predicting…" : "Predict with saved model"}
        </Button>
        <span className="text-[11px] text-muted-foreground">
          Uses the fitted pipeline artifact stored for this model.
        </span>
      </div>

      {result ? (
        <section
          aria-labelledby="saved-prediction-result-heading"
          className="rounded-lg border border-success/30 bg-success/5 p-4"
        >
          <h3
            id="saved-prediction-result-heading"
            className="text-sm font-semibold tracking-tight text-foreground"
          >
            Saved-model predictions
          </h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {result.predictions.length} prediction
            {result.predictions.length === 1 ? "" : "s"} returned by the saved pipeline.
          </p>
          <ol className="mt-3 space-y-2">
            {result.predictions.map((prediction, index) => (
              <li
                key={index}
                className="rounded-md border border-border bg-surface px-3 py-2.5 text-xs"
              >
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <span className="font-mono text-[11px] text-muted-foreground">
                    Row {index + 1}
                  </span>
                  {model.task_type === "classification" ? (
                    <span className="font-medium text-foreground">
                      Predicted class:{" "}
                      <span className="font-mono">{prediction.predicted_class ?? "—"}</span>
                    </span>
                  ) : (
                    <span className="font-medium text-foreground">
                      Predicted value:{" "}
                      <span className="font-mono">
                        {formatNumber(prediction.predicted_value, 6)}
                      </span>
                    </span>
                  )}
                </div>
                {prediction.probabilities ? (
                  <ul className="mt-2 space-y-1.5">
                    {Object.entries(prediction.probabilities)
                      .sort((a, b) => b[1] - a[1])
                      .map(([label, probability]) => (
                        <li key={label} className="flex items-center gap-2">
                          <span className="w-28 shrink-0 truncate font-mono text-[11px] text-foreground" title={label}>
                            {label}
                          </span>
                          <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
                            <span
                              className="block h-full rounded-full bg-primary"
                              style={{
                                width: `${Math.max(0, Math.min(100, probability * 100))}%`,
                              }}
                            />
                          </span>
                          <span className="w-14 shrink-0 text-right font-mono text-[11px] text-muted-foreground">
                            {formatProbability(probability)}
                          </span>
                        </li>
                      ))}
                  </ul>
                ) : null}
              </li>
            ))}
          </ol>
        </section>
      ) : null}

      <p className="text-[11px] text-muted-foreground">
        Inputs are validated by the backend before reaching the pipeline: unknown columns are
        rejected and numeric fields must be finite numbers or blank.
      </p>
    </form>
  );
}
