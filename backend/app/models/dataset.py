"""Domain models (framework-independent)."""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class ColumnInfo:
    name: str
    dtype: str

    def to_dict(self) -> dict[str, str]:
        return {"name": self.name, "dtype": self.dtype}


@dataclass
class DatasetRecord:
    """Metadata for one stored dataset."""

    id: str
    original_filename: str
    stored_filename: str
    file_size_bytes: int
    row_count: int
    columns: list[ColumnInfo] = field(default_factory=list)
    created_at: datetime | None = None

    @property
    def column_count(self) -> int:
        return len(self.columns)
