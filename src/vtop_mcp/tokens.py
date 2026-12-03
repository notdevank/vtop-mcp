"""Find VTOP's session tokens in HTML and URLs.

Two things are needed to talk to the authenticated half of the portal:

* ``_csrf``  — rotates on every page render, sent as a form field.
* ``authorizedID`` — minted once per login, identifies the student session.

Both leak into three places, in order of reliability: hidden ``<input>``
fields, inline ``var csrfValue = "..."`` JavaScript, and the query string of
the URL the browser lands on after login. We try all three.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

from .errors import ParseFailed
from .htmldom import parse

_CSRF_JS_RE = re.compile(r"""var\s+csrfValue\s*=\s*["']([^"']+)["']""")
_AUTH_ID_JS_RE = re.compile(r"""(?:var|let)\s+id\s*=\s*["']([^"']+)["']""")

# Tokens are UUID-ish. Reject anything absurd before it goes on the wire.
_PLAUSIBLE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{7,127}$")


def _plausible(value: str) -> bool:
    return bool(_PLAUSIBLE_RE.match(value or ""))


def _input_value(tree, *names: str) -> str | None:
    """Value of the first ``<input>`` whose name matches, if plausible."""
    for node in tree.find_all("input"):
        if node.get("name") in names:
            value = (node.get("value") or "").strip()
            if value and _plausible(value):
                return value
    return None


def csrf_from_html(markup: str, *, source: str = "page") -> str:
    """Extract the current ``_csrf`` token, or raise :class:`ParseFailed`."""
    if not markup.strip():
        raise ParseFailed(f"Cannot read a CSRF token: the {source} body was empty.")

    tree = parse(markup)
    value = _input_value(tree, "_csrf")
    if value:
        return value

    match = _CSRF_JS_RE.search(markup)
    if match and _plausible(match.group(1)):
        return match.group(1)

    raise ParseFailed(
        f"No CSRF token in the {source}.",
        hint="VTOP may have changed its login page. Run `vtop doctor` to inspect it.",
    )


def authorized_id_from_html(markup: str) -> str | None:
    """Best-effort ``authorizedID`` lookup; ``None`` when the page has none."""
    if not markup.strip():
        return None
    tree = parse(markup)
    value = _input_value(tree, "authorizedID", "authorizedIDX")
    if value:
        return value

    match = _AUTH_ID_JS_RE.search(markup)
    if match and _plausible(match.group(1)):
        return match.group(1)
    return None


def tokens_from_url(url: str) -> tuple[str | None, str | None]:
    """Pull ``(_csrf, authorizedID)`` out of an authenticated VTOP URL."""
    query = parse_qs(urlparse(url).query)
    csrf = next((value for value in query.get("_csrf") or [] if _plausible(value)), None)
    authorized = next(
        (value for value in query.get("authorizedID") or [] if _plausible(value)), None
    )
    return csrf, authorized


def looks_like_login_page(markup: str) -> bool:
    """True when this response is the credential form rather than data."""
    if not markup:
        return False
    lowered = markup.lower()
    return (
        'name="username"' in lowered or "name='username'" in lowered
    ) and ("password" in lowered or "captcha" in lowered)


def mask(value: str | None, keep: int = 4) -> str:
    """Render a secret as ``…abcd`` so it can be shown in a receipt."""
    if not value:
        return ""
    return "…" + value[-keep:] if len(value) > keep else "…"
