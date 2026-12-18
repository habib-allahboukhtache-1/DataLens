"""Static ML catalog: supported tasks, algorithms, hyperparameters and metrics.

The catalog is the single source of truth for the frontend wizard (algorithm
choices, parameter inputs, defaults) and for server-side parameter validation.
Only a small, curated set of hyperparameters is exposed in V1.
"""

import math
from typing import Any, Literal

from pydantic import BaseModel

from app.core.config import Settings
from app.engines.ml.schemas import (
    ALGORITHMS_BY_TASK,
    CLASSIFICATION_METRICS,
    REGRESSION_METRICS,
    PreprocessingConfig,
    SplitConfig,
    TaskType,
)

ParamKind = Literal["integer", "optional_integer", "number", "boolean", "select"]


class ParamOption(BaseModel):
    value: str
    label: str


class AlgorithmParamSpec(BaseModel):
    name: str
    label: str
    kind: ParamKind
    default: Any = None
    min: float | None = None
    max: float | None = None
    step: float | None = None
    options: list[ParamOption] | None = None
    description: str = ""


class AlgorithmSpec(BaseModel):
    algorithm: str
    label: str
    description: str
    params: list[AlgorithmParamSpec]
    defaults: dict[str, Any]
    supports_gpu: bool = False


class MetricSpec(BaseModel):
    key: str
    label: str
    direction: Literal["higher", "lower"]
    description: str


class TaskSpec(BaseModel):
    task_type: TaskType
    label: str
    description: str
    target_kind: Literal["categorical", "numeric"]
    algorithms: list[AlgorithmSpec]
    metrics: list[MetricSpec]


class MLDefaults(BaseModel):
    split: SplitConfig
    preprocessing: PreprocessingConfig


class MLLimits(BaseModel):
    max_models_per_experiment: int
    max_rows: int
    min_rows: int
    max_feature_columns: int
    min_test_size: float
    max_test_size: float
    max_estimators: int
    max_neighbors: int
    max_training_seconds: float
    predictions_default_page_size: int
    predictions_max_page_size: int
    predict_max_batch_size: int


class MLCatalogResponse(BaseModel):
    tasks: list[TaskSpec]
    defaults: MLDefaults
    limits: MLLimits


def _depth_param() -> AlgorithmParamSpec:
    return AlgorithmParamSpec(
        name="max_depth",
        label="Max depth",
        kind="optional_integer",
        default=None,
        min=1,
        max=50,
        description="Maximum tree depth. Leave empty for unlimited depth.",
    )


def _leaf_param() -> AlgorithmParamSpec:
    return AlgorithmParamSpec(
        name="min_samples_leaf",
        label="Min samples per leaf",
        kind="integer",
        default=1,
        min=1,
        max=50,
        description="Minimum number of training samples required at each leaf.",
    )


def _tree_criterion() -> AlgorithmParamSpec:
    return AlgorithmParamSpec(
        name="criterion",
        label="Split criterion",
        kind="select",
        default="squared_error",
        options=[
            ParamOption(value="squared_error", label="Squared error"),
            ParamOption(value="absolute_error", label="Absolute error"),
        ],
        description="Function used to measure split quality.",
    )


def _kernel_param() -> AlgorithmParamSpec:
    return AlgorithmParamSpec(
        name="kernel",
        label="Kernel",
        kind="select",
        default="rbf",
        options=[
            ParamOption(value="rbf", label="RBF"),
            ParamOption(value="linear", label="Linear"),
        ],
        description="Kernel function mapping samples into feature space.",
    )


def _gamma_param() -> AlgorithmParamSpec:
    return AlgorithmParamSpec(
        name="gamma",
        label="Gamma",
        kind="select",
        default="scale",
        options=[
            ParamOption(value="scale", label="Scale (1 / n_features)"),
            ParamOption(value="auto", label="Auto (1 / n_features)"),
        ],
        description="Kernel coefficient for the RBF kernel.",
    )


def _weights_param() -> AlgorithmParamSpec:
    return AlgorithmParamSpec(
        name="weights",
        label="Neighbour weights",
        kind="select",
        default="uniform",
        options=[
            ParamOption(value="uniform", label="Uniform"),
            ParamOption(value="distance", label="Distance-weighted"),
        ],
        description="Weighting scheme used for neighbour votes.",
    )


