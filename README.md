# DataLens

A data-science workspace for uploading datasets, profiling them, detecting
data-quality problems, running exploratory analysis, and cleaning data through
validated, reproducible pipelines. The repository currently contains a working
full-stack application:

- **Datasets** — upload CSV files, browse, search and preview them (paginated).
- **Analysis** — real statistical profiling: column statistics, data-quality
  indicators, exact distributions and Pearson/Spearman correlations.
- **Cleaning Studio** — build an ordered cleaning pipeline from 16 validated
  operations, validate it against the real data, preview exact full-dataset
  effects plus limited row samples, and apply it to generate a **new** cleaned
  dataset. The source dataset and its file are never modified.
- **ML Laboratory** — configure classification or regression experiments
  through a six-step wizard, train up to six scikit-learn/XGBoost algorithms,
  compare them on held-out test metrics, inspect the confusion matrix and
  paginated predictions, and run inference with saved model pipelines.
  Preprocessing is fitted on the training split only. See
  [docs/architecture.md](docs/architecture.md).
- **GPU acceleration & benchmarks** — optional CUDA acceleration detected at
  runtime (never required): XGBoost gradient boosting and the Pearson
  correlation kernel run on the GPU when available, with explicit per-model
  backend recording, CPU fallback, a compute settings page and a reproducible
  CPU-vs-GPU benchmark dashboard. See [docs/gpu-setup.md](docs/gpu-setup.md)
  and [docs/benchmarks.md](docs/benchmarks.md).
- **AI Assistant** — a dataset-aware copilot with persistent conversations and
  streaming answers. It is provider-agnostic (OpenAI-compatible endpoints,
  local Ollama, Google Gemini), grounds every number in validated read-only
  tools over the real profiling/cleaning/ML engines, can recommend cleaning
  operations (which are only ever *preloaded* into the Cleaning Studio for
  review), and never modifies data on its own. See
  [docs/assistant-plan.md](docs/assistant-plan.md).
- **Multi-user authentication** — an admin account plus member registration,
  Argon2id password hashing, server-side sessions in HttpOnly cookies, login
  rate limiting and CSRF origin checks. Every account only sees its own
  datasets, experiments, conversations and settings. The first visit creates
  the admin; an explicit `AUTH_REQUIRED=false` remains available for local
  development. See [docs/security.md](docs/security.md).
- **SQLite or PostgreSQL** — PostgreSQL is supported through `DATABASE_URL`
  (managed free tiers such as Render Postgres or Supabase keep data across
  restarts), with a tested migration tool from the default SQLite database.

## Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 (App Router), TypeScript, Tailwind CSS v4, shadcn-style components, TanStack Query, Apache ECharts |
| Backend | Python ≥3.11, FastAPI, Pydantic v2, Polars (CPU), DuckDB (duplicate-row detection), scikit-learn, XGBoost, NumPy, Joblib, SQLite |
| Optional GPU | CuPy + CUDA-enabled XGBoost (NVIDIA driver only, no CUDA toolkit required) |

CPU execution is always available and fully supported. GPU acceleration is
optional (see [docs/gpu-setup.md](docs/gpu-setup.md)); RAPIDS cuDF/cuML are not
used because they have no Windows wheels. The AI Assistant talks to external or
local LLM providers over plain HTTP (`httpx`) - no vendor SDKs and no paid API
requirement when a local Ollama server is available. The ML Laboratory trains
classical estimators only (no deep learning).

## Screenshots

The UI follows the "Scientific Workspace · Premium Light" design system:
datasets and profiling, the Cleaning Studio, the ML Laboratory results
dashboard, compute settings/benchmarks and the streaming AI Assistant with tool
activity. Add your own captures under `docs/screenshots/` - the repository ships
no fabricated mockups, only the real application.

## Prerequisites

- **Node.js ≥ 20** and npm
- **Python ≥ 3.11** with `venv` + `pip`

> ⚠️ On this machine `python` on PATH points to MSYS2 Python (no pip).
> Use the official Python 3.13 install (`py -3.13` or the full path below)
> to create the backend virtual environment.

## Quick start

### 1. Backend (terminal 1)

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

API: <http://127.0.0.1:8000/api/v1/health> · OpenAPI docs: <http://127.0.0.1:8000/docs>

