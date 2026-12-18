"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowUp,
  Bot,
  Cpu,
  Loader2,
  MessageSquarePlus,
  Square,
  User,
} from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui/button";
import {
  streamAssistantMessage,
  type AssistantMessage,
} from "@/lib/api/assistant";
import { providerLabel } from "@/lib/assistant";
import { useAssistantSettings, useCreateConversation, useConversation } from "@/lib/hooks/use-assistant";
import { cn } from "@/lib/utils";

import { CleaningRecommendationCard } from "./cleaning-recommendation-card";
import { Markdown, type CleaningRecommendationPayload } from "./markdown";
import { ToolActivity, type ToolActivityEntry } from "./tool-activity";

const SUGGESTIONS = [
  "Explain this dataset and its main quality issues.",
  "Which columns have the most missing values?",
  "Are there strong correlations between numeric columns?",
  "What are the biggest data quality problems?",
  "Recommend cleaning operations for the worst columns.",
  "Interpret my latest ML experiment results.",
];

function MessageShell({
  role,
  children,
  meta,
}: {
  role: "user" | "assistant" | "error";
  children: React.ReactNode;
  meta?: React.ReactNode;
}) {
  const isUser = role === "user";
  return (
    <div className={cn("flex gap-2.5", isUser && "flex-row-reverse")}>
      <span
        className={cn(
          "mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-md",
          isUser
            ? "bg-primary text-primary-foreground"
            : role === "error"
              ? "bg-error/10 text-error"
              : "bg-accent-soft text-primary",
        )}
        aria-hidden
      >
        {isUser ? (
          <User className="size-3.5" />
        ) : role === "error" ? (
          <AlertCircle className="size-3.5" />
        ) : (
          <Bot className="size-3.5" />
        )}
      </span>
      <div
        className={cn(
          "min-w-0 max-w-[calc(100%-2.5rem)] rounded-lg border px-3.5 py-2.5 text-sm",
          isUser
            ? "border-primary/20 bg-accent-soft text-foreground"
            : role === "error"
              ? "border-error/30 bg-error/5 text-error"
              : "border-border bg-surface text-foreground",
        )}
      >
        {children}
        {meta ? <div className="mt-1.5 text-[10px] text-muted-foreground">{meta}</div> : null}
      </div>
    </div>
  );
}