_CLASSIFICATION_ALGORITHMS: list[AlgorithmSpec] = [
    AlgorithmSpec(
        algorithm="logistic_regression",
        label="Logistic Regression",
        description=(
            "Linear classifier that estimates class probabilities with a regularized "
            "logistic loss. Fast, interpretable baseline."
        ),
        params=[
            AlgorithmParamSpec(
                name="C",
                label="Regularization (C)",
                kind="number",
                default=1.0,
                min=0.001,
                max=1000.0,
                step=0.1,
                description="Inverse regularization strength; smaller values = stronger regularization.",
            ),
            AlgorithmParamSpec(
                name="max_iter",
                label="Max iterations",
                kind="integer",
                default=1000,
                min=100,
                max=5000,
                step=50,
                description="Maximum solver iterations before stopping.",
            ),
        ],
        defaults={"C": 1.0, "max_iter": 1000},
    ),
    AlgorithmSpec(
        algorithm="decision_tree_classifier",
        label="Decision Tree Classifier",
        description=(
            "Single tree that recursively splits features by impurity reduction. "
            "Easy to inspect but can overfit without depth limits."
        ),
        params=[
            AlgorithmParamSpec(
                name="criterion",
                label="Split criterion",
                kind="select",
                default="gini",
                options=[
                    ParamOption(value="gini", label="Gini impurity"),
                    ParamOption(value="entropy", label="Entropy (information gain)"),
                ],
                description="Function used to measure split quality.",
            ),
            _depth_param(),
            _leaf_param(),
        ],
        defaults={"criterion": "gini", "max_depth": None, "min_samples_leaf": 1},
    ),
    AlgorithmSpec(
        algorithm="random_forest_classifier",
        label="Random Forest Classifier",
        description=(
            "Ensemble of decision trees trained on bootstrap samples with random "
            "feature subsets; usually more robust than a single tree."
        ),
        params=[
            AlgorithmParamSpec(
                name="n_estimators",
                label="Number of trees",
                kind="integer",
                default=100,
                min=10,
                max=300,
                step=10,
                description="Number of trees in the forest.",
            ),
            _depth_param(),
            _leaf_param(),
        ],
        defaults={"n_estimators": 100, "max_depth": None, "min_samples_leaf": 1},
    ),
    AlgorithmSpec(
        algorithm="knn_classifier",
        label="K-Nearest Neighbors",
        description=(
            "Classifies each sample by the majority vote of its nearest training "
            "neighbours in scaled feature space."
        ),
        params=[
            AlgorithmParamSpec(
                name="n_neighbors",
                label="Neighbours (k)",
                kind="integer",
                default=5,
                min=1,
                max=50,
                step=1,
                description="Number of nearest training samples used for the vote.",
            ),
            _weights_param(),
        ],
        defaults={"n_neighbors": 5, "weights": "uniform"},
    ),
    AlgorithmSpec(
        algorithm="svc_classifier",
        label="Support Vector Classifier",
        description=(
            "Finds a maximum-margin decision boundary using support vectors; "
            "effective on small and medium-sized datasets."
        ),
        params=[
            AlgorithmParamSpec(
                name="C",
                label="Regularization (C)",
                kind="number",
                default=1.0,
                min=0.001,
                max=1000.0,
                step=0.1,
                description="Penalty for misclassified samples; smaller values = wider margin.",
            ),
            _kernel_param(),
            _gamma_param(),
        ],
        defaults={"C": 1.0, "kernel": "rbf", "gamma": "scale"},
    ),
    AlgorithmSpec(
        algorithm="xgboost_classifier",
        label="XGBoost Classifier",
        description=(
            "Gradient-boosted decision trees with histogram splits. Trains on the GPU "
            "when a CUDA-enabled XGBoost build and an NVIDIA GPU are available, and on "
            "CPU otherwise."
        ),
        params=[
            AlgorithmParamSpec(
                name="n_estimators",
                label="Number of boosting rounds",
                kind="integer",
                default=100,
                min=10,
                max=300,
                step=10,
                description="Number of sequentially added trees.",
            ),
            AlgorithmParamSpec(
                name="max_depth",
                label="Max tree depth",
                kind="integer",
                default=6,
                min=1,
                max=20,
                step=1,
                description="Maximum depth of each boosted tree.",
            ),
            AlgorithmParamSpec(
                name="learning_rate",
                label="Learning rate",
                kind="number",
                default=0.1,
                min=0.01,
                max=1.0,
                step=0.05,
                description="Shrinkage applied to each tree's contribution.",
            ),
        ],
        defaults={"n_estimators": 100, "max_depth": 6, "learning_rate": 0.1},
        supports_gpu=True,
    ),
]

