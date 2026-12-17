"""Splitting and preprocessing tests, including proof of train-only fitting."""

from collections import Counter

import numpy as np
import polars as pl
import pytest
from sklearn.linear_model import LogisticRegression, Ridge

from app.engines.ml.engine import MLExperimentEngine
from app.engines.ml.preprocessing import (
    build_feature_matrix,
    build_feature_matrix_from_rows,
    build_preprocessor,
    split_feature_columns,
)
from app.engines.ml.schemas import ExperimentConfig, PreprocessingConfig, SplitConfig
from app.engines.ml.splitting import split_dataset
from tests.ml_helpers import (
    classification_payload,
    make_classification_frame,
    make_settings,
)


# --------------------------------------------------------------------- splits
def test_split_is_reproducible_for_same_seed():
    config = SplitConfig(test_size=0.25, random_seed=123, stratify=True)
    first = split_dataset(100, total_rows=100, excluded_rows=0, config=config, stratify_labels=["a"] * 50 + ["b"] * 50)
    second = split_dataset(100, total_rows=100, excluded_rows=0, config=config, stratify_labels=["a"] * 50 + ["b"] * 50)
    assert np.array_equal(first.train, second.train)
    assert np.array_equal(first.test, second.test)
    assert first.summary == second.summary


def test_different_seed_changes_split():
    labels = ["a"] * 50 + ["b"] * 50
    first = split_dataset(100, total_rows=100, excluded_rows=0, config=SplitConfig(random_seed=1, stratify=True), stratify_labels=labels)
    second = split_dataset(100, total_rows=100, excluded_rows=0, config=SplitConfig(random_seed=2, stratify=True), stratify_labels=labels)
    assert not np.array_equal(first.test, second.test)


def test_split_sizes_and_index_partition():
    split = split_dataset(90, total_rows=95, excluded_rows=5, config=SplitConfig(test_size=0.2, random_seed=42, stratify=False))
    assert split.summary.total_rows == 95
    assert split.summary.usable_rows == 90
    assert split.summary.excluded_rows == 5
    assert split.summary.test_rows == 18
    assert split.summary.train_rows == 72
    assert split.summary.strategy == "random"
    combined = np.concatenate([split.train, split.test])
    assert np.array_equal(np.sort(combined), np.arange(90))
    assert split.test.tolist() == sorted(split.test.tolist())


def test_stratified_split_preserves_class_balance():
    labels = ["a"] * 60 + ["b"] * 30 + ["c"] * 10
    split = split_dataset(100, total_rows=100, excluded_rows=0, config=SplitConfig(test_size=0.2, random_seed=7, stratify=True), stratify_labels=labels)
    assert split.summary.strategy == "stratified"
    test_labels = [labels[i] for i in split.test]
    train_labels = [labels[i] for i in split.train]
    test_counts = Counter(test_labels)
    assert test_counts["a"] == 12 and test_counts["b"] == 6 and test_counts["c"] == 2
    assert len(train_labels) == 80
    assert set(test_counts) == {"a", "b", "c"}


def test_split_rejects_too_few_rows():
    with pytest.raises(ValueError):
        split_dataset(1, total_rows=1, excluded_rows=0, config=SplitConfig())


def test_split_rejects_misaligned_labels():
    with pytest.raises(ValueError):
        split_dataset(10, total_rows=10, excluded_rows=0, config=SplitConfig(), stratify_labels=["a", "b"])


# ------------------------------------------------------------- feature matrix
def test_split_feature_columns_preserves_order():
    df = pl.DataFrame({"a": [1.0], "b": ["x"], "c": [2], "d": [True]})
    numeric, categorical = split_feature_columns(df, ["b", "a", "d", "c"])
    assert numeric == ["a", "c"]
    assert categorical == ["b", "d"]
    assert df.schema["d"].is_numeric() is False


def test_build_feature_matrix_handles_nulls_and_types():
    df = pl.DataFrame(
        {
            "num": [1.5, None, 3.0],
            "txt": ["a", None, "c"],
            "flag": [True, False, None],
            "day": ["2024-01-02", "2024-01-03", "2024-01-04"],
        }
    ).with_columns(pl.col("day").str.to_date())
    features = ["num", "txt", "flag", "day"]
    numeric, categorical = split_feature_columns(df, features)
    assert numeric == ["num"] and categorical == ["txt", "flag", "day"]
    matrix = build_feature_matrix(df, features, numeric, categorical)
    assert matrix.shape == (3, 4)
    assert matrix[0, 0] == 1.5 and np.isnan(matrix[1, 0])
    assert matrix[0, 1] == "a" and np.isnan(matrix[1, 1])
    assert matrix[0, 2] == "true" and matrix[1, 2] == "false" and np.isnan(matrix[2, 2])
    assert matrix[0, 3] == "2024-01-02"


