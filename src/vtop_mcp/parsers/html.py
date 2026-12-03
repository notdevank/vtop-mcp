"""HTML helpers shared by every parser.

VTOP's fragments are nested cards and tables with no ids and generated class
names, so parsing is written against *shape* — a table's header row, a card's
title span — rather than against selectors that will rot next semester.

Three lessons from real captures are baked in here:

* Most data tables start with a ``#`` index column rendered as
  ``<th scope="row">``, so a row's cells are a mix of ``th`` and ``td``.
  :class:`Table` carries the header row and lets parsers address columns *by
  name* instead of by position.
* VTOP joins adjacent spans with no whitespace (``BMEE210L- Mechatronics``),
  so naive text concatenation loses the boundary. Header-driven parsing keeps
  that from mattering for the columns we care about.
* A header row is not always a header: some tables put plain ``<td>`` cells
  inside ``<thead>``, and others keep the header as the first body row. One
  normaliser (:func:`with_header`) handles both.

Nothing here imports a third-party library: the tree comes from
:mod:`vtop_mcp.htmldom`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..htmldom import Node, direct_cells, inside_thead, parse, visible_text

_WHITESPACE_RE = re.compile(r"\s+")
_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")
_TRAILING_NUMBER_RE = re.compile(r"^(.*?)\s*(-?\d+(?:\.\d+)?)$")


def document(markup: str) -> Node:
    """Parse a fragment or a whole document into a queryable tree."""
    return parse(markup)


def text(node) -> str:
    """Visible text of a node, with whitespace collapsed and scripts skipped."""
    if node is None:
        return ""
    if isinstance(node, str):
        return _WHITESPACE_RE.sub(" ", node).strip()
    return visible_text(node)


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
    """Split ``"Label : value"`` on the last colon.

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


def _row_cells(row: Node) -> tuple[list[str], bool]:
    """Values of a row, and whether the row is a header.

    VTOP is inconsistent: some tables use ``<th>``, others put plain ``<td>``
    inside ``<thead>``. Both are headers.
    """
    cells = direct_cells(row)
    values = [text(cell) for cell in cells]
    all_headers = bool(cells) and (
        all(cell.tag == "th" for cell in cells) or inside_thead(row)
    )
    return values, all_headers


def parse_tables(root: Node) -> list[Table]:
    """Every table in the tree, with its header row lifted out."""
    collected: list[Table] = []
    for node in root.find_all("table"):
        table = Table()
        seen_header = False
        for row in node.find_all("tr"):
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


def data_table(root: Node, *needles: str) -> Table | None:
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


def with_header(table: Table) -> tuple[list[str], list[list[str]]]:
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


def key_values(root: Node, *, max_label: int = 60) -> dict[str, str]:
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


def list_items(root: Node, class_hint: str = "list-group-item") -> list[str]:
    """Text of list items, preferring ones carrying ``class_hint``."""
    nodes = [item for item in root.find_all("li") if item.has_class(class_hint)]
    if not nodes:
        nodes = root.find_all("li")
    return [value for value in (text(node) for node in nodes) if value]


def badge_text(root: Node, pattern: str) -> str | None:
    """Find a short element whose text matches ``pattern`` (semester badges)."""
    regex = re.compile(pattern, re.IGNORECASE)
    for node in root.find_all("span", "div"):
        candidate = text(node)
        if candidate and len(candidate) <= 40 and regex.search(candidate):
            return candidate
    return None


def strip_index_cell(row: list[str]) -> list[str]:
    """Drop a leading ``#`` cell (``"1"``, ``"2"``…) when positional parsing is needed."""
    cells = list(row)
    if len(cells) > 2 and cells[0].strip().rstrip(".").isdigit():
        return cells[1:]
    return cells
