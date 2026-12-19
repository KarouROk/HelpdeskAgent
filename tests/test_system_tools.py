import subprocess

import pytest

from helpdesk_agent.tools import system
from helpdesk_agent.tools.base import ToolError


def test_disk_usage_reports_values(monkeypatch, tmp_path):
    class Usage:
        total = 100 * 1024**3
        used = 75 * 1024**3
        free = 25 * 1024**3

    monkeypatch.setattr(system.shutil, "disk_usage", lambda _: Usage())
    result = system.disk_usage(str(tmp_path))
    assert "75.0%" in result
    assert "Available" in result


def test_disk_usage_rejects_relative_path():
    with pytest.raises(ToolError, match="absolute"):
        system.disk_usage(".")


def test_top_processes_executes_fixed_ps_command(monkeypatch):
    captured = {}

    def fake_run(arguments, **kwargs):
        captured["arguments"] = arguments
        captured.update(kwargs)
        return subprocess.CompletedProcess(
            arguments,
            0,
            stdout=(
                "  10  1  70.0  2.0  00:01 python worker\n"
                "  11  1  15.0  1.0  00:02 Finder\n"
            ),
            stderr="",
        )

    monkeypatch.setattr(system.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(system.shutil, "which", lambda _: "/bin/ps")
    monkeypatch.setattr(system.subprocess, "run", fake_run)
    result = system.top_processes(limit=2)
    assert "python worker" in result
    assert result.index("python worker") < result.index("Finder")
    assert captured["shell"] is False
    assert captured["timeout"] == 5


def test_top_processes_rejects_bad_limit():
    with pytest.raises(ToolError):
        system.top_processes(limit=99)
