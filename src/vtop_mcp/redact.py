"""Secret scrubbing for anything that reaches stdout or a log line.

VTOP hands out three secrets worth protecting: the ``JSESSIONID`` cookie, the
rotating ``_csrf`` token, and the ``authorizedID`` minted per login. They are
registered here the moment they are seen, and every log record passes through
:class:`RedactingFilter`.

Deliberately no clever regex over "looks like a UUID": the portal is full of
legitimate UUIDs (semester ids, course ids) and mangling them makes logs
useless. Registration is explicit, which keeps the scrub honest.
"""

from __future__ import annotations

import logging
from typing import Iterable

MASK = "«redacted»"


class Secrets:
    """Registry of literal secret strings, longest-first replacement."""

    def __init__(self) -> None:
        self._values: set[str] = set()

    def register(self, *values: str | None) -> None:
        for value in values:
            if value and len(value) >= 6:
                self._values.add(value)

    def scrub(self, text: str) -> str:
        if not text:
            return text
        # Longest first so a token is never half-replaced by a shorter one.
        for value in sorted(self._values, key=len, reverse=True):
            if value in text:
                text = text.replace(value, MASK)
        return text

    def __bool__(self) -> bool:
        return bool(self._values)


SECRETS = Secrets()


class RedactingFilter(logging.Filter):
    """Rewrite every record through :data:`SECRETS` before any handler sees it."""

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003 - stdlib name
        if not SECRETS:
            return True
        record.msg = SECRETS.scrub(str(record.msg))
        if record.args:
            if isinstance(record.args, dict):
                record.args = {k: SECRETS.scrub(str(v)) for k, v in record.args.items()}
            else:
                record.args = tuple(SECRETS.scrub(str(a)) for a in record.args)
        return True


def register_all(values: Iterable[str | None]) -> None:
    SECRETS.register(*values)
