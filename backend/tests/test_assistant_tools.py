"""Tool registry and tool implementations: validation, scope and real outputs."""

import hashlib
from pathlib import Path

from app.engines.assistant.safety.permissions import ToolPermission
from app.engines.assistant.tools import ToolContext, build_tool_registry
from app.engines.assistant.tools.tool_registry import ToolRegistry
from tests.ml_helpers import (
    classification_payload,
    make_classification_frame,
    upload_frame,
)

EXPECTED_TOOLS = {
    "calculate_statistic",
    "get_available_cleaning_operations",
    "get_column_distribution",
    "get_column_info",
    "get_correlations",
    "get_data_quality_report",
    "get_dataset_info",
    "get_dataset_preview",
    "get_dataset_profile",
    "get_experiment_results",
    "get_model_details",
    "list_datasets",
    "list_ml_experiments",
    "preview_cleaning_pipeline",
    "validate_cleaning_pipeline",
}


def tool_context(client, dataset_id: str | None = None) -> ToolContext:
    state = client.app.state
    return ToolContext(
        dataset_service=state.dataset_service,
        profiling_service=state.profiling_service,
        cleaning_service=state.cleaning_service,
        ml_service=state.ml_service,
        dataset_id=dataset_id,
        confirmed=False,
    )


def make_dataset(client) -> tuple[str, str]:
    """Upload the standard classification frame and return (id, path)."""
    dataset = upload_frame(client, make_classification_frame(with_missing=True))
    path = client.app.state.settings.datasets_dir / f"{dataset['id']}.csv"
    return dataset["id"], str(path)


def test_registry_exposes_only_read_only_tools():
    registry = build_tool_registry()
    assert set(registry.names()) == EXPECTED_TOOLS
    assert all(spec.permission is ToolPermission.READ for spec in registry.specs())
    catalog = {entry["name"]: entry for entry in registry.catalog()}
    assert set(catalog["calculate_statistic"]["required"]) == {"column", "statistic"}
    assert catalog["get_dataset_preview"]["parameters"]["limit"]["default"] == 10


def test_unknown_tool_is_rejected(client):
    execution = build_tool_registry().execute("run_sql", {"query": "DROP TABLE x"}, tool_context(client))
    assert execution.ok is False
    assert execution.error["code"] == "unknown_tool"


def test_invalid_arguments_are_rejected_independently_of_the_model(client):
    dataset_id, _ = make_dataset(client)
    registry = build_tool_registry()
    context = tool_context(client, dataset_id)
    wrong_type = registry.execute("get_dataset_preview", {"limit": "many"}, context)
    assert wrong_type.ok is False
    assert wrong_type.error["code"] == "invalid_arguments"
    extra = registry.execute("get_dataset_info", {"dataset_id": dataset_id, "sql": "select 1"}, context)
    assert extra.ok is False
    assert extra.error["code"] == "invalid_arguments"
    assert "sql" in extra.error["message"]


def test_dataset_boundary_is_enforced(client):
    first_id, _ = make_dataset(client)
    second = upload_frame(client, make_classification_frame(seed=99))
    second_id = second["id"]
    registry = build_tool_registry()

    out_of_scope = registry.execute(
        "get_dataset_info", {"dataset_id": second_id}, tool_context(client, first_id)
    )
    assert out_of_scope.ok is False
    assert out_of_scope.error["code"] == "dataset_out_of_scope"

    no_dataset = registry.execute("get_dataset_info", {}, tool_context(client, None))
    assert no_dataset.ok is False
    assert no_dataset.error["code"] == "dataset_required"

    bound = registry.execute("get_dataset_info", {}, tool_context(client, first_id))
    assert bound.ok is True
    assert bound.result["id"] == first_id
    assert bound.arguments["dataset_id"] == first_id


