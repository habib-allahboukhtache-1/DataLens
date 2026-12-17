"""Dataset routes: upload, list, detail, paginated preview."""

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse

from app.api.deps import get_dataset_service, get_settings
from app.core.config import Settings
from app.schemas.dataset import (
    ColumnOut,
    DatasetDetailOut,
    DatasetListItemOut,
    DatasetPreviewOut,
    to_detail,
    to_list_item,
)
from app.services.dataset_service import DatasetService

router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.get("", response_model=list[DatasetListItemOut])
def list_datasets(
    service: DatasetService = Depends(get_dataset_service),
) -> list[DatasetListItemOut]:
    return [to_list_item(record) for record in service.list_datasets()]


@router.post("/upload", response_model=DatasetDetailOut, status_code=201)
async def upload_dataset(
    file: UploadFile = File(...),
    service: DatasetService = Depends(get_dataset_service),
) -> DatasetDetailOut:
    record = await service.upload_csv(file)
    return to_detail(record)


@router.get("/{dataset_id}", response_model=DatasetDetailOut)
def get_dataset(
    dataset_id: str,
    service: DatasetService = Depends(get_dataset_service),
) -> DatasetDetailOut:
    return to_detail(service.get_dataset(dataset_id))


@router.get("/{dataset_id}/preview", response_model=DatasetPreviewOut)
def preview_dataset(
    dataset_id: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1),
    service: DatasetService = Depends(get_dataset_service),
    settings: Settings = Depends(get_settings),
) -> DatasetPreviewOut:
    effective_limit = min(limit, settings.max_preview_limit)
    result = service.preview(dataset_id, offset=offset, limit=effective_limit)
    return DatasetPreviewOut(
        dataset_id=result["dataset_id"],
        columns=[ColumnOut(name=c.name, dtype=c.dtype) for c in result["columns"]],
        rows=result["rows"],
        total_rows=result["total_rows"],
        offset=result["offset"],
        limit=result["limit"],
    )


@router.get(
    "/{dataset_id}/download",
    response_class=FileResponse,
    summary="Download the stored dataset as CSV",
    description=(
        "Streams the stored CSV file (original uploads or generated cleaned "
        "datasets) as an attachment. The file is never modified."
    ),
)
def download_dataset(
    dataset_id: str,
    service: DatasetService = Depends(get_dataset_service),
) -> FileResponse:
    record, path = service.download(dataset_id)
    return FileResponse(
        path,
        media_type="text/csv",
        filename=record.original_filename,
    )
