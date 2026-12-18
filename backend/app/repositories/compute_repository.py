"""SQLite persistence for compute settings and benchmark history.

Like the other repositories this one owns a tiny schema created on startup;
the settings table holds a single row (id = 1) so the runtime compute
preference survives restarts without touching environment files.
"""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from app.models.compute import BenchmarkRecord, ComputeSettingsRecord

_SCHEMA = """
CREATE TABLE IF NOT EXISTS compute_settings (
    id               INTEGER PRIMARY KEY CHECK (id = 1),
    compute_backend  TEXT NOT NULL,
    fallback_to_cpu  INTEGER NOT NULL,
    updated_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS compute_benchmarks (
    id            TEXT PRIMARY KEY,
    suite         TEXT NOT NULL,
    label         TEXT NOT NULL,
    status        TEXT NOT NULL,
    config_json   TEXT NOT NULL,
    result_json   TEXT,
    hardware_json TEXT NOT NULL,
    error         TEXT,
    duration_ms   REAL,
    created_at    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_compute_benchmarks_created
    ON compute_benchmarks (created_at DESC);
"""


def _iso(value: datetime | None) -> str | None:
    return value.astimezone(UTC).isoformat() if value else None


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


class ComputeRepository:
    def __init__(self, db_path: Path) -> None:
        self._db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    # ------------------------------------------------------------------ settings
    def get_settings(self) -> ComputeSettingsRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT compute_backend, fallback_to_cpu, updated_at "
                "FROM compute_settings WHERE id = 1"
            ).fetchone()
        if row is None:
            return None
        return ComputeSettingsRecord(
            compute_backend=row["compute_backend"],
            fallback_to_cpu=bool(row["fallback_to_cpu"]),
            updated_at=_parse_iso(row["updated_at"]),
        )

    def save_settings(self, record: ComputeSettingsRecord) -> ComputeSettingsRecord:
        updated_at = datetime.now(UTC)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO compute_settings (id, compute_backend, fallback_to_cpu, updated_at) "
                "VALUES (1, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "compute_backend = excluded.compute_backend, "
                "fallback_to_cpu = excluded.fallback_to_cpu, "
                "updated_at = excluded.updated_at",
                (record.compute_backend, int(record.fallback_to_cpu), _iso(updated_at)),
            )
        record.updated_at = updated_at
        return record

    # ---------------------------------------------------------------- benchmarks
    def save_benchmark(self, record: BenchmarkRecord) -> BenchmarkRecord:
        if record.created_at is None:
            record.created_at = datetime.now(UTC)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO compute_benchmarks (id, suite, label, status, config_json, "
                "result_json, hardware_json, error, duration_ms, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record.id,
                    record.suite,
                    record.label,
                    record.status,
                    json.dumps(record.config),
                    json.dumps(record.result) if record.result is not None else None,
                    json.dumps(record.hardware),
                    record.error,
                    record.duration_ms,
                    _iso(record.created_at),
                ),
            )
        return record

    def list_benchmarks(self, limit: int = 50) -> list[BenchmarkRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM compute_benchmarks ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def get_benchmark(self, benchmark_id: str) -> BenchmarkRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM compute_benchmarks WHERE id = ?", (benchmark_id,)
            ).fetchone()
        return self._row_to_record(row) if row is not None else None

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> BenchmarkRecord:
        return BenchmarkRecord(
            id=row["id"],
            suite=row["suite"],
            label=row["label"],
            status=row["status"],
            config=json.loads(row["config_json"]),
            hardware=json.loads(row["hardware_json"]),
            result=json.loads(row["result_json"]) if row["result_json"] else None,
            error=row["error"],
            duration_ms=row["duration_ms"],
            created_at=_parse_iso(row["created_at"]),
        )
