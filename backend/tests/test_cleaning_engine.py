"""Deterministic tests for the Polars cleaning engine.

Every test builds a tiny explicit DataFrame, runs a real pipeline through the
engine and asserts concrete values, dtypes, row/column counts and impact
metrics. No mocks and no sampling.
"""

import datetime as dt
import math

import polars as pl
import pytest

from app.engines.cleaning.engine import PolarsCleaningEngine
from app.engines.cleaning.preview import (
    build_changes,
    sanitize_value,
    serialize_rows,
    summarize_frame,
)
from app.engines.cleaning.schemas import CleaningOperation


def op(op_id, type_, columns=None, **config):
    return CleaningOperation(id=op_id, type=type_, columns=columns or [], config=config)


def run(df, *ops):
    return PolarsCleaningEngine().run(df, list(ops))


def assert_valid(outcome):
    assert outcome.valid, outcome.errors
    assert outcome.result_df is not None
    return outcome.result_df


# ============================================================== missing values
def test_mean_imputation_numeric_int_whole_value_preserves_int():
    df = pl.DataFrame({"age": [10, None, 30]})
    outcome = run(df, op("1", "fill_missing", ["age"], strategy="mean"))
    result = assert_valid(outcome)
    assert result["age"].to_list() == [10, 20, 30]
    assert result.schema["age"] == pl.Int64
    assert outcome.executions[0].affected_values == 1
    assert outcome.executions[0].affected_rows == 1
    assert outcome.executions[0].details["fill_values"] == {"age": 20.0}


def test_mean_imputation_promotes_int_column_when_mean_is_fractional():
    df = pl.DataFrame({"age": [10, None, 21]})
    result = assert_valid(run(df, op("1", "fill_missing", ["age"], strategy="mean")))
    assert result["age"].dtype == pl.Float64
    assert result["age"].to_list() == [10.0, 15.5, 21.0]


def test_mean_imputation_replaces_null_and_nan_in_float_column():
    df = pl.DataFrame({"score": [10.0, None, 30.0, float("nan")]})
    outcome = run(df, op("1", "fill_missing", ["score"], strategy="mean"))
    result = assert_valid(outcome)
    assert result["score"].to_list() == [10.0, 20.0, 30.0, 20.0]
    assert outcome.executions[0].affected_values == 2
    assert outcome.validations[0].estimated_affected == 2


def test_median_imputation():
    df = pl.DataFrame({"x": [1.0, 2.0, None, 3.0, 4.0]})
    outcome = run(df, op("1", "fill_missing", ["x"], strategy="median"))
    result = assert_valid(outcome)
    assert result["x"].to_list() == [1.0, 2.0, 2.5, 3.0, 4.0]
    assert outcome.executions[0].details["fill_values"] == {"x": 2.5}


def test_categorical_mode_imputation_tie_breaks_deterministically():
    df = pl.DataFrame(
        {
            "city": ["Paris", "London", "Paris", "London", None, "Berlin"],
            "flag": [True, None, False, None, None, None],
        }
    )
    # Paris/London tie at 2 -> lexicographically smallest wins ("London").
    outcome = run(df, op("1", "fill_missing", ["city"], strategy="mode"))
    result = assert_valid(outcome)
    assert result["city"].to_list() == ["Paris", "London", "Paris", "London", "London", "Berlin"]
    # True/False tie at 1 -> smallest (False) wins.
    outcome_flag = run(df, op("1", "fill_missing", ["flag"], strategy="mode"))
    result_flag = assert_valid(outcome_flag)
    assert result_flag["flag"].to_list() == [True, False, False, False, False, False]


def test_constant_imputation_numeric_text_boolean():
    df = pl.DataFrame(
        {
            "age": pl.Series([1, None, 3], dtype=pl.Int64),
            "city": pl.Series(["a", None, "c"], dtype=pl.String),
            "active": pl.Series([True, None, False], dtype=pl.Boolean),
        }
    )
    outcome = run(
        df,
        op("1", "fill_missing", ["age"], strategy="constant", value="7"),
        op("2", "fill_missing", ["city"], strategy="constant", value="Unknown"),
        op("3", "fill_missing", ["active"], strategy="constant", value="true"),
    )
    result = assert_valid(outcome)
    assert result["age"].to_list() == [1, 7, 3]
    assert result["age"].dtype == pl.Int64
    assert result["city"].to_list() == ["a", "Unknown", "c"]
    assert result["active"].to_list() == [True, True, False]
    assert [e.affected_values for e in outcome.executions] == [1, 1, 1]


