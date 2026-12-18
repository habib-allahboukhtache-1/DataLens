# Phase 8 audit — production readiness

Audit at commit `2fb1244` (160 commits), clean working tree. Findings are based
on inspecting the actual repository, not on earlier summaries.

## Repository state (verified)

- Backend: FastAPI · Polars · DuckDB · scikit-learn · XGBoost · SQLite, with
  engines for preview, profiling, cleaning, ML, compute and the assistant.
  Dependencies in `backend/pyproject.toml`; dev extra for pytest/httpx/ruff.
- Frontend: Next.js 15 · React 19 · TypeScript · Tailwind v4 · TanStack Query ·
  ECharts, with routes for datasets, analysis, cleaning, ML, assistant,
  benchmarks and settings.
- Persistence: SQLite (`backend/data/workbench.db`) plus dataset CSVs,
  cleaning outputs, ML artifacts and the assistant secrets file under
  `backend/storage/` and `backend/data/` — all git-ignored.
- No CI configuration, no Dockerfiles, no frontend test runner.
- No tracked secrets: only `.env.example` files; the `sk-…` strings in the repo
  are test fixtures.

## Critical issues

1. **No authentication or authorization.** Every API is open; conversations,
   datasets, experiments and artifacts are readable by anyone who can reach
   the port. Deployment blocker.
2. **No containerized deployment or CI.** Nothing reproducible ships the app.
3. **Provider base URLs are user-configurable without validation** beyond
   `httpx` parsing: a `file://` or link-local/metadata URL is not rejected
   (SSRF surface for the assistant provider settings).

## High-priority issues

4. Health endpoint only reports liveness; it does not check the database or
   storage, and there is no readiness separation for optional GPU/LLM
   backends.
5. SQLite connections: only some repositories set pragmas; no WAL or busy
   timeout, so concurrent writes can raise `database is locked` under load.
6. No request identifiers or per-request timing in logs; the unhandled-error
   handler already hides tracebacks from clients.
7. No JSON request body size limit (uploads are capped, JSON APIs are not).
8. No trusted-host configuration; CORS origins are configurable but default
   to dev values.
9. No frontend automated tests; the browser QA harness is not committed.
10. No backup/restore tooling for the database + artifact directories.
11. Assistant conversation history is sent in full up to a limit (no
    summarization) and the secrets file relies on Windows profile ACLs.

## Medium-priority improvements

12. Long-running ML training runs in-process via background tasks (documented
    limitation; a worker queue is out of scope for a single-instance app).
13. Benchmark runs execute synchronously inside the request.
14. Gemini provider is only mocked in tests; OpenAI-compatible support was
    verified against Ollama, not OpenAI.
15. The dataset read cache and profiling caches are per-process (fine for a
    single instance).

## Existing functionality that must not be touched

- Dataset/derived-dataset storage format and metadata schema.
- Cleaning engine semantics, preview/apply behavior and provenance.
- ML experiment/model schemas, artifact layout and prediction semantics.
- Compute detection/resolution and benchmark persistence.
- Assistant provider abstraction, tool registry, orchestrator and SSE protocol.
- The Scientific Workspace design system and page structure.

## Deployment blockers to resolve in this phase

- Authentication + protected APIs + login UI.
- Docker images and compose with persistent volumes.
- Health/readiness checks.
- CI workflow.
- Security/deployment documentation.
