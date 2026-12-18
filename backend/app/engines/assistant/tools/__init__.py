"""Validated tool registry and the DataWorkbench tool implementations."""

from app.engines.assistant.tools.cleaning_tools import register_cleaning_tools
from app.engines.assistant.tools.dataset_tools import register_dataset_tools
from app.engines.assistant.tools.ml_tools import register_ml_tools
from app.engines.assistant.tools.profiling_tools import register_profiling_tools
from app.engines.assistant.tools.tool_registry import (
    ToolContext,
    ToolExecution,
    ToolRegistry,
    ToolSpec,
)


def build_tool_registry() -> ToolRegistry:
    """Registry with every assistant tool registered once."""
    registry = ToolRegistry()
    register_dataset_tools(registry)
    register_profiling_tools(registry)
    register_cleaning_tools(registry)
    register_ml_tools(registry)
    return registry


__all__ = [
    "ToolContext",
    "ToolExecution",
    "ToolRegistry",
    "ToolSpec",
    "build_tool_registry",
]