def test_constant_imputation_rejects_wrong_constant_type():
    df = pl.DataFrame({"age": [1, None], "city": ["a", None]})
    bad_age = run(df, op("1", "fill_missing", ["age"], strategy="constant", value="abc"))
    assert not bad_age.valid
    assert "config.value must be a number" in bad_age.validations[0].errors[0]
    bad_city = run(df, op("1", "fill_missing", ["city"], strategy="constant", value=5))
    assert not bad_city.valid
    assert "config.value must be a string" in bad_city.validations[0].errors[0]


def test_zero_imputation_numeric_and_nan():
    df = pl.DataFrame(
        {
            "n": pl.Series([1, None, 3], dtype=pl.Int64),
            "f": pl.Series([1.5, float("nan"), None], dtype=pl.Float64),
        }
    )
    outcome = run(
        df,
        op("1", "fill_missing", ["n", "f"], strategy="zero"),
    )
    result = assert_valid(outcome)
    assert result["n"].to_list() == [1, 0, 3]
    assert result["n"].dtype == pl.Int64
    assert result["f"].to_list() == [1.5, 0.0, 0.0]
    assert outcome.executions[0].affected_values == 3
    assert outcome.executions[0].affected_rows == 2


def test_missing_value_validation_rejects_incompatible_strategies():
    df = pl.DataFrame({"age": [1, None], "city": ["a", None]})
    # mean on text
    assert not run(df, op("1", "fill_missing", ["city"], strategy="mean")).valid
    # mode on numeric
    outcome = run(df, op("1", "fill_missing", ["age"], strategy="mode"))
    assert not outcome.valid
    assert "applies to text or boolean" in outcome.validations[0].errors[0]
    # constant required
    outcome = run(df, op("1", "fill_missing", ["age"], strategy="constant"))
    assert not outcome.valid
    assert "config.value is required" in outcome.validations[0].errors[0]


def test_all_missing_column_fails_mean_median_mode_but_zero_and_constant_work():
    df = pl.DataFrame(
        {
            "empty_num": pl.Series([None, None], dtype=pl.Float64),
            "empty_str": pl.Series([None, None], dtype=pl.String),
        }
    )
    for strategy in ("mean", "median"):
        outcome = run(df, op("1", "fill_missing", ["empty_num"], strategy=strategy))
        assert not outcome.valid
        assert "contains only missing values" in outcome.validations[0].errors[0]
    outcome = run(df, op("1", "fill_missing", ["empty_str"], strategy="mode"))
    assert not outcome.valid
    assert "contains only missing values" in outcome.validations[0].errors[0]

    zero = assert_valid(run(df, op("1", "fill_missing", ["empty_num"], strategy="zero")))
    assert zero["empty_num"].to_list() == [0.0, 0.0]
    constant = assert_valid(
        run(df, op("1", "fill_missing", ["empty_str"], strategy="constant", value="n/a"))
    )
    assert constant["empty_str"].to_list() == ["n/a", "n/a"]


def test_drop_missing_rows_all_columns_and_selected_columns():
    df = pl.DataFrame(
        {
            "a": [1, None, 3, 4],
            "b": ["x", "y", None, "w"],
            "c": [1.0, float("nan"), 3.0, 4.0],
        }
    )
    all_cols = assert_valid(run(df, op("1", "drop_missing_rows")))
    # row 1 (a null) and row 2 (b null, c NaN) dropped.
    assert all_cols.height == 2
    assert all_cols["a"].to_list() == [1, 4]

    subset = run(df, op("1", "drop_missing_rows", ["a", "b"]))
    result = assert_valid(subset)
    # row 1 and row 2 dropped, row 0 has b="x", row 3 all present.
    assert result.height == 2
    assert subset.executions[0].affected_rows == 2
    assert result["a"].to_list() == [1, 4]

    # Selecting only 'b' keeps the row whose 'a' is null.
    only_b = assert_valid(run(df, op("1", "drop_missing_rows", ["b"])))
    assert only_b.height == 3
    assert only_b["b"].to_list() == ["x", "y", "w"]


def test_drop_missing_columns_all_and_selected():
    df = pl.DataFrame({"a": [1, None], "b": [2, 3], "c": [None, None]})
    outcome = run(df, op("1", "drop_missing_columns"))
    result = assert_valid(outcome)
    assert result.columns == ["b"]
    assert outcome.executions[0].details["dropped_columns"] == ["a", "c"]
    assert outcome.executions[0].affected_columns == 2
    assert outcome.executions[0].details["missing_values_removed"] == 3

    selected = run(df, op("1", "drop_missing_columns", ["b"]))
    selected_result = assert_valid(selected)
    assert selected_result.columns == ["a", "b", "c"]
    assert selected.validations[0].warnings  # no-op warning
    assert selected.executions[0].affected_columns == 0


