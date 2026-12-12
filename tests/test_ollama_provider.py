import json

import httpx

from helpdesk_agent.ai.ollama_provider import OllamaProvider
from helpdesk_agent.ai.types import ChatMessage, ToolCall, ToolDefinition


def test_ollama_adapter_serializes_internal_messages_and_tool_schemas():
    captured = {}

    def handler(request):
        captured.update(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "Ready."}})

    provider = OllamaProvider("qwen3:4b-instruct")
    provider._client.close()
    provider._client = httpx.Client(
        base_url="http://ollama.test",
        transport=httpx.MockTransport(handler),
    )
    response = provider.chat(
        messages=[ChatMessage(role="user", content="Hello")],
        tools=[
            ToolDefinition(
                name="ping",
                description="Test connectivity",
                parameters={"type": "object", "properties": {}},
            )
        ],
    )
    provider.close()
    assert response.content == "Ready."
    assert captured["messages"][0] == {"role": "user", "content": "Hello"}
    assert captured["tools"][0]["function"]["name"] == "ping"
    assert captured["stream"] is False


def test_ollama_adapter_normalizes_tool_calls():
    fake_response = {
        "message": {
            "content": "",
            "tool_calls": [
                {
                    "function": {
                        "name": "disk_usage",
                        "arguments": {"path": "/"},
                    }
                }
            ],
        }
    }
    response = OllamaProvider._parse_response(fake_response)
    assert response.tool_calls == (ToolCall("disk_usage", {"path": "/"}),)


def test_ollama_adapter_serializes_tool_result_name():
    serialized = OllamaProvider._serialize_message(
        ChatMessage(role="tool", content="done", tool_name="ping")
    )
    assert serialized == {"role": "tool", "content": "done", "tool_name": "ping"}
