from helpdesk_agent.ai.types import ToolCall, ToolDefinition
from helpdesk_agent.security.permissions import PermissionLevel, PermissionPolicy
from helpdesk_agent.tools.base import DiagnosticTool, ToolDispatcher, ToolRegistry


def make_tool(name="say_hello", permission=PermissionLevel.READ_ONLY):
    return DiagnosticTool(
        definition=ToolDefinition(
            name=name,
            description="Return a greeting.",
            parameters={
                "type": "object",
                "properties": {"name": {"type": "string"}},
                "required": ["name"],
                "additionalProperties": False,
            },
        ),
        handler=lambda name: f"Hello {name}",
        permission=permission,
    )


def test_dispatcher_executes_registered_valid_tool():
    registry = ToolRegistry()
    registry.register(make_tool())
    result = ToolDispatcher(registry).execute(
        ToolCall(name="say_hello", arguments={"name": "Ada"})
    )
    assert result.success is True
    assert result.output == "Hello Ada"


def test_dispatcher_rejects_unknown_tool():
    result = ToolDispatcher(ToolRegistry()).execute(
        ToolCall(name="run_shell", arguments={"command": "whoami"})
    )
    assert result.success is False
    assert "not registered" in result.output


def test_dispatcher_rejects_invalid_arguments_without_execution():
    registry = ToolRegistry()
    registry.register(make_tool())
    result = ToolDispatcher(registry).execute(
        ToolCall(name="say_hello", arguments={"name": "Ada", "extra": True})
    )
    assert result.success is False
    assert result.output.startswith("Rejected")


def test_dispatcher_rejects_missing_required_argument():
    registry = ToolRegistry()
    registry.register(make_tool())
    result = ToolDispatcher(registry).execute(ToolCall(name="say_hello", arguments={}))
    assert result.success is False


def test_duplicate_tool_registration_is_rejected():
    registry = ToolRegistry()
    registry.register(make_tool())
    try:
        registry.register(make_tool())
    except ValueError as exc:
        assert "already registered" in str(exc)
    else:
        raise AssertionError("duplicate tool registration should fail")


def test_modifying_tool_is_denied_without_confirmation():
    registry = ToolRegistry()
    registry.register(make_tool(permission=PermissionLevel.MODIFIES_SYSTEM))
    result = ToolDispatcher(registry).execute(
        ToolCall(name="say_hello", arguments={"name": "Ada"})
    )
    assert result.success is False
    assert "No system changes" in result.output


def test_modifying_tool_requires_and_obeys_explicit_confirmation():
    class Approver:
        def confirm(self, action, parameters):
            return action == "say_hello" and parameters == {"name": "Ada"}

    registry = ToolRegistry()
    registry.register(make_tool(permission=PermissionLevel.MODIFIES_SYSTEM))
    result = ToolDispatcher(
        registry,
        permission_policy=PermissionPolicy(Approver()),
    ).execute(ToolCall(name="say_hello", arguments={"name": "Ada"}))
    assert result.success is True


def test_output_is_bounded():
    registry = ToolRegistry()
    tool = DiagnosticTool(
        definition=ToolDefinition(
            name="long_output",
            description="Long output.",
            parameters={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        ),
        handler=lambda: "x" * 100,
    )
    registry.register(tool)
    result = ToolDispatcher(registry, max_output_chars=10).execute(
        ToolCall(name="long_output", arguments={})
    )
    assert len(result.output) > 10
    assert result.output.endswith("[Output truncated.]")


def test_confirmation_failure_fails_closed():
    class BrokenConfirmer:
        def confirm(self, action, parameters):
            raise EOFError("stdin is unavailable")

    registry = ToolRegistry()
    registry.register(make_tool(permission=PermissionLevel.MODIFIES_SYSTEM))
    result = ToolDispatcher(
        registry,
        permission_policy=PermissionPolicy(BrokenConfirmer()),
    ).execute(ToolCall(name="say_hello", arguments={"name": "Ada"}))
    assert result.success is False
    assert "No system changes" in result.output