def test_drop_missing_columns_refuses_to_remove_every_column():
    df = pl.DataFrame({"a": [1, None]})
    outcome = run(df, op("1", "drop_missing_columns"))
    assert not outcome.valid
    assert "at least one column must remain" in outcome.validations[0].errors[0]


# =================================================================== duplicates
def test_remove_duplicates_all_columns_keep_first_and_last():
    df = pl.DataFrame(
        {
            "id": [1, 2, 1, 1],
            "value": ["a", "b", "a", "c"],
        }
    )
    first = run(df, op("1", "remove_duplicates", keep="first"))
    result_first = assert_valid(first)
    assert result_first.to_dicts() == [
        {"id": 1, "value": "a"},
        {"id": 2, "value": "b"},
        {"id": 1, "value": "c"},
    ]
    assert first.executions[0].affected_rows == 1

    last = run(df, op("1", "remove_duplicates", keep="last"))
    result_last = assert_valid(last)
    assert result_last.to_dicts() == [
        {"id": 2, "value": "b"},
        {"id": 1, "value": "a"},
        {"id": 1, "value": "c"},
    ]
    assert last.executions[0].affected_rows == 1


def test_remove_duplicates_selected_columns():
    df = pl.DataFrame({"id": [1, 1, 2, 2], "score": [10, 20, 5, 5]})
    outcome = run(
        df,
        op("1", "remove_duplicates", ["id"], keep="first"),
    )
    result = assert_valid(outcome)
    assert result.to_dicts() == [{"id": 1, "score": 10}, {"id": 2, "score": 5}]
    assert outcome.executions[0].affected_rows == 2
    assert outcome.executions[0].details["basis_columns"] == ["id"]
    assert outcome.executions[0].details["all_columns"] is False

    # Selected-column duplicate detection keeps rows that differ in score.
    selected = run(df, op("1", "remove_duplicates", ["id", "score"]))
    assert assert_valid(selected).height == 3


def test_remove_duplicates_preview_counts_accurately():
    df = pl.DataFrame({"a": [1, 1, 2], "b": ["x", "x", "y"]})
    before = summarize_frame(df)
    after = summarize_frame(pl.DataFrame({"a": [1, 2], "b": ["x", "y"]}))
    assert before.duplicate_rows == 1
    assert after.duplicate_rows == 0


# ================================================================ type conversion
def test_string_to_integer_reject_and_null_policies():
    df = pl.DataFrame({"s": ["1", "2", "abc", "3.5", "", None]})
    rejected = run(df, op("1", "convert_type", ["s"], target="integer", on_invalid="reject"))
    assert not rejected.valid
    error = rejected.validations[0].errors[0]
    assert "3 value(s) cannot be converted to integer" in error
    assert "'abc'" in error

    null_policy = run(
        df, op("1", "convert_type", ["s"], target="integer", on_invalid="null")
    )
    result = assert_valid(null_policy)
    assert result.schema["s"] == pl.Int64
    assert result["s"].to_list() == [1, 2, None, None, None, None]
    execution = null_policy.executions[0]
    assert execution.details["invalid_counts"] == {"s": 3}
    assert execution.details["invalid_samples"]["s"] == ["'abc'", "'3.5'", "''"]
    assert execution.details["invalid_values_total"] == 3
    assert any("will be set to null" in w for w in null_policy.warnings)


def test_integer_and_boolean_to_float():
    df = pl.DataFrame(
        {
            "i": [1, 2],
            "b": [True, False],
        }
    )
    outcome = run(
        df,
        op("1", "convert_type", ["i", "b"], target="float"),
    )
    result = assert_valid(outcome)
    assert result.schema["i"] == pl.Float64
    assert result.schema["b"] == pl.Float64
    assert result["i"].to_list() == [1.0, 2.0]
    assert result["b"].to_list() == [1.0, 0.0]


def test_string_to_boolean_with_invalid_policy():
    df = pl.DataFrame({"s": ["true", "FALSE", " yes ", "no", "1", "0", "maybe", None]})
    outcome = run(
        df,
        op("1", "convert_type", ["s"], target="boolean", on_invalid="null"),
    )
    result = assert_valid(outcome)
    assert result.schema["s"] == pl.Boolean
    assert result["s"].to_list() == [True, False, True, False, True, False, None, None]
    assert outcome.executions[0].details["invalid_counts"] == {"s": 1}
    assert outcome.executions[0].details["invalid_samples"] == {"s": ["'maybe'"]}

    rejected = run(df, op("1", "convert_type", ["s"], target="boolean"))
    assert not rejected.valid
    assert "on_invalid to 'null'" in rejected.validations[0].errors[0]


