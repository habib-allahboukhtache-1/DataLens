# DataLens

**A self-hosted data science workspace** - upload CSVs, profile and clean them, train and compare
ML models, benchmark your hardware, and chat with a dataset-aware AI assistant that answers only
from real computations.

**Live demo:** <https://dataworkbench-frontend.onrender.com> · **Source:** <https://github.com/habib-allahboukhtache-1/DataLens>

> The demo runs on Render's free tier: the first visit can take ~50 s (cold start) and its data
> resets when the service restarts - it is a demo, not storage.

![AI Assistant grounded in real tool calls](docs/screenshots/ai-assistant.png)

<p>
  <img alt="Next.js 15" src="https://img.shields.io/badge/Next.js-15-black">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-strict-3178c6">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-Python_3.13-009688">
  <img alt="Polars" src="https://img.shields.io/badge/Polars-CPU_engine-cd792c">
  <img alt="scikit-learn" src="https://img.shields.io/badge/scikit--learn-ML-f7931e">
  <img alt="SQLite or PostgreSQL" src="https://img.shields.io/badge/SQLite%20%7C%20PostgreSQL-supported-336791">
  <img alt="Docker" src="https://img.shields.io/badge/Docker-compose-2496ed">
  <img alt="Optional GPU" src="https://img.shields.io/badge/GPU-optional_(CUDA)-76b900">
</p>

---

## Why DataLens

Most "data science" demos stop at a notebook or a static dashboard. DataLens is a complete,
deployable application where every number you see is computed by a real engine:

- **Real statistics**, not samples: profiling, quality indicators, exact distributions and
  Pearson/Spearman correlations over the full stored dataset.
- **No train/test leakage**: preprocessing is fitted inside each model pipeline on the training
  split only (proven by tests).
- **Honest UI**: metrics are labelled as held-out test results, best models are "best for *this*
  metric only", and progress comes from finished work - never simulated.
- **An AI assistant you can audit**: it can only call 15 validated, read-only tools that delegate
  to the same services the UI uses. It cannot run SQL, Python or touch the filesystem, and it can
  never apply a change on its own.
- **Multi-user and two databases**: isolated accounts, SQLite for a single machine or PostgreSQL
  for managed/cloud storage.

## Features

### Datasets & profiling
- CSV upload with streamed size limits, UUID storage names and path-traversal protection.
- Paginated preview, schema inspection, download/export.
- Column statistics (numeric, boolean, datetime, categorical), missing values, duplicates,
  constant and high-cardinality columns, IQR outlier candidates.
- Histograms, frequency tables, monthly time counts and pairwise-complete correlation matrices.

### Cleaning Studio
- 16 validated operations (missing values, duplicates, type conversion, columns, text, numerical
  scaling/clipping) applied in order with stateful validation against the real intermediate data.
- Exact full-dataset preview aggregates plus limited row samples; nothing is saved by a preview.
- Atomic apply that creates a **new derived dataset** with provenance (source dataset + pipeline
  definition) - the original file is never modified.

### ML Laboratory
- Classification (Logistic Regression, Decision Tree, Random Forest, KNN, SVC, XGBoost) and
  regression (Linear, Ridge, Decision Tree, Random Forest, KNN, SVR, XGBoost).
- Reproducible train/test split (stratified where valid), train-only imputation/scaling/one-hot.
- Accuracy, precision/recall/F1 (macro + weighted), confusion matrix, classification report;
  MAE/MSE/RMSE/R² (null when undefined) for regression.
- Comparison ranked by a user-selected metric, paginated predictions with probabilities or
  residuals, and saved models that can score new rows.

### Compute & benchmarks
- CPU always; optional GPU (CUDA-enabled XGBoost and a CuPy Pearson kernel) detected at runtime.
- Per-model backend recording - the UI shows whether a model actually ran on CPU or GPU.
- Reproducible benchmark suites (warm-up, synchronized GPU timing, trials, median + IQR,
  transfer/compute separation) with persisted history. See [docs/benchmarks.md](docs/benchmarks.md).

### AI Assistant
- Providers: OpenAI-compatible endpoints, Ollama (local), Google Gemini.
- Streaming answers, tool activity, persistent conversations per account, recommendation cards
  that hand validated operations to the Cleaning Studio for review.
- Keys stay server-side; API never returns them.

### Platform
- Multi-user accounts (admin + members) with Argon2id hashing, HttpOnly sessions, login rate
  limiting and CSRF origin checks; every account only sees its own data.
- SQLite by default, PostgreSQL via `DATABASE_URL` (with a tested migration tool).
- Backup/restore with checksummed archives, readiness health checks, Docker Compose, CI.

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI["Next.js UI<br/>(React 19, TanStack Query, ECharts)"]
    end
    subgraph Frontend["frontend :3000"]
        Next["Next.js server<br/>+ /api proxy"]
    end
    subgraph Backend["backend :8000"]
        FastAPI["FastAPI routes"]
        Services["Services<br/>dataset · profiling · cleaning · ML · compute · assistant · auth"]
        Engines["Engines (pure compute)<br/>Polars · DuckDB · scikit-learn · XGBoost · CuPy"]
        FastAPI --> Services --> Engines
    end
    DB[("SQLite or PostgreSQL")]
    Files[("storage/<br/>datasets · ML artifacts · secrets")]
    LLM["LLM provider<br/>Ollama · OpenAI-compatible · Gemini"]

    UI --> Next --> FastAPI
    Services --> DB
    Services --> Files
    Services -->|"validated tools only"| LLM
