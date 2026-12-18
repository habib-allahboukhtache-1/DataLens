"use client";

import { AlertCircle, ArrowLeft, Check, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { ErrorState } from "@/components/feedback/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { validateMlExperiment, type MLCatalogResponse, type TaskType, type ValidationResponse } from "@/lib/api/ml";
import { useComputeCapabilities } from "@/lib/hooks/use-compute";
import { useDatasets, useDataset } from "@/lib/hooks/use-datasets";
import { useCreateMlExperiment, useMlCatalog } from "@/lib/hooks/use-ml";
import { TASK_META } from "@/lib/ml";
import {
  WIZARD_STEPS,
  buildExperimentPayload,
  defaultAlgorithmParams,
  gpuCapableAlgorithms,
  initialWizardState,
  missingPrerequisites,
  stepIndex,
  type WizardState,
  type WizardStepId,
} from "@/lib/ml-wizard";

import { ComputeBackendField } from "../compute-backend-field";
import { StepDataset } from "./step-dataset";
import { StepModels } from "./step-models";
import { StepPreprocessing } from "./step-preprocessing";
import { StepReview } from "./step-review";
import { StepSplit } from "./step-split";
import { StepTask } from "./step-task";
import { WizardStepper } from "./wizard-stepper";

interface ValidationRecord {
  signature: string;
  response: ValidationResponse | null;
  error: string | null;
  pending: boolean;
}

function validateCurrentStep(
  step: WizardStepId,
  state: WizardState,
  catalog: MLCatalogResponse,
): string | null {
  if (step === "dataset") {
    return state.datasetId ? null : "Select a dataset to continue.";
  }
  if (step === "task") {
    if (!state.name.trim()) return "Enter an experiment name.";
    if (!state.targetColumn) return "Select a target column.";
    if (state.featureColumns.length === 0) return "Select at least one feature column.";
    if (state.featureColumns.includes(state.targetColumn)) {
      return "The target column cannot also be a feature.";
    }
    return null;
  }
  if (step === "split") {
    const { limits } = catalog;
    if (
      !Number.isFinite(state.split.test_size) ||
      state.split.test_size < limits.min_test_size ||
      state.split.test_size > limits.max_test_size
    ) {
      return `Test size must be between ${Math.round(limits.min_test_size * 100)}% and ${Math.round(
        limits.max_test_size * 100,
      )}%.`;
    }
    if (
      !Number.isInteger(state.split.random_seed) ||
      state.split.random_seed < 0 ||
      state.split.random_seed > 2 ** 32 - 1
    ) {
      return "Random seed must be a whole number between 0 and 4,294,967,295.";
    }
    return null;
  }
  if (step === "models") {
    if (state.selectedAlgorithms.length === 0) return "Select at least one algorithm.";
    if (state.selectedAlgorithms.length > catalog.limits.max_models_per_experiment) {
      return `Select at most ${catalog.limits.max_models_per_experiment} algorithms.`;
    }
    return null;
  }
  return null;
}

function WizardForm({
  catalog,
  initialDatasetId,
}: {
  catalog: MLCatalogResponse;
  initialDatasetId: string;
}) {
  const router = useRouter();
  const [state, setState] = React.useState<WizardState>(() =>
    initialWizardState(catalog.defaults, initialDatasetId),
  );
  const [step, setStep] = React.useState<WizardStepId>("dataset");
  const [stepError, setStepError] = React.useState<string | null>(null);
  const [validation, setValidation] = React.useState<ValidationRecord | null>(null);
  const [createError, setCreateError] = React.useState<string | null>(null);
  const [runError, setRunError] = React.useState<string | null>(null);
  const [savedExperimentId, setSavedExperimentId] = React.useState<string | null>(null);
  const validationSeqRef = React.useRef(0);
  const createMutation = useCreateMlExperiment();
  const [creating, setCreating] = React.useState(false);

  const datasetsQuery = useDatasets();
  const datasetQuery = useDataset(state.datasetId);
  const computeCapabilities = useComputeCapabilities();
  const datasets = datasetsQuery.data ?? [];
  const datasetDetail = datasetQuery.data;
  const datasetName = datasets.find((item) => item.id === state.datasetId)?.original_filename;
  const columns = datasetDetail?.columns ?? [];

  const payload = React.useMemo(() => buildExperimentPayload(state), [state]);
  const signature = React.useMemo(() => JSON.stringify(payload), [payload]);
  const prerequisites = React.useMemo(() => missingPrerequisites(state), [state]);
  const prerequisiteKey = prerequisites.join("|");

  // ---------------------------------------------------------- live validation
  React.useEffect(() => {
    if (step !== "review" || prerequisiteKey.length > 0) {
      validationSeqRef.current += 1;
      setValidation(null);
      return;
    }
    const seq = ++validationSeqRef.current;
    const controller = new AbortController();
    setValidation({ signature, response: null, error: null, pending: true });
    const timer = window.setTimeout(() => {
      validateMlExperiment(payload, controller.signal)
        .then((response) => {
          if (seq !== validationSeqRef.current) return;
          setValidation({ signature, response, error: null, pending: false });
        })
        .catch((error: unknown) => {
          if (controller.signal.aborted) return;
          if (seq !== validationSeqRef.current) return;
          setValidation({
            signature,
            response: null,
            error: error instanceof Error ? error.message : "Validation failed.",
            pending: false,
          });
        });
    }, 350);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [step, signature, prerequisiteKey, payload]);

  const freshValidation = validation && validation.signature === signature ? validation : null;
  const validatingPossible = step === "review" && prerequisites.length === 0;
  const validating =
    validatingPossible && (!freshValidation || freshValidation.pending);
  const canCreate =
    freshValidation?.response?.valid === true &&
    !freshValidation.pending &&
    !creating &&
    !savedExperimentId;

  // --------------------------------------------------------------- mutations
  const clearCreateState = () => {
    setCreateError(null);
    setRunError(null);
    setStepError(null);
  };

  const updateState = (updater: (previous: WizardState) => WizardState) => {
    setState((previous) => updater(previous));
    clearCreateState();
  };

  const submit = async (startTraining: boolean) => {
    if (!canCreate) return;
    setCreateError(null);
    setRunError(null);
    setCreating(true);
    try {
      const result = await createMutation.mutateAsync({ payload, startTraining });
      if (result.runError) {
        setRunError(result.runError.message);
        setSavedExperimentId(result.experiment.id);
        setCreating(false);
        return;
      }
      router.push(`/ml/experiments/${result.experiment.id}`);
    } catch (error: unknown) {
      setCreateError(
        error instanceof Error ? error.message : "The experiment could not be created.",
      );
      setCreating(false);
    }
  };

  // ------------------------------------------------------------------ actions
  const onSelectStep = (next: WizardStepId) => {
    setStep(next);
    setStepError(null);
  };

  const goBack = () => {
    const index = stepIndex(step);
    if (index > 0) onSelectStep(WIZARD_STEPS[index - 1].id);
  };

  const goNext = () => {
    const issue = validateCurrentStep(step, state, catalog);
    if (issue) {
      setStepError(issue);
      return;
    }
    const index = stepIndex(step);
    if (index < WIZARD_STEPS.length - 1) {
      onSelectStep(WIZARD_STEPS[index + 1].id);
    }
  };

  const changeTaskType = (taskType: TaskType) => {
    if (taskType === state.taskType) return;
    updateState((previous) => ({
      ...previous,
      taskType,
      targetColumn: "",
      featureColumns: [],
      selectedAlgorithms: [],
      algorithmParams: {},
    }));
  };

  const selectDataset = (id: string) => {
    if (id === state.datasetId) return;
    updateState((previous) => ({
      ...previous,
      datasetId: id,
      targetColumn: "",
      featureColumns: [],
    }));
  };

  const toggleAlgorithm = (algorithm: string) => {
    updateState((previous) => {
      const selected = previous.selectedAlgorithms.includes(algorithm);
      if (selected) {
        return {
          ...previous,
          selectedAlgorithms: previous.selectedAlgorithms.filter((item) => item !== algorithm),
        };
      }
      if (previous.selectedAlgorithms.length >= catalog.limits.max_models_per_experiment) {
        return previous;
      }
      const params =
        previous.algorithmParams[algorithm] ??
        defaultAlgorithmParams(catalog, previous.taskType, algorithm);
      return {
        ...previous,
        selectedAlgorithms: [...previous.selectedAlgorithms, algorithm],
        algorithmParams: { ...previous.algorithmParams, [algorithm]: params },
      };
    });
  };

  const changeParam = (algorithm: string, name: string, value: unknown) => {
    updateState((previous) => ({
      ...previous,
      algorithmParams: {
        ...previous.algorithmParams,
        [algorithm]: {
          ...(previous.algorithmParams[algorithm] ?? {}),
          [name]: value,
        },
      },
    }));
  };

  const currentStep = WIZARD_STEPS[stepIndex(step)];
  const isReview = step === "review";

  return (
    <>
      <div className="mb-5">
        <Button asChild variant="ghost" size="sm" className="-ml-2 px-2">
          <Link href="/ml">
            <ArrowLeft aria-hidden />
            ML Laboratory
          </Link>
        </Button>
        <div className="mt-2">
          <h1 className="text-xl font-semibold tracking-tight text-foreground sm:text-2xl">
            New ML experiment
          </h1>
          <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
            Configure a reproducible {TASK_META[state.taskType].label.toLowerCase()} experiment
            step by step. Nothing is trained until you create the experiment.
          </p>
        </div>
      </div>

      <div className="mb-4">
        <WizardStepper current={step} onSelect={onSelectStep} />
      </div>

      <div className="rounded-lg border border-border bg-surface shadow-card">
        <div className="border-b border-border px-4 py-3.5 sm:px-6">
          <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
            Step {stepIndex(step) + 1} of {WIZARD_STEPS.length}
          </p>
          <h2 className="mt-0.5 text-base font-semibold tracking-tight">
            {currentStep.title}
          </h2>
          <p className="mt-0.5 text-xs text-muted-foreground">{currentStep.description}</p>
        </div>

        <div className="px-4 py-5 sm:px-6 sm:py-6">
          {step === "dataset" ? (
            <StepDataset
              datasets={datasets}
              isPending={datasetsQuery.isPending}
              isError={datasetsQuery.isError}
              errorMessage={
                datasetsQuery.error instanceof Error
                  ? datasetsQuery.error.message
                  : undefined
              }
              onRetry={() => void datasetsQuery.refetch()}
              selectedId={state.datasetId}
              onSelect={selectDataset}
              detail={datasetDetail}
              detailLoading={Boolean(state.datasetId) && datasetQuery.isPending}
              detailError={
                state.datasetId && datasetQuery.isError
                  ? datasetQuery.error instanceof Error
                    ? datasetQuery.error.message
                    : "The dataset could not be loaded."
                  : undefined
              }
              onRetryDetail={() => void datasetQuery.refetch()}
            />
          ) : null}

          {step === "task" ? (
            <StepTask
              catalog={catalog}
              name={state.name}
              onNameChange={(name) => updateState((previous) => ({ ...previous, name }))}
              taskType={state.taskType}
              onTaskTypeChange={changeTaskType}
              targetColumn={state.targetColumn}
              onTargetChange={(targetColumn) =>
                updateState((previous) => ({
                  ...previous,
                  targetColumn,
                  featureColumns: previous.featureColumns.filter(
                    (column) => column !== targetColumn,
                  ),
                }))
              }
              featureColumns={state.featureColumns}
              onFeaturesChange={(featureColumns) =>
                updateState((previous) => ({ ...previous, featureColumns }))
              }
              columns={columns}
              columnsLoading={Boolean(state.datasetId) && datasetQuery.isPending}
              columnsError={
                state.datasetId && datasetQuery.isError
                  ? datasetQuery.error instanceof Error
                    ? datasetQuery.error.message
                    : "The dataset columns could not be loaded."
                  : undefined
              }
              onRetryColumns={() => void datasetQuery.refetch()}
            />
          ) : null}

          {step === "split" ? (
            <StepSplit
              split={state.split}
              onChange={(split) => updateState((previous) => ({ ...previous, split }))}
              limits={catalog.limits}
              taskType={state.taskType}
            />
          ) : null}

          {step === "preprocessing" ? (
            <StepPreprocessing
              preprocessing={state.preprocessing}
              onChange={(preprocessing) =>
                updateState((previous) => ({ ...previous, preprocessing }))
              }
            />
          ) : null}

          {step === "models" ? (
            <div className="space-y-6">
              <ComputeBackendField
                value={state.computeBackend}
                onChange={(computeBackend) =>
                  updateState((previous) => ({ ...previous, computeBackend }))
                }
                capabilities={computeCapabilities.data}
                capabilitiesLoading={computeCapabilities.isPending}
                gpuCapableAlgorithms={gpuCapableAlgorithms(
                  catalog,
                  state.taskType,
                  state.selectedAlgorithms,
                )}
              />
              <StepModels
                catalog={catalog}
                taskType={state.taskType}
                selectedAlgorithms={state.selectedAlgorithms}
                algorithmParams={state.algorithmParams}
                onToggle={toggleAlgorithm}
                onParamChange={changeParam}
                onClear={() =>
                  updateState((previous) => ({
                    ...previous,
                    selectedAlgorithms: [],
                    algorithmParams: {},
                  }))
                }
                maxModels={catalog.limits.max_models_per_experiment}
              />
            </div>
          ) : null}

          {step === "review" ? (
            <StepReview
              catalog={catalog}
              state={state}
              datasetName={datasetName}
              validation={freshValidation?.response ?? null}
              validating={validating}
              validationError={freshValidation?.error ?? null}
              missing={prerequisites}
              validatingPossible={validatingPossible}
              onEdit={onSelectStep}
            />
          ) : null}
        </div>

        {stepError ? (
          <div
            role="alert"
            className="mx-4 mb-4 flex items-center gap-2 rounded-md border border-error/30 bg-error/5 px-3.5 py-2.5 text-sm text-error sm:mx-6"
          >
            <AlertCircle className="size-4 shrink-0" aria-hidden />
            {stepError}
          </div>
        ) : null}

        {createError ? (
          <div
            role="alert"
            className="mx-4 mb-4 flex items-start gap-2 rounded-md border border-error/30 bg-error/5 px-3.5 py-2.5 text-sm text-error sm:mx-6"
          >
            <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
            <span>
              <span className="font-medium">Could not create experiment: </span>
              {createError}
            </span>
          </div>
        ) : null}

        {runError && savedExperimentId ? (
          <div
            role="alert"
            className="mx-4 mb-4 rounded-md border border-warning/30 bg-warning/10 px-3.5 py-2.5 text-sm text-warning sm:mx-6"
          >
            <p>
              The experiment was saved, but training could not be started automatically:{" "}
              {runError}
            </p>
            <Button asChild variant="outline" size="sm" className="mt-2">
              <Link href={`/ml/experiments/${savedExperimentId}`}>
                Open experiment and start training
              </Link>
            </Button>
          </div>
        ) : null}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border bg-muted/20 px-4 py-3.5 sm:px-6">
          <Button
            type="button"
            variant="outline"
            onClick={goBack}
            disabled={stepIndex(step) === 0 || creating}
          >
            <ArrowLeft aria-hidden />
            Back
          </Button>

          {isReview ? (
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => void submit(false)}
                disabled={!canCreate}
              >
                {creating && !runError ? (
                  <Loader2 className="animate-spin" aria-hidden />
                ) : (
                  <Check aria-hidden />
                )}
                Save experiment
              </Button>
              <Button
                type="button"
                onClick={() => void submit(true)}
                disabled={!canCreate}
              >
                {creating ? (
                  <Loader2 className="animate-spin" aria-hidden />
                ) : (
                  <Check aria-hidden />
                )}
                Create &amp; start training
              </Button>
            </div>
          ) : (
            <Button type="button" onClick={goNext}>
              Next step
            </Button>
          )}
        </div>
      </div>
    </>
  );
}

export function MlWizard({ initialDatasetId = "" }: { initialDatasetId?: string }) {
  const catalogQuery = useMlCatalog();

  if (catalogQuery.isPending) {
    return (
      <div className="space-y-5" aria-label="Loading ML wizard">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-14 w-full" />
        <Skeleton className="h-72 w-full" />
      </div>
    );
  }

  if (catalogQuery.isError || !catalogQuery.data) {
    return (
      <ErrorState
        title="Could not load the ML catalog"
        message={
          catalogQuery.error instanceof Error
            ? catalogQuery.error.message
            : "The algorithm catalog could not be loaded."
        }
        onRetry={() => void catalogQuery.refetch()}
      />
    );
  }

  return <WizardForm catalog={catalogQuery.data} initialDatasetId={initialDatasetId} />;
}
