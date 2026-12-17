"""Operation validation for the cleaning engine.

Validation is stateful and data-aware: each operation is checked against the
schema *and* the data produced by the preceding valid operations, so column
renames, drops, type changes and value changes are taken into account in
pipeline order. Validation computes normalized parameters that execution
reuses, and reports explicit errors/warnings plus a data-derived impact
estimate.

Validation never reasons about "expected" results: it reads the actual
current column values for checks that depend on data (imputable columns,
invalid conversion counts, constant columns, affected counts).
"""

import math
from typing import Any

import polars as pl

from app.engines.cleaning.catalog import SPECS_BY_TYPE
from app.engines.cleaning.operations import (
    apply_text_series,
    column_kind,
    convert_series,
    missing_count,
    missing_expr,
)
from app.engines.cleaning.schemas import CleaningOperation, OperationValidationResult

MISSING_STRATEGIES = ("mean", "median", "mode", "constant", "zero")
CONVERSION_TARGETS = ("string", "integer", "float", "boolean", "date", "datetime")
INVALID_POLICIES = ("reject", "null")


def _result(
    op: CleaningOperation,
    *,
    errors: list[str] | None = None,
    warnings: list[str] | None = None,
    summary: str = "",
    impact: str | None = None,
    estimated: int | None = None,
    columns: list[str] | None = None,
    resolved: dict[str, Any] | None = None,
) -> OperationValidationResult:
    error_list = errors or []
    default_summary = SPECS_BY_TYPE[op.type].label if op.type in SPECS_BY_TYPE else op.type
    return OperationValidationResult(
        operation_id=op.id,
        operation_type=op.type,
        status="invalid" if error_list else "valid",
        errors=error_list,
        warnings=warnings or [],
        summary=summary or default_summary,
        impact=impact,
        estimated_affected=estimated,
        columns=columns if columns is not None else list(op.columns),
        resolved=resolved or {},
    )


def _check_keys(op: CleaningOperation, allowed: set[str], errors: list[str]) -> None:
    unknown = sorted(set(op.config) - allowed)
    if unknown:
        errors.append(
            f"Unknown configuration field(s): {', '.join(repr(k) for k in unknown)}. "
            f"Allowed: {', '.join(sorted(allowed)) if allowed else 'none'}."
        )


def _quote_columns(columns: list[str]) -> str:
    return ", ".join(f"'{c}'" for c in columns)


def _validate_columns(
    op: CleaningOperation,
    df: pl.DataFrame,
    errors: list[str],
    *,
    required: bool = True,
    single: bool = False,
) -> list[str]:
    cols = op.columns
    if single:
        if len(cols) != 1:
            errors.append(
                "Select exactly one column."
                if not cols
                else "Select exactly one column; multiple were provided."
            )
            return []
    elif required and not cols:
        errors.append("Select at least one column.")
        return []
    duplicates: list[str] = []
    seen: set[str] = set()
    for name in cols:
        if name in seen and name not in duplicates:
            duplicates.append(name)
        seen.add(name)
    if duplicates:
        errors.append(f"Columns must not be listed more than once: {_quote_columns(duplicates)}.")
    missing = [c for c in cols if c not in df.columns]
    if missing:
        errors.append(f"Column(s) not found: {_quote_columns(missing)}.")
    available = set(df.columns)
    unique_existing: list[str] = []
    for name in cols:
        if name in available and name not in unique_existing:
            unique_existing.append(name)
    return unique_existing


def _validate_text_columns(
    op: CleaningOperation, df: pl.DataFrame, errors: list[str]
) -> list[str]:
    cols = _validate_columns(op, df, errors)
    spec = SPECS_BY_TYPE.get(op.type)
    label = spec.label if spec else op.type
    for column in cols:
        dtype = df.schema[column]
        if column_kind(dtype) != "string":
            errors.append(
                f"Column '{column}' has type {dtype}; '{label}' applies only to text columns."
            )
    return cols


def _validate_numeric_columns(
    op: CleaningOperation, df: pl.DataFrame, errors: list[str]
) -> list[str]:
    cols = _validate_columns(op, df, errors)
    spec = SPECS_BY_TYPE.get(op.type)
    label = spec.label if spec else op.type
    for column in cols:
        dtype = df.schema[column]
        if column_kind(dtype) != "numeric":
            errors.append(
                f"Column '{column}' has type {dtype}; '{label}' applies only to numeric columns."
            )
    return cols


