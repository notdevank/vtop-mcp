"""Registered courses for one semester, with slot, venue and faculty.

Captured shape (``/vtop/processViewTimeTable``, 2026-12-03):

    Sl.No | Class Group | Course | L T P J C | Category | Course Option | Class Id | Slot/ Venue | Faculty Details
    1 | General (Semester) | BMEE210L - Mechatronics and Measurement Systems ( Theory Only ) |
        3 0 0 0 3.0 | Discipline Core | Regular | VL2026270503975 | A1+TA1 - MB218 | CHINMAYA SAHU - SMEC

The same response also carries a second table of dropped courses and a third
which is the visual week grid. The grid is deliberately ignored: the slot per
course above is what a reader wants, and the grid is a rendering of exactly
that.
"""

from __future__ import annotations

import re

from ..errors import ParseFailed
from ..models import Timetable, TimetableEntry
from .html import data_table, document, parse_tables

_KIND_RE = re.compile(r"\(([^)]+)\)\s*$")
_CODE_TITLE_RE = re.compile(r"^([A-Z]{2,4}\d{3,5}[A-Z]?)\s*[-–—:]\s*(.+)$")


def split_course_cell(cell: str) -> tuple[str, str, str]:
    """``"BMEE210L - Mech ( Theory Only )"`` -> ``(code, title, kind)``."""
    raw = (cell or "").strip()
    kind = ""
    kind_match = _KIND_RE.search(raw)
    if kind_match:
        kind = kind_match.group(1).strip()
        raw = raw[: kind_match.start()].strip()

    match = _CODE_TITLE_RE.match(raw)
    if match:
        return match.group(1), match.group(2).strip(" -–—:"), kind
    return "", raw.strip(" -–—:"), kind


def split_slot_cell(cell: str) -> tuple[str, str]:
    """``"A1+TA1 - MB218"`` -> ``("A1+TA1", "MB218")``."""
    raw = (cell or "").strip()
    if " - " in raw:
        slot, _, venue = raw.partition(" - ")
        return slot.strip(), venue.strip()
    return raw, ""


def parse_timetable(markup: str, *, semester: str | None = None) -> Timetable:
    root = document(markup)
    table = data_table(root, "course", "slot")
    if table is None:
        seen = ", ".join(header for t in parse_tables(root) for header in t.headers)
        raise ParseFailed(
            "The timetable response contained no course table.",
            hint=f"Tables seen: [{seen or 'none'}]. "
            "Run `vtop capture --endpoint timetable_page` and inspect the file.",
        )

    entries: list[TimetableEntry] = []
    for row in table.rows:
        raw_course = table.value(row, "course")
        code, title, kind = split_course_cell(raw_course)
        if not code and not title:
            continue
        if title.lower().startswith("course"):
            continue
        slot, venue = split_slot_cell(table.value(row, "slot"))
        entries.append(
            TimetableEntry(
                code=code,
                title=title,
                kind=kind,
                credits=table.value(row, "l t p j c", "credit"),
                category=table.value(row, "category"),
                class_group=table.value(row, "class group", "group"),
                class_id=table.value(row, "class id", "classid"),
                slot=slot,
                venue=venue,
                faculty=table.value(row, "faculty"),
            )
        )

    if not entries:
        raise ParseFailed(
            "A timetable table was present but every row was skipped.",
            hint="Run `vtop capture --endpoint timetable_page` and inspect the file.",
        )

    return Timetable(semester=semester, courses=entries, dropped=_parse_dropped(root))


def _parse_dropped(root) -> list[TimetableEntry]:
    """Dropped courses: a separate table whose first row names the columns.

    Its header cells are plain ``<td>`` in a bare ``<tr>``, so it is detected by
    content ("Dropped TimeStamp") rather than by ``<thead>``.
    """
    for table in parse_tables(root):
        rows = ([table.headers] if table.headers else []) + table.rows
        if not rows:
            continue
        header = [cell.lower() for cell in rows[0]]
        if not any("dropped" in cell for cell in header):
            continue
        code_at = next((i for i, cell in enumerate(header) if "code" in cell), 1)
        title_at = next((i for i, cell in enumerate(header) if "title" in cell), 2)
        class_at = next((i for i, cell in enumerate(header) if "class id" in cell), 3)
        dropped: list[TimetableEntry] = []
        for row in rows[1:]:
            if len(row) <= max(code_at, title_at) or not row[code_at].strip():
                continue
            dropped.append(
                TimetableEntry(
                    code=row[code_at].strip(),
                    title=row[title_at].strip(),
                    class_id=row[class_at].strip() if len(row) > class_at else "",
                )
            )
        return dropped
    return []
