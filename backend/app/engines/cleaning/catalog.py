"""Catalog of cleaning operations: categories, labels, config field metadata.

The frontend renders the operations panel and configuration forms from this
catalog (served by ``GET /api/v1/cleaning/operations``) so there is one source
of truth for operation metadata.
"""

from app.engines.cleaning.schemas import (
    OperationFieldOption,
    OperationFieldSpec,
    OperationSpec,
)

_STRATEGIES = [
    OperationFieldOption(value="mean", label="Mean (numeric)"),
    OperationFieldOption(value="median", label="Median (numeric)"),
    OperationFieldOption(value="mode", label="Mode (text/boolean)"),
    OperationFieldOption(value="constant", label="Constant value"),
    OperationFieldOption(value="zero", label="Zero (numeric)"),
]

_CONVERSION_TARGETS = [
    OperationFieldOption(value="string", label="String"),
    OperationFieldOption(value="integer", label="Integer (Int64)"),
    OperationFieldOption(value="float", label="Float (Float64)"),
    OperationFieldOption(value="boolean", label="Boolean"),
    OperationFieldOption(value="date", label="Date"),
    OperationFieldOption(value="datetime", label="Datetime"),
]

OPERATION_SPECS: list[OperationSpec] = [
    # ----------------------------------------------------------- missing values
    OperationSpec(
        type="fill_missing",
        category="Missing values",
        label="Fill missing values",
        description=(
            "Replace missing cells in selected columns with the mean, median, mode, "
            "zero or a constant value."
        ),
        columns_mode="required",
        fields=[
            OperationFieldSpec(
                name="strategy",
                label="Strategy",
                kind="select",
                options=_STRATEGIES,
                default="mean",
                help=(
                    "Mean/median/zero require numeric columns; mode requires text or "
                    "boolean columns; constant works with numeric, text and boolean columns."
                ),
            ),
            OperationFieldSpec(
                name="value",
                label="Constant value",
                kind="text",
                required=False,
                placeholder="Only used when strategy is 'constant'",
                help="For numeric columns enter a number; for boolean columns true/false.",
            ),
        ],
        notes=(
            "Missing means null or, for floating-point columns, NaN. Mean and median use "
            "observed non-missing values. Mode ties are broken by the smallest value. "
            "Integer columns stay integer when the fill value is whole (e.g. zero), "
            "otherwise they are promoted to Float64."
        ),
    ),
    OperationSpec(
        type="drop_missing_rows",
        category="Missing values",
        label="Drop rows with missing values",
        description=(
            "Remove rows containing a missing cell in the selected columns "
            "(or in any column when none are selected)."
        ),
        columns_mode="optional",
        notes=(
            "Nulls and floating-point NaN both count as missing. A row is dropped if any "
            "selected column is missing."
        ),
    ),
    OperationSpec(
        type="drop_missing_columns",
        category="Missing values",
        label="Drop columns with missing values",
        description=(
            "Remove columns that contain at least one missing cell, among the selected "
            "columns (or all columns when none are selected)."
        ),
        columns_mode="optional",
        notes=(
            "Only columns that actually contain missing values are dropped; at least "
            "one column must remain."
        ),
    ),
    # ------------------------------------------------------------------ duplicates
    OperationSpec(
        type="remove_duplicates",
        category="Duplicates",
        label="Remove duplicate rows",
        description=(
            "Remove duplicate rows, keeping the first or last occurrence. Duplication "
            "can be defined across all columns or the selected columns."
        ),
        columns_mode="optional",
        fields=[
            OperationFieldSpec(
                name="keep",
                label="Which occurrence to keep",
                kind="select",
                options=[
                    OperationFieldOption(value="first", label="Keep first"),
                    OperationFieldOption(value="last", label="Keep last"),
                ],
                default="first",
            )
        ],
        notes=(
            "Exact equality over the chosen columns; nulls compare equal to nulls and "
            "NaN compares equal to NaN. Original row order is preserved."
        ),
    ),
    # ----------------------------------------------------------------- data types
    OperationSpec(
        type="convert_type",
        category="Data types",
        label="Convert data type",
        description=(
            "Convert selected columns to string, integer, float, boolean, date or "
            "datetime. Invalid values are reported before applying."
        ),
        columns_mode="required",
        fields=[
            OperationFieldSpec(
                name="target",
                label="Target type",
                kind="select",
                options=_CONVERSION_TARGETS,
                default="string",
            ),
            OperationFieldSpec(
                name="on_invalid",
                label="Invalid values",
                kind="select",
                options=[
                    OperationFieldOption(
                        value="reject", label="Reject the operation (default)"
                    ),
                    OperationFieldOption(value="null", label="Convert invalid values to null"),
                ],
                default="reject",
                help="Invalid values are never discarded silently: they either block the conversion or are counted and set to null.",
            ),
        ],
        notes=(
            "Parsing trims surrounding whitespace. Integer accepts whole numbers only; "
            "boolean accepts true/false, 1/0, yes/no (case-insensitive); date accepts "
            "YYYY-MM-DD; datetime accepts ISO 8601 date/datetime strings; date and "
            "datetime convert to each other. Missing values stay null."
        ),
    ),
    # -------------------------------------------------------------------- columns
    OperationSpec(
        type="rename_column",
        category="Columns",
        label="Rename column",
        description="Rename one column. Names must be unique and non-empty.",
        columns_mode="single",
        fields=[
            OperationFieldSpec(
                name="new_name",
                label="New column name",
                kind="text",
                placeholder="New name",
            )
        ],
        notes="Renaming keeps the column's position and values unchanged.",
    ),
    OperationSpec(
        type="drop_columns",
        category="Columns",
        label="Drop columns",
        description="Remove selected columns from the dataset. At least one column must remain.",
        columns_mode="required",
    ),
    OperationSpec(
        type="reorder_columns",
        category="Columns",
        label="Reorder columns",
        description="Move columns into a new order. The order must include every current column exactly once.",
        columns_mode="none",
        notes=(
            "The order is applied to the schema at this point in the pipeline, after "
            "earlier renames/drops."
        ),
    ),
    # ----------------------------------------------------------------------- text
    OperationSpec(
        type="trim_whitespace",
        category="Text",
        label="Trim whitespace",
        description="Remove leading and trailing whitespace from text columns.",
        columns_mode="required",
        notes="Applies to string columns only. Nulls stay null.",
    ),
    OperationSpec(
        type="lowercase",
        category="Text",
        label="Lowercase",
        description="Convert text values to lowercase.",
        columns_mode="required",
        notes="Applies to string columns only. Nulls stay null.",
    ),
    OperationSpec(
        type="uppercase",
        category="Text",
        label="Uppercase",
        description="Convert text values to uppercase.",
        columns_mode="required",
        notes="Applies to string columns only. Nulls stay null.",
    ),
    OperationSpec(
        type="replace_substring",
        category="Text",
        label="Replace substring",
        description="Replace every literal occurrence of a substring in text columns.",
        columns_mode="required",
        fields=[
            OperationFieldSpec(
                name="find",
                label="Find (literal text)",
                kind="text",
                placeholder="Text to find (must not be empty)",
            ),
            OperationFieldSpec(
                name="replacement",
                label="Replace with",
                kind="text",
                required=False,
                default="",
                placeholder="Replacement text (may be empty)",
            ),
        ],
        notes=(
            "Literal, case-sensitive replacement of every non-overlapping occurrence "
            "from left to right. Regular expressions are not interpreted."
        ),
    ),
    OperationSpec(
        type="empty_to_null",
        category="Text",
        label="Empty strings to null",
        description="Convert empty text values to null.",
        columns_mode="required",
        notes=(
            "Affects exact empty strings only. Run Trim whitespace first to handle "
            "whitespace-only values."
        ),
    ),
    # ------------------------------------------------------------------ numerical
    OperationSpec(
        type="min_max_scale",
        category="Numerical",
        label="Min-max normalization",
        description="Scale numeric columns to the [0, 1] range using observed min and max.",
        columns_mode="required",
        notes=(
            "x' = (x - min) / (max - min), computed from non-missing values. Nulls and "
            "NaN are preserved. A constant column (max = min) is set to 0.0 for every "
            "non-missing value to avoid division by zero."
        ),
    ),
    OperationSpec(
        type="standardize",
        category="Numerical",
        label="Standardize (z-score)",
        description="Center each numeric column on 0 with standard deviation 1.",
        columns_mode="required",
        notes=(
            "z = (x - mean) / std using the population standard deviation (ddof = 0). "
            "Nulls and NaN are preserved. A constant column (std = 0) is set to 0.0 "
            "for every non-missing value."
        ),
    ),
    OperationSpec(
        type="clip",
        category="Numerical",
        label="Clip values",
        description="Clamp numeric values below a minimum and/or above a maximum.",
        columns_mode="required",
        fields=[
            OperationFieldSpec(
                name="min",
                label="Minimum",
                kind="number",
                required=False,
                placeholder="No lower bound",
                help="Finite number. Leave empty for no lower bound.",
            ),
            OperationFieldSpec(
                name="max",
                label="Maximum",
                kind="number",
                required=False,
                placeholder="No upper bound",
                help="Finite number. Leave empty for no upper bound.",
            ),
        ],
        notes=(
            "Values below min become min; values above max become max; values inside "
            "the interval are unchanged. At least one bound is required. Nulls and NaN "
            "are preserved. Non-integral bounds promote integer columns to Float64."
        ),
    ),
]

SPECS_BY_TYPE: dict[str, OperationSpec] = {spec.type: spec for spec in OPERATION_SPECS}
