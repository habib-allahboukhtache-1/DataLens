"""Cleaning orchestration: validation, preview, atomic apply, pipeline storage.

Invariants
----------
* The source dataset file is only ever read, never modified.
* Preview executes the real pipeline in memory against the stored CSV; aggregate
  impact statistics are computed over the full transformed frame and row
  previews are limited slices. Nothing is persisted by validate/preview.
* Apply writes the generated CSV to a temp file in the dataset directory,
  fsyncs and atomically renames it, then registers the dataset and pipeline in
  one SQLite transaction. On any failure the output file is removed and only a
  failed pipeline record (no dataset) is kept.
"""

import logging
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

import polars as pl

from app.core.config import Settings
from app.core.errors import ApiError
from app.engines.cleaning.engine import PolarsCleaningEngine
from app.engines.cleaning.preview import build_changes, serialize_rows, summarize_frame
from app.engines.cleaning.schemas import (
    CleaningOperation,
    ColumnSnapshot,
    PipelineValidationResponse,
    PreviewResponse,
)
from app.engines.csv import scan_dataset_csv
from app.engines.preview import PreviewEngine
from app.models.dataset import ColumnInfo, DatasetRecord
from app.models.pipeline import CleaningPipelineRecord
from app.repositories.dataset_repository import DatasetRepository
from app.services.dataset_cache import DatasetFrameCache
from app.services.storage import DatasetStorage, sanitize_display_filename

logger = logging.getLogger("datalens.cleaning")