def test_build_feature_matrix_from_rows_converts_missing_and_booleans():
    matrix = build_feature_matrix_from_rows(
        [
            {"x": 2, "cat": True, "txt": 5},
            {"x": None, "cat": None, "txt": None},
        ],
        ["x", "cat", "txt"],
        numeric_columns=["x"],
    )
    assert matrix[0, 0] == 2.0 and np.isnan(matrix[1, 0])
    assert matrix[0, 1] == "true" and np.isnan(matrix[1, 1])
    assert matrix[0, 2] == "5" and np.isnan(matrix[1, 2])


# ----------------------------------------------------- preprocessing pipeline
FEATURES = ["x", "txt"]
NUMERIC = ["x"]
CATEGORICAL = ["txt"]


def rows_matrix(rows) -> np.ndarray:
    """Object matrix mirroring build_feature_matrix (None -> NaN missing marker)."""
    matrix = np.empty((len(rows), len(rows[0])), dtype=object)
    for row_index, row in enumerate(rows):
        for column_index, value in enumerate(row):
            matrix[row_index, column_index] = np.nan if value is None else value
    return matrix


def fit_pipeline(train_rows, train_y, preprocessing: PreprocessingConfig):
    from sklearn.pipeline import Pipeline

    matrix = rows_matrix(train_rows)
    preprocessor = build_preprocessor(preprocessing, FEATURES, NUMERIC, CATEGORICAL)
    model = LogisticRegression() if set(train_y) and isinstance(train_y[0], str) else Ridge()
    pipeline = Pipeline([("preprocess", preprocessor), ("model", model)])
    pipeline.fit(matrix, train_y)
    return pipeline


def test_numeric_mean_imputation_and_scaling_fit_on_train_only():
    # Training rows: x = [0, 2, None, 4] -> imputed [0, 2, 2, 4], mean 2, std sqrt(2).
    # Test rows contain huge outliers (1000) that would distort any full-data fit.
    train = [[0.0, "a"], [2.0, "a"], [None, "b"], [4.0, "b"]]
    test = [[1000.0, "a"], [2000.0, "zzz"]]
    config = PreprocessingConfig(
        numerical={"missing_strategy": "mean", "fill_value": 0.0, "scaling": "standard"},
        categorical={"missing_strategy": "most_frequent", "fill_value": "missing", "encoding": "onehot"},
    )
    pipeline = fit_pipeline(train, ["no", "no", "yes", "yes"], config)
    num = pipeline.named_steps["preprocess"].named_transformers_["num"]
    assert num.named_steps["imputer"].statistics_[0] == pytest.approx(2.0)
    assert num.named_steps["scaler"].mean_[0] == pytest.approx(2.0)
    expected_std = np.std([0.0, 2.0, 2.0, 4.0])
    assert num.named_steps["scaler"].scale_[0] == pytest.approx(expected_std)
    transformed = pipeline.named_steps["preprocess"].transform(rows_matrix(test))
    # Test rows use the training mean/std (fit on train only): (1000 - 2) / std.
    expected = (1000.0 - 2.0) / expected_std
    assert transformed[0, 0] == pytest.approx(expected)
    assert transformed[1, 0] == pytest.approx((2000.0 - 2.0) / expected_std)


def test_numeric_median_and_minmax_use_train_statistics_only():
    train = [[0.0, "a"], [1.0, "a"], [100.0, "b"], [None, "b"]]
    test = [[-500.0, "a"], [5000.0, "b"]]
    config = PreprocessingConfig(
        numerical={"missing_strategy": "median", "fill_value": 0.0, "scaling": "minmax"},
        categorical={"missing_strategy": "constant", "fill_value": "MISSING", "encoding": "onehot"},
    )
    pipeline = fit_pipeline(train, [1.0, 2.0, 3.0, 4.0], config)
    num = pipeline.named_steps["preprocess"].named_transformers_["num"]
    assert num.named_steps["imputer"].statistics_[0] == pytest.approx(1.0)
    scaler = num.named_steps["scaler"]
    assert scaler.data_min_[0] == pytest.approx(0.0)
    assert scaler.data_max_[0] == pytest.approx(100.0)
    transformed = pipeline.named_steps["preprocess"].transform(rows_matrix(test))
    # Unseen extreme values are still transformed with train min/max (leak-free:
    # min/max were not taken from the test rows).
    assert transformed[0, 0] == pytest.approx(-5.0)
    assert transformed[1, 0] == pytest.approx(50.0)


