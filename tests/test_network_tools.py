import subprocess

import pytest

from helpdesk_agent.tools import network
from helpdesk_agent.tools.base import ToolError


def test_ping_uses_fixed_argument_list_and_no_shell(monkeypatch):
    captured = {}

    def fake_run(arguments, **kwargs):
        captured["arguments"] = arguments
        captured.update(kwargs)
        return subprocess.CompletedProcess(
            arguments, 0, stdout="4 packets transmitted", stderr=""
        )

    monkeypatch.setattr(network.shutil, "which", lambda _: "/sbin/ping")
    monkeypatch.setattr(network.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(network.subprocess, "run", fake_run)
    output = network.ping("example.com")

    assert "4 packets" in output
    assert captured["arguments"] == [
        "/sbin/ping",
        "-c",
        "4",
        "-W",
        "1500",
        "example.com",
    ]
    assert captured["shell"] is False
    assert captured["timeout"] == network.COMMAND_TIMEOUT_SECONDS


def test_ping_rejects_command_injection(monkeypatch):
    monkeypatch.setattr(network.shutil, "which", lambda _: "/sbin/ping")
    with pytest.raises(ToolError):
        network.ping("example.com;whoami")


def test_ping_timeout_is_reported(monkeypatch):
    def fake_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 1)

    monkeypatch.setattr(network.shutil, "which", lambda _: "/sbin/ping")
    monkeypatch.setattr(network.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(network.subprocess, "run", fake_run)
    with pytest.raises(ToolError, match="timed out"):
        network.ping("example.com")


def test_dns_lookup_uses_dig_for_both_record_types(monkeypatch):
    calls = []

    def fake_run(arguments, **kwargs):
        calls.append(arguments)
        record = "203.0.113.7\n" if arguments[-1] == "A" else "2001:db8::7\n"
        return subprocess.CompletedProcess(arguments, 0, stdout=record, stderr="")

    monkeypatch.setattr(network.shutil, "which", lambda _: "/usr/bin/dig")
    monkeypatch.setattr(network.subprocess, "run", fake_run)
    result = network.dns_lookup("example.com")
    assert "203.0.113.7" in result
    assert "2001:db8::7" in result
    assert [call[-1] for call in calls] == ["A", "AAAA"]
    assert all("example.com" in call for call in calls)


def test_dns_lookup_skips_ip_address(monkeypatch):
    monkeypatch.setattr(network.shutil, "which", lambda _: None)
    assert "already an IP" in network.dns_lookup("192.0.2.1")
