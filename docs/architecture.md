# Architecture (v0.8 — production readiness)

## Overview

```
data-workbench/
├── frontend/   Next.js 15 (App Router) · TypeScript · Tailwind CSS v4
│               shadcn-style components · TanStack Query · Apache ECharts
├── backend/    FastAPI · Pydantic v2 · Polars (CPU) · DuckDB · SQLite
├── docs/
├── README.md
└── .env.example
```

## Backend layers

| Layer | Responsibility |
|---|---|
| `app/api/` | HTTP routes only; thin controllers delegating to services |
| `app/core/` | Settings (env), logging, error handling (`ApiError` → `{detail, code}`) |
| `app/schemas/` | Pydantic request/response models (`dataset.py`, `profiling.py`, `cleaning.py`, `ml.py`) |
| `app/services/` | Use-case orchestration: upload/storage/preview, profiling, cleaning validate/preview/apply, ML validation/training/results/predictions (`ml_service.py`, `ml_artifacts.py`), compute settings/benchmarks (`compute_service.py`), assistant providers/conversations/chat (`assistant_service.py`, `assistant_secrets.py`), owner auth (`auth_service.py`), backup/restore (`backup_service.py`), Parquet read cache (`dataset_cache.py`) |
| `app/repositories/` | SQLite persistence of dataset metadata, cleaning pipelines, ML experiments/models, compute settings/benchmarks, assistant conversations/messages/settings and the owner account/sessions (with in-place migration) |
| `app/models/` | Framework-independent domain dataclasses (`DatasetRecord`, `CleaningPipelineRecord`, `MLExperimentRecord`, `MLModelRecord`, `ComputeSettingsRecord`, `BenchmarkRecord`, `ConversationRecord`, `MessageRecord`, `AssistantSettingsRecord`, `UserRecord`, `SessionRecord`) |
| `app/engines/` | Compute engines: `preview.py`, `profiling/`, `cleaning/`, `ml/`, `compute/`, `assistant/`, `auth/` |
| `app/api/middleware.py` | Request ids, authentication guard, CSRF origin check, JSON body limit |

Upload invariants (see `services/storage.py` / `dataset_service.py`):

- Client filename is **never** used as a storage path — files are stored as
  `<uuid4>.csv` inside `backend/storage/datasets/`; resolved paths are
  verified to stay in that directory (path-traversal safe).
- Size is enforced **while streaming** (50 MiB default), extension must be
  `.csv`, empty/unparsable files are rejected and the partial file deleted.
- Original uploads are never modified. Metadata (filename, size, rows, columns,
  inferred dtypes, timestamp, optional provenance ids) lives in SQLite
  (`backend/data/workbench.db`).

Cleaning invariants (`services/cleaning_service.py`, `repositories/dataset_repository.py`):

- Validation, preview and apply all run the same Polars engine and execute
  operations in configured pipeline order against the actual intermediate
  dataframe. Validation is stateful: each step sees renames, drops, type
  changes and value changes from earlier valid steps.
- Preview is read-only and in memory. Aggregate statistics (`rows`, `columns`,
  `missing_cells`, `duplicate_rows`, schema, dtype/rename/drop changes) are
  exact over the full dataset; row previews are capped by `preview_limit`
  (default 20, max 100) and explicitly flagged `truncated` with `returned` and
  `total_rows`.
- Apply re-validates the pipeline, writes the generated CSV atomically
  (temp file in the same directory + `flush` + `fsync` + `os.replace`),
  inspects it via the preview/profiling engine, and inserts the dataset row
  and succeeded pipeline row in a **single SQLite transaction**
  (`DatasetRepository.create_generated`). On execution, storage, inspection or
  database failure it deletes any generated files, records a `failed` pipeline
  row (no dataset registration) and returns a typed API error.
- Source datasets (and earlier generated datasets) are never mutated; each
  apply produces a new dataset named `<source-stem>_cleaned.csv` with
  `source_dataset_id` and `source_pipeline_id` provenance. Generated files are
  stored under `<uuid4>.csv` like uploads.
- Pipeline records store: id, `source_dataset_id`, ordered `operations`
  (id/type/columns/config), `status` (`succeeded` | `failed`), `created_at`,
  `executed_at`, `result_dataset_id`, `error`. Stored definitions are
  sufficient to reproduce the transformation of the source dataset.

## Cleaning engine (`app/engines/cleaning/`)