def test_dataset_info_and_listing(client):
    dataset_id, _ = make_dataset(client)
    registry = build_tool_registry()
    context = tool_context(client, dataset_id)

    info = registry.execute("get_dataset_info", {}, context)
    assert info.ok is True
    assert info.result["name"] == "data.csv"
    assert info.result["rows"] == 90
    assert {column["name"] for column in info.result["schema"]} >= {"x1", "x2", "category", "label"}

    listing = registry.execute("list_datasets", {}, context)
    assert listing.ok is True
    assert any(item["id"] == dataset_id for item in listing.result["datasets"])

    column = registry.execute("get_column_info", {"column": "x1"}, context)
    assert column.ok is True
    assert column.result["missing_values"] == 2
    assert column.result["dtype"] == "Float64"

    missing_column = registry.execute("get_column_info", {"column": "nope"}, context)
    assert missing_column.ok is False
    assert missing_column.error["code"] == "column_not_found"

    preview = registry.execute("get_dataset_preview", {"limit": 5}, context)
    assert preview.ok is True
    assert preview.result["returned_rows"] == 5
    assert preview.result["total_rows"] == 90
    assert "untrusted" in preview.result["note"].lower()


def test_preview_bounds_are_validated(client):
    dataset_id, _ = make_dataset(client)
    registry = build_tool_registry()
    too_many = registry.execute(
        "get_dataset_preview", {"limit": 500}, tool_context(client, dataset_id)
    )
    assert too_many.ok is False
    assert too_many.error["code"] == "invalid_arguments"


def test_profile_and_quality_tools_match_the_real_engine(client):
    dataset_id, _ = make_dataset(client)
    registry = build_tool_registry()
    context = tool_context(client, dataset_id)
    expected = client.app.state.profiling_service.profile(dataset_id)

    profile = registry.execute("get_dataset_profile", {}, context)
    assert profile.ok is True
    assert profile.result["overview"]["rows"] == expected.overview.rows
    assert profile.result["overview"]["columns"] == expected.overview.columns
    assert profile.result["overview"]["duplicate_rows"] == expected.overview.duplicate_rows
    x1 = next(item for item in profile.result["column_details"] if item["name"] == "x1")
    assert x1["missing"] == 2
    assert x1["numeric"]["mean"] is not None

    quality = registry.execute("get_data_quality_report", {}, context)
    assert quality.ok is True
    assert quality.result["dataset_id"] == dataset_id
    assert isinstance(quality.result["issues"], list)


def test_distribution_and_correlations_are_real(client):
    dataset_id, _ = make_dataset(client)
    registry = build_tool_registry()
    context = tool_context(client, dataset_id)

    distribution = registry.execute(
        "get_column_distribution", {"column": "x1", "bins": 10}, context
    )
    assert distribution.ok is True
    assert distribution.result["column"] == "x1"
    assert sum(bin["count"] for bin in distribution.result["histogram"]) > 0

    correlations = registry.execute("get_correlations", {}, context)
    assert correlations.ok is True
    assert correlations.result["columns"] == ["x1", "x2"]
    assert len(correlations.result["strongest_pairs"]) == 1
    pair = correlations.result["strongest_pairs"][0]
    assert pair["pearson"] is not None
    assert -1.0 <= pair["pearson"] <= 1.0


def test_calculate_statistic_is_exact(client):
    dataset_id, _ = make_dataset(client)
    registry = build_tool_registry()
    context = tool_context(client, dataset_id)
    frame = make_classification_frame(with_missing=True)
    expected_mean = frame["x1"].mean()

    result = registry.execute("calculate_statistic", {"column": "x1", "statistic": "mean"}, context)
    assert result.ok is True
    assert result.result["value"] == round(float(expected_mean), 6)
    assert result.result["missing_values"] == 2

    quantile = registry.execute(
        "calculate_statistic", {"column": "x1", "statistic": "quantile", "quantile": 0.5}, context
    )
    assert quantile.ok is True
    assert quantile.result["value"] == round(float(frame["x1"].median()), 6)

    missing = registry.execute(
        "calculate_statistic", {"column": "category", "statistic": "missing"}, context
    )
    assert missing.result["value"] == 1

    non_numeric = registry.execute(
        "calculate_statistic", {"column": "category", "statistic": "mean"}, context
    )
    assert non_numeric.ok is False
    assert non_numeric.error["code"] == "requires_numeric"

    bad_quantile = registry.execute(
        "calculate_statistic", {"column": "x1", "statistic": "quantile"}, context
    )
    assert bad_quantile.ok is False
    assert bad_quantile.error["code"] == "invalid_statistic"


