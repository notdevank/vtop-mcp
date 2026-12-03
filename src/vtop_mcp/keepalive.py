"""Keep the VTOP session warm.

VTOP holds the real session server-side and forgets it after a stretch of
inactivity — a `JSESSIONID` cookie alone is not a session. The fix is boring:
ask for a page every so often. That one request resets the idle clock.

Two places run it:

* ``vtop keep-alive`` — foreground, one line per ping, stops and tells you when
  the session is gone.
* The MCP server — a daemon thread, on by default. An agent wired to this server
  may sit idle for hours between questions and would otherwise find a dead
  session exactly when asked something. That mode also *stays* running after an
  expiry, so a later ``vtop login`` wakes it up again without a restart.

It cannot extend what the portal refuses: a login elsewhere, or an absolute
lifetime, still ends the session. The loop reports that once instead of
hammering.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from .client import VtopClient
from .errors import SessionMissing, VtopError

DEFAULT_INTERVAL = 600.0  # ten minutes; comfortably under any idle timeout
MIN_INTERVAL = 30.0  # refuse to hammer the portal faster than this

ClientProvider = Callable[[], VtopClient]


@dataclass(slots=True)
class KeepAliveReport:
    pings: int = 0
    refreshed: int = 0
    expired: bool = False
    stopped_reason: str = ""
    events: list[str] = field(default_factory=list)

    def line(self) -> str:
        if self.expired:
            return f"session expired after {self.pings} ping(s)"
        return f"{self.pings} ping(s), {self.refreshed} csrf refresh(es)"


class KeepAlive:
    """Periodically touches ``/vtop/content`` to hold the session open."""

    def __init__(
        self,
        client: VtopClient | ClientProvider,
        *,
        interval: float = DEFAULT_INTERVAL,
        on_event: Optional[Callable[[str], None]] = None,
        on_expired: Optional[Callable[[], None]] = None,
        resume_on_expiry: bool = False,
    ) -> None:
        if interval < MIN_INTERVAL:
            raise ValueError(f"interval must be at least {MIN_INTERVAL:g} seconds")
        self._provider: ClientProvider = (
            client if callable(client) else (lambda: client)  # type: ignore[arg-type]
        )
        self.interval = interval
        self.on_event = on_event or (lambda message: None)
        self.on_expired = on_expired
        self.resume_on_expiry = resume_on_expiry
        self.report = KeepAliveReport()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # -- one ping ------------------------------------------------------------
    def ping_once(self) -> bool:
        """Refresh once. Returns False when the session is gone."""
        client = self._provider()
        before = getattr(client.session, "csrf", None)
        try:
            alive = client.liveness()
        except SessionMissing:
            self._note("no session on disk — waiting for `vtop login`")
            self._expired("no session")
            return False
        except VtopError as error:  # transient: network hiccup, 5xx
            self._note(f"ping failed: {error}")
            return True

        if not alive:
            self._note("session expired")
            self._expired("expired")
            return False

        self.report.pings += 1
        after = getattr(client.session, "csrf", None)
        if before and after and before != after:
            self.report.refreshed += 1
        return True

    def _expired(self, reason: str) -> None:
        self.report.expired = True
        self.report.stopped_reason = reason
        if self.on_expired is not None:
            self.on_expired()

    def _note(self, message: str) -> None:
        self.report.events.append(message)
        self.on_event(message)

    # -- foreground loop -----------------------------------------------------
    def run(self, *, count: int = 0, duration: float = 0.0) -> KeepAliveReport:
        """Ping until ``count`` pings, ``duration`` seconds, or expiry.

        ``count=0`` and ``duration=0`` mean "until interrupted".
        """
        started = time.monotonic()
        pings_done = 0
        while not self._stop.is_set():
            if not self.ping_once():
                break
            pings_done += 1
            if count and pings_done >= count:
                self.report.stopped_reason = "count reached"
                break
            if duration and time.monotonic() - started >= duration:
                self.report.stopped_reason = "duration reached"
                break
            if self._stop.wait(self.interval):
                self.report.stopped_reason = "stopped"
                break
        return self.report

    # -- background thread ---------------------------------------------------
    def start_background(self) -> "KeepAlive":
        if self._thread is not None:
            return self

        def loop() -> None:
            while not self._stop.is_set():
                alive = self.ping_once()
                if not alive:
                    if not self.resume_on_expiry:
                        return
                    # A fresh `vtop login` may arrive; wait, then try again.
                    self.report.expired = False
                if self._stop.wait(self.interval):
                    return

        self._thread = threading.Thread(target=loop, name="vtop-keepalive", daemon=True)
        self._thread.start()
        return self

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None
