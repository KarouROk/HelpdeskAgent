"""Central policy for deciding whether a tool may be executed."""

from __future__ import annotations

from enum import StrEnum
from typing import Protocol


class PermissionLevel(StrEnum):
    READ_ONLY = "read_only"
    MODIFIES_SYSTEM = "modifies_system"


class ConfirmationHandler(Protocol):
    def confirm(self, action: str, parameters: dict[str, object]) -> bool:
        """Return True only after an explicit user approval."""
        ...


class DenyByDefaultConfirmation:
    """Non-interactive fallback: modifying actions are always denied."""

    def confirm(self, action: str, parameters: dict[str, object]) -> bool:
        return False


class PermissionPolicy:
    """Allow read-only tools; require explicit confirmation for modifications."""

    def __init__(self, confirmation: ConfirmationHandler | None = None) -> None:
        self._confirmation = confirmation or DenyByDefaultConfirmation()

    def authorize(
        self,
        action: str,
        parameters: dict[str, object],
        permission: PermissionLevel,
    ) -> bool:
        if permission is PermissionLevel.READ_ONLY:
            return True
        try:
            return self._confirmation.confirm(action, parameters) is True
        except Exception:
            # A broken or unavailable confirmation path must never grant access.
            return False