class CleaningService:
    def __init__(
        self,
        settings: Settings,
        repository: DatasetRepository,
        storage: DatasetStorage,
        engine: PolarsCleaningEngine,
        preview_engine: PreviewEngine,
        frame_cache: DatasetFrameCache | None = None,
    ) -> None:
        self._settings = settings
        self._repo = repository
        self._storage = storage
        self._engine = engine
        self._preview_engine = preview_engine
        self._frame_cache = frame_cache

    # --------------------------------------------------------------- internals
    def _load_frame(self, dataset_id: str) -> tuple[DatasetRecord, Path, pl.DataFrame]:
        record = self._repo.get(dataset_id)
        if record is None:
            raise ApiError(404, "dataset_not_found", "Dataset not found.")
        try:
            path = self._storage.path_for(record.stored_filename)
        except ValueError as exc:
            raise ApiError(404, "dataset_file_missing", "Dataset file is missing.") from exc
        if not path.is_file():
            raise ApiError(404, "dataset_file_missing", "Dataset file is missing.")
        try:
            df = (
                self._frame_cache.read(path)
                if self._frame_cache is not None
                else scan_dataset_csv(path).collect()
            )
        except Exception as exc:
            logger.exception("Cleaning could not read dataset %s", dataset_id)
            raise ApiError(
                422,
                "dataset_unreadable",
                "The stored dataset could not be read for cleaning.",
            ) from exc
        return record, path, df

    def _record_failed_pipeline(
        self,
        pipeline_id: str,
        source_dataset_id: str,
        operations: list[dict],
        created_at: datetime,
        error: str,
    ) -> None:
        try:
            self._repo.create_pipeline(
                CleaningPipelineRecord(
                    id=pipeline_id,
                    source_dataset_id=source_dataset_id,
                    operations=operations,
                    status="failed",
                    created_at=created_at,
                    executed_at=datetime.now(UTC),
                    result_dataset_id=None,
                    error=error[:2000],
                )
            )
        except Exception:
            logger.exception("Could not persist failed pipeline %s", pipeline_id)

    @staticmethod
    def _cleaned_filename(source_name: str) -> str:
        stem = Path(source_name).stem or "dataset"
        return sanitize_display_filename(f"{stem}_cleaned.csv")

    @staticmethod
    def _write_csv_atomic(df: pl.DataFrame, tmp_path: Path, final_path: Path) -> None:
        try:
            with tmp_path.open("wb") as handle:
                df.write_csv(handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, final_path)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    # ---------------------------------------------------------------- public
    def validate(
        self, dataset_id: str, operations: list[CleaningOperation]
    ) -> PipelineValidationResponse:
        _record, _path, df = self._load_frame(dataset_id)
        outcome = self._engine.run(df, operations)
        source_columns = [
            ColumnSnapshot(name=name, dtype=str(dtype)) for name, dtype in df.schema.items()
        ]
        result_columns: list[ColumnSnapshot] | None = None
        if outcome.valid and outcome.result_df is not None:
            result_columns = [
                ColumnSnapshot(name=name, dtype=str(dtype))
                for name, dtype in outcome.result_df.schema.items()
            ]
        logger.info(
            "Cleaning validation dataset=%s ops=%s valid=%s",
            dataset_id,
            len(operations),
            outcome.valid,
        )
        return PipelineValidationResponse(
            dataset_id=dataset_id,
            valid=outcome.valid,
            operations=outcome.validations,
            errors=outcome.errors,
            warnings=outcome.warnings,
            source_columns=source_columns,
            result_columns=result_columns,
            checked_at=datetime.now(UTC),
        )

    def preview(
        self, dataset_id: str, operations: list[CleaningOperation], preview_limit: int
    ) -> PreviewResponse:
        _record, _path, df = self._load_frame(dataset_id)
        effective_limit = max(
            1, min(preview_limit, self._settings.cleaning_preview_max_limit)
        )
        outcome = self._engine.run(df, operations)

        before = summarize_frame(df)
        original_preview = serialize_rows(df, effective_limit)
        after = None
        changes = None
        transformed_preview = None
        if outcome.valid and outcome.result_df is not None:
            result_df = outcome.result_df
            after = summarize_frame(result_df)
            changes = build_changes(df, result_df, before, after, outcome.executions)
            transformed_preview = serialize_rows(result_df, effective_limit)

        notes = [
            ("Aggregate statistics (rows, columns, missing cells, duplicate rows, dtypes) "
            "are computed exactly over the full dataset after executing the pipeline."),
            (f"Table previews show at most the first {effective_limit} row(s); the full "
            "dataset is never sent to the browser."),
            ("Preview results are temporary and are not saved as a dataset. Apply the "
            "pipeline to generate a new dataset."),
        ]
        if not outcome.valid:
            notes.append("The pipeline is invalid, so no transformed output was produced.")

        logger.info(
            "Cleaning preview dataset=%s ops=%s valid=%s limit=%s",
            dataset_id,
            len(operations),
            outcome.valid,
            effective_limit,
        )
        return PreviewResponse(
            dataset_id=dataset_id,
            valid=outcome.valid,
            operations=outcome.validations,
            execution=outcome.executions,
            errors=outcome.errors,
            warnings=outcome.warnings,
            before=before,
            after=after,
            changes=changes,
            original_preview=original_preview,
            transformed_preview=transformed_preview,
            preview_limit=effective_limit,
            notes=notes,
        )

    def apply(
        self, dataset_id: str, operations: list[CleaningOperation]
    ) -> tuple[CleaningPipelineRecord, DatasetRecord]:
        source, _path, df = self._load_frame(dataset_id)
        pipeline_id = str(uuid.uuid4())
        created_at = datetime.now(UTC)
        operations_payload = [op.model_dump() for op in operations]

        outcome = self._engine.run(df, operations)
        if not outcome.valid or outcome.result_df is None:
            message = "; ".join(outcome.errors) or "unknown validation error"
            raise ApiError(
                422, "pipeline_invalid", f"The cleaning pipeline is invalid: {message}"
            )
        result_df = outcome.result_df

        new_dataset_id = str(uuid.uuid4())
        stored_filename = f"{new_dataset_id}.csv"
        tmp_filename = f"{stored_filename}.tmp"
        try:
            final_path = self._storage.path_for(stored_filename)
            tmp_path = self._storage.path_for(tmp_filename)
        except ValueError as exc:  # pragma: no cover - generated names are safe
            raise ApiError(500, "storage_failed", "Could not resolve storage path.") from exc

        try:
            self._write_csv_atomic(result_df, tmp_path, final_path)
        except Exception as exc:
            self._storage.delete(tmp_filename)
            logger.exception("Storage failure writing cleaned dataset for %s", dataset_id)
            error = f"Storage failure: {exc}"
            self._record_failed_pipeline(
                pipeline_id, dataset_id, operations_payload, created_at, error
            )
            raise ApiError(
                500, "storage_failed", "Could not store the cleaned dataset file."
            ) from exc

        try:
            inspection = self._preview_engine.inspect(final_path)
        except Exception as exc:
            self._storage.delete(stored_filename)
            logger.exception("Generated dataset failed inspection for %s", dataset_id)
            error = f"Execution failure: {exc}"
            self._record_failed_pipeline(
                pipeline_id, dataset_id, operations_payload, created_at, error
            )
            raise ApiError(
                500,
                "cleaning_execution_failed",
                "The generated dataset could not be validated and was discarded.",
            ) from exc

        record = DatasetRecord(
            id=new_dataset_id,
            original_filename=self._cleaned_filename(source.original_filename),
            stored_filename=stored_filename,
            file_size_bytes=final_path.stat().st_size,
            row_count=inspection.row_count,
            columns=[ColumnInfo(name=c.name, dtype=c.dtype) for c in inspection.columns],
            created_at=datetime.now(UTC),
            source_dataset_id=source.id,
            source_pipeline_id=pipeline_id,
        )
        pipeline = CleaningPipelineRecord(
            id=pipeline_id,
            source_dataset_id=source.id,
            operations=operations_payload,
            status="succeeded",
            created_at=created_at,
            executed_at=datetime.now(UTC),
            result_dataset_id=new_dataset_id,
        )
        try:
            record, pipeline = self._repo.create_generated(record, pipeline)
        except Exception as exc:
            self._storage.delete(stored_filename)
            logger.exception("Could not register cleaned dataset for %s", dataset_id)
            error = f"Storage failure: {exc}"
            self._record_failed_pipeline(
                pipeline_id, dataset_id, operations_payload, created_at, error
            )
            raise ApiError(
                500, "storage_failed", "Could not register the cleaned dataset."
            ) from exc

        logger.info(
            "Cleaning applied pipeline=%s source=%s result=%s rows=%s cols=%s",
            pipeline.id,
            source.id,
            record.id,
            record.row_count,
            record.column_count,
        )
        return pipeline, record

    def list_pipelines(self, dataset_id: str) -> list[CleaningPipelineRecord]:
        if self._repo.get(dataset_id) is None:
            raise ApiError(404, "dataset_not_found", "Dataset not found.")
        return self._repo.list_pipelines(dataset_id)

    def get_pipeline(self, pipeline_id: str) -> CleaningPipelineRecord:
        record = self._repo.get_pipeline(pipeline_id)
        # Pipelines are owned through their source dataset.
        if record is None or self._repo.get(record.source_dataset_id) is None:
            raise ApiError(404, "pipeline_not_found", "Cleaning pipeline not found.")
        return record