_REGRESSION_ALGORITHMS: list[AlgorithmSpec] = [
    AlgorithmSpec(
        algorithm="linear_regression",
        label="Linear Regression",
        description=(
            "Ordinary least squares fit of a linear relationship between features "
            "and the numeric target. Fast, interpretable baseline."
        ),
        params=[
            AlgorithmParamSpec(
                name="fit_intercept",
                label="Fit intercept",
                kind="boolean",
                default=True,
                description="Whether to estimate an intercept term.",
            )
        ],
        defaults={"fit_intercept": True},
    ),
    AlgorithmSpec(
        algorithm="ridge_regression",
        label="Ridge Regression",
        description=(
            "Linear regression with L2 regularization, which stabilizes coefficients "
            "when features are correlated."
        ),
        params=[
            AlgorithmParamSpec(
                name="alpha",
                label="Regularization (alpha)",
                kind="number",
                default=1.0,
                min=0.0,
                max=10000.0,
                step=0.1,
                description="L2 penalty strength; larger values shrink coefficients more.",
            ),
            AlgorithmParamSpec(
                name="fit_intercept",
                label="Fit intercept",
                kind="boolean",
                default=True,
                description="Whether to estimate an intercept term.",
            ),
        ],
        defaults={"alpha": 1.0, "fit_intercept": True},
    ),
    AlgorithmSpec(
        algorithm="decision_tree_regressor",
        label="Decision Tree Regressor",
        description=(
            "Single regression tree that recursively splits features to minimize "
            "prediction error within leaves."
        ),
        params=[_tree_criterion(), _depth_param(), _leaf_param()],
        defaults={"criterion": "squared_error", "max_depth": None, "min_samples_leaf": 1},
    ),
    AlgorithmSpec(
        algorithm="random_forest_regressor",
        label="Random Forest Regressor",
        description=(
            "Ensemble of regression trees that averages predictions to reduce "
            "variance compared with a single tree."
        ),
        params=[
            AlgorithmParamSpec(
                name="n_estimators",
                label="Number of trees",
                kind="integer",
                default=100,
                min=10,
                max=300,
                step=10,
                description="Number of trees in the forest.",
            ),
            _depth_param(),
            _leaf_param(),
        ],
        defaults={"n_estimators": 100, "max_depth": None, "min_samples_leaf": 1},
    ),
    AlgorithmSpec(
        algorithm="knn_regressor",
        label="K-Nearest Neighbors Regressor",
        description=(
            "Predicts the average target of the nearest training neighbours in "
            "scaled feature space."
        ),
        params=[
            AlgorithmParamSpec(
                name="n_neighbors",
                label="Neighbours (k)",
                kind="integer",
                default=5,
                min=1,
                max=50,
                step=1,
                description="Number of nearest training samples used for the average.",
            ),
            _weights_param(),
        ],
        defaults={"n_neighbors": 5, "weights": "uniform"},
    ),
    AlgorithmSpec(
        algorithm="svr_regressor",
        label="Support Vector Regressor",
        description=(
            "Support Vector Regression fitting a margin around predictions; "
            "sensitive to feature scaling, which the preprocessing pipeline handles."
        ),
        params=[
            AlgorithmParamSpec(
                name="C",
                label="Regularization (C)",
                kind="number",
                default=1.0,
                min=0.001,
                max=1000.0,
                step=0.1,
                description="Penalty for errors outside the epsilon tube.",
            ),
            AlgorithmParamSpec(
                name="epsilon",
                label="Epsilon",
                kind="number",
                default=0.1,
                min=0.0,
                max=100.0,
                step=0.05,
                description="Width of the error-insensitive tube around predictions.",
            ),
            _kernel_param(),
            _gamma_param(),
        ],
        defaults={"C": 1.0, "epsilon": 0.1, "kernel": "rbf", "gamma": "scale"},
    ),
    AlgorithmSpec(
        algorithm="xgboost_regressor",
        label="XGBoost Regressor",
        description=(
            "Gradient-boosted regression trees with histogram splits. Trains on the GPU "
            "when a CUDA-enabled XGBoost build and an NVIDIA GPU are available, and on "
            "CPU otherwise."
        ),
        params=[
            AlgorithmParamSpec(
                name="n_estimators",
                label="Number of boosting rounds",
                kind="integer",
                default=100,
                min=10,
                max=300,
                step=10,
                description="Number of sequentially added trees.",
            ),
            AlgorithmParamSpec(
                name="max_depth",
                label="Max tree depth",
                kind="integer",
                default=6,
                min=1,
                max=20,
                step=1,
                description="Maximum depth of each boosted tree.",
            ),
            AlgorithmParamSpec(
                name="learning_rate",
                label="Learning rate",
                kind="number",
                default=0.1,
                min=0.01,
                max=1.0,
                step=0.05,
                description="Shrinkage applied to each tree's contribution.",
            ),
        ],
        defaults={"n_estimators": 100, "max_depth": 6, "learning_rate": 0.1},
        supports_gpu=True,
    ),
]

