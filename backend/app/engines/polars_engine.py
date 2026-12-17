"""Polars (CPU) implementation of :class:`PreviewEngine`.

Uses lazy scans so previews slice before materialising rows — the whole file
is never loaded into memory just to render one page.
"""

from pathlib import Path

import polars as pl

from app.engines.preview import ColumnSchema, DatasetInspection

_INFER_SCHEMA_LENGTH = 1000


class PolarsPreviewEngine:
    def _scan(self, path: Path) -> pl.LazyFrame:
        return pl.scan_csv(
            path,
            infer_schema_length=_INFER_SCHEMA_LENGTH,
            try_parse_dates=True,
        )

    def inspect(self, path: Path) -> DatasetInspection:
        lazy = self._scan(path)
        schema = lazy.collect_schema()
        columns = [ColumnSchema(name=name, dtype=str(dtype)) for name, dtype in schema.items()]
        row_count = int(lazy.select(pl.len()).collect().item())
        return DatasetInspection(columns=columns, row_count=row_count)

    def preview(self, path: Path, offset: int, limit: int) -> list[dict]:
        frame = self._scan(path).slice(offset, limit).collect()
        return frame.to_dicts()
