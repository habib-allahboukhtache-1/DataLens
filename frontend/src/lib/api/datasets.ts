import { apiGet, apiUrl } from "./client";
import type { DatasetDetail, DatasetListItem, DatasetPreview, Health } from "./types";

/** Direct download URL for the stored CSV (original or generated dataset). */
export function datasetDownloadUrl(id: string): string {
  return apiUrl(`/api/v1/datasets/${encodeURIComponent(id)}/download`);
}

export function fetchHealth(signal?: AbortSignal): Promise<Health> {
  return apiGet<Health>("/api/v1/health", signal);
}

export function fetchDatasets(signal?: AbortSignal): Promise<DatasetListItem[]> {
  return apiGet<DatasetListItem[]>("/api/v1/datasets", signal);
}

export function fetchDataset(id: string, signal?: AbortSignal): Promise<DatasetDetail> {
  return apiGet<DatasetDetail>(`/api/v1/datasets/${encodeURIComponent(id)}`, signal);
}

export function fetchDatasetPreview(
  id: string,
  offset: number,
  limit: number,
  signal?: AbortSignal,
): Promise<DatasetPreview> {
  const params = new URLSearchParams({ offset: String(offset), limit: String(limit) });
  return apiGet<DatasetPreview>(
    `/api/v1/datasets/${encodeURIComponent(id)}/preview?${params.toString()}`,
    signal,
  );
}
