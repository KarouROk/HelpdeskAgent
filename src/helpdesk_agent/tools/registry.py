"""Construction of the default explicitly registered diagnostic tools."""

from pathlib import Path

from .base import ToolRegistry
from .logs import DEFAULT_LOG_ROOTS, build_log_tool
from .network import build_network_tools
from .system import build_system_tools


def build_default_registry(
    log_roots: tuple[Path, ...] = DEFAULT_LOG_ROOTS,
) -> ToolRegistry:
    registry = ToolRegistry()
    for tool in (
        *build_network_tools(),
        *build_system_tools(),
        build_log_tool(log_roots),
    ):
        registry.register(tool)
    return registry
