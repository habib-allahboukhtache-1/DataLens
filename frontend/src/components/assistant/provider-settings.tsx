"use client";

import {
  AlertCircle,
  Bot,
  CheckCircle2,
  KeyRound,
  Loader2,
  PlugZap,
  ShieldCheck,
} from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import type { AssistantProviderName, ProviderTestResult } from "@/lib/api/assistant";
import {
  useAssistantProviders,
  useAssistantSettings,
  useTestProvider,
  useUpdateAssistantSettings,
} from "@/lib/hooks/use-assistant";
import { providerLabel } from "@/lib/assistant";
import { cn } from "@/lib/utils";

const SELECT_CLASS =
  "h-9 w-full rounded-md border border-border bg-surface px-3 text-sm text-foreground shadow-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";

export function AssistantProviderSettings() {
  const providersQuery = useAssistantProviders();
  const settingsQuery = useAssistantSettings();
  const updateMutation = useUpdateAssistantSettings();
  const testMutation = useTestProvider();

  const [draftProvider, setDraftProvider] = React.useState<AssistantProviderName | null>(null);
  const [draftModel, setDraftModel] = React.useState<string | null>(null);
  const [draftBaseUrl, setDraftBaseUrl] = React.useState<string | null>(null);
  const [apiKey, setApiKey] = React.useState("");
  const [saved, setSaved] = React.useState(false);
  const [saveError, setSaveError] = React.useState<string | null>(null);
  const [testResult, setTestResult] = React.useState<ProviderTestResult | null>(null);

  const settings = settingsQuery.data;
  const providers = providersQuery.data ?? [];
  const provider = draftProvider ?? settings?.provider ?? "ollama";
  const providerInfo = providers.find((item) => item.name === provider);
  const model = draftModel ?? settings?.model ?? "";
  const baseUrl = draftBaseUrl ?? settings?.base_url ?? "";

  const save = async () => {
    setSaved(false);
    setSaveError(null);
    try {
      await updateMutation.mutateAsync({
        provider,
        model,
        base_url: baseUrl.trim() || null,
        ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
      });
      setApiKey("");
      setDraftModel(null);
      setDraftBaseUrl(null);
      setSaved(true);
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : "The settings could not be saved.");
    }
  };

  const runTest = async () => {
    setTestResult(null);
    const result = await testMutation.mutateAsync({
      provider,
      model: model.trim() || providerInfo?.default_model || "",
      base_url: baseUrl.trim() || null,
      ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
    });
    setTestResult(result);
  };

  const clearKey = async () => {
    await updateMutation.mutateAsync({ api_key: "" });
    setApiKey("");
  };

  return (
    <section
      aria-labelledby="assistant-provider-heading"
      className="rounded-lg border border-border bg-surface p-4 shadow-card"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2
            id="assistant-provider-heading"
            className="flex items-center gap-2 text-base font-semibold tracking-tight"
          >
            <Bot className="size-4 text-primary" aria-hidden />
            AI Assistant provider
          </h2>
          <p className="mt-0.5 max-w-2xl text-xs leading-relaxed text-muted-foreground">
            The assistant talks to any OpenAI-compatible endpoint, a local Ollama
            server or Google Gemini. API keys are stored server-side and never
            returned to the browser.
          </p>
        </div>
        {settings ? (
          <span
            className={cn(
              "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium",
              settings.configured
                ? "border-success/20 bg-success/10 text-success"
                : "border-border bg-muted text-muted-foreground",
            )}
          >
            {settings.configured ? "Configured" : "Not configured"}
          </span>
        ) : null}
      </div>

      {settingsQuery.isPending ? (
        <Skeleton className="mt-4 h-48 w-full" />
      ) : (
        <>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor="assistant-provider" className="block text-sm font-medium">
                Provider
              </label>
              <select
                id="assistant-provider"
                value={provider}
                onChange={(event) => {
                  const next = event.target.value as AssistantProviderName;
                  setDraftProvider(next);
                  setSaved(false);
                  setTestResult(null);
                  const info = providers.find((item) => item.name === next);
                  if (info?.default_model && !model) setDraftModel(info.default_model);
                }}
                className={SELECT_CLASS}
              >
                {providers.map((item) => (
                  <option key={item.name} value={item.name}>
                    {item.label}
                  </option>
                ))}
              </select>
              <p className="text-xs text-muted-foreground">{providerInfo?.description}</p>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="assistant-model" className="block text-sm font-medium">
                Model
              </label>
              <Input
                id="assistant-model"
                value={model}
                placeholder={providerInfo?.default_model || "Model id from the provider"}
                onChange={(event) => {
                  setDraftModel(event.target.value);
                  setSaved(false);
                }}
              />
              <p className="text-xs text-muted-foreground">
                Exact model identifier understood by the provider.
              </p>
            </div>

            <div className="space-y-1.5 sm:col-span-2">
              <label htmlFor="assistant-base-url" className="block text-sm font-medium">
                Base URL <span className="font-normal text-muted-foreground">(optional)</span>
              </label>
              <Input
                id="assistant-base-url"
                value={baseUrl}
                placeholder={providerInfo?.default_base_url ?? "Provider default"}
                onChange={(event) => {
                  setDraftBaseUrl(event.target.value);
                  setSaved(false);
                }}
              />
              <p className="text-xs text-muted-foreground">
                Leave empty to use the provider default. For local models this is usually
                http://127.0.0.1:11434.
              </p>
            </div>

            <div className="space-y-1.5 sm:col-span-2">
              <label htmlFor="assistant-api-key" className="block text-sm font-medium">
                API key{" "}
                <span className="font-normal text-muted-foreground">
                  {provider === "ollama" ? "(not needed for Ollama)" : "(write-only)"}
                </span>
              </label>
              <div className="flex flex-wrap items-center gap-2">
                <Input
                  id="assistant-api-key"
                  type="password"
                  autoComplete="off"
                  value={apiKey}
                  placeholder={
                    settings?.api_key_configured
                      ? "A key is stored - enter a new one to replace it"
                      : "Paste an API key"
                  }
                  onChange={(event) => {
                    setApiKey(event.target.value);
                    setSaved(false);
                  }}
                  className="min-w-[220px] flex-1"
                />
                {settings?.api_key_configured ? (
                  <Button type="button" variant="outline" size="sm" onClick={() => void clearKey()}>
                    Clear stored key
                  </Button>
                ) : null}
              </div>
              <p className="flex items-center gap-1 text-xs text-muted-foreground">
                <KeyRound className="size-3" aria-hidden />
                {settings?.api_key_configured
                  ? `Key configured (source: ${settings.api_key_source ?? "server"}) · it is never sent back to the browser.`
                  : "No key stored. Keys are kept in a server-side, git-ignored secrets file."}
              </p>
            </div>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-2">
            <Button type="button" onClick={() => void save()} disabled={updateMutation.isPending}>
              {updateMutation.isPending ? (
                <Loader2 className="animate-spin" aria-hidden />
              ) : (
                <ShieldCheck aria-hidden />
              )}
              {updateMutation.isPending ? "Saving…" : "Save provider settings"}
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => void runTest()}
              disabled={testMutation.isPending || !model.trim()}
            >
              {testMutation.isPending ? (
                <Loader2 className="animate-spin" aria-hidden />
              ) : (
                <PlugZap aria-hidden />
              )}
              {testMutation.isPending ? "Testing…" : "Test connection"}
            </Button>
            {saved ? (
              <span className="inline-flex items-center gap-1 text-xs font-medium text-success" role="status">
                <CheckCircle2 className="size-3.5" aria-hidden />
                Saved
              </span>
            ) : null}
          </div>

          {saveError ? (
            <p role="alert" className="mt-3 rounded-md border border-error/30 bg-error/5 px-3 py-2 text-xs text-error">
              {saveError}
            </p>
          ) : null}

          {testResult ? (
            <div
              role="status"
              className={cn(
                "mt-3 rounded-md border px-3.5 py-2.5 text-xs",
                testResult.ok
                  ? "border-success/30 bg-success/5 text-foreground"
                  : "border-error/30 bg-error/5 text-error",
              )}
            >
              {testResult.ok ? (
                <p>
                  <span className="font-medium text-success">Connection OK</span> ·{" "}
                  {providerLabel(testResult.provider)} · {testResult.model} ·{" "}
                  {testResult.latency_ms?.toFixed(0)} ms · reply:{" "}
                  <code className="rounded-sm bg-muted px-1 py-0.5 font-mono">
                    {testResult.reply || "(empty)"}
                  </code>
                </p>
              ) : (
                <p className="flex items-start gap-1.5">
                  <AlertCircle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                  <span>
                    <span className="font-medium">Connection failed ({testResult.error_code})</span>
                    {": "}
                    {testResult.error_message}
                  </span>
                </p>
              )}
            </div>
          ) : null}
        </>
      )}
    </section>
  );
}
