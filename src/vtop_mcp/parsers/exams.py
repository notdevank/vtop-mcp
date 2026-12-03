"""Exam schedule for one semester.

The response is one table with three kinds of row:

    General (Semester)                                  <- class group
    S.No. | Course Code | … | Seat No.                  <- header
    FAT                                                 <- exam type marker
    1 | BMEE301L | Design of Machine Elements | TH | VL… | A2+TA2+TAA2 |
        13-Nov-2026 | FN1 | 08:45 AM | 09:30 AM - 12:30 PM | TT302 | R5C10 | 66

Group and exam type are carried by single-cell rows, so the parse is a small
state machine over the rows. Columns are resolved from the header row when one
is present and fall back to the documented order when it is not.

**No results is not an error.** For a semester where VTOP has published nothing
(for example one that just started), the endpoint returns the search form with
no table at all. That parses to an empty list.
"""

from __future__ import annotations

import re

from ..models import ExamEntry
from .html import document, parse_tables

_HEADER_HINTS = ("course code", "exam date")
_TYPE_ROW_RE = re.compile(r"^(CAT[-\s]?\d|FAT|FINAL|QUIZ|MID|END\s?SEM|TEE)$", re.IGNORECASE)

_FIELDS = (
    ("sno", ("s.no", "sl.no", "no.")),
    ("code", ("course code",)),
    ("title", ("course title", "title")),
    ("course_type", ("course type", "type")),
    ("class_id", ("class id", "classid")),
    ("slot", ("slot",)),
    ("date", ("exam date", "date")),
    ("session", ("exam session", "session")),
    ("reporting", ("reporting",)),
    ("exam_time", ("exam time",)),
    ("venue", ("venue",)),
    ("seat_location", ("seat location", "location")),
    ("seat", ("seat no", "seat")),
)


def _is_header(row: list[str]) -> bool:
    joined = " ".join(row).lower()
    return all(hint in joined for hint in _HEADER_HINTS)


def _looks_like_type(marker: str) -> bool:
    return bool(_TYPE_ROW_RE.match(marker.strip()))


def parse_exam_schedule(markup: str) -> list[ExamEntry]:
    root = document(markup)
    # The header row sits *inside* the body here (it follows the class-group
    # row), so `data_table`'s header-driven lookup cannot find it. Scan every
    # table for a row that looks like the schedule header instead.
    rows: list[list[str]] = []
    for table in parse_tables(root):
        candidate = ([table.headers] if table.headers else []) + table.rows
        if any(_is_header(row) for row in candidate):
            rows = candidate
            break

    if not rows:
        # Nothing published: VTOP answered with the search form. That is an
        # empty schedule, not a failure.
        return []
    columns: dict[str, int] = {}
    entries: list[ExamEntry] = []
    group = ""
    exam_type = ""

    for row in rows:
        if _is_header(row):
            # Most-specific needle first: "seat no" must win over "seat",
            # which would otherwise match "Seat Location".
            for field, needles in _FIELDS:
                for needle in needles:
                    match = next(
                        (i for i, header in enumerate(row) if needle in header.lower()),
                        None,
                    )
                    if match is not None:
                        columns[field] = match
                        break
            continue

        if len(row) == 1:
            marker = row[0].strip()
            if not marker:
                continue
            if _looks_like_type(marker):
                exam_type = marker.upper()
            else:
                group = marker
            continue

        if not columns or len(row) < 4:
            continue

        def field(name: str) -> str:
            index = columns.get(name)
            return row[index].strip() if index is not None and index < len(row) else ""

        code = field("code")
        if not code or field("sno").lower().startswith("s"):
            continue

        entries.append(
            ExamEntry(
                exam_type=exam_type,
                class_group=group,
                code=code,
                title=field("title"),
                course_type=field("course_type"),
                class_id=field("class_id"),
                slot=field("slot"),
                date=field("date"),
                session=field("session"),
                reporting=field("reporting"),
                exam_time=field("exam_time"),
                venue=field("venue"),
                seat_location=field("seat_location"),
                seat=field("seat"),
            )
        )

    return entries
