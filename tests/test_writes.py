"""Writes: the four gates, and the one typed action that exists.

Nothing here touches the network — a MockTransport stands in for VTOP, so the
tests can assert exactly what would leave the machine.
"""

from __future__ import annotations

import json
import os
import stat

import httpx
import pytest

from vtop_mcp import actions, writes
from vtop_mcp.client import VtopClient
from vtop_mcp.session import Cookie, Session

AUTHORIZED = "9f8e7d6c-5b4a-3210-9876-543210fedcba"
CSRF = "11111111-2222-3333-4444-555555555555"


@pytest.fixture()
def attachment(tmp_path):
    path = tmp_path / "photo.jpg"
    path.write_bytes(b"\xff\xd8\xff\xe0fake-jpeg-bytes")
    return path


@pytest.fixture()
def recorded(monkeypatch):
    """Capture every request the client would make."""
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, text="<div>Complaint submitted successfully</div>")

    return calls, handler


def _client(handler) -> VtopClient:
    session = Session(
        csrf=CSRF, authorized_id=AUTHORIZED, cookies=[Cookie(name="JSESSIONID", value="abc123456")]
    )
    return VtopClient(transport=httpx.MockTransport(handler), min_interval=0, session=session)


@pytest.fixture(autouse=True)
def _isolated_state(tmp_path, monkeypatch):
    monkeypatch.setenv("VTOP_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv(writes.ALLOW_ENV, raising=False)
    monkeypatch.delenv(writes.DISALLOW_ENV, raising=False)


# ------------------------------------------------------------------ gate one
def test_writes_are_on_by_default(attachment, recorded):
    calls, handler = recorded
    client = _client(handler)
    try:
        result = actions.submit_mess_complaint(client, "cold food", str(attachment), confirm=False)
    finally:
        client.close()
    assert writes.enabled() is True
    assert result["requires_confirmation"] is True
    assert calls == []  # preview only


def test_an_install_can_be_made_read_only(monkeypatch, attachment, recorded):
    monkeypatch.setenv(writes.DISALLOW_ENV, "1")
    calls, handler = recorded
    client = _client(handler)
    with pytest.raises(writes.WritesDisabled):
        actions.submit_mess_complaint(client, "cold food", str(attachment), confirm=True)
    client.close()
    assert calls == []


def test_explicit_allow_beats_disable(monkeypatch):
    monkeypatch.setenv(writes.DISALLOW_ENV, "1")
    monkeypatch.setenv(writes.ALLOW_ENV, "1")
    assert writes.enabled() is True


# ------------------------------------------------------------------ gate two
def test_preview_sends_nothing(monkeypatch, attachment, recorded):
    monkeypatch.setenv(writes.ALLOW_ENV, "1")
    calls, handler = recorded
    client = _client(handler)
    try:
        result = actions.submit_mess_complaint(client, "cold food", str(attachment), confirm=False)
    finally:
        client.close()

    assert calls == []
    assert result["sent"] is False
    assert result["fields"]["complaintData"] == "cold food"
    assert "photo.jpg" in result["fields"]["attachment"]
    assert result["warnings"]


# ---------------------------------------------------------------- gate three
def test_confirm_submits_once_with_the_right_multipart(monkeypatch, attachment, recorded):
    monkeypatch.setenv(writes.ALLOW_ENV, "1")
    calls, handler = recorded
    client = _client(handler)
    try:
        result = actions.submit_mess_complaint(client, "  cold food  ", str(attachment), confirm=True)
    finally:
        client.close()

    assert len(calls) == 1
    request = calls[0]
    assert request.method == "POST"
    assert request.url.path == "/vtop/hostels/messComplaint/save"
    assert request.headers["content-type"].startswith("multipart/form-data")
    body = request.content
    assert b'name="complaintData"' in body
    assert b"cold food" in body
    assert b'name="complaintFile"' in body
    assert CSRF.encode() in body
    assert result["sent"] is True
    assert result["likely_success"] is True


def test_portal_error_in_the_reply_is_not_reported_as_success(monkeypatch, attachment):
    monkeypatch.setenv(writes.ALLOW_ENV, "1")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<div>Error: only JPG, PNG or PDF files are allowed</div>")

    client = _client(handler)
    try:
        result = actions.submit_mess_complaint(client, "cold food", str(attachment), confirm=True)
    finally:
        client.close()
    assert result["likely_success"] is False
    assert "Error" in result["response_excerpt"]


# ------------------------------------------------------------------ gate four
def test_every_real_submission_is_audited(monkeypatch, attachment, recorded):
    monkeypatch.setenv(writes.ALLOW_ENV, "1")
    calls, handler = recorded
    client = _client(handler)
    try:
        actions.submit_mess_complaint(client, "cold food", str(attachment), confirm=True)
    finally:
        client.close()

    log = writes.audit_path()
    assert log.exists()
    assert stat.S_IMODE(os.stat(log).st_mode) == 0o600
    entry = json.loads(log.read_text().strip())
    assert entry["action"] == "mess_complaint"
    assert entry["status"] == "submitted"
    assert entry["summary"] == "cold food"


def test_preview_is_not_audited(monkeypatch, attachment, recorded):
    monkeypatch.setenv(writes.ALLOW_ENV, "1")
    calls, handler = recorded
    client = _client(handler)
    try:
        actions.submit_mess_complaint(client, "cold food", str(attachment), confirm=False)
    finally:
        client.close()
    assert not writes.audit_path().exists()


# --------------------------------------------------------------- validation
def test_empty_complaint_is_refused_before_sending(monkeypatch, attachment, recorded):
    monkeypatch.setenv(writes.ALLOW_ENV, "1")
    calls, handler = recorded
    client = _client(handler)
    with pytest.raises(writes.WriteRefused):
        actions.submit_mess_complaint(client, "   ", str(attachment), confirm=True)
    client.close()
    assert calls == []


def test_over_long_complaint_is_refused(monkeypatch, attachment, recorded):
    monkeypatch.setenv(writes.ALLOW_ENV, "1")
    calls, handler = recorded
    client = _client(handler)
    with pytest.raises(writes.WriteRefused) as caught:
        actions.submit_mess_complaint(client, "x" * 201, str(attachment), confirm=True)
    client.close()
    assert "200" in str(caught.value)
    assert calls == []


def test_wrong_attachment_type_is_refused(monkeypatch, tmp_path, recorded):
    monkeypatch.setenv(writes.ALLOW_ENV, "1")
    doc = tmp_path / "notes.txt"
    doc.write_text("hello")
    calls, handler = recorded
    client = _client(handler)
    with pytest.raises(writes.WriteRefused) as caught:
        actions.submit_mess_complaint(client, "cold food", str(doc), confirm=True)
    client.close()
    assert "jpg" in str(caught.value).lower()
    assert calls == []


def test_missing_attachment_is_refused(monkeypatch, tmp_path, recorded):
    monkeypatch.setenv(writes.ALLOW_ENV, "1")
    calls, handler = recorded
    client = _client(handler)
    with pytest.raises(writes.WriteRefused):
        actions.submit_mess_complaint(client, "cold food", str(tmp_path / "nope.jpg"), confirm=True)
    client.close()


def test_oversized_attachment_is_refused(monkeypatch, attachment, recorded):
    monkeypatch.setenv(writes.ALLOW_ENV, "1")
    monkeypatch.setattr(writes, "MAX_UPLOAD_BYTES", 4)
    calls, handler = recorded
    client = _client(handler)
    with pytest.raises(writes.WriteRefused) as caught:
        actions.submit_mess_complaint(client, "cold food", str(attachment), confirm=True)
    client.close()
    assert "5 MB" in str(caught.value)
    assert calls == []


# --------------------------------------------------------------------- mcp
def test_write_status_tool_reports_the_gate(monkeypatch):
    from vtop_mcp.mcp_server import write_status

    monkeypatch.delenv(writes.DISALLOW_ENV, raising=False)
    monkeypatch.delenv(writes.ALLOW_ENV, raising=False)
    assert write_status()["writes_enabled"] is True
    monkeypatch.setenv(writes.DISALLOW_ENV, "1")
    assert write_status()["writes_enabled"] is False