def test_numeric_and_boolean_conversions():
    df = pl.DataFrame(
        {
            "i": [0, 1, 2, None],
            "f": [0.0, 1.0, 2.5, None],
            "b": [True, False, None, None],
        }
    )
    outcome = run(
        df,
        op("1", "convert_type", ["b"], target="integer"),
        op("2", "convert_type", ["i"], target="boolean", on_invalid="null"),
        op("3", "convert_type", ["f"], target="integer", on_invalid="null"),
    )
    result = assert_valid(outcome)
    assert result.schema["b"] == pl.Int64
    assert result.schema["i"] == pl.Boolean
    assert result.schema["f"] == pl.Int64
    assert result["b"].to_list() == [1, 0, None, None]
    assert result["i"].to_list() == [False, True, None, None]
    assert result["f"].to_list() == [0, 1, None, None]
    assert outcome.executions[1].details["invalid_counts"] == {"i": 1}
    assert outcome.executions[2].details["invalid_counts"] == {"f": 1}


def test_float_to_integer_detects_fractional_values_and_nan():
    df = pl.DataFrame({"f": [1.0, 1.5, 2.0, float("nan"), None]})
    outcome = run(
        df,
        op("1", "convert_type", ["f"], target="integer", on_invalid="null"),
    )
    result = assert_valid(outcome)
    assert result["f"].to_list() == [1, None, 2, None, None]
    assert outcome.executions[0].details["invalid_counts"] == {"f": 1}
    assert outcome.executions[0].details["invalid_samples"] == {"f": ["1.5"]}

    rejected = run(df, op("1", "convert_type", ["f"], target="integer"))
    assert not rejected.valid


def test_string_to_date_and_datetime_and_back():
    df = pl.DataFrame(
        {
            "d": ["2024-01-01", " 2024-12-31 ", "01/02/2024", None],
            "ts": ["2024-01-01 10:00:00", "2024-01-02T11:30:00", "not-a-date", None],
        }
    )
    outcome = run(
        df,
        op("1", "convert_type", ["d"], target="date", on_invalid="null"),
        op("2", "convert_type", ["ts"], target="datetime", on_invalid="null"),
    )
    result = assert_valid(outcome)
    assert result.schema["d"] == pl.Date
    assert result.schema["ts"] == pl.Datetime("us")
    assert result["d"].to_list() == [dt.date(2024, 1, 1), dt.date(2024, 12, 31), None, None]
    assert result["ts"].to_list() == [
        dt.datetime(2024, 1, 1, 10, 0),
        dt.datetime(2024, 1, 2, 11, 30),
        None,
        None,
    ]
    assert outcome.validations[0].errors == []
    assert "1 value(s) cannot be converted to date" in outcome.validations[0].warnings[0]
    assert outcome.executions[0].details["invalid_counts"] == {"d": 1}
    assert outcome.executions[1].details["invalid_counts"] == {"ts": 1}

    # date -> datetime -> date and date -> string without invalid values.
    roundtrip = run(
        pl.DataFrame({"d": [dt.date(2024, 2, 3), None]}),
        op("1", "convert_type", ["d"], target="datetime"),
        op("2", "convert_type", ["d"], target="date"),
        op("3", "convert_type", ["d"], target="string"),
    )
    roundtrip_result = assert_valid(roundtrip)
    assert roundtrip_result.schema["d"] == pl.String
    assert roundtrip_result["d"].to_list() == ["2024-02-03", None]


def test_date_to_datetime_midnight():
    df = pl.DataFrame({"d": [dt.date(2024, 3, 4), None]})
    result = assert_valid(run(df, op("1", "convert_type", ["d"], target="datetime")))
    assert result.schema["d"] == pl.Datetime("us")
    assert result["d"].to_list() == [dt.datetime(2024, 3, 4, 0, 0), None]


def test_incompatible_type_conversions_are_rejected():
    df = pl.DataFrame({"d": [dt.date(2024, 1, 1)], "n": [1]})
    outcome = run(
        df,
        op("1", "convert_type", ["d"], target="integer"),
        op("2", "convert_type", ["n"], target="date"),
    )
    assert not outcome.valid
    assert "Cannot convert type Date to integer" in outcome.validations[0].errors[0]
    assert outcome.validations[1].status == "skipped"


# ====================================================================== columns
def test_rename_column_preserves_values_and_position():
    df = pl.DataFrame({"a": [1, 2], "b": ["x", "y"], "c": [1.5, 2.5]})
    outcome = run(df, op("1", "rename_column", ["b"], new_name="label"))
    result = assert_valid(outcome)
    assert result.columns == ["a", "label", "c"]
    assert result["label"].to_list() == ["x", "y"]
    assert outcome.executions[0].affected_columns == 1


