"""ML Laboratory service: validation, persistence, background training, results.

Design notes
------------
* Dataset files are only ever read; nothing here modifies a source dataset.
* An experiment is persisted (status ``created``) with one pending model slot
  per selected algorithm. ``queue_experiment`` atomically moves it to
  ``queued`` and the route schedules ``execute_experiment`` as a background
  task, so the HTTP request returns immediately.
* Each model slot transitions pending → running → succeeded/failed
  independently. A single failing model never stops the remaining models; the
  experiment ends ``completed``, ``completed_with_errors`` or ``failed``.
* Trained pipelines and test prediction rows are written to the artifact store
  and never embedded in SQLite.
"""

import json
import logging
import math
import uuid
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

import polars as pl

from app.core.config import Settings
from app.core.errors import ApiError
from app.engines.compute.device import ComputeUnavailableError
from app.engines.compute.schemas import WORKLOAD_GRADIENT_BOOSTING
from app.engines.csv import scan_dataset_csv
from app.engines.ml.catalog import (
    MLCatalogResponse,
    build_catalog,
    get_algorithm_spec,
    metric_specs_for_task,
)
from app.engines.ml.engine import MLExperimentEngine, PreparedTrainingData
from app.engines.ml.evaluation import build_comparison, resolve_primary_metric
from app.engines.ml.predictions import (
    filter_raw_rows,
    raw_prediction_stats,
    serialize_prediction_row,
    validate_raw_prediction_rows,
)
from app.engines.ml.schemas import (
    AlgorithmSelection,
    ComputePlan,
    ExperimentConfig,
    PredictionRow,
    PredictRequest,
    PredictResponse,
    PreprocessingConfig,
    SplitConfig,
    SplitSummary,
    ValidationResponse,
)
from app.models.dataset import DatasetRecord
from app.models.ml import MLExperimentRecord, MLModelRecord
from app.repositories.dataset_repository import DatasetRepository
from app.repositories.ml_repository import MLRepository
from app.schemas.ml import (
    ComparisonRow,
    ExperimentDetail,
    ExperimentResults,
    ExperimentStatus,
    ExperimentSummary,
    ModelDetail,
    ModelStatusOut,
    PredictionPage,
    to_experiment_detail,
    to_experiment_summary,
    to_model_out,
)
from app.services.compute_service import ComputeService
from app.services.dataset_cache import DatasetFrameCache
from app.services.ml_artifacts import ArtifactError, MLArtifactStore
from app.services.storage import DatasetStorage

logger = logging.getLogger("dataworkbench.ml")


class _ExperimentFailure(Exception):
    """Expected experiment-level failure with a user-facing message."""


def _dumps(value: Any) -> str:
    return json.dumps(value, allow_nan=False)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _describe_error(exc: Exception, limit: int = 800) -> str:
    text = str(exc).strip()
    if not text:
        text = exc.__class__.__name__
    elif exc.__class__.__name__ not in text:
        text = f"{exc.__class__.__name__}: {text}"
    return text[:limit]