### 2. Frontend (terminal 2)

```powershell
cd frontend
npm install
copy .env.example .env.local   # NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
npm run dev
```

App: <http://localhost:3000> - the first visit asks you to create the owner
account (no default credentials exist).

### Verify the flow

1. Open <http://localhost:3000> — the Overview shows real counts (0 at first).
2. **Upload CSV** → drop a `.csv` file → progress bar → redirected to the
   dataset detail page.
3. The detail page shows row/column counts, file info, the inferred schema,
   a paginated data preview (25 rows per page), and actions to clean or
   download the CSV.
4. **Cleaning Studio** (`/cleaning` → pick a dataset): add operations from the
   searchable, categorised panel, configure columns/settings, reorder or
   remove steps. Each step is validated live against the schema and data
   produced by earlier steps.
5. **Preview changes** runs the pipeline in memory (nothing is saved), shows
   exact full-dataset before/after aggregates, detected schema/dtype changes,
   warnings, per-operation results, and limited sample tables of the original
   and transformed rows (clearly marked as samples).
6. **Apply pipeline** opens a confirmation dialog, then creates a new cleaned
   dataset and stores the pipeline definition. The success dialog links to the
   generated dataset detail page, its Analysis workspace, and a CSV download.
   The source dataset stays available and unchanged.
7. Generated datasets are labelled **Cleaned** in dataset lists and detail
   pages, carry provenance (source dataset + pipeline id), and can be profiled,
   analysed, downloaded or cleaned again.
8. Past runs for a source dataset appear under **Pipeline history** in the
   Cleaning Studio.

### Verify the ML flow

1. **ML Lab** (`/ml`) lists experiments (or an empty state) with a **New
   experiment** action.
2. The six-step wizard at `/ml/new` covers Dataset → Task (name, task type,
   target, features) → Split → Preprocessing → Models → Review. The review step
   validates the configuration against the real dataset (debounced
   `POST /api/v1/ml/validate`) and shows the exact train/test/excluded row
   counts before creation is enabled.
3. **Create & start training** (or **Save experiment** to train later) runs the
   experiment in the background; the execution page polls
   `GET .../status` and shows genuine progress from finished model counts.
4. After training, the results dashboard has Overview, Model Comparison (switch
   the primary metric), Classification Metrics or Regression Metrics,
   Confusion Matrix (classification), Predictions (paginated, incorrect-only
   filter) and Model Details (hyperparameters, artifact status and saved-model
   prediction on new rows).
5. Experiments persist in SQLite and artifacts on disk, so they reopen after a
   refresh or restart. The source dataset and its file are never modified.

### Verify compute acceleration

1. **Settings** (`/settings`) shows the detected CPU, system memory, NVIDIA GPU
   (when present), installed acceleration backends and the active backend.
   Choose Automatic / CPU / GPU (GPU is disabled when unavailable), toggle CPU
   fallback and save. The preference is stored in SQLite and survives restarts.
2. In the ML wizard's Models step, pick a compute backend per experiment. The
   Review step shows the resolved backend; selection with no GPU-capable
   algorithm falls back to CPU and says so. Each trained model displays the
   backend that **actually** executed it (CPU or GPU).
3. **Benchmarks** (`/benchmarks`) lists the suites, runs them (warm-up,
   synchronized GPU timing, repeated trials) and shows median/IQR per backend
   with real speedups. History persists and reopens. Small workloads may show
   the GPU as slower - that is reported as measured.

### Verify the AI Assistant

1. **Settings** → *AI Assistant provider*: pick a provider, model and (if
   needed) an API key, then **Test connection**. With a local Ollama server the
   provider is `Ollama`, the model e.g. `qwen3:8b`, and no key is required.
2. **AI Assistant** (`/assistant`): optionally choose a dataset context
   (also preselected by the *Ask assistant* action on dataset pages), then ask
   a question. Answers stream in, tool activity shows the real backend calls,
   and conversations persist across refreshes.
3. Cleaning suggestions render as cards with issue, evidence, operations,
   impact and risks. **Review in Cleaning Studio** only preloads the operations
   there - you still preview and apply them yourself.
4. The assistant works without any provider configured for the rest of the
   app; only chat needs one. API keys are stored server-side and never
   returned to the browser.

## Docker

