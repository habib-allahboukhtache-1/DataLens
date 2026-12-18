"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  createConversation,
  deleteConversation,
  fetchAssistantSettings,
  fetchConversation,
  fetchConversations,
  fetchProviders,
  testProvider,
  updateAssistantSettings,
  updateConversation,
  type AssistantSettingsUpdate,
  type ConversationCreate,
  type ConversationUpdate,
  type ProviderTestRequest,
} from "@/lib/api/assistant";

export function useAssistantProviders() {
  return useQuery({
    queryKey: ["assistant", "providers"],
    queryFn: ({ signal }) => fetchProviders(signal),
    staleTime: 5 * 60_000,
  });
}

export function useAssistantSettings() {
  return useQuery({
    queryKey: ["assistant", "settings"],
    queryFn: ({ signal }) => fetchAssistantSettings(signal),
  });
}

export function useUpdateAssistantSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: AssistantSettingsUpdate) => updateAssistantSettings(payload),
    onSuccess: (settings) => {
      queryClient.setQueryData(["assistant", "settings"], settings);
    },
  });
}

export function useTestProvider() {
  return useMutation({
    mutationFn: (payload: ProviderTestRequest) => testProvider(payload),
  });
}

export function useConversations(datasetId?: string) {
  return useQuery({
    queryKey: ["assistant", "conversations", datasetId ?? "all"],
    queryFn: ({ signal }) => fetchConversations(datasetId, signal),
  });
}

export function useConversation(id: string) {
  return useQuery({
    queryKey: ["assistant", "conversation", id],
    queryFn: ({ signal }) => fetchConversation(id, 200, signal),
    enabled: Boolean(id),
  });
}

export function useCreateConversation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ConversationCreate) => createConversation(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["assistant", "conversations"] });
    },
  });
}

export function usePatchConversation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: ConversationUpdate }) =>
      updateConversation(id, payload),
    onSuccess: (_conversation, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ["assistant", "conversation", variables.id],
      });
      void queryClient.invalidateQueries({ queryKey: ["assistant", "conversations"] });
    },
  });
}

export function useDeleteConversation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteConversation(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["assistant", "conversations"] });
    },
  });
}