def test_numeric_constant_imputation_and_no_scaling():
    train = [[None, "a"], [3.0, "b"], [5.0, "a"], [7.0, "b"]]
    config = PreprocessingConfig(
        numerical={"missing_strategy": "constant", "fill_value": -1.5, "scaling": "none"},
        categorical={"missing_strategy": "most_frequent", "fill_value": "missing", "encoding": "onehot"},
    )
    pipeline = fit_pipeline(train, [0.0, 1.0, 2.0, 3.0], config)
    num = pipeline.named_steps["preprocess"].named_transformers_["num"]
    assert list(num.named_steps) == ["imputer"]
    assert num.named_steps["imputer"].statistics_[0] == pytest.approx(-1.5)
    transformed = pipeline.named_steps["preprocess"].transform(
        rows_matrix([[None, "a"], [4.0, "a"]])
    )
    assert transformed[0, 0] == pytest.approx(-1.5)
    assert transformed[1, 0] == pytest.approx(4.0)


def test_categorical_imputation_and_unknown_category_handling():
    # Train contains categories a/b, missing values and no "unseen"/"c".
    train = [[1.0, "a"], [2.0, None], [3.0, "a"], [4.0, "b"]]
    config = PreprocessingConfig(
        numerical={"missing_strategy": "mean", "fill_value": 0.0, "scaling": "none"},
        categorical={"missing_strategy": "most_frequent", "fill_value": "missing", "encoding": "onehot"},
    )
    pipeline = fit_pipeline(train, ["no", "no", "yes", "yes"], config)
    pre = pipeline.named_steps["preprocess"]
    cat_pipeline = pre.named_transformers_["cat"]
    categories = list(cat_pipeline.named_steps["onehot"].categories_[0])
    # "c" and "unseen" only appear in test data below: they must NOT be learned.
    assert categories == ["a", "b"]
    assert cat_pipeline.named_steps["imputer"].statistics_[0] == "a"
    transformed = pre.transform(
        rows_matrix(
            [
                [1.0, "a"],      # known category
                [1.0, None],     # imputed to most frequent training category "a"
                [1.0, "unseen"], # unknown category -> ignored (all zeros)
                [1.0, "c"],      # test-only category -> ignored
            ]
        )
    )
    # Columns: x (1), one-hot a, one-hot b.
    assert transformed[0, 1] == 1.0 and transformed[0, 2] == 0.0
    assert transformed[1, 1] == 1.0 and transformed[1, 2] == 0.0
    assert transformed[2, 1] == 0.0 and transformed[2, 2] == 0.0
    assert transformed[3, 1] == 0.0 and transformed[3, 2] == 0.0


def test_categorical_constant_imputation_learns_configured_fill_value():
    train = [[1.0, None], [2.0, "a"], [3.0, None], [4.0, "a"]]
    config = PreprocessingConfig(
        numerical={"missing_strategy": "mean", "fill_value": 0.0, "scaling": "none"},
        categorical={"missing_strategy": "constant", "fill_value": "MISSING", "encoding": "onehot"},
    )
    pipeline = fit_pipeline(train, ["no", "no", "yes", "yes"], config)
    cat_pipeline = pipeline.named_steps["preprocess"].named_transformers_["cat"]
    assert list(cat_pipeline.named_steps["onehot"].categories_[0]) == ["MISSING", "a"]
    assert cat_pipeline.named_steps["imputer"].statistics_[0] == "MISSING"


@pytest.mark.parametrize("strategy", ["mean", "median", "constant"])
@pytest.mark.parametrize("scaling", ["standard", "minmax", "none"])
@pytest.mark.parametrize("cat_strategy", ["most_frequent", "constant"])
def test_all_preprocessing_combinations_fit_and_predict(strategy, scaling, cat_strategy):
    train = [[1.0, "a"], [None, "b"], [3.0, None], [5.0, "a"], [7.0, "b"], [9.0, "a"]]
    config = PreprocessingConfig(
        numerical={"missing_strategy": strategy, "fill_value": 0.0, "scaling": scaling},
        categorical={"missing_strategy": cat_strategy, "fill_value": "NA", "encoding": "onehot"},
    )
    pipeline = fit_pipeline(train, ["no", "no", "yes", "yes", "yes", "no"], config)
    predictions = pipeline.predict(rows_matrix([[None, None], [2.0, "fresh"]]))
    assert len(predictions) == 2


