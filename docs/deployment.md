# Deployment guide

> For a complete zero-cost, step-by-step deployment see
> [DEPLOY_RENDER.md](DEPLOY_RENDER.md) (Render demo, no card) or
> [DEPLOYMENT_FROM_ZERO.md](DEPLOYMENT_FROM_ZERO.md) (this PC + tunnel, no
> card). This document is the general reference.

> **Renaming note (DataWorkbench → DataLens):** Docker volumes created by older
> versions are named `dataworkbench-*`; the compose projects now create
> `datalens-*` volumes, so an existing installation would start with an empty
> `/data`. Migrate once (example for the public stack) before starting:
>
> ```powershell
> docker volume create datalens-public_datalens-data
> docker run --rm -v dataworkbench-public_dataworkbench-data:/from -v datalens-public_datalens-data:/to alpine sh -c "cp -a /from/. /to/"
> ```
>
> `docker volume ls` shows the exact existing names. Skip this if you have no
> data to keep (a fresh install simply shows the first-run setup).

DataLens deploys as two services plus persistent storage:

```
browser ──► frontend (Next.js, :3000) ──proxy /api/*──► backend (FastAPI, :8000)
                                                          │
                                                          ▼
                                              persistent volume /data
                                        (SQLite DB, datasets, ML artifacts,
                                         assistant secrets, Parquet cache)
```

The frontend proxies `/api/*` to `BACKEND_INTERNAL_URL`, so browser traffic is
same-origin and session cookies stay first-party. Direct frontend→backend
access still works for development (`NEXT_PUBLIC_API_BASE_URL`).

## SQLite: when it is appropriate

SQLite is used deliberately and is appropriate for **one backend instance**
with a persistent local disk (Docker volume, VM disk, managed volume):

- small team / single user, modest write concurrency (uploads, experiments);
- the database, datasets and artifacts must survive restarts and rebuilds.

SQLite is **not** automatically suitable for:

- multiple backend replicas behind a load balancer (sessions, rate limiting,
  caches and writes assume one instance);
- ephemeral container filesystems (data would vanish on redeploy);
- network filesystems with unreliable locking.

PostgreSQL becomes necessary when you need several backend replicas, stronger
concurrent writes, external managed backups, or when the host has no
persistent disk (e.g. a free PaaS web service). PostgreSQL is supported through
`DATABASE_URL` (see below).

## PostgreSQL (optional)

Set `DATABASE_URL` and the application uses PostgreSQL instead of the SQLite
file:

```
DATABASE_URL=postgresql://user:password@host:5432/datalens
```

- Install the driver with `pip install -e ".[postgres]"` (the Docker image
  already includes it).
- Tables are created/migrated automatically at startup, exactly like SQLite.
- Free managed options: Render Postgres (free plan - check its current limits
  in your dashboard) or Supabase Postgres (free plan; you already have a
  project). Both persist independently of the web service, so restarts no
  longer wipe accounts or data.
- Migrate existing SQLite data (application stopped):

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\migrate_to_postgres.py --target-url "postgresql://user:password@host:5432/datalens"
```

The source SQLite file is only read, never modified; the target must be empty.
Dataset and artifact files stay in `DATASETS_DIR` / `ML_ARTIFACTS_DIR`, so keep
pointing the deployment at the same directories (or copy them).

- Backups for PostgreSQL use the provider's snapshots or `pg_dump`:
  `pg_dump "$env:DATABASE_URL" -Fc -f datalens.dump` and restore with
  `pg_restore -d "$env:DATABASE_URL" datalens.dump`. The in-app `backup.py`
  archive tool only applies to SQLite and refuses PostgreSQL explicitly.

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `DATA_DIR` | `backend/data` | Base data directory |
| `DATABASE_PATH` | `DATA_DIR/workbench.db` | SQLite database file |
| `DATASETS_DIR` | `backend/storage/datasets` | Uploaded/generated CSVs |
| `ML_ARTIFACTS_DIR` | `backend/storage/ml_artifacts` | Model pipelines + predictions |
| `DATASET_CACHE_DIR` | `backend/storage/cache` | Parquet read cache (disposable) |
| `DATASET_CACHE_ENABLED` | `true` | Toggle the read cache |
| `ASSISTANT_SECRETS_PATH` | `backend/data/assistant_secrets.json` | Provider API key store |
| `ASSISTANT_API_KEY` | – | Env override for the provider key |
| `MAX_UPLOAD_BYTES` | `52428800` | CSV upload cap |
| `MAX_JSON_BODY_BYTES` | `2097152` | JSON request cap |
| `CORS_ORIGINS` | localhost dev origins | Allowed browser origins (+ CSRF origin check) |
| `TRUSTED_HOSTS` | `*` | Host header allow-list |
| `AUTH_REQUIRED` | `true` | Owner login required |
| `AUTH_COOKIE_SECURE` | `null` (secure unless DEBUG) | Secure cookie flag |
| `AUTH_SESSION_TTL_HOURS` | `168` | Session lifetime |
| `AUTH_MAX_LOGIN_ATTEMPTS` / `AUTH_LOGIN_WINDOW_SECONDS` | `5` / `900` | Login rate limit |
| `COMPUTE_BACKEND` | `auto` | `auto`/`cpu`/`gpu` default (UI overrides) |
| `COMPUTE_FALLBACK_TO_CPU` | `true` | GPU failure fallback |
| `GPU_MIN_ROWS` | `20000` | Auto mode CPU threshold |
| `ASSISTANT_DEFAULT_PROVIDER` / `ASSISTANT_DEFAULT_MODEL` | `ollama` / – | Assistant defaults (UI overrides) |
| `ASSISTANT_TIMEOUT_SECONDS` | `60` | Provider request timeout |
| `ASSISTANT_ALLOW_PRIVATE_PROVIDER_URLS` | `true` | Allow localhost provider URLs |
| `NEXT_PUBLIC_API_BASE_URL` | `http://127.0.0.1:8000` | Frontend → backend base URL (build time) |
| `BACKEND_INTERNAL_URL` | – | Enables the Next.js `/api` proxy (build time) |

