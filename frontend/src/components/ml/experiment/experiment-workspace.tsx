"use client";

import { useQueryClient } from "@tanstack/react-query";
import { FlaskConical } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { EmptyState, ErrorState } from "@/components/feedback/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import { useDatasets } from "@/lib/hooks/use-datasets";
import {
  useMlCatalog,
  useMlExperiment,
  useMlExperimentResults,
  useMlExperimentStatus,
  useRunMlExperiment,
} from "@/lib/hooks/use-ml";
import {
  TASK_DEFAULT_METRIC,
  isActiveStatus,
  isTerminalExperimentStatus,
} from "@/lib/ml";

import { ExperimentHeader } from "./experiment-header";
import { ResultsWorkspace } from "./results-workspace";
import { TrainingProgress } from "./training-progress";

function ExperimentWorkspaceBody({
  experimentId,
}: {
  experimentId: string;
}) {
  const queryClient = useQueryClient();
  const detailQuery = useMlExperiment(experimentId);
  const detail = detailQuery.data;
  const catalogQuery = useMlCatalog();
  const datasetsQuery = useDatasets();
  const runMutation = useRunMlExperiment(experimentId);
  const [runError, setRunError] = React.useState<string | null>(null);
  const [primaryMetric, setPrimaryMetric] = React.useState("");
  const lastStatusRef = React.useRef<string | null>(null);

  const detailIsActive = Boolean(detail && isActiveStatus(detail.status));
  const statusQuery = useMlExperimentStatus(
    experimentId,
    detail?.status,
    detailIsActive,
  );
  const statusData = statusQuery.data;

  // Once a polled status flips from active to terminal, refresh the full
  // detail (model rows, metrics) and the experiment list.
  React.useEffect(() => {
    const next = statusData?.status;
    if (!next) return;
    const previous = lastStatusRef.current ?? detail?.status ?? null;
    lastStatusRef.current = next;
    if (previous && isActiveStatus(previous) && isTerminalExperimentStatus(next)) {
      void queryClient.invalidateQueries({
        queryKey: ["ml", "experiment", experimentId],
        exact: true,
      });
      void queryClient.invalidateQueries({ queryKey: ["ml", "experiments"] });
    }
  }, [statusData?.status, detail?.status, experimentId, queryClient]);

  const taskType = detail?.task_type;
  React.useEffect(() => {
    if (!taskType) return;
    setPrimaryMetric(TASK_DEFAULT_METRIC[taskType]);
  }, [taskType]);

  const showResults =
    detail !== undefined &&
    (detail.status === "completed" || detail.status === "completed_with_errors");
  const resultsQuery = useMlExperimentResults(
    experimentId,
    showResults ? primaryMetric : undefined,
  );

  if (detailQuery.isPending) {
    return (
      <div className="space-y-5" aria-label="Loading experiment">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-16 w-3/4" />
        <Skeleton className="h-16 w-full" />
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (detailQuery.isError || !detail) {
    const error = detailQuery.error;
    const notFound = error instanceof ApiError && error.status === 404;
    if (notFound) {
      return (
        <EmptyState
          icon={FlaskConical}
          title="Experiment not found"
          description="This ML experiment does not exist or may have been removed. Return to the ML Laboratory to open an existing experiment."
          action={
            <Button asChild>
              <Link href="/ml">Back to ML Laboratory</Link>
            </Button>
          }
        />
      );
    }
    return (
      <ErrorState
        title="Could not load this experiment"
        message={
          error instanceof Error ? error.message : "The experiment could not be loaded."
        }
        onRetry={() => void detailQuery.refetch()}
      />
    );
  }

  const datasetName = datasetsQuery.data?.find(
    (dataset) => dataset.id === detail.dataset_id,
  )?.original_filename;

  const activeDetail = isActiveStatus(detail.status);
  const effectiveStatus =
    activeDetail && statusData ? statusData.status : detail.status;
  const displayDetail =
    effectiveStatus === detail.status ? detail : { ...detail, status: effectiveStatus };

  const startRun = async () => {
    setRunError(null);
    try {
      await runMutation.mutateAsync();
    } catch (error) {
      setRunError(
        error instanceof Error ? error.message : "Training could not be started.",
      );
    }
  };

  return (
    <>
      <ExperimentHeader
        experiment={displayDetail}
        datasetName={datasetName}
        onRun={() => void startRun()}
        running={runMutation.isPending}
        runError={runError}
      />

      <TrainingProgress
        experiment={detail}
        status={statusData}
        onRun={() => void startRun()}
        running={runMutation.isPending}
      />

      {showResults ? (
        <ResultsWorkspace
          key={detail.id}
          experiment={detail}
          datasetName={datasetName}
          catalog={catalogQuery.data}
          results={resultsQuery.data}
          resultsPending={resultsQuery.isPending}
          resultsError={
            resultsQuery.isError
              ? resultsQuery.error instanceof Error
                ? resultsQuery.error.message
                : "The results request failed."
              : null
          }
          onRetryResults={() => void resultsQuery.refetch()}
          primaryMetric={primaryMetric || TASK_DEFAULT_METRIC[detail.task_type]}
          onPrimaryMetricChange={setPrimaryMetric}
        />
      ) : null}
    </>
  );
}

export function ExperimentWorkspace({ experimentId }: { experimentId: string }) {
  return <ExperimentWorkspaceBody key={experimentId} experimentId={experimentId} />;
}
