"use client";

import { useQuery } from "@tanstack/react-query";

import {
  fetchCorrelations,
  fetchDistribution,
  fetchProfile,
  fetchQuality,
} from "@/lib/api/profiling";

export function useProfile(datasetId: string) {
  return useQuery({
    queryKey: ["profile", datasetId],
    queryFn: ({ signal }) => fetchProfile(datasetId, signal),
    enabled: Boolean(datasetId),
  });
}

export function useQuality(datasetId: string) {
  return useQuery({
    queryKey: ["quality", datasetId],
    queryFn: ({ signal }) => fetchQuality(datasetId, signal),
    enabled: Boolean(datasetId),
  });
}

export function useDistribution(datasetId: string, column: string | null, bins: number) {
  return useQuery({
    queryKey: ["distribution", datasetId, column, bins],
    queryFn: ({ signal }) => fetchDistribution(datasetId, column as string, bins, 15, signal),
    enabled: Boolean(datasetId && column),
    placeholderData: (previous) => previous,
  });
}

export function useCorrelations(datasetId: string) {
  return useQuery({
    queryKey: ["correlations", datasetId],
    queryFn: ({ signal }) => fetchCorrelations(datasetId, signal),
    enabled: Boolean(datasetId),
  });
}
