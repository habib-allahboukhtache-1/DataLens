/**
 * Minimal typed API client for the DataWorkbench backend.
 * Data layer only — no UI concerns live here.
 */

import type { DatasetDetail } from "./types";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

/** Absolute URL for a backend path (used for file downloads outside fetch). */
export function apiUrl(path: string): string {
  return `${API_BASE_URL}${path}`;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

interface ValidationIssue {
  loc?: (string | number)[];
  msg?: string;
}

/** Turn FastAPI's request-validation issue list into a readable sentence. */
function describeValidationIssues(issues: ValidationIssue[]): string {
  const parts = issues
    .map((issue) => {
      const location = (issue.loc ?? []).filter((part) => part !== "body").join(".");
      if (!issue.msg) return location;
      return location ? `${location}: ${issue.msg}` : issue.msg;
    })
    .filter((part) => part.length > 0);
  return parts.join("; ");
}

/** Event consumed by the auth gate to re-check the session after a 401. */
export function notifyUnauthorized(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new Event("dw:unauthorized"));
}

async function parseError(response: Response): Promise<ApiError> {
  if (response.status === 401) notifyUnauthorized();
  let message = `Request failed (${response.status}).`;
  let code = "request_failed";
  try {
    const body = (await response.json()) as {
      detail?: string | ValidationIssue[];
      code?: string;
    };
    if (typeof body.detail === "string" && body.detail.length > 0) {
      message = body.detail;
    } else if (Array.isArray(body.detail)) {
      const described = describeValidationIssues(body.detail);
      if (described) message = described;
    }
    if (typeof body.code === "string" && body.code.length > 0) code = body.code;
  } catch {
    // Non-JSON error body: keep the generic message above.
  }
  return new ApiError(response.status, code, message);
}

export async function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), { signal, credentials: "include" });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError(0, "network_error", "Could not reach the backend API. Is it running?");
  }
  if (!response.ok) throw await parseError(response);
  return (await response.json()) as T;
}

export async function apiPost<T>(
  path: string,
  body: unknown,
  signal?: AbortSignal,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
      credentials: "include",
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError(0, "network_error", "Could not reach the backend API. Is it running?");
  }
  if (!response.ok) throw await parseError(response);
  return (await response.json()) as T;
}

async function apiSend<T>(
  method: "PUT" | "PATCH",
  path: string,
  body: unknown,
  signal?: AbortSignal,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
      credentials: "include",
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError(0, "network_error", "Could not reach the backend API. Is it running?");
  }
  if (!response.ok) throw await parseError(response);
  return (await response.json()) as T;
}

export function apiPut<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return apiSend<T>("PUT", path, body, signal);
}

export function apiPatch<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return apiSend<T>("PATCH", path, body, signal);
}

export async function apiDelete(path: string, signal?: AbortSignal): Promise<void> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      method: "DELETE",
      signal,
      credentials: "include",
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError(0, "network_error", "Could not reach the backend API. Is it running?");
  }
  if (!response.ok) throw await parseError(response);
}

/**
 * Upload a CSV with progress reporting (fetch cannot report upload progress,
 * so this uses XMLHttpRequest). Resolves with the created dataset.
 */
export function uploadDataset(
  file: File,
  onProgress?: (percent: number) => void,
): Promise<DatasetDetail> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const form = new FormData();
    form.append("file", file);

    xhr.open("POST", `${API_BASE_URL}/api/v1/datasets/upload`);
    xhr.withCredentials = true;
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        onProgress?.(Math.round((event.loaded / event.total) * 100));
      }
    };
    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        body = null;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(body as DatasetDetail);
        return;
      }
      const parsed = (body ?? {}) as { detail?: string; code?: string };
      reject(
        new ApiError(
          xhr.status,
          parsed.code ?? "upload_failed",
          parsed.detail ?? `Upload failed (${xhr.status}).`,
        ),
      );
    };
    xhr.onerror = () =>
      reject(new ApiError(0, "network_error", "Could not reach the backend API. Is it running?"));
    xhr.onabort = () => reject(new ApiError(0, "aborted", "Upload cancelled."));
    xhr.send(form);
  });
}
