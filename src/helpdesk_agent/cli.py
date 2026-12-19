"""Command-line interface for HelpdeskAgent."""

from __future__ import annotations

import argparse
import json
import sys

from helpdesk_agent.ai.agent import Agent
from helpdesk_agent.ai.ollama_provider import OllamaProvider
from helpdesk_agent.ai.provider import ProviderError
from helpdesk_agent.config import Settings
from helpdesk_agent.security.permissions import PermissionPolicy
from helpdesk_agent.tools.base import ToolDispatcher
from helpdesk_agent.tools.registry import build_default_registry


class InteractiveConfirmation:
    """Require explicit approval for system-modifying actions."""

    def confirm(self, action: str, parameters: dict[str, object]) -> bool:
        print("\nSYSTEM-MODIFYING ACTION REQUESTED")
        print(f"Action: {action}")
        print("Parameters:")
        print(json.dumps(parameters, indent=2, ensure_ascii=False))

        answer = input("Approve this exact action? [y/N]: ").strip().lower()
        return answer == "y"


def _build_parser() -> argparse.ArgumentParser:
    settings = Settings.from_environment()

    parser = argparse.ArgumentParser(
        prog="helpdesk-agent",
        description="AI-assisted IT diagnostics from your terminal.",
    )

    parser.add_argument(
        "prompt",
        nargs="*",
        help="Describe the IT problem you want to diagnose.",
    )

    parser.add_argument("--model", default=settings.model)
    parser.add_argument("--host", default=settings.ollama_host)

    parser.add_argument(
        "--list-tools",
        action="store_true",
        help="List registered diagnostic tools.",
    )

    return parser


def _interactive_session(agent: Agent) -> None:
    """Keep the conversation open until the user exits."""

    print("\nHelpdeskAgent interactive mode")
    print("Ask a question or provide more information at any time.")
    print("Commands: /reset (new conversation), /exit (quit)\n")

    while True:
        try:
            try:
                user_input = input("You: ").strip()
            except EOFError:
                # Ctrl-D ends the session like /exit.
                print("\nGoodbye!")
                break

            if not user_input:
                continue

            if user_input.lower() in {"/exit", "/quit"}:
                print("Goodbye!")
                break

            if user_input.lower() == "/reset":
                agent.reset()
                print("Conversation history cleared.\n")
                continue

            response = agent.run(user_input)
            print(f"\nHelpdeskAgent: {response}\n")

        except ProviderError as exc:
            print(f"\nAI provider error: {exc}\n")
            print("Check that Ollama is running and your model is installed.\n")

        except ValueError as exc:
            print(f"\nInvalid input: {exc}\n")


def main(argv: list[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)

    registry = build_default_registry()

    if args.list_tools:
        print("Registered read-only diagnostic tools:")
        for definition in registry.definitions():
            print(f"  {definition.name}: {definition.description}")
        return

    if not args.model.strip():
        parser.error("--model cannot be empty.")

    try:
        provider = OllamaProvider(model=args.model, host=args.host)
    except ValueError as exc:
        parser.error(str(exc))

    policy = PermissionPolicy(InteractiveConfirmation())
    dispatcher = ToolDispatcher(registry, permission_policy=policy)
    agent = Agent(provider, registry, dispatcher)

    try:
        print("HelpdeskAgent — AI-assisted diagnostics")
        print("Diagnostic tools are read-only by default.")

        prompt = " ".join(args.prompt).strip()

        if prompt:
            # One-shot mode: execute a single request and exit.
            print(f"\nHelpdeskAgent: {agent.run(prompt)}")
        else:
            # Interactive mode: preserve context across messages.
            _interactive_session(agent)

    except ProviderError as exc:
        print(f"AI provider error: {exc}", file=sys.stderr)
        print(
            "Check that Ollama is installed, running, and has the requested model.",
            file=sys.stderr,
        )
        raise SystemExit(2) from exc

    except ValueError as exc:
        # Invalid one-shot input, such as a prompt over the length limit.
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc

    except KeyboardInterrupt:
        print("\n\nDiagnostic session cancelled.")

    finally:
        provider.close()


if __name__ == "__main__":
    main()
