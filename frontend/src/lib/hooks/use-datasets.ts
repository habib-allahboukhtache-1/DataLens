"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { uploadDataset } from "@/lib/api/client";
import { fetchDataset, fetchDatasetPreview, fetchDatasets, fetchHealth } from "@/lib/api/datasets";
import type { DatasetDetail } from "@/lib/api/types";

/** Lightweight liveness probe for the topbar status indicator. */
export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => fetchHealth(signal),
    refetchInterval: 20_000,
    retry: false,
    staleTime: 10_000,
  });
}

export function useDatasets() {
  return useQuery({
    queryKey: ["datasets"],
    queryFn: ({ signal }) => fetchDatasets(signal),
  });
}

export function useDataset(id: string) {
  return useQuery({
    queryKey: ["dataset", id],
    queryFn: ({ signal }) => fetchDataset(id, signal),
    enabled: Boolean(id),
  });
}

export function useDatasetPreview(id: string, offset: number, limit: number) {
  return useQuery({
    queryKey: ["dataset-preview", id, offset, limit],
    queryFn: ({ signal }) => fetchDatasetPreview(id, offset, limit, signal),
    enabled: Boolean(id),
    placeholderData: (previous) => previous,
  });
}

interface UploadVariables {
  file: File;
  onProgress?: (percent: number) => void;
}

export function useUploadDataset() {
  const queryClient = useQueryClient();

  return useMutation<DatasetDetail, Error, UploadVariables>({
    mutationFn: ({ file, onProgress }) => uploadDataset(file, onProgress),
    onSuccess: (dataset) => {
      queryClient.invalidateQueries({ queryKey: ["datasets"] });
      queryClient.setQueryData(["dataset", dataset.id], dataset);
    },
  });
}