def test_rename_column_validation():
    df = pl.DataFrame({"a": [1], "b": [2]})
    duplicate = run(df, op("1", "rename_column", ["a"], new_name="b"))
    assert not duplicate.valid
    assert "already exists" in duplicate.validations[0].errors[0]

    empty = run(df, op("1", "rename_column", ["a"], new_name="  "))
    assert not empty.valid
    assert "non-empty" in empty.validations[0].errors[0]

    two_cols = run(df, op("1", "rename_column", ["a", "b"], new_name="c"))
    assert not two_cols.valid
    assert "exactly one column" in two_cols.validations[0].errors[0]


def test_drop_columns_and_validation():
    df = pl.DataFrame({"a": [1, 2], "b": ["x", "y"], "c": [3.0, 4.0]})
    outcome = run(df, op("1", "drop_columns", ["b"]))
    result = assert_valid(outcome)
    assert result.columns == ["a", "c"]
    assert outcome.executions[0].affected_columns == 1
    assert outcome.executions[0].affected_values == 2

    all_cols = run(df, op("1", "drop_columns", ["a", "b", "c"]))
    assert not all_cols.valid
    assert "at least one column must remain" in all_cols.validations[0].errors[0]

    unknown = run(df, op("1", "drop_columns", ["missing"]))
    assert not unknown.valid
    assert "not found" in unknown.validations[0].errors[0]


def test_reorder_columns_and_validation():
    df = pl.DataFrame({"a": [1], "b": [2], "c": [3]})
    outcome = run(df, op("1", "reorder_columns", order=["c", "a", "b"]))
    result = assert_valid(outcome)
    assert result.columns == ["c", "a", "b"]
    assert outcome.executions[0].affected_columns == 3

    missing = run(df, op("1", "reorder_columns", order=["a", "b"]))
    assert not missing.valid
    assert "missing column" in missing.validations[0].errors[0]

    unknown = run(df, op("1", "reorder_columns", order=["a", "b", "z"]))
    assert not unknown.valid
    assert any("unknown column" in e for e in unknown.validations[0].errors)
    assert any("missing column" in e for e in unknown.validations[0].errors)

    duplicate = run(df, op("1", "reorder_columns", order=["a", "a", "b"]))
    assert not duplicate.valid
    assert any("duplicate" in e for e in duplicate.validations[0].errors)

    with_columns = run(df, op("1", "reorder_columns", ["a"], order=["a", "b", "c"]))
    assert not with_columns.valid


def test_reorder_after_rename_and_drop_uses_projected_schema():
    df = pl.DataFrame({"a": [1], "b": [2], "c": [3]})
    outcome = run(
        df,
        op("1", "rename_column", ["a"], new_name="x"),
        op("2", "drop_columns", ["b"]),
        op("3", "reorder_columns", order=["c", "x"]),
    )
    result = assert_valid(outcome)
    assert result.columns == ["c", "x"]


# ========================================================================= text
def test_string_trim_lower_upper_replace_and_empty_to_null():
    df = pl.DataFrame(
        {
            "name": ["  Alice  ", "BOB", " a.b ", None, ""],
            "code": [" x ", "y", "z", " ", ""],
        }
    )
    outcome = run(
        df,
        op("1", "trim_whitespace", ["name"]),
        op("2", "lowercase", ["name"]),
        op("3", "uppercase", ["code"]),
        op("4", "replace_substring", ["name"], find="a.b", replacement="-"),
        op("5", "empty_to_null", ["name"]),
    )
    result = assert_valid(outcome)
    assert result["name"].to_list() == ["alice", "bob", "-", None, None]
    assert result["code"].to_list() == [" X ", "Y", "Z", " ", ""]
    assert outcome.executions[0].affected_values == 2  # "  Alice  " and " a.b "
    assert outcome.executions[0].details["changed_per_column"] == {"name": 2}
    assert outcome.executions[1].details["changed_per_column"] == {"name": 2}
    assert outcome.executions[2].details["changed_per_column"] == {"code": 3}
    assert outcome.executions[3].details["changed_per_column"] == {"name": 1}
    assert outcome.executions[4].details["changed_per_column"] == {"name": 1}


def test_replace_substring_is_literal_and_can_be_empty():
    df = pl.DataFrame({"s": ["a.b.c", "a+b", None]})
    result = assert_valid(
        run(
            df,
            op("1", "replace_substring", ["s"], find=".", replacement="-"),
            op("2", "replace_substring", ["s"], find="-", replacement=""),
        )
    )
    assert result["s"].to_list() == ["abc", "a+b", None]


def test_empty_to_null_only_affects_exact_empty_strings():
    df = pl.DataFrame({"s": ["", " ", "x", None]})
    outcome = run(df, op("1", "empty_to_null", ["s"]))
    result = assert_valid(outcome)
    assert result["s"].to_list() == [None, " ", "x", None]
    assert outcome.executions[0].affected_values == 1


