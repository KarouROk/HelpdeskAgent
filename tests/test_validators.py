import pytest

from helpdesk_agent.tools.base import ToolError
from helpdesk_agent.tools.validators import validate_absolute_directory, validate_host


@pytest.mark.parametrize(
    "host", ["example.com", "localhost", "192.0.2.4", "2001:db8::1"]
)
def test_validate_host_accepts_hostname_and_ip(host):
    assert validate_host(host)


@pytest.mark.parametrize(
    "host", ["", " example.com", "example.com ", "bad;whoami", "-bad.example", "a..b"]
)
def test_validate_host_rejects_unsafe_input(host):
    with pytest.raises(ToolError):
        validate_host(host)


def test_validate_absolute_directory_returns_resolved_directory(tmp_path):
    result = validate_absolute_directory(str(tmp_path))
    assert result == tmp_path.resolve()


def test_validate_absolute_directory_rejects_relative_path():
    with pytest.raises(ToolError, match="absolute"):
        validate_absolute_directory("relative/path")


def test_validate_absolute_directory_rejects_file(tmp_path):
    file_path = tmp_path / "file.txt"
    file_path.write_text("test")
    with pytest.raises(ToolError, match="not a directory"):
        validate_absolute_directory(str(file_path))
