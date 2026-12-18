# AI Data Assistant — implementation plan

## Inspection summary

- **Stack**: FastAPI + Pydantic v2 + Polars/DuckDB + SQLite backend; Next.js 15 /
  React 19 / TanStack Query / ECharts frontend. No AI/LLM dependencies exist in
  either stack yet (`httpx` is present in the backend venv as a dev dependency).
- **Dataset storage**: immutable CSVs under `backend/storage/datasets/<uuid>.csv`
  with metadata and provenance in SQLite; a validated Parquet read cache speeds
  repeated parses.
- **Profiling**: `PolarsDatasetProfiler` computes profile, quality and
  correlations once per dataset (LRU-cached in `ProfilingService`), including
  per-column statistics, distributions and Pearson/Spearman matrices.
- **Cleaning**: a catalog of 16 validated operations, stateful validation,
  exact in-memory previews and an atomic apply that creates a **new** dataset.
- **ML**: experiments and model slots persisted in SQLite, artifacts in
  `storage/ml_artifacts`, comparison/metrics/predictions available through
  services; compute backend is resolved per experiment and recorded per model.
- **Compute**: capability detection (CPU/GPU/CuPy/XGBoost-CUDA), runtime
  settings in SQLite, benchmarks persisted in SQLite.
- **Reusable frontend pieces**: API client with structured errors, Query hooks,
  PageHeader/Card/Badge/Button/Input/Skeleton, Empty/Error states, ECharts
  wrapper, tablist patterns, Scientific Workspace design tokens.
- **Local LLM availability**: Ollama 0.34.4 is running on this machine with
  `qwen3:8b` and `qwen3:14b` already pulled (verified with real chat calls on
  both the native and OpenAI-compatible endpoints). No model downloads needed.

## Limitations that shaped the design

- No authentication system exists, so the assistant cannot invent one; it
  inherits the local single-user trust model (documented, not silently assumed).
- Providers differ wildly in native tool-calling formats; a provider-neutral
  JSON tool protocol keeps the orchestrator reliable and testable across
  OpenAI-compatible, Ollama and Gemini backends.
- Dataset cell contents are untrusted input and must never reach prompts as
  instructions; only bounded, clearly delimited samples are allowed.
- Conversation history can grow unboundedly; context is trimmed by a token
  budget and history is paginated.

## Architecture

```
backend/app/engines/assistant/
├── llm/            provider protocol, HTTP providers, LLM errors/schemas
├── context/        dataset, profiling, cleaning and ML context; budgeted builder
├── tools/          validated tool registry + dataset/profiling/cleaning/ML tools
├── safety/         permissions, argument validation, output limiting, injection framing
├── conversations/  conversation/message schemas (persistence lives in repositories/)
└── orchestrator.py provider ↔ tool loop, non-streaming and streaming events
backend/app/services/assistant_service.py   use-case orchestration, provider construction
backend/app/repositories/assistant_repository.py  SQLite conversations/messages/settings
backend/app/api/routes/assistant.py          HTTP + SSE endpoints
```

- **LLM provider**: `OpenAICompatibleProvider` (OpenAI, LM Studio, vLLM,
  Ollama `/v1`, …), `OllamaProvider` (native NDJSON) and `GeminiProvider`
  (REST SSE). Plain `httpx` calls; no vendor SDKs. Streaming is parsed
  incrementally.
- **Orchestrator**: builds a budgeted context, sends the tool catalog in the
  system prompt, expects either prose or one fenced JSON tool call, validates
  and executes it through the registry, appends the tool result, and loops
  (max 4 steps). Malformed calls get one repair attempt. Streaming emits typed
  events (`meta`, `token`, `reset`, `tool_start`, `tool_result`, `error`, `done`).
- **Context engine**: compact summaries only (counts, dtypes, missing rates,
  quality codes, top correlations, ML experiment summaries). It never sends
  whole datasets and explicitly marks information as unavailable rather than
  guessing.
- **Tools**: read-only operations plus cleaning *validate/preview*. There is
  deliberately **no** tool that applies a cleaning pipeline, trains a model or
  mutates an experiment; those require the user to act in the existing UI after
  previewing. All arguments are validated independently of the model.
- **Safety**: dataset-boundary enforcement (tools may only touch the
  conversation's dataset unless listing), no SQL/Python/filesystem tools, output
  truncation, prompt-injection framing, secrets never returned or logged.
- **Conversations**: SQLite `assistant_conversations` / `assistant_messages`
  with role, content, tool name/arguments/results, provider/model and
  timestamps; paginated history; delete cascades messages.
- **Secrets**: API keys are stored in a git-ignored server-side secrets file
  (best-effort 0600 permissions; env var override supported). The API only ever
  reports whether a key is configured.
- **Frontend**: `/assistant` workspace (conversation sidebar, streaming chat,
  tool activity, dataset context chip, provider indicator), markdown renderer
  that builds React nodes (no raw HTML injection), cleaning recommendation
  cards that hand validated operations to the existing Cleaning Studio via a
  preview-confirmed handoff, and provider configuration in Settings.
- **ML guidance**: the assistant reads stored experiment results through the
  existing repository/service; it never retrains or mutates experiments.

## Providers supported initially

OpenAI-compatible endpoints (incl. Ollama `/v1`), Ollama (native) and Google
Gemini. A provider is only considered configured when its base URL/model (and
key where required) are present; failures never silently switch providers.
