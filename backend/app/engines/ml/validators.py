"""Validation of ML experiment configurations against real dataset frames.

Every check runs before an experiment is created so invalid configurations are
rejected with specific explanations instead of failing halfway through training.
"""

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import polars as pl

from app.core.config import Settings
from app.engines.ml.catalog import get_algorithm_spec, validate_algorithm_params
from app.engines.ml.schemas import (
    ExperimentConfig,
    FeatureInfo,
    SplitSummary,
    TargetInfo,
    ValidationResponse,
)
from app.engines.ml.splitting import expected_test_rows, split_dataset


@dataclass
class ResolvedAlgorithmSpec:
    algorithm: str
    display_name: str
    params: dict[str, Any]


@dataclass
class ValidationOutcome:
    response: ValidationResponse
    resolved_algorithms: list[ResolvedAlgorithmSpec] = field(default_factory=list)
    numeric_features: list[str] = field(default_factory=list)
    categorical_features: list[str] = field(default_factory=list)
    usable_mask: list[bool] | None = None
    labels: list[str] | None = None


def feature_kind(dtype: pl.DataType) -> str:
    """Numeric columns are imputed/scaled; everything else is one-hot encoded."""
    return "numeric" if dtype.is_numeric() else "categorical"


def target_missing_mask(series: pl.Series) -> pl.Series:
    """Missing target = null, or NaN for floating-point columns."""
    mask = series.is_null()
    if series.dtype.is_float():
        mask = mask | series.is_nan()
    return mask


def classification_labels(series: pl.Series) -> list[str]:
    """Canonical string labels used everywhere for classification targets."""
    return [str(value) for value in series.cast(pl.String).to_list()]


