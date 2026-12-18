"""Parquet read cache for stored dataset CSVs.

Stored dataset files are immutable, but the same CSV is parsed repeatedly by
profiling, cleaning and ML. The first full read converts the file to Parquet in
an internal cache directory; later reads load the much faster Parquet copy.

Safety rules:
- the original CSV is only ever read, never modified;
- entries are keyed by the stored file stem (validated) inside the cache dir;
- a fingerprint (size + mtime) stored in a sidecar JSON validates each entry,
  so replaced files are re-parsed and corrupted entries are regenerated;
- writes are atomic (unique temp file + ``os.replace``) and temp files are
  removed on failure, so a half-written Parquet file is never read;
- any cache failure falls back to a normal CSV parse.
"""

import json
import logging
import os
import re
import uuid
from pathlib import Path

import polars as pl

from app.engines.csv import scan_dataset_csv

logger = logging.getLogger("dataworkbench.cache")

_SAFE_STEM = re.compile(r"^[A-Za-z0-9_-]+$")


class DatasetFrameCache:
    def __init__(self, cache_dir: Path, enabled: bool = True) -> None:
        self._cache_dir = Path(cache_dir)
        self._enabled = enabled

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def cache_dir(self) -> Path:
        return self._cache_dir

    # ------------------------------------------------------------------ paths
    def _entry_paths(self, source: Path) -> tuple[Path, Path] | None:
        stem = source.stem
        if not _SAFE_STEM.match(stem):
            return None
        parquet = (self._cache_dir / f"{stem}.parquet").resolve()
        if self._cache_dir.resolve() not in parquet.parents:
            return None
        return parquet, parquet.with_suffix(".json")

    @staticmethod
    def _fingerprint(source: Path) -> dict[str, int]:
        stat = source.stat()
        return {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns}

    # -------------------------------------------------------------------- read
    def read(self, source: Path) -> pl.DataFrame:
        """Return the full dataset frame, using (and maintaining) the cache."""
        if not self._enabled:
            return scan_dataset_csv(source).collect()
        entry = self._entry_paths(source)
        if entry is None:
            return scan_dataset_csv(source).collect()
        parquet, meta = entry
        try:
            fingerprint = self._fingerprint(source)
        except OSError:
            return scan_dataset_csv(source).collect()

        if parquet.is_file() and meta.is_file():
            try:
                if json.loads(meta.read_text(encoding="utf-8")) == fingerprint:
                    return pl.read_parquet(parquet)
                logger.info("Cache stale for %s; re-parsing CSV", source.name)
            except (OSError, ValueError, pl.exceptions.PolarsError) as exc:
                logger.warning("Cache unreadable for %s (%s); re-parsing", source.name, exc)

        frame = scan_dataset_csv(source).collect()
        self._store(frame, parquet, meta, fingerprint)
        return frame

    def _store(
        self, frame: pl.DataFrame, parquet: Path, meta: Path, fingerprint: dict[str, int]
    ) -> None:
        token = uuid.uuid4().hex
        temp_parquet = parquet.with_name(f".{parquet.name}.{token}.tmp")
        temp_meta = meta.with_name(f".{meta.name}.{token}.tmp")
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            frame.write_parquet(temp_parquet)
            temp_meta.write_text(json.dumps(fingerprint), encoding="utf-8")
            os.replace(temp_parquet, parquet)
            os.replace(temp_meta, meta)
        except (OSError, pl.exceptions.PolarsError) as exc:
            logger.warning("Could not write dataset cache for %s: %s", parquet.stem, exc)
        finally:
            for leftover in (temp_parquet, temp_meta):
                try:
                    if leftover.exists():
                        leftover.unlink()
                except OSError:  # pragma: no cover - defensive cleanup
                    logger.debug("Could not remove temp cache file %s", leftover)

    # ---------------------------------------------------------------- upkeep
    def prune(self, known_stems: set[str]) -> int:
        """Delete cache entries whose source dataset no longer exists."""
        if not self._enabled or not self._cache_dir.is_dir():
            return 0
        removed = 0
        for entry in self._cache_dir.iterdir():
            if not entry.is_file():
                continue
            stem = entry.name.split(".")[0]
            if stem not in known_stems:
                try:
                    entry.unlink()
                    removed += 1
                except OSError:  # pragma: no cover - defensive
                    logger.debug("Could not prune cache entry %s", entry)
        return removed

    def clear(self) -> int:
        if not self._cache_dir.is_dir():
            return 0
        removed = 0
        for entry in self._cache_dir.iterdir():
            if entry.is_file():
                entry.unlink()
                removed += 1
        return removed

    def stats(self) -> dict[str, int]:
        entries = 0
        total_bytes = 0
        if self._cache_dir.is_dir():
            for entry in self._cache_dir.iterdir():
                if entry.is_file() and entry.suffix == ".parquet":
                    entries += 1
                    total_bytes += entry.stat().st_size
        return {"entries": entries, "bytes": total_bytes}
