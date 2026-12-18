"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  fetchBenchmark,
  fetchBenchmarks,
  fetchBenchmarkSuites,
  fetchComputeCapabilities,
  fetchComputeSettings,
  runBenchmark,
  updateComputeSettings,
  type BenchmarkRunRequest,
  type ComputeSettingsUpdate,
} from "@/lib/api/compute";

export function useComputeCapabilities(refresh = false) {
  return useQuery({
    queryKey: ["compute", "capabilities", refresh],
    queryFn: ({ signal }) => fetchComputeCapabilities(refresh, signal),
    staleTime: refresh ? 0 : 60_000,
  });
}

export function useComputeSettings() {
  return useQuery({
    queryKey: ["compute", "settings"],
    queryFn: ({ signal }) => fetchComputeSettings(signal),
  });
}

export function useUpdateComputeSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ComputeSettingsUpdate) => updateComputeSettings(payload),
    onSuccess: (settings) => {
      queryClient.setQueryData(["compute", "settings"], settings);
      queryClient.invalidateQueries({ queryKey: ["compute", "capabilities"] });
      queryClient.invalidateQueries({ queryKey: ["ml"] });
    },
  });
}

export function useBenchmarkSuites() {
  return useQuery({
    queryKey: ["compute", "benchmark-suites"],
    queryFn: ({ signal }) => fetchBenchmarkSuites(signal),
    staleTime: Infinity,
  });
}

export function useBenchmarks() {
  return useQuery({
    queryKey: ["compute", "benchmarks"],
    queryFn: ({ signal }) => fetchBenchmarks(signal),
  });
}

export function useBenchmark(id: string) {
  return useQuery({
    queryKey: ["compute", "benchmark", id],
    queryFn: ({ signal }) => fetchBenchmark(id, signal),
    enabled: Boolean(id),
  });
}

export function useRunBenchmark() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: BenchmarkRunRequest) => runBenchmark(payload),
    onSuccess: (detail) => {
      queryClient.setQueryData(["compute", "benchmark", detail.id], detail);
      queryClient.invalidateQueries({ queryKey: ["compute", "benchmarks"] });
    },
  });
}
