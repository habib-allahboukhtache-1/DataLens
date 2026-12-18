"""Domain models for compute preferences and persisted benchmark runs."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class ComputeSettingsRecord:
    """Runtime compute preference stored in SQLite (singleton row)."""

    compute_backend: str = "auto"
    fallback_to_cpu: bool = True
    updated_at: datetime | None = None


@dataclass
class BenchmarkRecord:
    """One persisted benchmark suite run (summary + full result JSON)."""

    id: str
    suite: str
    label: str
    status: str
    config: dict[str, Any]
    hardware: dict[str, Any]
    result: dict[str, Any] | None = None
    error: str | None = None
    duration_ms: float | None = None
    created_at: datetime | None = None
