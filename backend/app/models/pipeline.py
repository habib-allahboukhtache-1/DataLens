"""Domain model for a persisted cleaning pipeline run."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class CleaningPipelineRecord:
    """One executed cleaning pipeline and its outcome.

    ``operations`` is the ordered, JSON-serializable list of operation
    definitions that were executed against ``source_dataset_id``. Raw data is
    never duplicated here; the generated dataset file is stored separately and
    referenced by ``result_dataset_id``.
    """

    id: str
    source_dataset_id: str
    operations: list[dict[str, Any]] = field(default_factory=list)
    status: str = "succeeded"
    created_at: datetime | None = None
    executed_at: datetime | None = None
    result_dataset_id: str | None = None
    error: str | None = None
