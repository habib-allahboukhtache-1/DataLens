"""Dataset orchestration: validation, storage, metadata, preview."""

import logging
import uuid
from pathlib import Path

from app.core.config import Settings
from app.core.errors import ApiError
from app.engines.preview import PreviewEngine
from app.models.dataset import ColumnInfo, DatasetRecord
from app.repositories.dataset_repository import DatasetRepository
from app.services.storage import DatasetStorage, sanitize_display_filename

logger = logging.getLogger("dataworkbench.datasets")

_CHUNK_SIZE = 1024 * 1024  # 1 MiB


class DatasetService:
    def __init__(
        self,
        settings: Settings,
        repository: DatasetRepository,
        storage: DatasetStorage,
        engine: PreviewEngine,
    ) -> None:
        self._settings = settings
        self._repo = repository
        self._storage = storage
        self._engine = engine

    # ------------------------------------------------------------------ upload
    async def upload_csv(self, upload) -> DatasetRecord:
        original_name = sanitize_display_filename(getattr(upload, "filename", "") or "")
        suffix = Path(original_name).suffix.lower()
        if suffix not in self._settings.allowed_extensions:
            raise ApiError(
                415,
                "unsupported_format",
                "Only CSV files are supported. Please upload a .csv file.",
            )

        dataset_id = str(uuid.uuid4())
        stored_filename = f"{dataset_id}.csv"
        stored_path = self._storage.path_for(stored_filename)

        try:
            size = await self._write_upload(upload, stored_path)
        except ApiError:
            self._storage.delete(stored_filename)
            raise

        if size == 0:
            self._storage.delete(stored_filename)
            raise ApiError(422, "empty_file", "The uploaded file is empty.")

        try:
            inspection = self._engine.inspect(stored_path)
        except Exception as exc:  # polars parse errors etc.
            self._storage.delete(stored_filename)
            logger.info("Rejected unparsable CSV %s: %s", original_name, exc)
            raise ApiError(
                422, "invalid_csv", "The file could not be parsed as a CSV dataset."
            ) from exc

        if not inspection.columns:
            self._storage.delete(stored_filename)
            raise ApiError(422, "invalid_csv", "The CSV file contains no columns.")

        record = DatasetRecord(
            id=dataset_id,
            original_filename=original_name,
            stored_filename=stored_filename,
            file_size_bytes=size,
            row_count=inspection.row_count,
            columns=[ColumnInfo(name=c.name, dtype=c.dtype) for c in inspection.columns],
        )
        self._repo.create(record)
        logger.info(
            "Dataset uploaded id=%s file=%s rows=%s cols=%s bytes=%s",
            record.id,
            record.original_filename,
            record.row_count,
            record.column_count,
            record.file_size_bytes,
        )
        return record

    async def _write_upload(self, upload, stored_path: Path) -> int:
        """Stream an UploadFile to disk, enforcing the size cap as we go."""
        written = 0
        with stored_path.open("wb") as fh:
            while True:
                chunk = await upload.read(_CHUNK_SIZE)
                if not chunk:
                    break
                written += len(chunk)
                if written > self._settings.max_upload_bytes:
                    raise ApiError(
                        413,
                        "file_too_large",
                        "File exceeds the maximum allowed size of "
                        f"{self._settings.max_upload_bytes // (1024 * 1024)} MiB.",
                    )
                fh.write(chunk)
        return written

    # ------------------------------------------------------------------- reads
    def list_datasets(self) -> list[DatasetRecord]:
        return self._repo.list_all()

    def get_dataset(self, dataset_id: str) -> DatasetRecord:
        record = self._repo.get(dataset_id)
        if record is None:
            raise ApiError(404, "dataset_not_found", "Dataset not found.")
        return record

    def download(self, dataset_id: str) -> tuple[DatasetRecord, Path]:
        record = self.get_dataset(dataset_id)
        try:
            path = self._storage.path_for(record.stored_filename)
        except ValueError as exc:
            raise ApiError(404, "dataset_file_missing", "Dataset file is missing.") from exc
        if not path.is_file():
            raise ApiError(404, "dataset_file_missing", "Dataset file is missing.")
        return record, path

    def preview(self, dataset_id: str, offset: int, limit: int) -> dict:
        record = self.get_dataset(dataset_id)
        path = self._storage.path_for(record.stored_filename)
        if not path.is_file():
            raise ApiError(404, "dataset_file_missing", "Dataset file is missing.")
        try:
            rows = self._engine.preview(path, offset=offset, limit=limit)
        except Exception as exc:
            logger.exception("Preview failed for %s", dataset_id)
            raise ApiError(500, "preview_failed", "Could not read dataset preview.") from exc
        return {
            "dataset_id": record.id,
            "columns": record.columns,
            "rows": rows,
            "total_rows": record.row_count,
            "offset": offset,
            "limit": limit,
        }
