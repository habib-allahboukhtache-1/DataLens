import type {
  AlgorithmSpec,
  ExperimentConfigPayload,
  MLComputeBackend,
  MLDefaults,
  MLCatalogResponse,
  PreprocessingConfig,
  SplitConfig,
  TaskSpec,
  TaskType,
} from "@/lib/api/ml";

export const WIZARD_STEPS = [
  {
    id: "dataset",
    title: "Dataset",
    description: "Choose the dataset to train on. The source file is never modified.",
  },
  {
    id: "task",
    title: "Task",
    description: "Name the experiment, pick the task type and choose the target and features.",
  },
  {
    id: "split",
    title: "Split",
    description: "Hold out a test set with a reproducible random seed.",
  },
  {
    id: "preprocessing",
    title: "Preprocessing",
    description: "Configure imputation and scaling. Everything is fitted on the training split only.",
  },
  {
    id: "models",
    title: "Models",
    description: "Select candidate algorithms and tune their small set of hyperparameters.",
  },
  {
    id: "review",
    title: "Review",
    description: "Validate the configuration against your real data before creating the experiment.",
  },
] as const;

export type WizardStepId = (typeof WIZARD_STEPS)[number]["id"];

export interface WizardState {
  datasetId: string;
  name: string;
  taskType: TaskType;
  targetColumn: string;
  featureColumns: string[];
  split: SplitConfig;
  preprocessing: PreprocessingConfig;
  selectedAlgorithms: string[];
  algorithmParams: Record<string, Record<string, unknown>>;
  computeBackend: MLComputeBackend;
}

export function initialWizardState(
  defaults: MLDefaults,
  presetDatasetId = "",
): WizardState {
  return {
    datasetId: presetDatasetId,
    name: "",
    taskType: "classification",
    targetColumn: "",
    featureColumns: [],
    split: { ...defaults.split },
    preprocessing: {
      numerical: { ...defaults.preprocessing.numerical },
      categorical: { ...defaults.preprocessing.categorical },
    },
    selectedAlgorithms: [],
    algorithmParams: {},
    computeBackend: "auto",
  };
}

export function taskSpecFor(
  catalog: MLCatalogResponse,
  taskType: TaskType,
): TaskSpec | undefined {
  return catalog.tasks.find((task) => task.task_type === taskType);
}

export function algorithmSpecFor(
  catalog: MLCatalogResponse,
  taskType: TaskType,
  algorithm: string,
): AlgorithmSpec | undefined {
  return taskSpecFor(catalog, taskType)?.algorithms.find(
    (spec) => spec.algorithm === algorithm,
  );
}

export function defaultAlgorithmParams(
  catalog: MLCatalogResponse,
  taskType: TaskType,
  algorithm: string,
): Record<string, unknown> {
  const spec = algorithmSpecFor(catalog, taskType, algorithm);
  return spec ? { ...spec.defaults } : {};
}

/** Regression always splits randomly; only classification uses stratification. */
export function effectiveSplit(state: Pick<WizardState, "split" | "taskType">): SplitConfig {
  return {
    ...state.split,
    stratify: state.taskType === "classification" ? state.split.stratify : false,
  };
}

export function buildExperimentPayload(state: WizardState): ExperimentConfigPayload {
  return {
    name: state.name.trim(),
    dataset_id: state.datasetId,
    task_type: state.taskType,
    target_column: state.targetColumn,
    feature_columns: [...state.featureColumns],
    split: effectiveSplit(state),
    preprocessing: state.preprocessing,
    algorithms: state.selectedAlgorithms.map((algorithm) => ({
      algorithm,
      params: state.algorithmParams[algorithm] ?? {},
    })),
    compute_backend: state.computeBackend,
  };
}

/** Selected algorithms that have a GPU implementation in the catalog. */
export function gpuCapableAlgorithms(
  catalog: MLCatalogResponse,
  taskType: TaskType,
  selectedAlgorithms: string[],
): string[] {
  const task = taskSpecFor(catalog, taskType);
  const gpuSet = new Set(
    (task?.algorithms ?? []).filter((spec) => spec.supports_gpu).map((spec) => spec.algorithm),
  );
  return selectedAlgorithms.filter((algorithm) => gpuSet.has(algorithm));
}

/**
 * Shape-level prerequisites for calling POST /ml/validate and creating an
 * experiment. Deeper checks (dtypes, class counts, split feasibility,
 * hyperparameter bounds) are always performed by the backend validator.
 */
export function missingPrerequisites(state: WizardState): string[] {
  const issues: string[] = [];
  if (!state.datasetId) issues.push("Choose a dataset on step 1.");
  if (!state.name.trim()) issues.push("Enter an experiment name on step 2.");
  if (!state.targetColumn) issues.push("Choose a target column on step 2.");
  if (state.featureColumns.length === 0) {
    issues.push("Select at least one feature column on step 2.");
  }
  if (state.featureColumns.includes(state.targetColumn)) {
    issues.push("The target column cannot also be a feature.");
  }
  if (
    !Number.isInteger(state.split.random_seed) ||
    state.split.random_seed < 0 ||
    state.split.random_seed > 2 ** 32 - 1
  ) {
    issues.push("Random seed must be a whole number between 0 and 4,294,967,295 on step 3.");
  }
  if (state.selectedAlgorithms.length === 0) {
    issues.push("Select at least one algorithm on step 5.");
  }
  return issues;
}

/** Parse a controlled form value into the value type expected by the backend. */
export function parseParamInput(kind: string, raw: string): unknown {
  if (kind === "boolean") return raw === "true";
  if (kind === "select") return raw;
  if (raw.trim() === "") return null;
  const numeric = Number(raw);
  return Number.isNaN(numeric) ? raw : numeric;
}

export function hasParamValue(value: unknown): boolean {
  return value !== null && value !== undefined && value !== "";
}

export function stepIndex(step: WizardStepId): number {
  return WIZARD_STEPS.findIndex((item) => item.id === step);
}
