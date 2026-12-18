"""Scikit-learn estimator factories for every supported algorithm.

Only the curated hyperparameters validated by the catalog are forwarded.
Every estimator receives an explicit ``random_state`` where it is randomized so
runs with the same configuration and seed are reproducible. Estimators that
support parallel work receive ``n_jobs`` from the application settings
(default ``-1``: all logical cores; Random Forest measured ~9x faster than
single-threaded on the development CPU).
"""

import inspect
import warnings
from typing import Any

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LinearRegression, LogisticRegression, Ridge
from sklearn.neighbors import KNeighborsClassifier, KNeighborsRegressor
from sklearn.pipeline import Pipeline
from sklearn.svm import SVC, SVR
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

# scikit-learn 1.10 renamed LogisticRegression's ``C`` to ``alpha`` (alpha = 1/C).
_LOGISTIC_HAS_ALPHA = "alpha" in inspect.signature(LogisticRegression).parameters
# ``probability`` may be removed from SVC in future releases.
_SVC_SUPPORTS_PROBABILITY = "probability" in inspect.signature(SVC).parameters


def build_estimator(
    task_type: str,
    algorithm: str,
    params: dict[str, Any],
    random_seed: int,
    n_jobs: int = 1,
    device: str = "cpu",
) -> Any:
    """Create an unfitted estimator for the given algorithm and resolved params.

    ``device`` is only honoured by GPU-capable algorithms (currently XGBoost);
    everything else always runs on CPU.
    """
    if task_type == "classification":
        if algorithm == "logistic_regression":
            regularization: dict[str, Any]
            if _LOGISTIC_HAS_ALPHA:
                regularization = {"alpha": 1.0 / float(params["C"])}
            else:
                regularization = {"C": float(params["C"])}
            return LogisticRegression(
                max_iter=int(params["max_iter"]),
                random_state=random_seed,
                **regularization,
            )
        if algorithm == "decision_tree_classifier":
            return DecisionTreeClassifier(
                criterion=str(params["criterion"]),
                max_depth=params.get("max_depth"),
                min_samples_leaf=int(params["min_samples_leaf"]),
                random_state=random_seed,
            )
        if algorithm == "random_forest_classifier":
            return RandomForestClassifier(
                n_estimators=int(params["n_estimators"]),
                max_depth=params.get("max_depth"),
                min_samples_leaf=int(params["min_samples_leaf"]),
                random_state=random_seed,
                n_jobs=n_jobs,
            )
        if algorithm == "knn_classifier":
            return KNeighborsClassifier(
                n_neighbors=int(params["n_neighbors"]),
                weights=str(params["weights"]),
                n_jobs=n_jobs,
            )
        if algorithm == "svc_classifier":
            svc_kwargs: dict[str, Any] = {
                "C": float(params["C"]),
                "kernel": str(params["kernel"]),
                "gamma": str(params["gamma"]),
                "random_state": random_seed,
            }
            if _SVC_SUPPORTS_PROBABILITY:
                svc_kwargs["probability"] = True
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", FutureWarning)
                return SVC(**svc_kwargs)
        if algorithm == "xgboost_classifier":
            try:
                from xgboost import XGBClassifier
            except ImportError as exc:  # pragma: no cover - core dependency
                raise ValueError(
                    "XGBoost is not installed; install the backend ML dependencies."
                ) from exc
            return XGBClassifier(
                n_estimators=int(params["n_estimators"]),
                max_depth=int(params["max_depth"]),
                learning_rate=float(params["learning_rate"]),
                tree_method="hist",
                eval_metric="logloss",
                random_state=random_seed,
                n_jobs=n_jobs,
                device=device,
            )
    elif task_type == "regression":
        if algorithm == "linear_regression":
            return LinearRegression(fit_intercept=bool(params["fit_intercept"]))
        if algorithm == "ridge_regression":
            return Ridge(
                alpha=float(params["alpha"]),
                fit_intercept=bool(params["fit_intercept"]),
                random_state=random_seed,
            )
        if algorithm == "decision_tree_regressor":
            return DecisionTreeRegressor(
                criterion=str(params["criterion"]),
                max_depth=params.get("max_depth"),
                min_samples_leaf=int(params["min_samples_leaf"]),
                random_state=random_seed,
            )
        if algorithm == "random_forest_regressor":
            return RandomForestRegressor(
                n_estimators=int(params["n_estimators"]),
                max_depth=params.get("max_depth"),
                min_samples_leaf=int(params["min_samples_leaf"]),
                random_state=random_seed,
                n_jobs=n_jobs,
            )
        if algorithm == "knn_regressor":
            return KNeighborsRegressor(
                n_neighbors=int(params["n_neighbors"]),
                weights=str(params["weights"]),
                n_jobs=n_jobs,
            )
        if algorithm == "svr_regressor":
            return SVR(
                C=float(params["C"]),
                epsilon=float(params["epsilon"]),
                kernel=str(params["kernel"]),
                gamma=str(params["gamma"]),
            )
        if algorithm == "xgboost_regressor":
            try:
                from xgboost import XGBRegressor
            except ImportError as exc:  # pragma: no cover - core dependency
                raise ValueError(
                    "XGBoost is not installed; install the backend ML dependencies."
                ) from exc
            return XGBRegressor(
                n_estimators=int(params["n_estimators"]),
                max_depth=int(params["max_depth"]),
                learning_rate=float(params["learning_rate"]),
                tree_method="hist",
                eval_metric="rmse",
                random_state=random_seed,
                n_jobs=n_jobs,
                device=device,
            )
    raise ValueError(f"Unsupported algorithm '{algorithm}' for task '{task_type}'.")


def build_model_pipeline(
    preprocessor: ColumnTransformer,
    estimator: Any,
) -> Pipeline:
    """Compose preprocessing and estimator into a single sklearn Pipeline.

    Fitting the pipeline fits the preprocessor on the training rows only.
    """
    return Pipeline(
        steps=[
            ("preprocess", preprocessor),
            ("model", estimator),
        ]
    )


def supports_probabilities(estimator: Any) -> bool:
    return hasattr(estimator, "predict_proba")
