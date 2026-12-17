"""API schemas for persisted cleaning pipelines and apply responses."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.pipeline import CleaningPipelineRecord
from app.schemas.dataset import DatasetDetailOut


class PipelineOut(BaseModel):
    id: str
    source_dataset_id: str
    operations: list[dict[str, Any]] = Field(
        description="Ordered operation definitions that were executed."
    )
    status: Literal["succeeded", "failed"]
    created_at: datetime | None
    executed_at: datetime | None
    result_dataset_id: str | None
    error: str | None


class ApplyResponse(BaseModel):
    pipeline: PipelineOut
    dataset: DatasetDetailOut


def to_pipeline_out(record: CleaningPipelineRecord) -> PipelineOut:
    return PipelineOut(
        id=record.id,
        source_dataset_id=record.source_dataset_id,
        operations=record.operations,
        status=record.status,  # type: ignore[arg-type]
        created_at=record.created_at,
        executed_at=record.executed_at,
        result_dataset_id=record.result_dataset_id,
        error=record.error,
    )
