import {
  apiDelete,
  apiGet,
  apiPatch,
  apiPost,
  apiPut,
  apiUrl,
  ApiError,
  notifyUnauthorized,
} from "./client";

/** Types and data access for the AI Data Assistant (see backend/app/schemas/assistant.py). */

export type AssistantProviderName = "openai_compatible" | "ollama" | "gemini";

export interface ProviderInfo {
  name: AssistantProviderName;
  label: string;
  description: string;
  requires_api_key: boolean;
  supports_streaming: boolean;
  default_base_url: string | null;
  default_model: string | null;
}

export interface AssistantSettings {
  provider: AssistantProviderName;
  model: string;
  base_url: string | null;
  temperature: number;
  max_tokens: number;
  api_key_configured: boolean;
  api_key_source: string | null;
  configured: boolean;
  updated_at: string | null;
}

export interface AssistantSettingsUpdate {
  provider?: AssistantProviderName;
  model?: string;
  base_url?: string | null;
  temperature?: number;
  max_tokens?: number;
  /** Write-only. Empty string clears the stored key. */
  api_key?: string;
}

export interface ProviderTestRequest {
  provider: AssistantProviderName;
  model: string;
  base_url?: string | null;
  api_key?: string;
  temperature?: number;
  max_tokens?: number;
}

export interface ProviderTestResult {
  ok: boolean;
  provider: string;
  model: string;
  latency_ms: number | null;
  reply: string | null;
  error_code: string | null;
  error_message: string | null;
}

export interface ConversationSummary {
  id: string;
  title: string;
  dataset_id: string | null;
  created_at: string | null;
  updated_at: string | null;
  message_count: number;
}

export interface AssistantMessage {
  id: string;
  role: "user" | "assistant" | "tool" | "error";
  content: string;
  tool_name: string | null;
  tool_arguments: Record<string, unknown> | null;
  tool_result: Record<string, unknown> | null;
  provider: string | null;
  model: string | null;
  position: number;
  created_at: string | null;
}

export interface ConversationDetail extends ConversationSummary {
  messages: AssistantMessage[];
  total_messages: number;
}

export interface AssistantReply {
  message: AssistantMessage;
  tool_messages: AssistantMessage[];
  provider: string;
  model: string | null;
  steps: number;
}

export interface ConversationCreate {
  title?: string;
  dataset_id?: string | null;
}

export interface ConversationUpdate {
  title?: string;
  dataset_id?: string | null;
}

// -------------------------------------------------------------------- REST
export function fetchProviders(signal?: AbortSignal): Promise<ProviderInfo[]> {
  return apiGet<ProviderInfo[]>("/api/v1/assistant/providers", signal);
}

export function fetchAssistantSettings(signal?: AbortSignal): Promise<AssistantSettings> {
  return apiGet<AssistantSettings>("/api/v1/assistant/settings", signal);
}

export function updateAssistantSettings(
  payload: AssistantSettingsUpdate,
  signal?: AbortSignal,
): Promise<AssistantSettings> {
  return apiPut<AssistantSettings>("/api/v1/assistant/settings", payload, signal);
}

export function testProvider(
  payload: ProviderTestRequest,
  signal?: AbortSignal,
): Promise<ProviderTestResult> {
  return apiPost<ProviderTestResult>("/api/v1/assistant/providers/test", payload, signal);
}

export function fetchConversations(
  datasetId?: string,
  signal?: AbortSignal,
): Promise<ConversationSummary[]> {
  const query = datasetId ? `?dataset_id=${encodeURIComponent(datasetId)}` : "";
  return apiGet<ConversationSummary[]>(`/api/v1/assistant/conversations${query}`, signal);
}

export function createConversation(
  payload: ConversationCreate,
  signal?: AbortSignal,
): Promise<ConversationSummary> {
  return apiPost<ConversationSummary>("/api/v1/assistant/conversations", payload, signal);
}

