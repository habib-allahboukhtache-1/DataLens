"""SQLite persistence for ML experiments and per-model results.

Only lightweight metadata and evaluation summaries live in SQLite. Trained
model binaries and full test prediction rows are kept in the artifact store
(``MLArtifactStore``) so the database never grows with prediction arrays.
"""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.context import current_owner_id, owner_scope
from app.models.ml import MLExperimentRecord, MLModelRecord

_SCHEMA = """
CREATE TABLE IF NOT EXISTS ml_experiments (
    id                     TEXT PRIMARY KEY,
    name                   TEXT NOT NULL,
    dataset_id             TEXT NOT NULL,
    task_type              TEXT NOT NULL,
    target_column          TEXT NOT NULL,
    feature_columns_json   TEXT NOT NULL,
    split_config_json      TEXT NOT NULL,
    preprocessing_config_json TEXT NOT NULL,
    algorithms_json        TEXT NOT NULL,
    split_summary_json     TEXT,
    numeric_columns_json   TEXT,
    categorical_columns_json TEXT,
    status                 TEXT NOT NULL,
    error                  TEXT,
    created_at             TEXT NOT NULL,
    started_at             TEXT,
    completed_at           TEXT,
    compute_backend        TEXT NOT NULL DEFAULT 'auto',
    owner_id               TEXT
);

CREATE TABLE IF NOT EXISTS ml_models (
    id                      TEXT PRIMARY KEY,
    experiment_id           TEXT NOT NULL,
    algorithm               TEXT NOT NULL,
    display_name            TEXT NOT NULL,
    status                  TEXT NOT NULL,
    position                INTEGER NOT NULL,
    config_json             TEXT NOT NULL,
    duration_ms             REAL,
    train_rows              INTEGER,
    test_rows               INTEGER,
    metrics_json            TEXT,
    classification_report_json TEXT,
    confusion_matrix_json   TEXT,
    classes_json            TEXT,
    error_distribution_json TEXT,
    error                   TEXT,
    artifact_filename       TEXT,
    created_at              TEXT NOT NULL,
    completed_at            TEXT,
    compute_backend         TEXT
);

CREATE INDEX IF NOT EXISTS idx_ml_experiments_created
    ON ml_experiments (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ml_models_experiment
    ON ml_models (experiment_id, position);
"""

_SETTABLE_EXPERIMENT_FIELDS = {
    "status",
    "error",
    "started_at",
    "completed_at",
    "split_summary_json",
    "compute_backend",
}
_SETTABLE_MODEL_FIELDS = {
    "status",
    "duration_ms",
    "train_rows",
    "test_rows",
    "metrics_json",
    "classification_report_json",
    "confusion_matrix_json",
    "classes_json",
    "error_distribution_json",
    "error",
    "artifact_filename",
    "completed_at",
    "compute_backend",
}


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _parse_dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _dumps(value: Any) -> str:
    return json.dumps(value, allow_nan=False)


def _loads(value: str | None) -> Any:
    return json.loads(value) if value is not None else None


