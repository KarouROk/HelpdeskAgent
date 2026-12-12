"""Provider-neutral data structures used by the AI layer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, TypeAlias

MessageRole: TypeAlias = Literal["system", "user", "assistant", "tool"]
JsonObject: TypeAlias = dict[str, Any]


@dataclass(frozen=True, slots=True)
class ToolCall:
    """A tool invocation requested by an LLM, not an execution result."""

    name: str
    arguments: JsonObject
    call_id: str | None = None


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """A single message in the provider-neutral conversation history."""

    role: MessageRole
    content: str = ""
    tool_name: str | None = None
    tool_calls: tuple[ToolCall, ...] = field(default_factory=tuple)
    tool_call_id: str | None = None


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    """A function description and JSON Schema exposed to an LLM."""

    name: str
    description: str
    parameters: JsonObject


@dataclass(frozen=True, slots=True)
class LLMResponse:
    """Normalized response returned by any LLM provider adapter."""

    content: str = ""
    tool_calls: tuple[ToolCall, ...] = field(default_factory=tuple)
