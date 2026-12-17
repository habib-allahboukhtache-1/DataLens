# Architecture (v0.1 — foundation milestone)

## Overview

```
data-workbench/
├── frontend/   Next.js 15 (App Router) · TypeScript · Tailwind CSS v4
│               shadcn-style components · TanStack Query · Apache ECharts (installed, unused yet)
├── backend/    FastAPI · Pydantic v2 · Polars · SQLite (stdlib sqlite3)
├── docs/
├── README.md
└── .env.example
```

## Backend layers

| Layer | Responsibility |
|---|---|
| `app/api/` | HTTP routes only; thin controllers delegating to services |
| `app/core/` | Settings (env), logging, error handling (`ApiError` → `{detail, code}`) |
| `app/schemas/` | Pydantic request/response models |
| `app/services/` | Use-case orchestration: upload validation, storage, preview |
| `app/repositories/` | SQLite persistence of dataset metadata |
| `app/models/` | Framework-independent domain dataclasses |
| `app/engines/` | Compute engines behind a `PreviewEngine` protocol |

Upload invariants (see `services/storage.py` / `dataset_service.py`):

- Client filename is **never** used as a storage path — files are stored as
  `<uuid4>.csv` inside `backend/storage/datasets/`; resolved paths are
  verified to stay in that directory (path-traversal safe).
- Size is enforced **while streaming** (50 MiB default), extension must be
  `.csv`, empty/unparsable files are rejected and the partial file deleted.
- Originals are never modified. Metadata (filename, size, rows, columns,
  inferred dtypes, timestamp) lives in SQLite (`backend/data/workbench.db`).

## GPU readiness (no GPU deps installed yet)

Data-processing work goes through the `PreviewEngine` protocol
(`inspect` / `preview`). The CPU implementation is `PolarsPreviewEngine`
(lazy `scan_csv`, slice-before-collect). A future cuDF/RAPIDS engine can
implement the same protocol and be selected in `main.py` without touching
routes, services, or the frontend. No CUDA/RAPIDS packages are installed.

## Frontend layers

- `src/lib/api/` — typed client + types mirroring backend schemas (no UI).
- `src/lib/hooks/` — TanStack Query hooks (datasets, preview, upload, health).
- `src/components/ui/` — shadcn-style primitives (Button, Card, Badge, Input, Skeleton).
- `src/components/layout/` — AppShell, Sidebar, Topbar, PageHeader.
- `src/components/datasets/` — DatasetList, UploadDropzone, PreviewTable (presentational).
- `src/components/feedback/` — Empty/Error/Loading states.
- `src/app/` — routes: `/` (Overview), `/datasets`, `/datasets/new`, `/datasets/[id]`.

Design tokens ("Scientific Workspace · Premium Light") live in
`src/app/globals.css` as Tailwind v4 `@theme` variables. Future modules
(Analysis, ML Lab, Settings) are shown disabled with a "Soon" badge —
there are no placeholder pages or fake functionality.

## API (versioned)

| Endpoint | Description |
|---|---|
| `GET /api/v1/health` | Liveness + version |
| `GET /api/v1/datasets` | List datasets (newest first) |
| `POST /api/v1/datasets/upload` | Upload a CSV (multipart `file`) → 201 |
| `GET /api/v1/datasets/{dataset_id}` | Detail incl. columns/dtypes |
| `GET /api/v1/datasets/{dataset_id}/preview?offset&limit` | Paginated preview |

Errors: `{"detail": "...", "code": "..."}` with proper HTTP statuses
(404 / 413 / 415 / 422 / 500). OpenAPI docs at `/docs` when the backend runs.
