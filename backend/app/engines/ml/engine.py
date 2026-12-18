"""High-level ML engine: dataset preparation and single-model training.

The engine is framework-agnostic (no FastAPI, no SQLite). The service layer
drives it model by model so training progress and failures can be persisted
independently. Preprocessing is assembled per model and fitted inside the
sklearn Pipeline on the training split only — the engine never preprocesses
the full dataset before splitting.
"""

import logging
import warnings
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any

import numpy as np
import polars as pl

from app.core.config import Settings
from app.engines.ml.catalog import get_algorithm_spec
from app.engines.ml.evaluation import (
    evaluate_classification,
    evaluate_regression,
)
from app.engines.ml.predictions import (
    build_classification_predictions,
    build_regression_predictions,
)
from app.engines.ml.preprocessing import (
    build_feature_matrix,
    build_feature_matrix_from_rows,
    build_preprocessor,
)
from app.engines.ml.schemas import (
    ExperimentConfig,
    PredictionResult,
    PredictionRow,
    PreprocessingConfig,
    SplitSummary,
)
from app.engines.ml.splitting import split_dataset
from app.engines.ml.training import build_estimator, build_model_pipeline
from app.engines.ml.validators import (
    ValidationOutcome,
    validate_experiment_config,
)

logger = logging.getLogger("dataworkbench.ml")


@dataclass
class PreparedTrainingData:
    """Usable rows, feature matrices and split indices for one experiment."""

    task_type: str
    target_column: str
    feature_columns: list[str]
    numeric_columns: list[str]
    categorical_columns: list[str]
    preprocessing: PreprocessingConfig
    split: SplitSummary
    X_train: np.ndarray
    X_test: np.ndarray
    y_train: np.ndarray
    y_test: np.ndarray
    test_original_indices: list[int]
    classes: list[str] | None
    random_seed: int


@dataclass
class TrainedModelBundle:
    """In-memory output of training + evaluating one model."""

    fitted_pipeline: Any
    metrics: dict[str, float | None]
    classification_report: dict[str, Any] | None
    confusion_matrix: dict[str, Any] | None
    classes: list[str] | None
    error_distribution: dict[str, Any] | None
    predictions: list[PredictionRow]
    duration_ms: float
    train_rows: int
    test_rows: int
    # Backend that actually fitted this model ("cpu" or "gpu").
    compute_backend: str = "cpu"
    extra: dict[str, Any] = field(default_factory=dict)


