"""Bounded log inspection restricted to explicit directories."""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path

from helpdesk_agent.ai.types import ToolDefinition

from .base import DiagnosticTool, ToolError

DEFAULT_LOG_ROOTS = (
    Path("/var/log"),
    Path("/Library/Logs"),
    Path.home() / "Library" / "Logs",
)
MAX_LOG_BYTES = 64 * 1024
MAX_LOG_LINES = 100
_SECRET_PATTERNS = (
    re.compile(
        r"(?i)\b(api[_-]?key|access[_-]?token|password|passwd|secret)\b"
        r"(\s*[:=]\s*)[^\s,;]+"
    ),
    re.compile(r"(?i)(authorization\s*:\s*bearer\s+)[A-Za-z0-9._~+/=-]+"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
)


def _redact(text: str) -> str:
    text = _SECRET_PATTERNS[0].sub(r"\1\2[REDACTED]", text)
    text = _SECRET_PATTERNS[1].sub(r"\1[REDACTED]", text)
    return _SECRET_PATTERNS[2].sub("[REDACTED_AWS_KEY]", text)


def read_log_file(
    path: str,
    lines: int = 30,
    log_roots: tuple[Path, ...] = DEFAULT_LOG_ROOTS,
) -> str:
    if not isinstance(path, str) or not path:
        raise ToolError("A log file path is required.")
    if (
        not isinstance(lines, int)
        or isinstance(lines, bool)
        or not 1 <= lines <= MAX_LOG_LINES
    ):
        raise ToolError(f"Line count must be between 1 and {MAX_LOG_LINES}.")

    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        raise ToolError("Log path must be absolute.")

    try:
        resolved = candidate.resolve(strict=True)
        resolved_roots = [
            root.expanduser().resolve(strict=True)
            for root in log_roots
            if root.exists()
        ]
    except (OSError, RuntimeError) as exc:
        raise ToolError("Log path does not exist or cannot be resolved.") from exc

    if not any(resolved == root or root in resolved.parents for root in resolved_roots):
        raise ToolError("Log path is outside the configured allowlisted directories.")

    # O_NOFOLLOW rejects a final-component symlink if the filesystem changes
    # between path resolution and opening. O_NONBLOCK avoids hanging on FIFOs.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        descriptor = os.open(resolved, flags)
    except OSError as exc:
        raise ToolError("Log file could not be opened safely.") from exc

    try:
        file_stat = os.fstat(descriptor)
        if not stat.S_ISREG(file_stat.st_mode):
            raise ToolError("Only regular log files can be inspected.")
        os.lseek(descriptor, max(0, file_stat.st_size - MAX_LOG_BYTES), os.SEEK_SET)
        chunks: list[bytes] = []
        remaining = MAX_LOG_BYTES
        while remaining > 0:
            chunk = os.read(descriptor, min(8_192, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
    except OSError as exc:
        raise ToolError("Log file could not be read.") from exc
    finally:
        os.close(descriptor)

    raw_text = b"".join(chunks).decode("utf-8", errors="replace")
    selected_lines = raw_text.splitlines()[-lines:]
    sanitized = _redact("\n".join(selected_lines))
    if not sanitized.strip():
        return f"No text log content was found in {resolved.name}."
    prefix = (
        "[Earlier content omitted; showing bounded tail.]\n"
        if file_stat.st_size > MAX_LOG_BYTES
        else ""
    )
    return f"Log file: {resolved.name}\n{prefix}{sanitized}"


def build_log_tool(log_roots: tuple[Path, ...] = DEFAULT_LOG_ROOTS) -> DiagnosticTool:
    # Capture configured roots rather than accepting an allowlist from the model.
    return DiagnosticTool(
        definition=ToolDefinition(
            name="read_log",
            description=(
                "Read a bounded tail of a log file inside approved log directories. "
                "Allowed roots are /var/log, /Library/Logs, and ~/Library/Logs."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Absolute path to an allowlisted log file.",
                    },
                    "lines": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": MAX_LOG_LINES,
                        "description": "Number of trailing lines to return (1-100).",
                    },
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        ),
        handler=lambda path, lines=30: read_log_file(path, lines, log_roots),
    )
