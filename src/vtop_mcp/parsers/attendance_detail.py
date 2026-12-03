"""Per-course attendance for one semester, including debar status.

Captured shape (``/vtop/processViewStudentAttendance``, 2026-12-03):

    Sl.No. | Class Group | Course Detail | Class Detail | Faculty Detail |
    Attended Classes/Days | Total Classes | Attendance Percentage | Debar Status
    1 | General (Semester) | BMEE210L - Mech - Theory Only |
        VL2026270503975 - A1+TA1 - MB218 | CHINMAYA SAHU - SMEC | 1 | 1 | 100% | -

The header row is plain ``<td>`` inside ``<thead>``, which is why the table
helper treats ``thead`` rows as headers regardless of cell tag.
"""

from __future__ import annotations

from ..errors import ParseFailed
from ..models import AttendanceRow
from .html import data_table, document, number, text


def _split_dash(value: str, parts: int) -> list[str]:
    """Split ``"A - B - C"`` into exactly ``parts`` pieces, padding if needed."""
    pieces = [piece.strip() for piece in (value or "").split(" - ")]
    while len(pieces) < parts:
        pieces.append("")
    return pieces[:parts]


def parse_attendance_detail(markup: str) -> list[AttendanceRow]:
    root = document(markup)
    table = data_table(root, "course", "attendance")
    if table is None:
        raise ParseFailed(
            "The attendance response contained no attendance table.",
            hint="Run `vtop capture --endpoint attendance_page` and inspect the file.",
        )

    rows: list[AttendanceRow] = []
    for row in table.rows:
        detail = table.value(row, "course detail", "course")
        if not detail or detail.lower().startswith("sl"):
            continue
        code, title, kind = _split_dash(detail, 3)
        class_id, slot, venue = _split_dash(table.value(row, "class detail"), 3)

        code_field, _, _ = code.partition(" - ")
        rows.append(
            AttendanceRow(
                code=code_field.strip(),
                title=title,
                kind=kind,
                class_id=class_id,
                slot=slot,
                venue=venue,
                faculty=table.value(row, "faculty"),
                attended=_int(table.value(row, "attended")),
                total=_int(table.value(row, "total classes", "total")),
                percent=number(table.value(row, "percentage")),
                debar=table.value(row, "debar"),
            )
        )

    if not rows:
        raise ParseFailed(
            "An attendance table was present but no course rows were recognised.",
            hint="Run `vtop capture --endpoint attendance_page` and inspect the file.",
        )
    return rows


def _int(value: str) -> int | None:
    numeric = number(value or "")
    return int(numeric) if numeric is not None else None


def plain_text(markup: str) -> str:
    return text(document(markup))