```powershell
docker compose up --build -d
# http://localhost:3000 → create the owner account
docker compose down        # keeps the datalens-data volume
```

Two services (Next.js frontend with an `/api` proxy, FastAPI backend) plus the
persistent `datalens-data` volume for the SQLite database, datasets, ML
artifacts, assistant secrets and the disposable Parquet cache. Rebuilding
images or recreating containers never erases user data. Full instructions,
environment reference, HTTPS, backups and rollback live in
[docs/deployment.md](docs/deployment.md).

For a zero-cost public deployment follow one of the complete manuals:

- [docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md) - Render free tier (no card, no
  PC needed; demo tier with ephemeral storage).
- [docs/DEPLOYMENT_FROM_ZERO.md](docs/DEPLOYMENT_FROM_ZERO.md) - this PC +
  Cloudflare quick tunnel (no card) with an Oracle VM appendix.

The production stack with the HTTPS reverse proxy is:

```powershell
Copy-Item .env.production.example .env   # edit domain + e-mail in deploy/Caddyfile
docker compose -f docker-compose.prod.yml up -d --build
```

## Documentation

- [docs/DEPLOYMENT_FROM_ZERO.md](docs/DEPLOYMENT_FROM_ZERO.md) - full zero-cost deployment manual (Oracle Always Free, DuckDNS, Caddy, Gemini)
- [docs/ZERO_COST_AND_SECURITY.md](docs/ZERO_COST_AND_SECURITY.md) - free-tier limits, financial risks and security guardrails
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) - deployment and runtime problems with fixes
- [docs/architecture.md](docs/architecture.md) - system, engine and storage design
- [docs/security.md](docs/security.md) - authentication, secrets, API and AI security
- [docs/deployment.md](docs/deployment.md) - production setup, Docker, backups
- [docs/testing.md](docs/testing.md) - test commands, suites and CI behavior
- [docs/gpu-setup.md](docs/gpu-setup.md) / [docs/benchmarks.md](docs/benchmarks.md) - GPU stack and measured results
- [docs/assistant-plan.md](docs/assistant-plan.md) - AI assistant design
- [docs/performance-audit.md](docs/performance-audit.md) / [docs/production-audit.md](docs/production-audit.md) - phase audits

## Configuration

Copy the `.env.example` files (never commit a real `.env`):

- `backend/.env` — port, CORS origins, data/database/storage paths, upload cap,
  cleaning preview limits (`CLEANING_PREVIEW_DEFAULT_LIMIT` = 20,
  `CLEANING_PREVIEW_MAX_LIMIT` = 100, `CLEANING_MAX_OPERATIONS` = 200) and ML
  limits (`ML_MAX_MODELS_PER_EXPERIMENT` = 6, `ML_MAX_ROWS` = 100000,
  `ML_MAX_FEATURE_COLUMNS` = 200, `ML_MAX_MISSING_TARGET_FRACTION` = 0.25,
  `ML_MAX_TRAINING_SECONDS` = 120, `ML_PREDICTIONS_DEFAULT_PAGE_SIZE` = 25,
  `ML_PREDICTIONS_MAX_PAGE_SIZE` = 200, `ML_PREDICT_MAX_BATCH_SIZE` = 200) and
  compute defaults (`COMPUTE_BACKEND` = auto, `COMPUTE_FALLBACK_TO_CPU` = true,
  `GPU_MIN_ROWS` = 20000) and the internal Parquet read cache
  (`DATASET_CACHE_ENABLED` = true, `DATASET_CACHE_DIR` = storage/cache).
  Runtime compute changes are made on the Settings page.
  Assistant defaults: `ASSISTANT_DEFAULT_PROVIDER` (ollama),
  `ASSISTANT_DEFAULT_MODEL`, `ASSISTANT_TIMEOUT_SECONDS` (60),
  `ASSISTANT_MAX_TOOL_STEPS` (4), `ASSISTANT_HISTORY_LIMIT` (20),
  `ASSISTANT_SECRETS_PATH` (data/assistant_secrets.json) and the optional
  `ASSISTANT_API_KEY` environment override. Runtime provider changes are made
  on the Settings page; the key is stored server-side only.
- `frontend/.env.local` — `NEXT_PUBLIC_API_BASE_URL`.

