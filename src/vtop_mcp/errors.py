"""Typed failures for the VTOP bridge.

Every error carries a ``hint``: the literal next step for a human. Callers
(the CLI today, the MCP server later) print message + hint, never a traceback,
because the interesting failure modes here are "log in again" and "VTOP
changed its HTML", not bugs.
"""

from __future__ import annotations


class VtopError(Exception):
    """Base class for everything this package raises on purpose."""

    default_hint = ""

    def __init__(self, message: str = "", *, hint: str | None = None) -> None:
        super().__init__(message or self.__class__.__doc__ or "VTOP error")
        self.hint = self.default_hint if hint is None else hint


class SessionMissing(VtopError):
    """No saved VTOP session on this machine."""

    default_hint = "Run `vtop login --browser` — it opens a browser, you log in, and it saves the session."


class SessionExpired(VtopError):
    """VTOP rejected the saved session (it expired, or you logged in elsewhere)."""

    default_hint = "Run `vtop login --browser` again to capture a fresh session."


class LoginRejected(VtopError):
    """The supplied cookie/token pair did not authenticate."""

    default_hint = (
        "Check you copied the JSESSIONID of a logged-in VTOP tab in this same "
        "browser and that the tab is still open and working."
    )


class VtopUnavailable(VtopError):
    """Network failure or a 5xx from the portal."""

    default_hint = "Check connectivity; VTOP is occasionally down or slow. Retry shortly."


class UnexpectedResponse(VtopError):
    """VTOP answered, but not with anything this client understands."""

    default_hint = "Run `vtop capture` to dump the raw response and check what changed."


class ParseFailed(VtopError):
    """HTML arrived but the expected structure was not in it."""

    default_hint = "Run `vtop capture --endpoint <name>` and inspect the saved HTML."


class ConfigError(VtopError):
    """Bad local configuration (paths, permissions, malformed session file)."""

    default_hint = "Delete the session file (`vtop logout`) and log in again."
