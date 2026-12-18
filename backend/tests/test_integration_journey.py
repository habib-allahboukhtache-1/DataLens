"""One end-to-end journey through the whole application with auth enabled.

Login -> upload -> profile -> clean -> derived dataset -> ML train/results/
predict -> assistant (scripted provider) -> restart persistence.
"""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.assistant_helpers import FakeProvider, install_fake_provider, tool_call
from tests.ml_helpers import (
    classification_payload,
    make_classification_frame,
    upload_frame,
)

OWNER = {"username": "owner", "password": "correct-horse-battery"}


def make_settings(tmp_path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        database_path=tmp_path / "data" / "journey.db",
        datasets_dir=tmp_path / "storage" / "datasets",
        ml_artifacts_dir=tmp_path / "storage" / "ml_artifacts",
        dataset_cache_dir=tmp_path / "storage" / "cache",
        assistant_secrets_path=tmp_path / "data" / "assistant_secrets.json",
        auth_required=True,
        auth_cookie_secure=False,
        max_upload_bytes=1024 * 1024,
        ml_max_training_seconds=120,
    )


def test_complete_user_journey_and_restart_persistence(tmp_path):
    settings = make_settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        # 0. Unauthenticated access is rejected everywhere.
        for path in ("/api/v1/datasets", "/api/v1/ml/experiments", "/api/v1/assistant/conversations"):
            assert client.get(path).status_code == 401, path

        # 1. First-run setup logs the owner in.
        setup = client.post("/api/v1/auth/setup", json=OWNER)
        assert setup.status_code == 201, setup.text
        assert setup.json()["authenticated"] is True
        session_cookie = client.cookies.get("dw_session")

        # 2. Upload a dataset.
        dataset = upload_frame(client, make_classification_frame(with_missing=True))
        dataset_id = dataset["id"]

        # 3. Analyse it: profile, quality, correlations, preview.
        assert client.get(f"/api/v1/datasets/{dataset_id}/profile").status_code == 200
        quality = client.get(f"/api/v1/datasets/{dataset_id}/quality")
        assert quality.status_code == 200
        assert "issues" in quality.json()
        assert client.get(f"/api/v1/datasets/{dataset_id}/correlations").status_code == 200
        preview = client.get(f"/api/v1/datasets/{dataset_id}/preview?offset=0&limit=5")
        assert preview.status_code == 200
        assert len(preview.json()["rows"]) == 5

        # 4. Clean it: validate, preview, apply -> derived dataset.
        operations = [
            {"id": "op1", "type": "fill_missing", "columns": ["x1"], "config": {"strategy": "mean"}}
        ]
        validate = client.post(
            f"/api/v1/datasets/{dataset_id}/cleaning/validate", json={"operations": operations}
        )
        assert validate.status_code == 200 and validate.json()["valid"] is True
        preview_run = client.post(
            f"/api/v1/datasets/{dataset_id}/cleaning/preview", json={"operations": operations}
        )
        assert preview_run.status_code == 200
        assert preview_run.json()["valid"] is True
        applied = client.post(
            f"/api/v1/datasets/{dataset_id}/cleaning/apply", json={"operations": operations}
        )
        assert applied.status_code == 201, applied.text
        derived = applied.json()["dataset"]
        assert derived["source_dataset_id"] == dataset_id
        # The source file is untouched.
        source = client.get(f"/api/v1/datasets/{dataset_id}").json()
        assert source["row_count"] == dataset["row_count"]

        # 5. Train, inspect and predict with an ML experiment.
        created = client.post(
            "/api/v1/ml/experiments",
            json=classification_payload(
                dataset_id, algorithms=[{"algorithm": "logistic_regression", "params": {}}]
            ),
        )
        assert created.status_code == 201, created.text
        experiment_id = created.json()["id"]
        assert client.post(f"/api/v1/ml/experiments/{experiment_id}/run").status_code == 202
        detail = client.get(f"/api/v1/ml/experiments/{experiment_id}").json()
        assert detail["status"] == "completed"
        model = detail["models"][0]
        assert model["status"] == "succeeded"
        results = client.get(f"/api/v1/ml/experiments/{experiment_id}/results").json()
        assert results["comparison"][0]["metrics"]
        predictions = client.get(
            f"/api/v1/ml/experiments/{experiment_id}/predictions",
            params={"model_id": model["model_id"], "page_size": 10},
        )
        assert predictions.status_code == 200
        assert len(predictions.json()["rows"]) == 10
        predict = client.post(
            f"/api/v1/ml/experiments/{experiment_id}/models/{model['model_id']}/predict",
            json={"rows": [{"x1": 0.0, "x2": 0.0, "category": "red"}]},
        )
        assert predict.status_code == 200
        assert predict.json()["predictions"][0]["predicted_class"] in {"yes", "no"}

        # 6. Ask the assistant (scripted provider, real tools).
        install_fake_provider(
            client,
            FakeProvider([tool_call("get_dataset_info", {}), "The dataset has 90 rows."]),
        )
        conversation = client.post(
            "/api/v1/assistant/conversations", json={"dataset_id": dataset_id}
        )
        assert conversation.status_code == 201
        conversation_id = conversation.json()["id"]
        reply = client.post(
            f"/api/v1/assistant/conversations/{conversation_id}/messages",
            json={"content": "how many rows does this dataset have?"},
        )
        assert reply.status_code == 200, reply.text
        assert reply.json()["message"]["content"] == "The dataset has 90 rows."
        assert reply.json()["tool_messages"][0]["tool_result"]["rows"] == 90

        # 7. Health is ready.
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

    # 8. Restart: a new app instance over the same data sees everything.
    with TestClient(create_app(make_settings(tmp_path))) as restarted:
        restarted.cookies.set("dw_session", session_cookie)
        datasets = restarted.get("/api/v1/datasets").json()
        assert {item["id"] for item in datasets} == {dataset_id, derived["id"]}
        experiments = restarted.get("/api/v1/ml/experiments").json()
        assert [item["id"] for item in experiments] == [experiment_id]
        conversation = restarted.get(f"/api/v1/assistant/conversations/{conversation_id}").json()
        roles = [message["role"] for message in conversation["messages"]]
        assert roles == ["user", "tool", "assistant"]
        model = restarted.get(
            f"/api/v1/ml/experiments/{experiment_id}/models/{model['model_id']}"
        ).json()
        assert model["artifact_available"] is True
        assert restarted.get("/api/v1/health").json()["status"] == "ok"

    # Uploaded and generated CSVs survived on disk.
    assert len(list(settings.datasets_dir.glob("*.csv"))) == 2
    assert settings.ml_artifacts_dir.exists()