Uploaded and generated files live in `backend/storage/datasets/`, trained ML
artifacts in `backend/storage/ml_artifacts/` and metadata in
`backend/data/workbench.db`. All are git-ignored — never commit datasets,
generated outputs, model artifacts or databases.

## Cleaning operations

| Category | Operations |
|---|---|
| Missing values | Fill missing values (numeric mean/median/zero, text/boolean mode, constant), drop rows with missing values, drop columns with missing values |
| Duplicates | Remove duplicate rows (`keep` first/last; all columns or selected columns) |
| Data types | Convert to string / integer / float / boolean / date / datetime; invalid policy `reject` (default) or `null` (invalid values counted and set to null) |
| Columns | Rename column, drop columns, reorder columns (full permutation) |
| Text | Trim whitespace, lowercase, uppercase, literal substring replace, empty strings to null |
| Numerical | Min-max normalization to [0, 1], standardize (z-score, population std `ddof=0`), clip to min/max |

Numeric details: nulls/NaN are preserved by transforms and replaced by fills;
constant columns min-max to `0.0` and standardize to `0.0` (with warnings);
non-finite values are rejected for scaling/standardization; integer columns are
promoted to `Float64` only when needed (e.g. non-integral fill value or clip
bound). Preview statistics (`rows`, `columns`, `missing_cells`,
`duplicate_rows`, schema changes) are computed exactly over the full dataset;
only the row sample tables are truncated to the preview limit.

## Tests & quality

```powershell
# Backend (from backend/, venv active)
python -m pytest -q
ruff check app tests

# Frontend (from frontend/)
npm run test      # Vitest + Testing Library
npm run typecheck
npm run lint
npm run build
```

GitHub Actions runs the backend (ruff + pytest) and frontend (typecheck, lint,
tests, build) jobs on every push and pull request; GPU tests skip automatically
on CI runners without a GPU.

The backend test suite (306 tests) covers storage/preview/profiling, every
cleaning transformation (deterministic numeric/count assertions), operation
validation and ordering, preview aggregates vs sample truncation, pipeline
persistence, atomic apply, failure cleanup and the cleaning HTTP endpoints, ML
config validation, splitting/stratification reproducibility, train-only
preprocessing (leakage proofs), every classification/regression algorithm,
metric edge cases, comparison ranking, artifact persistence/corruption
handling, failed-model isolation, training budgets and the full ML HTTP
workflow (classification + regression) end to end, plus compute hardware
detection, backend resolution and fallback, GPU/CPU numerical consistency,
benchmark measurement, compute settings persistence and per-model backend
recording. GPU-specific tests skip automatically when the hardware or libraries
are unavailable.

## API summary

