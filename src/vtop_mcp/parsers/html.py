"""HTML helpers shared by every parser.

VTOP's fragments are nested cards and tables with no ids and generated class
names, so parsing is written against *shape* — a table's header row, a card's
title span — rather than against selectors that will rot next semester.

Two lessons from the first real capture are baked in here:

* Most data tables start with a ``#`` index column rendered as
  ``<th scope="row">``, so a row's cells are a mix of ``th`` and ``td``. The
  :class:`Table` type carries the header row and lets parsers address columns
  *by name* instead of by position.
* VTOP joins adjacent spans with no whitespace (``BMEE210L- Mechatronics``),
  so naive text concatenation loses the boundary. Header-driven parsing keeps
  that from mattering for the columns we care about.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from lxml import html as lxml_html

_WHITESPACE_RE = re.compile(r"\s+")
_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")
_TRAILING_NUMBER_RE = re.compile(r"^(.*?)\s*(-?\d+(?:\.\d+)?)$")


def document(markup: str) -> lxml_html.HtmlElement:
    """Parse a fragment or a whole document into a queryable tree."""
    return lxml_html.fromstring(markup or "<html></html>")


_NON_VISIBLE = {"script", "style", "noscript", "template"}


def text(node) -> str:
    """Visible text of a node, with whitespace collapsed.

    ``text_content()`` includes the contents of ``<script>`` and ``<style>``,
    which is how VTOP pages end up "starting with" a CSS rule or a jQuery blob
    (every screen carries both). They are skipped here instead.
    """
    if node is None:
        return ""
    if isinstance(node, str):
        return _WHITESPACE_RE.sub(" ", node).strip()

    parts: list[str] = []

    def walk(element) -> None:
        if element.tag in _NON_VISIBLE:
            return
        if element.text:
            parts.append(element.text)
        for child in element:
            walk(child)
            if child.tail:
                parts.append(child.tail)

    walk(node)
    return _WHITESPACE_RE.sub(" ", " ".join(parts)).strip()


def number(raw: str) -> float | None:
    """First number in a string, or ``None``."""
    match = _NUMBER_RE.search(raw or "")
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:  # pragma: no cover - the regex guarantees a number
        return None


def split_label_value(raw: str) -> tuple[str, str]:
    """Split ``"Label : value"`` on the last colon (labels may contain colons).

    Falls back to "split before the trailing number" because VTOP renders some
    rows as two spans with no colon between them at all
    (``"Non-graded Core Requirement"`` + ``"9.0"``).
    """
    if ":" in raw:
        label, _, value = raw.rpartition(":")
        return label.strip(), value.strip()
    match = _TRAILING_NUMBER_RE.match(raw.strip())
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return raw.strip(), ""


@dataclass(slots=True)
class Table:
    """One ``<table>``: an optional header row and the data rows under it."""

    headers: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)

    def column(self, *needles: str) -> int | None:
        """Index of the first header containing any needle (case-insensitive)."""
        for index, header in enumerate(self.headers):
            lowered = header.lower()
            if any(needle in lowered for needle in needles):
                return index
        return None

    @staticmethod
    def cell(row: list[str], index: int | None) -> str:
        if index is None or index < 0 or index >= len(row):
            return ""
        return row[index]

    def value(self, row: list[str], *needles: str) -> str:
        return self.cell(row, self.column(*needles))

    @property
    def usable(self) -> bool:
        return bool(self.rows)


def _inside_thead(row) -> bool:
    parent = row.getparent()
    return parent is not None and parent.tag == "thead"


def _row_cells(row) -> tuple[list[str], bool]:
    """Values of a row, and whether the row is a header.

    VTOP is inconsistent: some tables use ``<th>``, others put plain ``<td>``
    inside ``<thead>``. Both are headers.
    """
    cells = row.xpath("./td|./th")
    values = [text(cell) for cell in cells]
    all_headers = bool(cells) and (
        all(cell.tag == "th" for cell in cells) or _inside_thead(row)
    )
    return values, all_headers


def parse_tables(root: lxml_html.HtmlElement) -> list[Table]:
    """Every table in the tree, with its header row lifted out."""
    collected: list[Table] = []
    for node in root.xpath("//table"):
        table = Table()
        seen_header = False
        for row in node.xpath(".//tr"):
            values, all_headers = _row_cells(row)
            if not any(values):
                continue
            if not seen_header and all_headers and len(values) >= 2:
                table.headers = values
                seen_header = True
                continue
            table.rows.append(values)
        if table.rows or table.headers:
            collected.append(table)
    return collected


def data_table(root: lxml_html.HtmlElement, *needles: str) -> Table | None:
    """First table whose headers mention a needle, even when it has no rows.

    An empty table with the right headers is a *legitimate empty result* (VTOP
    renders "no upcoming assignments" as a header row with an empty tbody), so
    it is returned rather than skipped.
    """
    for table in parse_tables(root):
        if needles:
            if table.column(*needles) is None:
                continue
            return table
        if table.rows:
            return table
    return None


def with_header(table: "Table") -> tuple[list[str], list[list[str]]]:
    """Split a table into ``(header, body)`` whichever way the header was found.

    ``parse_tables`` lifts a header only when the row looks like one; tables
    whose header is a plain ``<td>`` row keep it as the first body row. Every
    caller needs the same normalisation, and getting it wrong silently builds a
    column map out of a data row.
    """
    if table.headers:
        return table.headers, list(table.rows)
    if table.rows:
        return list(table.rows[0]), list(table.rows[1:])
    return [], []


def key_values(root: lxml_html.HtmlElement, *, max_label: int = 60) -> dict[str, str]:
    """Tolerant label/value flattening across every two-column row on a page."""
    values: dict[str, str] = {}
    for table in parse_tables(root):
        header, body = with_header(table)
        for row in ([header] if header else []) + body:
            if len(row) < 2:
                continue
            label = row[0].strip().rstrip(":")
            value = row[1].strip()
            if not label or not value or len(label) > max_label:
                continue
            # A "value" longer than a sentence is page prose, not a field.
            if len(value) > 300:
                continue
            values.setdefault(label, value)
    return values


def list_items(root: lxml_html.HtmlElement, class_hint: str = "list-group-item") -> list[str]:
    """Text of list items, preferring ones carrying ``class_hint``."""
    nodes = root.xpath(f"//li[contains(@class, '{class_hint}')]")
    if not nodes:
        nodes = root.xpath("//li")
    return [value for value in (text(node) for node in nodes) if value]


def badge_text(root: lxml_html.HtmlElement, pattern: str) -> str | None:
    """Find a short element whose text matches ``pattern`` (semester badges)."""
    regex = re.compile(pattern, re.IGNORECASE)
    for node in root.xpath("//span|//div[contains(@class,'badge')]"):
        candidate = text(node)
        if candidate and len(candidate) <= 40 and regex.search(candidate):
            return candidate
    return None


def strip_index_cell(row: Iterable[str]) -> list[str]:
    """Drop a leading ``#`` cell (``"1"``, ``"2"``…) when positional parsing is needed."""
    cells = list(row)
    if len(cells) > 2 and cells[0].strip().rstrip(".").isdigit():
        return cells[1:]
    return cells
