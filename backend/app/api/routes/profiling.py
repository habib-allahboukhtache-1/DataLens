"""Profiling routes: dataset profile, quality, column distributions, correlations."""

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_profiling_service
from app.engines.profiling.schemas import (
    CorrelationResponse,
    DistributionResponse,
    ProfileResponse,
    QualityReport,
)
from app.services.profiling_service import ProfilingService

router = APIRouter(prefix="/datasets", tags=["profiling"])


@router.get(
    "/{dataset_id}/profile",
    response_model=ProfileResponse,
    summary="Profile a dataset",
    description=(
        "Dataset overview plus per-column statistics (numeric, categorical, boolean, "
        "date/time and unsupported types) computed from the stored CSV."
    ),
)
def dataset_profile(
    dataset_id: str, service: ProfilingService = Depends(get_profiling_service)
) -> ProfileResponse:
    return service.profile(dataset_id)


@router.get(
    "/{dataset_id}/quality",
    response_model=QualityReport,
    summary="Data-quality report",
    description=(
        "Missing values, duplicate rows, constant columns, high-cardinality columns "
        "and IQR outlier candidates. Each indicator documents its methodology."
    ),
)
def dataset_quality(
    dataset_id: str, service: ProfilingService = Depends(get_profiling_service)
) -> QualityReport:
    return service.quality(dataset_id)


@router.get(
    "/{dataset_id}/columns/{column_name}/distribution",
    response_model=DistributionResponse,
    summary="Column distribution",
    description=(
        "Histogram (numeric), frequency table (categorical/boolean) or monthly counts "
        "(date/time) for one column, suitable for chart rendering."
    ),
)
def column_distribution(
    dataset_id: str,
    column_name: str,
    bins: int = Query(20, ge=2, le=100, description="Histogram bins for numeric columns."),
    top_n: int = Query(15, ge=1, le=50, description="Max categories returned."),
    service: ProfilingService = Depends(get_profiling_service),
) -> DistributionResponse:
    return service.distribution(dataset_id, column_name, bins=bins, top_n=top_n)


@router.get(
    "/{dataset_id}/correlations",
    response_model=CorrelationResponse,
    summary="Numeric correlations",
    description=(
        "Pearson and Spearman correlation matrices over numeric columns, computed "
        "pairwise on complete observations. Correlation does not imply causation."
    ),
)
def dataset_correlations(
    dataset_id: str, service: ProfilingService = Depends(get_profiling_service)
) -> CorrelationResponse:
    return service.correlations(dataset_id)
