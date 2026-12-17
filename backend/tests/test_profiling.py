"""Profiling engine correctness tests with small deterministic datasets."""

import io

import polars as pl
import pytest

from app.engines.profiling.column_profiler import profile_column
from app.engines.profiling.correlation_analyzer import correlate
from app.engines.profiling.distribution_analyzer import build_distribution
from app.engines.profiling.profiler import PolarsDatasetProfiler
from app.engines.profiling.quality_analyzer import count_duplicate_rows

SAMPLE_CSV = """id,age,score,city,active,signup
1,25,10.5,Paris,true,2024-01-01
2,30,20.0,London,false,2024-06-15
3,25,30.25,Paris,true,2024-12-31
4,40,,Berlin,true,2025-03-10
5,30,40.0,Paris,false,2025-03-11
"""

DUPLICATES_CSV = """a,b
1,x
2,y
1,x
1,x
"""

CORRELATION_CSV = """x,y,const
1,2,5
2,4,5
3,6,5
4,8,5
"""


def write(tmp_path, name, content):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def column(profile, name):
    return next(c for c in profile.columns if c.name == name)


# --------------------------------------------------------------- column stats
def test_numerical_profiling(tmp_path):
    path = write(tmp_path, "sample.csv", SAMPLE_CSV)
    computed = PolarsDatasetProfiler().compute("ds-1", path, path.stat().st_size)
    age = column(computed.profile, "age")
    stats = age.numeric_stats
    assert age.kind == "numeric"
    assert stats.mean == pytest.approx(30.0)
    assert stats.median == pytest.approx(30.0)
    assert stats.variance == pytest.approx(37.5)
    assert stats.std == pytest.approx(6.123724356957945)
    assert stats.min == pytest.approx(25.0)
    assert stats.max == pytest.approx(40.0)
    assert stats.q1 == pytest.approx(25.0)
    assert stats.q3 == pytest.approx(30.0)
    assert stats.iqr == pytest.approx(5.0)
    assert stats.skewness == pytest.approx(0.912870929, abs=1e-4)
    assert stats.zero_count == 0
    assert stats.negative_count == 0


def test_categorical_profiling(tmp_path):
    path = write(tmp_path, "sample.csv", SAMPLE_CSV)
    computed = PolarsDatasetProfiler().compute("ds-1", path, path.stat().st_size)
    city = column(computed.profile, "city")
    assert city.kind == "categorical"
    assert city.unique_values == 3
    assert city.missing_values == 0
    top = city.top_categories[0]
    assert top.value == "Paris"
    assert top.count == 3
    assert top.percentage == pytest.approx(60.0)


def test_boolean_profiling(tmp_path):
    path = write(tmp_path, "sample.csv", SAMPLE_CSV)
    computed = PolarsDatasetProfiler().compute("ds-1", path, path.stat().st_size)
    active = column(computed.profile, "active")
    assert active.kind == "boolean"
    assert active.boolean_stats.true_count == 3
    assert active.boolean_stats.false_count == 2
    assert active.boolean_stats.missing_count == 0


def test_datetime_profiling(tmp_path):
    path = write(tmp_path, "sample.csv", SAMPLE_CSV)
    computed = PolarsDatasetProfiler().compute("ds-1", path, path.stat().st_size)
    signup = column(computed.profile, "signup")
    assert signup.kind == "datetime"
    assert signup.datetime_stats.min == "2024-01-01"
    assert signup.datetime_stats.max == "2025-03-11"
    assert signup.datetime_stats.range_days == pytest.approx(435.0)


def test_missing_values_null_and_nan():
    series = pl.Series("f", [1.0, float("nan"), None, 3.0])
    profile = profile_column(series, "f")
    assert profile.missing_values == 2
    assert profile.unique_values == 2
    assert profile.missing_percentage == pytest.approx(50.0)
    assert profile.numeric_stats.mean == pytest.approx(2.0)


def test_constant_column_detection(tmp_path):
    path = write(tmp_path, "const.csv", "k,v\nx,1\nx,2\nx,3\n")
    computed = PolarsDatasetProfiler().compute("ds-c", path, path.stat().st_size)
    assert computed.quality.constant_columns == ["k"]
    k = column(computed.profile, "k")
    assert k.unique_values == 1


def test_duplicate_rows(tmp_path):
    path = write(tmp_path, "dups.csv", DUPLICATES_CSV)
    assert count_duplicate_rows(path) == 2
    computed = PolarsDatasetProfiler().compute("ds-d", path, path.stat().st_size)
    assert computed.profile.overview.duplicate_rows == 2
    assert any(issue.code == "duplicate_rows" for issue in computed.quality.issues)