CLASSIFICATION_METRIC_SPECS: list[MetricSpec] = [
    MetricSpec(
        key="accuracy",
        label="Accuracy",
        direction="higher",
        description="Share of test samples classified correctly.",
    ),
    MetricSpec(
        key="f1_macro",
        label="F1 (macro)",
        direction="higher",
        description="Unweighted mean of per-class F1 scores; treats all classes equally.",
    ),
    MetricSpec(
        key="f1_weighted",
        label="F1 (weighted)",
        direction="higher",
        description="F1 averaged across classes weighted by class support.",
    ),
    MetricSpec(
        key="precision_macro",
        label="Precision (macro)",
        direction="higher",
        description="Unweighted mean of per-class precision.",
    ),
    MetricSpec(
        key="precision_weighted",
        label="Precision (weighted)",
        direction="higher",
        description="Precision averaged across classes weighted by class support.",
    ),
    MetricSpec(
        key="recall_macro",
        label="Recall (macro)",
        direction="higher",
        description="Unweighted mean of per-class recall.",
    ),
    MetricSpec(
        key="recall_weighted",
        label="Recall (weighted)",
        direction="higher",
        description="Recall averaged across classes weighted by class support.",
    ),
]

REGRESSION_METRIC_SPECS: list[MetricSpec] = [
    MetricSpec(
        key="r2",
        label="R²",
        direction="higher",
        description="Coefficient of determination; 1 is perfect, 0 matches predicting the mean.",
    ),
    MetricSpec(
        key="mae",
        label="MAE",
        direction="lower",
        description="Mean absolute error in target units.",
    ),
    MetricSpec(
        key="rmse",
        label="RMSE",
        direction="lower",
        description="Square root of the mean squared error, in target units.",
    ),
    MetricSpec(
        key="mse",
        label="MSE",
        direction="lower",
        description="Mean squared error in squared target units.",
    ),
]

_SPECS: dict[str, list[AlgorithmSpec]] = {
    "classification": _CLASSIFICATION_ALGORITHMS,
    "regression": _REGRESSION_ALGORITHMS,
}


def get_task_algorithms(task_type: str) -> list[AlgorithmSpec]:
    return _SPECS.get(task_type, [])


def get_algorithm_spec(task_type: str, algorithm: str) -> AlgorithmSpec | None:
    for spec in get_task_algorithms(task_type):
        if spec.algorithm == algorithm:
            return spec
    return None


def build_catalog(settings: Settings) -> MLCatalogResponse:
    return MLCatalogResponse(
        tasks=[
            TaskSpec(
                task_type="classification",
                label="Classification",
                description=(
                    "Predict a discrete class label (binary or multiclass). "
                    "The target column is treated as categorical."
                ),
                target_kind="categorical",
                algorithms=_CLASSIFICATION_ALGORITHMS,
                metrics=CLASSIFICATION_METRIC_SPECS,
            ),
            TaskSpec(
                task_type="regression",
                label="Regression",
                description=(
                    "Predict a continuous numeric value. The target column must be "
                    "numeric."
                ),
                target_kind="numeric",
                algorithms=_REGRESSION_ALGORITHMS,
                metrics=REGRESSION_METRIC_SPECS,
            ),
        ],
        defaults=MLDefaults(split=SplitConfig(), preprocessing=PreprocessingConfig()),
        limits=MLLimits(
            max_models_per_experiment=settings.ml_max_models_per_experiment,
            max_rows=settings.ml_max_rows,
            min_rows=settings.ml_min_rows,
            max_feature_columns=settings.ml_max_feature_columns,
            min_test_size=settings.ml_min_test_size,
            max_test_size=settings.ml_max_test_size,
            max_estimators=settings.ml_max_estimators,
            max_neighbors=settings.ml_max_neighbors,
            max_training_seconds=settings.ml_max_training_seconds,
            predictions_default_page_size=settings.ml_predictions_default_page_size,
            predictions_max_page_size=settings.ml_predictions_max_page_size,
            predict_max_batch_size=settings.ml_predict_max_batch_size,
        ),
    )


