"use client";

import { Check, MessageSquare, Pencil, Plus, Trash2, X } from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import type { ConversationSummary } from "@/lib/api/assistant";
import { formatRelativeTime } from "@/lib/assistant";
import { cn } from "@/lib/utils";

export function ConversationSidebar({
  conversations,
  selectedId,
  onSelect,
  onNew,
  onRename,
  onDelete,
  loading,
  error,
}: {
  conversations: ConversationSummary[];
  selectedId: string;
  onSelect: (conversation: ConversationSummary) => void;
  onNew: () => void;
  onRename: (id: string, title: string) => void;
  onDelete: (id: string) => void;
  loading: boolean;
  error: string | null;
}) {
  const [editingId, setEditingId] = React.useState<string | null>(null);
  const [editValue, setEditValue] = React.useState("");
  const [confirmingId, setConfirmingId] = React.useState<string | null>(null);

  const startRename = (conversation: ConversationSummary) => {
    setEditingId(conversation.id);
    setEditValue(conversation.title);
  };

  const commitRename = () => {
    if (!editingId) return;
    const title = editValue.trim();
    if (title) onRename(editingId, title);
    setEditingId(null);
  };

  return (
    <aside
      aria-label="Conversations"
      className="flex min-h-0 flex-col rounded-lg border border-border bg-surface shadow-card"
    >
      <div className="flex items-center justify-between gap-2 border-b border-border px-3 py-2.5">
        <h2 className="text-sm font-semibold tracking-tight">Conversations</h2>
        <Button type="button" variant="outline" size="sm" onClick={onNew}>
          <Plus aria-hidden />
          New
        </Button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto p-2">
        {loading ? (
          <div className="space-y-2 p-1" aria-label="Loading conversations">
            <Skeleton className="h-14 w-full" />
            <Skeleton className="h-14 w-full" />
            <Skeleton className="h-14 w-full" />
          </div>
        ) : error ? (
          <p role="alert" className="px-2 py-3 text-xs text-error">
            {error}
          </p>
        ) : conversations.length === 0 ? (
          <div className="px-2 py-6 text-center">
            <MessageSquare className="mx-auto size-5 text-muted-foreground" aria-hidden />
            <p className="mt-2 text-xs text-muted-foreground">
              No conversations yet. Ask a question to start one.
            </p>
          </div>
        ) : (
          <ul className="space-y-1">
            {conversations.map((conversation) => {
              const selected = conversation.id === selectedId;
              const editing = conversation.id === editingId;
              const confirming = conversation.id === confirmingId;
              return (
                <li key={conversation.id}>
                  <div
                    className={cn(
                      "group rounded-md border px-2 py-1.5 transition-colors",
                      selected
                        ? "border-primary/30 bg-accent-soft"
                        : "border-transparent hover:bg-muted/50",
                    )}
                  >
                    {editing ? (
                      <div className="flex items-center gap-1">
                        <Input
                          value={editValue}
                          onChange={(event) => setEditValue(event.target.value)}
                          onKeyDown={(event) => {
                            if (event.key === "Enter") commitRename();
                            if (event.key === "Escape") setEditingId(null);
                          }}
                          aria-label="Conversation title"
                          className="h-7 flex-1 text-xs"
                          autoFocus
                        />
                        <button
                          type="button"
                          onClick={commitRename}
                          className="rounded-sm p-1 text-success hover:bg-success/10"
                          aria-label="Save title"
                        >
                          <Check className="size-3.5" aria-hidden />
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingId(null)}
                          className="rounded-sm p-1 text-muted-foreground hover:bg-muted"
                          aria-label="Cancel rename"
                        >
                          <X className="size-3.5" aria-hidden />
                        </button>
                      </div>
                    ) : (
                      <>
                        <button
                          type="button"
                          onClick={() => onSelect(conversation)}
                          aria-current={selected ? "true" : undefined}
                          className="block w-full text-left"
                        >
                          <span className="block truncate text-xs font-medium text-foreground">
                            {conversation.title}
                          </span>
                          <span className="mt-0.5 flex items-center gap-1.5 text-[10px] text-muted-foreground">
                            {formatRelativeTime(conversation.updated_at)}
                            {conversation.message_count > 0 ? (
                              <span>· {conversation.message_count} messages</span>
                            ) : null}
                            {conversation.dataset_id ? <span>· dataset context</span> : null}
                          </span>
                        </button>
                        <div className="mt-1 hidden items-center gap-1 group-hover:flex">
                          <button
                            type="button"
                            onClick={() => startRename(conversation)}
                            className="rounded-sm p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
                            aria-label={`Rename ${conversation.title}`}
                          >
                            <Pencil className="size-3" aria-hidden />
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmingId(conversation.id)}
                            className="rounded-sm p-1 text-muted-foreground hover:bg-error/10 hover:text-error"
                            aria-label={`Delete ${conversation.title}`}
                          >
                            <Trash2 className="size-3" aria-hidden />
                          </button>
                        </div>
                        {confirming ? (
                          <div className="mt-1 rounded-sm bg-error/5 px-2 py-1.5">
                            <p className="text-[10px] text-foreground">
                              Delete this conversation and its messages?
                            </p>
                            <div className="mt-1 flex gap-1">
                              <button
                                type="button"
                                onClick={() => {
                                  onDelete(conversation.id);
                                  setConfirmingId(null);
                                }}
                                className="rounded-sm bg-error px-1.5 py-0.5 text-[10px] font-medium text-white"
                              >
                                Delete
                              </button>
                              <button
                                type="button"
                                onClick={() => setConfirmingId(null)}
                                className="rounded-sm px-1.5 py-0.5 text-[10px] text-muted-foreground hover:bg-muted"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : null}
                      </>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </aside>
  );
}
