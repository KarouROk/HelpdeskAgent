"""Provider contract and provider-independent errors."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from .types import ChatMessage, LLMResponse, ToolDefinition


class ProviderError(RuntimeError):
    """Raised when an LLM provider cannot complete or parse a request."""


@runtime_checkable
class LLMProvider(Protocol):
    """Structural contract implemented by every LLM provider adapter."""

    def chat(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolDefinition] = (),
    ) -> LLMResponse:
        """Send a conversation and optional tools, returning normalized data."""
        ...
