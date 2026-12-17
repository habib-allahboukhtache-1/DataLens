"""SQLite-backed persistence for dataset metadata (stdlib sqlite3)."""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from app.models.dataset import ColumnInfo, DatasetRecord

_SCHEMA = """
CREATE TABLE IF NOT EXISTS datasets (
    id                TEXT PRIMARY KEY,
    original_filename TEXT NOT NULL,
    stored_filename   TEXT NOT NULL,
    file_size_bytes   INTEGER NOT NULL,
    row_count         INTEGER NOT NULL,
    columns_json      TEXT NOT NULL,
    created_at        TEXT NOT NULL
);
"""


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
            conn.execute(_SCHEMA)

    def create(self, record: DatasetRecord) -> DatasetRecord:
        if record.created_at is None:
            record.created_at = datetime.now(UTC)
        columns_json = json.dumps([c.to_dict() for c in record.columns])
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO datasets (id, original_filename, stored_filename, "
                "file_size_bytes, row_count, columns_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    record.id,
                    record.original_filename,
                    record.stored_filename,
                    record.file_size_bytes,
                    record.row_count,
                    columns_json,
                    record.created_at.isoformat(),
                ),
            )
        return record

    def list_all(self) -> list[DatasetRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM datasets ORDER BY created_at DESC, id DESC"
            ).fetchall()
        return [self._to_record(row) for row in rows]

    def get(self, dataset_id: str) -> DatasetRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM datasets WHERE id = ?", (dataset_id,)
            ).fetchone()
        return self._to_record(row) if row else None

    @staticmethod
    def _to_record(row: sqlite3.Row) -> DatasetRecord:
        columns = [
            ColumnInfo(name=item["name"], dtype=item["dtype"])
            for item in json.loads(row["columns_json"])
        ]
        return DatasetRecord(
            id=row["id"],
            original_filename=row["original_filename"],
            stored_filename=row["stored_filename"],
            file_size_bytes=row["file_size_bytes"],
            row_count=row["row_count"],
            columns=columns,
            created_at=datetime.fromisoformat(row["created_at"]),
        )
