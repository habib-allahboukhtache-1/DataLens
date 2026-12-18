# GPU setup (optional)

DataWorkbench runs fully on CPU with no GPU dependencies. GPU acceleration is
optional and only changes where supported workloads execute.

Verified environment: **Windows 11**, Python 3.13, NVIDIA RTX 4070 Laptop GPU,
driver 616.56 (CUDA UMD 13.4), no system CUDA toolkit installed.

## CPU-only install (default)

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Nothing below is required for upload, profiling, cleaning, ML on CPU or the
benchmark page (GPU workloads are simply reported as unavailable).

## GPU install (NVIDIA, Windows)

The verified stack uses pip-provided CUDA runtime libraries; the NVIDIA
*driver* must be installed, but the CUDA toolkit is **not** required.

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,gpu]"
```

The `gpu` extra installs:

| Package | Role |
|---|---|
| `cupy-cuda12x` | GPU arrays/kernels for the correlation op |
| `nvidia-cuda-nvrtc-cu12` | NVRTC runtime used by CuPy's JIT (Windows) |
| `nvidia-cuda-runtime-cu12` | CUDA runtime libraries (Windows) |
| `nvidia-cublas-cu12` | cuBLAS for GPU matrix products (Windows) |
| `xgboost-cu12` | CUDA-enabled XGBoost (replaces the CPU xgboost wheel) |

Then verify:

```powershell
.\.venv\Scripts\python.exe -c "from app.engines.compute.capabilities import detect_capabilities; print(detect_capabilities(refresh=True).model_dump_json(indent=1))"
```

`backends` should list `cupy` and `xgboost` as available, and `gpu_workloads`
should contain `correlation` and `ml_gradient_boosting`.

## Configuration

- `COMPUTE_BACKEND` (`auto` | `cpu` | `gpu`, default `auto`) and
  `COMPUTE_FALLBACK_TO_CPU` (default `true`) are the environment defaults.
- Runtime changes are made on the Settings page (persisted in SQLite) and
  override the environment values.
- `GPU_MIN_ROWS` (default 20,000) keeps automatic mode on CPU for small
  datasets where transfer overhead dominates.

## What actually runs on the GPU

| Workload | GPU backend | Notes |
|---|---|---|
| ML gradient boosting (XGBoost) | XGBoost CUDA | Chosen per experiment; the actual backend per model is shown in the UI |
| Pearson correlation kernel | CuPy | Used when the resolved backend is GPU and the dataset is large enough |

Everything else (CSV parsing, preview, column profiling, duplicates, cleaning,
scikit-learn models) stays on CPU. RAPIDS cuDF/cuML have no Windows wheels, so
they are not used on this platform.

## Troubleshooting

- **`known nvrtc DLL` / `known cublasLt DLL` errors** — the CUDA runtime pip
  packages above are missing; reinstall the `gpu` extra.
- **`GPU requested but no NVIDIA GPU was detected`** — the driver is missing or
  `nvidia-smi` is not on PATH. Check with `nvidia-smi`.
- **GPU fit fails or runs out of memory** — the model is retried on CPU when
  `COMPUTE_FALLBACK_TO_CPU` is enabled; the recorded backend then honestly says
  `cpu`.
- **GPU slower than CPU** — expected for small datasets; use automatic mode.
