"""SQLite-backed persistence for dataset metadata and cleaning pipelines.

Only metadata is stored here; dataset files live under ``storage/datasets``.
Existing databases are migrated in place when provenance columns are absent.
"""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from app.core.context import current_owner_id, owner_scope
from app.models.dataset import ColumnInfo, DatasetRecord
from app.models.pipeline import CleaningPipelineRecord

_SCHEMA = """
CREATE TABLE IF NOT EXISTS datasets (
    id                TEXT PRIMARY KEY,
    original_filename TEXT NOT NULL,
    stored_filename   TEXT NOT NULL,
    file_size_bytes   INTEGER NOT NULL,
    row_count         INTEGER NOT NULL,
    columns_json      TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    source_dataset_id  TEXT,
    source_pipeline_id TEXT,
    owner_id           TEXT
);

CREATE TABLE IF NOT EXISTS cleaning_pipelines (
    id                TEXT PRIMARY KEY,
    source_dataset_id TEXT NOT NULL,
    operations_json   TEXT NOT NULL,
    status            TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    executed_at       TEXT,
    result_dataset_id TEXT,
    error             TEXT
);

CREATE INDEX IF NOT EXISTS idx_pipelines_source
    ON cleaning_pipelines (source_dataset_id, created_at DESC);
"""

_DATASET_INSERT = (
    "INSERT INTO datasets (id, original_filename, stored_filename, file_size_bytes, "
    "row_count, columns_json, created_at, source_dataset_id, source_pipeline_id, owner_id) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


class DatasetRepository:
    def __init__(self, db_path: Path) -> None:
        self._db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            # executescript issues an implicit COMMIT first; fine during init.
            conn.executescript(_SCHEMA)
            self._migrate(conn)

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(datasets)")}
        if "source_dataset_id" not in existing:
            conn.execute("ALTER TABLE datasets ADD COLUMN source_dataset_id TEXT")
        if "source_pipeline_id" not in existing:
            conn.execute("ALTER TABLE datasets ADD COLUMN source_pipeline_id TEXT")
        if "owner_id" not in existing:
            conn.execute("ALTER TABLE datasets ADD COLUMN owner_id TEXT")

    # ----------------------------------------------------------------- datasets
    @staticmethod
    def _insert_dataset(conn: sqlite3.Connection, record: DatasetRecord) -> None:
        if record.created_at is None:
            record.created_at = datetime.now(UTC)
        columns_json = json.dumps([c.to_dict() for c in record.columns])
        if record.owner_id is None:
            record.owner_id = current_owner_id()
        conn.execute(
            _DATASET_INSERT,
            (
                record.id,
                record.original_filename,
                record.stored_filename,
                record.file_size_bytes,
                record.row_count,
                columns_json,
                record.created_at.isoformat(),
                record.source_dataset_id,
                record.source_pipeline_id,
                record.owner_id,
            ),
        )

    def create(self, record: DatasetRecord) -> DatasetRecord:
        if record.created_at is None:
            record.created_at = datetime.now(UTC)
        with self._connect() as conn:
            self._insert_dataset(conn, record)
        return record

    def create_generated(
        self, record: DatasetRecord, pipeline: CleaningPipelineRecord
    ) -> tuple[DatasetRecord, CleaningPipelineRecord]:
        """Insert the generated dataset and its succeeded pipeline atomically."""
        now = datetime.now(UTC)
        if record.created_at is None:
            record.created_at = now
        if pipeline.created_at is None:
            pipeline.created_at = now
        if pipeline.executed_at is None:
            pipeline.executed_at = now
        pipeline.result_dataset_id = record.id
        pipeline.status = "succeeded"
        pipeline.error = None
        with self._connect() as conn:
            self._insert_dataset(conn, record)
            self._insert_pipeline(conn, pipeline)
        return record, pipeline

    def list_all(self) -> list[DatasetRecord]:
        scope_sql, scope_params = owner_scope()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM datasets WHERE 1 = 1"
                + scope_sql
                + " ORDER BY created_at DESC, id DESC",
                scope_params,
            ).fetchall()
        return [self._to_record(row) for row in rows]

    def get(self, dataset_id: str) -> DatasetRecord | None:
        scope_sql, scope_params = owner_scope()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM datasets WHERE id = ?" + scope_sql,
                [dataset_id, *scope_params],
            ).fetchone()
        return self._to_record(row) if row else None

    @staticmethod
    def _to_record(row: sqlite3.Row) -> DatasetRecord:
        columns = [
            ColumnInfo(name=item["name"], dtype=item["dtype"])
            for item in json.loads(row["columns_json"])
        ]
        keys = row.keys()
        return DatasetRecord(
            id=row["id"],
            original_filename=row["original_filename"],
            stored_filename=row["stored_filename"],
            file_size_bytes=row["file_size_bytes"],
            row_count=row["row_count"],
            columns=columns,
            created_at=datetime.fromisoformat(row["created_at"]),
            source_dataset_id=row["source_dataset_id"] if "source_dataset_id" in keys else None,
            source_pipeline_id=row["source_pipeline_id"] if "source_pipeline_id" in keys else None,
            owner_id=row["owner_id"] if "owner_id" in keys else None,
        )

    # ---------------------------------------------------------------- pipelines
    @staticmethod
    def _insert_pipeline(conn: sqlite3.Connection, pipeline: CleaningPipelineRecord) -> None:
        if pipeline.created_at is None:
            pipeline.created_at = datetime.now(UTC)
        conn.execute(
            "INSERT INTO cleaning_pipelines (id, source_dataset_id, operations_json, status, "
            "created_at, executed_at, result_dataset_id, error) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                pipeline.id,
                pipeline.source_dataset_id,
                json.dumps(pipeline.operations),
                pipeline.status,
                pipeline.created_at.isoformat(),
                pipeline.executed_at.isoformat() if pipeline.executed_at else None,
                pipeline.result_dataset_id,
                pipeline.error,
            ),
        )

    def create_pipeline(self, pipeline: CleaningPipelineRecord) -> CleaningPipelineRecord:
        if pipeline.created_at is None:
            pipeline.created_at = datetime.now(UTC)
        with self._connect() as conn:
            self._insert_pipeline(conn, pipeline)
        return pipeline

    def get_pipeline(self, pipeline_id: str) -> CleaningPipelineRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cleaning_pipelines WHERE id = ?", (pipeline_id,)
            ).fetchone()
        return self._to_pipeline(row) if row else None

    def list_pipelines(self, source_dataset_id: str) -> list[CleaningPipelineRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cleaning_pipelines WHERE source_dataset_id = ? "
                "ORDER BY created_at DESC, id DESC",
                (source_dataset_id,),
            ).fetchall()
        return [self._to_pipeline(row) for row in rows]

    @staticmethod
    def _to_pipeline(row: sqlite3.Row) -> CleaningPipelineRecord:
        return CleaningPipelineRecord(
            id=row["id"],
            source_dataset_id=row["source_dataset_id"],
            operations=json.loads(row["operations_json"]),
            status=row["status"],
            created_at=datetime.fromisoformat(row["created_at"]),
            executed_at=datetime.fromisoformat(row["executed_at"]) if row["executed_at"] else None,
            result_dataset_id=row["result_dataset_id"],
            error=row["error"],
        )
