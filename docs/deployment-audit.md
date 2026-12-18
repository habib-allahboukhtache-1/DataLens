# Deployment audit (zero-cost master task)

Audit before the deployment-preparation changes, at commit `ba3b895`
(Phase 8). Classification: **critical blocker**, **high**, **medium**, **low**,
**already correct**.

## Repository and configuration

| Area | State | Class |
|---|---|---|
| Backend Dockerfile | Multi-stage-free, non-root `appuser`, healthcheck, `/data` volume | Already correct (ARM64 build verified later) |
| Frontend Dockerfile | Multi-stage build, `next start`; runs as root inside the runner | Low (no volume/secrets access; document) |
| docker-compose.yml (dev) | Publishes 3000/8000; fine for local use | Already correct |
| Production compose | **Missing** | Critical → added `docker-compose.prod.yml` (Caddy, no public backend/frontend ports) |
| Caddyfile | **Missing** | Critical → added `deploy/Caddyfile` |
| .env.production.example | Present but for the old compose | Medium → rewritten |
| docs/deployment.md | Present, general | Already correct (zero-cost manual added separately) |
| docs/DEPLOYMENT_FROM_ZERO.md | **Missing** | Critical → added |
| docs/ZERO_COST_AND_SECURITY.md | **Missing** | High → added |
| docs/TROUBLESHOOTING.md | **Missing** | High → added |
| GitHub Actions CI | Present, never executed on GitHub | Medium (external) |
| Server bootstrap/update scripts | **Missing** | Medium → added `deploy/bootstrap-ubuntu.sh`, `deploy/duckdns-update.sh` |
| ARM64 verification script | **Missing** | Medium → added `scripts/verify-arm64.ps1` |

## Dependencies and ARM64

| Area | State | Class |
|---|---|---|
| Native Python deps (polars, duckdb, numpy, scipy, scikit-learn, xgboost, argon2-cffi, pydantic-core) | aarch64 wheels resolve on Linux ARM64 (verified in an arm64 container) | Already correct |
| CUDA/GPU extras | Optional (`gpu` extra); never required on the VM | Already correct |
| Node/Next.js | Multi-arch official image | Already correct |
| Model artifacts (joblib) | CPU-pinned XGBoost artifacts; portable across arch | Already correct |

## Security

| Area | State | Class |
|---|---|---|
| Authentication | Owner auth with Argon2id, HttpOnly sessions, rate limiting, CSRF origin check | Already correct |
| Secrets | Key server-side only, excluded from serialization; no secrets committed | Already correct |
| Provider URLs | Validated (http/https, metadata/link-local blocked) | Already correct |
| **Gemini API key in URL** | Key was passed as `?key=` → httpx logs URLs at INFO → key could leak into logs | **High → fixed** (now `x-goog-api-key` header) |
| JSON body limit / trusted hosts / request ids | Implemented in Phase 8 | Already correct |
| Uploads and storage paths | UUID names, traversal checks, streamed size caps | Already correct |
| Frontend exposure | No keys in `NEXT_PUBLIC_*` variables | Already correct |

## Application reliability

| Area | State | Class |
|---|---|---|
| Health checks | Readiness with required/informational components | Already correct |
| Migrations | Idempotent in place, WAL, busy timeout | Already correct |
| Backup/restore | Verified service + CLI + tests | Already correct |
| Persistence | `/data` volume; verified across container restarts | Already correct |
| Long-running ML jobs | In-process background tasks (single instance) | Medium (documented) |
| SQLite scaling | Single backend instance only | Medium (documented) |

## Gemini integration

| Area | State | Class |
|---|---|---|
| Provider implementation (generateContent / SSE streaming) | Implemented, mocked tests | Already correct |
| Live API verification | Requires a key you must supply | High (external, pending) |
| Stale default model id | `gemini-2.0-flash` hardcoded as a suggestion | Medium → removed; model is user-selected |

## Preserve (do not touch)

Dataset storage and metadata, cleaning semantics, ML experiment/artifact
schemas, compute detection, assistant provider abstraction/tools/orchestrator,
design system and existing pages.

## Deployment blockers after this task

- External/manual only: create the Oracle VM, DuckDNS name, Gemini key, run
  the server steps. Repository-side blockers: none.
