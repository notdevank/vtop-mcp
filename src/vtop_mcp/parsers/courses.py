"""Current-semester course + attendance parser.

Shape (dashboard fragment): one table whose rows are
``[Code - Course Title, Type, Attendance %, Remark]``. The attendance cell
carries the percentage as text (often inside a colored span), so the parser
reads the number out of the cell rather than trusting a class name.
"""

from __future__ import annotations

import re

from ..errors import ParseFailed
from ..models import Course, CourseList
from .html import badge_text, document, first_table, number, pick, text

_CODE_RE = re.compile(r"^([A-Z]{2,4}\d{3,5}[A-Z]?)\s*[-–—:]\s*(.+)$")
_SEMESTER_RE = re.compile(r"(FALL|WINTER|SUMMER)\s*SEM[-\s]?\d{4}[-\s]?\d{2}", re.IGNORECASE)


def _split_course_cell(cell: str) -> tuple[str, str]:
    """``"CSE3001 - Database Systems"`` -> ``("CSE3001", "Database Systems")``."""
    match = _CODE_RE.match(cell.strip())
    if match:
        return match.group(1), match.group(2).strip()
    # No code prefix: keep the whole cell as the title rather than losing it.
    code_like = re.match(r"^([A-Z]{2,4}\d{3,5}[A-Z]?)\b", cell.strip())
    if code_like:
        return code_like.group(1), cell.strip()[code_like.end():].strip(" -–—:")
    return "", cell.strip()


def parse_courses(markup: str) -> CourseList:
    root = document(markup)
    rows = first_table(root)
    if not rows:
        raise ParseFailed(
            "The course-details response contained no table.",
            hint="Run `vtop capture --endpoint course_details` and inspect the file.",
        )

    semester = badge_text(root, _SEMESTER_RE.pattern)

    courses: list[Course] = []
    for row in rows:
        first = pick(row, 0)
        code, title = _split_course_cell(first)
        # Skip the header row and any stray separator rows.
        if not code and not title:
            continue
        if title.lower() in {"course", "course title", "course code"}:
            continue
        if not code and len(row) < 2:
            continue

        attendance_cell = pick(row, 2)
        remark = pick(row, 3)
        courses.append(
            Course(
                code=code,
                title=title,
                course_type=pick(row, 1),
                attendance=number(attendance_cell) if attendance_cell else None,
                remark=remark,
            )
        )

    if not courses:
        raise ParseFailed(
            "A table was present but no course rows could be recognised.",
            hint=f"First row read: {rows[0] if rows else '—'}. Run `vtop capture --endpoint course_details`.",
        )

    return CourseList(semester=semester, courses=courses)


def parse_attendance(markup: str) -> list[Course]:
    """Attendance is the same response; kept as a named entry point for the CLI."""
    return parse_courses(markup).courses


def overall_attendance(courses: list[Course]) -> float | None:
    """Mean of per-course percentages (VTOP has no nicer aggregate)."""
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


def plain_text(markup: str) -> str:
    return text(document(markup))