- `schemas.py` — operation envelope `CleaningOperation {id, type, columns, config}`
  (`extra="forbid"`), catalog schemas, validation results (including
  `columns_before` snapshots and `resolved` parameters), operation execution
  results, preview/summary/change models.
- `catalog.py` — single source of truth for the 16 operations grouped into
  Missing values, Duplicates, Data types, Columns, Text and Numerical. The
  frontend renders the palette and forms from `GET /api/v1/cleaning/operations`.
- `operations.py` — Polars transformation primitives and execution:
  - Missing cells are nulls plus NaN in float columns. Fills: numeric
    mean/median/zero, text/boolean mode (ties broken by smallest value),
    constant (typed numeric/text/boolean). Integer columns stay integer for
    whole fill values and are promoted to `Float64` otherwise. Drop-rows and
    drop-columns support optional column subsets (empty = all columns at that
    pipeline point); dropping every column is invalid.
  - Duplicates use `unique(subset, keep, maintain_order=True)`; nulls equal
    nulls, NaN equals NaN. Optional column subset, default all columns.
  - Type conversion trims surrounding whitespace, accepts whole numbers for
    integer, `true/false/1/0/yes/no` for boolean, `YYYY-MM-DD` for date and
    ISO date/datetime for datetime, and validates every value first. Invalid
    values either reject the operation or are counted and converted to null
    (never discarded silently); missing values stay null.
  - Column ops: rename (one column, unique non-empty trimmed name), drop
    (≥1 column must remain), reorder (full permutation of current columns).
  - Text ops only accept string columns: trim, lowercase, uppercase, literal
    non-overlapping substring replace, empty→null.
  - Numerical ops only accept numeric columns and preserve missing values:
    min-max `(x - min) / (max - min)` over observed values (constant → `0.0`
    with warning); z-score `(x - mean) / std` with population std `ddof=0`
    (constant → `0.0` with warning); clip to inclusive bounds (≥1 finite
    bound, `min ≤ max`, non-integral bounds promote integer columns to
    `Float64`).
- `validators.py` — per-operation validators that inspect the current data,
  produce errors/warnings, impact estimates and resolved parameters reused by
  execution, and mark subsequent operations `skipped` after the first invalid
  step.
- `preview.py` — builds before/after `TableSummary`, `PreviewChanges`
  (row/column/missing/duplicate deltas, added/removed/renamed columns, dtype
  changes), limited `RowPreview` samples and explanatory notes.
- `engine.py` — `PolarsCleaningEngine.run(...)` executes a validated pipeline
  in order, returning transformed dataframe plus validation/execution results
  and warnings. No FastAPI imports.

Limits and configuration: `cleaning_preview_default_limit=20`,
`cleaning_preview_max_limit=100`, `cleaning_max_operations=200`; uploads cap
50 MiB. Operations execute on CPU with Polars; validation uses masks/aggregates
per operation. Preview scales with dataset size × pipeline length and always
keeps row transport to the browser bounded by the preview limit. Logging
(`datalens.cleaning`) records validation/preview/apply summaries and
failures without logging row data.

## ML engine (`app/engines/ml/`)

Pure scikit-learn/NumPy/Polars computation with no FastAPI imports; the
`MLExperimentEngine` facade is the only entry point used by
`services/ml_service.py`.

- `schemas.py` — request/config schemas (`ExperimentConfig`, `SplitConfig`,
  `PreprocessingConfig`, `ValidationResponse`, `SplitSummary`, `PredictionRow`,
  `PredictRequest/Response`), task types and metric constants.
- `catalog.py` — single source of truth for the wizard: algorithms per task
  (classification: Logistic Regression, Decision Tree, Random Forest, KNN, SVC;
  regression: Linear Regression, Ridge, Decision Tree, Random Forest, KNN, SVR),
  their small validated hyperparameter specs (kind, bounds, options, defaults),
  selectable metrics with direction, backend defaults and limits.
- `validators.py` — rejects invalid configs with actionable messages: unknown
  dataset/columns, duplicate or target-overlapping features, task/target kind
  mismatches, too few rows/classes, missing-target fraction above the cap (never
  silently discarded), infeasible stratified or test splits, unknown algorithms,
  duplicate algorithm selections, out-of-range hyperparameters and invalid
  preprocessing options. Warnings (e.g. very small test sets, high
  cardinality) are reported separately from errors.