def validate_experiment_config(
    df: pl.DataFrame,
    config: ExperimentConfig,
    settings: Settings,
) -> ValidationOutcome:
    errors: list[str] = []
    warnings: list[str] = []
    columns = list(df.columns)
    column_set = set(columns)
    feature_info: list[FeatureInfo] = []
    numeric_features: list[str] = []
    categorical_features: list[str] = []
    target_info: TargetInfo | None = None
    split_summary: SplitSummary | None = None
    available_classes: int | None = None
    usable_mask_values: list[bool] | None = None
    labels: list[str] | None = None
    resolved_algorithms: list[ResolvedAlgorithmSpec] = []

    # ------------------------------------------------------------- structure
    if len(set(config.feature_columns)) != len(config.feature_columns):
        seen: set[str] = set()
        duplicates = sorted(
            {name for name in config.feature_columns if name in seen or seen.add(name)}
        )
        errors.append(f"Feature columns contain duplicates: {', '.join(duplicates)}.")

    missing_features = [name for name in config.feature_columns if name not in column_set]
    if missing_features:
        errors.append(
            f"Feature column(s) not found in the dataset: {', '.join(missing_features)}. "
            f"Available columns: {', '.join(columns)}."
        )

    existing_features = [name for name in config.feature_columns if name in column_set]
    if config.target_column not in column_set:
        errors.append(
            f"Target column '{config.target_column}' does not exist in the dataset. "
            f"Available columns: {', '.join(columns)}."
        )
    if config.target_column in config.feature_columns:
        errors.append(
            f"Target column '{config.target_column}' cannot also be used as a feature."
        )
    if len(existing_features) > settings.ml_max_feature_columns:
        errors.append(
            f"Too many feature columns selected ({len(existing_features)}). "
            f"The limit is {settings.ml_max_feature_columns}."
        )
    if df.height == 0:
        errors.append("The dataset is empty; upload a non-empty CSV before training.")
    if df.width <= 1 and config.target_column in column_set and not missing_features:
        errors.append("The dataset needs at least one feature column in addition to the target.")

    # ---------------------------------------------------------------- split
    if not (
        settings.ml_min_test_size
        <= config.split.test_size
        <= settings.ml_max_test_size
    ):
        errors.append(
            f"Test size must be between {settings.ml_min_test_size:g} and "
            f"{settings.ml_max_test_size:g} (got {config.split.test_size:g})."
        )

    # ------------------------------------------------------------ algorithms
    if len(config.algorithms) > settings.ml_max_models_per_experiment:
        errors.append(
            f"Select at most {settings.ml_max_models_per_experiment} algorithms per experiment."
        )
    seen_algorithms: set[str] = set()
    for selection in config.algorithms:
        spec = get_algorithm_spec(config.task_type, selection.algorithm)
        if selection.algorithm in seen_algorithms:
            label = spec.label if spec else selection.algorithm
            errors.append(f"Algorithm '{label}' is selected more than once.")
            continue
        seen_algorithms.add(selection.algorithm)
        resolved, param_errors = validate_algorithm_params(
            config.task_type, selection.algorithm, selection.params, settings
        )
        if param_errors:
            errors.extend(param_errors)
        elif resolved is not None and spec is not None:
            resolved_algorithms.append(
                ResolvedAlgorithmSpec(
                    algorithm=selection.algorithm,
                    display_name=spec.label,
                    params=resolved,
                )
            )

    # --------------------------------------------------------------- targets
    if config.target_column in column_set and df.height > 0:
        target_series = df[config.target_column]
        mask_series = target_missing_mask(target_series)
        missing_flags = mask_series.to_list()
        excluded_rows = int(sum(1 for flag in missing_flags if flag))
        usable_mask_values = [not flag for flag in missing_flags]
        usable = df.filter(mask_series.not_())
        usable_rows = usable.height

        if excluded_rows > 0:
            fraction = excluded_rows / df.height
            if fraction > settings.ml_max_missing_target_fraction:
                errors.append(
                    f"Too many rows have a missing target: {excluded_rows} of {df.height} "
                    f"({fraction:.1%}). Clean the target column before training."
                )
            else:
                warnings.append(
                    f"{excluded_rows} row(s) with a missing target will be excluded from "
                    "training and evaluation."
                )

        if usable_rows == 0:
            errors.append(
                f"All target values in '{config.target_column}' are missing or invalid."
            )
        elif usable_rows < settings.ml_min_rows:
            errors.append(
                f"At least {settings.ml_min_rows} rows with a valid target are required; "
                f"only {usable_rows} are available."
            )
        elif usable_rows > settings.ml_max_rows:
            errors.append(
                f"The dataset has {usable_rows} usable rows, exceeding the training limit of "
                f"{settings.ml_max_rows} rows. Clean or reduce the dataset first."
            )

        if config.task_type == "regression":
            if not target_series.dtype.is_numeric():
                errors.append(
                    f"Regression requires a numeric target column; "
                    f"'{config.target_column}' has type {target_series.dtype}."
                )
            elif usable_rows > 0:
                values = usable[config.target_column].cast(pl.Float64).to_numpy()
                finite = bool(np.isfinite(values).all())
                if not finite:
                    errors.append(
                        f"Regression target '{config.target_column}' contains non-finite "
                        "values (NaN or infinity). Clean the column first."
                    )
                target_info = TargetInfo(
                    column=config.target_column,
                    dtype=str(target_series.dtype),
                    kind="numeric",
                    n_unique=int(usable[config.target_column].n_unique()),
                )
        else:
            if target_series.dtype.is_float():
                errors.append(
                    f"Classification requires a categorical target; continuous column "
                    f"'{config.target_column}' ({target_series.dtype}) is not suitable. "
                    "Use regression or convert the column to integer/string first."
                )
            elif usable_rows > 0:
                labels = classification_labels(usable[config.target_column])
                counts = Counter(labels)
                available_classes = len(counts)
                target_info = TargetInfo(
                    column=config.target_column,
                    dtype=str(target_series.dtype),
                    kind="categorical",
                    n_unique=available_classes,
                    class_counts=dict(sorted(counts.items())),
                )
                if available_classes < 2:
                    errors.append(
                        f"Classification target '{config.target_column}' must contain at "
                        f"least two classes; found {available_classes}."
                    )
                else:
                    too_small = sorted(
                        (label, count) for label, count in counts.items() if count < 2
                    )
                    if too_small:
                        detail = ", ".join(f"'{label}' ({count})" for label, count in too_small)
                        errors.append(
                            "Each class needs at least 2 examples so it can appear in both "
                            f"the training and test sets. Class(es) with too few examples: "
                            f"{detail}."
                        )
                if (
                    config.split.stratify
                    and settings.ml_min_test_size <= config.split.test_size <= settings.ml_max_test_size
                    and usable_rows >= settings.ml_min_rows
                    and available_classes >= 2
                ):
                    planned_test = expected_test_rows(usable_rows, config.split.test_size)
                    if planned_test < available_classes:
                        errors.append(
                            f"The test split would contain {planned_test} row(s), fewer than "
                            f"the {available_classes} classes. Increase the test size or "
                            "provide more rows."
                        )
                if not config.split.stratify:
                    warnings.append(
                        "Stratified splitting is disabled; the test set class distribution "
                        "may differ from the training set."
                    )

    # -------------------------------------------------------------- features
    for name in existing_features:
        series = df[name]
        missing_mask = series.is_null()
        if series.dtype.is_float():
            missing_mask = missing_mask | series.is_nan()
        missing_count = int(missing_mask.sum())
        kind = feature_kind(series.dtype)
        feature_info.append(
            FeatureInfo(
                column=name,
                dtype=str(series.dtype),
                kind=kind,  # type: ignore[arg-type]
                missing_count=missing_count,
            )
        )
        if kind == "numeric":
            numeric_features.append(name)
        else:
            categorical_features.append(name)
        if df.height > 0 and missing_count == df.height:
            errors.append(
                f"Feature column '{name}' has no non-null values; drop it or clean it first."
            )
        elif series.dtype.is_float():
            values = series.to_numpy()
            # NaN values are missing (handled by imputation); only infinity is invalid.
            observed = values[~np.isnan(values)]
            finite = bool(np.isfinite(observed).all()) if observed.size else True
            if not finite:
                errors.append(
                    f"Feature column '{name}' contains infinite values; clean them first."
                )

    with_missing = [
        info.column
        for info in feature_info
        if info.missing_count > 0 and info.missing_count < df.height
    ]
    if with_missing:
        warnings.append(
            f"{len(with_missing)} feature column(s) contain missing values "
            f"({', '.join(with_missing)}); preprocessing will impute them using statistics "
            "learned from the training split only."
        )
    if numeric_features and len(categorical_features) > 0:
        warnings.append(
            f"{len(numeric_features)} numeric and {len(categorical_features)} categorical "
            "feature(s) selected; categorical columns are one-hot encoded."
        )

    # ----------------------------------------------------------- split preview
    can_preview_split = (
        config.target_column in column_set
        and target_info is not None
        and usable_mask_values is not None
        and usable_mask_values.count(True) >= 2
        and settings.ml_min_rows <= usable_mask_values.count(True) <= settings.ml_max_rows
        and settings.ml_min_test_size <= config.split.test_size <= settings.ml_max_test_size
    )
    if can_preview_split and config.task_type == "classification":
        can_preview_split = (
            labels is not None
            and available_classes is not None
            and available_classes >= 2
        )
        if labels is not None:
            counts = Counter(labels)
            can_preview_split = can_preview_split and all(c >= 2 for c in counts.values())
            if config.split.stratify:
                planned_test = expected_test_rows(len(labels), config.split.test_size)
                can_preview_split = can_preview_split and planned_test >= len(counts)
    if can_preview_split and usable_mask_values is not None:
        usable_rows = usable_mask_values.count(True)
        try:
            split = split_dataset(
                usable_rows,
                total_rows=df.height,
                excluded_rows=df.height - usable_rows,
                config=config.split,
                stratify_labels=labels if config.task_type == "classification" and config.split.stratify else None,
            )
            split_summary = split.summary
        except ValueError as exc:
            errors.append(f"Could not split the dataset: {exc}")

    valid = len(errors) == 0
    response = ValidationResponse(
        valid=valid,
        errors=errors,
        warnings=warnings,
        task_type=config.task_type,
        target=target_info,
        features=feature_info,
        split=split_summary,
        available_classes=available_classes,
    )
    return ValidationOutcome(
        response=response,
        resolved_algorithms=resolved_algorithms if valid else [],
        numeric_features=numeric_features,
        categorical_features=categorical_features,
        usable_mask=usable_mask_values,
        labels=labels,
    )