class MLExperimentEngine:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    # ------------------------------------------------------------ validation
    def validate(self, df: pl.DataFrame, config: ExperimentConfig) -> ValidationOutcome:
        return validate_experiment_config(df, config, self._settings)

    # ----------------------------------------------------------- preparation
    def prepare(self, df: pl.DataFrame, config: ExperimentConfig) -> PreparedTrainingData:
        """Filter usable rows, build feature matrices and split deterministically.

        No imputation or scaling happens here: raw feature matrices are passed to
        the model pipeline so preprocessing is fitted on training rows only.
        """
        outcome = self.validate(df, config)
        if not outcome.response.valid or outcome.usable_mask is None:
            details = "; ".join(outcome.response.errors) or "invalid configuration"
            raise ValueError(f"Cannot prepare training data: {details}")
        split_summary = outcome.response.split
        if split_summary is None:
            raise ValueError("Cannot prepare training data without a valid split configuration.")

        mask_series = pl.Series("__usable__", outcome.usable_mask, dtype=pl.Boolean)
        usable_df = df.filter(mask_series)
        numeric_columns = outcome.numeric_features
        categorical_columns = outcome.categorical_features
        feature_columns = list(config.feature_columns)

        X_all = build_feature_matrix(
            usable_df, feature_columns, numeric_columns, categorical_columns
        )

        if config.task_type == "classification":
            labels = outcome.labels
            if labels is None or len(labels) != usable_df.height:
                raise ValueError("Classification labels could not be prepared.")
            y_all = np.asarray(labels, dtype=object)
            stratify_labels = labels if config.split.stratify else None
            split = split_dataset(
                usable_df.height,
                total_rows=df.height,
                excluded_rows=df.height - usable_df.height,
                config=config.split,
                stratify_labels=stratify_labels,
            )
            classes: list[str] | None = sorted(set(labels))
        else:
            y_all = (
                usable_df[config.target_column]
                .cast(pl.Float64)
                .fill_null(0.0)
                .to_numpy()
                .astype(float)
            )
            split = split_dataset(
                usable_df.height,
                total_rows=df.height,
                excluded_rows=df.height - usable_df.height,
                config=config.split,
                stratify_labels=None,
            )
            classes = None

        if split.summary != split_summary:  # pragma: no cover - defensive guard
            raise ValueError("Split preview did not match the executed split.")

        usable_original_indices = np.flatnonzero(np.asarray(outcome.usable_mask, dtype=bool))
        test_original_indices = [
            int(usable_original_indices[position]) for position in split.test.tolist()
        ]
        train = split.train
        test = split.test
        return PreparedTrainingData(
            task_type=config.task_type,
            target_column=config.target_column,
            feature_columns=feature_columns,
            numeric_columns=numeric_columns,
            categorical_columns=categorical_columns,
            preprocessing=config.preprocessing,
            split=split.summary,
            X_train=X_all[train],
            X_test=X_all[test],
            y_train=y_all[train],
            y_test=y_all[test],
            test_original_indices=test_original_indices,
            classes=classes,
            random_seed=config.split.random_seed,
        )

    # -------------------------------------------------------------- training
    def _build_pipeline(
        self,
        data: PreparedTrainingData,
        algorithm: str,
        params: dict[str, Any],
        device: str,
    ) -> Any:
        preprocessor = build_preprocessor(
            data.preprocessing,
            data.feature_columns,
            data.numeric_columns,
            data.categorical_columns,
        )
        estimator = build_estimator(
            data.task_type,
            algorithm,
            params,
            data.random_seed,
            n_jobs=self._settings.ml_n_jobs,
            device=device,
        )
        return build_model_pipeline(preprocessor, estimator)

    @staticmethod
    def _fit(pipeline: Any, data: PreparedTrainingData) -> float:
        started = perf_counter()
        with warnings.catch_warnings():
            # scikit-learn 1.10 deprecates SVC(probability=True); we rely on it
            # deliberately for probability outputs and will migrate when the
            # documented replacement stabilises.
            warnings.simplefilter("ignore", FutureWarning)
            pipeline.fit(data.X_train, data.y_train)
        return round((perf_counter() - started) * 1000.0, 3)

    @staticmethod
    def _make_artifact_cpu_friendly(pipeline: Any) -> None:
        """Pin a GPU-trained estimator to CPU so saved artifacts stay portable."""
        model = pipeline.named_steps.get("model") if hasattr(pipeline, "named_steps") else None
        if model is None:
            return
        try:
            if "device" in model.get_params():
                model.set_params(device="cpu")
            booster = model.get_booster()
            booster.set_param({"device": "cpu"})
        except Exception:
            logger.debug("Could not pin estimator to CPU after GPU training", exc_info=True)

    def train_single(
        self,
        data: PreparedTrainingData,
        algorithm: str,
        params: dict[str, Any],
        compute_backend: str = "cpu",
        allow_gpu_fallback: bool = True,
    ) -> TrainedModelBundle:
        """Fit preprocessing + estimator on the training split and evaluate on test.

        A fresh preprocessing transformer is built for every model, so each
        model's imputation/scaling/encoding statistics are learned solely from
        ``X_train``. ``compute_backend`` is the already-resolved backend: GPU is
        used only for algorithms that support it, and if the GPU fit fails the
        model is retried on CPU (when allowed) with the real backend recorded.
        """
        spec = get_algorithm_spec(data.task_type, algorithm)
        if spec is None:
            raise ValueError(f"Unknown algorithm '{algorithm}' for task '{data.task_type}'.")
        device = "cuda" if compute_backend == "gpu" and spec.supports_gpu else "cpu"
        actual_backend = "gpu" if device == "cuda" else "cpu"
        compute_note: str | None = None

        pipeline = self._build_pipeline(data, algorithm, params, device)
        try:
            duration_ms = self._fit(pipeline, data)
        except Exception as exc:
            if device != "cuda" or not allow_gpu_fallback:
                raise
            logger.warning(
                "GPU training failed for %s (%s); retrying on CPU.",
                algorithm,
                exc.__class__.__name__,
            )
            compute_note = (
                f"GPU training failed ({exc.__class__.__name__}); retrained on CPU."
            )
            device = "cpu"
            actual_backend = "cpu"
            pipeline = self._build_pipeline(data, algorithm, params, "cpu")
            duration_ms = self._fit(pipeline, data)

        if device == "cuda":
            # The fit ran on GPU; keep the saved pipeline usable on CPU-only hosts.
            self._make_artifact_cpu_friendly(pipeline)
        model = pipeline.named_steps["model"]

        if data.task_type == "classification":
            y_pred = np.asarray(pipeline.predict(data.X_test), dtype=object)
            y_pred_labels = [str(value) for value in y_pred.tolist()]
            y_true_labels = [str(value) for value in np.asarray(data.y_test).tolist()]
            model_classes = [str(value) for value in getattr(model, "classes_", data.classes or [])]
            probabilities: np.ndarray | None = None
            if hasattr(model, "predict_proba"):
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", FutureWarning)
                    raw_probabilities = np.asarray(
                        pipeline.predict_proba(data.X_test), dtype=float
                    )
                if raw_probabilities.ndim == 2 and raw_probabilities.shape[0] == len(y_pred_labels):
                    probabilities = raw_probabilities
            evaluation = evaluate_classification(y_true_labels, y_pred_labels, model_classes)
            predictions = build_classification_predictions(
                original_indices=data.test_original_indices,
                y_true=y_true_labels,
                y_pred=y_pred_labels,
                classes=model_classes,
                probabilities=probabilities,
            )
            return TrainedModelBundle(
                fitted_pipeline=pipeline,
                metrics=evaluation.metrics,
                classification_report=evaluation.report,
                confusion_matrix=evaluation.confusion_matrix,
                classes=model_classes,
                error_distribution=evaluation.error_distribution,
                predictions=predictions,
                duration_ms=duration_ms,
                train_rows=int(data.X_train.shape[0]),
                test_rows=int(data.X_test.shape[0]),
                compute_backend=actual_backend,
                extra={"compute_note": compute_note} if compute_note else {},
            )

        y_pred_reg = np.asarray(pipeline.predict(data.X_test), dtype=float).reshape(-1)
        y_true_reg = np.asarray(data.y_test, dtype=float).reshape(-1)
        evaluation_reg = evaluate_regression(y_true_reg.tolist(), y_pred_reg.tolist())
        predictions_reg = build_regression_predictions(
            original_indices=data.test_original_indices,
            y_true=y_true_reg.tolist(),
            y_pred=y_pred_reg.tolist(),
        )
        return TrainedModelBundle(
            fitted_pipeline=pipeline,
            metrics=evaluation_reg.metrics,
            classification_report=None,
            confusion_matrix=None,
            classes=None,
            error_distribution=evaluation_reg.error_distribution,
            predictions=predictions_reg,
            duration_ms=duration_ms,
            train_rows=int(data.X_train.shape[0]),
            test_rows=int(data.X_test.shape[0]),
            compute_backend=actual_backend,
            extra={"compute_note": compute_note} if compute_note else {},
        )

    # ------------------------------------------------------------- inference
    @staticmethod
    def predict_rows(
        fitted_pipeline: Any,
        *,
        task_type: str,
        feature_columns: list[str],
        numeric_columns: list[str],
        classes: list[str] | None,
        rows: list[dict[str, Any]],
    ) -> list[PredictionResult]:
        """Run inference for validated feature rows using a saved pipeline."""
        matrix = build_feature_matrix_from_rows(rows, feature_columns, numeric_columns)
        model = fitted_pipeline.named_steps["model"] if hasattr(fitted_pipeline, "named_steps") else fitted_pipeline
        if task_type == "classification":
            raw_predictions = fitted_pipeline.predict(matrix)
            model_classes = [str(value) for value in getattr(model, "classes_", classes or [])]
            probability_rows: np.ndarray | None = None
            if hasattr(model, "predict_proba"):
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", FutureWarning)
                    probability_rows = np.asarray(
                        fitted_pipeline.predict_proba(matrix), dtype=float
                    )
            results: list[PredictionResult] = []
            for position, raw in enumerate(np.asarray(raw_predictions, dtype=object).tolist()):
                probability_map: dict[str, float] | None = None
                if probability_rows is not None and probability_rows.ndim == 2:
                    probability_map = {
                        label: round(float(probability_rows[position, class_index]), 6)
                        for class_index, label in enumerate(model_classes)
                    }
                results.append(
                    PredictionResult(
                        predicted_class=str(raw),
                        probabilities=probability_map,
                    )
                )
            return results
        raw_values = np.asarray(fitted_pipeline.predict(matrix), dtype=float).reshape(-1)
        return [
            PredictionResult(predicted_value=round(float(value), 6))
            for value in raw_values.tolist()
        ]
