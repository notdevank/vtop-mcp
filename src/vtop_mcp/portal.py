"""Unauthenticated look at the portal: is it up, and what does it want at login?

This exists for two reasons. First, ``vtop doctor`` needs to tell a human
"the portal is reachable and currently demanding a Google reCAPTCHA", which is
a very different problem from "your cookie expired". Second, the answer changes:
VTOP picks the login challenge by risk, so the same machine can get the plain
image CAPTCHA one day and reCAPTCHA the next.

Nothing here authenticates, and no credentials are ever sent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

from .client import BASE_URL, USER_AGENT
from .errors import VtopUnavailable
from .tokens import csrf_from_html

_OPEN_PATH = "/vtop/open/page"
_SETUP_PATH = "/vtop/prelogin/setup"
_LOGIN_PATH = "/vtop/login"
_CAPTCHA_TYPE_RE = re.compile(r"var\s+captchaType\s*=\s*(\d+)")
_RECAPTCHA_TYPE_RE = re.compile(r"var\s+captchaType\s*=\s*2")
_SITEKEY_RE = re.compile(r'data-sitekey="([^"]+)"')


@dataclass(slots=True)
class LoginChallenge:
    reachable: bool
    captcha_type: int | None = None
    sitekey: str | None = None
    http_status: int | None = None

    @property
    def kind(self) -> str:
        if self.captcha_type == 2:
            return "Google reCAPTCHA v3"
        if self.captcha_type == 1:
            return "built-in image CAPTCHA"
        return "unknown (no captchaType found)"

    @property
    def needs_browser(self) -> bool:
        """True when only a real browser can produce a valid login token."""
        return self.captcha_type == 2


def discover_login_challenge(
    base_url: str = BASE_URL, *, timeout: float = 20.0
) -> LoginChallenge:
    """Walk the pre-login handshake and report the challenge VTOP is serving."""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9",
    }
    with httpx.Client(
        base_url=base_url.rstrip("/"), timeout=timeout, follow_redirects=True, headers=headers
    ) as client:
        try:
            opened = client.get(_OPEN_PATH)
        except httpx.TransportError as exc:
            raise VtopUnavailable(
                f"Could not reach {base_url} ({type(exc).__name__})."
            ) from exc

        status = opened.status_code
        if status != 200:
            return LoginChallenge(reachable=False, http_status=status)

        try:
            csrf = csrf_from_html(opened.text, source="/vtop/open/page")
        except Exception:
            csrf = None

        body = ""
        if csrf:
            try:
                setup = client.post(
                    _SETUP_PATH,
                    data={"_csrf": csrf, "flag": "VTOP"},
                    headers={"Referer": f"{base_url.rstrip('/')}{_LOGIN_PATH}"},
                )
                body = setup.text or ""
            except httpx.TransportError:
                body = ""

        if "captchaType" not in body:
            try:
                body = client.get(_LOGIN_PATH).text or ""
            except httpx.TransportError:
                body = ""

    captcha_match = _CAPTCHA_TYPE_RE.search(body)
    sitekey_match = _SITEKEY_RE.search(body)
    return LoginChallenge(
        reachable=True,
        captcha_type=int(captcha_match.group(1)) if captcha_match else None,
        sitekey=sitekey_match.group(1) if sitekey_match else None,
        http_status=status,
    )


def describe(challenge: LoginChallenge) -> str:
    if not challenge.reachable:
        return f"unreachable (HTTP {challenge.http_status})"
    if challenge.needs_browser:
        return "Google reCAPTCHA v3 — browser login required"
    if challenge.captcha_type == 1:
        return "image CAPTCHA — still solve it in the browser"
    return "reachable, challenge type not detected"
