"""The weekly grid, turned into real class times.

The timetable fragment carries a rendered grid (``table#timeTableStyle``). Its
top rows are clock times, then one pair of rows per weekday:

    THEORY | Start | 08:00 | 09:00 | 10:00 ...
           | End   | 08:50 | 09:50 | 10:50 ...
    LAB    | Start | 08:00 | 08:51 | ...
           | End   | 08:50 | 09:40 | ...
    MON    | THEORY| A1-BMEE210L-TH-MB218-ALL | F1-BSTS302P-SS-GDN123-ALL | ...
           | LAB   | L1 | L2 | L3 | ...

A theory cell holds ``SLOT-CODE-TYPE-VENUE-ALL``; a bare slot code (``TB1``) or
``-`` means nothing is scheduled there. Lab columns use their own time row,
which is why the two runs are parsed separately — lab periods are 50 minutes
and do not line up with theory hours.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from ..errors import ParseFailed
from ..htmldom import direct_cells
from .html import document, text

DAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
_DAY_ORDER = {day: index for index, day in enumerate(DAYS)}


@dataclass(slots=True)
class ScheduleSlot:
    day: str
    start: str
    end: str
    kind: str
    slot: str = ""
    code: str = ""
    course_type: str = ""
    venue: str = ""

    @property
    def label(self) -> str:
        if self.code:
            return f"{self.code} ({self.course_type})"
        return self.slot or "—"

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["label"] = self.label
        return payload


def _cells(row) -> list[str]:
    return [text(cell) for cell in direct_cells(row)]


def _rows(node) -> list:
    return [child for child in node.children if child.tag == "tr"]


def _find_grid(root):
    for table in root.find_all("table"):
        if table.get("id") == "timeTableStyle":
            return table
    for table in root.find_all("table"):
        head = [_cells(row) for row in _rows(table)[:2]]
        if any(cells[:2] == ["THEORY", "Start"] for cells in head):
            return table
    return None


def _time_series(rows: list[list[str]], start_marker: str) -> list[tuple[str, str]]:
    """Pair a ``Start`` row with the ``End`` row that follows it."""
    for index, row in enumerate(rows):
        if len(row) > 1 and row[0] == start_marker and row[1] == "Start":
            starts = row[2:]
            ends: list[str] = []
            if index + 1 < len(rows) and rows[index + 1][:1] == ["End"]:
                ends = rows[index + 1][1:]
            return [
                (start, ends[position] if position < len(ends) else "")
                for position, start in enumerate(starts)
            ]
    return []


def _parse_cell(cell: str) -> tuple[str, str, str, str] | None:
    """``"A1-BMEE210L-TH-MB218-ALL"`` -> slot, code, type, venue."""
    if not cell or cell in {"-", "Lunch"}:
        return None
    parts = [part.strip() for part in cell.split("-")]
    if len(parts) < 4:
        return None
    slot, code, course_type, venue = parts[0], parts[1], parts[2], parts[3]
    if not code or not any(char.isdigit() for char in code):
        return None
    return slot, code, course_type, venue


def parse_week(markup: str) -> list[ScheduleSlot]:
    root = document(markup)
    grid = _find_grid(root)
    if grid is None:
        raise ParseFailed(
            "No timetable grid (table#timeTableStyle) in the response.",
            hint="Run `vtop fetch timetable_page --out captures/tt.html` and inspect it.",
        )

    rows = [_cells(row) for row in _rows(grid)]
    theory_times = _time_series(rows, "THEORY")
    lab_times = _time_series(rows, "LAB")
    if not theory_times:
        raise ParseFailed(
            "The timetable grid had no THEORY time row.",
            hint="VTOP changed the grid layout; re-capture and update `parsers/week.py`.",
        )

    slots: list[ScheduleSlot] = []
    for index, row in enumerate(rows):
        if not row or row[0] not in _DAY_ORDER:
            continue
        day = row[0]
        if len(row) > 1 and row[1] == "THEORY":
            for (start, end), cell in zip(theory_times, row[2:]):
                parsed = _parse_cell(cell)
                if parsed:
                    slot, code, course_type, venue = parsed
                    slots.append(
                        ScheduleSlot(
                            day=day,
                            start=start,
                            end=end,
                            kind="THEORY",
                            slot=slot,
                            code=code,
                            course_type=course_type,
                            venue=venue,
                        )
                    )
        if index + 1 < len(rows) and rows[index + 1][:1] == ["LAB"]:
            for (start, end), cell in zip(lab_times, rows[index + 1][1:]):
                parsed = _parse_cell(cell)
                if parsed:
                    slot, code, course_type, venue = parsed
                    slots.append(
                        ScheduleSlot(
                            day=day,
                            start=start,
                            end=end,
                            kind="LAB",
                            slot=slot,
                            code=code,
                            course_type=course_type,
                            venue=venue,
                        )
                    )

    slots.sort(key=lambda entry: (_DAY_ORDER.get(entry.day, 99), entry.start))
    return slots


def for_day(slots: list[ScheduleSlot], day: str) -> list[ScheduleSlot]:
    wanted = (day or "").upper()[:3]
    return [entry for entry in slots if entry.day == wanted]