| Endpoint | Description |
|---|---|
| `GET /api/v1/health` | Health + version |
| `GET /api/v1/datasets` | List datasets (newest first, incl. provenance ids) |
| `POST /api/v1/datasets/upload` | Upload CSV → 201 with metadata |
| `GET /api/v1/datasets/{id}` | Dataset detail incl. schema and provenance |
| `GET /api/v1/datasets/{id}/preview?offset=0&limit=25` | Paginated preview |
| `GET /api/v1/datasets/{id}/download` | Download the stored/generated CSV as attachment |
| `GET /api/v1/datasets/{id}/profile` | Overview + per-column statistics |
| `GET /api/v1/datasets/{id}/quality` | Missing values, duplicates, constants, high cardinality, IQR outlier candidates (each with methodology) |
| `GET /api/v1/datasets/{id}/columns/{name}/distribution?bins=20&top_n=15` | Histogram / frequency table / monthly counts |
| `GET /api/v1/datasets/{id}/correlations` | Pearson + Spearman matrices over numeric columns |
| `GET /api/v1/cleaning/operations` | Operation catalog (categories, fields, defaults, notes) |
| `POST /api/v1/datasets/{id}/cleaning/validate` | Progressive validation of an ordered pipeline (`200` with per-operation statuses) |
| `POST /api/v1/datasets/{id}/cleaning/preview?preview_limit=20` | Execute in memory; exact full-dataset aggregates + limited samples + changes |
| `POST /api/v1/datasets/{id}/cleaning/apply` | Execute and persist a new cleaned dataset + pipeline (`422` if invalid) |
| `GET /api/v1/datasets/{id}/cleaning/pipelines` | Stored pipeline runs for a source dataset |
| `GET /api/v1/cleaning/pipelines/{pipeline_id}` | One stored pipeline definition + result |
| `GET /api/v1/ml/catalog` | Algorithms, hyperparameters, metrics, defaults and limits per task |
| `POST /api/v1/ml/validate` | Validate a full experiment configuration against the dataset (`200` with errors/warnings/split preview) |
| `POST /api/v1/ml/experiments` | Create an experiment with model slots → 201 |
| `GET /api/v1/ml/experiments` | List experiments (newest first, with model counters) |
| `GET /api/v1/ml/experiments/{id}` | Experiment detail incl. config, split summary and model slots |
| `POST /api/v1/ml/experiments/{id}/run` | Queue background training → 202 (409 if already run/running) |
| `GET /api/v1/ml/experiments/{id}/status` | Lightweight progress: per-model states and finished counts |
| `GET /api/v1/ml/experiments/{id}/results?primary_metric` | Ranked comparison on the selected metric |
| `GET /api/v1/ml/experiments/{id}/predictions?model_id&page&page_size&only_incorrect` | Paginated held-out test predictions + stats |
| `GET /api/v1/ml/experiments/{id}/models/{model_id}` | Model detail incl. artifact availability |
| `POST /api/v1/ml/experiments/{id}/models/{model_id}/predict` | Inference on new rows with the saved pipeline |
| `GET /api/v1/compute/capabilities?refresh` | Detected CPU/GPU devices and acceleration backends |
| `GET /api/v1/compute/settings` | Compute preference and the backend it resolves to |
| `PUT /api/v1/compute/settings` | Persist `auto`/`cpu`/`gpu` + CPU fallback |
| `GET /api/v1/compute/benchmark-suites` | Available benchmark suites |
| `GET /api/v1/compute/benchmarks` | Benchmark history (newest first) |
| `POST /api/v1/compute/benchmarks/run` | Run a suite and persist results → 201 |
| `GET /api/v1/compute/benchmarks/{benchmark_id}` | One benchmark run with full results |
| `GET /api/v1/assistant/providers` | Supported LLM providers (never keys) |
| `GET /api/v1/assistant/settings` | Non-secret provider configuration + key status |
| `PUT /api/v1/assistant/settings` | Update provider/model/base URL/sampling; write-only API key |
| `POST /api/v1/assistant/providers/test` | Test a provider connection |
| `GET /api/v1/assistant/tools` | Tool catalog available to the assistant |
| `POST /api/v1/assistant/conversations` | Create a conversation (optional dataset context) |
| `GET /api/v1/assistant/conversations` | List conversations (newest activity first) |
| `GET /api/v1/assistant/conversations/{id}` | Conversation with paginated message history |
| `PATCH /api/v1/assistant/conversations/{id}` | Rename or change/clear dataset context |
| `DELETE /api/v1/assistant/conversations/{id}` | Delete a conversation and its messages |
| `POST /api/v1/assistant/conversations/{id}/messages` | Send a message → complete reply |
| `POST /api/v1/assistant/conversations/{id}/messages/stream` | SSE stream: meta/token/reset/tool_start/tool_result/done/error |

Upload rules: `.csv` only, ≤ 50 MiB (configurable), streamed with size
enforcement; stored under a server-generated UUID name (the client filename
is never used as a path); empty or unparsable files are rejected with a
typed error (`{detail, code}`).

Cleaning apply is atomic: the generated CSV is written to a temporary file,
fsynced and moved into place, inspected with the preview engine, then the
dataset row and succeeded pipeline row are inserted in one SQLite transaction.
On any failure, files are removed and a failed pipeline row is recorded without
registering a dataset.

## Project layout

```
frontend/   Next.js app (src/ for api client, hooks, components, routes)
backend/    FastAPI app (app/api, core, models, schemas, services, engines, repositories)
docs/       Architecture notes
```

Compute is isolated behind engine classes (`PreviewEngine`,
`PolarsDatasetProfiler`, `PolarsCleaningEngine`, `MLExperimentEngine`) that
return plain Pydantic models and know nothing about FastAPI. GPU support lives
in `app/engines/compute/` (hardware detection, capability probes, backend
resolution, CuPy ops, benchmarks) and is optional: the same code paths run on
CPU when no GPU backend exists.
