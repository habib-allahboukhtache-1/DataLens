"""Operation execution primitives for the cleaning engine (Polars, CPU only).

Each operation is validated first (``validators.py``) and then executed here
from the normalized/resolved configuration. Execution functions are pure:
they take a Polars DataFrame and return a new DataFrame plus an
``OperationResult`` with exact, data-derived impact metrics.

Missing values are defined as null cells plus NaN for floating-point columns,
matching the profiling engine.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import polars as pl

from app.engines.cleaning.schemas import CleaningOperation, OperationResult

INT64_MIN = -(2**63)
INT64_MAX = 2**63 - 1


# ----------------------------------------------------------------- primitive helpers
def column_kind(dtype: pl.DataType) -> str:
    if dtype == pl.Boolean:
        return "boolean"
    if dtype.is_numeric():
        return "numeric"
    if dtype == pl.String or dtype in (pl.Categorical, pl.Enum):
        return "string"
    if dtype == pl.Date:
        return "date"
    if isinstance(dtype, pl.Datetime):
        return "datetime"
    return "other"


def missing_expr(name: str, dtype: pl.DataType) -> pl.Expr:
    expr = pl.col(name).is_null()
    if dtype.is_float():
        expr = expr | pl.col(name).is_nan()
    return expr


def missing_mask(series: pl.Series) -> pl.Series:
    mask = series.is_null()
    if series.dtype.is_float():
        mask = mask | series.is_nan()
    return mask


def missing_count(series: pl.Series) -> int:
    return int(missing_mask(series).sum())


def _render_sample(value: Any) -> str:
    text = f"'{value}'" if isinstance(value, str) else str(value)
    return text if len(text) <= 40 else text[:37] + "..."


def _samples(series: pl.Series, mask: pl.Series, limit: int = 3) -> list[str]:
    values = series.filter(mask.fill_null(False)).unique(maintain_order=True).head(limit).to_list()
    return [_render_sample(value) for value in values]


def _select_expr(series: pl.Series, expr: pl.Expr, name: str) -> pl.Series:
    frame = pl.DataFrame({"__value": series})
    return frame.select(expr.alias(name)).to_series()


@dataclass(frozen=True)
class ConversionOutcome:
    series: pl.Series | None
    invalid_count: int
    samples: list[str]
    error: str | None


def convert_series(series: pl.Series, target: str) -> ConversionOutcome:
    """Convert a Polars Series to ``target``.

    Invalid (unconvertible) values become null; ``invalid_count`` and sample
    values report how many/which values were invalid. Source/target type
    combinations that are not meaningful return an ``error`` message.
    """
    name = series.name
    dtype = series.dtype
    kind = column_kind(dtype)
    non_missing = ~missing_mask(series)
    col = pl.col("__value")

    def done(out: pl.Series, invalid: pl.Series | None = None) -> ConversionOutcome:
        if invalid is None:
            return ConversionOutcome(out.rename(name), 0, [], None)
        safe = invalid.fill_null(False)
        count = int(safe.sum())
        samples = _samples(series, safe) if count else []
        return ConversionOutcome(out.rename(name), count, samples, None)

    try:
        if target == "string":
            if kind == "other":
                return ConversionOutcome(None, 0, [], f"Cannot convert type {dtype} to string.")
            base = series.fill_nan(None) if dtype.is_float() else series
            return done(base.cast(pl.String))

        if target == "integer":
            if kind == "boolean":
                return done(series.cast(pl.Int64))
            if kind == "numeric" and dtype.is_integer():
                out = series.cast(pl.Int64, strict=False)
                return done(out, non_missing & out.is_null())
            if kind == "numeric":
                v = col.cast(pl.Float64)
                integer_like = (
                    v.is_finite()
                    & (v == v.floor())
                    & (v > -9.223372036854775e18)
                    & (v < 9.223372036854775e18)
                )
                expr = (
                    pl.when(integer_like)
                    .then(v.cast(pl.Int64, strict=False))
                    .otherwise(pl.lit(None, dtype=pl.Int64))
                )
                out = _select_expr(series, expr, name)
                valid = _select_expr(series, integer_like.fill_null(False), "__mask")
                return done(out, non_missing & ~valid)
            if kind == "string":
                out = _select_expr(series, col.str.strip_chars().cast(pl.Int64, strict=False), name)
                return done(out, non_missing & out.is_null())
            return ConversionOutcome(
                None, 0, [], f"Cannot convert type {dtype} to integer. Use a numeric, boolean or text column."
            )

        if target == "float":
            if kind == "numeric":
                return done(series.cast(pl.Float64))
            if kind == "boolean":
                return done(series.cast(pl.Float64))
            if kind == "string":
                parsed = col.str.strip_chars().cast(pl.Float64, strict=False)
                expr = (
                    pl.when(parsed.is_null() | parsed.is_nan())
                    .then(pl.lit(None, dtype=pl.Float64))
                    .otherwise(parsed)
                )
                out = _select_expr(series, expr, name)
                return done(out, non_missing & out.is_null())
            return ConversionOutcome(
                None, 0, [], f"Cannot convert type {dtype} to float."
            )

        if target == "boolean":
            if kind == "boolean":
                return done(series.cast(pl.Boolean))
            if kind == "string":
                lowered = col.str.strip_chars().str.to_lowercase()
                true_match = lowered.is_in(["true", "1", "yes"])
                false_match = lowered.is_in(["false", "0", "no"])
                expr = (
                    pl.when(true_match)
                    .then(pl.lit(True))
                    .when(false_match)
                    .then(pl.lit(False))
                    .otherwise(pl.lit(None, dtype=pl.Boolean))
                )
                out = _select_expr(series, expr, name)
                invalid = non_missing & ~_select_expr(
                    series, (true_match | false_match).fill_null(False), "__mask"
                )
                return done(out, invalid)
            if kind == "numeric" and dtype.is_integer():
                v = col.cast(pl.Int64, strict=False)
                is_one = (v == 1).fill_null(False)
                is_zero = (v == 0).fill_null(False)
                expr = (
                    pl.when(is_one)
                    .then(pl.lit(True))
                    .when(is_zero)
                    .then(pl.lit(False))
                    .otherwise(pl.lit(None, dtype=pl.Boolean))
                )
                out = _select_expr(series, expr, name)
                valid = _select_expr(series, (is_one | is_zero), "__mask")
                invalid = non_missing & ~valid
                return done(out, invalid)
            if kind == "numeric":
                v = col.cast(pl.Float64)
                is_one = (v == 1.0).fill_null(False)
                is_zero = (v == 0.0).fill_null(False)
                expr = (
                    pl.when(is_one)
                    .then(pl.lit(True))
                    .when(is_zero)
                    .then(pl.lit(False))
                    .otherwise(pl.lit(None, dtype=pl.Boolean))
                )
                out = _select_expr(series, expr, name)
                valid = _select_expr(series, (is_one | is_zero), "__mask")
                invalid = non_missing & ~valid
                return done(out, invalid)
            return ConversionOutcome(
                None, 0, [], f"Cannot convert type {dtype} to boolean."
            )

        if target == "date":
            if kind == "date":
                return done(series.cast(pl.Date))
            if kind == "datetime":
                return done(series.dt.date())
            if kind == "string":
                out = _select_expr(
                    series,
                    col.str.strip_chars().str.to_date("%Y-%m-%d", strict=False),
                    name,
                )
                return done(out, non_missing & out.is_null())
            return ConversionOutcome(
                None, 0, [], f"Cannot convert type {dtype} to date."
            )

        if target == "datetime":
            if kind == "datetime":
                return done(series.cast(pl.Datetime("us")))
            if kind == "date":
                return done(series.cast(pl.Datetime("us")))
            if kind == "string":
                out = _select_expr(
                    series,
                    col.str.strip_chars().str.to_datetime(time_unit="us", strict=False),
                    name,
                )
                return done(out, non_missing & out.is_null())
            return ConversionOutcome(
                None, 0, [], f"Cannot convert type {dtype} to datetime."
            )
    except Exception as exc:  # noqa: BLE001 - defensive: report instead of crashing
        return ConversionOutcome(None, 0, [], f"Conversion failed: {exc}")

    return ConversionOutcome(None, 0, [], f"Unknown target type '{target}'.")


# ----------------------------------------------------------------- operation execution
def _format_bound(value: float | None) -> str:
    if value is None:
        return "unbounded"
    return str(int(value)) if float(value).is_integer() else str(value)


ApplyFn = Callable[[pl.DataFrame, CleaningOperation, dict[str, Any]], tuple[pl.DataFrame, OperationResult]]


def _fill_missing(
    df: pl.DataFrame, op: CleaningOperation, resolved: dict[str, Any]
) -> tuple[pl.DataFrame, OperationResult]:
    cols: list[str] = resolved["columns"]
    strategy: str = resolved["strategy"]
    fills: dict[str, Any] = resolved["fills"]
    kinds: dict[str, str] = resolved["kinds"]

    missing_before = {c: missing_count(df[c]) for c in cols}
    row_mask = pl.any_horizontal([missing_expr(c, df.schema[c]) for c in cols])
    affected_rows = int(df.select(row_mask).to_series().sum())

    expressions: list[pl.Expr] = []
    for column in cols:
        value = fills[column]
        dtype = df.schema[column]
        kind = kinds[column]
        expr_col = pl.col(column)
        if kind == "boolean":
            expressions.append(expr_col.fill_null(bool(value)).alias(column))
        elif kind == "string":
            if dtype == pl.String:
                expressions.append(expr_col.fill_null(str(value)).alias(column))
            else:
                expressions.append(
                    expr_col.cast(pl.String).fill_null(str(value)).alias(column)
                )
        else:
            fill_number = 0.0 if strategy == "zero" else float(value)
            if (
                dtype.is_integer()
                and fill_number.is_integer()
                and INT64_MIN <= fill_number <= INT64_MAX
            ):
                expressions.append(expr_col.fill_null(int(fill_number)).alias(column))
            else:
                expressions.append(
                    expr_col.cast(pl.Float64)
                    .fill_nan(None)
                    .fill_null(fill_number)
                    .alias(column)
                )
    new_df = df.with_columns(expressions)
    affected_values = sum(missing_before.values())
    return new_df, OperationResult(
        operation_id=op.id,
        operation_type=op.type,
        summary=f"Filled {affected_values} missing value(s) using {strategy}",
        affected_rows=affected_rows,
        affected_values=affected_values,
        details={
            "strategy": strategy,
            "columns": cols,
            "fill_values": fills,
            "filled_per_column": missing_before,
        },
    )


def _drop_missing_rows(
    df: pl.DataFrame, op: CleaningOperation, resolved: dict[str, Any]
) -> tuple[pl.DataFrame, OperationResult]:
    cols: list[str] = resolved["columns"]
    mask = pl.any_horizontal([missing_expr(c, df.schema[c]) for c in cols])
    new_df = df.filter(~mask)

    dropped = df.height - new_df.height
    return new_df, OperationResult(
        operation_id=op.id,
        operation_type=op.type,
        summary=f"Dropped {dropped} row(s) containing missing values",
        affected_rows=dropped,
        affected_values=dropped,
        details={
            "columns": cols,
            "rows_before": df.height,
            "rows_after": new_df.height,
        },
    )


def _drop_missing_columns(
    df: pl.DataFrame, op: CleaningOperation, resolved: dict[str, Any]
) -> tuple[pl.DataFrame, OperationResult]:
    dropped: list[str] = resolved["columns"]
    missing_removed = sum(missing_count(df[c]) for c in dropped)
    new_df = df.drop(dropped) if dropped else df
    retained = list(new_df.columns)
    return new_df, OperationResult(
        operation_id=op.id,
        operation_type=op.type,
        summary=f"Dropped {len(dropped)} column(s) containing missing values",
        affected_columns=len(dropped),
        affected_values=df.height * len(dropped),
        details={
            "dropped_columns": dropped,
            "retained_columns": retained,
            "missing_values_removed": missing_removed,
        },
    )


def _remove_duplicates(
    df: pl.DataFrame, op: CleaningOperation, resolved: dict[str, Any]
) -> tuple[pl.DataFrame, OperationResult]:
    keep: str = resolved["keep"]
    all_columns: bool = resolved["all_columns"]
    subset = None if all_columns else resolved["columns"]
    basis = list(df.columns) if all_columns else list(resolved["columns"])
    new_df = df.unique(subset=subset, keep=keep, maintain_order=True)
    removed = df.height - new_df.height
    return new_df, OperationResult(
        operation_id=op.id,
        operation_type=op.type,
        summary=f"Removed {removed} duplicate row(s), keeping the {keep} occurrence",
        affected_rows=removed,
        affected_values=removed,
        details={
            "basis_columns": basis,
            "all_columns": all_columns,
            "keep": keep,
            "rows_before": df.height,
            "rows_after": new_df.height,
        },
    )


def _convert_type(
    df: pl.DataFrame, op: CleaningOperation, resolved: dict[str, Any]
) -> tuple[pl.DataFrame, OperationResult]:
    target: str = resolved["target"]
    policy: str = resolved["on_invalid"]
    cols: list[str] = resolved["columns"]
    converted: list[pl.Series] = []
    invalid_counts: dict[str, int] = {}
    samples: dict[str, list[str]] = {}
    affected = 0
    for column in cols:
        series = df[column]
        affected += series.len() - missing_count(series)
        outcome = convert_series(series, target)
        if outcome.error:
            raise ValueError(outcome.error)
        if outcome.invalid_count and policy == "reject":
            raise ValueError(
                f"Column '{column}' has {outcome.invalid_count} invalid value(s) for "
                f"conversion to {target}."
            )
        assert outcome.series is not None
        converted.append(outcome.series.alias(column))
        invalid_counts[column] = outcome.invalid_count
        samples[column] = outcome.samples
    new_df = df.with_columns(converted)
    invalid_total = sum(invalid_counts.values())
    summary = f"Converted {len(cols)} column(s) to {target}"
    if invalid_total:
        summary += f"; {invalid_total} invalid value(s) set to null"
    return new_df, OperationResult(
        operation_id=op.id,
        operation_type=op.type,
        summary=summary,
        affected_values=affected,
        details={
            "target": target,
            "on_invalid": policy,
            "columns": cols,
            "invalid_counts": invalid_counts,
            "invalid_samples": samples,
            "invalid_values_total": invalid_total,
        },
    )


def _rename_column(
    df: pl.DataFrame, op: CleaningOperation, resolved: dict[str, Any]
) -> tuple[pl.DataFrame, OperationResult]:
    old: str = resolved["from"]
    new: str = resolved["to"]
    new_df = df if old == new else df.rename({old: new})
    changed = 0 if old == new else 1
    return new_df, OperationResult(
        operation_id=op.id,
        operation_type=op.type,
        summary=f"Renamed '{old}' to '{new}'" if changed else f"Kept column name '{old}'",
        affected_columns=changed,
        details={"from": old, "to": new},
    )


def _drop_columns(
    df: pl.DataFrame, op: CleaningOperation, resolved: dict[str, Any]
) -> tuple[pl.DataFrame, OperationResult]:
    cols: list[str] = resolved["columns"]
    new_df = df.drop(cols)
    return new_df, OperationResult(
        operation_id=op.id,
        operation_type=op.type,
        summary=f"Dropped {len(cols)} column(s)",
        affected_columns=len(cols),
        affected_values=df.height * len(cols),
        details={"dropped_columns": cols, "retained_columns": list(new_df.columns)},
    )


def _reorder_columns(
    df: pl.DataFrame, op: CleaningOperation, resolved: dict[str, Any]
) -> tuple[pl.DataFrame, OperationResult]:
    order: list[str] = resolved["order"]
    before = list(df.columns)
    moved = sum(1 for index, name in enumerate(order) if before[index] != name)
    new_df = df.select(order) if order != before else df
    return new_df, OperationResult(
        operation_id=op.id,
        operation_type=op.type,
        summary=f"Reordered columns ({moved} moved)",
        affected_columns=moved,
        details={"order": order, "previous_order": before},
    )


def apply_text_series(series: pl.Series, op_type: str, resolved: dict[str, Any]) -> pl.Series:
    if op_type == "trim_whitespace":
        return series.str.strip_chars()
    if op_type == "lowercase":
        return series.str.to_lowercase()
    if op_type == "uppercase":
        return series.str.to_uppercase()
    if op_type == "replace_substring":
        return series.str.replace_all(
            resolved["find"], resolved["replacement"], literal=True
        )
    raise ValueError(f"Unsupported text operation '{op_type}'.")


def _string_op(
    df: pl.DataFrame, op: CleaningOperation, resolved: dict[str, Any]
) -> tuple[pl.DataFrame, OperationResult]:
    cols: list[str] = resolved["columns"]
    changed_per_column: dict[str, int] = {}
    if op.type == "empty_to_null":
        expressions = []
        for column in cols:
            before = df[column]
            changed_per_column[column] = int((before == "").fill_null(False).sum())
            expressions.append(
                pl.when(pl.col(column) == "")
                .then(pl.lit(None, dtype=pl.String))
                .otherwise(pl.col(column).cast(pl.String))
                .alias(column)
            )
        new_df = df.with_columns(expressions)
        label = "empty strings converted to null"
    else:
        replacements: list[pl.Series] = []
        for column in cols:
            before = df[column]
            after = apply_text_series(before, op.type, resolved)
            changed = (after != before).fill_null(False)
            changed_per_column[column] = int(changed.sum())
            replacements.append(after.alias(column))
        new_df = df.with_columns(replacements)
        label = op.type
    changed_total = sum(changed_per_column.values())
    return new_df, OperationResult(
        operation_id=op.id,
        operation_type=op.type,
        summary=f"{op.type}: {changed_total} value(s) changed across {len(cols)} column(s)",
        affected_rows=changed_total,
        affected_values=changed_total,
        details={
            "columns": cols,
            "changed_per_column": changed_per_column,
            "label": label,
            **({"find": resolved["find"], "replacement": resolved["replacement"]} if op.type == "replace_substring" else {}),
        },
    )


def _min_max_scale(
    df: pl.DataFrame, op: CleaningOperation, resolved: dict[str, Any]
) -> tuple[pl.DataFrame, OperationResult]:
    cols: list[str] = resolved["columns"]
    stats: dict[str, dict[str, Any]] = resolved["statistics"]
    expressions: list[pl.Expr] = []
    for column in cols:
        stat = stats[column]
        casted = pl.col(column).cast(pl.Float64)
        if stat["constant"]:
            expr = pl.when(casted.is_finite()).then(pl.lit(0.0)).otherwise(casted)
        else:
            expr = (casted - stat["min"]) / (stat["max"] - stat["min"])
        expressions.append(expr.alias(column))
    new_df = df.with_columns(expressions)
    affected = int(sum(resolved["non_missing"].values()))
    constant_columns = [c for c in cols if stats[c]["constant"]]
    return new_df, OperationResult(
        operation_id=op.id,
        operation_type=op.type,
        summary=f"Min-max scaled {len(cols)} column(s) to [0, 1]",
        affected_values=affected,
        details={
            "columns": cols,
            "statistics": stats,
            "non_missing_per_column": resolved["non_missing"],
            "constant_columns": constant_columns,
        },
    )


def _standardize(
    df: pl.DataFrame, op: CleaningOperation, resolved: dict[str, Any]
) -> tuple[pl.DataFrame, OperationResult]:
    cols: list[str] = resolved["columns"]
    stats: dict[str, dict[str, Any]] = resolved["statistics"]
    expressions: list[pl.Expr] = []
    for column in cols:
        stat = stats[column]
        casted = pl.col(column).cast(pl.Float64)
        if stat["constant"]:
            expr = pl.when(casted.is_finite()).then(pl.lit(0.0)).otherwise(casted)
        else:
            expr = (casted - stat["mean"]) / stat["std"]
        expressions.append(expr.alias(column))
    new_df = df.with_columns(expressions)
    affected = int(sum(resolved["non_missing"].values()))
    constant_columns = [c for c in cols if stats[c]["constant"]]
    return new_df, OperationResult(
        operation_id=op.id,
        operation_type=op.type,
        summary=f"Standardized {len(cols)} column(s) (mean 0, std 1)",
        affected_values=affected,
        details={
            "columns": cols,
            "statistics": stats,
            "non_missing_per_column": resolved["non_missing"],
            "constant_columns": constant_columns,
            "method": "z = (x - mean) / std, population std (ddof=0)",
        },
    )


def _clip(
    df: pl.DataFrame, op: CleaningOperation, resolved: dict[str, Any]
) -> tuple[pl.DataFrame, OperationResult]:
    cols: list[str] = resolved["columns"]
    lower: float | None = resolved["min"]
    upper: float | None = resolved["max"]
    per_column: dict[str, int] = resolved["affected"]
    expressions: list[pl.Expr] = []
    for column in cols:
        dtype = df.schema[column]
        bounds = [b for b in (lower, upper) if b is not None]
        integral_bounds = all(float(b).is_integer() for b in bounds)
        if dtype.is_integer() and integral_bounds:
            low_int = int(lower) if lower is not None else None
            high_int = int(upper) if upper is not None else None
            expr = pl.col(column).clip(lower_bound=low_int, upper_bound=high_int)
        else:
            casted = pl.col(column).cast(pl.Float64)
            expr = casted.clip(lower_bound=lower, upper_bound=upper)
        expressions.append(expr.alias(column))
    new_df = df.with_columns(expressions)
    affected = sum(per_column.values())
    bounds_label = f"[{_format_bound(lower)}, {_format_bound(upper)}]"
    return new_df, OperationResult(
        operation_id=op.id,
        operation_type=op.type,
        summary=f"Clipped {affected} value(s) in {len(cols)} column(s) to {bounds_label}",
        affected_values=affected,
        details={
            "columns": cols,
            "min": lower,
            "max": upper,
            "affected_per_column": per_column,
        },
    )


APPLIERS: dict[str, ApplyFn] = {
    "fill_missing": _fill_missing,
    "drop_missing_rows": _drop_missing_rows,
    "drop_missing_columns": _drop_missing_columns,
    "remove_duplicates": _remove_duplicates,
    "convert_type": _convert_type,
    "rename_column": _rename_column,
    "drop_columns": _drop_columns,
    "reorder_columns": _reorder_columns,
    "trim_whitespace": _string_op,
    "lowercase": _string_op,
    "uppercase": _string_op,
    "replace_substring": _string_op,
    "empty_to_null": _string_op,
    "min_max_scale": _min_max_scale,
    "standardize": _standardize,
    "clip": _clip,
}


def apply_operation(
    df: pl.DataFrame, op: CleaningOperation, resolved: dict[str, Any]
) -> tuple[pl.DataFrame, OperationResult]:
    applier = APPLIERS.get(op.type)
    if applier is None:
        raise ValueError(f"Unknown operation type '{op.type}'.")
    return applier(df, op, resolved)

