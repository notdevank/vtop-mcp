"""The saved VTOP session: cookies + csrf + authorizedID, on disk, locked down.

Why a file at all: the whole point of harvesting a browser session is that you
log in *once*, in a real browser, and reuse it. A session therefore has to
outlive a single command.

Security posture:

* Lives under ``$XDG_STATE_HOME/vtop-mcp`` (default ``~/.local/state``), which
  is the correct XDG home for state that is not config and not cache.
* Directory ``0700``, file ``0600``, written atomically via ``os.replace``.
* Never committed (``*.session.json`` and ``captures/`` are gitignored).
* A file with wider permissions is tightened on load rather than trusted.
"""

from __future__ import annotations

import json
import os
import sys
import stat
import time
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ConfigError

SESSION_VERSION = 1
DEFAULT_DOMAIN = "vtop.vit.ac.in"
DEFAULT_DOMAIN_BASE = "https://vtop.vit.ac.in"


def state_dir() -> Path:
    """Where the session lives, following each platform's convention."""
    override = os.environ.get("VTOP_STATE_DIR")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":  # pragma: no cover - exercised on Windows only
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":  # pragma: no cover - exercised on macOS only
        base = str(Path.home() / "Library" / "Application Support")
    else:
        base = os.environ.get("XDG_STATE_HOME") or "~/.local/state"
    return Path(base).expanduser() / "vtop-mcp"


def default_session_path() -> Path:
    return state_dir() / "session.json"


@dataclass(slots=True)
class Cookie:
    name: str
    value: str
    domain: str = DEFAULT_DOMAIN
    path: str = "/"


@dataclass(slots=True)
class Session:
    csrf: str
    authorized_id: str
    cookies: list[Cookie] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    username: str | None = None
    base_url: str = DEFAULT_DOMAIN_BASE

    @property
    def age_seconds(self) -> float:
        return max(0.0, time.time() - self.created_at)

    def describe_age(self) -> str:
        seconds = int(self.age_seconds)
        if seconds < 60:
            return f"{seconds}s"
        if seconds < 3600:
            return f"{seconds // 60}m"
        hours, remainder = divmod(seconds, 3600)
        return f"{hours}h{remainder // 60:02d}m"

    # -- serialisation -------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "version": SESSION_VERSION,
            "created_at": self.created_at,
            "username": self.username,
            "base_url": self.base_url,
            "csrf": self.csrf,
            "authorized_id": self.authorized_id,
            "cookies": [
                {"name": c.name, "value": c.value, "domain": c.domain, "path": c.path}
                for c in self.cookies
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "Session":
        try:
            cookies = [
                Cookie(
                    name=str(item["name"]),
                    value=str(item["value"]),
                    domain=str(item.get("domain") or DEFAULT_DOMAIN),
                    path=str(item.get("path") or "/"),
                )
                for item in payload.get("cookies") or []
            ]
            session = cls(
                csrf=str(payload["csrf"]),
                authorized_id=str(payload["authorized_id"]),
                cookies=cookies,
                created_at=float(payload.get("created_at") or time.time()),
                username=payload.get("username"),
                base_url=payload.get("base_url") or DEFAULT_DOMAIN_BASE,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ConfigError(
                f"The saved session file is malformed ({type(exc).__name__}).",
                hint="Run `vtop logout` then `vtop login` to write a fresh one.",
            ) from exc

        if payload.get("version") not in (None, SESSION_VERSION):
            raise ConfigError(
                f"Saved session has version {payload.get('version')}; this build expects "
                f"{SESSION_VERSION}.",
                hint="Run `vtop logout` then `vtop login`.",
            )
        if not session.csrf or not session.authorized_id:
            raise ConfigError(
                "The saved session is missing its csrf or authorizedID.",
                hint="Run `vtop logout` then `vtop login`.",
            )
        return session

    # -- persistence ---------------------------------------------------------
    def save(self, path: Path | None = None) -> Path:
        target = Path(path) if path else default_session_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        _chmod(target.parent, 0o700)

        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        _chmod(temporary, 0o600)
        os.replace(temporary, target)
        _chmod(target, 0o600)
        return target

    @classmethod
    def load(cls, path: Path | None = None) -> "Session":
        target = Path(path) if path else default_session_path()
        if not target.exists():
            from .errors import SessionMissing

            raise SessionMissing(f"No saved session at {target}.")
        _tighten(target)
        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigError(
                f"The saved session file is not valid JSON: {target}",
                hint="Run `vtop logout` then `vtop login`.",
            ) from exc
        return cls.from_dict(payload)

    @staticmethod
    def delete(path: Path | None = None) -> bool:
        target = Path(path) if path else default_session_path()
        if target.exists():
            target.unlink()
            return True
        return False

    # -- cookies -------------------------------------------------------------
    def replace_cookies_from(self, client) -> None:
        """Snapshot an ``httpx.Client`` jar back into this session."""
        self.cookies = [
            Cookie(
                name=cookie.name,
                value=cookie.value,
                domain=cookie.domain or DEFAULT_DOMAIN,
                path=cookie.path or "/",
            )
            for cookie in client.cookies.jar
        ]


def _chmod(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:  # pragma: no cover - permission-less filesystems
        pass


def _tighten(path: Path) -> None:
    """Strip group/other access from a session file somebody loosened."""
    if os.name == "nt":  # pragma: no cover - Windows ACLs are not POSIX modes
        return
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except OSError:  # pragma: no cover
        return
    if mode & 0o077:
        _chmod(path, 0o600)
