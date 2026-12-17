"use client";

import { ShieldCheck } from "lucide-react";

import { Input } from "@/components/ui/input";
import type { PreprocessingConfig } from "@/lib/api/ml";

const SELECT_CLASS =
  "h-9 w-full rounded-md border border-border bg-surface px-3 text-sm text-foreground shadow-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";

export function StepPreprocessing({
  preprocessing,
  onChange,
}: {
  preprocessing: PreprocessingConfig;
  onChange: (next: PreprocessingConfig) => void;
}) {
  const setNumerical = (patch: Partial<PreprocessingConfig["numerical"]>) =>
    onChange({
      ...preprocessing,
      numerical: { ...preprocessing.numerical, ...patch },
    });
  const setCategorical = (patch: Partial<PreprocessingConfig["categorical"]>) =>
    onChange({
      ...preprocessing,
      categorical: { ...preprocessing.categorical, ...patch },
    });

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-sm font-semibold tracking-tight">Feature preprocessing</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Configure how missing values and column types are prepared for the models. Column
          kinds (numeric vs categorical) are detected from the dataset schema.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section
          aria-labelledby="numeric-preprocessing-heading"
          className="rounded-lg border border-border bg-surface p-4"
        >
          <h3 id="numeric-preprocessing-heading" className="text-sm font-semibold tracking-tight">
            Numeric features
          </h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Integer, float and decimal columns.
          </p>

          <div className="mt-4 space-y-4">
            <div className="space-y-1.5">
              <label
                htmlFor="numeric-missing-strategy"
                className="block text-sm font-medium text-foreground"
              >
                Missing value handling
              </label>
              <select
                id="numeric-missing-strategy"
                value={preprocessing.numerical.missing_strategy}
                onChange={(event) =>
                  setNumerical({
                    missing_strategy: event.target
                      .value as PreprocessingConfig["numerical"]["missing_strategy"],
                  })
                }
                className={SELECT_CLASS}
              >
                <option value="mean">Impute with training mean</option>
                <option value="median">Impute with training median</option>
                <option value="constant">Impute with a constant</option>
              </select>
            </div>

            {preprocessing.numerical.missing_strategy === "constant" ? (
              <div className="space-y-1.5">
                <label
                  htmlFor="numeric-fill-value"
                  className="block text-sm font-medium text-foreground"
                >
                  Constant fill value
                </label>
                <Input
                  id="numeric-fill-value"
                  type="number"
                  step="any"
                  value={preprocessing.numerical.fill_value}
                  onChange={(event) =>
                    setNumerical({
                      fill_value:
                        event.target.value === "" ? 0 : Number(event.target.value),
                    })
                  }
                />
                <p className="text-xs text-muted-foreground">
                  Applied to missing numeric cells in train and test.
                </p>
              </div>
            ) : null}

            <div className="space-y-1.5">
              <label htmlFor="numeric-scaling" className="block text-sm font-medium text-foreground">
                Feature scaling
              </label>
              <select
                id="numeric-scaling"
                value={preprocessing.numerical.scaling}
                onChange={(event) =>
                  setNumerical({
                    scaling: event.target
                      .value as PreprocessingConfig["numerical"]["scaling"],
                  })
                }
                className={SELECT_CLASS}
              >
                <option value="standard">Standard scaling (zero mean, unit variance)</option>
                <option value="minmax">Min–max scaling (to 0–1)</option>
                <option value="none">No scaling</option>
              </select>
              <p className="text-xs text-muted-foreground">
                Distance and margin-based models (KNN, SVC, SVR, regularized linear models)
                benefit from scaling.
              </p>
            </div>
          </div>
        </section>

        <section
          aria-labelledby="categorical-preprocessing-heading"
          className="rounded-lg border border-border bg-surface p-4"
        >
          <h3 id="categorical-preprocessing-heading" className="text-sm font-semibold tracking-tight">
            Categorical features
          </h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Text, boolean, date and other non-numeric columns.
          </p>

          <div className="mt-4 space-y-4">
            <div className="space-y-1.5">
              <label
                htmlFor="categorical-missing-strategy"
                className="block text-sm font-medium text-foreground"
              >
                Missing value handling
              </label>
              <select
                id="categorical-missing-strategy"
                value={preprocessing.categorical.missing_strategy}
                onChange={(event) =>
                  setCategorical({
                    missing_strategy: event.target
                      .value as PreprocessingConfig["categorical"]["missing_strategy"],
                  })
                }
                className={SELECT_CLASS}
              >
                <option value="most_frequent">Impute with most frequent category</option>
                <option value="constant">Impute with a constant label</option>
              </select>
            </div>

            {preprocessing.categorical.missing_strategy === "constant" ? (
              <div className="space-y-1.5">
                <label
                  htmlFor="categorical-fill-value"
                  className="block text-sm font-medium text-foreground"
                >
                  Constant category label
                </label>
                <Input
                  id="categorical-fill-value"
                  value={preprocessing.categorical.fill_value}
                  maxLength={120}
                  placeholder="missing"
                  onChange={(event) =>
                    setCategorical({ fill_value: event.target.value })
                  }
                />
                <p className="text-xs text-muted-foreground">
                  Missing categories are replaced with this label before encoding.
                </p>
              </div>
            ) : null}

            <div className="space-y-1.5">
              <label htmlFor="categorical-encoding" className="block text-sm font-medium text-foreground">
                Encoding
              </label>
              <select id="categorical-encoding" value="onehot" disabled className={SELECT_CLASS}>
                <option value="onehot">One-hot encoding</option>
              </select>
              <p className="text-xs text-muted-foreground">
                Categories seen in the training split become binary indicator columns.
                Unseen categories in test or new rows are ignored (all zeros).
              </p>
            </div>
          </div>
        </section>
      </div>

      <div className="flex items-start gap-2.5 rounded-lg border border-primary/20 bg-accent-soft px-4 py-3">
        <ShieldCheck className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
        <p className="text-xs leading-relaxed text-foreground">
          <span className="font-medium">No data leakage:</span> imputation statistics, scaling
          parameters and one-hot categories are fitted on the training split only, then applied
          unchanged to the test split and saved inside each trained model pipeline.
        </p>
      </div>
    </div>
  );
}
