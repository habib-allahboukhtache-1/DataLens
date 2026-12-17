"""Safe on-disk artifact storage for trained ML models and predictions.

Layout (server-generated UUIDs only)::

    <ml_artifacts_dir>/<experiment_id>/<model_id>.joblib
    <ml_artifacts_dir>/<experiment_id>/<model_id>.predictions.json

Security / reliability invariants:
- Every identifier is validated as a canonical UUID; no user-supplied path is
  ever accepted, so path traversal is impossible.
- Writes are atomic (temp file in the same directory, fsync, os.replace).
- Missing or corrupted artifacts raise ``ArtifactError`` instead of crashing
  the API; loaders validate the payload shape before returning it.
- Clearing an experiment only removes files inside that experiment's own
  directory; unrelated experiment artifacts are never touched.
"""

import json
import os
import re
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import joblib

_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)


class ArtifactError(Exception):
    """Raised when a model or prediction artifact is missing or unusable."""


def _validate_id(value: str, label: str) -> str:
    if not isinstance(value, str) or not _UUID_RE.match(value):
        raise ArtifactError(f"Invalid {label} for artifact access.")
    # Normalise through uuid to reject non-canonical forms.
    return str(uuid.UUID(value))


def _atomic_write(path: Path, writer: Callable[[Path], None]) -> None:
    tmp_path = path.with_name(f"{path.name}.tmp")
    try:
        writer(tmp_path)
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


class MLArtifactStore:
    def __init__(self, root: Path) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        return self._root

    def _experiment_dir(self, experiment_id: str, *, create: bool = True) -> Path:
        safe_id = _validate_id(experiment_id, "experiment id")
        directory = (self._root / safe_id).resolve()
        if directory.parent != self._root.resolve():
            raise ArtifactError("Artifact path escapes the artifacts directory.")
        if create:
            directory.mkdir(parents=True, exist_ok=True)
        return directory

    def _artifact_path(self, experiment_id: str, model_id: str, suffix: str, *, create_dir: bool) -> Path:
        safe_model_id = _validate_id(model_id, "model id")
        directory = self._experiment_dir(experiment_id, create=create_dir)
        path = (directory / f"{safe_model_id}{suffix}").resolve()
        if path.parent != directory:
            raise ArtifactError("Artifact path escapes the experiment directory.")
        return path

    @staticmethod
    def model_filename(model_id: str) -> str:
        return f"{model_id}.joblib"

    @staticmethod
    def predictions_filename(model_id: str) -> str:
        return f"{model_id}.predictions.json"

    def model_path(self, experiment_id: str, model_id: str) -> Path:
        return self._artifact_path(experiment_id, model_id, ".joblib", create_dir=False)

    def predictions_path(self, experiment_id: str, model_id: str) -> Path:
        return self._artifact_path(
            experiment_id, model_id, ".predictions.json", create_dir=False
        )

    # ---------------------------------------------------------------- writing
    def save_model(self, experiment_id: str, model_id: str, payload: dict[str, Any]) -> str:
        path = self._artifact_path(experiment_id, model_id, ".joblib", create_dir=True)

        def _write(tmp: Path) -> None:
            joblib.dump(payload, tmp)
            # fsync requires a writable handle on Windows, hence "r+b".
            with tmp.open("r+b") as handle:
                os.fsync(handle.fileno())

        _atomic_write(path, _write)
        return self.model_filename(model_id)

    def save_predictions(
        self, experiment_id: str, model_id: str, payload: dict[str, Any]
    ) -> str:
        path = self._artifact_path(experiment_id, model_id, ".predictions.json", create_dir=True)

        def _write(tmp: Path) -> None:
            with tmp.open("w", encoding="utf-8") as handle:
                json.dump(payload, handle, allow_nan=False)
                handle.flush()
                os.fsync(handle.fileno())

        _atomic_write(path, _write)
        return self.predictions_filename(model_id)

    def delete_model_artifacts(self, experiment_id: str, model_id: str) -> None:
        try:
            self.model_path(experiment_id, model_id).unlink(missing_ok=True)
            self.predictions_path(experiment_id, model_id).unlink(missing_ok=True)
        except (ArtifactError, OSError):
            pass

    def clear_experiment(self, experiment_id: str) -> None:
        """Remove every artifact belonging to one experiment only."""
        try:
            directory = self._experiment_dir(experiment_id, create=False)
        except ArtifactError:
            return
        if not directory.is_dir():
            return
        try:
            for entry in directory.iterdir():
                if entry.is_file():
                    entry.unlink(missing_ok=True)
            directory.rmdir()
        except OSError:
            pass

    # ---------------------------------------------------------------- loading
    def model_exists(self, experiment_id: str, model_id: str) -> bool:
        try:
            return self.model_path(experiment_id, model_id).is_file()
        except ArtifactError:
            return False

    def load_model(self, experiment_id: str, model_id: str) -> dict[str, Any]:
        path = self.model_path(experiment_id, model_id)
        if not path.is_file():
            raise ArtifactError("The saved model artifact is missing.")
        try:
            payload = joblib.load(path)
        except Exception as exc:
            raise ArtifactError("The saved model artifact is corrupted or unreadable.") from exc
        if not isinstance(payload, dict) or "pipeline" not in payload:
            raise ArtifactError("The saved model artifact has an unexpected format.")
        for key in ("task_type", "feature_columns", "numeric_columns", "classes"):
            if key not in payload:
                raise ArtifactError("The saved model artifact is incomplete.")
        return payload

    def load_predictions(self, experiment_id: str, model_id: str) -> dict[str, Any]:
        path = self.predictions_path(experiment_id, model_id)
        if not path.is_file():
            raise ArtifactError("The predictions artifact is missing.")
        try:
            with path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except Exception as exc:
            raise ArtifactError("The predictions artifact is corrupted or unreadable.") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("rows"), list):
            raise ArtifactError("The predictions artifact has an unexpected format.")
        return payload