def test_text_operations_reject_non_text_columns():
    df = pl.DataFrame({"n": [1, 2], "s": ["a", "b"]})
    for op_type in (
        "trim_whitespace",
        "lowercase",
        "uppercase",
        "empty_to_null",
    ):
        outcome = run(df, op("1", op_type, ["n"]))
        assert not outcome.valid
        assert "applies only to text columns" in outcome.validations[0].errors[0]
    replaced = run(df, op("1", "replace_substring", ["n"], find="a", replacement="b"))
    assert not replaced.valid
    empty_find = run(df, op("1", "replace_substring", ["s"], find="", replacement="b"))
    assert not empty_find.valid
    assert "non-empty string" in empty_find.validations[0].errors[0]


# ==================================================================== numerical
def test_min_max_scaling_preserves_missing_and_handles_constant():
    df = pl.DataFrame(
        {
            "x": [0.0, 5.0, 10.0, None, float("nan")],
            "const": [5.0, 5.0, None, 5.0, 5.0],
        }
    )
    outcome = run(
        df,
        op("1", "min_max_scale", ["x"]),
        op("2", "min_max_scale", ["const"]),
    )
    result = assert_valid(outcome)
    assert result.schema["x"] == pl.Float64
    values = result["x"].to_list()
    assert values[:3] == [0.0, 0.5, 1.0]
    assert values[3] is None
    assert math.isnan(values[4])
    assert result["const"].to_list()[:2] == [0.0, 0.0]
    assert result["const"].to_list()[2] is None
    assert any("constant" in w for w in outcome.validations[1].warnings)
    assert outcome.executions[0].affected_values == 3
    assert outcome.executions[0].details["statistics"]["x"] == {
        "min": 0.0,
        "max": 10.0,
        "constant": False,
    }


def test_standardization_uses_population_std():
    df = pl.DataFrame({"x": [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]})
    outcome = run(df, op("1", "standardize", ["x"]))
    result = assert_valid(outcome)
    expected = [-1.5, -0.5, -0.5, -0.5, 0.0, 0.0, 1.0, 2.0]
    for actual, wanted in zip(result["x"].to_list(), expected):
        assert actual == pytest.approx(wanted)
    assert outcome.executions[0].details["statistics"]["x"]["mean"] == pytest.approx(5.0)
    assert outcome.executions[0].details["statistics"]["x"]["std"] == pytest.approx(2.0)
    assert outcome.executions[0].details["method"].startswith("z = (x - mean) / std")


def test_standardization_constant_and_single_value_columns():
    df = pl.DataFrame(
        {
            "c": [3.0, 3.0, None, 3.0],
            "one": [7.0, None, None, None],
        }
    )
    outcome = run(
        df,
        op("1", "standardize", ["c"]),
        op("2", "standardize", ["one"]),
    )
    result = assert_valid(outcome)
    assert result["c"].to_list() == [0.0, 0.0, None, 0.0]
    assert result["one"].to_list() == [0.0, None, None, None]
    assert any("constant" in w for w in outcome.validations[0].warnings)
    assert any("constant" in w for w in outcome.validations[1].warnings)


def test_numerical_transforms_reject_all_missing_and_text_columns():
    df = pl.DataFrame(
        {
            "empty": pl.Series([None, None], dtype=pl.Float64),
            "text": ["a", "b"],
        }
    )
    for op_type in ("min_max_scale", "standardize"):
        assert not run(df, op("1", op_type, ["empty"])).valid
        text = run(df, op("1", op_type, ["text"]))
        assert not text.valid
        assert "applies only to numeric columns" in text.validations[0].errors[0]
    clip_text = run(df, op("1", "clip", ["text"], min=1))
    assert not clip_text.valid


def test_clip_bounds_affected_counts_and_dtype_promotion():
    df = pl.DataFrame({"x": pl.Series([1, 5, 10, -3, None], dtype=pl.Int64)})
    outcome = run(df, op("1", "clip", ["x"], min=2, max=6))
    result = assert_valid(outcome)
    assert result["x"].dtype == pl.Int64
    assert result["x"].to_list() == [2, 5, 6, 2, None]
    assert outcome.executions[0].affected_values == 3
    assert outcome.executions[0].details["affected_per_column"] == {"x": 3}

    # Non-integral bound promotes integer column to Float64.
    promoted = run(df, op("1", "clip", ["x"], max=5.5))
    promoted_result = assert_valid(promoted)
    assert promoted_result["x"].dtype == pl.Float64
    assert promoted_result["x"].to_list() == [1.0, 5.0, 5.5, -3.0, None]

    lower_only = run(df, op("1", "clip", ["x"], min=0))
    assert assert_valid(lower_only)["x"].to_list() == [1, 5, 10, 0, None]
    upper_only = run(df, op("1", "clip", ["x"], max=5))
    assert assert_valid(upper_only)["x"].to_list() == [1, 5, 5, -3, None]


