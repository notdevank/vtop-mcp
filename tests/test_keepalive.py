"""Keep-alive: the periodic touch that stops VTOP forgetting the session."""

from __future__ import annotations

import time

import pytest

from vtop_mcp.errors import SessionMissing, VtopUnavailable
from vtop_mcp.keepalive import MIN_INTERVAL, KeepAlive
from vtop_mcp.session import Session


class FakeClient:
    """A client whose liveness we control, so the loop can be tested offline."""

    def __init__(self, alive: bool = True, csrf: str = "csrf-1", error: Exception | None = None):
        self.session = Session(csrf=csrf, authorized_id="a" * 36)
        self._alive = alive
        self._error = error
        self.calls = 0

    def liveness(self) -> bool:
        self.calls += 1
        if self._error is not None:
            raise self._error
        return self._alive


def test_interval_is_clamped():
    with pytest.raises(ValueError):
        KeepAlive(FakeClient(), interval=5)


def test_one_ping_counts_and_succeeds():
    keeper = KeepAlive(FakeClient(), interval=MIN_INTERVAL)
    assert keeper.ping_once() is True
    assert keeper.report.pings == 1
    assert keeper.report.expired is False


def test_csrf_refresh_is_noticed():
    client = FakeClient()
    keeper = KeepAlive(client, interval=MIN_INTERVAL)
    original = client.liveness

    def liveness_and_rotate() -> bool:
        client.session.csrf = "csrf-2"
        return original()

    client.liveness = liveness_and_rotate  # type: ignore[method-assign]
    keeper.ping_once()
    assert keeper.report.refreshed == 1


def test_expiry_stops_the_loop_and_reports():
    keeper = KeepAlive(FakeClient(alive=False), interval=MIN_INTERVAL)
    assert keeper.ping_once() is False
    assert keeper.report.expired is True
    assert "expired" in keeper.report.line()


def test_expiry_callback_fires_once():
    hits: list[str] = []
    keeper = KeepAlive(
        FakeClient(alive=False), interval=MIN_INTERVAL, on_expired=lambda: hits.append("x")
    )
    keeper.ping_once()
    assert hits == ["x"]


def test_missing_session_does_not_crash():
    keeper = KeepAlive(FakeClient(error=SessionMissing()), interval=MIN_INTERVAL)
    assert keeper.ping_once() is False
    assert keeper.report.stopped_reason == "no session"


def test_transient_error_keeps_the_loop_going():
    keeper = KeepAlive(FakeClient(error=VtopUnavailable("blip")), interval=MIN_INTERVAL)
    assert keeper.ping_once() is True
    assert keeper.report.pings == 0
    assert keeper.report.expired is False


def test_run_stops_after_the_requested_count(monkeypatch):
    client = FakeClient()
    keeper = KeepAlive(client, interval=MIN_INTERVAL)
    # Skip the real wait between pings: count=2 and no sleep.
    monkeypatch.setattr(keeper, "interval", 0)
    report = keeper.run(count=2)
    assert report.pings == 2
    assert client.calls == 2
    assert report.stopped_reason == "count reached"


def test_background_thread_pings_then_stops(monkeypatch):
    client = FakeClient()
    keeper = KeepAlive(client, interval=MIN_INTERVAL)
    monkeypatch.setattr(keeper, "interval", 0.05)
    keeper.interval = 30  # constructor already validated; keep the loop slow
    keeper.start_background()
    deadline = time.monotonic() + 2
    while keeper.report.pings == 0 and time.monotonic() < deadline:
        time.sleep(0.01)
    keeper.stop()
    assert keeper.report.pings >= 1


def test_background_resumes_after_expiry_when_asked(monkeypatch):
    client = FakeClient(alive=False)
    keeper = KeepAlive(client, interval=MIN_INTERVAL, resume_on_expiry=True)
    keeper.interval = 0.05
    keeper.start_background()
    time.sleep(0.2)
    keeper.stop()
    # It kept trying instead of returning after the first failure.
    assert client.calls >= 2
