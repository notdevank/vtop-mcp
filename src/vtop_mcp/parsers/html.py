"""HTML helpers shared by every parser.

VTOP's fragments are nested cards and tables with no ids and generated class
names, so parsing is written against *shape* (a table's rows, a list's
label/value pairs) rather than against selectors that will rot. Every helper is
total: it returns empty/None instead of raising. The parser that owns a shape
decides when "nothing found" is a failure.
"""

from __future__ import annotations

import re
from typing import Iterable

from lxml import html as lxml_html

_WHITESPACE_RE = re.compile(r"\s+")
_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


def document(markup: str) -> lxml_html.HtmlElement:
    """Parse a fragment or a whole document into a queryable tree."""
    return lxml_html.fromstring(markup or "<html></html>")


def text(node) -> str:
    """Collapse all whitespace in a node's text content."""
    if node is None:
        return ""
    if isinstance(node, str):
        return _WHITESPACE_RE.sub(" ", node).strip()
    return _WHITESPACE_RE.sub(" ", node.text_content() or "").strip()


def number(raw: str) -> float | None:
    """First number in a string, or ``None``."""
    match = _NUMBER_RE.search(raw or "")
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:  # pragma: no cover - regex guarantees a number
        return None


def tables(root: lxml_html.HtmlElement) -> list[list[list[str]]]:
    """Every table as ``rows -> cells -> text``, skipping empty tables."""
    collected: list[list[list[str]]] = []
    for table in root.xpath("//table"):
        rows: list[list[str]] = []
        for row in table.xpath(".//tr"):
            cells = [text(cell) for cell in row.xpath("./td|./th")]
            if any(cells):
                rows.append(cells)
        if rows:
            collected.append(rows)
    return collected


def first_table(root: lxml_html.HtmlElement) -> list[list[str]]:
    """The first table with at least two rows (headers + data), else ``[]``."""
    for rows in tables(root):
        if len(rows) >= 2:
            return rows
    return []


def list_items(root: lxml_html.HtmlElement, class_hint: str = "list-group-item") -> list[str]:
    """Text of list items, preferring ones carrying ``class_hint``."""
    nodes = root.xpath(f"//li[contains(@class, '{class_hint}')]")
    if not nodes:
        nodes = root.xpath("//li")
    return [value for value in (text(node) for node in nodes) if value]


def split_label_value(raw: str) -> tuple[str, str]:
    """Split ``"Label : value"`` on the last colon (labels may contain colons)."""
    if ":" not in raw:
        return raw.strip(), ""
    label, _, value = raw.rpartition(":")
    return label.strip(), value.strip()


def pick(row: Iterable[str], index: int) -> str:
    values = list(row)
    return values[index] if index < len(values) else ""


def badge_text(root: lxml_html.HtmlElement, pattern: str) -> str | None:
    """Find a short element (span/badge) whose text matches ``pattern``."""
    regex = re.compile(pattern, re.IGNORECASE)
    for node in root.xpath("//span|//div[contains(@class,'badge')]"):
        candidate = text(node)
        if candidate and len(candidate) <= 40 and regex.search(candidate):
            return candidate
    return None
