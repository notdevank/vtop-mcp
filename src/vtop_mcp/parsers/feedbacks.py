"""Last five feedback forms.

Real shape (captured 2026-12-03): a table with headers
``# | Feedback | Category | Status`` where status is ``Completed`` /
``Not Completed``. Pending ones are the actionable part, so each carries a
``pending`` property.
"""

from __future__ import annotations

from ..errors import ParseFailed
from ..models import Feedback
from .html import data_table, document


def parse_feedbacks(markup: str) -> list[Feedback]:
    root = document(markup)
    table = data_table(root, "feedback")
    if table is None:
        raise ParseFailed(
            "The feedback response contained no feedback table.",
            hint="Run `vtop capture --endpoint feedbacks` and inspect the file.",
        )

    feedbacks: list[Feedback] = []
    for row in table.rows:
        title = table.value(row, "feedback")
        if not title:
            continue
        feedbacks.append(
            Feedback(
                title=title,
                category=table.value(row, "category"),
                status=table.value(row, "status"),
            )
        )
    return feedbacks
