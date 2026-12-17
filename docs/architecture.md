# Architecture (v0.5 — machine learning laboratory)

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
| `app/services/` | Use-case orchestration: upload/storage/preview, profiling, cleaning validate/preview/apply, ML validation/training/results/predictions (`ml_service.py`, `ml_artifacts.py`) |
| `app/repositories/` | SQLite persistence of dataset metadata, cleaning pipelines and ML experiments/models (with in-place migration) |
| `app/models/` | Framework-independent domain dataclasses (`DatasetRecord`, `CleaningPipelineRecord`, `MLExperimentRecord`, `MLModelRecord`) |
| `app/engines/` | Compute engines: `preview.py`, `profiling/`, `cleaning/`, `ml/` |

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
(`dataworkbench.cleaning`) records validation/preview/apply summaries and
failures without logging row data.

## Pipeline storage

SQLite tables (created/migrated on startup in `DatasetRepository.init`):

- `datasets` — existing metadata plus nullable `source_dataset_id` and
  `source_pipeline_id` (migrated in place with `ALTER TABLE` if absent).
- `cleaning_pipelines` — `id`, `source_dataset_id`, `operations_json`,
  `status`, `created_at`, `executed_at`, `result_dataset_id`, `error`, with
  index `(source_dataset_id, created_at DESC)` for history queries.

## Frontend layers

- `src/lib/api/` — typed client (`apiGet`, `apiPost`, XHR upload, `apiUrl`),
  types mirroring backend schemas, dataset/profiling/cleaning API functions
  (`cleaning.ts`), download URL helper.
- `src/lib/hooks/` — TanStack Query hooks (`use-datasets`, `use-profiling`,
  `use-cleaning`: operations catalog, validation/preview/apply mutations,
  pipeline history).
- `src/lib/cleaning.ts` — pure UI helpers: editable-operation creation,
  payload sanitisation, lightweight schema projection fallback, config
  descriptions.
- `src/components/ui/` — shadcn-style primitives (Button, Card, Badge, Input, Skeleton).
- `src/components/layout/` — AppShell, Sidebar (Overview, Datasets, Analysis,
  Cleaning; ML Lab/Settings marked Soon), Topbar breadcrumbs, PageHeader.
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
- `src/app/` — routes: `/` (Overview), `/datasets`, `/datasets/new`,
  `/datasets/[id]` (Clean dataset, Download CSV, provenance banner),
  `/datasets/[id]/cleaning` (Cleaning Studio workspace), `/analysis`,
  `/datasets/[id]/analysis`, `/cleaning` (dataset picker).

Design tokens ("Scientific Workspace · Premium Light") live in
`src/app/globals.css` as Tailwind v4 `@theme` variables. Placeholder modules
(ML Lab, Settings) are shown disabled with a "Soon" badge — there are no
placeholder pages or fake functionality.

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

Errors: `{"detail": "...", "code": "..."}` with proper HTTP statuses
(404 / 413 / 415 / 422 / 500). OpenAPI docs at `/docs` when the backend runs.