def test_cleaning_tools_validate_and_preview_without_modifying(client):
    dataset_id, path = make_dataset(client)
    registry = build_tool_registry()
    context = tool_context(client, dataset_id)
    before = hashlib.sha256(Path(path).read_bytes()).hexdigest()

    operations = [
        {"type": "fill_missing", "columns": ["x1"], "config": {"strategy": "mean"}},
        {"type": "trim_whitespace", "columns": ["category"], "config": {}},
    ]

    catalog = registry.execute("get_available_cleaning_operations", {}, context)
    assert catalog.ok is True
    assert len(catalog.result["operations"]) == 16

    validation = registry.execute(
        "validate_cleaning_pipeline", {"operations": operations}, context
    )
    assert validation.ok is True
    assert validation.result["valid"] is True, validation.result["errors"]

    preview = registry.execute("preview_cleaning_pipeline", {"operations": operations}, context)
    assert preview.ok is True
    assert preview.result["valid"] is True
    assert preview.result["before"]["missing_cells"] > preview.result["after"]["missing_cells"]
    assert "temporary" in preview.result["note"].lower()

    after = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert before == after, "the source dataset must never be modified by the assistant"

    # An invalid pipeline is reported, not raised.
    invalid = registry.execute(
        "validate_cleaning_pipeline",
        {"operations": [{"type": "fill_missing", "columns": [], "config": {}}]},
        context,
    )
    assert invalid.ok is True
    assert invalid.result["valid"] is False
    assert invalid.result["errors"]


def test_ml_tools_expose_stored_results(client):
    dataset_id, _ = make_dataset(client)
    created = client.post(
        "/api/v1/ml/experiments",
        json=classification_payload(
            dataset_id, algorithms=[{"algorithm": "logistic_regression", "params": {}}]
        ),
    )
    assert created.status_code == 201, created.text
    experiment_id = created.json()["id"]
    client.post(f"/api/v1/ml/experiments/{experiment_id}/run")

    registry = build_tool_registry()
    context = tool_context(client, dataset_id)

    listing = registry.execute("list_ml_experiments", {}, context)
    assert listing.ok is True
    assert listing.result["experiments"][0]["id"] == experiment_id

    results = registry.execute(
        "get_experiment_results", {"experiment_id": experiment_id}, context
    )
    assert results.ok is True
    assert results.result["comparison"][0]["status"] == "succeeded"
    assert results.result["comparison"][0]["metrics"]

    model_id = results.result["comparison"][0]["model_id"]
    details = registry.execute(
        "get_model_details", {"experiment_id": experiment_id, "model_id": model_id}, context
    )
    assert details.ok is True
    assert details.result["artifact_available"] is True
    assert details.result["compute_backend"] == "cpu"

    other_dataset = upload_frame(client, make_classification_frame(seed=5))
    other_context = tool_context(client, other_dataset["id"])
    blocked = registry.execute(
        "get_experiment_results", {"experiment_id": experiment_id}, other_context
    )
    assert blocked.ok is False
    assert blocked.error["code"] == "experiment_out_of_scope"

    unknown = registry.execute("get_experiment_results", {"experiment_id": "nope"}, context)
    assert unknown.ok is False
    assert unknown.error["code"] == "experiment_not_found"


def test_tool_output_is_limited(client):
    from pydantic import BaseModel

    from app.engines.assistant.tools.tool_registry import ToolSpec

    class Empty(BaseModel):
        pass

    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            name="big_tool",
            label="Big",
            description="Returns a huge payload.",
            args_model=Empty,
            handler=lambda _args, _context: {"data": "x" * 20000},
        )
    )
    execution = registry.execute("big_tool", {}, tool_context(client))
    assert execution.ok is True
    assert execution.result["truncated"] is True
    assert len(execution.result["preview"]) <= 6000
