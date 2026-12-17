"""Reproducible train/test splitting.

Splitting operates on *usable* rows only (rows whose target is present) and is
fully determined by the configured test size, random seed and — for
classification — class labels for stratified splitting. The same configuration
and seed always produce the same split.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from sklearn.model_selection import train_test_split

from app.engines.ml.schemas import SplitConfig, SplitSummary


@dataclass(frozen=True)
class SplitIndices:
    train: np.ndarray
    test: np.ndarray
    summary: SplitSummary


def expected_test_rows(n_rows: int, test_size: float) -> int:
    """Number of test rows scikit-learn produces for a fractional test size."""
    return int(np.ceil(n_rows * test_size))


def split_dataset(
    n_usable_rows: int,
    *,
    total_rows: int,
    excluded_rows: int,
    config: SplitConfig,
    stratify_labels: Sequence[str] | None = None,
) -> SplitIndices:
    """Split positions ``0..n_usable_rows-1`` into train and test indices.

    ``stratify_labels`` must be provided for classification (one label per
    usable row) when stratified splitting is requested by ``config.stratify``;
    pass ``None`` for regression or when stratification is disabled.
    """
    if n_usable_rows < 2:
        raise ValueError("At least two usable rows are required to split the dataset.")
    positions = np.arange(n_usable_rows)
    labels = None
    if stratify_labels is not None:
        labels = np.asarray([str(label) for label in stratify_labels], dtype=object)
        if labels.shape[0] != n_usable_rows:
            raise ValueError("Stratify labels must align with usable rows.")

    if labels is not None:
        train_idx, test_idx = train_test_split(
            positions,
            test_size=config.test_size,
            random_state=config.random_seed,
            shuffle=True,
            stratify=labels,
        )
    else:
        train_idx, test_idx = train_test_split(
            positions,
            test_size=config.test_size,
            random_state=config.random_seed,
            shuffle=True,
        )

    # Sort so that predictions and evaluation iterate rows in dataset order.
    train_sorted = np.sort(train_idx)
    test_sorted = np.sort(test_idx)
    summary = SplitSummary(
        total_rows=total_rows,
        usable_rows=n_usable_rows,
        excluded_rows=excluded_rows,
        train_rows=int(train_sorted.size),
        test_rows=int(test_sorted.size),
        test_fraction=round(int(test_sorted.size) / n_usable_rows, 6),
        random_seed=config.random_seed,
        stratify_requested=config.stratify,
        strategy="stratified" if labels is not None else "random",
    )
    return SplitIndices(train=train_sorted, test=test_sorted, summary=summary)