- `splitting.py` — deterministic train/test split over usable rows (present
  target): configurable test size and seed, stratified for classification when
  requested and feasible, random otherwise. Reports total/usable/excluded,
  train/test counts, effective test fraction, seed, requested vs applied
  strategy. Rows with a missing target are excluded and reported, never
  imputed.
- `preprocessing.py` / `training.py` — for each model a fresh
  `Pipeline([("preprocess", ColumnTransformer), ("model", estimator)])`:
  numeric columns get imputation (mean/median/constant) plus optional
  standard/min-max scaling; categorical columns get imputation
  (most-frequent/constant) plus one-hot encoding with
  `handle_unknown="ignore"`. The transformer is fitted **only on `X_train`**
  and applied unchanged to `X_test` (no leakage; covered by tests that compare
  fitted statistics with train-only values). The feature matrix is built from
  Polars as an object matrix: numeric cells as floats with NaN for missing,
  categorical cells as strings, nulls as NaN.
- `evaluation.py` — classification: accuracy, precision/recall/F1 (macro and
  weighted), per-class report, confusion matrix (labels × labels) and class
  error distribution; regression: MAE, MSE, RMSE, R² (undefined values become
  `null`, never NaN JSON) and a residual histogram (residual = actual −
  predicted). All metrics come from real predictions on the held-out test
  split. Comparison ranks succeeded models by one user-selected primary metric
  (ties keep input order; MAE/RMSE/MSE are lower-is-better) and explicitly
  states that rank 1 is best for that metric only.
- `predictions.py` — builds per-row prediction payloads (classification:
  actual/predicted/correct/probabilities; regression: actual/predicted/
  residual/absolute error), full-test-set stats and error distribution, and
  filters/paginates stored rows server-side; only the requested page is
  serialized to the browser. Raw prediction rows are validated for the
  saved-model endpoint.
- `engine.py` — orchestration: prepare the dataset snapshot, split, fit each
  configured algorithm independently, time each fit, evaluate once on the test
  split and save artifacts. One model failing never stops the others (its
  error is recorded and truncated); a per-model training-time budget
  (`ml_max_training_seconds`) is checked before each model, and remaining slots
  are marked failed with a budget message when exhausted.

