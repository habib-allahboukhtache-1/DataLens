"use client";

import * as React from "react";

import { EmptyState, ErrorState } from "@/components/feedback/states";
import { Skeleton } from "@/components/ui/skeleton";
import type {
  ExperimentDetail,
  ExperimentResults,
  MLCatalogResponse,
} from "@/lib/api/ml";
import { fallbackMetricSpecs } from "@/lib/ml";
import { cn } from "@/lib/utils";

import { ClassificationMetricsPanel } from "./classification-metrics-panel";
import { ComparisonPanel } from "./comparison-panel";
import { ConfusionMatrixPanel } from "./confusion-matrix-panel";
import { ModelDetailsPanel } from "./model-details-panel";
import { OverviewPanel } from "./overview-panel";
import { PredictionsPanel } from "./predictions-panel";
import { RegressionMetricsPanel } from "./regression-metrics-panel";

type TabId =
  | "overview"
  | "comparison"
  | "metrics"
  | "confusion"
  | "predictions"
  | "details";

interface TabDef {
  id: TabId;
  label: string;
}

export function ResultsWorkspace({
  experiment,
  datasetName,
  catalog,
  results,
  resultsPending,
  resultsError,
  onRetryResults,
  primaryMetric,
  onPrimaryMetricChange,
}: {
  experiment: ExperimentDetail;
  datasetName?: string;
  catalog: MLCatalogResponse | undefined;
  results: ExperimentResults | undefined;
  resultsPending: boolean;
  resultsError: string | null;
  onRetryResults: () => void;
  primaryMetric: string;
  onPrimaryMetricChange: (metric: string) => void;
}) {
  const isClassification = experiment.task_type === "classification";
  const tabs = React.useMemo<TabDef[]>(() => {
    const list: TabDef[] = [
      { id: "overview", label: "Overview" },
      { id: "comparison", label: "Model Comparison" },
      {
        id: "metrics",
        label: isClassification ? "Classification Metrics" : "Regression Metrics",
      },
    ];
    if (isClassification) list.push({ id: "confusion", label: "Confusion Matrix" });
    list.push({ id: "predictions", label: "Predictions" });
    list.push({ id: "details", label: "Model Details" });
    return list;
  }, [isClassification]);

  const [active, setActive] = React.useState<TabId>("overview");
  const [selectedModelId, setSelectedModelId] = React.useState("");
  const tabRefs = React.useRef<(HTMLButtonElement | null)[]>([]);

  const taskSpec = catalog?.tasks.find((task) => task.task_type === experiment.task_type);
  const metricSpecs = taskSpec?.metrics?.length
    ? taskSpec.metrics
    : fallbackMetricSpecs(experiment.task_type);
  const maxBatchSize = catalog?.limits.predict_max_batch_size ?? 200;

  const succeededModels = experiment.models.filter((model) => model.status === "succeeded");
  const selectedModel =
    succeededModels.find((model) => model.model_id === selectedModelId) ??
    succeededModels.find((model) => model.model_id === results?.best_model_id) ??
    succeededModels[0];
  const effectiveModelId = selectedModel?.model_id ?? "";

  const onTabKeyDown = (event: React.KeyboardEvent, index: number) => {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    event.preventDefault();
    const delta = event.key === "ArrowRight" ? 1 : -1;
    const next = (index + delta + tabs.length) % tabs.length;
    setActive(tabs[next].id);
    tabRefs.current[next]?.focus();
  };

  const showModelSelector = active !== "overview" && active !== "comparison";

  const renderResultsGated = (render: (data: ExperimentResults) => React.ReactNode) => {
    if (resultsPending) {
      return (
        <div className="space-y-4" aria-label="Loading results">
          <Skeleton className="h-24 w-full" />
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Skeleton className="h-[76px] w-full" />
            <Skeleton className="h-[76px] w-full" />
            <Skeleton className="h-[76px] w-full" />
            <Skeleton className="h-[76px] w-full" />
          </div>
          <Skeleton className="h-60 w-full" />
        </div>
      );
    }
    if (resultsError || !results) {
      return (
        <ErrorState
          title="Could not load experiment results"
          message={resultsError ?? "The results payload was empty."}
          onRetry={onRetryResults}
        />
      );
    }
    return render(results);
  };

  const renderPanel = () => {
    if (active === "overview") {
      return renderResultsGated((data) => (
        <OverviewPanel
          experiment={experiment}
          results={data}
          catalog={catalog}
          datasetName={datasetName}
          onNavigate={(tab) => setActive(tab)}
        />
      ));
    }

    if (active === "comparison") {
      return renderResultsGated((data) => (
        <ComparisonPanel
          results={data}
          metricSpecs={metricSpecs}
          primaryMetric={data.primary_metric || primaryMetric}
          onPrimaryMetricChange={onPrimaryMetricChange}
          onInspectModel={(modelId) => {
            setSelectedModelId(modelId);
            setActive("predictions");
          }}
        />
      ));
    }

    if (experiment.models.length > 0 && succeededModels.length === 0) {
      return (
        <EmptyState
          title="No successful models"
          description="Every configured model failed during training, so there are no metrics, predictions or artifacts to inspect. Check the errors above and retry training."
        />
      );
    }

    if (active === "metrics") {
      return isClassification ? (
        <ClassificationMetricsPanel model={selectedModel} />
      ) : (
        <RegressionMetricsPanel model={selectedModel} />
      );
    }

    if (active === "confusion") {
      return <ConfusionMatrixPanel model={selectedModel} />;
    }

    if (active === "predictions") {
      return selectedModel && effectiveModelId ? (
        <PredictionsPanel
          key={effectiveModelId}
          experimentId={experiment.id}
          model={selectedModel}
          taskType={experiment.task_type}
        />
      ) : (
        <EmptyState
          title="No trained model selected"
          description="Select a succeeded model to inspect its held-out test predictions."
        />
      );
    }

    return selectedModel && effectiveModelId ? (
      <ModelDetailsPanel
        key={effectiveModelId}
        experimentId={experiment.id}
        model={selectedModel}
        catalog={catalog}
        maxBatchSize={maxBatchSize}
      />
    ) : (
      <EmptyState
        title="No trained model selected"
        description="Select a succeeded model to inspect its configuration and artifacts."
      />
    );
  };

  return (
    <section aria-labelledby="results-heading" className="mt-2">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 id="results-heading" className="text-base font-semibold tracking-tight">
            Results
          </h2>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Every metric below is computed from actual predictions on the held-out test split.
          </p>
        </div>
      </div>

      <div
        role="tablist"
        aria-label="Experiment result sections"
        className="mb-4 flex gap-1 overflow-x-auto border-b border-border"
      >
        {tabs.map((tab, index) => {
          const selected = active === tab.id;
          return (
            <button
              key={tab.id}
              ref={(element) => {
                tabRefs.current[index] = element;
              }}
              role="tab"
              type="button"
              id={`ml-tab-${tab.id}`}
              aria-selected={selected}
              aria-controls={`ml-panel-${tab.id}`}
              tabIndex={selected ? 0 : -1}
              onClick={() => setActive(tab.id)}
              onKeyDown={(event) => onTabKeyDown(event, index)}
              className={cn(
                "-mb-px whitespace-nowrap border-b-2 px-3.5 py-2 text-sm transition-colors",
                selected
                  ? "border-primary font-medium text-foreground"
                  : "border-transparent text-muted-foreground hover:border-border hover:text-foreground",
              )}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {showModelSelector ? (
        <div className="mb-4 flex flex-wrap items-end gap-3 rounded-lg border border-border bg-surface px-4 py-3 shadow-card">
          <div className="min-w-[220px] max-w-xs flex-1 space-y-1">
            <label
              htmlFor="result-model-select"
              className="block text-[10px] font-medium uppercase tracking-wide text-muted-foreground"
            >
              Model
            </label>
            <select
              id="result-model-select"
              value={effectiveModelId}
              onChange={(event) => setSelectedModelId(event.target.value)}
              disabled={succeededModels.length === 0}
              className="h-9 w-full rounded-md border border-border bg-surface px-3 text-sm text-foreground shadow-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-50"
            >
              {succeededModels.length === 0 ? (
                <option value="">No succeeded models</option>
              ) : (
                succeededModels.map((model) => (
                  <option key={model.model_id} value={model.model_id}>
                    {model.display_name}
                    {model.model_id === results?.best_model_id ? " — best for primary metric" : ""}
                  </option>
                ))
              )}
            </select>
          </div>
          <p className="max-w-lg text-[11px] leading-relaxed text-muted-foreground">
            Model-scoped views (metrics, confusion matrix, predictions, details) follow this
            selector. The comparison tab always ranks every succeeded model.
          </p>
        </div>
      ) : null}

      <div
        role="tabpanel"
        id={`ml-panel-${active}`}
        aria-labelledby={`ml-tab-${active}`}
        tabIndex={0}
        className="focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
      >
        {renderPanel()}
      </div>
    </section>
  );
}