# ------------------------------------------------ engine-level leakage proof
def test_engine_fits_preprocessing_on_training_split_only(tmp_path):
    df = make_classification_frame(n=120, seed=21, with_missing=True)
    settings = make_settings(tmp_path)
    engine = MLExperimentEngine(settings)
    config = ExperimentConfig(**classification_payload())
    data = engine.prepare(df, config)
    bundle = engine.train_single(data, "logistic_regression", {"C": 1.0, "max_iter": 1000})
    pre = bundle.fitted_pipeline.named_steps["preprocess"]
    num = pre.named_transformers_["num"]
    cat = pre.named_transformers_["cat"]

    # Expected statistics computed ONLY from X_train.
    x_train = np.asarray(data.X_train[:, 0], dtype=float)
    observed_train = x_train[~np.isnan(x_train)]
    imputed_train = np.where(np.isnan(x_train), observed_train.mean(), x_train)
    x_test = np.asarray(data.X_test[:, 0], dtype=float)
    assert not np.isnan(x_test).all()
    assert num.named_steps["imputer"].statistics_[0] == pytest.approx(observed_train.mean())
    assert num.named_steps["scaler"].mean_[0] == pytest.approx(observed_train.mean())
    assert num.named_steps["scaler"].scale_[0] == pytest.approx(imputed_train.std(ddof=0))

    # The fitted statistics must differ from what a leaky full-dataset fit would give.
    full_observed = np.concatenate([observed_train, x_test[~np.isnan(x_test)]])
    full_imputed_std = np.where(
        np.isnan(np.concatenate([x_train, x_test])),
        full_observed.mean(),
        np.concatenate([x_train, x_test]),
    ).std(ddof=0)
    assert abs(float(observed_train.mean()) - float(full_observed.mean())) > 1e-6
    assert abs(imputed_train.std(ddof=0) - full_imputed_std) > 1e-6
    assert num.named_steps["scaler"].mean_[0] != pytest.approx(full_observed.mean())

    # One-hot vocabulary equals the categories present in X_train only.
    train_categories = sorted(
        {str(value) for value in data.X_train[:, 2] if not (isinstance(value, float) and np.isnan(value))}
    )
    assert list(cat.named_steps["onehot"].categories_[0]) == train_categories
    test_values = {
        str(value)
        for value in data.X_test[:, 2]
        if not (isinstance(value, float) and np.isnan(value))
    }
    all_values = train_categories + sorted(test_values - set(train_categories))
    full_categories = sorted(set(all_values))
    if set(test_values) - set(train_categories):
        assert list(cat.named_steps["onehot"].categories_[0]) != full_categories

    # Transform is stateless: transforming the test split does not change fitted stats.
    before = (
        num.named_steps["scaler"].mean_.copy(),
        num.named_steps["scaler"].scale_.copy(),
        list(cat.named_steps["onehot"].categories_[0]),
    )
    bundle.fitted_pipeline.named_steps["preprocess"].transform(data.X_test)
    after = (
        num.named_steps["scaler"].mean_,
        num.named_steps["scaler"].scale_,
        list(cat.named_steps["onehot"].categories_[0]),
    )
    assert np.array_equal(before[0], after[0])
    assert np.array_equal(before[1], after[1])
    assert before[2] == after[2]


def test_regularization_objective_not_affected_by_test_rows(tmp_path):
    """Training with wild test-set values must not change fitted preprocessing."""
    df = make_classification_frame(n=100, seed=5)
    settings = make_settings(tmp_path)
    engine = MLExperimentEngine(settings)
    config = ExperimentConfig(
        **classification_payload(
            preprocessing={
                "numerical": {"missing_strategy": "mean", "fill_value": 0.0, "scaling": "minmax"},
                "categorical": {"missing_strategy": "most_frequent", "fill_value": "missing", "encoding": "onehot"},
            }
        )
    )
    data = engine.prepare(df, config)
    bundle = engine.train_single(data, "logistic_regression", {"C": 1.0, "max_iter": 1000})
    num = bundle.fitted_pipeline.named_steps["preprocess"].named_transformers_["num"]
    train_col = np.asarray(data.X_train[:, 0], dtype=float)
    observed = train_col[~np.isnan(train_col)]
    test_col = np.asarray(data.X_test[:, 0], dtype=float)
    observed_test = test_col[~np.isnan(test_col)]
    full = np.concatenate([observed, observed_test])
    assert num.named_steps["scaler"].data_min_[0] == pytest.approx(observed.min())
    assert num.named_steps["scaler"].data_max_[0] == pytest.approx(observed.max())
    assert num.named_steps["scaler"].data_max_[0] != pytest.approx(full.max()) or (
        num.named_steps["scaler"].data_min_[0] != pytest.approx(full.min())
    )