def _effective_bounds(spec: AlgorithmParamSpec, settings: Settings) -> tuple[float | None, float | None]:
    low, high = spec.min, spec.max
    if spec.name == "n_estimators" and high is not None:
        high = min(high, float(settings.ml_max_estimators))
    if spec.name == "n_neighbors" and high is not None:
        high = min(high, float(settings.ml_max_neighbors))
    return low, high


def validate_algorithm_params(
    task_type: str,
    algorithm: str,
    params: dict[str, Any],
    settings: Settings,
) -> tuple[dict[str, Any] | None, list[str]]:
    """Validate hyperparameters for one algorithm and fill in defaults.

    Returns ``(resolved_params, errors)``; ``resolved_params`` is ``None`` when
    validation failed.
    """
    errors: list[str] = []
    if task_type not in ALGORITHMS_BY_TASK:
        return None, [f"Unsupported task type '{task_type}'."]
    if algorithm not in ALGORITHMS_BY_TASK[task_type]:
        allowed = ", ".join(ALGORITHMS_BY_TASK[task_type])
        return None, [
            f"Algorithm '{algorithm}' is not supported for {task_type}. Choose from: {allowed}."
        ]
    spec = get_algorithm_spec(task_type, algorithm)
    assert spec is not None  # ensured by ALGORITHMS_BY_TASK
    label = spec.label
    specs_by_name = {param.name: param for param in spec.params}
    unknown = sorted(set(params) - set(specs_by_name))
    if unknown:
        errors.append(
            f"{label}: unknown parameter(s) {', '.join(unknown)}. "
            f"Allowed: {', '.join(specs_by_name)}."
        )

    resolved: dict[str, Any] = {}
    for param_spec in spec.params:
        name = param_spec.name
        raw = params.get(name, param_spec.default)
        low, high = _effective_bounds(param_spec, settings)
        if param_spec.kind == "optional_integer":
            if raw is None:
                resolved[name] = None
                continue
            if isinstance(raw, bool) or not isinstance(raw, int):
                errors.append(f"{label}: '{param_spec.label}' must be a whole number or empty.")
                continue
            if (low is not None and raw < low) or (high is not None and raw > high):
                errors.append(
                    f"{label}: '{param_spec.label}' must be between {int(low)} and {int(high)}."
                )
                continue
            resolved[name] = raw
        elif param_spec.kind == "integer":
            if isinstance(raw, bool) or not isinstance(raw, int):
                errors.append(f"{label}: '{param_spec.label}' must be a whole number.")
                continue
            if (low is not None and raw < low) or (high is not None and raw > high):
                errors.append(
                    f"{label}: '{param_spec.label}' must be between {int(low)} and {int(high)}."
                )
                continue
            resolved[name] = raw
        elif param_spec.kind == "number":
            if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                errors.append(f"{label}: '{param_spec.label}' must be a number.")
                continue
            value = float(raw)
            if not math.isfinite(value):
                errors.append(f"{label}: '{param_spec.label}' must be a finite number.")
                continue
            if (low is not None and value < low) or (high is not None and value > high):
                errors.append(
                    f"{label}: '{param_spec.label}' must be between {low:g} and {high:g}."
                )
                continue
            resolved[name] = value
        elif param_spec.kind == "boolean":
            if not isinstance(raw, bool):
                errors.append(f"{label}: '{param_spec.label}' must be true or false.")
                continue
            resolved[name] = raw
        elif param_spec.kind == "select":
            options = [option.value for option in (param_spec.options or [])]
            if not isinstance(raw, str) or raw not in options:
                errors.append(
                    f"{label}: '{param_spec.label}' must be one of: {', '.join(options)}."
                )
                continue
            resolved[name] = raw
    if errors:
        return None, errors
    return resolved, []


def metric_specs_for_task(task_type: str) -> list[MetricSpec]:
    return CLASSIFICATION_METRIC_SPECS if task_type == "classification" else REGRESSION_METRIC_SPECS


def metric_keys_for_task(task_type: str) -> tuple[str, ...]:
    return CLASSIFICATION_METRICS if task_type == "classification" else REGRESSION_METRICS
