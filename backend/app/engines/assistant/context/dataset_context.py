"""Compact dataset context derived from stored metadata.

Only cheap metadata is included eagerly (identity, shape, schema, lineage).
Statistical summaries are deliberately left to the profiling tools so a chat
message never triggers a full profile computation.
"""

from typing import Any

from app.services.dataset_service import DatasetService


class DatasetContextBuilder:
    def __init__(self, dataset_service: DatasetService) -> None:
        self._datasets = dataset_service

    def summary(self, dataset_id: str) -> dict[str, Any]:
        record = self._datasets.get_dataset(dataset_id)
        return {
            "id": record.id,
            "name": record.original_filename,
            "rows": record.row_count,
            "columns": record.column_count,
            "file_size_bytes": record.file_size_bytes,
            "created_at": record.created_at.isoformat() if record.created_at else None,
            "source_dataset_id": record.source_dataset_id,
            "source_pipeline_id": record.source_pipeline_id,
            "derived": record.source_dataset_id is not None,
            "schema": [
                {"name": column.name, "dtype": column.dtype} for column in record.columns
            ],
        }
