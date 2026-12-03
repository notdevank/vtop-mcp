"""CGPA / credits parser.

The dashboard answers with a ``<ul>`` whose items read ``"Label : value"`` —
for example ``Total Credits Required : 162``, ``Earned Credits : 47.0``,
``Current CGPA : 8.72``. Labels are matched case-insensitively and by
substring, so an extra row (or a reworded one) does not break the parse.
"""

from __future__ import annotations

from ..errors import ParseFailed
from ..models import Cgpa
from .html import document, list_items, number, split_label_value, text


def parse_cgpa(markup: str) -> Cgpa:
    root = document(markup)
    rows = list_items(root)
    if not rows and not root.xpath("//ul"):
        raise ParseFailed(
            "The CGPA response had neither a list nor any text to read.",
            hint="Run `vtop capture --endpoint cgpa_credits` and inspect the file.",
        )

    result = Cgpa()
    for row in rows:
        label, value = split_label_value(row)
        if not value:
            continue
        lowered = label.lower()
        result.raw.append((label, value))
        if "cgpa" in lowered and result.current_cgpa is None:
            result.current_cgpa = number(value)
        elif "earned" in lowered and "credit" in lowered:
            result.earned_credits = number(value)
        elif "required" in lowered and "credit" in lowered:
            result.credits_required = number(value)

    if result.current_cgpa is None and result.earned_credits is None:
        plain = text(root)
        raise ParseFailed(
            "The CGPA response contained no recognisable label/value rows.",
            hint=f"Raw text began with: {plain[:160]!r}. Run `vtop capture --endpoint cgpa_credits`.",
        )
    return result
