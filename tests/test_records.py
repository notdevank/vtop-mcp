"""Records: marks, grade history, profile and fees.

Fixtures are verbatim captures (2026-12-03) with personal data replaced by
placeholders — names, emails, phone numbers and the application number were
scrubbed before they entered the repo.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from vtop_mcp.errors import ParseFailed
from vtop_mcp.parsers import (
    has_marks,
    parse_fees_intimation,
    parse_grade_history,
    parse_key_values,
    parse_marks,
    parse_profile,
    parse_receipts,
    summarise,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _real(name: str) -> str:
    return (FIXTURES / f"real_{name}.html").read_text()


# --------------------------------------------------------------------- marks
def test_marks_courses():
    courses = parse_marks(_real("marks"))
    assert len(courses) == 11


def test_marks_items_and_weights():
    first = parse_marks(_real("marks"))[0]
    assert first.code == "BSTS301P"
    assert first.title.startswith("Advanced Competitive Coding")
    assert len(first.marks) == 4
    assert first.total_weightage_mark == pytest.approx(42.5)
    assert first.total_weightage_percent == pytest.approx(60.0)


def test_mark_item_fields():
    cat = next(
        mark
        for mark in parse_marks(_real("marks"))[0].marks
        if "Continuous Assessment Test - I" in mark.title
    )
    assert cat.max_mark == 30
    assert cat.weightage_percent == 15
    assert cat.scored == 14.0
    assert cat.weightage_mark == 7.0
    assert cat.status == "Present"


def test_summarise_reports_totals():
    summary = summarise(parse_marks(_real("marks")))
    assert summary["count"] == 11
    assert summary["courses"][0]["out_of"] == pytest.approx(60.0)


def test_semester_without_marks_is_detected_not_parsed():
    """A term with no marks yet returns the search form only."""
    assert has_marks(_real("marks_empty")) is False
    assert has_marks(_real("marks")) is True


# -------------------------------------------------------------- grade history
def test_grade_history_courses_and_months():
    history = parse_grade_history(_real("grade_history"))
    assert len(history.courses) == 48
    assert list(history.by_exam_month()) == ["Nov-2024", "Apr-2025", "Nov-2025", "Apr-2026"]


def test_grade_history_cgpa_and_credits_come_from_the_summary_table():
    history = parse_grade_history(_real("grade_history"))
    assert history.cgpa == 7.81
    assert history.summary == {"credits_registered": 92.0, "credits_earned": 90.5}
    assert history.credits_earned == 90.5


def test_grade_history_student_block():
    history = parse_grade_history(_real("grade_history"))
    assert history.student.get("Name") == "STUDENT ONE"
    assert "Mechanical" in history.student.get("Programme and Branch", "")


def test_grade_course_fields():
    first = parse_grade_history(_real("grade_history")).courses[0]
    assert first.code == "BCSE101E"
    assert first.grade == "A"
    assert first.credits == 3.0
    assert first.exam_month == "Nov-2024"


def test_grade_history_deduplicates_repeated_rows():
    """The long "effective" table and the per-month tables repeat courses."""
    courses = parse_grade_history(_real("grade_history")).courses
    keys = [(c.code, c.course_type, c.grade, c.exam_month) for c in courses]
    assert len(keys) == len(set(keys))


def test_grade_history_without_tables_fails_loudly():
    with pytest.raises(ParseFailed):
        parse_grade_history("<div>nothing</div>")


# ------------------------------------------------------------------- profile
def test_profile_is_a_flat_mapping():
    details = parse_profile(_real("profile"))["details"]
    assert len(details) > 50
    assert details["STUDENT NAME"] == "STUDENT ONE"


def test_profile_has_no_duplicate_keys():
    details = parse_key_values(_real("profile"))
    assert isinstance(details, dict)
    assert all(isinstance(value, str) for value in details.values())


# ---------------------------------------------------------------------- fees
def test_receipts():
    result = parse_receipts(_real("receipts"))
    assert len(result["receipts"]) == 11
    assert result["total_paid"] == pytest.approx(1097791.0)


def test_receipt_amounts_are_numbers():
    result = parse_receipts(_real("receipts"))
    amounts = [row["amount"] for row in result["receipts"]]
    assert all(isinstance(amount, float) for amount in amounts)
    assert max(amounts) == pytest.approx(198000.0)


def test_payment_breakdown_parses_indian_formatting():
    result = parse_receipts(_real("receipts"))
    assert len(result["breakdown"]) == 1
    assert result["breakdown"][0]["total"] == pytest.approx(195010.0)
    assert result["breakdown"][0]["charges"] == pytest.approx(10.0)


def test_fees_intimation_rows():
    rows = parse_fees_intimation(_real("fees_intimation"))
    assert len(rows) == 1
    assert rows[0]["description"] == "COLLEGE FEES"
    assert rows[0]["year"] == "3"
