"""Session persistence: round-trip, atomicity, permissions, malformed input."""

from __future__ import annotations

import json
import os
import stat

import pytest

from vtop_mcp.errors import ConfigError, SessionMissing
from vtop_mcp.session import Cookie, Session, state_dir


def _session() -> Session:
    return Session(
        csrf="11111111-2222-3333-4444-555555555555",
        authorized_id="9f8e7d6c-5b4a-3210-9876-543210fedcba",
        cookies=[Cookie(name="JSESSIONID", value="ABC123def456")],
        username="21BCE0000",
    )


def test_round_trip(tmp_path):
    path = tmp_path / "session.json"
    _session().save(path)
    loaded = Session.load(path)
    assert loaded.csrf == _session().csrf
    assert loaded.authorized_id == _session().authorized_id
    assert loaded.username == "21BCE0000"
    assert [cookie.name for cookie in loaded.cookies] == ["JSESSIONID"]


def test_file_is_private_and_dir_is_locked_down(tmp_path):
    path = tmp_path / "state" / "session.json"
    Session(csrf="a" * 36, authorized_id="b" * 36).save(path)
    file_mode = stat.S_IMODE(os.stat(path).st_mode)
    dir_mode = stat.S_IMODE(os.stat(path.parent).st_mode)
    assert file_mode == 0o600
    assert dir_mode == 0o700


def test_loosened_file_is_tightened_on_load(tmp_path):
    path = tmp_path / "session.json"
    _session().save(path)
    os.chmod(path, 0o644)
    Session.load(path)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_no_temp_file_left_behind(tmp_path):
    path = tmp_path / "session.json"
    _session().save(path)
    assert [p.name for p in tmp_path.iterdir()] == ["session.json"]


def test_missing_file(tmp_path):
    with pytest.raises(SessionMissing):
        Session.load(tmp_path / "nope.json")


def test_malformed_json(tmp_path):
    path = tmp_path / "session.json"
    path.write_text("{not json")
    with pytest.raises(ConfigError):
        Session.load(path)


def test_missing_fields(tmp_path):
    path = tmp_path / "session.json"
    path.write_text(json.dumps({"version": 1, "csrf": "x"}))
    with pytest.raises(ConfigError):
        Session.load(path)


def test_delete(tmp_path):
    path = tmp_path / "session.json"
    _session().save(path)
    assert Session.delete(path) is True
    assert Session.delete(path) is False


def test_state_dir_override(monkeypatch, tmp_path):
    monkeypatch.setenv("VTOP_STATE_DIR", str(tmp_path / "custom"))
    assert state_dir() == tmp_path / "custom"


def test_age_description():
    session = Session(csrf="a" * 36, authorized_id="b" * 36)
    assert session.describe_age().endswith("s")
