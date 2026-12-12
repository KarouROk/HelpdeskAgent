import pytest

from helpdesk_agent.tools.base import ToolError
from helpdesk_agent.tools.logs import read_log_file


def test_read_log_file_reads_bounded_tail_and_redacts_secrets(tmp_path):
    root = tmp_path / "logs"
    root.mkdir()
    log_file = root / "system.log"
    log_file.write_text("startup complete\npassword=supersecret\nservice ready\n")

    result = read_log_file(str(log_file), lines=3, log_roots=(root,))
    assert "startup complete" in result
    assert "password=[REDACTED]" in result
    assert "supersecret" not in result


def test_read_log_file_rejects_path_outside_allowlist(tmp_path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside.log"
    outside.write_text("private")
    with pytest.raises(ToolError, match="allowlisted"):
        read_log_file(str(outside), log_roots=(allowed,))


def test_read_log_file_rejects_symlink_escape(tmp_path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside.log"
    outside.write_text("private")
    link = allowed / "linked.log"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("symlinks are unavailable on this platform")
    with pytest.raises(ToolError, match="allowlisted"):
        read_log_file(str(link), log_roots=(allowed,))


def test_read_log_file_requires_regular_file(tmp_path):
    root = tmp_path / "logs"
    root.mkdir()
    directory = root / "folder.log"
    directory.mkdir()
    with pytest.raises(ToolError):
        read_log_file(str(directory), log_roots=(root,))


def test_read_log_file_rejects_invalid_line_count(tmp_path):
    root = tmp_path / "logs"
    root.mkdir()
    file_path = root / "system.log"
    file_path.write_text("line")
    with pytest.raises(ToolError):
        read_log_file(str(file_path), lines=101, log_roots=(root,))
