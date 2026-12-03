"""Grade history: every course ever taken, with the exam month it belongs to.

Captured shape (``examinations/examGradeView/StudentGradeHistory``), which is
messier than it looks:

* a student header table;
* one long "Effective Grades Download History" table whose **first body row is
  the real header** — the table's own header is just the title, so a header
  lookup that trusts ``<thead>`` finds nothing;
* one small table per exam month that repeats those courses;
* a curriculum/basket breakdown;
* a summary row: ``Credits Registered | Credits Earned | CGPA | S Grades …``.

So: find the header row by content, parse below it, deduplicate the repeats, and
read CGPA from the summary table rather than from prose (the page mentions
"CGPA" several times in curriculum labels before the number appears).
"""

from __future__ import annotations

import re

from ..errors import ParseFailed
from ..models import CourseGrade, GradeHistory
from .html import document, number, parse_tables

_GRADE_KEYS = ("course code", "grade")
_MONTH_RE = re.compile(r"^[A-Z][a-z]{2}-\d{4}$")
_GRADE_RE = re.compile(r"^(S|A|B|C|D|E|F|P|W|N\d?|-)$")


def _joined(row: list[str]) -> str:
    return " ".join(cell.lower() for cell in row)


def _header_index(rows: list[list[str]]) -> int | None:
    """First row that names both a course code and a grade column."""
    for index, row in enumerate(rows):
        joined = _joined(row)
        if all(key in joined for key in _GRADE_KEYS):
            return index
    return None


def _column_map(header: list[str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for index, cell in enumerate(header):
        lowered = cell.lower()
        for key in (
            "course code",
            "course title",
            "course type",
            "credits",
            "grade",
            "exam month",
            "result declared",
        ):
            if key in lowered and key not in mapping:
                mapping[key] = index
    return mapping


def _value(row: list[str], columns: dict[str, int], key: str) -> str:
    index = columns.get(key)
    if index is None or index >= len(row):
        return ""
    return row[index].strip()


def parse_grade_history(markup: str) -> GradeHistory:
    root = document(markup)
    tables = parse_tables(root)
    if not tables:
        raise ParseFailed(
            "The grade history response had no tables.",
            hint="Run `vtop fetch grade_history --out captures/gh.html`.",
        )

    history = GradeHistory()
    seen: set[tuple[str, str, str, str]] = set()

    for table in tables:
        rows = ([table.headers] if table.headers else []) + list(table.rows)
        if not rows:
            continue
        header_at = _header_index(rows)

        if header_at is None:
            # Summary table: Credits Registered | Credits Earned | CGPA | …
            joined = _joined(rows[0])
            if "cgpa" in joined:
                for row in rows[1:]:
                    if len(row) >= 3 and row[2]:
                        history.cgpa = number(row[2])
                        history.summary["credits_registered"] = number(row[0])
                        history.summary["credits_earned"] = number(row[1])
                        break
                continue
            # Student table: either "Reg.No. | Name | …" as columns with one data
            # row, or label/value pairs. Decide by whether the first row looks
            # like column names rather than labels.
            first = [cell.lower() for cell in rows[0]]
            if "reg.no." in first or ("name" in first and len(rows[0]) > 2):
                if len(rows) > 1:
                    history.student.update(
                        {
                            key.strip(): value.strip()
                            for key, value in zip(rows[0], rows[1])
                            if key.strip() and value.strip()
                        }
                    )
            else:
                for row in rows:
                    if len(row) >= 2 and row[0]:
                        history.student.setdefault(row[0].strip(), row[1].strip())
            continue

        columns = _column_map(rows[header_at])
        for row in rows[header_at + 1 :]:
            code = _value(row, columns, "course code")
            if not code or code.lower().startswith("sl"):
                continue
            grade = _value(row, columns, "grade")
            exam_month = _value(row, columns, "exam month")
            # Wrapped cells and sub-headers produce rows with shifted columns;
            # a real grading row always has a month and a grade token.
            if not _MONTH_RE.match(exam_month) or not _GRADE_RE.match(grade):
                continue
            course_type = _value(row, columns, "course type")
            key = (code, course_type, exam_month, grade)
            if key in seen:
                continue
            seen.add(key)
            history.courses.append(
                CourseGrade(
                    code=code,
                    title=_value(row, columns, "course title"),
                    course_type=course_type,
                    credits=number(_value(row, columns, "credits")),
                    grade=grade,
                    exam_month=exam_month,
                    declared=_value(row, columns, "result declared"),
                )
            )

    if not history.courses:
        raise ParseFailed(
            "Tables were present but no graded courses were found.",
            hint="Run `vtop fetch grade_history --out captures/gh.html` and inspect it.",
        )
    return history


def cgpa_note(markup: str) -> str:
    """The CGPA sentence VTOP prints next to the summary, for context."""
    match = re.search(r"CGPA\s*Details(.{0,200})", " ".join(markup.split()), re.IGNORECASE)
    return match.group(1).strip() if match else ""
