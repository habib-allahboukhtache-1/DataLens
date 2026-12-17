"""Shared CSV reading helpers so preview and profiling agree on parsing."""

from pathlib import Path

import polars as pl

# Number of rows used for schema inference. Also used by the preview engine.
INFER_SCHEMA_LENGTH = 1000


def scan_dataset_csv(path: Path | str) -> pl.LazyFrame:
    """Lazily scan a stored dataset CSV with consistent parsing options."""
    return pl.scan_csv(
        path,
        infer_schema_length=INFER_SCHEMA_LENGTH,
        try_parse_dates=True,
    )
