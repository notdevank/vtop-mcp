"""Writes: the guard rails around anything that changes your VTOP account.

Reading is safe; writing is not. A mis-rendered parser shows a wrong number, a
mis-fired write files a real complaint, drops a real course, or pays a real fee.

So every write here goes through the same four gates:

1. **A switch that can be turned off.** Writes are enabled by default because
   this is your account and your tool; ``VTOP_DISABLE_WRITES=1`` (CLI:
   ``--no-writes``) makes the whole install read-only, and ``VTOP_ALLOW_WRITES=1``
   overrides it back on.
2. **Preview first.** Calling without ``confirm=True`` returns exactly what would
   be sent and touches nothing.
3. **Explicit confirmation.** The same call, repeated with ``confirm=True``, is
   what actually submits — and that is the step an agent cannot take silently.
4. **Audit.** Every real submission appends one JSON line to ``writes.jsonl``
   (mode 0600) with what, when, and how it ended.

The functions are typed on purpose. There is no generic "POST anything" helper:
each write knows its own fields, validates them the way the portal does, and
cannot be pointed somewhere else.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ConfigError, VtopError
from .session import state_dir

ALLOW_ENV = "VTOP_ALLOW_WRITES"  # legacy opt-in; still honoured
DISALLOW_ENV = "VTOP_DISABLE_WRITES"  # read-only install
MAX_COMPLAINT_CHARS = 200
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_UPLOAD_SUFFIXES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".pdf": "application/pdf",
}


class WritesDisabled(VtopError):
    """A write was attempted on an installation that opted out."""

    default_hint = (
        f"This install is read-only because {DISALLOW_ENV} is set (or --no-writes "
        "was passed). Unset it to allow writes."
    )


class WriteRefused(VtopError):
    """The write failed local validation identical to the portal's own."""

    default_hint = "Nothing was sent."


@dataclass(slots=True)
class Preview:
    """What a write would do, returned before anything is sent."""

    action: str
    summary: str
    target: str = ""
    fields: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "action": self.action,
            "summary": self.summary,
            "target": self.target,
            "fields": self.fields,
            "warnings": self.warnings,
            "requires_confirmation": True,
            "sent": False,
        }


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def enabled() -> bool:
    """Writes are on unless this install explicitly opted out.

    ``VTOP_ALLOW_WRITES`` still forces them on (it predates the default flip and
    some scripts set it), and wins if both are set.
    """
    if _truthy(os.environ.get(ALLOW_ENV)):
        return True
    if _truthy(os.environ.get(DISALLOW_ENV)):
        return False
    return True


def require_enabled() -> None:
    if not enabled():
        raise WritesDisabled("Writes are disabled for this installation.")


def audit_path() -> Path:
    return state_dir() / "writes.jsonl"


def record(action: str, summary: str, status: str, detail: str = "") -> None:
    """Append one line to the local audit log (never blocks the write)."""
    entry = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "action": action,
        "summary": summary,
        "status": status,
        "detail": detail[:400],
    }
    path = audit_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
        os.chmod(path, 0o600)
    except OSError:  # pragma: no cover - disk full / read-only home
        pass


def check_upload(path: str | Path) -> tuple[Path, str]:
    """Validate the attachment the portal insists on (jpg/png/pdf, <= 5 MB)."""
    candidate = Path(path).expanduser()
    if not candidate.exists():
        raise WriteRefused(f"No such file: {candidate}", hint="Nothing was sent.")
    if not candidate.is_file():
        raise WriteRefused(f"Not a file: {candidate}", hint="Nothing was sent.")

    suffix = candidate.suffix.lower()
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        allowed = ", ".join(sorted(ALLOWED_UPLOAD_SUFFIXES))
        raise WriteRefused(
            f"VTOP accepts only {allowed} — got {suffix or 'no extension'}.",
            hint="Nothing was sent.",
        )

    size = candidate.stat().st_size
    if size > MAX_UPLOAD_BYTES:
        raise WriteRefused(
            f"{candidate.name} is {size / 1024 / 1024:.1f} MB; the limit is 5 MB.",
            hint="Nothing was sent.",
        )
    if size == 0:
        raise WriteRefused(f"{candidate.name} is empty.", hint="Nothing was sent.")
    return candidate, ALLOWED_UPLOAD_SUFFIXES[suffix]


def check_complaint_text(text: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        raise WriteRefused(
            "VTOP rejects an empty complaint.", hint="Nothing was sent."
        )
    if len(cleaned) > MAX_COMPLAINT_CHARS:
        raise WriteRefused(
            f"VTOP caps a mess complaint at {MAX_COMPLAINT_CHARS} characters; "
            f"yours is {len(cleaned)}.",
            hint="Shorten it — nothing was sent.",
        )
    return cleaned


def config_error(message: str) -> ConfigError:
    return ConfigError(message)
