"""Pydantic request/response schemas for the API."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.dataset import DatasetRecord


class HealthCheckOut(BaseModel):
    """One health component; ``required=False`` never degrades the app status."""

    status: str
    detail: str | None = None
    required: bool = True


class HealthOut(BaseModel):
    status: str
    version: str
    timestamp: datetime
    checks: dict[str, HealthCheckOut] = Field(default_factory=dict)


class ColumnOut(BaseModel):
    name: str
    dtype: str


class DatasetListItemOut(BaseModel):
    id: str
    original_filename: str
    file_size_bytes: int
    row_count: int
    column_count: int
    created_at: datetime | None
    source_dataset_id: str | None = None
    source_pipeline_id: str | None = None


class DatasetDetailOut(DatasetListItemOut):
    columns: list[ColumnOut]


class DatasetPreviewOut(BaseModel):
    dataset_id: str
    columns: list[ColumnOut]
    rows: list[dict[str, Any]] = Field(default_factory=list)
    total_rows: int
    offset: int
    limit: int


def to_list_item(record: DatasetRecord) -> DatasetListItemOut:
    return DatasetListItemOut(
        id=record.id,
        original_filename=record.original_filename,
        file_size_bytes=record.file_size_bytes,
        row_count=record.row_count,
        column_count=record.column_count,
        created_at=record.created_at,
        source_dataset_id=record.source_dataset_id,
        source_pipeline_id=record.source_pipeline_id,
    )


def to_detail(record: DatasetRecord) -> DatasetDetailOut:
    return DatasetDetailOut(
        **to_list_item(record).model_dump(),
        columns=[ColumnOut(name=c.name, dtype=c.dtype) for c in record.columns],
    )