def test_clip_preserves_nan_and_validation_errors():
    df = pl.DataFrame({"x": [1.0, float("nan"), None, 10.0]})
    outcome = run(df, op("1", "clip", ["x"], min=2.0, max=5.0))
    result = assert_valid(outcome)
    values = result["x"].to_list()
    assert values[0] == 2.0
    assert math.isnan(values[1])
    assert values[2] is None
    assert values[3] == 5.0

    for config in ({}, {"min": 5, "max": 2}, {"min": "abc"}, {"min": float("nan")}):
        bad = run(df, op("1", "clip", ["x"], **config))
        assert not bad.valid


# ============================================================ ordering & validation
def test_operation_ordering_changes_the_result():
    df = pl.DataFrame({"g": ["a", "a", "b"], "x": [1.0, None, 4.0]})
    fill_first = run(
        df,
        op("1", "fill_missing", ["x"], strategy="mean"),
        op("2", "remove_duplicates", ["g"], keep="last"),
    )
    result_a = assert_valid(fill_first)
    # Fill runs on [1, 4] -> mean 2.5, then last 'a' row is kept.
    assert result_a.to_dicts() == [{"g": "a", "x": 2.5}, {"g": "b", "x": 4.0}]

    dedupe_first = run(
        df,
        op("1", "remove_duplicates", ["g"], keep="last"),
        op("2", "fill_missing", ["x"], strategy="mean"),
    )
    result_b = assert_valid(dedupe_first)
    # Dedupe removes row x=1, leaving [None, 4] -> mean 4.0.
    assert result_b.to_dicts() == [{"g": "a", "x": 4.0}, {"g": "b", "x": 4.0}]
    assert result_a.to_dicts() != result_b.to_dicts()


def test_type_conversion_then_text_op_uses_projected_dtypes():
    df = pl.DataFrame({"code": [1, 2, 3]})
    outcome = run(
        df,
        op("1", "convert_type", ["code"], target="string"),
        op("2", "replace_substring", ["code"], find="2", replacement="two"),
    )
    result = assert_valid(outcome)
    assert result["code"].to_list() == ["1", "two", "3"]

    # Same text op before conversion is validated against Int64 and rejected.
    reversed_order = run(
        df,
        op("1", "replace_substring", ["code"], find="2", replacement="two"),
        op("2", "convert_type", ["code"], target="string"),
    )
    assert not reversed_order.valid
    assert reversed_order.validations[1].status == "skipped"


def test_validation_reports_columns_before_each_operation():
    df = pl.DataFrame({"a": [1, 2], "b": ["x", "y"], "c": [1.5, 2.5]})
    outcome = run(
        df,
        op("1", "rename_column", ["a"], new_name="alpha"),
        op("2", "drop_columns", ["b"]),
        op("3", "convert_type", ["alpha"], target="float"),
        op("4", "fill_missing", ["a"], strategy="mean"),
        op("5", "drop_columns", ["c"]),
    )
    assert [c.name for c in outcome.validations[0].columns_before] == ["a", "b", "c"]
    assert [c.name for c in outcome.validations[1].columns_before] == ["alpha", "b", "c"]
    assert [c.name for c in outcome.validations[2].columns_before] == ["alpha", "c"]
    assert [c.dtype for c in outcome.validations[2].columns_before] == ["Int64", "Float64"]
    # 'a' was renamed, so op 4 is invalid; its columns_before still shows the state.
    assert outcome.validations[3].status == "invalid"
    assert [c.name for c in outcome.validations[3].columns_before] == ["alpha", "c"]
    assert outcome.validations[4].status == "skipped"
    assert [c.name for c in outcome.validations[4].columns_before] == ["alpha", "c"]


def test_rename_then_reference_old_name_is_rejected_and_subsequent_skipped():
    df = pl.DataFrame({"age": [1, None, 3]})
    outcome = run(
        df,
        op("1", "rename_column", ["age"], new_name="years"),
        op("2", "fill_missing", ["age"], strategy="mean"),
        op("3", "drop_columns", ["years"]),
    )
    assert not outcome.valid
    assert outcome.validations[1].status == "invalid"
    assert "'age'" in outcome.validations[1].errors[0]
    assert outcome.validations[2].status == "skipped"
    assert len(outcome.executions) == 1
    assert any("skipped" in w or "earlier operation is invalid" in w for w in outcome.validations[2].warnings)


