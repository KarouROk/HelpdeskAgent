"""Read-only disk and process diagnostics."""

from __future__ import annotations

import platform
import shutil
import subprocess

from helpdesk_agent.ai.types import ToolDefinition

from .base import DiagnosticTool, ToolError
from .validators import validate_absolute_directory


def disk_usage(path: str = "/") -> str:
    directory = validate_absolute_directory(path)
    try:
        usage = shutil.disk_usage(directory)
    except OSError as exc:
        raise ToolError("Disk usage could not be read for that directory.") from exc

    used_percent = (usage.used / usage.total * 100) if usage.total else 0.0
    gib = 1024**3
    return (
        f"Filesystem path: {directory}\n"
        f"Total: {usage.total / gib:.2f} GiB\n"
        f"Used: {usage.used / gib:.2f} GiB ({used_percent:.1f}%)\n"
        f"Available: {usage.free / gib:.2f} GiB"
    )


def top_processes(limit: int = 10) -> str:
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 20:
        raise ToolError("Process limit must be an integer between 1 and 20.")

    if platform.system() not in {"Darwin", "Linux"}:
        raise ToolError(
            f"Process inspection is not configured for {platform.system()}."
        )
    executable = shutil.which("ps")
    if executable is None:
        raise ToolError("The ps command is unavailable.")

    try:
        result = subprocess.run(
            [executable, "-Ao", "pid=,ppid=,%cpu=,%mem=,etime=,comm="],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ToolError("Process inspection timed out.") from exc
    except OSError as exc:
        raise ToolError("Could not execute the process inspection command.") from exc

    if result.returncode != 0:
        raise ToolError("The operating system could not provide process information.")

    entries: list[tuple[float, str]] = []
    for line in result.stdout.splitlines():
        parts = line.split(None, 5)
        if len(parts) < 6:
            continue
        pid, ppid, cpu_text, mem_text, elapsed, command = parts
        try:
            cpu = float(cpu_text)
            memory = float(mem_text)
        except ValueError:
            continue
        entries.append(
            (
                cpu,
                f"PID {pid} | PPID {ppid} | CPU {cpu:.1f}% | MEM {memory:.1f}% | "
                f"ELAPSED {elapsed} | {command}",
            )
        )

    entries.sort(key=lambda item: item[0], reverse=True)
    if not entries:
        return "The operating system returned no process records."
    return "Top processes by CPU usage:\n" + "\n".join(
        line for _, line in entries[:limit]
    )


def build_system_tools() -> tuple[DiagnosticTool, ...]:
    return (
        DiagnosticTool(
            definition=ToolDefinition(
                name="disk_usage",
                description=(
                    "Read total, used, and available disk space for a directory."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Absolute directory path; defaults to '/'.",
                        }
                    },
                    "additionalProperties": False,
                },
            ),
            handler=disk_usage,
        ),
        DiagnosticTool(
            definition=ToolDefinition(
                name="top_processes",
                description=(
                    "List a bounded number of running processes, ordered by CPU usage."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "limit": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 20,
                            "description": "Maximum number of process records (1-20).",
                        }
                    },
                    "additionalProperties": False,
                },
            ),
            handler=top_processes,
        ),
    )
