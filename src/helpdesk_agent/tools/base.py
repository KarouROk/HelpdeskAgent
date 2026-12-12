"""Tool contracts and safe dispatch."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError

from helpdesk_agent.ai.types import ToolCall, ToolDefinition
from helpdesk_agent.security.permissions import PermissionLevel, PermissionPolicy

ToolHandler = Callable[..., str]


class ToolError(RuntimeError):
    """An expected, user-safe diagnostic tool failure."""


@dataclass(frozen=True, slots=True)
class DiagnosticTool:
    definition: ToolDefinition
    handler: ToolHandler
    permission: PermissionLevel = PermissionLevel.READ_ONLY


@dataclass(frozen=True, slots=True)
class ToolExecutionResult:
    name: str
    success: bool
    output: str

    def as_message(self) -> str:
        return json.dumps(
            {"tool": self.name, "success": self.success, "output": self.output},
            ensure_ascii=False,
        )


class ToolRegistry:
    """Explicit allowlist of tools the model is permitted to request."""

    def __init__(self) -> None:
        self._tools: dict[str, DiagnosticTool] = {}

    def register(self, tool: DiagnosticTool) -> None:
        name = tool.definition.name
        if not name or not name.replace("_", "").isalnum():
            raise ValueError(f"Invalid tool name: {name!r}")
        if name in self._tools:
            raise ValueError(f"Tool already registered: {name}")
        Draft202012Validator.check_schema(tool.definition.parameters)
        self._tools[name] = tool

    def get(self, name: str) -> DiagnosticTool | None:
        return self._tools.get(name)

    def definitions(self) -> tuple[ToolDefinition, ...]:
        return tuple(tool.definition for tool in self._tools.values())

    def names(self) -> tuple[str, ...]:
        return tuple(self._tools)


class ToolDispatcher:
    """Validate, authorize, then invoke one registered tool."""

    def __init__(
        self,
        registry: ToolRegistry,
        permission_policy: PermissionPolicy | None = None,
        max_output_chars: int = 8_000,
    ) -> None:
        self._registry = registry
        self._policy = permission_policy or PermissionPolicy()
        self._max_output_chars = max_output_chars

    def execute(self, call: ToolCall) -> ToolExecutionResult:
        tool = self._registry.get(call.name)
        if tool is None:
            return ToolExecutionResult(
                call.name, False, "Rejected: this tool is not registered."
            )

        if not isinstance(call.arguments, dict):
            return ToolExecutionResult(
                call.name, False, "Rejected: tool arguments must be a JSON object."
            )

        try:
            Draft202012Validator(tool.definition.parameters).validate(call.arguments)
        except ValidationError as exc:
            location = ".".join(str(part) for part in exc.absolute_path)
            detail = f" at '{location}'" if location else ""
            return ToolExecutionResult(
                call.name, False, f"Rejected: invalid arguments{detail}."
            )
        except SchemaError:
            return ToolExecutionResult(
                call.name, False, "Rejected: tool has an invalid argument schema."
            )

        if not self._policy.authorize(
            call.name,
            call.arguments,
            tool.permission,
        ):
            return ToolExecutionResult(
                call.name,
                False,
                "Not approved. No system changes were made.",
            )

        try:
            output = tool.handler(**call.arguments)
        except ToolError as exc:
            return ToolExecutionResult(call.name, False, str(exc))
        except Exception:
            # Do not leak tracebacks, local paths, or environment details to the LLM.
            return ToolExecutionResult(
                call.name,
                False,
                "The diagnostic tool failed unexpectedly. No further details "
                "were exposed.",
            )

        if not isinstance(output, str):
            output = str(output)
        if len(output) > self._max_output_chars:
            output = output[: self._max_output_chars] + "\n[Output truncated.]"
        return ToolExecutionResult(call.name, True, output)