def test_outlier_detection(tmp_path):
    path = write(tmp_path, "outliers.csv", "v\n10\n11\n12\n13\n14\n100\n")
    computed = PolarsDatasetProfiler().compute("ds-o", path, path.stat().st_size)
    candidates = computed.quality.outlier_candidates
    assert len(candidates) == 1
    assert candidates[0].column == "v"
    assert candidates[0].outlier_count == 1
    assert candidates[0].lower_fence == pytest.approx(7.5)
    assert candidates[0].upper_fence == pytest.approx(17.5)


def test_unsupported_types_are_graceful():
    list_profile = profile_column(pl.Series("l", [[1, 2], [3]]), "l")
    assert list_profile.kind == "unsupported"
    assert list_profile.numeric_stats is None
    binary_profile = profile_column(pl.Series("b", [b"\x00", b"\x01"]), "b")
    assert binary_profile.kind == "unsupported"


# -------------------------------------------------------------- distributions
def test_numeric_histogram(tmp_path):
    path = write(tmp_path, "nums.csv", "n\n" + "\n".join(str(i) for i in range(1, 11)) + "\n")
    dist = build_distribution(path, "ds-h", "n", bins=5)
    assert dist.kind == "numeric"
    assert sum(bin.count for bin in dist.histogram) == 10
    assert dist.histogram[0].lower == pytest.approx(1.0)
    assert dist.histogram[-1].upper == pytest.approx(10.0)
    assert [bin.count for bin in dist.histogram] == [2, 2, 2, 2, 2]


def test_categorical_frequency(tmp_path):
    path = write(tmp_path, "cats.csv", "c\na\na\nb\nc\nd\n")
    dist = build_distribution(path, "ds-cat", "c", top_n=2)
    assert dist.categories[0].value == "a"
    assert dist.categories[0].count == 2
    assert dist.other_count == 2  # b and c are outside the top-2 categories
    assert dist.non_null_values == 5


def test_distribution_single_value_and_empty(tmp_path):
    single = write(tmp_path, "single.csv", "n\n7\n7\n7\n")
    dist = build_distribution(single, "ds-s", "n", bins=10)
    assert len(dist.histogram) == 1
    assert dist.histogram[0].count == 3

    empty = write(tmp_path, "empty.csv", "n\n")
    dist = build_distribution(empty, "ds-e", "n", bins=10)
    assert dist.histogram == []
    assert dist.total_rows == 0


# --------------------------------------------------------------- correlations
def test_correlation_matrix(tmp_path):
    path = write(tmp_path, "corr.csv", CORRELATION_CSV)
    df = pl.read_csv(path)
    result = correlate(df, "ds-cor")
    assert result.columns == ["x", "y", "const"]
    x, y, const = (result.columns.index(c) for c in result.columns)
    assert result.pearson[x][y] == pytest.approx(1.0)
    assert result.pearson[y][x] == pytest.approx(1.0)
    assert result.spearman[x][y] == pytest.approx(1.0)
    assert result.pearson[x][x] == pytest.approx(1.0)
    # Constant column: undefined, never a crash or NaN.
    assert result.pearson[x][const] is None
    assert result.pearson[const][const] is None
    assert result.truncated is False


def test_correlation_requires_two_numeric_columns(tmp_path):
    path = write(tmp_path, "one.csv", "a,label\n1,x\n2,y\n3,z\n")
    df = pl.read_csv(path)
    result = correlate(df, "ds-one")
    assert result.columns == ["a"]
    assert result.pearson == [[1.0]]


# ------------------------------------------------------------------ overview
def test_overview_counts(tmp_path):
    path = write(tmp_path, "sample.csv", SAMPLE_CSV)
    computed = PolarsDatasetProfiler().compute("ds-1", path, path.stat().st_size)
    overview = computed.profile.overview
    assert overview.rows == 5
    assert overview.columns == 6
    assert overview.numeric_columns == 3  # id, age, score
    assert overview.categorical_columns == 1
    assert overview.boolean_columns == 1
    assert overview.datetime_columns == 1
    assert overview.columns_with_missing == 1
    assert overview.total_missing_cells == 1
    assert overview.file_size_bytes == path.stat().st_size
    assert overview.memory_estimate_bytes > 0
    assert overview.duplicate_rows == 0


