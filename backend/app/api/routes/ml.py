"""ML Laboratory routes: catalog, validation, experiments, training, results."""

from fastapi import APIRouter, BackgroundTasks, Depends, Query

from app.api.deps import get_ml_service
from app.engines.ml.catalog import MLCatalogResponse
from app.engines.ml.schemas import (
    ExperimentConfig,
    PredictRequest,
    PredictResponse,
    ValidationResponse,
)
from app.schemas.ml import (
    ExperimentDetail,
    ExperimentResults,
    ExperimentStatus,
    ExperimentSummary,
    ModelDetail,
    PredictionPage,
)
from app.services.ml_service import MLService

router = APIRouter(tags=["ml"])


@router.get(
    "/ml/catalog",
    response_model=MLCatalogResponse,
    summary="ML algorithm and metric catalog",
    description=(
        "Supported task types, classification/regression algorithms with their "
        "validated hyperparameters and defaults, metric definitions and server limits."
    ),
)
def get_ml_catalog(service: MLService = Depends(get_ml_service)) -> MLCatalogResponse:
    return service.get_catalog()


@router.post(
    "/ml/validate",
    response_model=ValidationResponse,
    summary="Validate an ML experiment configuration",
    description=(
        "Checks the target, features, task suitability, missing targets, algorithm "
        "parameters and planned train/test split against the real dataset. Returns "
        "per-issue errors and warnings; nothing is stored."
    ),
)
def validate_ml_experiment(
    payload: ExperimentConfig,
    service: MLService = Depends(get_ml_service),
) -> ValidationResponse:
    return service.validate(payload)


@router.post(
    "/ml/experiments",
    response_model=ExperimentDetail,
    status_code=201,
    summary="Create an ML experiment",
    description=(
        "Validates the configuration against the dataset and persists the experiment "
        "with pending model slots. Training does not start until POST .../run."
    ),
)
def create_ml_experiment(
    payload: ExperimentConfig,
    service: MLService = Depends(get_ml_service),
) -> ExperimentDetail:
    return service.create_experiment(payload)


@router.get(
    "/ml/experiments",
    response_model=list[ExperimentSummary],
    summary="List ML experiments",
    description="Persisted experiments, newest first, with status and model counts.",
)
def list_ml_experiments(
    service: MLService = Depends(get_ml_service),
) -> list[ExperimentSummary]:
    return service.list_experiments()


@router.get(
    "/ml/experiments/{experiment_id}",
    response_model=ExperimentDetail,
    summary="Get an ML experiment",
    description=(
        "Configuration, split summary, status and all model slots with their "
        "test-set metrics and errors."
    ),
)
def get_ml_experiment(
    experiment_id: str,
    service: MLService = Depends(get_ml_service),
) -> ExperimentDetail:
    return service.get_experiment(experiment_id)


@router.post(
    "/ml/experiments/{experiment_id}/run",
    response_model=ExperimentDetail,
    status_code=202,
    summary="Start training an ML experiment",
    description=(
        "Queues the experiment and schedules background training. Returns immediately "
        "with HTTP 202; poll the status endpoint for genuine per-model progress. A "
        "failed experiment can be retried; completed experiments cannot be re-run."
    ),
)
def run_ml_experiment(
    experiment_id: str,
    background_tasks: BackgroundTasks,
    service: MLService = Depends(get_ml_service),
) -> ExperimentDetail:
    detail = service.queue_experiment(experiment_id)
    background_tasks.add_task(service.execute_experiment, experiment_id)
    return detail


@router.get(
    "/ml/experiments/{experiment_id}/status",
    response_model=ExperimentStatus,
    summary="Poll ML experiment status",
    description=(
        "Experiment status plus per-model slot states and genuine completed/total "
        "model counts (no fabricated progress estimates)."
    ),
)
def get_ml_experiment_status(
    experiment_id: str,
    service: MLService = Depends(get_ml_service),
) -> ExperimentStatus:
    return service.get_status(experiment_id)


@router.get(
    "/ml/experiments/{experiment_id}/results",
    response_model=ExperimentResults,
    summary="Get ML experiment results",
    description=(
        "Held-out test metrics for every model, ranked comparison by the selected "
        "primary metric, and the best model for that metric only."
    ),
)
def get_ml_experiment_results(
    experiment_id: str,
    primary_metric: str | None = Query(
        None,
        description=(
            "Metric used to rank models. Defaults to accuracy (classification) or "
            "R² (regression). Unknown metrics return code invalid_primary_metric."
        ),
    ),
    service: MLService = Depends(get_ml_service),
) -> ExperimentResults:
    return service.get_results(experiment_id, primary_metric)


@router.get(
    "/ml/experiments/{experiment_id}/predictions",
    response_model=PredictionPage,
    summary="Get paginated held-out test predictions",
    description=(
        "Page through actual vs predicted values for one trained model. Prediction "
        "rows are stored server-side in artifacts and only one page is returned per "
        "request. Classification supports filtering to incorrect rows only."
    ),
)
def get_ml_experiment_predictions(
    experiment_id: str,
    model_id: str = Query(..., min_length=1, description="Model slot id."),
    page: int = Query(1, ge=1, description="1-based page number."),
    page_size: int | None = Query(
        None, ge=1, description="Rows per page (server default/max apply)."
    ),
    only_incorrect: bool = Query(
        False, description="Classification only: return only misclassified rows."
    ),
    service: MLService = Depends(get_ml_service),
) -> PredictionPage:
    return service.get_predictions(
        experiment_id,
        model_id,
        page=page,
        page_size=page_size,
        only_incorrect=only_incorrect,
    )


@router.get(
    "/ml/experiments/{experiment_id}/models/{model_id}",
    response_model=ModelDetail,
    summary="Get ML model details",
    description=(
        "Full configuration, metrics, classification report, confusion matrix, error "
        "distribution and artifact availability for one model."
    ),
)
def get_ml_model(
    experiment_id: str,
    model_id: str,
    service: MLService = Depends(get_ml_service),
) -> ModelDetail:
    return service.get_model_detail(experiment_id, model_id)


@router.post(
    "/ml/experiments/{experiment_id}/models/{model_id}/predict",
    response_model=PredictResponse,
    summary="Predict with a saved model",
    description=(
        "Runs inference on new rows using the persisted pipeline for a successfully "
        "trained model. Missing feature values are imputed by the saved pipeline; "
        "unknown categories are ignored as during evaluation."
    ),
)
def predict_with_ml_model(
    experiment_id: str,
    model_id: str,
    payload: PredictRequest,
    service: MLService = Depends(get_ml_service),
) -> PredictResponse:
    return service.predict_with_model(experiment_id, model_id, payload)