Run lifecycle: create → `created`; `POST /run` atomically transitions to
`queued` (allowed from `created` or `failed`; a retry clears only that
experiment's own artifacts and model slots) and training executes as a FastAPI
background task. The experiment becomes `running`, then one of `completed`
(all succeeded), `completed_with_errors` (some failed) or `failed` (all
failed). Model slots move `pending` → `running` → `succeeded`/`failed`.
`GET .../status` exposes per-model states and finished/total counters used by
the frontend progress bar (no simulated progress). Dataset loading,
validation and pipeline preparation are re-done at run time from the stored
configuration, so a run never trusts stale client state.

### ML persistence and artifacts

SQLite stores metadata only (`repositories/ml_repository.py`):

- `ml_experiments` — configuration JSON (features, split, preprocessing,
  algorithms), status, error, timestamps and the stored split summary.
- `ml_models` — one row per configured algorithm: algorithm, display name,
  status, position, params, duration, train/test rows, metrics, classification
  report, confusion matrix, classes, error distribution, error and artifact
  filename.

Large prediction arrays and fitted estimators are **not** stored in SQLite.
`services/ml_artifacts.py` (`MLArtifactStore`) writes them under
`backend/storage/ml_artifacts/<experiment_id>/<model_id>.joblib` (fitted
pipeline + metadata) and `<model_id>.predictions.json` (test predictions).
Paths are built exclusively from validated UUIDs (traversal-safe), writes are
atomic (temp file + `os.replace`), and only the owning experiment/model can
overwrite its own files. Missing, corrupted or identity-mismatched artifacts
raise `artifact_unavailable` (409) with a retrain hint instead of a crash.

## Authentication and access control

Multi-account, single-instance model (admin + members, per-user isolation):

- `engines/auth/` - Argon2id password hashing/policy (`passwords.py`) and an
  in-process sliding-window login limiter (`rate_limit.py`).
- `repositories/auth_repository.py` - `auth_users` (unique usernames, roles)
  and `auth_sessions` (SHA-256 of the cookie token only, expiry, last use).
- `services/auth_service.py` - first-run admin setup (atomic single-owner
  guard), member registration (when `ALLOW_REGISTRATION=true`), login/logout,
  sliding session validation, password change that revokes all other sessions.
- `core/context.py` - the request-scoped user. Repositories scope queries with
  `owner_scope()`, so a signed-in user only sees their own datasets,
  experiments, conversations and settings (the admin also sees legacy
  pre-multi-user rows with a NULL owner). Background workers run without the
  context and keep system access to records they were authorized for.
- `api/middleware.py` - when `AUTH_REQUIRED` is true, every `/api/*` request
  except `/health` and `/auth/*` needs a valid session cookie; state-changing
  requests with a session also get an `Origin` allow-list check (CSRF). Request
  ids and JSON body limits are separate middlewares.
- `api/routes/auth.py` - `/auth/status|setup|login|logout|password`; cookies
  are HttpOnly, SameSite=Lax and Secure unless debug.
- Existing databases are untouched by the new tables (created idempotently on
  startup); `AUTH_REQUIRED=false` remains an explicit development switch.

See [security.md](security.md) for the full model and limitations.

## Database layer (SQLite or PostgreSQL)

`core/database.py` exposes one `connect(target)` factory. A filesystem path
gives a tuned SQLite connection (WAL, busy timeout, foreign keys); a
`postgresql://` URL gives a `PgConnection` adapter over `pg8000` that speaks the
same subset (execute/executescript/context-manager transactions and
sqlite3.Row-like rows). `?` placeholders become `%s`, `PRAGMA table_info`
maps to `information_schema`, other PRAGMAs become no-ops and unique violations
surface as `sqlite3.IntegrityError`, so repositories are engine-independent.

`DATABASE_URL` selects PostgreSQL; SQLite stays the default. PostgreSQL is
optional (`.[postgres]` extra), and `scripts/migrate_to_postgres.py` copies an
existing SQLite database into an empty PostgreSQL one without touching the
source. See [deployment.md](deployment.md).

## Backup and restore

`services/backup_service.py` (CLI: `backend/scripts/backup.py` and
`restore.py`) produces a ZIP with a manifest of SHA-256 hashes, a consistent
SQLite snapshot (`VACUUM INTO`), datasets, ML artifacts and (optionally) the
assistant secrets file. Restores verify every checksum in a staging directory
before touching the target, and refuse to overwrite an existing database
without `--force`. The Parquet cache is excluded.

## Compute layer (`app/engines/compute/`)

Optional GPU acceleration with CPU always as the baseline. Nothing here is
required for the application to run.

- `hardware.py` — defensive detection: CPU name/cores/RAM (Windows registry +
  `GetLogicalProcessorInformationEx`), NVIDIA GPU via `nvidia-smi` with a
  timeout (name, VRAM, driver, CUDA driver version). Missing tools/drivers
  yield `available=False` with an explanation, never an exception.
- `capabilities.py` — guarded optional-import probes for CuPy (device count +
  NVRTC) and XGBoost (CUDA build via `build_info()`), cached per process.
  Produces `ComputeCapabilities` with per-backend availability, versions, and
  the workloads each can serve (`correlation`, `ml_gradient_boosting`).
- `device.py` — `resolve_backend(requested, capabilities, workload, rows,
  min_gpu_rows, fallback_to_cpu)` returns a `BackendResolution` describing the
  backend that will **actually** run: `auto` only picks GPU for supported
  workloads above the size threshold; explicit GPU either resolves or raises
  `ComputeUnavailableError` when fallback is disabled; a fallback is always
  flagged with a reason. It never reports GPU for CPU execution.
- `ops.py` — GPU-accelerated numeric operations with exact CPU semantics. The
  Pearson correlation kernel computes pairwise-complete sufficient statistics
  chunk-by-chunk (bounded memory), with NumPy (CPU) and CuPy (GPU)
  implementations; GPU timing separates host↔device transfer from kernel
  execution and synchronizes before stopping the clock.
- `benchmarks.py` — reproducible suites (`correlation`,
  `gradient_boosting`): deterministic synthetic data, warm-up runs, repeated
  trials, median + IQR, transfer/compute separation, CPU results always and
  GPU results only when a backend exists. Speedups are only computed when both
  backends ran. Measured results live in [benchmarks.md](benchmarks.md).

RAPIDS cuDF/cuML are not usable here (no Windows wheels), so dataframe and
scikit-learn work stays on CPU; CuPy and CUDA-enabled XGBoost are the verified
GPU runtimes. See [performance-audit.md](performance-audit.md) for the audit
and [gpu-setup.md](gpu-setup.md) for installation.

### Compute settings and ML integration

- The preference (`auto` | `cpu` | `gpu`) plus the CPU-fallback flag are stored
  in SQLite (`compute_settings`, singleton row) and override environment
  defaults at runtime; `GET/PUT /api/v1/compute/settings` reads and updates it.
- ML experiments store the requested backend (`ml_experiments.compute_backend`)
  and every model stores the backend that actually fitted it
  (`ml_models.compute_backend`). XGBoost is the GPU-capable algorithm family;
  a GPU fit failure is retried on CPU when fallback is enabled and recorded
  honestly as `cpu`. Saved pipelines are pinned back to CPU so artifacts stay
  portable to machines without a GPU.
- Benchmark runs persist in `compute_benchmarks` (config, hardware snapshot,
  full result JSON, duration).

## Dataset read cache (`services/dataset_cache.py`)

Stored CSVs are immutable but parsed repeatedly by profiling, cleaning and ML.
`DatasetFrameCache` converts a file to Parquet once in `storage/cache/` and
serves later reads from it:

- entries are keyed by the validated stored-file stem and live strictly inside
  the cache directory;
- a sidecar JSON fingerprint (size + mtime) invalidates entries when the source
  changes; corrupted entries are regenerated;
- writes are atomic (unique temp file + `os.replace`), temp files are removed on
  failure, and any cache error falls back to the normal CSV parse;
- the original CSV is never modified; orphan entries are pruned at startup from
  the registered dataset list.

Measured on 200k×15 rows: warm Parquet reads 22–62 ms versus ~84 ms CSV parsing
(see [benchmarks.md](benchmarks.md)). This is a read cache, not an out-of-core
engine: full frames are still materialised per request, bounded by the upload
cap.

## Assistant engine (`app/engines/assistant/`)

A modular AI copilot; no vendor SDKs, no agent framework.

- `llm/` — provider abstraction.
  - `schemas.py` neutral messages/config/responses. `ProviderConfig.api_key`
    is excluded from serialization, so keys cannot leak into responses or
    logs.
  - `provider.py` defines the `LLMProvider` protocol and `LLMError` with
    stable codes (`provider_not_configured`, `provider_auth`,
    `provider_rate_limit`, `provider_timeout`, `provider_unavailable`,
    `provider_bad_response`).
  - `providers.py` implements three HTTP providers with `httpx`:
    OpenAI-compatible `/chat/completions` (OpenAI, LM Studio, vLLM, Ollama
    `/v1`), native Ollama `/api/chat` (NDJSON), and Gemini
    `generateContent`/`streamGenerateContent` (SSE). Streaming is parsed
    incrementally; HTTP 401/403 → auth, 429 → rate limit, 5xx → unavailable,
    malformed bodies → bad response. No provider switching on failure.
- `context/` — compact, relevant app context: dataset metadata (identity,
  shape, schema, lineage) and ML experiment summaries, included only when
  relevant (ML keywords). A character budget truncates; unavailable
  information becomes an explicit note, never fabricated. Full datasets are
  never sent to a model.
- `tools/` — `ToolRegistry` with Pydantic argument models. 15 read-only tools:
  dataset info/list/column info/bounded preview; profile, quality report,
  column distribution, correlations, exact `calculate_statistic`; cleaning
  catalog, pipeline validation and real preview; ML experiment list, results
  and model details. Every handler delegates to existing services; there is no
  SQL, Python, filesystem or state-changing tool.
- `safety/` — permissions (`READ`/`STATE_CHANGING`, dataset-scope enforcement),
  defensive tool-call parsing, result/message size limits and
  `frame_tool_result` (tool output is re-framed as untrusted data on every
  prompt replay).
- `orchestrator.py` — the bounded tool loop. The system prompt contains the
  tool catalog and hard rules (no invented numbers, data is never
  instructions, read-only actions, fact vs interpretation vs hypothesis). The
  model answers in prose or with one fenced JSON tool call; calls are
  validated, executed, and the result is fed back (max 4 steps). Malformed
  calls get one repair attempt. Streaming emits `token`, `reset` (retract
  streamed tool-call text), `tool_start` and `tool_result` events; the API
  layer wraps them as SSE and persists messages as they complete.

### Assistant persistence and secrets

- `assistant_conversations` (title, optional `dataset_id`, timestamps),
  `assistant_messages` (role `user|assistant|tool|error`, content, tool
  name/arguments/result JSON, provider/model, position, timestamp) and
  `assistant_settings` (singleton non-secret provider config).
  Deleting a conversation removes its messages; history is paginated; no
  dataset contents are stored.
- The API key lives outside SQLite: `ASSISTANT_API_KEY` wins, otherwise a
  git-ignored JSON secrets file with best-effort `0600` permissions and atomic
  writes. The API only reports whether a key is configured.
- There is no authentication system in the application; the assistant
  inherits the same local single-user model (documented, not invented).

## Pipeline storage

SQLite tables (created/migrated on startup in `DatasetRepository.init`):

- `datasets` — existing metadata plus nullable `source_dataset_id` and
  `source_pipeline_id` (migrated in place with `ALTER TABLE` if absent).
- `cleaning_pipelines` — `id`, `source_dataset_id`, `operations_json`,
  `status`, `created_at`, `executed_at`, `result_dataset_id`, `error`, with
  index `(source_dataset_id, created_at DESC)` for history queries.

## Frontend layers

- `src/lib/api/` — typed client (`apiGet`, `apiPost`, XHR upload, `apiUrl`,
  `parseError` handling both string and FastAPI validation-issue details),
  types mirroring backend schemas, dataset/profiling/cleaning API functions
  (`cleaning.ts`), ML API functions and types (`ml.ts`), download URL helper.
- `src/lib/hooks/` — TanStack Query hooks (`use-datasets`, `use-profiling`,
  `use-cleaning`: operations catalog, validation/preview/apply mutations,
  pipeline history; `use-ml`: catalog, experiment list/detail, status polling
  that stops on terminal states, results per primary metric, predictions,
  model detail, and validate/create/run/predict mutations with cache
  invalidation).
- `src/lib/cleaning.ts` — pure UI helpers: editable-operation creation,
  payload sanitisation, lightweight schema projection fallback, config
  descriptions.
- `src/lib/ml.ts` / `ml-charts.ts` / `ml-wizard.ts` — ML display helpers
  (status metadata, metric labels/formatting, preprocessing summaries,
  fallback metric specs), ECharts option builders (comparison, duration,
  confusion heatmap, error distributions) and wizard state (defaults from the
  catalog, payload builder, compute backend, prerequisite checks, step
  definitions).
- `src/lib/compute.ts` / `compute-charts.ts` + `src/lib/api/compute.ts` /
  `src/lib/hooks/use-compute.ts` — compute types, TanStack Query hooks
  (capabilities, settings, benchmark suites/history/run), backend labels and
  the benchmark median chart builder.
- `src/lib/api/assistant.ts` / `src/lib/hooks/use-assistant.ts` /
  `src/lib/assistant.ts` — assistant REST calls plus an SSE reader that
  dispatches typed stream events, conversation queries/mutations and UI
  helpers (relative time, provider labels, cleaning hand-off).
- `src/components/ui/` — shadcn-style primitives (Button, Card, Badge, Input, Skeleton).
- `src/components/layout/` — AppShell, Sidebar (Overview, Datasets, Analysis,
  Cleaning, ML Lab; Settings marked Soon), Topbar breadcrumbs (including ML
  routes), PageHeader.
- `src/components/datasets/` — DatasetList (Cleaned badges, configurable link
  suffix), UploadDropzone, PreviewTable.
- `src/components/feedback/` — Empty/Error/Loading states.
- `src/components/analysis/` — Analysis workspace with tabbed panels
  (overview, columns, quality, distributions, correlations) and ECharts.
- `src/components/cleaning/` —
  - `operations-panel.tsx` searchable, categorised palette;
  - `operation-card.tsx` per-step column pickers (from projected schema),
    catalog-driven fields, reorder editor, status/errors/warnings/impact;
  - `pipeline-editor.tsx` ordered steps with move/remove/clear and validation
    footer;
  - `preview-panel.tsx` before/after exact aggregates, detected changes,
    warnings, operation results, limited original/transformed sample tables,
    stale-preview indicator, row limit selector;
  - `apply-dialog.tsx` accessible confirmation modal (focus trap, Escape,
    backdrop) and success state with dataset/analysis/download links;
  - `pipeline-history.tsx` stored runs with links to generated outputs;
  - `cleaning-header.tsx` dataset identity, source/generated provenance,
    validation/preview status pills;
  - `cleaning-workspace.tsx` orchestrates debounced live validation with
    stale-response guards, preview execution/staleness, pipeline editing and
    the apply workflow.
- `src/components/ml/` —
  - `status-badge.tsx` experiment/model status pills and task badges;
  - `ml-landing.tsx` experiment list with counters, statuses and empty states;
  - `wizard/` six-step wizard (`wizard-stepper`, `step-dataset`,
    `step-task`, `step-split`, `step-preprocessing`, `step-models`,
    `step-review`, orchestrated by `ml-wizard.tsx`): dataset choice with
    schema preview, task/target/features, split settings, preprocessing
    settings, catalog-driven algorithm and hyperparameter selection, and a
    review step with debounced live validation, split preview and
    create/save-or-create-and-train actions;
  - `experiment/` execution and results workspace: header with status,
    metadata and start/retry actions; honest training progress from finished
    model counts; tabbed results (`overview-panel`, `comparison-panel` with
    metric selector and charts, `classification-metrics-panel`,
    `confusion-matrix-panel` heatmap + accessible table,
    `regression-metrics-panel` with residual histogram, `predictions-panel`
    with pagination/filter/stats, `model-details-panel` with artifact status
    and `saved-prediction-form` for inference on new rows);
  - `experiment/results-workspace.tsx` tablist and shared succeeded-model
    selector, `experiment/experiment-workspace.tsx` status polling and cache
    invalidation on terminal states.
- `src/components/compute/` — `compute-settings.tsx` (device cards, backend
  selector with disabled GPU when unavailable, CPU fallback toggle, acceleration
  backends), `benchmarks-dashboard.tsx` (suites, run controls, history) and
  `benchmark-detail.tsx` (real medians/IQR/speedups, chart and trial table).
- `src/components/assistant/` — `assistant-workspace.tsx` (dataset context bar,
  layout), `conversation-sidebar.tsx` (list, new, rename, inline delete
  confirmation), `chat-panel.tsx` (streaming chat, stop, suggestions, provider
  indicator), `markdown.tsx` (safe React-node renderer: headings, lists,
  tables, code, links - never raw HTML), `tool-activity.tsx` (real tool states:
  running/ok/error), `cleaning-recommendation-card.tsx` (issue/evidence/
  operations/impact/risks with accept → Cleaning Studio preload, reject) and
  `provider-settings.tsx` (provider/model/base URL/write-only key/test/save).
- `src/app/` — routes: `/` (Overview), `/datasets`, `/datasets/new`,
  `/datasets/[id]` (Clean dataset, Train ML model, Ask assistant, Download
  CSV, provenance banner), `/datasets/[id]/cleaning` (Cleaning Studio
  workspace; can preload assistant-suggested operations for review),
  `/analysis`, `/datasets/[id]/analysis`, `/cleaning` (dataset picker), `/ml`
  (ML Laboratory landing), `/ml/new` (experiment wizard, optional
  `?dataset=`), `/ml/experiments/[id]` (execution + results dashboard),
  `/assistant` (AI Assistant workspace, optional `?dataset=`), `/settings`
  (compute + assistant provider configuration), `/benchmarks` (benchmark
  dashboard).

Design tokens ("Scientific Workspace · Premium Light") live in
`src/app/globals.css` as Tailwind v4 `@theme` variables. Every sidebar module
is now implemented — there are no placeholder pages or fake functionality.

## API (versioned)

| Endpoint | Description |
|---|---|
| `GET /api/v1/health` | Liveness + version |
| `GET /api/v1/datasets` | List datasets (newest first) |
| `POST /api/v1/datasets/upload` | Upload a CSV (multipart `file`) → 201 |
| `GET /api/v1/datasets/{dataset_id}` | Detail incl. columns/dtypes and provenance |
| `GET /api/v1/datasets/{dataset_id}/preview?offset&limit` | Paginated preview |
| `GET /api/v1/datasets/{dataset_id}/download` | Download stored/generated CSV (attachment) |
| `GET /api/v1/datasets/{dataset_id}/profile` | Profiling overview + columns |
| `GET /api/v1/datasets/{dataset_id}/quality` | Quality indicators + methodology |
| `GET /api/v1/datasets/{dataset_id}/columns/{name}/distribution` | Histogram / frequency / monthly |
| `GET /api/v1/datasets/{dataset_id}/correlations` | Pearson + Spearman matrices |
| `GET /api/v1/cleaning/operations` | Cleaning operation catalog |
| `POST /api/v1/datasets/{dataset_id}/cleaning/validate` | Validate ordered operations (200 with per-op statuses) |
| `POST /api/v1/datasets/{dataset_id}/cleaning/preview?preview_limit` | Real in-memory preview with exact aggregates + samples |
| `POST /api/v1/datasets/{dataset_id}/cleaning/apply` | Create generated dataset + store pipeline (422 if invalid) |
| `GET /api/v1/datasets/{dataset_id}/cleaning/pipelines` | Pipeline history for a source dataset |
| `GET /api/v1/cleaning/pipelines/{pipeline_id}` | Stored pipeline detail |
| `GET /api/v1/ml/catalog` | ML algorithms, hyperparameters, metrics, defaults and limits |
| `POST /api/v1/ml/validate` | Validate an experiment config against the dataset (errors, warnings, split preview) |
| `POST /api/v1/ml/experiments` | Create experiment + model slots → 201 |
| `GET /api/v1/ml/experiments` | List experiments (newest first) |
| `GET /api/v1/ml/experiments/{experiment_id}` | Experiment detail |
| `POST /api/v1/ml/experiments/{experiment_id}/run` | Queue training → 202 (`409` when already running/run, `404` unknown) |
| `GET /api/v1/ml/experiments/{experiment_id}/status` | Progress and per-model statuses |
| `GET /api/v1/ml/experiments/{experiment_id}/results?primary_metric` | Ranked comparison (`400` for an unknown metric) |
| `GET /api/v1/ml/experiments/{experiment_id}/predictions?model_id&page&page_size&only_incorrect` | Paginated test predictions (`422` invalid page size, `409` artifact unavailable) |
| `GET /api/v1/ml/experiments/{experiment_id}/models/{model_id}` | Model detail incl. artifact availability |
| `POST /api/v1/ml/experiments/{experiment_id}/models/{model_id}/predict` | Saved-model inference (`422` invalid rows, `409` model not ready) |
| `GET /api/v1/compute/capabilities?refresh` | CPU/GPU devices + acceleration backends |
| `GET /api/v1/compute/settings` | Compute preference and effective backend |
| `PUT /api/v1/compute/settings` | Update preference + CPU fallback (`422` invalid value) |
| `GET /api/v1/compute/benchmark-suites` | Available benchmark suites |
| `GET /api/v1/compute/benchmarks?limit` | Persisted benchmark runs |
| `POST /api/v1/compute/benchmarks/run` | Execute a suite → 201 (`400` unknown suite) |
| `GET /api/v1/compute/benchmarks/{benchmark_id}` | One run with full results (`404` unknown) |
| `GET /api/v1/assistant/providers` | Supported LLM providers |
| `GET /api/v1/assistant/settings` | Non-secret provider config + key status |
| `PUT /api/v1/assistant/settings` | Update config; write-only API key (`422` invalid provider) |
| `POST /api/v1/assistant/providers/test` | Connection test (reports failures, never keys) |
| `GET /api/v1/assistant/tools` | Tool catalog |
| `POST /api/v1/assistant/conversations` | Create conversation → 201 (`404` unknown dataset) |
| `GET /api/v1/assistant/conversations?dataset_id&limit&offset` | List conversations |
| `GET /api/v1/assistant/conversations/{id}?message_limit&message_offset` | Detail + paginated history |
| `PATCH /api/v1/assistant/conversations/{id}` | Rename / set or clear dataset context |
| `DELETE /api/v1/assistant/conversations/{id}` | Delete conversation + messages → 204 |
| `POST /api/v1/assistant/conversations/{id}/messages` | Full reply (`502/504` provider failure, `400` unconfigured) |
| `POST /api/v1/assistant/conversations/{id}/messages/stream` | SSE stream (meta/token/reset/tool_start/tool_result/done/error) |

Errors: `{"detail": "...", "code": "..."}` with proper HTTP statuses
(400 / 404 / 409 / 413 / 415 / 422 / 500). FastAPI request-schema validation
failures use the standard 422 issue-list body, which the frontend client
flattens into a readable message. OpenAPI docs at `/docs` when the backend
runs.
