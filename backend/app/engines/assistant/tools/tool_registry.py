"""Validated tool registry.

Every tool declares a Pydantic argument model, a permission level, whether it
is dataset-scoped and a handler that delegates to existing application
services. The registry validates arguments independently of the model,
enforces dataset boundaries and permissions, and converts failures into
structured results instead of leaking exceptions into the prompt.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from time import perf_counter
from typing import Any

from pydantic import BaseModel, ValidationError

from app.core.errors import ApiError
from app.engines.assistant.safety.permissions import (
    ToolPermission,
    enforce_dataset_scope,
    enforce_permission,
)
from app.engines.assistant.safety.validators import ToolError, limit_result

logger = logging.getLogger("dataworkbench.assistant")


@dataclass
class ToolContext:
    """Application services and conversation scope available to tool handlers."""

    dataset_service: Any
    profiling_service: Any
    cleaning_service: Any
    ml_service: Any
    dataset_id: str | None = None
    confirmed: bool = False


@dataclass(frozen=True)
class ToolSpec:
    name: str
    label: str
    description: str
    args_model: type[BaseModel]
    handler: Callable[[Any, ToolContext], dict[str, Any]]
    permission: ToolPermission = ToolPermission.READ
    dataset_scoped: bool = False


@dataclass
class ToolExecution:
    tool: str
    ok: bool
    result: dict[str, Any] | None
    error: dict[str, str] | None
    duration_ms: float
    arguments: dict[str, Any] | None = None


def _format_validation_error(exc: ValidationError) -> str:
    parts = []
    for error in exc.errors()[:8]:
        location = ".".join(str(part) for part in error.get("loc", ())) or "arguments"
        parts.append(f"{location}: {error.get('msg', 'invalid value')}")
    return "; ".join(parts)[:800]


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"Tool '{spec.name}' is already registered.")
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def specs(self) -> list[ToolSpec]:
        return [self._tools[name] for name in self.names()]

    def catalog(self) -> list[dict[str, Any]]:
        """Compact, prompt-friendly description of every tool."""
        entries = []
        for spec in self.specs():
            schema = spec.args_model.model_json_schema()
            properties = schema.get("properties", {})
            parameters = {}
            for name, prop in properties.items():
                parameters[name] = {
                    "type": prop.get("type") or prop.get("anyOf") or "value",
                    "description": str(prop.get("description", ""))[:160],
                }
                if "enum" in prop:
                    parameters[name]["enum"] = prop["enum"]
                if "default" in prop:
                    parameters[name]["default"] = prop["default"]
            entries.append(
                {
                    "name": spec.name,
                    "description": spec.description,
                    "permission": spec.permission.value,
                    "parameters": parameters,
                    "required": schema.get("required", []),
                }
            )
        return entries

    def execute(
        self, name: str, arguments: dict[str, Any], context: ToolContext
    ) -> ToolExecution:
        started = perf_counter()
        spec = self._tools.get(name)
        if spec is None:
            return ToolExecution(
                tool=name,
                ok=False,
                result=None,
                error={
                    "code": "unknown_tool",
                    "message": f"Unknown tool '{name}'. Available tools: {', '.join(self.names())}.",
                },
                duration_ms=0.0,
            )
        try:
            args = spec.args_model.model_validate(arguments or {})
            if spec.dataset_scoped:
                requested = getattr(args, "dataset_id", None)
                resolved = enforce_dataset_scope(context.dataset_id, requested)
                args = args.model_copy(update={"dataset_id": resolved})
            enforce_permission(spec.permission, confirmed=context.confirmed)
            result = spec.handler(args, context)
            return ToolExecution(
                tool=name,
                ok=True,
                result=limit_result(result),
                error=None,
                duration_ms=round((perf_counter() - started) * 1000, 3),
                arguments=args.model_dump(),
            )
        except ToolError as exc:
            return ToolExecution(
                tool=name,
                ok=False,
                result=None,
                error={"code": exc.code, "message": exc.message},
                duration_ms=round((perf_counter() - started) * 1000, 3),
            )
        except ValidationError as exc:
            return ToolExecution(
                tool=name,
                ok=False,
                result=None,
                error={"code": "invalid_arguments", "message": _format_validation_error(exc)},
                duration_ms=round((perf_counter() - started) * 1000, 3),
            )
        except ApiError as exc:
            return ToolExecution(
                tool=name,
                ok=False,
                result=None,
                error={"code": exc.code, "message": exc.message},
                duration_ms=round((perf_counter() - started) * 1000, 3),
            )
        except Exception as exc:
            logger.exception("Assistant tool %s failed", name)
            return ToolExecution(
                tool=name,
                ok=False,
                result=None,
                error={
                    "code": "internal_error",
                    "message": f"The tool failed unexpectedly ({exc.__class__.__name__}).",
                },
                duration_ms=round((perf_counter() - started) * 1000, 3),
            )
