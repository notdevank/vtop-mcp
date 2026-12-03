"""Key/value pages: student profile, proctor details, credentials.

These pages are not data tables — they are two-column label/value tables
(``STUDENT NAME`` | ``STUDENT ONE``) spread across an accordion. One generic
reader serves them all; the page's own labels are preserved as keys rather than
mapped to a schema, because VTOP adds rows over time and a strict schema would
silently drop them.
"""

from __future__ import annotations

from ..errors import ParseFailed
from .html import document, key_values

_LABEL_MAX = 60


def parse_key_values(markup: str) -> dict[str, str]:
    root = document(markup)
    values = key_values(root, max_label=_LABEL_MAX)

    if not values:
        raise ParseFailed(
            "No label/value rows were found on this page.",
            hint="Run `vtop fetch profile --out captures/profile.html` and inspect it.",
        )
    return values


def parse_profile(markup: str) -> dict:
    return {"details": parse_key_values(markup)}
