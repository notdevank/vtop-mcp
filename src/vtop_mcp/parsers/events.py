"""Scheduled events.

Real shape (captured 2026-12-03): one card per day, with

    <div class="col-2 ..."><div class="h5">05</div><div class="subtitle">Dec-2026</div></div>
    <div class="col-10 ...">
      <div class="card-body small">
        <div><span class="card-title">TITLE</span>(<span class="fst-italic mx-2">CATEGORY</span>)</div>
        <div class="card-text fst-italic">
          <span class="text-secondary">2026-12-05</span> to <span class="text-muted">2026-12-06</span>
        </div>
        <span class="card-text ms-3"><small>ORGANIZER</small></span>
      </div>

Days with nothing booked render ``--- No events scheduled ---`` inside the same
card; those are skipped rather than reported as events.
"""

from __future__ import annotations

from ..models import Event
from .html import document, text


def _first_with_class(node, tag: str, *classes: str):
    for child in node.find_all(tag):
        if all(child.has_class(name) for name in classes):
            return child
    return None


def parse_events(markup: str) -> list[Event]:
    root = document(markup)
    events: list[Event] = []

    for body in root.find_all("div"):
        if not body.has_class("card-body"):
            continue

        title_node = _first_with_class(body, "span", "card-title")
        if title_node is None:
            continue
        title = text(title_node)
        if not title or "no events scheduled" in title.lower():
            continue

        category = ""
        category_node = _first_with_class(body, "span", "fst-italic", "mx-2")
        if category_node is not None:
            category = text(category_node).strip("() ")

        starts = ""
        start_node = _first_with_class(body, "span", "text-secondary")
        if start_node is not None:
            starts = text(start_node)

        ends = ""
        end_node = _first_with_class(body, "span", "text-muted")
        if end_node is not None:
            ends = text(end_node)

        organizer = ""
        org_node = body.find("small")
        if org_node is not None:
            organizer = text(org_node)

        events.append(
            Event(
                title=title,
                category=category,
                starts=starts,
                ends=ends,
                organizer=organizer,
                day=_day_label(body),
            )
        )

    return events


def _day_label(node) -> str:
    """The card's day heading, e.g. ``"05 Dec-2026"``."""
    for ancestor in node.ancestors():
        day_node = None
        month_node = None
        for div in ancestor.find_all("div"):
            if day_node is None and div.has_class("h5"):
                day_node = div
            if month_node is None and div.has_class("subtitle"):
                month_node = div
        if day_node is not None:
            day = text(day_node)
            month = text(month_node) if month_node is not None else ""
            return f"{day} {month}".strip()
    return ""
