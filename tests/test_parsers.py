"""Parsers, tested against saved shapes rather than the live portal."""

from __future__ import annotations

from pathlib import Path

import pytest

from vtop_mcp.errors import ParseFailed
from vtop_mcp.parsers import (
    overall_attendance,
    parse_cgpa,
    parse_courses,
    under_threshold,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text()


# --------------------------------------------------------------------- CGPA
def test_cgpa_reads_all_three_numbers():
    result = parse_cgpa(_fixture("cgpa.html"))
    assert result.current_cgpa == 8.72
    assert result.earned_credits == 47.0
    assert result.credits_required == 162.0


def test_cgpa_is_labelled_flexibly():
    markup = """
    <ul>
      <li class="list-group-item">Current CGPA : 9.10</li>
      <li class="list-group-item">Credits Earned : 90</li>
      <li class="list-group-item">Total Credits Required : 160</li>
    </ul>
    """
    result = parse_cgpa(markup)
    assert (result.current_cgpa, result.earned_credits, result.credits_required) == (9.10, 90.0, 160.0)


def test_cgpa_without_numbers_fails_loudly():
    with pytest.raises(ParseFailed):
        parse_cgpa("<ul><li>Session timed out</li></ul>")


# ------------------------------------------------------------------- courses
def test_courses_parse_code_title_and_attendance():
    result = parse_courses(_fixture("courses.html"))
    assert result.semester == "FALLSEM2026-27"
    assert len(result.courses) == 3

    first = result.courses[0]
    assert first.code == "CSE3001"
    assert first.title == "Database Systems"
    assert first.course_type == "Embedded Theory"
    assert first.attendance == 92.0
    assert first.remark == "Present"


def test_courses_attendance_label_rounds_nicely():
    result = parse_courses(_fixture("courses.html"))
    assert result.courses[0].attendance_label == "92%"


def test_mean_attendance():
    result = parse_courses(_fixture("courses.html"))
    assert overall_attendance(result.courses) == pytest.approx((92 + 71 + 100) / 3)


def test_under_threshold_flags_only_the_risky_course():
    result = parse_courses(_fixture("courses.html"))
    risky = under_threshold(result.courses, 75)
    assert [course.code for course in risky] == ["MAT1013"]


def test_course_without_code_prefix_is_kept():
    markup = """
    <table>
      <tr><th>Course</th><th>Type</th><th>Attendance</th><th>Remarks</th></tr>
      <tr><td>Soft Skills</td><td>Project</td><td>88 %</td><td>Present</td></tr>
    </table>
    """
    result = parse_courses(markup)
    assert result.courses[0].code == ""
    assert result.courses[0].title == "Soft Skills"


def test_courses_without_table_fails_loudly():
    with pytest.raises(ParseFailed):
        parse_courses("<div>Session expired</div>")


def test_courses_with_header_only_fails_loudly():
    markup = "<table><tr><th>Course</th><th>Type</th></tr></table>"
    with pytest.raises(ParseFailed):
        parse_courses(markup)


def test_attendance_missing_is_none_not_zero():
    markup = """
    <table>
      <tr><th>Course</th><th>Type</th><th>Attendance</th><th>Remarks</th></tr>
      <tr><td>CSE3001 - Database Systems</td><td>Theory</td><td>—</td><td></td></tr>
    </table>
    """
    result = parse_courses(markup)
    assert result.courses[0].attendance is None
    assert result.courses[0].attendance_label == "—"
    assert overall_attendance(result.courses) is None