class MLRepository:
    def __init__(self, db_path: Path) -> None:
        self._db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            self._migrate(conn)

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """Add Phase 6 compute columns to databases created earlier."""
        experiment_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(ml_experiments)")
        }
        if "compute_backend" not in experiment_columns:
            conn.execute(
                "ALTER TABLE ml_experiments ADD COLUMN compute_backend TEXT NOT NULL DEFAULT 'auto'"
            )
        model_columns = {row["name"] for row in conn.execute("PRAGMA table_info(ml_models)")}
        if "compute_backend" not in model_columns:
            conn.execute("ALTER TABLE ml_models ADD COLUMN compute_backend TEXT")
        if "owner_id" not in experiment_columns:
            conn.execute("ALTER TABLE ml_experiments ADD COLUMN owner_id TEXT")

    # ------------------------------------------------------------ experiments
    def create_experiment(
        self, experiment: MLExperimentRecord, models: list[MLModelRecord]
    ) -> MLExperimentRecord:
        """Insert an experiment and all of its pending model slots atomically."""
        now = _now()
        if experiment.created_at is None:
            experiment.created_at = now
        if experiment.owner_id is None:
            experiment.owner_id = current_owner_id()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO ml_experiments (id, name, dataset_id, task_type, target_column, "
                "feature_columns_json, split_config_json, preprocessing_config_json, "
                "algorithms_json, split_summary_json, numeric_columns_json, "
                "categorical_columns_json, status, error, created_at, started_at, "
                "completed_at, compute_backend, owner_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    experiment.id,
                    experiment.name,
                    experiment.dataset_id,
                    experiment.task_type,
                    experiment.target_column,
                    _dumps(experiment.feature_columns),
                    _dumps(experiment.split_config),
                    _dumps(experiment.preprocessing_config),
                    _dumps(experiment.algorithms),
                    _dumps(experiment.split_summary)
                    if experiment.split_summary is not None
                    else None,
                    _dumps(experiment.numeric_columns)
                    if experiment.numeric_columns is not None
                    else None,
                    _dumps(experiment.categorical_columns)
                    if experiment.categorical_columns is not None
                    else None,
                    experiment.status,
                    experiment.error,
                    experiment.created_at.isoformat(),
                    _iso(experiment.started_at),
                    _iso(experiment.completed_at),
                    experiment.compute_backend,
                    experiment.owner_id,
                ),
            )
            for position, model in enumerate(models):
                model.position = position
                if model.created_at is None:
                    model.created_at = now
                conn.execute(
                    "INSERT INTO ml_models (id, experiment_id, algorithm, display_name, status, "
                    "position, config_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        model.id,
                        experiment.id,
                        model.algorithm,
                        model.display_name,
                        model.status,
                        model.position,
                        _dumps(model.config),
                        model.created_at.isoformat(),
                    ),
                )
        return experiment

    def list_experiments(self) -> list[MLExperimentRecord]:
        scope_sql, scope_params = owner_scope()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ml_experiments WHERE 1 = 1"
                + scope_sql
                + " ORDER BY created_at DESC, id DESC",
                scope_params,
            ).fetchall()
        return [self._to_experiment(row) for row in rows]

    def get_experiment(self, experiment_id: str) -> MLExperimentRecord | None:
        scope_sql, scope_params = owner_scope()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM ml_experiments WHERE id = ?" + scope_sql,
                [experiment_id, *scope_params],
            ).fetchone()
        return self._to_experiment(row) if row else None

    def update_experiment(self, experiment_id: str, **fields: Any) -> None:
        unknown = set(fields) - _SETTABLE_EXPERIMENT_FIELDS
        if unknown:
            raise ValueError(f"Unsupported experiment fields: {sorted(unknown)}")
        if not fields:
            return
        assignments: list[str] = []
        values: list[Any] = []
        for key, value in fields.items():
            if isinstance(value, datetime):
                value = value.isoformat()
            assignments.append(f"{key} = ?")
            values.append(value)
        values.append(experiment_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE ml_experiments SET {', '.join(assignments)} WHERE id = ?",
                values,
            )

    def try_queue_experiment(self, experiment_id: str) -> bool:
        """Atomically move a created/failed experiment to ``queued``.

        Returns ``False`` when the experiment is not in a runnable state (for
        example it is already queued or running), preventing double execution.
        """
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE ml_experiments SET status = 'queued', error = NULL, "
                "started_at = NULL, completed_at = NULL "
                "WHERE id = ? AND status IN ('created', 'failed')",
                (experiment_id,),
            )
            return cursor.rowcount > 0

    @staticmethod
    def _to_experiment(row: sqlite3.Row) -> MLExperimentRecord:
        return MLExperimentRecord(
            id=row["id"],
            name=row["name"],
            dataset_id=row["dataset_id"],
            task_type=row["task_type"],
            target_column=row["target_column"],
            feature_columns=json.loads(row["feature_columns_json"]),
            split_config=json.loads(row["split_config_json"]),
            preprocessing_config=json.loads(row["preprocessing_config_json"]),
            algorithms=json.loads(row["algorithms_json"]),
            split_summary=_loads(row["split_summary_json"]),
            numeric_columns=_loads(row["numeric_columns_json"]),
            categorical_columns=_loads(row["categorical_columns_json"]),
            status=row["status"],
            error=row["error"],
            created_at=_parse_dt(row["created_at"]),
            started_at=_parse_dt(row["started_at"]),
            completed_at=_parse_dt(row["completed_at"]),
            compute_backend=row["compute_backend"] or "auto",
            owner_id=row["owner_id"],
        )

    # ----------------------------------------------------------------- models
    def list_models(self, experiment_id: str) -> list[MLModelRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ml_models WHERE experiment_id = ? ORDER BY position ASC, id ASC",
                (experiment_id,),
            ).fetchall()
        return [self._to_model(row) for row in rows]

    def get_model(self, experiment_id: str, model_id: str) -> MLModelRecord | None:
        """Fetch a model only when it belongs to ``experiment_id``."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM ml_models WHERE id = ? AND experiment_id = ?",
                (model_id, experiment_id),
            ).fetchone()
        return self._to_model(row) if row else None

    def update_model(self, model_id: str, **fields: Any) -> None:
        unknown = set(fields) - _SETTABLE_MODEL_FIELDS
        if unknown:
            raise ValueError(f"Unsupported model fields: {sorted(unknown)}")
        if not fields:
            return
        assignments: list[str] = []
        values: list[Any] = []
        for key, value in fields.items():
            if isinstance(value, datetime):
                value = value.isoformat()
            assignments.append(f"{key} = ?")
            values.append(value)
        values.append(model_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE ml_models SET {', '.join(assignments)} WHERE id = ?", values
            )

    def reset_models(self, experiment_id: str) -> None:
        """Reset every model slot to pending (used when an experiment is retried)."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE ml_models SET status = 'pending', duration_ms = NULL, train_rows = NULL, "
                "test_rows = NULL, metrics_json = NULL, classification_report_json = NULL, "
                "confusion_matrix_json = NULL, classes_json = NULL, "
                "error_distribution_json = NULL, error = NULL, artifact_filename = NULL, "
                "completed_at = NULL, compute_backend = NULL WHERE experiment_id = ?",
                (experiment_id,),
            )

    @staticmethod
    def _to_model(row: sqlite3.Row) -> MLModelRecord:
        return MLModelRecord(
            id=row["id"],
            experiment_id=row["experiment_id"],
            algorithm=row["algorithm"],
            display_name=row["display_name"],
            status=row["status"],
            position=row["position"],
            config=json.loads(row["config_json"]),
            duration_ms=row["duration_ms"],
            train_rows=row["train_rows"],
            test_rows=row["test_rows"],
            metrics=_loads(row["metrics_json"]),
            classification_report=_loads(row["classification_report_json"]),
            confusion_matrix=_loads(row["confusion_matrix_json"]),
            classes=_loads(row["classes_json"]),
            error_distribution=_loads(row["error_distribution_json"]),
            error=row["error"],
            artifact_filename=row["artifact_filename"],
            created_at=_parse_dt(row["created_at"]),
            completed_at=_parse_dt(row["completed_at"]),
            compute_backend=row["compute_backend"],
        )
