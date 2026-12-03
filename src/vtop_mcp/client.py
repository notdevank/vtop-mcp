"""HTTP access to VTOP. The only module that knows how the portal answers.

Design notes worth knowing before you change anything here:

* **Redirects are followed by hand.** ``httpx``'s automatic redirects hide the
  single most useful signal on this site: a redirect to ``/vtop/login`` means
  the session died. Setting ``follow_redirects=False`` and walking the chain
  ourselves turns "some HTML I can't parse" into a precise ``SessionExpired``.
* **Login is not automated.** VTOP's credential form is protected by a
  risk-selected CAPTCHA (image, or Google reCAPTCHA v3 — see README). We take a
  session that a human already established in a real browser and reuse its
  cookies. No credentials, no CAPTCHA solving, ever.
* **One request at a time, paced.** This is somebody's university portal, not
  an API. Requests are serialised with a floor on the interval between them.
"""

from __future__ import annotations

import email.utils
import logging
import threading
import time
from dataclasses import dataclass
from http.cookies import SimpleCookie
from typing import Iterable
from urllib.parse import urljoin

import httpx

from . import endpoints as ep
from .endpoints import Endpoint
from .errors import (
    LoginRejected,
    SessionExpired,
    SessionMissing,
    UnexpectedResponse,
    VtopUnavailable,
)
from .redact import SECRETS
from .session import Cookie, Session
from .tokens import (
    authorized_id_from_html,
    csrf_from_html,
    looks_like_login_page,
    tokens_from_url,
)

log = logging.getLogger("vtop.client")

BASE_URL = "https://vtop.vit.ac.in"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)
_AUTH_MARKERS = ("/vtop/login", "/vtop/session/expired")
_MAX_REDIRECTS = 5


@dataclass(slots=True)
class Probe:
    """What ``/vtop/content`` tells us about a bound session."""

    csrf: str
    authorized_id: str
    html: str


