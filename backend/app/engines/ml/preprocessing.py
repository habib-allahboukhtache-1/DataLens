"""Leakage-free preprocessing for ML experiments.

A fresh scikit-learn ``ColumnTransformer`` is built for every model and is
fitted **only** inside the model's ``Pipeline.fit(X_train, y_train)`` call.
Imputation statistics, scaling parameters and one-hot category vocabularies
therefore come exclusively from the training split. The test split — and any
new input passed to a saved model — only flows through ``transform``.

Behaviour
---------
* Numeric features: missing values (nulls / NaN) are imputed with the training
  mean, median or a configured constant, then optionally standard-scaled
  ``(x - mean) / std`` or min-max scaled to ``[0, 1]``.
* Categorical features (strings, booleans, dates, categoricals): converted to
  strings, missing values are imputed with the training most-frequent value or
  a constant, then one-hot encoded. Categories unseen during training are
  ignored (encoded as all zeros) thanks to ``handle_unknown="ignore"``.
"""

from typing import Any

import numpy as np
import polars as pl
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import MinMaxScaler, OneHotEncoder, StandardScaler

from app.engines.ml.schemas import PreprocessingConfig


def split_feature_columns(
    df: pl.DataFrame, feature_columns: list[str]
) -> tuple[list[str], list[str]]:
    """Partition feature columns into numeric and categorical (preserving order)."""
    numeric: list[str] = []
    categorical: list[str] = []
    for name in feature_columns:
        if df.schema[name].is_numeric():
            numeric.append(name)
        else:
            categorical.append(name)
    return numeric, categorical


def build_feature_matrix(
    df: pl.DataFrame,
    feature_columns: list[str],
    numeric_columns: list[str],
    categorical_columns: list[str],
) -> np.ndarray:
    """Convert selected Polars columns into a 2D object matrix for sklearn.

    Numeric cells are Python floats (NaN = missing); categorical cells are
    Python strings or NaN (missing). Keeping a homogeneous object matrix
    avoids requiring pandas while letting ``ColumnTransformer`` select numeric
    and categorical blocks by index.
    """
    n_rows = df.height
    numeric_set = set(numeric_columns)
    matrix = np.empty((n_rows, len(feature_columns)), dtype=object)
    for position, name in enumerate(feature_columns):
        series = df[name]
        if name in numeric_set:
            values = series.cast(pl.Float64).fill_null(float("nan")).to_numpy()
            matrix[:, position] = values
        else:
            # Cast once, then replace nulls vectorised instead of looping over
            # every cell in Python.
            cells = series.cast(pl.String).to_numpy(allow_copy=True)
            nulls = series.is_null().to_numpy()
            # NaN (not None) is scikit-learn's universal missing marker for
            # both numeric and object arrays, so imputers handle it uniformly.
            matrix[:, position] = np.where(nulls, np.nan, cells)
    return matrix


def build_feature_matrix_from_rows(
    rows: list[dict[str, Any]],
    feature_columns: list[str],
    numeric_columns: list[str],
) -> np.ndarray:
    """Build a feature matrix from validated JSON-like rows (saved-model predict).

    Numeric columns accept numbers or ``None`` (missing); categorical values are
    converted to strings (booleans become ``"true"``/``"false"``).
    """
    numeric_set = set(numeric_columns)
    matrix = np.empty((len(rows), len(feature_columns)), dtype=object)
    for row_index, row in enumerate(rows):
        for position, name in enumerate(feature_columns):
            value = row.get(name)
            if name in numeric_set:
                if value is None:
                    matrix[row_index, position] = float("nan")
                else:
                    matrix[row_index, position] = float(value)
            else:
                if value is None:
                    matrix[row_index, position] = np.nan
                elif isinstance(value, bool):
                    matrix[row_index, position] = "true" if value else "false"
                else:
                    matrix[row_index, position] = str(value)
    return matrix


def _index_block(columns: list[str], target: set[str]) -> list[int]:
    return [index for index, name in enumerate(columns) if name in target]


def build_preprocessor(
    config: PreprocessingConfig,
    feature_columns: list[str],
    numeric_columns: list[str],
    categorical_columns: list[str],
) -> ColumnTransformer:
    """Assemble an unfitted preprocessing transformer for the given schema."""
    numeric_set = set(numeric_columns)
    numeric_indices = _index_block(feature_columns, numeric_set)
    categorical_indices = [
        index for index, name in enumerate(feature_columns) if name not in numeric_set
    ]
    transformers: list[tuple[str, Any, list[int]]] = []

    if numeric_indices:
        numeric_cfg = config.numerical
        imputer_kwargs: dict[str, Any] = {"strategy": numeric_cfg.missing_strategy}
        if numeric_cfg.missing_strategy == "constant":
            imputer_kwargs["fill_value"] = numeric_cfg.fill_value
        numeric_steps: list[tuple[str, Any]] = [("imputer", SimpleImputer(**imputer_kwargs))]
        if numeric_cfg.scaling == "standard":
            numeric_steps.append(("scaler", StandardScaler()))
        elif numeric_cfg.scaling == "minmax":
            numeric_steps.append(("scaler", MinMaxScaler()))
        transformers.append(("num", Pipeline(steps=numeric_steps), numeric_indices))

    if categorical_indices:
        categorical_cfg = config.categorical
        cat_imputer_kwargs: dict[str, Any] = {"strategy": categorical_cfg.missing_strategy}
        if categorical_cfg.missing_strategy == "constant":
            cat_imputer_kwargs["fill_value"] = categorical_cfg.fill_value
        categorical_pipeline = Pipeline(
            steps=[
                ("imputer", SimpleImputer(**cat_imputer_kwargs)),
                (
                    "onehot",
                    OneHotEncoder(
                        handle_unknown="ignore",
                        sparse_output=False,
                        dtype=np.float64,
                    ),
                ),
            ]
        )
        transformers.append(("cat", categorical_pipeline, categorical_indices))

    return ColumnTransformer(
        transformers=transformers,
        remainder="drop",
        sparse_threshold=0.0,
    )


__all__ = [
    "build_feature_matrix",
    "build_feature_matrix_from_rows",
    "build_preprocessor",
    "split_feature_columns",
]
