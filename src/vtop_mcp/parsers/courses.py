"""Current-semester courses + attendance.

Real shape (captured 2026-12-03): one table

    #  Code - Course Name  Type  Attendance  Remarks
    1  BMEE210L- Mechatronics and Measurement Systems  TH  100.0  Excellent - Keep going

Columns are resolved **by header name**, because the leading ``#`` cell is a
``<th scope="row">`` and positional indexing silently shifts every value by one.
The semester label (``WINSEM2026-27``) lives in the card header, not the table.
"""

from __future__ import annotations

import re

from ..errors import ParseFailed
from ..models import Course, CourseList
from .html import (
    badge_text,
    data_table,
    document,
    number,
    parse_tables,
    strip_index_cell,
)

_CODE_RE = re.compile(r"^([A-Z]{2,4}\d{3,5}[A-Z]?)\s*[-–—:]?\s*(.+)$")
_SEMESTER_RE = re.compile(r"(FALL|WINTER|WIN|SUMMER)\s*SEM[-\s]?\d{4}[-\s]?\d{2}", re.IGNORECASE)


def _split_course_cell(cell: str) -> tuple[str, str]:
    """``"BMEE210L- Mechatronics"`` -> ``("BMEE210L", "Mechatronics")``."""
    cleaned = cell.strip().strip("-–—").strip()
    match = _CODE_RE.match(cleaned)
    if match:
        title = match.group(2).strip(" -–—:")
        return match.group(1), title
    return "", cleaned


def parse_courses(markup: str) -> CourseList:
    root = document(markup)
    table = data_table(root, "course")
    if table is None:
        available = ", ".join(header for t in parse_tables(root) for header in t.headers)
        raise ParseFailed(
            "The course-details response contained no course table.",
            hint=f"Tables seen: [{available or 'none'}]. "
            "Run `vtop capture --endpoint course_details` and inspect the file.",
        )

    semester = badge_text(root, _SEMESTER_RE.pattern)

    course_col = table.column("code", "course")
    type_col = table.column("type")
    attendance_col = table.column("attendance")
    remark_col = table.column("remark")

    courses: list[Course] = []
    positional = course_col is None
    for row in table.rows:
        cells = strip_index_cell(row) if positional else row
        if positional:
            raw_course = cells[0] if cells else ""
            course_type = cells[1] if len(cells) > 1 else ""
            attendance_cell = cells[2] if len(cells) > 2 else ""
            remark = cells[3] if len(cells) > 3 else ""
        else:
            raw_course = table.cell(cells, course_col)
            course_type = table.cell(cells, type_col)
            attendance_cell = table.cell(cells, attendance_col)
            remark = table.cell(cells, remark_col)

        code, title = _split_course_cell(raw_course)
        if not raw_course or raw_course.lower().startswith("code"):
            continue
        courses.append(
            Course(
                code=code,
                title=title,
                course_type=course_type,
                attendance=number(attendance_cell) if attendance_cell else None,
                remark=remark,
            )
        )

    if not courses:
        raise ParseFailed(
            "A course table was present but every row was skipped.",
            hint=f"First row read: {table.rows[0] if table.rows else '—'}.",
        )
    return CourseList(semester=semester, courses=courses)


def parse_attendance(markup: str) -> list[Course]:
    """Attendance is the same response; a named entry point for the CLI."""
    return parse_courses(markup).courses


def overall_attendance(courses: list[Course]) -> float | None:
    """Mean of per-course percentages (VTOP offers no nicer aggregate)."""
    present = [course.attendance for course in courses if course.attendance is not None]
    if not present:
        return None
    return sum(present) / len(present)


def under_threshold(courses: list[Course], threshold: float = 75.0) -> list[Course]:
    """Courses a student is (or is about to be) in trouble for."""
    return [
        course
        for course in courses
        if course.attendance is not None and course.attendance < threshold
    ]

