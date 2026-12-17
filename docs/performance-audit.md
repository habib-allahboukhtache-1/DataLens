# Phase 6 audit — GPU acceleration & performance engineering

Audit date: 2026-12-18. Every number below was measured on the development
machine with the code at commit `c278bc2`; nothing is estimated unless labelled
as such.

## 1. Development environment (detected)

| Item | Value |
|---|---|
| OS | Windows 11 (10.0.26300), win32 |
| CPU | Intel Core i7-14700HX — 20 cores / 28 logical processors |
| RAM | 31.7 GB |
| GPU | NVIDIA GeForce RTX 4070 Laptop GPU, 8188 MiB VRAM (7411 MiB free at audit time) |
| NVIDIA driver / CUDA driver | 616.56 / CUDA UMD 13.4 |
| CUDA toolkit (`nvcc`) | Not installed |
| Backend Python | CPython 3.13.7 (Windows x64) |
| Key libraries | Polars 2.2, DuckDB 2.0.1, scikit-learn 1.10, NumPy 2.5.5, SciPy 1.18.1, Joblib 1.6 |

## 2. Measured CPU bottlenecks

Workload: synthetic CSV with 200,000 rows × 15 columns (23.2 MB; 10 numeric,
3 categorical, 1 boolean, 1 datetime). ML measurements use the first 50,000 rows
with 8 features and 3 algorithms. Times are single-run wall clock on a warm
file cache; they are representative, not a statistical benchmark (the Phase 6
benchmark module reports medians over trials).

| Operation | Measured | Notes |
|---|---|---|
| Polars `scan_csv().collect()` full parse | **84 ms** | Already lazy; used once per profile |
| Preview page (offset 1000, limit 25) | **39 ms** | Lazy slice, memory-bounded |
| Preview inspect (schema + row count) | **21 ms** | Streams a count only |
| Column profiling (all 15 columns) | **58 ms** | Quantiles/modes per column |
| Duplicate-row detection (DuckDB) | **331 ms** | **Re-parses the CSV a second time** |
| Correlations (10 numeric columns, Pearson+Spearman) | **549 ms** | O(k²) pairwise Polars frames, ranks recomputed per pair |
| Full profile compute (cold) | **957 ms** | ≈ 35 % duplicates + 57 % correlations |
| Cleaning pipeline (4 operations) | **0.2 ms** | Operations themselves are cheap |
| ML prepare (validate + split + feature matrix, 50k rows) | **423 ms** | Python-level object matrix construction |
| ML train Logistic Regression | **1.13 s** | |
| ML train Random Forest (100 trees) | **39.8 s** | Largest single ML cost |
| ML train KNN (k=5) | **6.23 s** | Brute-force distances |

Dominant observations:

1. **Profiling is dominated by two things that re-do work**: duplicate counting
   re-parses the file through DuckDB, and correlation analysis rebuilds a
   Polars DataFrame (plus two standard deviations and two correlations, one of
   which re-ranks) for every column pair.
2. **Random Forest training is the heaviest ML workload** by an order of
   magnitude; KNN is second.
3. Preview and upload paths are already lazy and memory-bounded.
4. The CSV is materialised eagerly for profiling/cleaning/ML, so peak memory
   scales with the upload cap (50 MiB CSV by default).

## 3. GPU software compatibility findings

All checks were run with `pip install --dry-run` against the real environment
and, where a package was installable, verified at runtime on the RTX 4070.

