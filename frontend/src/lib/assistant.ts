/** UI helpers and the cleaning-studio hand-off for the AI Assistant. */

export const CLEANING_PREFILL_KEY = "dw.cleaning.prefill";

export interface CleaningPrefillOperation {
  type: string;
  columns?: string[];
  config?: Record<string, unknown>;
}

/**
 * Stash assistant-suggested operations for the Cleaning Studio to preload.
 * Applying is still an explicit user action there (preview + confirmation).
 */
export function stashCleaningPrefill(
  datasetId: string,
  operations: CleaningPrefillOperation[],
): boolean {
  try {
    window.sessionStorage.setItem(
      CLEANING_PREFILL_KEY,
      JSON.stringify({ datasetId, operations, createdAt: Date.now(), source: "assistant" }),
    );
    return true;
  } catch {
    return false;
  }
}

export function conversationTitleFrom(text: string): string {
  const cleaned = text.replace(/\s+/g, " ").trim();
  if (!cleaned) return "New conversation";
  return cleaned.length > 60 ? `${cleaned.slice(0, 57)}…` : cleaned;
}

export function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const seconds = Math.round((Date.now() - date.getTime()) / 1000);
  if (seconds < 60) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  if (days < 7) return `${days} d ago`;
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export const PROVIDER_SHORT_LABELS: Record<string, string> = {
  ollama: "Ollama",
  openai_compatible: "OpenAI-compatible",
  gemini: "Gemini",
};

export function providerLabel(provider: string | null | undefined): string {
  if (!provider) return "No provider";
  return PROVIDER_SHORT_LABELS[provider] ?? provider;
}
