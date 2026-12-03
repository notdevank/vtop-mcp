"""Parsers: pure functions from VTOP HTML to the models in :mod:`vtop_mcp.models`.

Deliberately free of I/O — every one of these can be tested against a saved
capture, which is how they stay honest when VTOP changes its markup.
"""

from __future__ import annotations

from .assignments import parse_assignments
from .attendance_detail import parse_attendance_detail
from .cgpa import parse_cgpa
from .courses import (
    overall_attendance,
    parse_attendance,
    parse_courses,
    under_threshold,
)
from .events import parse_events
from .fees import parse_fees_intimation, parse_receipts
from .grades import parse_grade_history
from .exams import parse_exam_schedule
from .marks import has_marks, parse_marks, summarise
from .feedbacks import parse_feedbacks
from .payments import parse_library_dues, parse_online_transfers
from .profile import parse_key_values, parse_profile
from .screen import parse_screen
from .semesters import match_semester, parse_semesters, resolve_semester
from .timetable import parse_timetable
from .week import for_day, parse_week

__all__ = [
    "parse_cgpa",
    "parse_courses",
    "parse_attendance",
    "parse_assignments",
    "parse_events",
    "parse_exam_schedule",
    "parse_marks",
    "has_marks",
    "summarise",
    "parse_grade_history",
    "parse_profile",
    "parse_key_values",
    "parse_receipts",
    "parse_fees_intimation",
    "parse_screen",
    "parse_library_dues",
    "parse_online_transfers",
    "parse_feedbacks",
    "overall_attendance",
    "under_threshold",
    "parse_attendance_detail",
    "parse_timetable",
    "parse_semesters",
    "parse_week",
    "for_day",
    "match_semester",
    "resolve_semester",
]
