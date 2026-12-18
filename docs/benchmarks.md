# Compute benchmarks

Measured on the development machine on 2026-12-18 with the Phase 6 benchmark
module (`backend/app/engines/compute/benchmarks.py`). Every row below is a real
measurement; nothing is estimated.

## Hardware / software

| Item | Value |
|---|---|
| CPU | Intel Core i7-14700HX, 20 cores / 28 threads |
| RAM | 31.7 GB |
| GPU | NVIDIA GeForce RTX 4070 Laptop GPU, 8188 MiB |
| NVIDIA driver / CUDA driver | 616.56 / 13.4 |
| CuPy | 14.3.0 (with NVRTC 12.9 and cuBLAS 12.9 from pip) |
| XGBoost | 3.3.0, CUDA build (`USE_CUDA: True`, CUDA 12.9) |
| Python | 3.13.7 (Windows 11) |

## Methodology

- Deterministic synthetic data (fixed seed) generated inside the benchmark.
- One warm-up run per backend before any measurement (CUDA context, NVRTC
  kernel cache, XGBoost initialisation).
- 2 measured trials per backend; median and interquartile range reported.
- GPU work is synchronized before the timer stops (`cupy.cuda.Stream.null.synchronize()`);
  XGBoost `fit` is synchronous from Python.
- Transfer and compute are timed separately for the correlation kernel; the
  reported total includes both. CPU totals have no transfer component.
- CPU and GPU run the *same workload on the same data*; the speedup column is
  `CPU median / GPU median` and only appears when both backends actually ran.
- Small workloads are intentionally included where the GPU loses.

Reproduce with the benchmark API (`POST /api/v1/compute/benchmarks/run`) or:

```powershell
cd backend
.\.venv\Scripts\python.exe -c "from app.engines.compute.benchmarks import run_suite; from app.engines.compute.capabilities import detect_capabilities; print(run_suite('correlation', detect_capabilities()).model_dump_json(indent=1))"
```

## Results

### Suite `correlation` — pairwise Pearson correlation (24 columns, 5 % missing)

| Rows | Backend | Trials total (ms) | Median total (ms) | IQR (ms) | Speedup |
|---|---|---|---|---|---|
| 5,000 | cpu | 15.3, 17.8 | 16.6 | 1.3 | — |
| 5,000 | gpu | 18.3 (exec 15.5, xfer 2.8), 21.7 (exec 20.5, xfer 1.3) | 20.0 | 1.7 | **0.83× (GPU slower)** |
| 200,000 | cpu | 347.6, 386.6 | 367.1 | 19.5 | — |
| 200,000 | gpu | 58.5 (exec 26.5, xfer 32.0), 31.2 (exec 15.8, xfer 15.3) | 44.8 | 13.7 | **8.19×** |

At 5,000 rows PCIe transfer and kernel launch overhead dominate: the CPU is
faster, so automatic mode keeps small datasets on CPU. At 200,000 rows the GPU
wins clearly even when transfer time is included.

### Suite `gradient_boosting` — XGBoost binary classification (20 features, 80 rounds)

| Rows | Backend | Trials total (ms) | Median total (ms) | IQR (ms) | Speedup |
|---|---|---|---|---|---|
| 10,000 | cpu | 623.3, 761.8 | 692.6 | 69.3 | — |
| 10,000 | gpu | 482.7, 472.1 | 477.4 | 5.3 | **1.45×** |
| 80,000 | cpu | 1504.2, 1570.8 | 1537.5 | 33.3 | — |
| 80,000 | gpu | 777.9, 707.0 | 742.4 | 35.5 | **2.07×** |

GPU memory is not reported for XGBoost: it allocates outside the CuPy memory
pool, so a precise figure is not available from Python (reported as `null`
rather than guessed).

## Repeated dataset reads (Parquet cache)

Measured on the audit CSV (200,000 rows × 15 columns, 23.2 MB) with
`DatasetFrameCache`:

| Read | Time |
|---|---|
| Cold (CSV parse + Parquet write) | 218.0 ms |
| Warm (Parquet read) | 61.7 ms |
| Warm (Parquet read, repeated) | 22.0 ms |

Plain CSV parsing alone measured ~84 ms in the audit, so warm reads are
roughly 1.4–3.8× faster than re-parsing, and the Parquet copy is 7.7 MB versus
23.2 MB for the CSV. The cache is validated by a size+mtime fingerprint and
falls back to CSV parsing on any error.

## Reproducibility caveats

- Laptop GPU clocks and thermal state vary between runs; the IQR is reported
  for exactly that reason. Expect ±10–20 % variation on the medians.
- Speedups apply to this workload shape and these sizes only.
- The GPU correlation kernel is only wired into profiling when the compute
  setting resolves to GPU *and* the dataset is at least `GPU_MIN_ROWS`
  (default 20,000 rows) in automatic mode.
