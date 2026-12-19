# HelpdeskAgent

HelpdeskAgent is a small AI-powered IT support assistant that runs in the terminal. Describe an issue, such as a slow connection or a nearly full disk, and it chooses useful checks, gathers information, and explains what it finds.

It currently uses a local Ollama model (Qwen3) and is designed so another LLM provider can be added without changing the agent itself.

## What it can check

- **Network:** ping a host and look up DNS records.
- **System:** check disk space and list CPU-heavy processes.
- **Logs:** inspect a limited number of lines from approved log locations.

## How it works

The model suggests which diagnostic tool to use. HelpdeskAgent checks that the tool is registered, validates its arguments, and applies the permission policy before running it. The model never runs shell commands directly.

The current tools are read-only. Any future action that changes the system must go through an explicit confirmation step, which defaults to **No**.

## Requirements

- Python 3.11 or newer
- [`uv`](https://docs.astral.sh/uv/)
- [Ollama](https://ollama.com/download)
- The `dig` command for DNS lookups

## Setup

```bash
# Install dependencies
uv sync --extra dev

# Download the default model
ollama pull qwen3:4b-instruct
```

Make sure Ollama is running, then try:

```bash
uv run helpdesk-agent --list-tools
uv run helpdesk-agent "My internet is slow"
```
### Interactive CLI
```bash
uv run helpdesk-agent
```
- Persistent conversation history across multiple messages.
- Interactive follow-up questions without restarting the agent.
- `/reset` to start a new conversation.
- `/exit` or `/quit` (or Ctrl-D) to close the session.
- One-shot and interactive execution modes.

Other examples:

```bash
uv run helpdesk-agent "Is my startup disk nearly full?"
uv run helpdesk-agent "Which processes are using the most CPU?"
uv run helpdesk-agent "Look up DNS records for example.com"
```

To use a different model already installed in Ollama:

```bash
uv run helpdesk-agent --model qwen3:4b "Check my network connection"
```

## Configuration

The default model is `qwen3:4b-instruct`. You can override it with environment variables:

```bash
export HELPDESK_MODEL="qwen3:4b-instruct"
export HELPDESK_OLLAMA_HOST="http://localhost:11434"
```

See `.env.example` for the available settings. The application does not load `.env` automatically; export the variables in your shell.

## Development

Run the tests:

```bash
uv run pytest
```

Run the linter and formatter checks:

```bash
uv run ruff check .
uv run ruff format --check .
```

The tests mock the model and system-command boundaries, so they do not need a running Ollama instance or a working external network connection.

## Safety notes

- Only registered diagnostic tools can be requested.
- Tool arguments are validated by the application, not trusted just because the model supplied them.
- System commands use fixed argument lists and timeouts; arbitrary shell commands are not accepted.
- Log access is restricted to approved directories and output is limited. Redaction is best-effort, so logs may still contain sensitive information.
- Network checks contact the host or DNS service you ask to inspect.

The project currently focuses on macOS. Some network and process checks also support Linux, but command availability and output may differ.
