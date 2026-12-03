"""Browser-assisted login: open a real browser, let the human log in, keep the cookie.

This exists because VTOP's login is protected by a risk-selected CAPTCHA —
sometimes an image, sometimes Google reCAPTCHA v3, which mints a token from
Google's JavaScript inside the page. No HTTP client can produce that token.

So the human signs in exactly as they would normally, in a real browser, and we
copy the resulting cookies. Nothing is automated about the login itself: no
credentials are requested, stored, or typed into this program.

Playwright is an optional dependency. Without it, the CLI falls back to
pasting a JSESSIONID, which still works and needs nothing installed.
"""

from __future__ import annotations

import os
import sys
from typing import Callable, Optional

from .errors import ConfigError
from .session import Cookie

DEFAULT_TIMEOUT = 300.0  # five minutes to finish logging in
_POLL_MS = 500

INSTALL_COMMAND = (
    'uv tool install "vtop-mcp[browser] @ '
    'git+https://github.com/notdevank/vtop-mcp" && playwright install chromium'
)

_INSTALL_HINT = (
    "Install the browser extra:\n"
    f"  {INSTALL_COMMAND}\n"
    "Or skip it and paste the JSESSIONID instead: `vtop login`."
)


def _load_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - depends on install
        raise ConfigError(
            "Browser login needs Playwright, which is not installed.",
            hint=_INSTALL_HINT,
        ) from exc
    return sync_playwright


def available() -> bool:
    """True when Playwright is importable (the Chromium download is separate)."""
    try:
        _load_playwright()
    except ConfigError:
        return False
    return True


def _browser_path() -> Optional[str]:
    """An explicit browser binary, if the user or the environment names one."""
    explicit = os.environ.get("VTOP_BROWSER_PATH")
    if explicit:
        if not os.path.exists(explicit):
            raise ConfigError(
                f"VTOP_BROWSER_PATH points at something that does not exist: {explicit}"
            )
        return explicit
    return None


def harvest(
    base_url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    headless: bool = False,
    notify: Optional[Callable[[str], None]] = None,
) -> tuple[list[Cookie], str]:
    """Open VTOP, wait for the human to authenticate, return ``(cookies, url)``.

    Raises :class:`ConfigError` if Playwright or a browser cannot be started.
    """
    sync_playwright = _load_playwright()
    say = notify or (lambda message: print(message, file=sys.stderr))

    login_url = f"{base_url.rstrip('/')}/vtop/login"
    launch_args: dict = {"headless": headless}
    executable = _browser_path()
    if executable:
        launch_args["executable_path"] = executable

    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(**launch_args)
        except Exception as exc:  # pragma: no cover - browser availability
            raise ConfigError(
                f"Could not start a Chromium browser ({type(exc).__name__}).",
                hint="Run `playwright install chromium`, or set VTOP_BROWSER_PATH "
                "to a Chrome/Chromium/Helium binary.",
            ) from exc

        try:
            context = browser.new_context()
            page = context.new_page()
            page.goto(login_url, timeout=60_000)
            say("Log in to VTOP in the window that just opened (including the CAPTCHA).")
            say("Waiting up to %d seconds…" % int(timeout))

            _wait_for_login(page, timeout=timeout)

            cookies = [
                Cookie(name=item["name"], value=item["value"])
                for item in context.cookies()
                if "vit.ac.in" in item.get("domain", "")
            ]
            landing = page.url
        finally:
            try:
                browser.close()
            except Exception:  # pragma: no cover - already gone
                pass

    if not any(cookie.name == "JSESSIONID" for cookie in cookies):
        raise ConfigError(
            "The browser finished without a VTOP session cookie.",
            hint="Make sure you completed the login and landed on the VTOP dashboard.",
        )
    return cookies, landing


# Checked inside the page: the portal selector and the credential form both
# have to be gone, and the app shell has to have arrived.
_AUTHENTICATED_JS = """
() => {
  const loginForm = document.querySelector('#vtopLoginForm') || document.querySelector('#stdForm');
  const shell = document.querySelector('#vtopheader') || document.querySelector('form[action="/vtop/logout"]');
  return !loginForm && !!shell;
}
"""


def _wait_for_login(page, *, timeout: float) -> None:
    """Poll until the app shell replaces the login form, or give up loudly."""
    waited = 0.0
    while waited * 1000 < timeout * 1000:
        try:
            if page.evaluate(_AUTHENTICATED_JS):
                return
        except Exception:  # pragma: no cover - navigation in progress
            pass
        page.wait_for_timeout(_POLL_MS)
        waited += _POLL_MS / 1000.0
    raise ConfigError(
        "Timed out waiting for the VTOP login to complete.",
        hint="Nothing was saved. Run `vtop login --browser` again, or paste the "
        "JSESSIONID from a logged-in tab instead.",
    )