See `backend/.env.example`, `frontend/.env.example` and
`.env.production.example`.

## Local (without Docker)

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

Open <http://localhost:3000> and create the owner account on first visit.
For direct cross-origin API access use `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`
in `frontend/.env.local` (use `localhost`, not `127.0.0.1`, so the session
cookie is first-party).

## Docker

```powershell
docker compose up --build -d
# first visit: http://localhost:3000 → create owner account
docker compose ps          # both services healthy
docker compose logs -f
docker compose down        # keeps the data volume
```

Rebuilding images (`docker compose build`) or recreating containers never
touches the `datalens-data` volume. To copy the env file:

```powershell
Copy-Item .env.production.example .env
```

For a public deployment set at minimum:

```
CORS_ORIGINS=https://your-domain.example
TRUSTED_HOSTS=your-domain.example
AUTH_COOKIE_SECURE=true
```

and front the stack with a TLS-terminating proxy.

## First-run and HTTPS

1. Deploy with `AUTH_REQUIRED=true`.
2. Open the app: it asks to create the owner account (no default credentials).
3. Put a reverse proxy in front for TLS. Example (Caddy):

```
your-domain.example {
    reverse_proxy 127.0.0.1:3000
}
```

The browser only talks to the frontend origin; the frontend proxies API calls
to the backend service. Set `AUTH_COOKIE_SECURE=true` and
`CORS_ORIGINS=https://your-domain.example` when serving HTTPS.

## Database initialization and migrations

The schema is created and migrated in place on startup (idempotent
`CREATE TABLE IF NOT EXISTS` plus guarded `ALTER TABLE` migrations per
repository). There is no separate migration command; simply start the new
version against the existing volume. Existing datasets, experiments,
conversations and settings are preserved - **take a backup before upgrading**.

## Backups and restore

Every persistent thing lives under the data volume (`/data` in Docker):
`workbench.db`, `datasets/`, `ml_artifacts/`, `assistant_secrets.json`. The
Parquet cache is disposable and excluded.

```powershell
# Stop writes (recommended) then create a verified archive
cd backend
.\.venv\Scripts\python.exe scripts\backup.py --output C:\backups
# Optional: --exclude-secrets to omit the API key file

# Restore into a directory (application stopped)
.\.venv\Scripts\python.exe scripts\restore.py C:\backups\datalens-backup-<stamp>.zip --target C:\restored
# --force overwrites an existing database in the target
```

The archive is a ZIP with a `manifest.json` (per-file SHA-256), a consistent
SQLite snapshot (`VACUUM INTO`), the datasets, the ML artifacts and (optionally)
the secrets file. Restores verify every checksum before writing anything.

With Docker, run the scripts inside the backend container or copy the volume
out:

```powershell
docker compose exec backend python scripts/backup.py --output /data/backups
docker compose cp backend:/data/backups ./backups
```

## Update and rollback

1. `git pull` (or deploy the new image).
2. Create a backup.
3. `docker compose up --build -d` - migrations run at startup.
4. Verify `/api/v1/health` and the UI.
5. Rollback: deploy the previous image/commit and restore the backup if a
   migration is incompatible (`docker compose down`, restore, `up`).

## Health checks

`GET /api/v1/health` returns `status: ok` (200) with component checks
(`database`, `storage` required; `gpu`, `assistant_provider` informational), or
503 with `status: degraded` when the database or storage fails. Docker
healthchecks use it; a missing GPU or unconfigured LLM never marks the app
unhealthy.

## GPU deployments

The Docker image is CPU-only. GPU acceleration needs the `gpu` extra on a host
with an NVIDIA GPU (Linux hosts can use the NVIDIA Container Toolkit; Windows
containers cannot use the GPU). See [gpu-setup.md](gpu-setup.md).

## Operational limits

- File uploads: 50 MiB CSV by default (raise `MAX_UPLOAD_BYTES` with care).
- ML training is CPU/GPU-bound and runs inside the backend process
  (background task); long experiments occupy the single instance.
- The AI assistant needs an external or local LLM provider; everything else
  works without one.
- Single backend instance only (see the SQLite section).

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Redirected to the sign-in screen in a loop | Cookies cross-site: use the same hostname (`localhost`) or the frontend proxy, and `AUTH_COOKIE_SECURE=false` on plain HTTP |
| `database is locked` | Another process holds the DB, or the volume is on an unreliable filesystem; WAL + busy timeout are configured |
| Login returns 429 | Too many failed attempts; wait for the rate-limit window |
| Assistant answers "provider not configured" | Set provider/model (and key) on the Settings page |
| GPU option disabled | No CUDA-enabled XGBoost/CuPy installed (install the `gpu` extra) |
| 401 from the API in a script | Sign in first and send the `dw_session` cookie, or set `AUTH_REQUIRED=false` for local-only use |
