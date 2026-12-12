
"""Bounded tool-calling loop with persistent conversation history."""

from __future__ import annotations

import json

from helpdesk_agent.config import MAX_AGENT_ITERATIONS
from helpdesk_agent.tools.base import ToolDispatcher, ToolRegistry

from .prompt import SYSTEM_PROMPT
from .provider import LLMProvider
from .types import ChatMessage, ToolCall

MAX_TOOL_CALLS_PER_TURN = 5
MAX_TOTAL_TOOL_OUTPUT_CHARS = 24_000


class Agent:
    """Coordinate LLM requests and validated tool execution."""

    def __init__(
        self,
        provider: LLMProvider,
        registry: ToolRegistry,
        dispatcher: ToolDispatcher,
        max_iterations: int = MAX_AGENT_ITERATIONS,
    ) -> None:
        if not 1 <= max_iterations <= MAX_AGENT_ITERATIONS:
            raise ValueError(
                f"max_iterations must be between 1 and {MAX_AGENT_ITERATIONS}."
            )

        self._provider = provider
        self._registry = registry
        self._dispatcher = dispatcher
        self._max_iterations = max_iterations

        # Keep the conversation alive across multiple user messages.
        self._messages: list[ChatMessage] = [
            ChatMessage(role="system", content=SYSTEM_PROMPT)
        ]

    def reset(self) -> None:
        """Start a fresh conversation without recreating the agent."""
        self._messages = [
            ChatMessage(role="system", content=SYSTEM_PROMPT)
        ]

    def run(self, user_input: str) -> str:
        """Process a message while preserving previous conversation context."""
        normalized_input = user_input.strip()

        if not normalized_input:
            raise ValueError("User input cannot be empty.")

        if len(normalized_input) > 4_000:
            raise ValueError("User input is too long (maximum 4,000 characters).")

        self._messages.append(
            ChatMessage(role="user", content=normalized_input)
        )

        total_tool_output_chars = 0

        for _ in range(self._max_iterations):
            response = self._provider.chat(
                messages=self._messages,
                tools=self._registry.definitions(),
            )

            self._messages.append(
                ChatMessage(
                    role="assistant",
                    content=response.content,
                    tool_calls=response.tool_calls,
                )
            )

            if not response.tool_calls:
                return (
                    response.content.strip()
                    or "The model returned an empty response."
                )

            if len(response.tool_calls) > MAX_TOOL_CALLS_PER_TURN:
                for call in response.tool_calls:
                    self._messages.append(
                        self._tool_result_message(
                            call,
                            success=False,
                            output=(
                                "Rejected: too many tools requested in one turn. "
                                "No tool was executed."
                            ),
                        )
                    )
                continue

            for call in response.tool_calls:
                if total_tool_output_chars >= MAX_TOTAL_TOOL_OUTPUT_CHARS:
                    result_success = False
                    result_output = (
                        "Rejected: diagnostic output budget reached. "
                        "No further tool was executed."
                    )
                else:
                    result = self._dispatcher.execute(call)
                    remaining = (
                        MAX_TOTAL_TOOL_OUTPUT_CHARS - total_tool_output_chars
                    )
                    result_success = result.success
                    result_output = result.output[:remaining]

                    if len(result.output) > remaining:
                        result_output += (
                            "\n[Diagnostic output budget reached; truncated.]"
                        )

                    total_tool_output_chars += len(result_output)

                self._messages.append(
                    self._tool_result_message(
                        call,
                        success=result_success,
                        output=result_output,
                    )
                )

        return (
            "I reached the maximum diagnostic reasoning limit (8 iterations). "
            "Some checks may have completed, but I cannot safely continue. "
            "Please review the results or narrow your request."
        )

    @staticmethod
    def _tool_result_message(
        call: ToolCall,
        success: bool,
        output: str,
    ) -> ChatMessage:
        result_content = json.dumps(
            {
                "tool": call.name,
                "success": success,
                "output": output,
            },
            ensure_ascii=False,
        )

        return ChatMessage(
            role="tool",
            content=result_content,
            tool_name=call.name,
            tool_call_id=call.call_id,
        )
