"""Compute engines.

Data-processing responsibilities live behind the :class:`PreviewEngine`
protocol so a future GPU implementation (cuDF/RAPIDS) can be introduced by
adding a new engine without touching the API or service layers.
"""

from app.engines.polars_engine import PolarsPreviewEngine
from app.engines.preview import ColumnSchema, DatasetInspection, PreviewEngine

__all__ = ["ColumnSchema", "DatasetInspection", "PolarsPreviewEngine", "PreviewEngine"]