def test_empty_dataset(tmp_path):
    path = write(tmp_path, "empty.csv", "a,b\n")
    computed = PolarsDatasetProfiler().compute("ds-e", path, path.stat().st_size)
    assert computed.profile.overview.rows == 0
    assert computed.profile.overview.total_missing_cells == 0
    assert computed.quality.duplicate_rows == 0
    assert computed.correlations.columns == []
    for col in computed.profile.columns:
        assert col.missing_percentage == 0.0


# ----------------------------------------------------------------------- API
def _upload(client, name="sample.csv", content=SAMPLE_CSV):
    return client.post(
        "/api/v1/datasets/upload",
        files={"file": (name, io.BytesIO(content.encode("utf-8")), "text/csv")},
    )


def test_profile_endpoint(client):
    dataset_id = _upload(client).json()["id"]
    response = client.get(f"/api/v1/datasets/{dataset_id}/profile")
    assert response.status_code == 200
    body = response.json()
    assert body["dataset_id"] == dataset_id
    assert body["overview"]["rows"] == 5
    assert body["overview"]["total_missing_cells"] == 1
    age = next(c for c in body["columns"] if c["name"] == "age")
    assert age["numeric_stats"]["mean"] == pytest.approx(30.0)
    assert age["kind"] == "numeric"


def test_quality_endpoint(client):
    dataset_id = _upload(client).json()["id"]
    body = client.get(f"/api/v1/datasets/{dataset_id}/quality").json()
    assert body["duplicate_rows"] == 0
    assert body["total_missing_cells"] == 1
    assert [c["column"] for c in body["columns_with_missing"]] == ["score"]
    assert [o["column"] for o in body["outlier_candidates"]] == ["age"]
    codes = {issue["code"] for issue in body["issues"]}
    assert "missing_values" in codes
    assert "outlier_candidates" in codes
    # Every issue documents its method.
    assert all(issue["method"] for issue in body["issues"])


def test_distribution_endpoint(client):
    dataset_id = _upload(client).json()["id"]
    body = client.get(
        f"/api/v1/datasets/{dataset_id}/columns/age/distribution?bins=4"
    ).json()
    assert body["kind"] == "numeric"
    assert sum(bin["count"] for bin in body["histogram"]) == 5

    cat = client.get(
        f"/api/v1/datasets/{dataset_id}/columns/city/distribution?top_n=2"
    ).json()
    assert cat["categories"][0]["value"] == "Paris"
    assert cat["other_count"] == 1

    missing = client.get(f"/api/v1/datasets/{dataset_id}/columns/nope/distribution")
    assert missing.status_code == 404
    assert missing.json()["code"] == "column_not_found"


def test_correlation_endpoint(client):
    dataset_id = _upload(client, "corr.csv", CORRELATION_CSV).json()["id"]
    body = client.get(f"/api/v1/datasets/{dataset_id}/correlations").json()
    assert body["columns"] == ["x", "y", "const"]
    i = body["columns"].index("x")
    j = body["columns"].index("y")
    assert body["pearson"][i][j] == pytest.approx(1.0)
    c = body["columns"].index("const")
    assert body["pearson"][i][c] is None


def test_profile_unknown_dataset(client):
    response = client.get("/api/v1/datasets/does-not-exist/profile")
    assert response.status_code == 404
    assert response.json()["code"] == "dataset_not_found"


def test_profile_results_are_reused(client, monkeypatch):
    dataset_id = _upload(client).json()["id"]
    service = client.app.state.profiling_service
    original = service._profiler.compute
    calls = {"count": 0}

    def counting_compute(*args, **kwargs):
        calls["count"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(service._profiler, "compute", counting_compute)

    assert client.get(f"/api/v1/datasets/{dataset_id}/profile").status_code == 200
    assert client.get(f"/api/v1/datasets/{dataset_id}/profile").status_code == 200
    assert client.get(f"/api/v1/datasets/{dataset_id}/quality").status_code == 200
    assert client.get(f"/api/v1/datasets/{dataset_id}/correlations").status_code == 200
    # One computation serves all four endpoints.
    assert calls["count"] == 1


def test_profile_empty_dataset_api(client):
    dataset_id = _upload(client, "empty.csv", "a,b\n").json()["id"]
    body = client.get(f"/api/v1/datasets/{dataset_id}/profile").json()
    assert body["overview"]["rows"] == 0
    assert client.get(f"/api/v1/datasets/{dataset_id}/quality").status_code == 200
    assert client.get(f"/api/v1/datasets/{dataset_id}/correlations").status_code == 200
