"""Cleaning Studio routes: operations catalog, validate, preview, apply, pipelines."""

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_cleaning_service, get_settings
from app.core.config import Settings
from app.engines.cleaning.catalog import OPERATION_SPECS
from app.engines.cleaning.schemas import (
    OperationSpec,
    PipelineRequest,
    PipelineValidationResponse,
    PreviewResponse,
)
from app.schemas.cleaning import ApplyResponse, PipelineOut, to_pipeline_out
from app.schemas.dataset import to_detail
from app.services.cleaning_service import CleaningService

router = APIRouter(tags=["cleaning"])


@router.get(
    "/cleaning/operations",
    response_model=list[OperationSpec],
    summary="Cleaning operations catalog",
    description=(
        "Metadata for every available transformation: category, label, description, "
        "column selection mode and configuration fields. Used by the Cleaning Studio UI."
    ),
)
def list_cleaning_operations() -> list[OperationSpec]:
    return OPERATION_SPECS


@router.post(
    "/datasets/{dataset_id}/cleaning/validate",
    response_model=PipelineValidationResponse,
    summary="Validate a cleaning pipeline",
    description=(
        "Validates every operation in order against the dataset schema and data "
        "produced by previous operations. Returns per-operation errors, warnings and "
        "impact estimates. Nothing is modified or stored."
    ),
)
def validate_cleaning_pipeline(
    dataset_id: str,
    payload: PipelineRequest,
    service: CleaningService = Depends(get_cleaning_service),
) -> PipelineValidationResponse:
    return service.validate(dataset_id, payload.operations)


@router.post(
    "/datasets/{dataset_id}/cleaning/preview",
    response_model=PreviewResponse,
    summary="Preview a cleaning pipeline",
    description=(
        "Executes the real transformations against the stored dataset in memory. "
        "Returns exact aggregate before/after statistics over the full dataset, "
        "per-operation results, dtype/column changes and limited row previews. "
        "The source dataset is never modified and nothing is persisted."
    ),
)
def preview_cleaning_pipeline(
    dataset_id: str,
    payload: PipelineRequest,
    preview_limit: int | None = Query(
        None, ge=1, description="Maximum rows returned in each table preview."
    ),
    service: CleaningService = Depends(get_cleaning_service),
    settings: Settings = Depends(get_settings),
) -> PreviewResponse:
    limit = (
        preview_limit
        if preview_limit is not None
        else settings.cleaning_preview_default_limit
    )
    return service.preview(dataset_id, payload.operations, preview_limit=limit)


@router.post(
    "/datasets/{dataset_id}/cleaning/apply",
    response_model=ApplyResponse,
    status_code=201,
    summary="Apply a cleaning pipeline",
    description=(
        "Validates and executes the pipeline, writes the cleaned CSV atomically and "
        "registers a new dataset that keeps a parent/source link to the original "
        "dataset and the pipeline definition. The source dataset is never modified."
    ),
)
def apply_cleaning_pipeline(
    dataset_id: str,
    payload: PipelineRequest,
    service: CleaningService = Depends(get_cleaning_service),
) -> ApplyResponse:
    pipeline, dataset = service.apply(dataset_id, payload.operations)
    return ApplyResponse(pipeline=to_pipeline_out(pipeline), dataset=to_detail(dataset))


@router.get(
    "/datasets/{dataset_id}/cleaning/pipelines",
    response_model=list[PipelineOut],
    summary="List stored cleaning pipelines",
    description="Executed pipelines whose source dataset is {dataset_id}, newest first.",
)
def list_cleaning_pipelines(
    dataset_id: str,
    service: CleaningService = Depends(get_cleaning_service),
) -> list[PipelineOut]:
    return [to_pipeline_out(record) for record in service.list_pipelines(dataset_id)]


@router.get(
    "/cleaning/pipelines/{pipeline_id}",
    response_model=PipelineOut,
    summary="Get a cleaning pipeline",
    description="Ordered operation definitions, timestamps, status and result dataset.",
)
def get_cleaning_pipeline(
    pipeline_id: str,
    service: CleaningService = Depends(get_cleaning_service),
) -> PipelineOut:
    return to_pipeline_out(service.get_pipeline(pipeline_id))
