"""Parsers, tested against captures of the live portal (2026-12-03).

The fixtures in ``fixtures/real_*.html`` are verbatim responses from
``vtop.vit.ac.in`` for one account, so these tests assert on the portal's real
markup — including its quirks (a leading ``#`` column rendered as ``th``,
spans with no whitespace between them, an empty tbody for "nothing due").
Synthetic markup is kept only for the failure modes, which a live capture
cannot conveniently reproduce.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from vtop_mcp.errors import ParseFailed
from vtop_mcp.parsers import (
    overall_attendance,
    parse_assignments,
    parse_cgpa,
    parse_courses,
    parse_events,
    parse_feedbacks,
    under_threshold,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _real(name: str) -> str:
    return (FIXTURES / f"real_{name}.html").read_text()


# --------------------------------------------------------------------- CGPA
def test_cgpa_numbers_from_live_capture():
    result = parse_cgpa(_real("cgpa_credits"))
    assert result.current_cgpa == 7.81
    assert result.earned_credits == 90.5
    assert result.credits_required == 162.0


def test_cgpa_non_graded_row_has_no_colon():
    # Rendered as two spans with nothing between them: "...Requirement" + "9.0"
    result = parse_cgpa(_real("cgpa_credits"))
    assert result.non_graded_credits == 9.0


def test_cgpa_placement_remark():
    result = parse_cgpa(_real("cgpa_credits"))
    assert "placement eligibility" in result.placement_note.lower()


def test_cgpa_without_numbers_fails_loudly():
    with pytest.raises(ParseFailed):
        parse_cgpa("<ul><li class='list-group-item'>Session timed out</li></ul>")


# ------------------------------------------------------------------- courses
def test_courses_from_live_capture():
    result = parse_courses(_real("course_details"))
    assert result.semester == "WINSEM2026-27"
    assert len(result.courses) == 9


def test_course_columns_are_read_by_header_not_position():
    """The ``#`` cell is a ``<th>``; positional parsing would shift every value."""
    first = parse_courses(_real("course_details")).courses[0]
    assert first.code == "BMEE210L"
    assert first.title == "Mechatronics and Measurement Systems"
    assert first.course_type == "TH"
    assert first.attendance == 100.0
    assert first.remark == "Excellent - Keep going"


def test_zero_attendance_is_zero_not_missing():
    courses = parse_courses(_real("course_details")).courses
    zero = [course for course in courses if course.attendance == 0.0]
    assert len(zero) == 6
    assert all(course.attendance is not None for course in zero)


def test_mean_attendance_across_real_courses():
    courses = parse_courses(_real("course_details")).courses
    assert overall_attendance(courses) == pytest.approx(300 / 9)


def test_under_threshold_on_real_courses():
    courses = parse_courses(_real("course_details")).courses
    assert len(under_threshold(courses, 75)) == 6


def test_courses_without_table_fails_loudly():
    with pytest.raises(ParseFailed):
        parse_courses("<div>Session expired</div>")


def test_courses_with_header_only_fails_loudly():
    with pytest.raises(ParseFailed):
        parse_courses("<table><tr><th>#</th><th>Code - Course Name</th></tr></table>")


def test_course_row_without_code_keeps_its_title():
    markup = """
    <table>
      <thead><tr><th>#</th><th>Code - Course Name</th><th>Type</th><th>Attendance</th><th>Remarks</th></tr></thead>
      <tbody><tr><th>1</th><td>Soft Skills</td><td>PJT</td><td>88.0</td><td>Good</td></tr></tbody>
    </table>
    """
    course = parse_courses(markup).courses[0]
    assert course.code == ""
    assert course.title == "Soft Skills"
    assert course.attendance == 88.0


def test_attendance_dash_is_missing_not_zero():
    markup = """
    <table>
      <thead><tr><th>#</th><th>Code - Course Name</th><th>Type</th><th>Attendance</th><th>Remarks</th></tr></thead>
      <tbody><tr><th>1</th><td>BMEE210L - Mech</td><td>TH</td><td>—</td><td></td></tr></tbody>
    </table>
    """
    course = parse_courses(markup).courses[0]
    assert course.attendance is None
    assert course.attendance_label == "—"


# --------------------------------------------------------------- assignments
def test_assignments_empty_tbody_is_no_assignments():
    """A header row with an empty tbody is VTOP's way of saying "nothing due"."""
    assert parse_assignments(_real("assignments")) == []


def test_assignments_reads_columns():
    markup = """
    <table>
      <thead><tr><th>#</th><th>Course Name</th><th>Title</th><th>Last Date</th><th>Uploaded</th></tr></thead>
      <tbody><tr><th>1</th><td>BMEE210L</td><td>Lab report 3</td><td>08-Dec-2026</td><td>01-Dec-2026</td></tr></tbody>
    </table>
    """
    rows = parse_assignments(markup)
    assert len(rows) == 1
    assert rows[0].title == "Lab report 3"
    assert rows[0].last_date == "08-Dec-2026"


def test_assignments_without_table_fails_loudly():
    with pytest.raises(ParseFailed):
        parse_assignments("<div>nothing</div>")


# ------------------------------------------------------------------- feedback
def test_feedbacks_from_live_capture():
    rows = parse_feedbacks(_real("feedbacks"))
    assert len(rows) == 5
    assert sum(1 for row in rows if row.pending) == 2


def test_feedback_title_is_complete():
    rows = parse_feedbacks(_real("feedbacks"))
    assert any("Chancellor" in row.title for row in rows)


def test_feedbacks_without_table_fails_loudly():
    with pytest.raises(ParseFailed):
        parse_feedbacks("<div>nothing</div>")


# --------------------------------------------------------------------- events
def test_events_from_live_capture():
    rows = parse_events(_real("events"))
    assert len(rows) == 4


def test_event_fields():
    rows = parse_events(_real("events"))
    first = rows[0]
    assert first.title.startswith("Decode the signal")
    assert first.category == "Innovation"
    assert first.starts == "2026-12-05"
    assert first.ends == "2026-12-06"
    assert first.when == "2026-12-05 → 2026-12-06"
    assert first.organizer


def test_event_day_heading():
    rows = parse_events(_real("events"))
    assert rows[0].day == "05 Dec-2026"


def test_no_events_html_yields_empty_list():
    assert parse_events("<div>--- No events scheduled ---</div>") == []
