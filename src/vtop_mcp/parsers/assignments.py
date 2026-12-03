"""Upcoming digital assignments.

Real shape (captured 2026-12-03): a table with headers
``# | Course Name | Title | Last Date | Uploaded``. When nothing is due the
table is rendered with an **empty tbody** — that is a legitimate "no
assignments", not a parse failure, so it returns an empty list.
"""

from __future__ import annotations

from ..errors import ParseFailed
from ..models import Assignment
from .html import data_table, document, parse_tables


def parse_assignments(markup: str) -> list[Assignment]:
    root = document(markup)
    table = data_table(root, "course", "title", "last date")
    if table is None:
        tables = parse_tables(root)
        if any(t.headers for t in tables) or any(t.rows for t in tables):
            raise ParseFailed(
                "Found a table but none with assignment columns.",
                hint="Run `vtop capture --endpoint assignments` and inspect the file.",
            )
        raise ParseFailed(
            "The assignments response contained no table at all.",
            hint="Run `vtop capture --endpoint assignments` and inspect the file.",
        )

    assignments: list[Assignment] = []
    for row in table.rows:
        course = table.value(row, "course")
        title = table.value(row, "title")
        if not title and not course:
            continue
        assignments.append(
            Assignment(
                course=course,
                title=title,
                last_date=table.value(row, "last date", "lastdate", "date"),
                uploaded=table.value(row, "uploaded"),
            )
        )
    return assignments
