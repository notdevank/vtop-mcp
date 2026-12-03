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


def parse_events(markup: str) -> list[Event]:
    root = document(markup)
    events: list[Event] = []

    for body in root.xpath("//div[contains(@class,'card-body')]"):
        title_node = body.xpath(".//span[contains(@class,'card-title')]")
        if not title_node:
            continue
        title = text(title_node[0])
        if not title or "no events scheduled" in title.lower():
            continue

        category = ""
        category_node = body.xpath(
            ".//span[contains(@class,'fst-italic') and contains(@class,'mx-2')]"
        )
        if category_node:
            category = text(category_node[0]).strip("() ")

        starts = ""
        start_node = body.xpath(".//span[contains(@class,'text-secondary')]")
        if start_node:
            starts = text(start_node[0])
        ends = ""
        end_node = body.xpath(".//span[contains(@class,'text-muted')]")
        if end_node:
            ends = text(end_node[0])

        organizer = ""
        org_node = body.xpath(".//small")
        if org_node:
            organizer = text(org_node[0])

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
    card = node
    while card is not None and card.tag != "div":
        card = card.getparent()
    for ancestor in node.iterancestors():
        day_node = ancestor.xpath(".//div[contains(@class,'h5')]")
        month_node = ancestor.xpath(".//div[contains(@class,'subtitle')]")
        if day_node:
            day = text(day_node[0])
            month = text(month_node[0]) if month_node else ""
            return f"{day} {month}".strip()
    return ""
