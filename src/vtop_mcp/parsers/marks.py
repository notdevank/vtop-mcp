"""Per-course marks with every assessment item.

Captured shape (``/vtop/examinations/doStudentMarkView``, 2026-12-03): an outer
``table.customTable`` of courses, where each course row is followed by a row
whose single cell contains a nested ``table.customTable-level1``:

    Sl.No. | Mark Title | Max. Mark | Weightage % | Status | Scored Mark | Weightage Mark | Remark
    1      | Assessment - 1 | 15 | 15 | Present | 13.0 | 13 |
    3      | Continuous Assessment Test - I | 30 | 15 | Present | 14.0 | 7 |

Two traps: the level-1 table's classes *contain* the outer class names, so
``contains(@class,'tableContent')`` matches both — the match is on the exact
token. And the inner table is nested inside the outer row, so document order
alone would mix the two; rows are read by their direct cell count instead.
"""

from __future__ import annotations

from ..errors import ParseFailed
from ..models import CourseMarks, MarkItem
from .html import document, number, text

_COURSE_ROW = (
    "//tr[contains(concat(' ', normalize-space(@class), ' '), ' tableContent ')]"
)


def _cells(row) -> list:
    return row.xpath("./td")


def parse_marks(markup: str) -> list[CourseMarks]:
    root = document(markup)
    courses: list[CourseMarks] = []
    current: CourseMarks | None = None

    for row in root.xpath(_COURSE_ROW):
        cells = _cells(row)
        values = [text(cell) for cell in cells]
        nested = row.xpath(".//table[contains(@class,'level1')]")

        if len(cells) >= 9 and not nested:
            current = CourseMarks(
                code=values[2],
                title=values[3],
                class_nbr=values[1],
                course_type=values[4],
                course_system=values[5],
                faculty=values[6],
                slot=values[7],
            )
            courses.append(current)
            continue

        if not nested:
            continue

        # A marks block needs a course to belong to.
        if current is None:
            continue

        inner_rows = nested[0].xpath(
            ".//tr[contains(concat(' ', normalize-space(@class), ' '), ' tableContent-level1 ')]"
        )
        for inner in inner_rows:
            parts = [text(cell) for cell in inner.xpath("./td")]
            if len(parts) < 7:
                continue
            title = parts[1]
            if not title:
                continue
            current.marks.append(
                MarkItem(
                    title=title,
                    max_mark=number(parts[2]),
                    weightage_percent=number(parts[3]),
                    status=parts[4],
                    scored=number(parts[5]),
                    weightage_mark=number(parts[6]),
                    remark=parts[7] if len(parts) > 7 else "",
                )
            )

    if not courses:
        raise ParseFailed(
            "No marks table found in the response.",
            hint="A semester with no marks yet returns just the search form. "
            "Try a past semester: `vtop marks --semester VL20262701`.",
        )
    return courses


def has_marks(markup: str) -> bool:
    """True when the response actually carries a marks table.

    A semester without published marks returns only the search form, and that
    must read as "nothing yet", not as a layout change.
    """
    return "Mark Title" in (markup or "") and "tableContent-level1" in (markup or "")


def summarise(courses: list[CourseMarks]) -> dict:
    """Total weighted score per course, which is what students actually ask for."""
    rows = []
    for course in courses:
        rows.append(
            {
                "code": course.code,
                "title": course.title,
                "scored": round(course.total_weightage_mark, 2),
                "out_of": round(course.total_weightage_percent, 2),
                "assessments": len(course.marks),
            }
        )
    return {"courses": rows, "count": len(rows)}