export function ChatPanel({
  conversationId,
  datasetId,
  onConversationCreated,
}: {
  conversationId: string;
  datasetId: string;
  onConversationCreated: (id: string) => void;
}) {
  const queryClient = useQueryClient();
  const settingsQuery = useAssistantSettings();
  const conversationQuery = useConversation(conversationId);
  const createConversation = useCreateConversation();

  const [draft, setDraft] = React.useState("");
  const [assistantDraft, setAssistantDraft] = React.useState("");
  const [liveTools, setLiveTools] = React.useState<ToolActivityEntry[]>([]);
  const [sending, setSending] = React.useState(false);
  const [streamError, setStreamError] = React.useState<string | null>(null);
  const abortRef = React.useRef<AbortController | null>(null);
  const scrollRef = React.useRef<HTMLDivElement>(null);
  const inputRef = React.useRef<HTMLTextAreaElement>(null);

  const settings = settingsQuery.data;
  const messages = React.useMemo(
    () => conversationQuery.data?.messages ?? [],
    [conversationQuery.data],
  );
  const storedIds = React.useMemo(() => new Set(messages.map((m) => m.id)), [messages]);
  const visibleTools = liveTools.filter((tool) => !storedIds.has(tool.id));

  React.useEffect(() => {
    const element = scrollRef.current;
    if (element) element.scrollTop = element.scrollHeight;
  }, [messages.length, assistantDraft, visibleTools.length]);

  const stop = () => abortRef.current?.abort();

  const send = async (rawContent?: string) => {
    const content = (rawContent ?? draft).trim();
    if (!content || sending) return;
    setSending(true);
    setStreamError(null);
    setAssistantDraft("");
    setLiveTools([]);
    let targetId = conversationId;
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      if (!targetId) {
        const created = await createConversation.mutateAsync({
          dataset_id: datasetId || null,
          title: content.length > 60 ? `${content.slice(0, 57)}…` : content,
        });
        targetId = created.id;
        onConversationCreated(targetId);
      }
      setDraft("");
      await streamAssistantMessage(
        targetId,
        content,
        {
          onToken: (text) => setAssistantDraft((previous) => previous + text),
          onReset: () => setAssistantDraft(""),
          onToolStart: (data) =>
            setLiveTools((previous) => [
              ...previous,
              {
                id: `running-${previous.length}-${data.tool}`,
                toolName: data.tool,
                label: data.label ?? data.tool,
                status: "running",
              },
            ]),
          onToolResult: (data) =>
            setLiveTools((previous) => {
              const next = [...previous];
              for (let index = next.length - 1; index >= 0; index -= 1) {
                if (next[index].toolName === data.tool && next[index].status === "running") {
                  next[index] = {
                    ...next[index],
                    id: data.message_id,
                    status: data.ok ? "ok" : "error",
                    error: data.error?.message ?? null,
                    durationMs: data.duration_ms,
                  };
                  break;
                }
              }
              return next;
            }),
          onDone: () => {
            setAssistantDraft("");
            setLiveTools([]);
          },
          onError: (data) => setStreamError(`${data.message} (${data.code})`),
        },
        controller.signal,
      );
    } catch (error) {
      const aborted = error instanceof DOMException && error.name === "AbortError";
      if (!aborted) {
        setStreamError(
          error instanceof Error ? error.message : "The assistant request failed.",
        );
      }
    } finally {
      setSending(false);
      abortRef.current = null;
      if (targetId) {
        void queryClient.invalidateQueries({ queryKey: ["assistant", "conversation", targetId] });
        void queryClient.invalidateQueries({ queryKey: ["assistant", "conversations"] });
      }
      inputRef.current?.focus();
    }
  };

  const onKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void send();
    }
  };

  const storedTool = (message: AssistantMessage) => {
    const result = message.tool_result ?? {};
    const error = (result as { error?: { message?: string } }).error;
    return (
      <ToolActivity
        entry={{
          id: message.id,
          toolName: message.tool_name ?? "tool",
          label: message.tool_name ?? "Tool",
          status: error ? "error" : "ok",
          error: error?.message ?? null,
        }}
      />
    );
  };

  return (
    <div className="flex min-h-[560px] flex-col overflow-hidden rounded-lg border border-border bg-surface shadow-card">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <Bot className="size-4 text-primary" aria-hidden />
          <h2 className="truncate text-sm font-semibold tracking-tight">
            {conversationQuery.data?.title ?? "New conversation"}
          </h2>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
          {settings ? (
            <span className="inline-flex items-center gap-1 rounded-full border border-border bg-muted/40 px-2 py-0.5">
              <Cpu className="size-3" aria-hidden />
              {providerLabel(settings.provider)}
              {settings.model ? <span className="font-mono">· {settings.model}</span> : null}
            </span>
          ) : null}
        </div>
      </div>

      <div
        ref={scrollRef}
        className="flex-1 space-y-4 overflow-y-auto px-4 py-4"
        aria-live="polite"
        aria-label="Conversation messages"
      >
        {conversationId && conversationQuery.isPending ? (
          <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" aria-hidden />
            Loading conversation…
          </div>
        ) : messages.length === 0 && !assistantDraft && visibleTools.length === 0 ? (
          <div className="py-6">
            <p className="text-sm font-medium text-foreground">Ask about your data</p>
            <p className="mt-1 max-w-lg text-xs leading-relaxed text-muted-foreground">
              The assistant reads real metadata, profiling results, cleaning previews and ML
              results through validated tools. Try one of these:
            </p>
            <ul className="mt-3 flex flex-wrap gap-2">
              {SUGGESTIONS.map((suggestion) => (
                <li key={suggestion}>
                  <button
                    type="button"
                    onClick={() => {
                      setDraft(suggestion);
                      inputRef.current?.focus();
                    }}
                    className="rounded-full border border-border bg-surface px-3 py-1.5 text-left text-xs text-foreground transition-colors hover:border-primary/40 hover:bg-accent-soft"
                  >
                    {suggestion}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {messages.map((message) => {
          if (message.role === "user") {
            return (
              <MessageShell key={message.id} role="user">
                <p className="whitespace-pre-wrap break-words">{message.content}</p>
              </MessageShell>
            );
          }
          if (message.role === "assistant") {
            return (
              <MessageShell
                key={message.id}
                role="assistant"
                meta={
                  message.provider
                    ? `${providerLabel(message.provider)}${message.model ? ` · ${message.model}` : ""}`
                    : undefined
                }
              >
                <Markdown
                  text={message.content}
                  renderRecommendation={(payload) => (
                    <CleaningRecommendationCard
                      payload={payload}
                      datasetId={conversationQuery.data?.dataset_id ?? datasetId}
                    />
                  )}
                />
              </MessageShell>
            );
          }
          if (message.role === "error") {
            return (
              <MessageShell key={message.id} role="error">
                <p className="break-words">{message.content}</p>
              </MessageShell>
            );
          }
          return <div key={message.id}>{storedTool(message)}</div>;
        })}

        {visibleTools.map((tool) => (
          <ToolActivity key={tool.id} entry={tool} />
        ))}

        {assistantDraft ? (
          <MessageShell role="assistant">
            <Markdown
              text={assistantDraft}
              renderRecommendation={(payload: CleaningRecommendationPayload) => (
                <CleaningRecommendationCard
                  payload={payload}
                  datasetId={conversationQuery.data?.dataset_id ?? datasetId}
                />
              )}
            />
          </MessageShell>
        ) : sending ? (
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <Loader2 className="size-3.5 animate-spin text-primary" aria-hidden />
            Thinking…
          </div>
        ) : null}
      </div>

      {streamError ? (
        <div
          role="alert"
          className="mx-4 mb-2 flex items-start gap-2 rounded-md border border-error/30 bg-error/5 px-3 py-2 text-xs text-error"
        >
          <AlertCircle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          <span className="break-words">{streamError}</span>
        </div>
      ) : null}

      <div className="border-t border-border bg-muted/20 px-3 py-2.5">
        <div className="flex items-end gap-2">
          <textarea
            ref={inputRef}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
            rows={2}
            maxLength={20000}
            placeholder={
              datasetId
                ? "Ask about this dataset, its quality, cleaning or ML results…"
                : "Ask a general question, or pick a dataset for data questions…"
            }
            aria-label="Message"
            className="min-h-[44px] flex-1 resize-none rounded-md border border-border bg-surface px-3 py-2 text-sm text-foreground shadow-card placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          />
          {sending ? (
            <Button type="button" variant="outline" size="sm" onClick={stop} aria-label="Stop generating">
              <Square aria-hidden />
              Stop
            </Button>
          ) : (
            <Button
              type="button"
              size="sm"
              onClick={() => void send()}
              disabled={!draft.trim()}
              aria-label="Send message"
            >
              <ArrowUp aria-hidden />
              Send
            </Button>
          )}
        </div>
        <div className="mt-1 flex flex-wrap items-center justify-between gap-1 text-[10px] text-muted-foreground">
          <span>
            Enter sends · Shift+Enter adds a line · {draft.length.toLocaleString("en-US")} / 20,000
          </span>
          <span>
            Answers are grounded in tool results; the assistant can preview but never applies
            changes.
          </span>
        </div>
      </div>

      {messages.length === 0 && !conversationId ? (
        <p className="sr-only">
          <MessageSquarePlus aria-hidden /> Start typing to create a conversation.
        </p>
      ) : null}
    </div>
  );
}
