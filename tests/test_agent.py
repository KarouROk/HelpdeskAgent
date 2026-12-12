from helpdesk_agent.ai.agent import Agent
from helpdesk_agent.ai.types import LLMResponse, ToolCall, ToolDefinition
from helpdesk_agent.tools.base import DiagnosticTool, ToolDispatcher, ToolRegistry


class FakeProvider:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def chat(self, messages, tools=()):
        self.requests.append((messages, tools))
        return next(self.responses)


def make_registry():
    registry = ToolRegistry()
    registry.register(
        DiagnosticTool(
            definition=ToolDefinition(
                name="echo_check",
                description="Return a test value.",
                parameters={
                    "type": "object",
                    "properties": {"value": {"type": "string"}},
                    "required": ["value"],
                    "additionalProperties": False,
                },
            ),
            handler=lambda value: f"checked:{value}",
        )
    )
    return registry


def test_agent_returns_plain_text_response():
    registry = make_registry()
    provider = FakeProvider([LLMResponse(content="Everything looks normal.")])
    agent = Agent(provider, registry, ToolDispatcher(registry))
    assert agent.run("Check my machine") == "Everything looks normal."


def test_agent_executes_tool_then_sends_result_back_to_provider():
    registry = make_registry()
    provider = FakeProvider(
        [
            LLMResponse(
                tool_calls=(ToolCall("echo_check", {"value": "disk"}),)
            ),
            LLMResponse(content="The check completed: checked:disk."),
        ]
    )
    agent = Agent(provider, registry, ToolDispatcher(registry))
    result = agent.run("Check disk")
    assert result == "The check completed: checked:disk."
    second_messages, _ = provider.requests[1]
    assert any(message.role == "tool" and "checked:disk" in message.content for message in second_messages)


def test_agent_rejects_model_tool_calls_not_in_registry():
    registry = make_registry()
    provider = FakeProvider(
        [
            LLMResponse(tool_calls=(ToolCall("run_shell", {"cmd": "id"}),)),
            LLMResponse(content="That request was rejected."),
        ]
    )
    result = Agent(provider, registry, ToolDispatcher(registry)).run("Do something")
    assert result == "That request was rejected."
    tool_messages = [
        message
        for message in provider.requests[1][0]
        if message.role == "tool"
    ]
    assert "not registered" in tool_messages[0].content


def test_agent_stops_at_configured_iteration_limit():
    registry = make_registry()
    provider = FakeProvider(
        [LLMResponse(tool_calls=(ToolCall("echo_check", {"value": "x"}),))]
        * 2
    )
    agent = Agent(provider, registry, ToolDispatcher(registry), max_iterations=2)
    result = agent.run("Repeat check")
    assert "maximum diagnostic reasoning limit" in result
    assert len(provider.requests) == 2


def test_agent_rejects_more_than_eight_iterations():
    registry = make_registry()
    provider = FakeProvider([])
    try:
        Agent(provider, registry, ToolDispatcher(registry), max_iterations=9)
    except ValueError:
        pass
    else:
        raise AssertionError("iteration limit should be enforced")


def test_agent_enforces_total_tool_output_budget():
    executions = {"count": 0}

    def large_output(value):
        executions["count"] += 1
        return "x" * 8_000

    registry = ToolRegistry()
    registry.register(
        DiagnosticTool(
            definition=ToolDefinition(
                name="large_output",
                description="Return bounded test content.",
                parameters={
                    "type": "object",
                    "properties": {"value": {"type": "string"}},
                    "required": ["value"],
                    "additionalProperties": False,
                },
            ),
            handler=large_output,
        )
    )
    calls = tuple(
        ToolCall("large_output", {"value": str(index)})
        for index in range(5)
    )
    provider = FakeProvider(
        [LLMResponse(tool_calls=calls), LLMResponse(content="Finished with bounded output.")]
    )
    result = Agent(provider, registry, ToolDispatcher(registry)).run("Run checks")
    assert result == "Finished with bounded output."
    assert executions["count"] == 3