def test_pipeline_validation_empty_duplicate_ids_unknown_type_and_keys():
    df = pl.DataFrame({"a": [1, 2]})
    empty = run(df)
    assert not empty.valid
    assert "Add at least one operation" in empty.errors[0]

    duplicate_ids = run(
        pl.DataFrame({"a": [1, 2], "b": [3, 4]}),
        op("same", "rename_column", ["a"], new_name="c"),
        op("same", "drop_columns", ["b"]),
    )
    assert not duplicate_ids.valid
    assert duplicate_ids.validations[1].status == "invalid"
    assert "duplicated" in duplicate_ids.validations[1].errors[0]

    unknown_type = run(df, op("1", "explode", ["a"]))
    assert not unknown_type.valid
    assert "Unknown operation type" in unknown_type.validations[0].errors[0]

    unknown_key = run(df, op("1", "trim_whitespace", ["a"], bogus=True))
    assert not unknown_key.valid
    assert "Unknown configuration field" in unknown_key.validations[0].errors[0]

    blank_id = run(df, op("  ", "drop_columns", ["a"]))
    assert not blank_id.valid
    assert "must not be empty" in blank_id.validations[0].errors[0]


def test_empty_columns_selection_rejected():
    df = pl.DataFrame({"a": [1, 2]})
    cases = [
        ("fill_missing", {"strategy": "mean"}),
        ("convert_type", {"target": "string"}),
        ("drop_columns", {}),
        ("trim_whitespace", {}),
        ("min_max_scale", {}),
        ("clip", {"min": 1}),
    ]
    for op_type, config in cases:
        outcome = run(df, op("1", op_type, [], **config))
        assert not outcome.valid
        assert "Select at least one column" in outcome.validations[0].errors[0]


# ============================================================ preview & change helpers
def test_table_summary_counts_missing_and_duplicates():
    df = pl.DataFrame(
        {
            "a": [1, 1, None, 1],
            "b": ["x", "x", "y", "x"],
            "c": [1.0, 1.0, float("nan"), 1.0],
        }
    )
    summary = summarize_frame(df)
    assert summary.rows == 4
    assert summary.columns == 3
    assert summary.columns_with_missing == 2
    assert summary.missing_cells == 2  # null in a + NaN in c
    assert summary.duplicate_rows == 2  # rows 0,1,3 identical


def test_serialize_rows_limits_and_sanitizes_values():
    df = pl.DataFrame(
        {
            "x": [1.0, float("nan"), None],
            "d": [dt.date(2024, 1, 2), None, None],
            "t": [dt.datetime(2024, 1, 2, 3, 4, 5), None, None],
        }
    )
    preview = serialize_rows(df, 2)
    assert preview.returned == 2
    assert preview.total_rows == 3
    assert preview.truncated is True
    assert preview.rows[0] == {"x": 1.0, "d": "2024-01-02", "t": "2024-01-02T03:04:05"}
    assert preview.rows[1]["x"] is None
    assert sanitize_value(float("inf")) is None


def test_build_changes_tracks_rename_drop_add_dtype_and_deltas():
    df = pl.DataFrame({"a": [1, 2], "b": ["x", "y"], "c": [1.5, 2.5]})
    outcome = run(
        df,
        op("1", "rename_column", ["a"], new_name="alpha"),
        op("2", "drop_columns", ["b"]),
        op("3", "convert_type", ["alpha"], target="float"),
        op("4", "remove_duplicates"),
    )
    result = assert_valid(outcome)
    before = summarize_frame(df)
    after = summarize_frame(result)
    changes = build_changes(df, result, before, after, outcome.executions)
    assert [r.model_dump() for r in changes.renamed_columns] == [
        {"from_name": "a", "to_name": "alpha"}
    ]
    assert changes.removed_columns == ["b"]
    assert changes.added_columns == []
    assert [c.model_dump() for c in changes.dtype_changes] == [
        {"column": "alpha", "before": "Int64", "after": "Float64"}
    ]
    assert changes.column_delta == -1
    assert changes.row_delta == 0


def test_changes_chain_rename_reports_final_name():
    df = pl.DataFrame({"a": [1, 2]})
    outcome = run(
        df,
        op("1", "rename_column", ["a"], new_name="b"),
        op("2", "rename_column", ["b"], new_name="c"),
    )
    result = assert_valid(outcome)
    before = summarize_frame(df)
    after = summarize_frame(result)
    changes = build_changes(df, result, before, after, outcome.executions)
    assert [r.model_dump() for r in changes.renamed_columns] == [
        {"from_name": "a", "to_name": "c"}
    ]
    assert changes.dtype_changes == []


