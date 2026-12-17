"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError } from "@/lib/api/client";
import {
  createMlExperiment,
  fetchMlCatalog,
  fetchMlExperiment,
  fetchMlExperimentResults,
  fetchMlExperimentStatus,
  fetchMlExperiments,
  fetchMlModelDetail,
  fetchMlPredictions,
  predictWithMlModel,
  runMlExperiment,
  type ExperimentConfigPayload,
  type ExperimentDetail,
  type ModelDetail,
  type PredictResponse,
  type PredictionsQuery,
} from "@/lib/api/ml";

function shouldRetry(failureCount: number, error: Error): boolean {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false;
  return failureCount < 1;
}

/** Static algorithm/metric catalog used by the wizard and charts. */
export function useMlCatalog() {
  return useQuery({
    queryKey: ["ml", "catalog"],
    queryFn: ({ signal }) => fetchMlCatalog(signal),
    staleTime: Infinity,
    gcTime: Infinity,
  });
}

export function useMlExperiments() {
  return useQuery({
    queryKey: ["ml", "experiments"],
    queryFn: ({ signal }) => fetchMlExperiments(signal),
  });
}

export function useMlExperiment(id: string) {
  return useQuery({
    queryKey: ["ml", "experiment", id],
    queryFn: ({ signal }) => fetchMlExperiment(id, signal),
    enabled: Boolean(id),
    retry: shouldRetry,
    staleTime: 5_000,
  });
}

/**
 * Polls the lightweight status endpoint while an experiment is queued or
 * running. Polling stops as soon as the experiment reaches a terminal state.
 */
export function useMlExperimentStatus(
  id: string,
  initialStatus?: string | null,
  enabled = true,
) {
  return useQuery({
    queryKey: ["ml", "experiment", id, "status"],
    queryFn: ({ signal }) => fetchMlExperimentStatus(id, signal),
    enabled: Boolean(id) && enabled,
    retry: false,
    staleTime: 0,
    refetchInterval: (query) => {
      const status = query.state.data?.status ?? initialStatus;
      return status === "queued" || status === "running" ? 1_000 : false;
    },
  });
}

export function useMlExperimentResults(id: string, primaryMetric?: string) {
  return useQuery({
    queryKey: ["ml", "experiment", id, "results", primaryMetric ?? "default"],
    queryFn: ({ signal }) => fetchMlExperimentResults(id, primaryMetric, signal),
    enabled: Boolean(id) && Boolean(primaryMetric),
    retry: shouldRetry,
  });
}

export function useMlPredictions(experimentId: string, query: PredictionsQuery | null) {
  return useQuery({
    queryKey: [
      "ml",
      "experiment",
      experimentId,
      "predictions",
      query?.modelId ?? "",
      query?.page ?? 1,
      query?.pageSize ?? 25,
      Boolean(query?.onlyIncorrect),
    ],
    queryFn: ({ signal }) => fetchMlPredictions(experimentId, query as PredictionsQuery, signal),
    enabled: Boolean(experimentId) && Boolean(query?.modelId),
    retry: shouldRetry,
    placeholderData: (previous) => previous,
  });
}

export function useMlModelDetail(experimentId: string, modelId: string) {
  return useQuery({
    queryKey: ["ml", "experiment", experimentId, "model", modelId],
    queryFn: ({ signal }) => fetchMlModelDetail(experimentId, modelId, signal),
    enabled: Boolean(experimentId) && Boolean(modelId),
    retry: shouldRetry,
  });
}

export interface CreateExperimentVariables {
  payload: ExperimentConfigPayload;
  startTraining: boolean;
}

export interface CreateExperimentResult {
  experiment: ExperimentDetail;
  started: boolean;
  runError: Error | null;
}

export function useCreateMlExperiment() {
  const queryClient = useQueryClient();
  return useMutation<CreateExperimentResult, Error, CreateExperimentVariables>({
    mutationFn: async ({ payload, startTraining }) => {
      const experiment = await createMlExperiment(payload);
      if (!startTraining) return { experiment, started: false, runError: null };
      try {
        const queued = await runMlExperiment(experiment.id);
        return { experiment: queued, started: true, runError: null };
      } catch (error) {
        return {
          experiment,
          started: false,
          runError: error instanceof Error ? error : new Error("Training could not be started."),
        };
      }
    },
    onSuccess: (result) => {
      queryClient.invalidateQueries({ queryKey: ["ml", "experiments"] });
      queryClient.setQueryData(["ml", "experiment", result.experiment.id], result.experiment);
      queryClient.invalidateQueries({
        queryKey: ["ml", "experiment", result.experiment.id, "status"],
      });
    },
  });
}

export function useRunMlExperiment(id: string) {
  const queryClient = useQueryClient();
  return useMutation<ExperimentDetail, Error, void>({
    mutationFn: () => runMlExperiment(id),
    onSuccess: (experiment) => {
      queryClient.setQueryData(["ml", "experiment", id], experiment);
      // Drop any previous terminal status snapshot so polling reflects this run.
      queryClient.removeQueries({ queryKey: ["ml", "experiment", id, "status"], exact: true });
      queryClient.invalidateQueries({ queryKey: ["ml", "experiment", id, "status"] });
      queryClient.invalidateQueries({ queryKey: ["ml", "experiments"] });
    },
  });
}

export interface PredictVariables {
  modelId: string;
  rows: Record<string, unknown>[];
}

export function usePredictWithMlModel(experimentId: string) {
  return useMutation<PredictResponse, Error, PredictVariables>({
    mutationFn: ({ modelId, rows }) => predictWithMlModel(experimentId, modelId, rows),
  });
}

/** Re-exported so model details can create a fresh detail query key if needed. */
export function useInvalidateExperiment(experimentId: string) {
  const queryClient = useQueryClient();
  return () => {
    queryClient.invalidateQueries({ queryKey: ["ml", "experiment", experimentId] });
    queryClient.invalidateQueries({ queryKey: ["ml", "experiments"] });
  };
}
