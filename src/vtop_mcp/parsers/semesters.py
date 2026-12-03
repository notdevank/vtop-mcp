"""Semester options, read from any academic page's ``<select>``.

The pages render the whole history as options, newest first:

    <option value="VL20262705">Winter Semester 2026-27</option>
    <option value="VL20262701">Fall Semester 2026-27</option>

So "the current semester" is normally the first option, and the dashboard's own
badge (``WINSEM2026-27``) can be used as a cross-check rather than trusted as an
id.
"""

from __future__ import annotations

import re

from ..models import Semester
from .html import document, text

_SEASON_WORDS = {
    "win": "winter",
    "winter": "winter",
    "fall": "fall",
    "autumn": "fall",
    "sum": "summer",
    "summer": "summer",
}
_YEAR_RE = re.compile(r"(20\d{2})")


def parse_semesters(markup: str) -> list[Semester]:
    """Every ``<option>`` with a non-empty value, in page order."""
    root = document(markup)
    semesters: list[Semester] = []
    for option in root.xpath("//option[@value]"):
        value = (option.get("value") or "").strip()
        label = text(option)
        if not value or not label or label.lower().startswith("--"):
            continue
        semesters.append(Semester(id=value, label=label))
    return semesters


def _season(value: str) -> str | None:
    lowered = (value or "").lower()
    for word, season in _SEASON_WORDS.items():
        if word in lowered:
            return season
    return None


def match_semester(semesters: list[Semester], hint: str | None) -> Semester | None:
    """Pick the semester matching a dashboard label such as ``WINSEM2026-27``.

    Matching is on season + starting year, not on the label text, because the
    two vocabularies differ ("WINSEM2026-27" vs "Winter Semester 2026-27").
    """
    if not semesters:
        return None
    if not hint:
        return semesters[0]

    wanted_season = _season(hint)
    year_match = _YEAR_RE.search(hint)
    wanted_year = year_match.group(1) if year_match else None
    if not wanted_season and not wanted_year:
        return semesters[0]

    for semester in semesters:
        if wanted_season and _season(semester.label) != wanted_season:
            continue
        if wanted_year and wanted_year not in semester.label:
            continue
        return semester
    return semesters[0]


def resolve_semester(
    semesters: list[Semester], requested: str | None, hint: str | None
) -> Semester | None:
    """``--semester`` wins; otherwise the dashboard hint; otherwise the newest."""
    if not semesters:
        return None
    if requested:
        for semester in semesters:
            if semester.id == requested or semester.label.lower() == requested.lower():
                return semester
        known = ", ".join(f"{s.id} ({s.label})" for s in semesters)
        raise LookupError(f"Unknown semester {requested!r}. Known: {known}")
    return match_semester(semesters, hint)
