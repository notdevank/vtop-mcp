"""CGPA / credits parser.

Real shape (captured 2026-12-03): a ``<ul class="list-group">`` where each item
is two spans — a label (``"Current CGPA :"``) and a value (``"7.81"``) — plus a
one-row table carrying the placement-eligibility remark. One row
(``Non-graded Core Requirement``) has no colon at all, which is why the
label/value split has a numeric fallback.
"""

from __future__ import annotations

from ..errors import ParseFailed
from ..models import Cgpa
from .html import document, list_items, number, parse_tables, split_label_value, text


def parse_cgpa(markup: str) -> Cgpa:
    root = document(markup)
    rows = list_items(root)
    if not rows and not (root.find_all("ul") or root.find_all("table")):
        raise ParseFailed(
            "The CGPA response had no list and no table to read.",
            hint="Run `vtop capture --endpoint cgpa_credits` and inspect the file.",
        )

    result = Cgpa()
    for row in rows:
        label, value = split_label_value(row)
        if not value and not label:
            continue
        if value:
            result.raw.append((label, value))
        lowered = label.lower()
        if "cgpa" in lowered:
            result.current_cgpa = number(value)
        elif "earned" in lowered and "credit" in lowered:
            result.earned_credits = number(value)
        elif "non-graded" in lowered or "non graded" in lowered:
            result.non_graded_credits = number(value)
        elif "required" in lowered and "credit" in lowered:
            result.credits_required = number(value)

    # The placement remark is a headerless two-cell table ("Placement
    # Eligibility" | "Lagging behind…"), so it is found by content, not headers.
    for table in parse_tables(root):
        for row in table.rows:
            if len(row) >= 2 and any(
                needle in row[0].lower() for needle in ("eligibility", "placement")
            ):
                result.placement_note = row[1].strip()
                break
        if result.placement_note:
            break

    if result.current_cgpa is None and result.earned_credits is None:
        raise ParseFailed(
            "The CGPA response contained no recognisable label/value rows.",
            hint=f"Raw text began with: {text(root)[:160]!r}. "
            "Run `vtop capture --endpoint cgpa_credits`.",
        )
    return result
