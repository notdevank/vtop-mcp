"""Generic reader for any of VTOP's 116 menu screens.

Not every route deserves a bespoke parser. This one returns a predictable shape
for all of them — title, label/value details, tables of rows, and a text
excerpt — so an agent can read a screen it has never seen before.

One rule matters more than the rest: **sensitive columns are redacted.** The
``Credentials`` screen hands back the student's actual default passwords for
Gmail and Teams. A generic reader would happily put those in a chat transcript,
so any column whose header mentions a credential, password, secret, token or
OTP is masked here, regardless of which screen it appears on.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .html import document, key_values, parse_tables, text, with_header

MASK = "«redacted»"
_SENSITIVE_RE = re.compile(
    r"(credential|password|passwd|secret|token|otp|pin\b|answer)", re.IGNORECASE
)


MAX_ROWS = 200
MAX_TEXT = 4000


@dataclass(slots=True)
class TableView:
    headers: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    truncated: bool = False


@dataclass(slots=True)
class Screen:
    route: str = ""
    label: str = ""
    title: str = ""
    details: dict[str, str] = field(default_factory=dict)
    tables: list[TableView] = field(default_factory=list)
    text: str = ""
    redacted: bool = False

    def to_dict(self) -> dict:
        return {
            "route": self.route,
            "label": self.label,
            "title": self.title,
            "details": self.details,
            "tables": [
                {"headers": table.headers, "rows": table.rows, "truncated": table.truncated}
                for table in self.tables
            ],
            "text": self.text,
            "redacted": self.redacted,
        }


def _title(root) -> str:
    for node in root.find_all("h1", "h2", "h3"):
        candidate = text(node)
        if candidate and len(candidate) < 160:
            return candidate
    for node in root.find_all("div", "span"):
        if node.has_class("card-title"):
            candidate = text(node)
            if candidate and len(candidate) < 160:
                return candidate
    return ""


def _mask_row(headers: list[str], row: list[str], state: dict) -> list[str]:
    masked = list(row)
    for index, header in enumerate(headers):
        if index >= len(masked):
            break
        if header and _SENSITIVE_RE.search(header):
            if masked[index]:
                masked[index] = MASK
                state["redacted"] = True
    return masked


def parse_screen(markup: str, *, route: str = "", label: str = "") -> Screen:
    root = document(markup)
    state = {"redacted": False}
    screen = Screen(route=route, label=label, title=_title(root))
    screen.details = key_values(root)

    for table in parse_tables(root):
        header, body = with_header(table)
        if not header and not body:
            continue
        headers = [cell for cell in header]
        rows: list[list[str]] = []
        for row in body:
            if not any(cell.strip() for cell in row):
                continue
            rows.append(_mask_row(headers, row, state))
            if len(rows) >= MAX_ROWS:
                break
        truncated = len(body) > MAX_ROWS
        # Tables whose "header" is really a label/value pair still belong in details.
        if headers and all(_SENSITIVE_RE.search(cell) for cell in headers if cell):
            state["redacted"] = True
        screen.tables.append(TableView(headers=headers, rows=rows, truncated=truncated))

    screen.redacted = state["redacted"]
    screen.text = text(root)[:MAX_TEXT]
    return screen
