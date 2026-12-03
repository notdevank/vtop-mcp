"""Parsers: pure functions from VTOP HTML to the models in :mod:`vtop_mcp.models`.

Deliberately free of I/O — every one of these can be tested against a saved
capture, which is how they will stay honest when VTOP changes its markup.
"""

from __future__ import annotations

from .cgpa import parse_cgpa
from .courses import (
    overall_attendance,
    parse_attendance,
    parse_courses,
    under_threshold,
)

__all__ = [
    "parse_cgpa",
    "parse_courses",
    "parse_attendance",
    "overall_attendance",
    "under_threshold",
]
