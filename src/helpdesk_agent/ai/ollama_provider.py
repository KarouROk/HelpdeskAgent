"""Ollama HTTP adapter implementing the internal LLMProvider contract."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import httpx

from .provider import ProviderError
from .types import ChatMessage, LLMResponse, ToolCall, ToolDefinition


class OllamaProvider:
    """Translate provider-neutral objects to and from Ollama's chat API.

    Using the HTTP API directly keeps the adapter small and makes its vendor
    boundary visible: no Ollama SDK types escape this class.
    """

    def __init__(
        self,
        model: str,
        host: str = "http://localhost:11434",
        timeout: float = 120.0,
    ) -> None:
        if not model.strip():
            raise ValueError("Model name cannot be empty.")
        if timeout <= 0:
            raise ValueError("Timeout must be positive.")

        try:
            parsed_host = httpx.URL(host)
        except httpx.InvalidURL as exc:
            raise ValueError("Ollama host must be a valid HTTP(S) URL.") from exc
        if parsed_host.scheme not in {"http", "https"} or not parsed_host.host:
            raise ValueError("Ollama host must be a valid HTTP(S) URL.")
        if parsed_host.username or parsed_host.password:
            raise ValueError("Credentials must not be embedded in the Ollama URL.")

        self._model = model
        self._client = httpx.Client(base_url=host.rstrip("/"), timeout=timeout)

    def chat(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolDefinition] = (),
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [self._serialize_message(message) for message in messages],
            "stream": False,
            "think": False,
            "options": {"temperature": 0},
        }
        if tools:
            payload["tools"] = [self._serialize_tool(tool) for tool in tools]

        try:
            response = self._client.post("/api/chat", json=payload)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as exc:
            # Do not forward raw API response bodies; they can contain server details.
            raise ProviderError(
                f"Ollama returned an HTTP error ({exc.response.status_code})."
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(
                "Could not communicate with Ollama or parse its response. "
                "Confirm that Ollama is running and the configured host is reachable."
            ) from exc

        return self._parse_response(data)

    def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        self._client.close()

    @staticmethod
    def _serialize_message(message: ChatMessage) -> dict[str, Any]:
        serialized: dict[str, Any] = {
            "role": message.role,
            "content": message.content,
        }

        if message.role == "tool":
            if not message.tool_name:
                raise ProviderError("Tool-result messages require a tool name.")
            serialized["tool_name"] = message.tool_name

        if message.tool_calls:
            serialized["tool_calls"] = [
                {
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": call.arguments,
                    },
                }
                for call in message.tool_calls
            ]

        return serialized

    @staticmethod
    def _serialize_tool(tool: ToolDefinition) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            },
        }

    @staticmethod
    def _parse_response(data: Any) -> LLMResponse:
        try:
            message = data["message"]
            if not isinstance(message, Mapping):
                raise ProviderError("Ollama returned an invalid message object.")
            content = message.get("content") or ""
            raw_calls = message.get("tool_calls") or []
            if not isinstance(content, str) or not isinstance(raw_calls, list):
                raise ProviderError("Ollama returned invalid response fields.")

            normalized_calls: list[ToolCall] = []
            for raw_call in raw_calls:
                if not isinstance(raw_call, Mapping):
                    raise ProviderError("Ollama returned an invalid tool call.")
                function = raw_call.get("function")
                if not isinstance(function, Mapping):
                    raise ProviderError("Ollama returned an invalid tool function.")
                name = function.get("name")
                arguments = function.get("arguments")
                if not isinstance(name, str) or not name:
                    raise ProviderError("Ollama returned an invalid tool name.")
                if not isinstance(arguments, Mapping):
                    raise ProviderError("Ollama returned invalid tool arguments.")
                normalized_calls.append(
                    ToolCall(
                        name=name,
                        arguments=dict(arguments),
                        call_id=raw_call.get("id"),
                    )
                )

            return LLMResponse(content=content, tool_calls=tuple(normalized_calls))
        except ProviderError:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderError(
                "Ollama returned a response in an unexpected format."
            ) from exc
