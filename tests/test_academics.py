"""Semesters, timetable, attendance detail and the weekly grid.

Fixtures are verbatim captures from 2026-12-03 (registration number replaced
with a placeholder). They are large because VTOP returns the whole academic
frame — that is the point: the parsers have to survive the real thing.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from vtop_mcp.errors import ParseFailed
from vtop_mcp.parsers import (
    for_day,
    parse_exam_schedule,
    parse_attendance_detail,
    parse_semesters,
    parse_timetable,
    parse_week,
    resolve_semester,
)
from vtop_mcp.parsers.semesters import match_semester

FIXTURES = Path(__file__).parent / "fixtures"


def _real(name: str) -> str:
    return (FIXTURES / f"real_{name}.html").read_text()


# ----------------------------------------------------------------- semesters
def test_semester_options_are_ordered_newest_first():
    semesters = parse_semesters(_real("semester_page"))
    assert len(semesters) == 6
    assert semesters[0].id == "VL20262705"
    assert semesters[0].label == "Winter Semester 2026-27"


def test_placeholder_option_is_ignored():
    markup = '<select><option value="">--Choose Semester--</option><option value="VL1">Fall</option></select>'
    assert [semester.id for semester in parse_semesters(markup)] == ["VL1"]


def test_match_by_dashboard_label_across_vocabularies():
    """The dashboard says WINSEM2026-27; the list says Winter Semester 2026-27."""
    semesters = parse_semesters(_real("semester_page"))
    matched = match_semester(semesters, "WINSEM2026-27")
    assert matched is not None
    assert matched.id == "VL20262705"


def test_match_without_hint_takes_the_newest():
    semesters = parse_semesters(_real("semester_page"))
    assert match_semester(semesters, None).id == "VL20262705"


def test_resolve_by_id_and_by_label():
    semesters = parse_semesters(_real("semester_page"))
    assert resolve_semester(semesters, "VL20252601", None).label == "Fall Semester 2025-26"
    assert resolve_semester(semesters, "Fall Semester 2025-26", None).id == "VL20252601"


def test_unknown_semester_lists_what_is_known():
    semesters = parse_semesters(_real("semester_page"))
    with pytest.raises(LookupError) as caught:
        resolve_semester(semesters, "VL99999999", None)
    assert "VL20262705" in str(caught.value)


# ----------------------------------------------------------------- timetable
def test_timetable_courses():
    timetable = parse_timetable(_real("timetable"), semester="Winter Semester 2026-27")
    assert len(timetable.courses) == 9
    assert timetable.semester == "Winter Semester 2026-27"


def test_timetable_entry_fields():
    first = parse_timetable(_real("timetable")).courses[0]
    assert first.code == "BMEE210L"
    assert first.title == "Mechatronics and Measurement Systems"
    assert first.kind == "Theory Only"
    assert first.credits == "3 0 0 0 3.0"
    assert first.category == "Discipline Core"
    assert first.slot == "A1+TA1"
    assert first.venue == "MB218"
    assert first.faculty.startswith("CHINMAYA SAHU")
    assert first.where == "A1+TA1 · MB218"


def test_dropped_courses_are_separate():
    timetable = parse_timetable(_real("timetable"))
    codes = {entry.code for entry in timetable.dropped}
    assert "BMEE322L" in codes
    assert "BMEE210L" not in codes


def test_timetable_without_grid_fails_loudly():
    with pytest.raises(ParseFailed):
        parse_timetable("<div>nothing</div>")


# --------------------------------------------------------------- attendance
def test_attendance_rows():
    rows = parse_attendance_detail(_real("attendance_detail"))
    assert len(rows) == 9
    marked = [row for row in rows if row.percent is not None]
    assert len(marked) == 3
    assert all(row.percent == 100.0 for row in marked)


def test_attendance_counts_and_debar():
    rows = parse_attendance_detail(_real("attendance_detail"))
    first = rows[0]
    assert (first.code, first.attended, first.total) == ("BMEE210L", 1, 1)
    assert first.debar == "-"
    assert first.slot == "A1+TA1"
    assert first.venue == "MB218"


def test_unmarked_courses_are_missing_not_zero():
    rows = parse_attendance_detail(_real("attendance_detail"))
    unmarked = [row for row in rows if row.percent is None]
    assert len(unmarked) == 6
    assert all(row.attended is None for row in unmarked)


# --------------------------------------------------------------------- week
def test_week_slots():
    slots = parse_week(_real("timetable"))
    assert len(slots) == 24


def test_week_slots_are_sorted_by_day_then_time():
    slots = parse_week(_real("timetable"))
    days = [slot.day for slot in slots]
    assert days == sorted(days, key=lambda day: ["MON", "TUE", "WED", "THU", "FRI", "SAT"].index(day))
    monday = [slot.start for slot in slots if slot.day == "MON"]
    assert monday == sorted(monday)


def test_first_slot_of_the_week():
    first = parse_week(_real("timetable"))[0]
    assert (first.day, first.start, first.end) == ("MON", "08:00", "08:50")
    assert first.code == "BMEE210L"
    assert first.kind == "THEORY"
    assert first.venue == "MB218"


def test_lab_slots_use_the_lab_clock():
    """Lab periods are 50 minutes and start off the hour — not the theory row."""
    slots = parse_week(_real("timetable"))
    labs = [slot for slot in slots if slot.kind == "LAB"]
    assert labs
    assert labs[0].start == "14:00"
    assert any(slot.start == "14:51" for slot in labs)


def test_for_day_filters_case_insensitively():
    slots = parse_week(_real("timetable"))
    thursday = for_day(slots, "thu")
    assert len(thursday) == 4
    assert all(slot.day == "THU" for slot in thursday)


def test_week_without_grid_fails_loudly():
    with pytest.raises(ParseFailed):
        parse_week("<div>nothing</div>")


# -------------------------------------------------------------------- exams
def test_exam_schedule_entries():
    entries = parse_exam_schedule(_real("exam_results"))
    assert len(entries) == 19
    assert {entry.exam_type for entry in entries} == {"CAT1", "CAT2", "FAT"}


def test_exam_entry_fields():
    first = parse_exam_schedule(_real("exam_results"))[0]
    assert first.exam_type == "FAT"
    assert first.code == "BMEE301L"
    assert first.title == "Design of Machine Elements"
    assert first.date == "13-Nov-2026"
    assert first.session == "FN1"
    assert first.reporting == "08:45 AM"
    assert first.exam_time == "09:30 AM - 12:30 PM"
    assert first.venue == "TT302"
    assert first.seat_location == "R5C10"
    assert first.seat == "66"
    assert first.class_group == "General (Semester)"


def test_exam_when_label():
    first = parse_exam_schedule(_real("exam_results"))[0]
    assert first.when == "13-Nov-2026 · FN1"


def test_unpublished_semester_is_empty_not_an_error():
    """The current term returns the search form with no table — no exams yet."""
    assert parse_exam_schedule(_real("exam_empty")) == []


def test_exam_markup_without_a_table_is_empty():
    assert parse_exam_schedule("<div>nothing</div>") == []
