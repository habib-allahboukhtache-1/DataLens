"""API-level tests for the Cleaning Studio endpoints, persistence and cleanup."""

import sqlite3
from pathlib import Path

import polars as pl

from app.repositories.dataset_repository import DatasetRepository

CLEANING_CSV = (
    b"name,age,city,score,active,signup\n"
    b"Alice,30,Paris,10.5,true,2024-01-01\n"
    b"Bob,,London,20.0,false,2024-06-15\n"
    b"Alice,30,Paris,10.5,true,2024-01-01\n"
    b"Carol,40,Berlin,,true,2024-03-10\n"
    b"Dave,25,Paris,40.0,false,2024-02-01\n"
)


def upload(client, content=CLEANING_CSV, filename="people.csv"):
    response = client.post(
        "/api/v1/datasets/upload",
        files={"file": (filename, content, "text/csv")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def pipeline_ops():
    return [
        {
            "id": "fill_age",
            "type": "fill_missing",
            "columns": ["age"],
            "config": {"strategy": "mean"},
        },
        {
            "id": "fill_score",
            "type": "fill_missing",
            "columns": ["score"],
            "config": {"strategy": "median"},
        },
        {
            "id": "dedupe",
            "type": "remove_duplicates",
            "columns": [],
            "config": {"keep": "first"},
        },
        {
            "id": "lower_city",
            "type": "lowercase",
            "columns": ["city"],
            "config": {},
        },
        {
            "id": "clip_score",
            "type": "clip",
            "columns": ["score"],
            "config": {"min": 0, "max": 30},
        },
        {
            "id": "rename_city",
            "type": "rename_column",
            "columns": ["city"],
            "config": {"new_name": "town"},
        },
    ]


def storage_files(client):
    directory = Path(client.app.state.settings.datasets_dir)
    return sorted(p.name for p in directory.iterdir() if p.is_file())


def test_operations_catalog(client):
    response = client.get("/api/v1/cleaning/operations")
    assert response.status_code == 200
    specs = response.json()
    assert {category for spec in specs for category in [spec["category"]]} == {
        "Missing values",
        "Duplicates",
        "Data types",
        "Columns",
        "Text",
        "Numerical",
    }
    types = {spec["type"] for spec in specs}
    assert {
        "fill_missing",
        "drop_missing_rows",
        "drop_missing_columns",
        "remove_duplicates",
        "convert_type",
        "rename_column",
        "drop_columns",
        "reorder_columns",
        "trim_whitespace",
        "lowercase",
        "uppercase",
        "replace_substring",
        "empty_to_null",
        "min_max_scale",
        "standardize",
        "clip",
    } <= types
    clip = next(spec for spec in specs if spec["type"] == "clip")
    assert clip["columns_mode"] == "required"
    assert "division by zero" not in clip["notes"]  # clip has plain bounds semantics
    standardize = next(spec for spec in specs if spec["type"] == "standardize")
    assert "ddof = 0" in standardize["notes"]


def test_validate_valid_and_invalid_pipeline(client):
    dataset = upload(client)
    dataset_id = dataset["id"]
    valid = client.post(
        f"/api/v1/datasets/{dataset_id}/cleaning/validate",
        json={"operations": pipeline_ops()},
    )
    assert valid.status_code == 200
    body = valid.json()
    assert body["valid"] is True
    assert body["errors"] == []
    assert [op["operation_id"] for op in body["operations"]] == [
        "fill_age",
        "fill_score",
        "dedupe",
        "lower_city",
        "clip_score",
        "rename_city",
    ]
    assert all(op["status"] == "valid" for op in body["operations"])
    assert [c["name"] for c in body["result_columns"]] == [
        "name",
        "age",
        "town",
        "score",
        "active",
        "signup",
    ]
    # Resolved imputation values are data-derived.
    assert body["operations"][0]["resolved"]["fills"]["age"] == 31.25
    assert body["operations"][1]["resolved"]["fills"]["score"] == 15.25

    invalid_pipeline = [
        {
            "id": "bad_fill",
            "type": "fill_missing",
            "columns": ["name"],
            "config": {"strategy": "mean"},
        },
        {
            "id": "after_bad",
            "type": "drop_columns",
            "columns": ["age"],
            "config": {},
        },
    ]
    invalid = client.post(
        f"/api/v1/datasets/{dataset_id}/cleaning/validate",
        json={"operations": invalid_pipeline},
    )
    assert invalid.status_code == 200
    invalid_body = invalid.json()
    assert invalid_body["valid"] is False
    assert invalid_body["result_columns"] is None
    assert invalid_body["operations"][0]["status"] == "invalid"
    assert "requires a numeric column" in invalid_body["operations"][0]["errors"][0]
    assert invalid_body["operations"][1]["status"] == "skipped"
    assert any("bad_fill" in error for error in invalid_body["errors"])


def test_validate_errors_for_unknown_dataset_and_empty_pipeline(client):
    missing = client.post(
        "/api/v1/datasets/does-not-exist/cleaning/validate",
        json={"operations": pipeline_ops()},
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == "dataset_not_found"

    dataset = upload(client)
    empty = client.post(
        f"/api/v1/datasets/{dataset['id']}/cleaning/validate",
        json={"operations": []},
    )
    assert empty.status_code == 200
    assert empty.json()["valid"] is False
    assert "Add at least one operation" in empty.json()["errors"][0]


def test_preview_executes_real_transformations_and_does_not_persist(client):
    dataset = upload(client)
    dataset_id = dataset["id"]
    before_files = storage_files(client)
    response = client.post(
        f"/api/v1/datasets/{dataset_id}/cleaning/preview?preview_limit=2",
        json={"operations": pipeline_ops()},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert body["aggregate_scope"] == "full_dataset"
    assert body["preview_limit"] == 2

    # Exact aggregate statistics over the full dataset.
    assert body["before"]["rows"] == 5
    assert body["before"]["columns"] == 6
    assert body["before"]["missing_cells"] == 2
    assert body["before"]["duplicate_rows"] == 1
    assert body["after"]["rows"] == 4
    assert body["after"]["columns"] == 6
    assert body["after"]["missing_cells"] == 0
    assert body["after"]["duplicate_rows"] == 0
    changes = body["changes"]
    assert changes["row_delta"] == -1
    assert changes["column_delta"] == 0
    assert changes["missing_cells_delta"] == -2
    assert changes["duplicate_rows_delta"] == -1
    assert [r["from_name"] for r in changes["renamed_columns"]] == ["city"]
    assert [r["to_name"] for r in changes["renamed_columns"]] == ["town"]
    dtype_changes = {c["column"]: (c["before"], c["after"]) for c in changes["dtype_changes"]}
    assert dtype_changes["age"] == ("Int64", "Float64")
    assert "score" not in dtype_changes  # float column stays Float64

    # Row previews are limited samples, clearly marked as truncated.
    assert body["original_preview"]["returned"] == 2
    assert body["original_preview"]["total_rows"] == 5
    assert body["original_preview"]["truncated"] is True
    assert body["transformed_preview"]["returned"] == 2
    assert body["transformed_preview"]["total_rows"] == 4
    assert body["transformed_preview"]["truncated"] is True
    first = body["transformed_preview"]["rows"][0]
    assert first["name"] == "Alice"
    assert first["age"] == 30.0
    assert first["town"] == "paris"
    assert first["score"] == 10.5
    assert first["signup"] == "2024-01-01"
    second = body["transformed_preview"]["rows"][1]
    assert second["age"] == 31.25  # mean of 30,30,40,25
    assert second["score"] == 20.0

    # Exact per-operation execution results.
    executions = {e["operation_id"]: e for e in body["execution"]}
    assert executions["fill_age"]["affected_values"] == 1
    assert executions["fill_score"]["affected_values"] == 1
    assert executions["dedupe"]["affected_rows"] == 1
    # After dedupe: Paris x2, London, Berlin all change case.
    assert executions["lower_city"]["affected_values"] == 4
    assert executions["clip_score"]["affected_values"] == 1  # 40 -> 30
    assert executions["rename_city"]["affected_columns"] == 1

    # Nothing persisted, source untouched.
    assert storage_files(client) == before_files
    assert client.get(f"/api/v1/datasets/{dataset_id}/cleaning/pipelines").json() == []
    assert len(client.get("/api/v1/datasets").json()) == 1
    original_file = Path(client.app.state.settings.datasets_dir) / f"{dataset_id}.csv"
    assert original_file.read_bytes() == CLEANING_CSV


def test_preview_invalid_pipeline_reports_errors_without_output(client):
    dataset = upload(client)
    response = client.post(
        f"/api/v1/datasets/{dataset['id']}/cleaning/preview",
        json={
            "operations": [
                {
                    "id": "bad",
                    "type": "convert_type",
                    "columns": ["age"],
                    "config": {"target": "date"},
                }
            ]
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert body["after"] is None
    assert body["transformed_preview"] is None
    assert body["changes"] is None
    assert body["operations"][0]["status"] == "invalid"
    assert "Cannot convert type Int64 to date" in body["operations"][0]["errors"][0]


def test_apply_generates_new_dataset_preserves_original_and_is_profilable(client):
    dataset = upload(client)
    dataset_id = dataset["id"]
    original_file = Path(client.app.state.settings.datasets_dir) / f"{dataset_id}.csv"

    response = client.post(
        f"/api/v1/datasets/{dataset_id}/cleaning/apply",
        json={"operations": pipeline_ops()},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    pipeline = body["pipeline"]
    result = body["dataset"]
    assert pipeline["status"] == "succeeded"
    assert pipeline["source_dataset_id"] == dataset_id
    assert pipeline["result_dataset_id"] == result["id"]
    assert pipeline["error"] is None
    assert pipeline["created_at"] and pipeline["executed_at"]
    assert [op["id"] for op in pipeline["operations"]] == [op["id"] for op in pipeline_ops()]

    assert result["id"] != dataset_id
    assert result["original_filename"] == "people_cleaned.csv"
    assert result["source_dataset_id"] == dataset_id
    assert result["source_pipeline_id"] == pipeline["id"]
    assert result["row_count"] == 4
    assert result["column_count"] == 6
    assert [(c["name"], c["dtype"]) for c in result["columns"]] == [
        ("name", "String"),
        ("age", "Float64"),
        ("town", "String"),
        ("score", "Float64"),
        ("active", "Boolean"),
        ("signup", "Date"),
    ]

    # Original dataset and its file are unchanged.
    assert original_file.read_bytes() == CLEANING_CSV
    original_detail = client.get(f"/api/v1/datasets/{dataset_id}").json()
    assert original_detail["row_count"] == 5
    assert original_detail["source_dataset_id"] is None

    # Generated file contains the actual cleaned values.
    result_file = Path(client.app.state.settings.datasets_dir) / f"{result['id']}.csv"
    assert result_file.is_file()
    frame = pl.read_csv(result_file, try_parse_dates=True)
    assert frame.columns == ["name", "age", "town", "score", "active", "signup"]
    assert frame["name"].to_list() == ["Alice", "Bob", "Carol", "Dave"]
    assert frame["age"].to_list() == [30.0, 31.25, 40.0, 25.0]
    assert frame["town"].to_list() == ["paris", "london", "berlin", "paris"]
    assert frame["score"].to_list() == [10.5, 20.0, 15.25, 30.0]
    assert frame["active"].to_list() == [True, False, True, False]
    assert [str(v) for v in frame["signup"].to_list()] == [
        "2024-01-01",
        "2024-06-15",
        "2024-03-10",
        "2024-02-01",
    ]

    # Generated dataset is listed and downloadable as CSV.
    listing = client.get("/api/v1/datasets").json()
    assert listing[0]["id"] == result["id"]
    assert listing[0]["source_dataset_id"] == dataset_id
    download = client.get(f"/api/v1/datasets/{result['id']}/download")
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("text/csv")
    assert "people_cleaned.csv" in download.headers["content-disposition"]
    assert download.content == result_file.read_bytes()

    # Existing profiling engine analyses the generated dataset.
    profile = client.get(f"/api/v1/datasets/{result['id']}/profile")
    assert profile.status_code == 200
    profile_body = profile.json()
    assert profile_body["overview"]["rows"] == 4
    assert profile_body["overview"]["columns"] == 6
    assert profile_body["overview"]["total_missing_cells"] == 0
    assert profile_body["overview"]["duplicate_rows"] == 0
    quality = client.get(f"/api/v1/datasets/{result['id']}/quality").json()
    assert quality["total_missing_cells"] == 0
    assert quality["duplicate_rows"] == 0

    # Pipeline persistence endpoints.
    history = client.get(f"/api/v1/datasets/{dataset_id}/cleaning/pipelines").json()
    assert len(history) == 1
    assert history[0]["id"] == pipeline["id"]
    detail = client.get(f"/api/v1/cleaning/pipelines/{pipeline['id']}").json()
    assert detail == pipeline


def test_apply_chained_cleaning_and_pipeline_history(client):
    dataset = upload(client)
    # First pipeline: drop duplicates only.
    first = client.post(
        f"/api/v1/datasets/{dataset['id']}/cleaning/apply",
        json={
            "operations": [
                {"id": "dedupe", "type": "remove_duplicates", "columns": [], "config": {}}
            ]
        },
    )
    assert first.status_code == 201
    cleaned = first.json()["dataset"]
    # Second pipeline operates on the generated dataset.
    second = client.post(
        f"/api/v1/datasets/{cleaned['id']}/cleaning/apply",
        json={
            "operations": [
                {
                    "id": "upper",
                    "type": "uppercase",
                    "columns": ["name"],
                    "config": {},
                }
            ]
        },
    )
    assert second.status_code == 201
    second_body = second.json()
    assert second_body["dataset"]["source_dataset_id"] == cleaned["id"]
    assert second_body["dataset"]["original_filename"] == "people_cleaned_cleaned.csv"
    history = client.get(f"/api/v1/datasets/{cleaned['id']}/cleaning/pipelines").json()
    assert [item["id"] for item in history] == [second_body["pipeline"]["id"]]

    frame = pl.read_csv(
        Path(client.app.state.settings.datasets_dir)
        / f"{second_body['dataset']['id']}.csv"
    )
    assert frame["name"].to_list() == ["ALICE", "BOB", "CAROL", "DAVE"]


def test_apply_invalid_pipeline_returns_422_and_creates_nothing(client):
    dataset = upload(client)
    before_files = storage_files(client)
    response = client.post(
        f"/api/v1/datasets/{dataset['id']}/cleaning/apply",
        json={
            "operations": [
                {
                    "id": "bad",
                    "type": "convert_type",
                    "columns": ["age"],
                    "config": {"target": "boolean"},
                }
            ]
        },
    )
    assert response.status_code == 422
    assert response.json()["code"] == "pipeline_invalid"
    assert storage_files(client) == before_files
    assert len(client.get("/api/v1/datasets").json()) == 1
    assert client.get(f"/api/v1/datasets/{dataset['id']}/cleaning/pipelines").json() == []


def test_storage_failure_leaves_no_partial_dataset_or_file(client, monkeypatch):
    dataset = upload(client)
    dataset_id = dataset["id"]
    service = client.app.state.cleaning_service
    before_files = storage_files(client)

    def boom(df, tmp_path, final_path):
        tmp_path.write_bytes(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(service, "_write_csv_atomic", boom)
    response = client.post(
        f"/api/v1/datasets/{dataset_id}/cleaning/apply",
        json={"operations": pipeline_ops()[:1]},
    )
    assert response.status_code == 500
    assert response.json()["code"] == "storage_failed"
    assert storage_files(client) == before_files
    assert len(client.get("/api/v1/datasets").json()) == 1
    history = client.get(f"/api/v1/datasets/{dataset_id}/cleaning/pipelines").json()
    assert len(history) == 1
    assert history[0]["status"] == "failed"
    assert history[0]["result_dataset_id"] is None
    assert "Storage failure: disk full" in history[0]["error"]


def test_database_failure_cleans_up_generated_file_and_records_failed_pipeline(
    client, monkeypatch
):
    dataset = upload(client)
    dataset_id = dataset["id"]
    repository = client.app.state.dataset_repository
    before_files = storage_files(client)

    def fail_create(record, pipeline):
        raise RuntimeError("database locked")

    monkeypatch.setattr(repository, "create_generated", fail_create)
    response = client.post(
        f"/api/v1/datasets/{dataset_id}/cleaning/apply",
        json={"operations": pipeline_ops()[:1]},
    )
    assert response.status_code == 500
    assert response.json()["code"] == "storage_failed"
    assert storage_files(client) == before_files
    assert len(client.get("/api/v1/datasets").json()) == 1
    history = client.get(f"/api/v1/datasets/{dataset_id}/cleaning/pipelines").json()
    assert len(history) == 1
    assert history[0]["status"] == "failed"
    assert "Storage failure: database locked" in history[0]["error"]


def test_pipeline_and_dataset_error_responses(client):
    unknown_pipeline = client.get("/api/v1/cleaning/pipelines/nope")
    assert unknown_pipeline.status_code == 404
    assert unknown_pipeline.json()["code"] == "pipeline_not_found"

    unknown_list = client.get("/api/v1/datasets/nope/cleaning/pipelines")
    assert unknown_list.status_code == 404
    assert unknown_list.json()["code"] == "dataset_not_found"

    dataset = upload(client)
    missing_preview = client.post(
        "/api/v1/datasets/nope/cleaning/preview",
        json={"operations": pipeline_ops()},
    )
    assert missing_preview.status_code == 404
    missing_apply = client.post(
        "/api/v1/datasets/nope/cleaning/apply",
        json={"operations": pipeline_ops()},
    )
    assert missing_apply.status_code == 404

    download_missing = client.get("/api/v1/datasets/nope/download")
    assert download_missing.status_code == 404

    # Malformed request bodies are rejected by schema validation.
    bad_body = client.post(
        f"/api/v1/datasets/{dataset['id']}/cleaning/validate",
        json={"operations": [{"type": "drop_columns"}]},  # missing id
    )
    assert bad_body.status_code == 422


def test_preview_limit_is_capped(client):
    rows = "\n".join(f"{i},v{i}" for i in range(150))
    content = f"id,value\n{rows}\n".encode()
    dataset = upload(client, content=content, filename="big.csv")
    response = client.post(
        f"/api/v1/datasets/{dataset['id']}/cleaning/preview?preview_limit=500",
        json={
            "operations": [
                {"id": "trim", "type": "trim_whitespace", "columns": ["value"], "config": {}}
            ]
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["preview_limit"] == 100  # settings.cleaning_preview_max_limit
    assert body["original_preview"]["returned"] == 100
    assert body["original_preview"]["truncated"] is True
    assert body["original_preview"]["total_rows"] == 150
    assert body["after"]["rows"] == 150


def test_repository_migrates_legacy_database_schema(tmp_path):
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE datasets (id TEXT PRIMARY KEY, original_filename TEXT NOT NULL, "
        "stored_filename TEXT NOT NULL, file_size_bytes INTEGER NOT NULL, "
        "row_count INTEGER NOT NULL, columns_json TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    conn.commit()
    conn.close()
    repo = DatasetRepository(db_path)
    repo.init()
    conn = sqlite3.connect(db_path)
    columns = {row[1] for row in conn.execute("PRAGMA table_info(datasets)")}
    tables = {
        row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    conn.close()
    assert {"source_dataset_id", "source_pipeline_id"} <= columns
    assert "cleaning_pipelines" in tables
