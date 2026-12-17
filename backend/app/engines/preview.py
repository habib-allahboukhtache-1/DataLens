"""Preview engine contract (CPU today, GPU-capable tomorrow)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class ColumnSchema:
    name: str
    dtype: str


@dataclass(frozen=True)
class DatasetInspection:
    columns: list[ColumnSchema]
    row_count: int


@runtime_checkable
class PreviewEngine(Protocol):
    """Minimal contract needed for dataset inspection and paginated preview."""

    def inspect(self, path: Path) -> DatasetInspection:
        """Return column schema (with inferred types) and total row count."""
        ...

    def preview(self, path: Path, offset: int, limit: int) -> list[dict]:
        """Return ``limit`` rows starting at ``offset`` as plain dicts."""
        ...
