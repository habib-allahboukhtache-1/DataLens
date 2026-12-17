"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  applyCleaningPipeline,
  fetchCleaningOperations,
  fetchDatasetPipelines,
  previewCleaningPipeline,
  validateCleaningPipeline,
  type ApplyResponse,
  type CleaningOperation,
  type PreviewResponse,
  type PipelineValidationResponse,
} from "@/lib/api/cleaning";

/** Static operation catalog (metadata for the palette and configuration forms). */
export function useCleaningOperations() {
  return useQuery({
    queryKey: ["cleaning-operations"],
    queryFn: ({ signal }) => fetchCleaningOperations(signal),
    staleTime: Infinity,
    gcTime: Infinity,
  });
}

export function useDatasetPipelines(datasetId: string) {
  return useQuery({
    queryKey: ["cleaning-pipelines", datasetId],
    queryFn: ({ signal }) => fetchDatasetPipelines(datasetId, signal),
    enabled: Boolean(datasetId),
  });
}

export function useValidatePipeline(datasetId: string) {
  return useMutation<PipelineValidationResponse, Error, CleaningOperation[]>({
    mutationFn: (operations) => validateCleaningPipeline(datasetId, operations),
  });
}

export function usePreviewPipeline(datasetId: string) {
  return useMutation<
    PreviewResponse,
    Error,
    { operations: CleaningOperation[]; previewLimit: number }
  >({
    mutationFn: ({ operations, previewLimit }) =>
      previewCleaningPipeline(datasetId, operations, previewLimit),
  });
}

export function useApplyPipeline(datasetId: string) {
  const queryClient = useQueryClient();
  return useMutation<ApplyResponse, Error, CleaningOperation[]>({
    mutationFn: (operations) => applyCleaningPipeline(datasetId, operations),
    onSuccess: (result) => {
      queryClient.invalidateQueries({ queryKey: ["datasets"] });
      queryClient.invalidateQueries({ queryKey: ["cleaning-pipelines", datasetId] });
      queryClient.setQueryData(["dataset", result.dataset.id], result.dataset);
    },
  });
}
