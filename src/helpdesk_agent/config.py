"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_MODEL = "qwen3:4b-instruct"
DEFAULT_OLLAMA_HOST = "http://localhost:11434"
MAX_AGENT_ITERATIONS = 8


@dataclass(frozen=True, slots=True)
class Settings:
    model: str = DEFAULT_MODEL
    ollama_host: str = DEFAULT_OLLAMA_HOST

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(
            model=os.getenv("HELPDESK_MODEL", DEFAULT_MODEL).strip(),
            ollama_host=os.getenv(
                "HELPDESK_OLLAMA_HOST", DEFAULT_OLLAMA_HOST
            ).strip(),
        )
