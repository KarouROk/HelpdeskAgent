"""Strict input validation shared by diagnostic tools."""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path

from .base import ToolError

_HOST_LABEL = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")


def validate_host(value: str) -> str:
    """Accept an IP address or conservative ASCII hostname, never a CLI fragment."""
    if not isinstance(value, str) or not value or value != value.strip():
        raise ToolError("Host must be a non-empty hostname or IP address.")
    if len(value) > 253 or any(char.isspace() for char in value):
        raise ToolError("Host is invalid or too long.")

    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        pass

    hostname = value[:-1] if value.endswith(".") else value
    labels = hostname.split(".")
    if not labels or any(not _HOST_LABEL.fullmatch(label) for label in labels):
        raise ToolError("Host must be a valid hostname or IP address.")
    return hostname


def validate_absolute_directory(value: str) -> Path:
    if not isinstance(value, str) or not value:
        raise ToolError("Path must be a non-empty absolute directory path.")
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        raise ToolError("Path must be absolute.")
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ToolError("Directory does not exist or cannot be accessed.") from exc
    if not resolved.is_dir():
        raise ToolError("Path is not a directory.")
    return resolved