def _coerce_number(value: Any) -> tuple[float | None, str | None]:
    if isinstance(value, bool):
        return None, "must be a number"
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return None, "must be a number"
        try:
            number = float(text)
        except ValueError:
            return None, "must be a number"
    else:
        return None, "must be a number"
    if not math.isfinite(number):
        return None, "must be a finite number"
    return number, None


def _coerce_bool(value: Any) -> tuple[bool | None, str | None]:
    if isinstance(value, bool):
        return value, None
    if isinstance(value, int) and value in (0, 1):
        return bool(value), None
    if isinstance(value, float) and value in (0.0, 1.0):
        return bool(value), None
    if isinstance(value, str):
        token = value.strip().lower()
        if token in ("true", "1", "yes"):
            return True, None
        if token in ("false", "0", "no"):
            return False, None
    return None, "must be true or false"


def _display(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return f"'{value}'"
    if isinstance(value, float) and value.is_integer():
        return str(int(value)) if abs(value) < 1e15 else str(value)
    return str(value)


def _rows_with_missing(df: pl.DataFrame, cols: list[str]) -> int:
    if not cols:
        return 0
    mask = pl.any_horizontal([missing_expr(c, df.schema[c]) for c in cols])
    return int(df.select(mask).to_series().sum())


# ------------------------------------------------------------------- missing values
def _validate_fill_missing(op: CleaningOperation, df: pl.DataFrame) -> OperationValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    _check_keys(op, {"strategy", "value"}, errors)
    strategy = op.config.get("strategy")
    if strategy not in MISSING_STRATEGIES:
        errors.append(
            "config.strategy must be one of: " + ", ".join(MISSING_STRATEGIES) + "."
        )
        cols = _validate_columns(op, df, errors)
        return _result(op, errors=errors, warnings=warnings, summary="Fill missing values", columns=cols)

    cols = _validate_columns(op, df, errors)
    if strategy == "constant" and "value" not in op.config:
        errors.append("config.value is required when strategy is 'constant'.")

    fills: dict[str, Any] = {}
    kinds: dict[str, str] = {}
    missing_by_column: dict[str, int] = {}
    for column in cols:
        dtype = df.schema[column]
        kind = column_kind(dtype)
        kinds[column] = kind
        series = df[column]
        missing_before = missing_count(series)
        missing_by_column[column] = missing_before
        non_missing = series.len() - missing_before

        if strategy in ("mean", "median", "zero"):
            if kind != "numeric":
                errors.append(
                    f"Column '{column}' has type {dtype}; '{strategy}' imputation requires a numeric column."
                )
                continue
            if strategy == "zero":
                fills[column] = 0
                continue
            clean = series.cast(pl.Float64).drop_nulls().drop_nans()
            if clean.len() == 0:
                errors.append(
                    f"Column '{column}' contains only missing values; '{strategy}' cannot be computed."
                )
                continue
            if not bool(clean.is_finite().all()):
                errors.append(
                    f"Column '{column}' contains non-finite values; '{strategy}' cannot be computed safely."
                )
                continue
            value = float(clean.mean()) if strategy == "mean" else float(clean.median())
            if not math.isfinite(value):
                errors.append(
                    f"Column '{column}': '{strategy}' produced a non-finite value."
                )
                continue
            fills[column] = value
        elif strategy == "mode":
            if kind not in ("string", "boolean"):
                errors.append(
                    f"Column '{column}' has type {dtype}; 'mode' imputation applies to text or boolean columns. "
                    "Use mean, median or zero for numeric columns."
                )
                continue
            clean = series.drop_nulls()
            if clean.len() == 0:
                errors.append(
                    f"Column '{column}' contains only missing values; 'mode' cannot be computed."
                )
                continue
            modes = clean.mode().sort()
            first = modes[0]
            fills[column] = bool(first) if kind == "boolean" else str(first)
        elif strategy == "constant":
            if "value" not in op.config:
                continue
            raw = op.config["value"]
            if kind == "numeric":
                parsed, message = _coerce_number(raw)
                if message:
                    errors.append(f"Column '{column}': config.value {message} for a numeric column.")
                else:
                    fills[column] = parsed
            elif kind == "string":
                if not isinstance(raw, str):
                    errors.append(
                        f"Column '{column}': config.value must be a string for a text column."
                    )
                else:
                    fills[column] = raw
            elif kind == "boolean":
                parsed_bool, message = _coerce_bool(raw)
                if message:
                    errors.append(
                        f"Column '{column}': config.value {message} for a boolean column."
                    )
                else:
                    fills[column] = parsed_bool
            else:
                errors.append(
                    f"Column '{column}' has type {dtype}; constant imputation supports numeric, text and boolean columns."
                )
        if not errors and non_missing == 0:
            warnings.append(f"Column '{column}' contains only missing values; every row will be filled.")

    # Drop fills computed for columns that ended up invalid? Keep resolved minimal on error.
    summary = f"Fill missing values ({strategy})"
    if fills:
        summary += ": " + ", ".join(f"{c} = {_display(v)}" for c, v in fills.items())
    if errors:
        return _result(op, errors=errors, warnings=warnings, summary=summary, columns=cols)

    affected = sum(missing_by_column.values())
    affected_rows = _rows_with_missing(df, cols)
    if affected == 0:
        warnings.append("Selected column(s) contain no missing values; the operation will have no effect.")
    impact = (
        f"{affected} missing value(s) across {len(cols)} column(s) will be filled "
        f"({affected_rows} row(s) affected)."
    )
    resolved = {
        "strategy": strategy,
        "columns": cols,
        "fills": fills,
        "kinds": kinds,
    }
    return _result(
        op,
        warnings=warnings,
        summary=summary,
        impact=impact,
        estimated=affected,
        columns=cols,
        resolved=resolved,
    )


def _validate_drop_missing_rows(op: CleaningOperation, df: pl.DataFrame) -> OperationValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    _check_keys(op, set(), errors)
    cols = _validate_columns(op, df, errors, required=False)
    if errors:
        return _result(op, errors=errors, summary="Drop rows with missing values", columns=cols)
    target = cols if op.columns else list(df.columns)
    mask = pl.any_horizontal([missing_expr(c, df.schema[c]) for c in target])
    dropped = int(df.select(mask).to_series().sum())
    if dropped == 0:
        warnings.append("No rows contain missing values in the selected columns; the operation will have no effect.")
    if df.height > 0 and dropped == df.height:
        warnings.append("This operation removes every row in the dataset.")
    impact = f"{dropped} of {df.height} row(s) contain missing values and will be removed."
    return _result(
        op,
        warnings=warnings,
        summary="Drop rows containing missing values",
        impact=impact,
        estimated=dropped,
        columns=target,
        resolved={"columns": target},
    )


def _validate_drop_missing_columns(
    op: CleaningOperation, df: pl.DataFrame
) -> OperationValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    _check_keys(op, set(), errors)
    cols = _validate_columns(op, df, errors, required=False)
    if errors:
        return _result(op, errors=errors, summary="Drop columns with missing values", columns=cols)
    candidates = cols if op.columns else list(df.columns)
    to_drop = [c for c in candidates if missing_count(df[c]) > 0]
    if not to_drop:
        warnings.append("No selected columns contain missing values; no columns will be dropped.")
    if len(to_drop) == df.width:
        errors.append("Operation would remove every column; at least one column must remain.")
        return _result(op, errors=errors, warnings=warnings, summary="Drop columns with missing values", columns=to_drop)
    impact = (
        f"{len(to_drop)} column(s) contain missing values and will be dropped"
        + (f": {', '.join(to_drop)}." if to_drop else ".")
    )
    return _result(
        op,
        warnings=warnings,
        summary="Drop columns containing missing values",
        impact=impact,
        estimated=len(to_drop),
        columns=to_drop,
        resolved={"columns": to_drop},
    )


# ---------------------------------------------------------------------- duplicates
def _validate_remove_duplicates(
    op: CleaningOperation, df: pl.DataFrame
) -> OperationValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    _check_keys(op, {"keep"}, errors)
    keep = op.config.get("keep", "first")
    if keep not in ("first", "last"):
        errors.append("config.keep must be 'first' or 'last'.")
    cols = _validate_columns(op, df, errors, required=False)
    if errors:
        return _result(op, errors=errors, warnings=warnings, summary="Remove duplicate rows", columns=cols)
    all_columns = not op.columns
    basis = cols if not all_columns else list(df.columns)
    subset = None if all_columns else cols
    unique = df.unique(subset=subset, keep=keep, maintain_order=True)
    duplicates = df.height - unique.height
    if duplicates == 0:
        warnings.append("No duplicate rows found for the selected columns; the operation will have no effect.")
    impact = (
        f"{duplicates} duplicate row(s) will be removed, keeping the {keep} occurrence "
        f"across {len(basis)} column(s)."
    )
    return _result(
        op,
        warnings=warnings,
        summary=f"Remove duplicate rows (keep {keep}, {'all columns' if all_columns else 'selected columns'})",
        impact=impact,
        estimated=duplicates,
        columns=basis,
        resolved={"columns": basis, "all_columns": all_columns, "keep": keep},
    )


# ---------------------------------------------------------------------- data types
def _validate_convert_type(op: CleaningOperation, df: pl.DataFrame) -> OperationValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    _check_keys(op, {"target", "on_invalid"}, errors)
    target = op.config.get("target")
    if target not in CONVERSION_TARGETS:
        errors.append(
            "config.target must be one of: " + ", ".join(CONVERSION_TARGETS) + "."
        )
        cols = _validate_columns(op, df, errors)
        return _result(op, errors=errors, warnings=warnings, summary="Convert data type", columns=cols)
    policy = op.config.get("on_invalid", "reject")
    if policy not in INVALID_POLICIES:
        errors.append("config.on_invalid must be 'reject' or 'null'.")
    cols = _validate_columns(op, df, errors)
    if errors and (target not in CONVERSION_TARGETS or policy not in INVALID_POLICIES):
        return _result(op, errors=errors, warnings=warnings, summary=f"Convert columns to {target}", columns=cols)

    invalid_counts: dict[str, int] = {}
    invalid_samples: dict[str, list[str]] = {}
    converted_values = 0
    invalid_total = 0
    for column in cols:
        series = df[column]
        converted_values += series.len() - missing_count(series)
        outcome = convert_series(series, target)
        if outcome.error:
            errors.append(f"Column '{column}': {outcome.error}")
            continue
        invalid_counts[column] = outcome.invalid_count
        invalid_samples[column] = outcome.samples
        invalid_total += outcome.invalid_count
        if outcome.invalid_count:
            examples = ", ".join(outcome.samples)
            if policy == "reject":
                errors.append(
                    f"Column '{column}': {outcome.invalid_count} value(s) cannot be converted to "
                    f"{target} (e.g. {examples}). Fix the values or set on_invalid to 'null'."
                )
            elif policy == "null":
                warnings.append(
                    f"Column '{column}': {outcome.invalid_count} value(s) cannot be converted to "
                    f"{target} and will be set to null (e.g. {examples})."
                )

    summary = f"Convert {len(cols)} column(s) to {target}"
    if errors:
        return _result(op, errors=errors, warnings=warnings, summary=summary, columns=cols)
    if converted_values == 0:
        warnings.append("Selected column(s) contain no non-missing values to convert.")
    impact = f"{converted_values} non-missing value(s) will be converted to {target}"
    if invalid_total and policy == "null":
        impact += f"; {invalid_total} invalid value(s) will become null"
    impact += "."
    resolved = {
        "target": target,
        "on_invalid": policy,
        "columns": cols,
        "invalid_counts": invalid_counts,
        "invalid_samples": invalid_samples,
    }
    return _result(
        op,
        warnings=warnings,
        summary=summary,
        impact=impact,
        estimated=converted_values,
        columns=cols,
        resolved=resolved,
    )


# ------------------------------------------------------------------------- columns
def _validate_rename_column(op: CleaningOperation, df: pl.DataFrame) -> OperationValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    _check_keys(op, {"new_name"}, errors)
    cols = _validate_columns(op, df, errors, single=True)
    new_name = op.config.get("new_name")
    if not isinstance(new_name, str):
        errors.append("config.new_name is required and must be a string.")
        return _result(op, errors=errors, warnings=warnings, summary="Rename column", columns=cols)
    if not new_name or new_name != new_name.strip() or "\n" in new_name or "\r" in new_name:
        errors.append(
            "New column name must be non-empty, must not start or end with whitespace and must not contain line breaks."
        )
    if errors:
        return _result(op, errors=errors, warnings=warnings, summary=f"Rename column to '{new_name}'", columns=cols)
    old = cols[0]
    if new_name != old and new_name in df.columns:
        errors.append(f"Column '{new_name}' already exists; column names must be unique.")
        return _result(op, errors=errors, warnings=warnings, summary=f"Rename '{old}' to '{new_name}'", columns=cols)
    if new_name == old:
        warnings.append("New name is identical to the current name; nothing will change.")
    return _result(
        op,
        warnings=warnings,
        summary=f"Rename '{old}' to '{new_name}'",
        impact="1 column will be renamed in place; values and row order are unchanged.",
        estimated=1,
        columns=[old],
        resolved={"from": old, "to": new_name},
    )


def _validate_drop_columns(op: CleaningOperation, df: pl.DataFrame) -> OperationValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    _check_keys(op, set(), errors)
    cols = _validate_columns(op, df, errors)
    if errors:
        return _result(op, errors=errors, summary="Drop columns", columns=cols)
    if len(cols) == df.width:
        errors.append("Operation would remove every column; at least one column must remain.")
        return _result(op, errors=errors, summary=f"Drop {len(cols)} column(s)", columns=cols)
    impact = f"{len(cols)} column(s) will be dropped ({df.height * len(cols)} cell(s) removed)."
    return _result(
        op,
        warnings=warnings,
        summary=f"Drop column(s): {', '.join(cols)}",
        impact=impact,
        estimated=len(cols),
        columns=cols,
        resolved={"columns": cols},
    )


def _validate_reorder_columns(op: CleaningOperation, df: pl.DataFrame) -> OperationValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    _check_keys(op, {"order"}, errors)
    if op.columns:
        errors.append("reorder_columns applies its ordering via config.order; leave columns empty.")
    order = op.config.get("order")
    if not isinstance(order, list) or not all(isinstance(item, str) for item in order):
        errors.append("config.order is required and must be a list of column names.")
        return _result(op, errors=errors, summary="Reorder columns")
    if len(set(order)) != len(order):
        errors.append("config.order must not contain duplicate column names.")
    current = list(df.columns)
    missing = [c for c in current if c not in order]
    unknown = [c for c in order if c not in current]
    if missing:
        errors.append(f"config.order is missing column(s): {_quote_columns(missing)}.")
    if unknown:
        errors.append(f"config.order contains unknown column(s): {_quote_columns(unknown)}.")
    if errors:
        return _result(op, errors=errors, summary="Reorder columns")
    moved = sum(1 for index, name in enumerate(order) if current[index] != name)
    if moved == 0:
        warnings.append("Column order is unchanged.")
    return _result(
        op,
        warnings=warnings,
        summary="Reorder columns",
        impact=f"{moved} column(s) change position.",
        estimated=moved,
        resolved={"order": order},
    )


# ---------------------------------------------------------------------------- text
def _validate_string_op(op: CleaningOperation, df: pl.DataFrame) -> OperationValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    resolved: dict[str, Any] = {}
    if op.type == "replace_substring":
        _check_keys(op, {"find", "replacement"}, errors)
        find = op.config.get("find")
        replacement = op.config.get("replacement", "")
        if not isinstance(find, str) or find == "":
            errors.append("config.find is required and must be a non-empty string.")
        if not isinstance(replacement, str):
            errors.append("config.replacement must be a string.")
        if isinstance(find, str) and isinstance(replacement, str):
            resolved = {"find": find, "replacement": replacement}
    else:
        _check_keys(op, set(), errors)
    cols = _validate_text_columns(op, df, errors)
    if errors:
        return _result(op, errors=errors, warnings=warnings, summary=SPECS_BY_TYPE[op.type].label, columns=cols)

    resolved = {"columns": cols, **resolved}
    changed_per_column: dict[str, int] = {}
    for column in cols:
        before = df[column]
        if op.type == "empty_to_null":
            changed_per_column[column] = int((before == "").fill_null(False).sum())
        else:
            after = apply_text_series(before, op.type, resolved)
            changed_per_column[column] = int((after != before).fill_null(False).sum())
    changed_total = sum(changed_per_column.values())
    if changed_total == 0:
        warnings.append("No values in the selected columns will change; the operation will have no effect.")
    labels = {
        "trim_whitespace": f"Trim whitespace in {len(cols)} column(s)",
        "lowercase": f"Lowercase {len(cols)} column(s)",
        "uppercase": f"Uppercase {len(cols)} column(s)",
        "replace_substring": f"Replace '{resolved.get('find', '')}' in {len(cols)} column(s)",
        "empty_to_null": f"Convert empty strings to null in {len(cols)} column(s)",
    }
    impact = f"{changed_total} value(s) will change across {len(cols)} column(s)."
    return _result(
        op,
        warnings=warnings,
        summary=labels[op.type],
        impact=impact,
        estimated=changed_total,
        columns=cols,
        resolved=resolved,
    )


# ----------------------------------------------------------------------- numerical
def _validate_min_max_scale(op: CleaningOperation, df: pl.DataFrame) -> OperationValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    _check_keys(op, set(), errors)
    cols = _validate_numeric_columns(op, df, errors)
    if errors:
        return _result(op, errors=errors, summary="Min-max normalization", columns=cols)
    statistics: dict[str, dict[str, Any]] = {}
    non_missing: dict[str, int] = {}
    for column in cols:
        clean = df[column].cast(pl.Float64).drop_nulls().drop_nans()
        if clean.len() == 0:
            errors.append(
                f"Column '{column}' contains only missing values; min-max scaling cannot be computed."
            )
            continue
        if not bool(clean.is_finite().all()):
            errors.append(
                f"Column '{column}' contains non-finite values; min-max scaling cannot be computed safely."
            )
            continue
        minimum = float(clean.min())
        maximum = float(clean.max())
        constant = minimum == maximum
        statistics[column] = {"min": minimum, "max": maximum, "constant": constant}
        non_missing[column] = clean.len()
        if constant:
            warnings.append(
                f"Column '{column}' is constant (value {_display(minimum)}); all non-missing values will be set to 0.0."
            )
    summary = f"Min-max scale {len(cols)} column(s) to [0, 1]"
    if errors:
        return _result(op, errors=errors, warnings=warnings, summary=summary, columns=cols)
    affected = sum(non_missing.values())
    impact = f"{affected} non-missing value(s) will be scaled to [0, 1] using observed min/max."
    return _result(
        op,
        warnings=warnings,
        summary=summary,
        impact=impact,
        estimated=affected,
        columns=cols,
        resolved={"columns": cols, "statistics": statistics, "non_missing": non_missing},
    )


def _validate_standardize(op: CleaningOperation, df: pl.DataFrame) -> OperationValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    _check_keys(op, set(), errors)
    cols = _validate_numeric_columns(op, df, errors)
    if errors:
        return _result(op, errors=errors, summary="Standardize (z-score)", columns=cols)
    statistics: dict[str, dict[str, Any]] = {}
    non_missing: dict[str, int] = {}
    for column in cols:
        clean = df[column].cast(pl.Float64).drop_nulls().drop_nans()
        if clean.len() == 0:
            errors.append(
                f"Column '{column}' contains only missing values; standardization cannot be computed."
            )
            continue
        if not bool(clean.is_finite().all()):
            errors.append(
                f"Column '{column}' contains non-finite values; standardization cannot be computed safely."
            )
            continue
        mean = float(clean.mean())
        std = float(clean.std(ddof=0))
        if not math.isfinite(mean) or not math.isfinite(std):
            errors.append(f"Column '{column}': mean/std could not be computed.")
            continue
        constant = std == 0.0
        statistics[column] = {"mean": mean, "std": std, "constant": constant}
        non_missing[column] = clean.len()
        if constant:
            warnings.append(
                f"Column '{column}' is constant (std = 0); standardization is undefined, so all non-missing values will be set to 0.0."
            )
    summary = f"Standardize {len(cols)} column(s) to mean 0, std 1"
    if errors:
        return _result(op, errors=errors, warnings=warnings, summary=summary, columns=cols)
    affected = sum(non_missing.values())
    impact = (
        f"{affected} non-missing value(s) will be standardized using the population standard deviation (ddof=0)."
    )
    return _result(
        op,
        warnings=warnings,
        summary=summary,
        impact=impact,
        estimated=affected,
        columns=cols,
        resolved={"columns": cols, "statistics": statistics, "non_missing": non_missing},
    )


def _validate_clip(op: CleaningOperation, df: pl.DataFrame) -> OperationValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    _check_keys(op, {"min", "max"}, errors)
    lower: float | None = None
    upper: float | None = None
    has_lower = "min" in op.config and op.config["min"] is not None
    has_upper = "max" in op.config and op.config["max"] is not None
    if not has_lower and not has_upper:
        errors.append("Provide config.min and/or config.max for clipping.")
    if has_lower:
        lower, message = _coerce_number(op.config["min"])
        if message:
            errors.append(f"config.min {message}.")
    if has_upper:
        upper, message = _coerce_number(op.config["max"])
        if message:
            errors.append(f"config.max {message}.")
    if lower is not None and upper is not None:
        if lower > upper:
            errors.append("config.min must be less than or equal to config.max.")
        elif lower == upper:
            warnings.append(
                f"Minimum equals maximum; all non-missing values will be clipped to {_display(lower)}."
            )
    cols = _validate_numeric_columns(op, df, errors)
    bounds_label = f"[{_display(lower) if lower is not None else '-∞'}, {_display(upper) if upper is not None else '+∞'}]"
    summary = f"Clip {len(cols)} column(s) to {bounds_label}"
    if errors:
        return _result(op, errors=errors, warnings=warnings, summary=summary, columns=cols)

    per_column: dict[str, int] = {}
    for column in cols:
        casted = df[column].cast(pl.Float64)
        condition: pl.Expr | None = None
        if lower is not None:
            condition = casted < lower
        if upper is not None:
            upper_cond = casted > upper
            condition = upper_cond if condition is None else (condition | upper_cond)
        assert condition is not None
        per_column[column] = int(condition.fill_null(False).sum())
    affected = sum(per_column.values())
    if affected == 0:
        warnings.append("No values are outside the clipping bounds; the operation will have no effect.")
    impact = f"{affected} value(s) are outside {bounds_label} and will be clipped."
    return _result(
        op,
        warnings=warnings,
        summary=summary,
        impact=impact,
        estimated=affected,
        columns=cols,
        resolved={"columns": cols, "min": lower, "max": upper, "affected": per_column},
    )


_VALIDATORS = {
    "fill_missing": _validate_fill_missing,
    "drop_missing_rows": _validate_drop_missing_rows,
    "drop_missing_columns": _validate_drop_missing_columns,
    "remove_duplicates": _validate_remove_duplicates,
    "convert_type": _validate_convert_type,
    "rename_column": _validate_rename_column,
    "drop_columns": _validate_drop_columns,
    "reorder_columns": _validate_reorder_columns,
    "trim_whitespace": _validate_string_op,
    "lowercase": _validate_string_op,
    "uppercase": _validate_string_op,
    "replace_substring": _validate_string_op,
    "empty_to_null": _validate_string_op,
    "min_max_scale": _validate_min_max_scale,
    "standardize": _validate_standardize,
    "clip": _validate_clip,
}

KNOWN_OPERATION_TYPES = tuple(_VALIDATORS.keys())


def validate_operation(op: CleaningOperation, df: pl.DataFrame) -> OperationValidationResult:
    """Validate one operation against the current (in-progress) dataframe."""
    validator = _VALIDATORS.get(op.type)
    if validator is None:
        return _result(
            op,
            errors=[
                f"Unknown operation type '{op.type}'. Known types: {', '.join(KNOWN_OPERATION_TYPES)}."
            ],
            summary="Unknown operation",
        )
    try:
        return validator(op, df)
    except Exception as exc:  # noqa: BLE001 - data-dependent checks must not crash requests
        return _result(
            op,
            errors=[f"Validation failed: {exc}"],
            summary=SPECS_BY_TYPE[op.type].label,
        )