| Library | Result | Evidence |
|---|---|---|
| RAPIDS **cuDF** (`cudf-cu12`) | **Not installable** | Only a source tarball is resolved on Windows/Python 3.13; metadata build fails. RAPIDS ships Linux wheels only. |
| RAPIDS **cuML** (`cuml-cu12`) | **Not installable** | Same failure (source-only metadata build). |
| **CuPy** (`cupy-cuda12x`) | **Works after one extra package** | Installs (14.3.0). Device detected (`NVIDIA GeForce RTX 4070 Laptop GPU`, 8.6 GB total). JIT initially failed with `DynamicLibNotFoundError: known nvrtc DLL` because no CUDA toolkit is installed; installing the pip package `nvidia-cuda-nvrtc-cu12` (12.9.86, Windows wheel exists) plus `nvidia-cuda-runtime-cu12` made GPU math succeed (`a * 1.5` over 1M elements, synchronized). |
| **XGBoost CUDA** (`xgboost-cu12` 3.3.0) | **Works** | `xgboost.build_info()` reports `USE_CUDA: True`, `CUDA_VERSION: [12, 9]`. A real `XGBClassifier(device="cuda", tree_method="hist")` fit on 4,000×12 data succeeded on `cuda:0` with accuracy matching the CPU fit (0.9393 vs 0.9400, expected float-ordering noise). |
| **PyTorch** (`torch`) | Installable but not adopted | No deep-learning workload exists; a ~2.5 GB dependency is not justified. |

## 4. GPU acceleration opportunities (and what should stay CPU)

| Workload | GPU candidate | Decision |
|---|---|---|
| Gradient-boosted trees (ML) | XGBoost `device="cuda"` | **Implement** as new ML algorithms (GPU when available; CPU otherwise). Genuine GPU training for large data; small datasets may be slower on GPU (benchmarked honestly). |
| Pairwise Pearson correlations (profiling) | CuPy matrix products | **Implement** as an optional GPU op with exact pairwise-null semantics; CPU BLAS version is the default and is optimized independently. |
| Duplicate-row counting | CuDF | **CPU only** (cuDF unavailable); fix the double parse instead. |
| Cleaning transformations | CuDF | **CPU only** (cuDF unavailable; Polars already fast: sub-millisecond). |
| Random Forest / KNN / SVM (scikit-learn) | cuML | **CPU only** (cuML unavailable on Windows). Documented; scikit-learn stays. |
| CSV parsing / preview paging | cuDF | **CPU only**; already lazy. |
| Small datasets (< ~50k rows) | Any | **CPU**: transfer overhead dominates; auto mode enforces a minimum size threshold. |

RAPIDS cannot be used on this machine (Windows), so no code may depend on it.
CuPy and XGBoost-CUDA are the only verified GPU runtimes, and both remain
optional dependencies.

## 5. Proposed architecture

```
backend/app/engines/compute/
├── schemas.py      Pydantic models: CPU/GPU device info, capability report,
│                   backend resolution, benchmark config/results
├── hardware.py     OS/CPU/RAM detection; nvidia-smi parsing (timeout, no crash)
├── capabilities.py Optional-import probes (cupy, xgboost CUDA build) with
│                   cached, failure-safe results and versions
├── device.py       ComputeBackend enum (cpu/gpu/auto), resolve_backend()
│                   returning the effective backend + fallback reason
├── ops.py          GPU-validated numeric operations (CuPy Pearson correlation)
└── benchmarks.py   Reproducible suites: warmup, synchronization, trials,
                    median + variability, transfer timing, peak memory
```

- The global compute preference (`auto` | `cpu` | `gpu`) is stored in SQLite
  (runtime-changeable through the API) with an environment default; the
  existing `Settings` object remains the source of defaults.
- ML experiments store a requested backend and each model stores the backend
  that **actually executed** it; artifacts remain CPU-loadable.
- Benchmarks are persisted (suite, hardware snapshot, config, raw trials,
  summary) and exposed through the API and the frontend dashboard.

## 6. Workloads that remain CPU-only

CSV ingestion, preview paging, column profiling, duplicate detection, cleaning
pipelines, scikit-learn estimators (Logistic Regression, Decision Tree, Random
Forest, KNN, SVC/SVR, Ridge), prediction pagination and SQLite persistence.
GPU execution is never claimed for these; the UI shows the actual backend per
ML model.
