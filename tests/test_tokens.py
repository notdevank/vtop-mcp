"""Token extraction: hidden inputs, inline JS, and landing URLs."""

from __future__ import annotations

from pathlib import Path

import pytest

from vtop_mcp.errors import ParseFailed
from vtop_mcp.tokens import (
    authorized_id_from_html,
    csrf_from_html,
    looks_like_login_page,
    mask,
    tokens_from_url,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_csrf_from_hidden_input():
    markup = '<form><input type="hidden" name="_csrf" value="f1b9bcc3-cc26-4eea-bfad-3cd69e2707f5"/></form>'
    assert csrf_from_html(markup) == "f1b9bcc3-cc26-4eea-bfad-3cd69e2707f5"


def test_csrf_from_inline_js():
    markup = '<script>var csrfValue = "11111111-2222-3333-4444-555555555555";</script>'
    assert csrf_from_html(markup) == "11111111-2222-3333-4444-555555555555"


def test_csrf_rejects_implausible_token():
    with pytest.raises(ParseFailed):
        csrf_from_html('<input type="hidden" name="_csrf" value="x"/>')


def test_csrf_on_empty_body_says_which_page():
    with pytest.raises(ParseFailed) as caught:
        csrf_from_html("   ", source="/vtop/content")
    assert "/vtop/content" in str(caught.value)


def test_authorized_id_from_hidden_input():
    html = (FIXTURES / "content.html").read_text()
    assert authorized_id_from_html(html) == "9f8e7d6c-5b4a-3210-9876-543210fedcba"


def test_authorized_id_from_js_variable():
    html = '<script>let id = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee";</script>'
    assert authorized_id_from_html(html) == "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def test_authorized_id_absent_is_none():
    assert authorized_id_from_html("<div>nothing here</div>") is None


def test_tokens_from_url():
    url = "https://vtop.vit.ac.in/vtop/init/page?authorizedID=9f8e7d6c-5b4a-3210-9876-543210fedcba&_csrf=11111111-2222-3333-4444-555555555555"
    csrf, authorized = tokens_from_url(url)
    assert authorized == "9f8e7d6c-5b4a-3210-9876-543210fedcba"
    assert csrf == "11111111-2222-3333-4444-555555555555"


def test_tokens_from_url_without_tokens():
    assert tokens_from_url("https://vtop.vit.ac.in/vtop/content") == (None, None)


def test_login_page_detection():
    assert looks_like_login_page((FIXTURES / "login.html").read_text())
    assert not looks_like_login_page((FIXTURES / "content.html").read_text())


def test_mask_keeps_a_receipt_without_leaking():
    assert mask("9f8e7d6c-5b4a-3210-9876-543210fedcba") == "…dcba"
    assert mask("") == ""
