import io

from tests.conftest import SAMPLE_CSV


def _upload(client, filename="people.csv", content=SAMPLE_CSV):
    return client.post(
        "/api/v1/datasets/upload",
        files={"file": (filename, io.BytesIO(content), "text/csv")},
    )


def test_upload_and_list(client):
    assert client.get("/api/v1/datasets").json() == []

    response = _upload(client)
    assert response.status_code == 201
    body = response.json()
    assert body["original_filename"] == "people.csv"
    assert body["row_count"] == 3
    assert body["column_count"] == 3
    assert body["file_size_bytes"] == len(SAMPLE_CSV)
    assert [c["name"] for c in body["columns"]] == ["id", "name", "score"]

    listed = client.get("/api/v1/datasets").json()
    assert len(listed) == 1
    assert listed[0]["id"] == body["id"]


def test_preview_pagination(client):
    dataset_id = _upload(client).json()["id"]

    page1 = client.get(f"/api/v1/datasets/{dataset_id}/preview?offset=0&limit=2").json()
    assert page1["total_rows"] == 3
    assert len(page1["rows"]) == 2
    assert page1["rows"][0]["name"] == "alice"

    page2 = client.get(f"/api/v1/datasets/{dataset_id}/preview?offset=2&limit=2").json()
    assert len(page2["rows"]) == 1
    assert page2["rows"][0]["name"] == "carol"


def test_get_detail_and_404(client):
    dataset_id = _upload(client).json()["id"]
    detail = client.get(f"/api/v1/datasets/{dataset_id}")
    assert detail.status_code == 200
    assert detail.json()["row_count"] == 3

    missing = client.get("/api/v1/datasets/does-not-exist")
    assert missing.status_code == 404
    assert missing.json()["code"] == "dataset_not_found"


def test_reject_non_csv_extension(client):
    response = _upload(client, filename="data.json", content=b'{"a": 1}')
    assert response.status_code == 415
    assert response.json()["code"] == "unsupported_format"
    assert client.get("/api/v1/datasets").json() == []


def test_reject_empty_file(client):
    response = _upload(client, filename="empty.csv", content=b"")
    assert response.status_code == 422
    assert response.json()["code"] == "empty_file"


def test_reject_oversized_file(client):
    big = b"a,b\n" + b"1,2\n" * 500_000  # ~2 MB > 1 MiB test cap
    response = _upload(client, filename="big.csv", content=big)
    assert response.status_code == 413
    assert response.json()["code"] == "file_too_large"


def test_traversal_filename_is_neutralised(client):
    response = _upload(client, filename="../../evil.csv")
    assert response.status_code == 201
    assert response.json()["original_filename"] == "evil.csv"
    # File must be retrievable by id and previewable, stored server-side.
    dataset_id = response.json()["id"]
    preview = client.get(f"/api/v1/datasets/{dataset_id}/preview")
    assert preview.status_code == 200
    assert preview.json()["total_rows"] == 3
