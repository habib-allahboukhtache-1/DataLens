# DataWorkbench

A data-science workspace for uploading datasets, profiling them, detecting
data-quality problems, running exploratory analysis and ML experiments, and
comparing models. The repository currently contains a working full-stack
application: upload CSV datasets, list and preview them, and open an analysis
workspace with real statistical profiling (column statistics, data-quality
indicators, distributions and correlations).

> Cleaning workflows and ML are **not** implemented yet — the architecture is
> deliberately modular so those engines can be added next. See
> [docs/architecture.md](docs/architecture.md).

## Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 (App Router), TypeScript, Tailwind CSS v4, shadcn-style components, TanStack Query, Apache ECharts |
| Backend | Python ≥3.11, FastAPI, Pydantic v2, Polars (CPU lazy scans), DuckDB (duplicate-row detection), SQLite |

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

App: <http://localhost:3000>

### Verify the flow

1. Open <http://localhost:3000> — the Overview shows real counts (0 at first).
2. **Upload CSV** → drop a `.csv` file → progress bar → redirected to the
   dataset detail page.
3. The detail page shows row/column counts, file info, the inferred schema,
   and a paginated data preview (25 rows per page).
4. The **Datasets** page lists every uploaded file with search and sorting.

## Configuration

Copy the `.env.example` files (never commit a real `.env`):

- `backend/.env` — port, CORS origins, data/database/storage paths, upload cap.
- `frontend/.env.local` — `NEXT_PUBLIC_API_BASE_URL`.

Uploaded files live in `backend/storage/datasets/` and metadata in
`backend/data/workbench.db`. Both are git-ignored — never commit datasets
or databases.

## Tests & quality

```powershell
# Backend (from backend/, venv active)
python -m pytest -q
ruff check app tests

# Frontend (from frontend/)
npm run typecheck
npm run lint
npm run build
```

## API summary

| Endpoint | Description |
|---|---|
| `GET /api/v1/health` | Health + version |
| `GET /api/v1/datasets` | List datasets |
| `POST /api/v1/datasets/upload` | Upload CSV → 201 with metadata |
| `GET /api/v1/datasets/{id}` | Dataset detail incl. schema |
| `GET /api/v1/datasets/{id}/preview?offset=0&limit=25` | Paginated preview |
| `GET /api/v1/datasets/{id}/profile` | Overview + per-column statistics |
| `GET /api/v1/datasets/{id}/quality` | Missing values, duplicates, constants, high cardinality, IQR outlier candidates (each with methodology) |
| `GET /api/v1/datasets/{id}/columns/{name}/distribution?bins=20&top_n=15` | Histogram / frequency table / monthly counts |
| `GET /api/v1/datasets/{id}/correlations` | Pearson + Spearman matrices over numeric columns |

Upload rules: `.csv` only, ≤ 50 MiB (configurable), streamed with size
enforcement; stored under a server-generated UUID name (the client filename
is never used as a path); empty or unparsable files are rejected with a
typed error (`{detail, code}`).

## Project layout

```
frontend/   Next.js app (see src/ for api client, hooks, components, routes)
backend/    FastAPI app (app/api, core, models, schemas, services, engines, repositories)
docs/       Architecture notes
```

Compute is isolated behind a `PreviewEngine` protocol (Polars/CPU today),
so a future GPU engine (cuDF/RAPIDS) can be introduced without changing the
API or UI. No GPU dependencies are installed in this milestone.
