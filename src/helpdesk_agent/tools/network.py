"""Network diagnostics with fixed commands and bounded execution."""

from __future__ import annotations

import ipaddress
import platform
import shutil
import subprocess

from helpdesk_agent.ai.types import ToolDefinition

from .base import DiagnosticTool, ToolError
from .validators import validate_host

COMMAND_TIMEOUT_SECONDS = 12
MAX_COMMAND_OUTPUT = 4_000


def _run_fixed_command(
    arguments: list[str], timeout: float
) -> subprocess.CompletedProcess[str]:
    """Run a fixed executable with an argument list; shell execution is never used."""
    try:
        return subprocess.run(
            arguments,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ToolError("The network diagnostic timed out.") from exc
    except OSError as exc:
        raise ToolError(
            "The required network diagnostic command is unavailable."
        ) from exc


def ping(host: str) -> str:
    host = validate_host(host)
    executable = shutil.which("ping")
    if executable is None:
        raise ToolError("The ping command is not available on this system.")

    system = platform.system()
    if system == "Darwin":
        wait_args = ["-W", "1500"]  # macOS expects milliseconds.
    elif system == "Linux":
        wait_args = ["-W", "2"]  # Linux expects seconds.
    else:
        raise ToolError(f"Ping is not configured for {system}.")

    result = _run_fixed_command(
        [executable, "-c", "4", *wait_args, host],
        timeout=COMMAND_TIMEOUT_SECONDS,
    )
    output = (result.stdout + result.stderr).strip()
    if not output:
        output = f"ping exited with status {result.returncode} and no output."
    return output[:MAX_COMMAND_OUTPUT]


def dns_lookup(host: str) -> str:
    host = validate_host(host)
    # Keep lookup syntax limited to hostnames/IPs validated above.
    try:
        ipaddress.ip_address(host)
        return f"{host} is already an IP address; DNS hostname lookup was skipped."
    except ValueError:
        pass

    executable = shutil.which("dig")
    if executable is None:
        raise ToolError(
            "The 'dig' command is unavailable. Install DNS utilities or use a "
            "system that provides dig."
        )

    records: list[str] = []
    for record_type in ("A", "AAAA"):
        result = _run_fixed_command(
            [executable, "+time=2", "+tries=1", "+short", host, record_type],
            timeout=5,
        )
        if result.returncode not in (0, 1):
            detail = result.stderr.strip()[:500]
            raise ToolError(f"DNS lookup failed for {record_type}: {detail}")
        for line in result.stdout.splitlines():
            value = line.strip().rstrip(".")
            try:
                address = ipaddress.ip_address(value)
            except ValueError:
                continue
            records.append(f"{record_type}: {address}")

    if not records:
        return f"No A or AAAA records were returned for {host}."
    return f"DNS records for {host}:\n" + "\n".join(dict.fromkeys(records))


def build_network_tools() -> tuple[DiagnosticTool, ...]:
    return (
        DiagnosticTool(
            definition=ToolDefinition(
                name="ping",
                description=(
                    "Test basic network reachability to a hostname or IP address."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "host": {
                            "type": "string",
                            "description": "Hostname or IP address.",
                        }
                    },
                    "required": ["host"],
                    "additionalProperties": False,
                },
            ),
            handler=ping,
        ),
        DiagnosticTool(
            definition=ToolDefinition(
                name="dns_lookup",
                description="Resolve a hostname and return its IPv4/IPv6 DNS records.",
                parameters={
                    "type": "object",
                    "properties": {
                        "host": {
                            "type": "string",
                            "description": "Hostname to resolve.",
                        }
                    },
                    "required": ["host"],
                    "additionalProperties": False,
                },
            ),
            handler=dns_lookup,
        ),
    )