export function fetchConversation(
  id: string,
  messageLimit = 200,
  signal?: AbortSignal,
): Promise<ConversationDetail> {
  return apiGet<ConversationDetail>(
    `/api/v1/assistant/conversations/${encodeURIComponent(id)}?message_limit=${messageLimit}`,
    signal,
  );
}

export function updateConversation(
  id: string,
  payload: ConversationUpdate,
  signal?: AbortSignal,
): Promise<ConversationSummary> {
  return apiPatch<ConversationSummary>(
    `/api/v1/assistant/conversations/${encodeURIComponent(id)}`,
    payload,
    signal,
  );
}

export function deleteConversation(id: string, signal?: AbortSignal): Promise<void> {
  return apiDelete(`/api/v1/assistant/conversations/${encodeURIComponent(id)}`, signal);
}

export function sendAssistantMessage(
  conversationId: string,
  content: string,
  signal?: AbortSignal,
): Promise<AssistantReply> {
  return apiPost<AssistantReply>(
    `/api/v1/assistant/conversations/${encodeURIComponent(conversationId)}/messages`,
    { content },
    signal,
  );
}

// --------------------------------------------------------------- streaming
export interface AssistantStreamHandlers {
  onMeta?: (data: { conversation_id: string; provider: string; model: string | null }) => void;
  onToken?: (text: string) => void;
  /** Retract streamed text: it was a tool call, not an answer. */
  onReset?: () => void;
  onToolStart?: (data: { tool: string; label: string | null }) => void;
  onToolResult?: (data: {
    tool: string;
    ok: boolean;
    error: Record<string, string> | null;
    message_id: string;
    duration_ms: number;
  }) => void;
  onDone?: (data: {
    message: AssistantMessage;
    provider: string;
    model: string | null;
    steps: number;
    error: string | null;
  }) => void;
  onError?: (data: { code: string; message: string }) => void;
}

async function readError(response: Response): Promise<ApiError> {
  if (response.status === 401) notifyUnauthorized();
  let message = `Request failed (${response.status}).`;
  let code = "request_failed";
  try {
    const body = (await response.json()) as { detail?: string; code?: string };
    if (typeof body.detail === "string" && body.detail) message = body.detail;
    if (typeof body.code === "string" && body.code) code = body.code;
  } catch {
    // keep the generic message
  }
  return new ApiError(response.status, code, message);
}

/**
 * Streams an assistant reply over SSE and dispatches typed events.
 * Resolves when the stream ends; aborts cleanly through the signal.
 */
export async function streamAssistantMessage(
  conversationId: string,
  content: string,
  handlers: AssistantStreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(
      apiUrl(`/api/v1/assistant/conversations/${encodeURIComponent(conversationId)}/messages/stream`),
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content }),
        signal,
        credentials: "include",
      },
    );
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, "network_error", "Could not reach the backend API. Is it running?");
  }
  if (!response.ok) throw await readError(response);
  if (!response.body) {
    throw new ApiError(0, "stream_unsupported", "This browser cannot stream the response.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      let boundary = buffer.indexOf("\n\n");
      while (boundary >= 0) {
        const rawFrame = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        boundary = buffer.indexOf("\n\n");
        let event = "message";
        const dataLines: string[] = [];
        for (const line of rawFrame.split("\n")) {
          if (line.startsWith("event:")) event = line.slice(6).trim();
          else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
        }
        if (dataLines.length === 0) continue;
        let data: Record<string, unknown> = {};
        try {
          data = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
        } catch {
          continue;
        }
        if (event === "meta") {
          handlers.onMeta?.(data as never);
        } else if (event === "token") {
          handlers.onToken?.(String(data.text ?? ""));
        } else if (event === "reset") {
          handlers.onReset?.();
        } else if (event === "tool_start") {
          handlers.onToolStart?.(data as never);
        } else if (event === "tool_result") {
          handlers.onToolResult?.(data as never);
        } else if (event === "done") {
          handlers.onDone?.(data as never);
        } else if (event === "error") {
          handlers.onError?.(data as never);
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}
