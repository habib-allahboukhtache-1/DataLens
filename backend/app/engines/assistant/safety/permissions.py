"""Backend-enforced permissions for assistant tools.

The model never decides its own permissions: each tool declares a permission
level and the dataset scope it may touch, and the registry enforces both before
any handler runs.
"""

from enum import Enum

from app.engines.assistant.safety.validators import ToolError


class ToolPermission(str, Enum):
    """READ tools only observe; STATE_CHANGING tools need explicit confirmation."""

    READ = "read"
    STATE_CHANGING = "state_changing"


def enforce_dataset_scope(
    context_dataset_id: str | None, requested_dataset_id: str | None
) -> str:
    """Resolve the dataset a tool may access.

    A conversation bound to a dataset can only touch that dataset. Without a
    bound dataset, any existing dataset id is allowed (existence is checked by
    the handler through the normal services).
    """
    if requested_dataset_id is None:
        if context_dataset_id is None:
            raise ToolError(
                "dataset_required",
                "No dataset is selected. Choose a dataset for this conversation or "
                "pass an existing dataset_id.",
            )
        return context_dataset_id
    if context_dataset_id is not None and requested_dataset_id != context_dataset_id:
        raise ToolError(
            "dataset_out_of_scope",
            "This conversation is bound to a different dataset; only that dataset "
            "can be inspected here.",
        )
    return requested_dataset_id


def enforce_permission(
    permission: ToolPermission, *, confirmed: bool
) -> None:
    """State-changing tools require an explicit user confirmation flag."""
    if permission is ToolPermission.STATE_CHANGING and not confirmed:
        raise ToolError(
            "confirmation_required",
            "This operation changes data and requires explicit user confirmation.",
        )
