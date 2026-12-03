"""Client behaviour against a fake VTOP (httpx.MockTransport).

These are the tests that encode the important promises: a redirect to the
login page means *expired*, a login page served with 200 also means expired,
and dashboard calls carry the session's own tokens and nothing else.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from vtop_mcp import endpoints as ep
from vtop_mcp.client import VtopClient
from vtop_mcp.errors import LoginRejected, SessionExpired, SessionMissing, VtopUnavailable
from vtop_mcp.session import Cookie, Session

FIXTURES = Path(__file__).parent / "fixtures"

import urllib.parse

from vtop_mcp.client import Request, Response


def resp(status: int = 200, text: str = "", headers: dict | None = None) -> Response:
    return Response(status=status, body=text.encode(), headers=headers or {}, url="https://vtop.vit.ac.in/")


def transport(handler):
    """Adapt a handler that returns our Response objects."""

    def send(request: Request) -> Response:
        return handler(request)

    return send


def path_of(request: Request) -> str:
    return urllib.parse.urlparse(request.url).path

CONTENT_HTML = (FIXTURES / "content.html").read_text()
LOGIN_HTML = (FIXTURES / "login.html").read_text()
CGPA_HTML = (FIXTURES / "cgpa.html").read_text()

AUTHORIZED = "9f8e7d6c-5b4a-3210-9876-543210fedcba"
CSRF = "11111111-2222-3333-4444-555555555555"


def _client(handler, **kwargs) -> VtopClient:
    return VtopClient(transport=transport(handler), min_interval=0, **kwargs)


def _session() -> Session:
    return Session(
        csrf=CSRF,
        authorized_id=AUTHORIZED,
        cookies=[Cookie(name="JSESSIONID", value="ABC123def456")],
    )


# ------------------------------------------------------------------ login
def test_authenticate_harvests_tokens_and_cookies():
    def handler(request: httpx.Request) -> httpx.Response:
        assert path_of(request) == "/vtop/content"
        return resp(200, CONTENT_HTML)

    client = _client(handler)
    try:
        session = client.authenticate([Cookie(name="JSESSIONID", value="ABC123def456")])
    finally:
        client.close()

    assert session.csrf == CSRF
    assert session.authorized_id == AUTHORIZED
    assert any(cookie.name == "JSESSIONID" for cookie in session.cookies)


def test_authenticate_rejects_login_page_served_with_200():
    def handler(request: httpx.Request) -> httpx.Response:
        return resp(200, LOGIN_HTML)

    client = _client(handler)
    with pytest.raises(LoginRejected):
        client.authenticate([Cookie(name="JSESSIONID", value="stale-value")])
    client.close()


def test_authenticate_rejects_redirect_to_login():
    def handler(request: httpx.Request) -> httpx.Response:
        return resp(302, '', {"location": "/vtop/login"})

    client = _client(handler)
    with pytest.raises(LoginRejected):
        client.authenticate([Cookie(name="JSESSIONID", value="stale-value")])
    client.close()


def test_authenticate_falls_back_to_url_tokens_when_body_has_none():
    def handler(request: httpx.Request) -> httpx.Response:
        return resp(200, "<div>app shell with no tokens</div>")

    url = f"https://vtop.vit.ac.in/vtop/init/page?authorizedID={AUTHORIZED}&_csrf={CSRF}"
    client = _client(handler)
    try:
        session = client.authenticate(
            [Cookie(name="JSESSIONID", value="ABC123def456")], landing_url=url
        )
    finally:
        client.close()
    assert session.authorized_id == AUTHORIZED
    assert session.csrf == CSRF


# ------------------------------------------------------------ cookie pasting
def test_parse_cookie_header_with_two_cookies():
    cookies = VtopClient.parse_cookie_header("JSESSIONID=ABC123def456; SERVERID=s1")
    assert {cookie.name for cookie in cookies} == {"JSESSIONID", "SERVERID"}


def test_parse_cookie_header_strips_the_header_prefix():
    cookies = VtopClient.parse_cookie_header("Cookie: JSESSIONID=ABC123def456")
    assert cookies[0].value == "ABC123def456"


def test_parse_bare_jsessionid_value():
    cookies = VtopClient.parse_cookie_header("ABC123def456")
    assert [(cookie.name, cookie.value) for cookie in cookies] == [("JSESSIONID", "ABC123def456")]


def test_parse_cookie_header_without_jsessionid_is_refused():
    with pytest.raises(LoginRejected):
        VtopClient.parse_cookie_header("SERVERID=s1; lang=en")


# ------------------------------------------------------------------ data
def test_fetch_posts_session_tokens_and_xhr_headers():
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["body"] = request.body.decode()
        seen["xhr"] = request.headers.get("X-Requested-With", "")
        return resp(200, CGPA_HTML)

    client = _client(handler, session=_session())
    try:
        body = client.fetch(ep.CGPA_CREDITS)
    finally:
        client.close()

    assert "Total Credits Required" in body
    assert seen["method"] == "POST"
    assert f"authorizedID={AUTHORIZED}" in seen["body"]
    assert f"_csrf={CSRF}" in seen["body"]
    assert seen["xhr"] == "XMLHttpRequest"


def test_fetch_without_session_raises():
    client = _client(lambda request: resp(200, ""))
    with pytest.raises(SessionMissing):
        client.fetch(ep.CGPA_CREDITS)
    client.close()


def test_fetch_redirect_to_login_is_a_session_expiry():
    def handler(request: httpx.Request) -> httpx.Response:
        if path_of(request) == "/vtop/get/dashboard/current/cgpa/credits":
            return resp(302, '', {"location": "/vtop/login"})
        return resp(200, CGPA_HTML)

    client = _client(handler, session=_session())
    with pytest.raises(SessionExpired):
        client.fetch(ep.CGPA_CREDITS)
    client.close()


def test_fetch_empty_body_is_not_silently_empty_data():
    client = _client(lambda request: resp(200, "  "), session=_session())
    with pytest.raises(Exception):
        client.fetch(ep.CGPA_CREDITS)
    client.close()


def test_5xx_is_reported_as_unavailable():
    client = _client(lambda request: resp(503), session=_session())
    with pytest.raises(VtopUnavailable):
        client.fetch(ep.CGPA_CREDITS)
    client.close()


# --------------------------------------------------------------- liveness
def test_liveness_true_when_shell_matches():
    client = _client(lambda request: resp(200, CONTENT_HTML), session=_session())
    try:
        assert client.liveness() is True
    finally:
        client.close()


def test_liveness_false_when_redirected():
    client = _client(
        lambda request: resp(302, '', {"location": "/vtop/login"}),
        session=_session(),
    )
    try:
        assert client.liveness() is False
    finally:
        client.close()


# --------------------------------------------------------------- redirects
def test_redirect_chain_is_followed_internally():
    hops: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hops.append(path_of(request))
        if path_of(request) == "/vtop/content":
            return resp(302, '', {"location": "/vtop/init/page"})
        return resp(200, CONTENT_HTML)

    client = _client(handler, session=_session())
    try:
        assert client.liveness() is True
    finally:
        client.close()
    assert hops == ["/vtop/content", "/vtop/init/page"]
