"""Packaging and first-run behaviour: the parts a new user hits first.

These do not touch the network. They pin the things that make the difference
between "works on my machine" and "installable": the session path per OS, the
config snippet an MCP client needs, and honest failures when an optional
dependency is missing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from vtop_mcp import browser_login, cli
from vtop_mcp.errors import ConfigError
from vtop_mcp.session import DEFAULT_DOMAIN_BASE, Session, state_dir


def test_state_dir_is_absolute_and_namespaced():
    path = state_dir()
    assert path.is_absolute()
    assert path.name == "vtop-mcp"


def test_state_dir_honours_override(monkeypatch, tmp_path):
    monkeypatch.setenv("VTOP_STATE_DIR", str(tmp_path / "custom"))
    assert state_dir() == tmp_path / "custom"


# ---------------------------------------------------------------- session
def test_session_remembers_its_campus(tmp_path):
    path = tmp_path / "session.json"
    Session(csrf="a" * 36, authorized_id="b" * 36, base_url="https://vtopcc.vit.ac.in").save(path)
    assert Session.load(path).base_url == "https://vtopcc.vit.ac.in"


def test_session_defaults_to_vellore(tmp_path):
    path = tmp_path / "session.json"
    Session(csrf="a" * 36, authorized_id="b" * 36).save(path)
    assert Session.load(path).base_url == DEFAULT_DOMAIN_BASE


# ------------------------------------------------------------- browser login
def test_browser_login_reports_availability_as_a_bool():
    assert isinstance(browser_login.available(), bool)


def test_explicit_browser_path_must_exist(monkeypatch):
    monkeypatch.setenv("VTOP_BROWSER_PATH", "/definitely/not/a/browser")
    with pytest.raises(ConfigError) as caught:
        browser_login._browser_path()
    assert "does not exist" in str(caught.value)


def test_missing_browser_path_is_optional(monkeypatch):
    monkeypatch.delenv("VTOP_BROWSER_PATH", raising=False)
    assert browser_login._browser_path() is None


# ---------------------------------------------------------------- mcp-config
def test_generic_config_is_valid_json_pointing_at_this_python(capsys):
    assert cli.main(["mcp-config"]) == 0
    payload = json.loads(capsys.readouterr().out)
    server = payload["mcpServers"]["vtop"]
    assert server["command"] == sys.executable
    assert server["args"] == ["-m", "vtop_mcp.mcp_server"]


def test_claude_config_is_the_same_shape(capsys):
    assert cli.main(["mcp-config", "--client", "claude"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "vtop" in payload["mcpServers"]


def test_dsh_config_is_yaml_for_the_bundle(capsys):
    assert cli.main(["mcp-config", "--client", "dsh"]) == 0
    out = capsys.readouterr().out
    assert "serverName: vtop" in out
    assert "transport: stdio" in out
    assert "-m" in out


# ------------------------------------------------------------------ failures
def test_status_without_a_session_is_a_clean_error(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("VTOP_STATE_DIR", str(tmp_path))
    assert cli.main(["status"]) == 1
    err = capsys.readouterr().err
    assert "No saved session" in err
    assert "vtop login" in err


def test_unknown_command_fails_loudly(capsys):
    with pytest.raises(SystemExit):
        cli.main(["not-a-command"])


# --------------------------------------------------------------- rich markup
def test_hints_with_square_brackets_survive_rendering(capsys):
    """Rich would eat "[browser]" as a markup tag and print a wrong command."""
    from vtop_mcp.cli import _die

    _die(ConfigError("needs a browser", hint='pip install "vtop-mcp[browser]"'))
    err = capsys.readouterr().err
    assert "[browser]" in err


def test_version_comes_from_the_package(capsys):
    from vtop_mcp import __version__

    with pytest.raises(SystemExit):
        cli.main(["--version"])
    assert __version__ in capsys.readouterr().out


def test_mcp_config_from_the_launcher_points_at_the_launcher(monkeypatch, tmp_path, capsys):
    """A checkout has no installed module, so -m would fail to start."""
    launcher = tmp_path / "vtop.py"
    launcher.write_text("# launcher\n")
    monkeypatch.setattr(sys, "argv", [str(launcher), "mcp-config"])
    monkeypatch.setattr(cli, "_mcp_command", cli._mcp_command)
    command, arguments = cli._mcp_command()
    assert arguments == [str(launcher), "mcp"]


def test_mcp_config_from_a_console_script_uses_the_module(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["/usr/local/bin/vtop", "mcp-config"])
    command, arguments = cli._mcp_command()
    assert arguments == ["-m", "vtop_mcp.mcp_server"]


def test_the_launcher_exists_in_the_repo():
    from pathlib import Path

    assert (Path(__file__).parent.parent / "vtop.py").is_file()
