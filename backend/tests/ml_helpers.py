"""Shared builders for ML Laboratory tests (frames, configs, settings)."""

from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from app.core.config import Settings


def make_settings(tmp_path: Path, **overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "data_dir": tmp_path / "data",
        "database_path": tmp_path / "data" / "test.db",
        "datasets_dir": tmp_path / "storage" / "datasets",
        "ml_artifacts_dir": tmp_path / "storage" / "ml_artifacts",
        "dataset_cache_dir": tmp_path / "storage" / "cache",
        "assistant_secrets_path": tmp_path / "data" / "assistant_secrets.json",
        # Tests build local-only apps; authentication has its own suite.
        "auth_required": False,
        "max_upload_bytes": 1024 * 1024,
    }
    values.update(overrides)
    return Settings(**values)


def make_classification_frame(
    n: int = 90,
    seed: int = 7,
    n_classes: int = 2,
    with_missing: bool = False,
) -> pl.DataFrame:
    rng = np.random.default_rng(seed)
    x1 = rng.normal(size=n)
    x2 = rng.normal(size=n)
    category = rng.choice(["red", "green", "blue"], size=n)
    score = 1.2 * x1 - 0.8 * x2 + (category == "red") * 0.6
    if n_classes == 2:
        labels = np.where(score > np.median(score), "yes", "no")
    else:
        q1, q2 = np.quantile(score, [1 / 3, 2 / 3])
        labels = np.where(score < q1, "low", np.where(score < q2, "mid", "high"))
    df = pl.DataFrame(
        {
            "x1": x1,
            "x2": x2,
            "category": category,
            "label": labels,
        }
    )
    if with_missing:
        x1_values = df["x1"].to_list()
        x1_values[0] = None
        x1_values[5] = None
        category_values = df["category"].to_list()
        category_values[1] = None
        df = df.with_columns(
            pl.Series("x1", x1_values, dtype=pl.Float64),
            pl.Series("category", category_values, dtype=pl.String),
        )
    return df


def make_regression_frame(
    n: int = 90, seed: int = 11, with_missing: bool = False
) -> pl.DataFrame:
    rng = np.random.default_rng(seed)
    x1 = rng.normal(size=n)
    x2 = rng.normal(size=n)
    category = rng.choice(["a", "b", "c"], size=n)
    target = 2.5 * x1 - 1.5 * x2 + (category == "a") * 4.0 + rng.normal(scale=0.3, size=n)
    df = pl.DataFrame(
        {
            "x1": x1,
            "x2": x2,
            "category": category,
            "target": target,
        }
    )
    if with_missing:
        x2_values = df["x2"].to_list()
        x2_values[2] = None
        df = df.with_columns(pl.Series("x2", x2_values, dtype=pl.Float64))
    return df


def classification_payload(
    dataset_id: str = "dataset",
    algorithms: list[dict[str, Any]] | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Classification run",
        "dataset_id": dataset_id,
        "task_type": "classification",
        "target_column": "label",
        "feature_columns": ["x1", "x2", "category"],
        "split": {"test_size": 0.25, "random_seed": 42, "stratify": True},
        "preprocessing": {
            "numerical": {
                "missing_strategy": "mean",
                "fill_value": 0.0,
                "scaling": "standard",
            },
            "categorical": {
                "missing_strategy": "most_frequent",
                "fill_value": "missing",
                "encoding": "onehot",
            },
        },
        "algorithms": algorithms
        if algorithms is not None
        else [{"algorithm": "logistic_regression", "params": {}}],
    }
    payload.update(overrides)
    return payload


def regression_payload(
    dataset_id: str = "dataset",
    algorithms: list[dict[str, Any]] | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Regression run",
        "dataset_id": dataset_id,
        "task_type": "regression",
        "target_column": "target",
        "feature_columns": ["x1", "x2", "category"],
        "split": {"test_size": 0.25, "random_seed": 42, "stratify": True},
        "preprocessing": {
            "numerical": {
                "missing_strategy": "median",
                "fill_value": 0.0,
                "scaling": "standard",
            },
            "categorical": {
                "missing_strategy": "most_frequent",
                "fill_value": "missing",
                "encoding": "onehot",
            },
        },
        "algorithms": algorithms
        if algorithms is not None
        else [{"algorithm": "linear_regression", "params": {}}],
    }
    payload.update(overrides)
    return payload


def upload_frame(client, df: pl.DataFrame, filename: str = "data.csv") -> dict[str, Any]:
    csv_bytes = df.write_csv().encode("utf-8")
    response = client.post(
        "/api/v1/datasets/upload",
        files={"file": (filename, csv_bytes, "text/csv")},
    )
    assert response.status_code == 201, response.text
    return response.json()
