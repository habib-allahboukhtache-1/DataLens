"""Parquet read cache for stored datasets: reuse, invalidation and safety."""

import hashlib
import json
from pathlib import Path

import polars as pl
import pytest

from app.services.dataset_cache import DatasetFrameCache

CSV = "id,name,score\n1,alice,9.5\n2,bob,7.0\n3,carol,8.25\n"


def write_csv(directory: Path, name: str = "abc123.csv", content: str = CSV) -> Path:
    path = directory / name
    path.write_text(content, encoding="utf-8")
    return path


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_first_read_creates_cache_and_second_read_reuses_it(tmp_path, monkeypatch):
    source = write_csv(tmp_path)
    cache = DatasetFrameCache(tmp_path / "cache")

    first = cache.read(source)
    assert first.height == 3
    parquet = tmp_path / "cache" / "abc123.parquet"
    meta = tmp_path / "cache" / "abc123.json"
    assert parquet.is_file()
    assert json.loads(meta.read_text())["size"] == source.stat().st_size

    # If the CSV parser is never allowed to run, a successful read proves the
    # Parquet entry was reused.
    def boom(_path):
        raise AssertionError("CSV should not be parsed again")

    monkeypatch.setattr("app.services.dataset_cache.scan_dataset_csv", boom)
    second = cache.read(source)
    assert second.equals(first)


def test_cache_invalidated_when_source_changes(tmp_path):
    source = write_csv(tmp_path)
    cache = DatasetFrameCache(tmp_path / "cache")
    assert cache.read(source).height == 3

    source.write_text(CSV + "4,dave,6.5\n", encoding="utf-8")
    refreshed = cache.read(source)
    assert refreshed.height == 4
    assert "dave" in refreshed["name"].to_list()
    # The sidecar now matches the new fingerprint.
    meta = json.loads((tmp_path / "cache" / "abc123.json").read_text())
    assert meta["size"] == source.stat().st_size


def test_corrupted_parquet_is_regenerated(tmp_path):
    source = write_csv(tmp_path)
    cache = DatasetFrameCache(tmp_path / "cache")
    cache.read(source)
    parquet = tmp_path / "cache" / "abc123.parquet"
    parquet.write_bytes(b"not a parquet file")

    frame = cache.read(source)
    assert frame.height == 3
    assert pl.read_parquet(parquet).height == 3


def test_corrupted_metadata_is_regenerated(tmp_path):
    source = write_csv(tmp_path)
    cache = DatasetFrameCache(tmp_path / "cache")
    cache.read(source)
    (tmp_path / "cache" / "abc123.json").write_text("{not json", encoding="utf-8")
    assert cache.read(source).height == 3


def test_unsafe_stem_is_never_cached(tmp_path):
    source = write_csv(tmp_path, name="weird name.csv")
    cache = DatasetFrameCache(tmp_path / "cache")
    frame = cache.read(source)
    assert frame.height == 3
    assert not (tmp_path / "cache").exists()


def test_disabled_cache_does_not_write(tmp_path):
    source = write_csv(tmp_path)
    cache = DatasetFrameCache(tmp_path / "cache", enabled=False)
    assert cache.read(source).height == 3
    assert not (tmp_path / "cache").exists()


def test_failed_cache_write_leaves_no_temp_files(tmp_path, monkeypatch):
    source = write_csv(tmp_path)
    cache = DatasetFrameCache(tmp_path / "cache")

    def failing_write(self, path, **kwargs):
        path.write_bytes(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(pl.DataFrame, "write_parquet", failing_write)
    frame = cache.read(source)
    assert frame.height == 3
    leftovers = list((tmp_path / "cache").iterdir()) if (tmp_path / "cache").exists() else []
    assert leftovers == []


def test_prune_removes_entries_for_deleted_datasets(tmp_path):
    first = write_csv(tmp_path, name="one.csv")
    second = write_csv(tmp_path, name="two.csv", content="a\n1\n2\n")
    cache = DatasetFrameCache(tmp_path / "cache")
    cache.read(first)
    cache.read(second)
    assert cache.stats()["entries"] == 2

    removed = cache.prune({"one"})
    assert removed == 2  # parquet + sidecar of "two"
    remaining = sorted(entry.name for entry in (tmp_path / "cache").iterdir())
    assert remaining == ["one.json", "one.parquet"]


def test_source_file_is_never_modified(tmp_path):
    source = write_csv(tmp_path)
    before = sha(source)
    DatasetFrameCache(tmp_path / "cache").read(source)
    assert sha(source) == before


def test_profiler_uses_the_cache_on_repeat(tmp_path, monkeypatch):
    from app.engines.profiling.profiler import PolarsDatasetProfiler

    source = write_csv(
        tmp_path,
        content="group,value\n" + "\n".join(f"g{i % 2},{i}" for i in range(40)) + "\n",
    )
    cache = DatasetFrameCache(tmp_path / "cache")
    profiler = PolarsDatasetProfiler(frame_cache=cache)
    first = profiler.compute("ds", source, source.stat().st_size)
    assert (tmp_path / "cache" / "abc123.parquet").is_file()

    def boom(_path):
        raise AssertionError("CSV should not be parsed again")

    monkeypatch.setattr("app.services.dataset_cache.scan_dataset_csv", boom)
    second = profiler.compute("ds", source, source.stat().st_size)
    assert second.profile.overview.rows == first.profile.overview.rows
    assert second.profile.overview.duplicate_rows == first.profile.overview.duplicate_rows


@pytest.mark.parametrize("name", ["abc.csv", "UPPER_case-1.csv"])
def test_safe_stems_are_cached(tmp_path, name):
    source = write_csv(tmp_path, name=name)
    cache = DatasetFrameCache(tmp_path / "cache")
    cache.read(source)
    assert cache.stats()["entries"] == 1