class VtopClient:
    """A thin, session-bound HTTP client for VTOP."""

    def __init__(
        self,
        *,
        base_url: str = BASE_URL,
        timeout: float = 25.0,
        min_interval: float = 0.8,
        transport: httpx.BaseTransport | None = None,
        session: Session | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.min_interval = min_interval
        self.session: Session | None = None
        self._last_request = 0.0
        # One client is shared by tool calls and the keep-alive thread, and the
        # pacing state is not thread-safe on its own.
        self._lock = threading.Lock()
        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            follow_redirects=False,
            transport=transport,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
                "Origin": self.base_url,
                "Referer": f"{self.base_url}{ep.CONTENT.path}",
            },
        )
        if session is not None:
            self.bind(session)

    # -- lifecycle -----------------------------------------------------------
    def __enter__(self) -> "VtopClient":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    # -- session binding -----------------------------------------------------
    def bind(self, session: Session) -> None:
        """Attach a session: install its cookies and remember its tokens."""
        self.session = session
        self._http.cookies.clear()
        for cookie in session.cookies:
            try:
                self._http.cookies.set(
                    cookie.name,
                    cookie.value,
                    domain=cookie.domain or "vtop.vit.ac.in",
                    path=cookie.path or "/",
                )
            except (TypeError, ValueError):  # pragma: no cover - malformed cookie
                log.debug("skipped unbindable cookie %s", cookie.name)
        SECRETS.register(session.csrf, session.authorized_id, session.username)

    def require_session(self) -> Session:
        if self.session is None:
            raise SessionMissing()
        return self.session

    # -- low-level transport -------------------------------------------------
    def _pace(self) -> None:
        wait = self.min_interval - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)

    @staticmethod
    def _is_auth_redirect(response: httpx.Response) -> bool:
        if not response.is_redirect:
            return False
        location = (response.headers.get("location") or "").lower()
        return any(marker in location for marker in _AUTH_MARKERS)

    def _send(self, method: str, path: str, **kwargs) -> httpx.Response:
        """One logical request, following redirects by hand."""
        with self._lock:
            return self._send_locked(method, path, **kwargs)

    def _send_locked(self, method: str, path: str, **kwargs) -> httpx.Response:
        url: str = path
        data = kwargs.pop("data", None)
        for _hop in range(_MAX_REDIRECTS + 1):
            self._pace()
            started = time.monotonic()
            try:
                response = self._http.request(method, url, data=data, **kwargs)
            except httpx.TimeoutException as exc:
                raise VtopUnavailable("VTOP did not answer in time.") from exc
            except httpx.TransportError as exc:
                raise VtopUnavailable(
                    f"Could not reach VTOP ({type(exc).__name__})."
                ) from exc
            finally:
                self._last_request = time.monotonic()

            log.debug(
                "http %s %s -> %s (%.0fms)",
                method,
                url,
                response.status_code,
                (time.monotonic() - started) * 1000,
            )

            if self._is_auth_redirect(response):
                raise SessionExpired(
                    "VTOP redirected this request to the login page."
                )
            if response.status_code in (401, 403):
                raise SessionExpired(f"VTOP refused the request (HTTP {response.status_code}).")
            if response.status_code >= 500:
                raise VtopUnavailable(f"VTOP returned HTTP {response.status_code}.")
            if not response.is_redirect:
                return response

            location = response.headers.get("location") or ""
            if not location:  # pragma: no cover - defensive
                return response
            url = urljoin(str(response.url), location)
            method, data = "GET", None

        raise UnexpectedResponse("VTOP redirect looped more than five times.")

    # -- authentication ------------------------------------------------------
    @staticmethod
    def parse_cookie_header(raw: str) -> list[Cookie]:
        """Turn a pasted ``Cookie:`` header (or a bare JSESSIONID) into cookies."""
        raw = (raw or "").strip()
        if raw.lower().startswith("cookie:"):
            raw = raw.split(":", 1)[1].strip()
        if "\n" in raw:  # pasted a whole header block by accident
            raw = next((line for line in raw.splitlines() if "=" in line), raw)

        jar = SimpleCookie()
        try:
            jar.load(raw)
        except Exception:  # pragma: no cover - SimpleCookie is strict about junk
            jar = SimpleCookie()

        cookies = [Cookie(name=key, value=morsel.value) for key, morsel in jar.items()]
        if not cookies and raw and "=" not in raw:
            # A bare JSESSIONID value: the most common paste.
            cookies = [Cookie(name="JSESSIONID", value=raw)]
        if not any(cookie.name == "JSESSIONID" for cookie in cookies):
            raise LoginRejected(
                "That paste has no JSESSIONID in it.",
                hint="Copy the whole `Cookie:` request header, or just the JSESSIONID value.",
            )
        return cookies

    def authenticate(self, cookies: Iterable[Cookie], *, landing_url: str | None = None) -> Session:
        """Verify pasted cookies against ``/vtop/content`` and build a session."""
        cookie_list = list(cookies)
        for cookie in cookie_list:
            SECRETS.register(cookie.value)
        self.session = Session(
            csrf="",
            authorized_id="",
            cookies=cookie_list,
            username=None,
        )
        self._http.cookies.clear()
        for cookie in cookie_list:
            self._http.cookies.set(
                cookie.name,
                cookie.value,
                domain=cookie.domain or "vtop.vit.ac.in",
                path=cookie.path or "/",
            )

        url_csrf, url_authorized = (None, None)
        if landing_url:
            url_csrf, url_authorized = tokens_from_url(landing_url)

        try:
            probe = self.probe(fallback_csrf=url_csrf, fallback_authorized=url_authorized)
        except SessionExpired as exc:
            # Right context for a *login attempt*: the paste was wrong or stale,
            # not "your session expired while you were working".
            raise LoginRejected(
                "VTOP served the login page instead of your account.",
                hint="Copy the JSESSIONID from a tab where VTOP is currently logged in "
                "(the cookie changes every login, so an older value will not work).",
            ) from exc
        self.session.csrf = probe.csrf
        self.session.authorized_id = probe.authorized_id
        self.session.replace_cookies_from(self._http)
        SECRETS.register(probe.csrf, probe.authorized_id)
        return self.session

    def probe(
        self,
        *,
        fallback_csrf: str | None = None,
        fallback_authorized: str | None = None,
    ) -> Probe:
        """Fetch the authenticated shell and read tokens out of it.

        Raises :class:`SessionExpired` if VTOP bounces us to the login page.
        ``fallback_*`` values cover the case where the shell renders tokens
        only in the URL rather than in the body.
        """
        response = self._send("GET", ep.CONTENT.path)
        body = response.text

        if response.status_code != 200:
            raise UnexpectedResponse(
                f"`/vtop/content` answered HTTP {response.status_code} instead of the app shell."
            )
        if looks_like_login_page(body) and len(body) < 80_000:
            raise SessionExpired(
                "The cookies authenticated nothing — VTOP handed back the login page."
            )

        try:
            csrf = csrf_from_html(body, source="/vtop/content")
        except Exception:
            if not fallback_csrf:
                raise
            csrf = fallback_csrf

        authorized = authorized_id_from_html(body) or fallback_authorized
        if not authorized:
            raise UnexpectedResponse(
                "The app shell carried no authorizedID.",
                hint="Log in once more in the browser, then copy the full URL you land on "
                "and pass it with `vtop login --url <that url>`.",
            )
        return Probe(csrf=csrf, authorized_id=authorized, html=body)

    def liveness(self) -> bool:
        """Cheap check that the bound session still works."""
        if self.session is None:
            return False
        try:
            probe = self.probe(
                fallback_csrf=self.session.csrf,
                fallback_authorized=self.session.authorized_id,
            )
        except SessionExpired:
            return False
        if probe.authorized_id != self.session.authorized_id:
            return False
        if probe.csrf != self.session.csrf:
            self.session.csrf = probe.csrf
            SECRETS.register(probe.csrf)
        return True

    # -- data ----------------------------------------------------------------
    def _dashboard_body(self) -> dict[str, str]:
        session = self.require_session()
        return {
            "authorizedID": session.authorized_id,
            "_csrf": session.csrf,
            "x": email.utils.formatdate(time.time(), usegmt=True),
        }

    def fetch(self, endpoint: Endpoint, **overrides: str) -> str:
        """Fetch one endpoint and return its raw body, or raise a typed error.

        ``overrides`` are extra form fields and must be declared in
        ``endpoint.params``; that guard turns a typo into a local error instead
        of a puzzling empty response from the portal.
        """
        self.require_session()
        unknown = set(overrides) - set(endpoint.params)
        if unknown:
            raise ValueError(
                f"{endpoint.name} does not accept {sorted(unknown)}; "
                f"declared params: {list(endpoint.params)}"
            )
        if endpoint.method == "GET":
            response = self._send("GET", endpoint.path)
        else:
            body = self._dashboard_body()
            body.update({key: str(value) for key, value in overrides.items()})
            response = self._send(
                "POST",
                endpoint.path,
                data=body,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                    "X-Requested-With": "XMLHttpRequest",
                },
            )

        if response.status_code != 200:
            raise UnexpectedResponse(
                f"{endpoint.name} answered HTTP {response.status_code}.",
                hint="Run `vtop capture` to see what VTOP actually returned.",
            )

        body = response.text
        if looks_like_login_page(body) and len(body) < 80_000:
            raise SessionExpired(f"{endpoint.name} returned the login page.")
        if not body.strip():
            if endpoint.allow_empty:
                return ""
            raise UnexpectedResponse(
                f"{endpoint.name} returned an empty body.",
                hint="The session may be half-alive; run `vtop status`.",
            )
        return body

    def fetch_text(self, name: str) -> str:
        return self.fetch(ep.lookup(name))

    def post_form(self, path: str, fields: dict[str, str]) -> httpx.Response:
        """POST a form-encoded write, with the same guards as :meth:`post_multipart`."""
        session = self.require_session()
        data = dict(fields)
        data.setdefault("authorizedID", session.authorized_id)
        data.setdefault("_csrf", session.csrf)
        data.setdefault("x", email.utils.formatdate(time.time(), usegmt=True))

        with self._lock:
            self._pace()
            try:
                response = self._http.post(
                    path,
                    data=data,
                    headers={
                        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                        "X-Requested-With": "XMLHttpRequest",
                        "Referer": f"{self.base_url}{ep.CONTENT.path}",
                    },
                )
            except httpx.TimeoutException as exc:
                raise SessionExpired(
                    "VTOP did not answer the submission in time.",
                    hint="The leave may or may not have been recorded. Check the portal before retrying.",
                ) from exc
            except httpx.TransportError as exc:
                raise VtopUnavailable(f"Could not reach VTOP ({type(exc).__name__}).") from exc
            finally:
                self._last_request = time.monotonic()

        if self._is_auth_redirect(response):
            raise SessionExpired("The submission was redirected to the login page.")
        return response

    def post_multipart(
        self,
        path: str,
        *,
        fields: dict[str, str],
        upload_name: str,
        upload_path,
        upload_mime: str,
    ) -> httpx.Response:
        """POST a multipart form — used only by the handful of typed writes.

        Kept deliberately separate from :meth:`fetch`: reads go through a
        guarded GET/POST path, writes through this one, so nothing can drift
        into "send arbitrary form fields anywhere".
        """
        session = self.require_session()
        self._lock.acquire()
        self._pace()
        data = dict(fields)
        data.setdefault("authorizedID", session.authorized_id)
        data.setdefault("_csrf", session.csrf)
        try:
            with open(upload_path, "rb") as handle:
                response = self._http.post(
                    path,
                    data=data,
                    files={upload_name: (upload_path.name, handle.read(), upload_mime)},
                    headers={"X-Requested-With": "XMLHttpRequest", "Referer": f"{self.base_url}{ep.CONTENT.path}"},
                )
        except httpx.TimeoutException as exc:
            raise VtopUnavailable("VTOP did not answer the submission in time.") from exc
        except httpx.TransportError as exc:
            raise VtopUnavailable(f"Could not reach VTOP ({type(exc).__name__}).") from exc
        finally:
            self._last_request = time.monotonic()
            self._lock.release()

        if self._is_auth_redirect(response):
            raise SessionExpired("The submission was redirected to the login page.")
        if looks_like_login_page(response.text or "") and len(response.text) < 80_000:
            raise SessionExpired("The submission returned the login page.")
        return response

    def fetch_route(self, route: str) -> str:
        """Fetch any menu route by its ``data-url`` path.

        Menu items are inconsistent: most accept a POST with the session body,
        a few answer only to GET. Try POST, then GET, and treat a login-page
        body as an expired session like everywhere else.
        """
        self.require_session()
        path = "/vtop/" + route.lstrip("/")
        response = self._send(
            "POST",
            path,
            data=self._dashboard_body(),
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        if response.status_code in (404, 405):
            response = self._send("GET", path)
        if response.status_code != 200:
            raise UnexpectedResponse(
                f"{route} answered HTTP {response.status_code}.",
                hint="Some menu items only exist for certain students or terms.",
            )
        body = response.text
        if looks_like_login_page(body) and len(body) < 80_000:
            raise SessionExpired(f"{route} returned the login page.")
        return body
