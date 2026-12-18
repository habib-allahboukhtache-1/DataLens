# Testing

## Commands

```powershell
# Backend (from backend/, venv active)
python -m pytest -q            # full suite
python -m pytest tests/test_auth.py -q
ruff check app tests scripts

# Frontend (from frontend/)
npm run test                  # Vitest + Testing Library (jsdom)
npm run test:watch
npm run typecheck
npm run lint
npm run build
```

## Backend test architecture

`backend/tests/` uses pytest with shared fixtures in `conftest.py`:

- `client` - a FastAPI `TestClient` over an isolated temporary SQLite
  database, temporary dataset/artifact/cache directories and
  `auth_required=False` (authentication has its own suite).
- `ml_helpers.py` / `assistant_helpers.py` - deterministic frame builders,
  payload factories, a scripted `FakeProvider` (no network) and SSE parsing.

Suites (436 tests):

| Area | Files |
|---|---|
| Datasets/preview/storage | `test_datasets.py` |
| Profiling/quality/correlations | `test_profiling.py` |
| Cleaning engine and API | `test_cleaning_engine.py`, `test_cleaning_api.py` |
| ML validation/splitting/preprocessing/leakage | `test_ml_validation.py`, `test_ml_splitting_preprocessing.py` |
| ML algorithms, metrics, persistence, API, compute | `test_ml_algorithms.py`, `test_ml_metrics.py`, `test_ml_persistence.py`, `test_ml_api.py`, `test_ml_compute.py` |
| Compute detection/ops/benchmarks | `test_compute_engines.py`, `test_compute_api.py` |
| Assistant providers/tools/orchestrator/storage/API | `test_assistant_providers.py`, `test_assistant_tools.py`, `test_assistant_orchestrator.py`, `test_assistant_storage.py`, `test_assistant_api.py` |
| Authentication | `test_auth.py` |
| Security hardening | `test_security.py` |
| Health/readiness | `test_health.py` |
| Backup/restore | `test_backup.py` |
| Full journey (auth → upload → profile → clean → ML → assistant → restart) | `test_integration_journey.py` |

External LLM providers are always mocked in tests (`FakeProvider` or
`httpx.MockTransport`); no paid API or network is required.

### GPU tests

GPU-dependent tests are optional and skip automatically when the hardware or
libraries are missing (`pytest.importorskip("cupy")` plus a runtime
`ComputeUnavailableError` skip, and `skipif` for CUDA-XGBoost tests). CI never
needs an NVIDIA GPU; a machine with one runs the extra assertions.

## Frontend tests

Vitest + Testing Library run in jsdom (`vitest.config.mts`):

- `markdown.test.tsx` - safe markdown rendering (tables, code, no raw HTML,
  unsafe link rejection, recommendation delegation).
- `assistant-stream.test.ts` - SSE frame parsing and typed event dispatch.
- `auth-screen.test.tsx` - owner setup submission, client-side validation.
- `tool-activity.test.tsx` - running/ok/error tool states.
- `assistant.test.ts`, `compute.test.ts`, `ml.test.ts` - formatting and
  boundary helpers.

## End-to-end testing

- The committed E2E coverage is `test_integration_journey.py`: it drives the
  complete application through the HTTP API with authentication enabled and
  verifies persistence across an app restart.
- Browser-level QA (headless Chrome over CDP with a real local Ollama model and
  a deterministic stub provider) is used during development for the visual
  flows; the harness lives outside the repository.

## ARM64 verification

The deployment target is an ARM64 VM. From the repository root (needs Docker
Desktop with buildx/QEMU):

```powershell
powershell -File scripts/verify-arm64.ps1
# also start the emulated backend and wait for a healthy response:
powershell -File scripts/verify-arm64.ps1 -StartBackend
```

This builds both images for `linux/arm64` and (optionally) boots the backend
under emulation and checks `/api/v1/health`. Running the full pytest suite
inside ARM64 emulation is not practical (QEMU is orders of magnitude slower);
the suite runs natively on x86_64 and the VM builds the images natively.

## CI

`.github/workflows/ci.yml` runs on every push/PR:

- **Backend job**: Python 3.13, `pip install -e ".[dev]"`, `ruff check`, `pytest`.
- **Frontend job**: Node 22, `npm ci`, typecheck, lint, Vitest, production
  build.

No secrets are configured in CI; GPU tests skip there.