class MLService:
    def __init__(
        self,
        *,
        settings: Settings,
        dataset_repository: DatasetRepository,
        ml_repository: MLRepository,
        storage: DatasetStorage,
        artifacts: MLArtifactStore,
        engine: MLExperimentEngine,
        compute_service: ComputeService | None = None,
        frame_cache: DatasetFrameCache | None = None,
    ) -> None:
        self._settings = settings
        self._datasets = dataset_repository
        self._repo = ml_repository
        self._storage = storage
        self._artifacts = artifacts
        self._engine = engine
        self._compute = compute_service
        self._frame_cache = frame_cache

    # ---------------------------------------------------------------- catalog
    def get_catalog(self) -> MLCatalogResponse:
        return build_catalog(self._settings)

    # --------------------------------------------------------------- datasets
    def _load_frame(self, dataset_id: str) -> tuple[DatasetRecord, pl.DataFrame]:
        record = self._datasets.get(dataset_id)
        if record is None:
            raise ApiError(404, "dataset_not_found", "Dataset not found.")
        try:
            path = self._storage.path_for(record.stored_filename)
        except ValueError as exc:
            raise ApiError(
                404, "dataset_file_missing", "The dataset file is missing from storage."
            ) from exc
        if not path.is_file():
            raise ApiError(
                404, "dataset_file_missing", "The dataset file is missing from storage."
            )
        try:
            df = (
                self._frame_cache.read(path)
                if self._frame_cache is not None
                else scan_dataset_csv(path).collect()
            )
        except Exception as exc:
            logger.exception("ML could not read dataset %s", dataset_id)
            raise ApiError(
                422,
                "dataset_unreadable",
                "The stored dataset could not be read for ML training.",
            ) from exc
        return record, df

    def _get_experiment_or_404(self, experiment_id: str) -> MLExperimentRecord:
        record = self._repo.get_experiment(experiment_id)
        if record is None:
            raise ApiError(404, "experiment_not_found", "Experiment not found.")
        return record

    def _get_model_or_404(self, experiment_id: str, model_id: str) -> MLModelRecord:
        self._get_experiment_or_404(experiment_id)
        record = self._repo.get_model(experiment_id, model_id)
        if record is None:
            raise ApiError(404, "model_not_found", "Model not found in this experiment.")
        return record

    # ------------------------------------------------------------- validation
    def _compute_plan(self, config: ExperimentConfig, rows: int) -> ComputePlan:
        """Resolve the requested compute backend for this experiment config."""
        gpu_algorithms = sorted(
            selection.algorithm
            for selection in config.algorithms
            if (spec := get_algorithm_spec(config.task_type, selection.algorithm))
            and spec.supports_gpu
        )
        if not gpu_algorithms:
            requested_gpu = config.compute_backend == "gpu"
            return ComputePlan(
                requested=config.compute_backend,
                effective="cpu",
                fallback=requested_gpu,
                reason=(
                    "GPU was requested, but none of the selected algorithms has a GPU "
                    "implementation; every model runs on CPU."
                    if requested_gpu
                    else "None of the selected algorithms has a GPU implementation; every "
                    "model runs on CPU."
                ),
                gpu_algorithms=[],
            )
        if self._compute is None:
            return ComputePlan(
                requested=config.compute_backend,
                effective="cpu",
                fallback=config.compute_backend != "cpu",
                reason="Compute detection is unavailable; models run on CPU.",
                gpu_algorithms=gpu_algorithms,
            )
        try:
            resolution = self._compute.resolve(
                workload=WORKLOAD_GRADIENT_BOOSTING,
                rows=rows,
                requested=config.compute_backend,
            )
        except ComputeUnavailableError as exc:
            raise ApiError(409, "gpu_unavailable", str(exc)) from exc
        return ComputePlan(
            requested=resolution.requested,
            effective=resolution.effective,
            fallback=resolution.fallback,
            reason=resolution.reason,
            gpu_algorithms=gpu_algorithms,
        )

    def validate(self, config: ExperimentConfig) -> ValidationResponse:
        _, df = self._load_frame(config.dataset_id)
        outcome = self._engine.validate(df, config)
        response = outcome.response
        plan = self._compute_plan(config, df.height)
        response = response.model_copy(update={"compute": plan})
        if plan.effective == "cpu" and plan.requested != "cpu":
            response = response.model_copy(
                update={"warnings": [*response.warnings, f"Compute: {plan.reason}"]}
            )
        return response

    # ---------------------------------------------------------------- create
    def create_experiment(self, config: ExperimentConfig) -> ExperimentDetail:
        _, df = self._load_frame(config.dataset_id)
        outcome = self._engine.validate(df, config)
        response = outcome.response
        if not response.valid:
            raise ApiError(
                422,
                "invalid_experiment_config",
                " ".join(response.errors) or "The experiment configuration is invalid.",
            )

        experiment_id = str(uuid.uuid4())
        algorithm_entries: list[dict[str, Any]] = []
        model_records: list[MLModelRecord] = []
        resolved_by_algorithm = {
            item.algorithm: item for item in outcome.resolved_algorithms
        }
        for selection in config.algorithms:
            resolved = resolved_by_algorithm.get(selection.algorithm)
            if resolved is None:  # pragma: no cover - guarded by validation
                raise ApiError(
                    422,
                    "invalid_experiment_config",
                    f"Algorithm '{selection.algorithm}' could not be resolved.",
                )
            algorithm_config = {
                "algorithm": selection.algorithm,
                "display_name": resolved.display_name,
                "params": resolved.params,
            }
            algorithm_entries.append(algorithm_config)
            spec = get_algorithm_spec(config.task_type, selection.algorithm)
            model_records.append(
                MLModelRecord(
                    id=str(uuid.uuid4()),
                    experiment_id=experiment_id,
                    algorithm=selection.algorithm,
                    display_name=spec.label if spec else selection.algorithm,
                    status="pending",
                    config=algorithm_config,
                )
            )

        record = MLExperimentRecord(
            id=experiment_id,
            name=config.name,
            dataset_id=config.dataset_id,
            task_type=config.task_type,
            target_column=config.target_column,
            feature_columns=list(config.feature_columns),
            split_config=config.split.model_dump(),
            preprocessing_config=config.preprocessing.model_dump(),
            algorithms=algorithm_entries,
            split_summary=response.split.model_dump() if response.split else None,
            numeric_columns=list(outcome.numeric_features),
            categorical_columns=list(outcome.categorical_features),
            status="created",
            compute_backend=config.compute_backend,
        )
        self._repo.create_experiment(record, model_records)
        stored = self._repo.get_experiment(experiment_id)
        assert stored is not None
        return to_experiment_detail(stored, self._repo.list_models(experiment_id))

    # ------------------------------------------------------------------ reads
    def list_experiments(self) -> list[ExperimentSummary]:
        summaries: list[ExperimentSummary] = []
        for record in self._repo.list_experiments():
            models = self._repo.list_models(record.id)
            summaries.append(to_experiment_summary(record, models))
        return summaries

    def get_experiment(self, experiment_id: str) -> ExperimentDetail:
        record = self._get_experiment_or_404(experiment_id)
        return to_experiment_detail(record, self._repo.list_models(experiment_id))

    def get_status(self, experiment_id: str) -> ExperimentStatus:
        record = self._get_experiment_or_404(experiment_id)
        models = self._repo.list_models(experiment_id)
        total = len(models)
        succeeded = sum(1 for model in models if model.status == "succeeded")
        failed = sum(1 for model in models if model.status == "failed")
        pending = sum(1 for model in models if model.status == "pending")
        running = sum(1 for model in models if model.status == "running")
        completed = succeeded + failed
        return ExperimentStatus(
            experiment_id=record.id,
            status=record.status,
            error=record.error,
            created_at=record.created_at,
            started_at=record.started_at,
            completed_at=record.completed_at,
            total_models=total,
            completed_models=completed,
            succeeded_models=succeeded,
            failed_models=failed,
            pending_models=pending,
            running_models=running,
            progress_fraction=round(completed / total, 6) if total else 0.0,
            models=[
                ModelStatusOut(
                    model_id=model.id,
                    algorithm=model.algorithm,
                    display_name=model.display_name,
                    status=model.status,
                    duration_ms=model.duration_ms,
                    error=model.error,
                    compute_backend=model.compute_backend,
                )
                for model in models
            ],
        )

    # ------------------------------------------------------------------- run
    def queue_experiment(self, experiment_id: str) -> ExperimentDetail:
        record = self._get_experiment_or_404(experiment_id)
        if record.status not in ("created", "failed"):
            if record.status in ("queued", "running"):
                raise ApiError(
                    409,
                    "experiment_already_running",
                    "This experiment is already queued or running.",
                )
            raise ApiError(
                409,
                "experiment_already_run",
                "This experiment has already been run. Create a new experiment to "
                "train again with different settings.",
            )
        previous_status = record.status
        if not self._repo.try_queue_experiment(experiment_id):
            raise ApiError(
                409,
                "experiment_already_running",
                "This experiment is already queued or running.",
            )
        if previous_status == "failed":
            # Retrying a failed experiment: discard partial artifacts and reset
            # every model slot before the worker starts.
            self._artifacts.clear_experiment(experiment_id)
            self._repo.reset_models(experiment_id)
        stored = self._repo.get_experiment(experiment_id)
        assert stored is not None
        return to_experiment_detail(stored, self._repo.list_models(experiment_id))

    @staticmethod
    def _config_from_record(record: MLExperimentRecord) -> ExperimentConfig:
        return ExperimentConfig(
            name=record.name,
            dataset_id=record.dataset_id,
            task_type=record.task_type,  # type: ignore[arg-type]
            target_column=record.target_column,
            feature_columns=record.feature_columns,
            split=SplitConfig(**record.split_config),
            preprocessing=PreprocessingConfig(**record.preprocessing_config),
            algorithms=[
                AlgorithmSelection(
                    algorithm=item["algorithm"],
                    params=dict(item.get("params") or {}),
                )
                for item in record.algorithms
            ],
            compute_backend=record.compute_backend,  # type: ignore[arg-type]
        )

    def execute_experiment(self, experiment_id: str) -> None:
        """Background worker: train every model slot and persist results."""
        try:
            record = self._repo.get_experiment(experiment_id)
            if record is None:
                logger.warning("Experiment %s disappeared before execution", experiment_id)
                return
            self._repo.update_experiment(
                experiment_id, status="running", started_at=_utcnow(), error=None
            )
            try:
                data = self._prepare_for_execution(record)
            except ApiError as exc:
                self._fail_experiment(experiment_id, exc.message)
                return
            except _ExperimentFailure as exc:
                self._fail_experiment(experiment_id, str(exc))
                return
            if data.split is not None:
                self._repo.update_experiment(
                    experiment_id, split_summary_json=_dumps(data.split.model_dump())
                )

            models = self._repo.list_models(experiment_id)
            resolved_by_algorithm = self._resolved_params(record)

            # Resolve the compute backend once for the whole run. The per-model
            # backend is still recorded from what actually executed.
            compute_backend = "cpu"
            allow_gpu_fallback = True
            gpu_models = [
                model
                for model in models
                if (spec := get_algorithm_spec(record.task_type, model.algorithm))
                and spec.supports_gpu
            ]
            if self._compute is not None and gpu_models:
                try:
                    resolution = self._compute.resolve(
                        workload=WORKLOAD_GRADIENT_BOOSTING,
                        rows=data.X_train.shape[0] + data.X_test.shape[0],
                        requested=record.compute_backend,
                    )
                    compute_backend = resolution.effective
                    allow_gpu_fallback = resolution.fallback_allowed
                    if resolution.fallback:
                        logger.warning("ML experiment %s: %s", experiment_id, resolution.reason)
                except ComputeUnavailableError as exc:
                    self._fail_experiment(experiment_id, str(exc))
                    return

            budget_started = perf_counter()
            budget = float(self._settings.ml_max_training_seconds)
            succeeded = 0
            failed = 0
            for model in models:
                if model.status != "pending":
                    continue
                elapsed = perf_counter() - budget_started
                if elapsed >= budget:
                    self._repo.update_model(
                        model.id,
                        status="failed",
                        error=(
                            f"Skipped: the experiment training budget of {budget:g} seconds "
                            "was exhausted before this model started."
                        ),
                        completed_at=_utcnow(),
                    )
                    failed += 1
                    continue
                self._repo.update_model(model.id, status="running")
                model_started = perf_counter()
                try:
                    params = resolved_by_algorithm.get(model.algorithm)
                    if params is None:
                        raise ValueError(
                            f"Algorithm '{model.algorithm}' has no resolved parameters."
                        )
                    bundle = self._engine.train_single(
                        data,
                        model.algorithm,
                        params,
                        compute_backend=compute_backend,
                        allow_gpu_fallback=allow_gpu_fallback,
                    )
                    if bundle.extra.get("compute_note"):
                        logger.warning(
                            "Model %s (%s): %s",
                            model.id,
                            model.algorithm,
                            bundle.extra["compute_note"],
                        )
                    artifact_filename = self._artifacts.save_model(
                        experiment_id,
                        model.id,
                        {
                            "pipeline": bundle.fitted_pipeline,
                            "experiment_id": experiment_id,
                            "model_id": model.id,
                            "task_type": data.task_type,
                            "target_column": data.target_column,
                            "feature_columns": data.feature_columns,
                            "numeric_columns": data.numeric_columns,
                            "categorical_columns": data.categorical_columns,
                            "classes": bundle.classes,
                            "algorithm": model.algorithm,
                            "random_seed": data.random_seed,
                        },
                    )
                    self._artifacts.save_predictions(
                        experiment_id,
                        model.id,
                        {
                            "experiment_id": experiment_id,
                            "model_id": model.id,
                            "task_type": data.task_type,
                            "rows": [
                                serialize_prediction_row(row) for row in bundle.predictions
                            ],
                        },
                    )
                    self._repo.update_model(
                        model.id,
                        status="succeeded",
                        duration_ms=bundle.duration_ms,
                        train_rows=bundle.train_rows,
                        test_rows=bundle.test_rows,
                        metrics_json=_dumps(bundle.metrics),
                        classification_report_json=_dumps(bundle.classification_report)
                        if bundle.classification_report is not None
                        else None,
                        confusion_matrix_json=_dumps(bundle.confusion_matrix)
                        if bundle.confusion_matrix is not None
                        else None,
                        classes_json=_dumps(bundle.classes)
                        if bundle.classes is not None
                        else None,
                        error_distribution_json=_dumps(bundle.error_distribution)
                        if bundle.error_distribution is not None
                        else None,
                        error=None,
                        artifact_filename=artifact_filename,
                        completed_at=_utcnow(),
                        compute_backend=bundle.compute_backend,
                    )
                    succeeded += 1
                except Exception as exc:
                    logger.exception(
                        "Model %s (%s) failed in experiment %s",
                        model.id,
                        model.algorithm,
                        experiment_id,
                    )
                    self._artifacts.delete_model_artifacts(experiment_id, model.id)
                    duration_ms = round((perf_counter() - model_started) * 1000.0, 3)
                    self._repo.update_model(
                        model.id,
                        status="failed",
                        duration_ms=duration_ms,
                        train_rows=int(data.X_train.shape[0]),
                        test_rows=int(data.X_test.shape[0]),
                        error=_describe_error(exc),
                        error_distribution_json=None,
                        completed_at=_utcnow(),
                    )
                    failed += 1

            if succeeded == 0:
                self._repo.update_experiment(
                    experiment_id,
                    status="failed",
                    error=(
                        "All selected models failed to train. Inspect each model's error "
                        "for details."
                    ),
                    completed_at=_utcnow(),
                )
            elif failed > 0:
                self._repo.update_experiment(
                    experiment_id,
                    status="completed_with_errors",
                    error=None,
                    completed_at=_utcnow(),
                )
            else:
                self._repo.update_experiment(
                    experiment_id,
                    status="completed",
                    error=None,
                    completed_at=_utcnow(),
                )
        except Exception:
            logger.exception("Unexpected failure while running experiment %s", experiment_id)
            try:
                self._fail_experiment(
                    experiment_id, "An unexpected internal error interrupted the experiment."
                )
            except Exception:  # pragma: no cover - last-resort guard
                logger.exception("Could not mark experiment %s as failed", experiment_id)

    def _resolved_params(
        self, record: MLExperimentRecord
    ) -> dict[str, dict[str, Any]]:
        """Algorithm parameters from the stored (already validated) config."""
        return {
            item["algorithm"]: dict(item.get("params") or {})
            for item in record.algorithms
        }

    def _prepare_for_execution(self, record: MLExperimentRecord) -> PreparedTrainingData:
        config = self._config_from_record(record)
        _, df = self._load_frame(record.dataset_id)
        outcome = self._engine.validate(df, config)
        if not outcome.response.valid or outcome.response.split is None:
            raise _ExperimentFailure(
                "The experiment is no longer valid for its dataset: "
                + (" ".join(outcome.response.errors) or "unknown validation error")
            )
        try:
            return self._engine.prepare(df, config)
        except ValueError as exc:
            raise _ExperimentFailure(str(exc)) from exc

    def _fail_experiment(self, experiment_id: str, message: str) -> None:
        now = _utcnow()
        clean_message = message[:2000]
        for model in self._repo.list_models(experiment_id):
            if model.status in ("pending", "running"):
                self._repo.update_model(
                    model.id,
                    status="failed",
                    error=clean_message[:800],
                    completed_at=now,
                )
        self._repo.update_experiment(
            experiment_id,
            status="failed",
            error=clean_message,
            completed_at=now,
        )

    # --------------------------------------------------------------- results
    def get_results(
        self, experiment_id: str, primary_metric: str | None = None
    ) -> ExperimentResults:
        record = self._get_experiment_or_404(experiment_id)
        models = self._repo.list_models(experiment_id)
        try:
            metric = resolve_primary_metric(record.task_type, primary_metric)
        except ValueError as exc:
            raise ApiError(400, "invalid_primary_metric", str(exc)) from exc
        comparison = build_comparison(
            record.task_type,
            [
                {
                    "model_id": model.id,
                    "status": model.status,
                    "metrics": model.metrics or {},
                }
                for model in models
            ],
            metric,
        )
        models_by_id = {model.id: model for model in models}
        rows: list[ComparisonRow] = []
        for entry in comparison.entries:
            model = models_by_id[entry.model_id]
            rows.append(
                ComparisonRow(
                    rank=entry.rank,
                    model_id=model.id,
                    display_name=model.display_name,
                    algorithm=model.algorithm,
                    status=model.status,
                    value=entry.value,
                    metrics=model.metrics or {},
                    duration_ms=model.duration_ms,
                    train_rows=model.train_rows,
                    test_rows=model.test_rows,
                    error=model.error,
                    compute_backend=model.compute_backend,
                )
            )
        metric_spec = next(
            (spec for spec in metric_specs_for_task(record.task_type) if spec.key == metric),
            None,
        )
        metric_label = metric_spec.label if metric_spec else metric
        direction_word = "higher" if comparison.direction == "higher" else "lower"
        if comparison.best_model_id is not None:
            note = (
                f"Best by {metric_label} ({metric}) on the held-out test set; "
                f"{direction_word} is better. Best for this metric only — not a "
                "universal best model."
            )
        else:
            note = (
                f"No trained model has a comparable {metric_label} score yet. "
                "Metrics are computed on the held-out test set."
            )
        split_summary = (
            SplitSummary(**record.split_summary) if record.split_summary else None
        )
        return ExperimentResults(
            experiment_id=record.id,
            name=record.name,
            task_type=record.task_type,  # type: ignore[arg-type]
            status=record.status,
            split=split_summary,
            primary_metric=metric,
            metric_direction=comparison.direction,  # type: ignore[arg-type]
            best_model_id=comparison.best_model_id,
            best_model_note=note,
            comparison=rows,
        )

    # ----------------------------------------------------------- predictions
    def get_predictions(
        self,
        experiment_id: str,
        model_id: str,
        *,
        page: int = 1,
        page_size: int | None = None,
        only_incorrect: bool = False,
    ) -> PredictionPage:
        record = self._get_experiment_or_404(experiment_id)
        model = self._repo.get_model(experiment_id, model_id)
        if model is None:
            raise ApiError(404, "model_not_found", "Model not found in this experiment.")
        if page < 1:
            raise ApiError(422, "invalid_page", "Page must be 1 or greater.")
        effective_page_size = (
            page_size
            if page_size is not None
            else self._settings.ml_predictions_default_page_size
        )
        if not (
            1
            <= effective_page_size
            <= self._settings.ml_predictions_max_page_size
        ):
            raise ApiError(
                422,
                "invalid_page_size",
                f"Page size must be between 1 and "
                f"{self._settings.ml_predictions_max_page_size}.",
            )
        if model.status != "succeeded":
            raise ApiError(
                409,
                "model_not_ready",
                "Predictions are only available for models that trained successfully. "
                f"This model's status is '{model.status}'.",
            )
        try:
            payload = self._artifacts.load_predictions(experiment_id, model_id)
        except ArtifactError as exc:
            raise ApiError(
                409,
                "artifact_unavailable",
                f"{exc} Retrain the experiment to regenerate this artifact.",
            ) from exc
        if payload.get("model_id") != model_id or payload.get("experiment_id") != experiment_id:
            raise ApiError(
                409,
                "artifact_unavailable",
                "The stored predictions artifact does not match this model.",
            )
        try:
            rows = validate_raw_prediction_rows(record.task_type, payload.get("rows"))
        except (ValueError, TypeError) as exc:
            raise ApiError(
                409,
                "artifact_unavailable",
                f"The stored predictions artifact is corrupted: {exc}",
            ) from exc

        total = len(rows)
        stats = raw_prediction_stats(record.task_type, rows)
        filtered = filter_raw_rows(
            rows,
            record.task_type,
            only_incorrect and record.task_type == "classification",
        )
        filtered_total = len(filtered)
        total_pages = (
            math.ceil(filtered_total / effective_page_size) if filtered_total else 0
        )
        if total_pages == 0:
            clamped_page = 1
            page_slice: list[dict[str, Any]] = []
        else:
            clamped_page = min(max(page, 1), total_pages)
            start = (clamped_page - 1) * effective_page_size
            page_slice = filtered[start : start + effective_page_size]
        page_rows = [PredictionRow(**row) for row in page_slice]
        return PredictionPage(
            experiment_id=experiment_id,
            model_id=model.id,
            display_name=model.display_name,
            task_type=record.task_type,  # type: ignore[arg-type]
            target_column=record.target_column,
            classes=model.classes,
            total=total,
            filtered_total=filtered_total,
            page=clamped_page,
            page_size=effective_page_size,
            total_pages=total_pages,
            only_incorrect=bool(only_incorrect and record.task_type == "classification"),
            stats=stats,
            error_distribution=model.error_distribution,
            rows=page_rows,
        )

    # ---------------------------------------------------------- model details
    def get_model_detail(self, experiment_id: str, model_id: str) -> ModelDetail:
        record = self._get_experiment_or_404(experiment_id)
        model = self._repo.get_model(experiment_id, model_id)
        if model is None:
            raise ApiError(404, "model_not_found", "Model not found in this experiment.")
        numeric = list(record.numeric_columns or [])
        categorical = list(record.categorical_columns or [])
        if not numeric and not categorical:
            categorical = list(record.feature_columns)
        artifact_available = model.status == "succeeded" and self._artifacts.model_exists(
            experiment_id, model_id
        )
        return ModelDetail(
            **to_model_out(model).model_dump(),
            task_type=record.task_type,  # type: ignore[arg-type]
            target_column=record.target_column,
            feature_columns=list(record.feature_columns),
            numeric_columns=numeric,
            categorical_columns=categorical,
            artifact_available=artifact_available,
        )

    # ---------------------------------------------------------- model predict
    def predict_with_model(
        self, experiment_id: str, model_id: str, request: PredictRequest
    ) -> PredictResponse:
        record = self._get_experiment_or_404(experiment_id)
        model = self._repo.get_model(experiment_id, model_id)
        if model is None:
            raise ApiError(404, "model_not_found", "Model not found in this experiment.")
        if len(request.rows) > self._settings.ml_predict_max_batch_size:
            raise ApiError(
                422,
                "too_many_rows",
                f"At most {self._settings.ml_predict_max_batch_size} rows can be "
                "predicted per request.",
            )
        if model.status != "succeeded":
            raise ApiError(
                409,
                "model_not_ready",
                "Only models that trained successfully can make predictions. "
                f"This model's status is '{model.status}'.",
            )
        try:
            payload = self._artifacts.load_model(experiment_id, model_id)
        except ArtifactError as exc:
            raise ApiError(
                409,
                "artifact_unavailable",
                f"{exc} Retrain the experiment to regenerate this model.",
            ) from exc
        if payload.get("model_id") != model_id or payload.get("experiment_id") != experiment_id:
            raise ApiError(
                409,
                "artifact_unavailable",
                "The saved model artifact does not match this model.",
            )
        feature_columns = list(payload["feature_columns"])
        numeric_columns = list(payload["numeric_columns"])
        self._validate_prediction_rows(request.rows, feature_columns, set(numeric_columns))
        try:
            predictions = self._engine.predict_rows(
                payload["pipeline"],
                task_type=payload["task_type"],
                feature_columns=feature_columns,
                numeric_columns=numeric_columns,
                classes=payload.get("classes"),
                rows=request.rows,
            )
        except Exception as exc:
            logger.exception("Prediction failed for model %s", model_id)
            raise ApiError(
                422,
                "prediction_failed",
                "The saved model could not produce predictions for these rows: "
                + _describe_error(exc, 300),
            ) from exc
        return PredictResponse(
            experiment_id=experiment_id,
            model_id=model_id,
            task_type=record.task_type,  # type: ignore[arg-type]
            predictions=predictions,
        )

    @staticmethod
    def _validate_prediction_rows(
        rows: list[dict[str, Any]],
        feature_columns: list[str],
        numeric_columns: set[str],
    ) -> None:
        allowed = set(feature_columns)
        errors: list[str] = []
        for row_number, row in enumerate(rows, start=1):
            unknown = sorted(set(row) - allowed)
            if unknown:
                errors.append(
                    f"Row {row_number}: unknown column(s) {', '.join(unknown)}."
                )
            for name in feature_columns:
                value = row.get(name)
                if value is None:
                    continue  # missing values are imputed by the saved pipeline
                if name in numeric_columns:
                    if isinstance(value, bool) or not isinstance(value, (int, float)):
                        errors.append(
                            f"Row {row_number}: feature '{name}' must be a number or null."
                        )
                    elif not math.isfinite(float(value)):
                        errors.append(
                            f"Row {row_number}: feature '{name}' must be a finite number."
                        )
                else:
                    if isinstance(value, (bool, str, int, float)):
                        if isinstance(value, float) and not math.isfinite(value):
                            errors.append(
                                f"Row {row_number}: feature '{name}' must be a finite "
                                "value or null."
                            )
                    else:
                        errors.append(
                            f"Row {row_number}: feature '{name}' must be a single "
                            "value (text, number, boolean) or null."
                        )
        if errors:
            shown = errors[:10]
            if len(errors) > 10:
                shown.append(f"... and {len(errors) - 10} more issue(s).")
            raise ApiError(422, "invalid_prediction_input", " ".join(shown))