```

- The **engines** are framework-free compute modules returning Pydantic models; services
  orchestrate use cases; routes are thin.
- The **frontend proxies `/api`** in production so session cookies stay first-party.
- The **assistant** sends compact context plus a tool catalog to the provider; tool calls are
  parsed defensively and re-validated against Pydantic schemas before touching any service.

More: [docs/architecture.md](docs/architecture.md).

## Screenshots

| | |
|---|---|
| ![Sign-in](docs/screenshots/auth-setup.png) **First-run account setup** (admin, then members) | ![Datasets](docs/screenshots/datasets.png) **Datasets** with derived-data provenance |
| ![Dataset detail](docs/screenshots/dataset-detail.png) **Dataset detail** - schema, metadata, paginated preview | ![Analysis overview](docs/screenshots/analysis-overview.png) **Analysis** - real column statistics |
| ![Quality](docs/screenshots/analysis-quality.png) **Data quality** - missing, duplicates, constants, outliers | ![Cleaning preview](docs/screenshots/cleaning-preview.png) **Cleaning Studio** - exact preview before applying |
| ![ML results](docs/screenshots/ml-results-overview.png) **ML results** - best model for the chosen metric | ![ML comparison](docs/screenshots/ml-comparison.png) **Model comparison** - ranked by metric |
| ![Confusion matrix](docs/screenshots/ml-confusion-matrix.png) **Confusion matrix** - heatmap + accessible table | ![Predictions](docs/screenshots/ml-predictions.png) **Predictions** - paginated, filterable |
| ![Benchmarks](docs/screenshots/benchmarks.png) **CPU vs GPU benchmarks** - measured, not estimated | ![Settings](docs/screenshots/compute-settings.png) **Settings** - compute + assistant provider |
| ![Mobile](docs/screenshots/mobile-datasets.png) **Responsive** - mobile layout | |

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4, shadcn-style primitives, TanStack Query, Apache ECharts |
| Backend | Python 3.13, FastAPI, Pydantic v2, Polars, DuckDB, scikit-learn, XGBoost, NumPy, Joblib, httpx, argon2-cffi |
| Database | SQLite (default, WAL) or PostgreSQL (`DATABASE_URL`) |
| AI | Ollama · OpenAI-compatible HTTP · Google Gemini (provider-neutral tool protocol) |
| Compute | CPU always; optional NVIDIA CUDA (XGBoost CUDA, CuPy) |
| Infra | Docker Compose, Caddy (optional), GitHub Actions CI |
| Tests | pytest (backend) · Vitest + Testing Library (frontend) |

## Quick start

Prerequisites: Python ≥ 3.11, Node.js ≥ 20.

```powershell
# Backend
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

Open <http://localhost:3000>, create the admin account on first visit, then upload
[`examples/demo-churn.csv`](examples/demo-churn.csv) to explore every feature.

Optional AI assistant: configure a provider in **Settings** (a local
[Ollama](https://ollama.com) model such as `qwen3:8b` needs no API key).

## Docker

```powershell
docker compose up --build -d      # http://localhost:3000
docker compose down              # keeps the data volume
```

Production-style stack with HTTPS reverse proxy: `docker-compose.prod.yml` +
`deploy/Caddyfile`. See [docs/deployment.md](docs/deployment.md).

## Testing

```powershell
# Backend (from backend/)
python -m pytest -q       # 454 tests (SQLite + PostgreSQL when TEST_DATABASE_ADMIN_URL is set)
ruff check app tests scripts

# Frontend (from frontend/)
npm run test              # 36 Vitest tests
npm run typecheck
npm run lint
npm run build
```

The backend suite covers storage/preview/profiling, every cleaning transformation, ML validation,
leakage proofs, every algorithm, metrics edge cases, artifacts, compute detection/GPU-CPU
consistency, the full assistant stack (providers, tools, orchestrator, API), authentication,
multi-user isolation, security hardening, health readiness, backup/restore, PostgreSQL and a
complete end-to-end user journey with restart persistence. GPU tests skip automatically without
hardware. See [docs/testing.md](docs/testing.md).

## Documentation

| Document | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | System, engine and storage design |
| [docs/security.md](docs/security.md) | Authentication, secrets, API and AI security |
| [docs/deployment.md](docs/deployment.md) | Production setup, Docker, PostgreSQL, backups |
| [docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md) | Free public demo on Render (no card) |
| [docs/DEPLOYMENT_FROM_ZERO.md](docs/DEPLOYMENT_FROM_ZERO.md) | This PC + Cloudflare tunnel, no card |
| [docs/ZERO_COST_AND_SECURITY.md](docs/ZERO_COST_AND_SECURITY.md) | Free-tier limits and financial guardrails |
| [docs/testing.md](docs/testing.md) | Test commands, suites, CI behavior |
| [docs/gpu-setup.md](docs/gpu-setup.md) | Optional CUDA stack and troubleshooting |
| [docs/benchmarks.md](docs/benchmarks.md) | Measured CPU vs GPU results |
| [docs/assistant-plan.md](docs/assistant-plan.md) | AI assistant design |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Common problems and fixes |

## Design principles

1. **The engine is the source of truth.** The UI never computes or invents statistics.
2. **Nothing destructive without a new dataset.** Cleaning always produces a derived dataset.
3. **Leakage is a bug.** Preprocessing is fitted inside the training split only.
4. **The LLM is untrusted.** Tools are validated backend-side; permissions are never model-decided.
5. **Honest defaults.** CPU works everywhere, GPU is optional, and the app says which one ran.

## License

MIT - see [LICENSE](LICENSE).
