"use client";

import { Database, MessageSquarePlus, Settings2, X } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import * as React from "react";

import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import type { ConversationSummary } from "@/lib/api/assistant";
import {
  useAssistantSettings,
  useConversations,
  useDeleteConversation,
  usePatchConversation,
} from "@/lib/hooks/use-assistant";
import { useDatasets } from "@/lib/hooks/use-datasets";

import { ChatPanel } from "./chat-panel";
import { ConversationSidebar } from "./conversation-sidebar";

export function AssistantWorkspace() {
  const searchParams = useSearchParams();
  const [datasetId, setDatasetId] = React.useState(searchParams.get("dataset") ?? "");
  const [conversationId, setConversationId] = React.useState("");

  const datasetsQuery = useDatasets();
  const conversationsQuery = useConversations();
  const settingsQuery = useAssistantSettings();
  const patchConversation = usePatchConversation();
  const deleteConversation = useDeleteConversation();

  const datasets = datasetsQuery.data ?? [];
  const conversations = conversationsQuery.data ?? [];
  const activeDataset = datasets.find((dataset) => dataset.id === datasetId);
  const settings = settingsQuery.data;

  const selectConversation = (conversation: ConversationSummary) => {
    setConversationId(conversation.id);
    setDatasetId(conversation.dataset_id ?? "");
  };

  const changeDataset = (next: string) => {
    setDatasetId(next);
    if (conversationId) {
      patchConversation.mutate({ id: conversationId, payload: { dataset_id: next || null } });
    }
  };

  const removeConversation = (id: string) => {
    deleteConversation.mutate(id, {
      onSuccess: () => {
        if (id === conversationId) setConversationId("");
      },
    });
  };

  return (
    <>
      <PageHeader
        title="AI Assistant"
        description="Ask about your datasets, quality reports, cleaning options and ML results. Answers are grounded in real backend computations through validated tools - the assistant never modifies data."
        actions={
          <Button type="button" variant="outline" onClick={() => setConversationId("")}>
            <MessageSquarePlus aria-hidden />
            New conversation
          </Button>
        }
      />

      {settings && !settings.configured ? (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-lg border border-warning/30 bg-warning/10 px-4 py-3 text-sm">
          <Settings2 className="size-4 shrink-0 text-warning" aria-hidden />
          <p className="min-w-0 flex-1 text-foreground">
            No LLM provider is configured yet. Choose a provider and model to start chatting.
          </p>
          <Button asChild size="sm" variant="outline">
            <Link href="/settings">Configure provider</Link>
          </Button>
        </div>
      ) : null}

      <div className="mb-4 flex flex-wrap items-center gap-2 rounded-lg border border-border bg-surface px-3.5 py-2.5 shadow-card">
        <Database className="size-4 shrink-0 text-primary" aria-hidden />
        {activeDataset ? (
          <>
            <p className="min-w-0 flex-1 truncate text-sm text-foreground">
              Working with:{" "}
              <strong className="font-medium">{activeDataset.original_filename}</strong>
            </p>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => changeDataset("")}
              aria-label="Remove dataset context"
            >
              <X aria-hidden />
              Remove
            </Button>
          </>
        ) : (
          <p className="min-w-0 flex-1 text-sm text-muted-foreground">
            No dataset context - pick one to ask data-specific questions.
          </p>
        )}
        <label htmlFor="assistant-dataset" className="sr-only">
          Dataset context
        </label>
        <select
          id="assistant-dataset"
          value={datasetId}
          onChange={(event) => changeDataset(event.target.value)}
          className="h-8 max-w-[240px] rounded-md border border-border bg-surface px-2 text-xs text-foreground shadow-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <option value="">No dataset</option>
          {datasets.map((dataset) => (
            <option key={dataset.id} value={dataset.id}>
              {dataset.original_filename}
            </option>
          ))}
        </select>
      </div>

      <div className="grid gap-4 lg:grid-cols-[300px_minmax(0,1fr)] lg:items-start">
        <ConversationSidebar
          conversations={conversations}
          selectedId={conversationId}
          onSelect={selectConversation}
          onNew={() => setConversationId("")}
          onRename={(id, title) => patchConversation.mutate({ id, payload: { title } })}
          onDelete={removeConversation}
          loading={conversationsQuery.isPending}
          error={
            conversationsQuery.isError
              ? conversationsQuery.error instanceof Error
                ? conversationsQuery.error.message
                : "Conversations could not be loaded."
              : null
          }
        />

        <ChatPanel
          conversationId={conversationId}
          datasetId={datasetId}
          onConversationCreated={setConversationId}
        />
      </div>
    </>
  );
}
