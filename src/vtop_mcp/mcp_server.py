"""The MCP surface: eight read-only tools over the VTOP client.

Runs over stdio, so **nothing may print to stdout** — stdout is the JSON-RPC
channel. All logging goes to stderr.

The session is loaded once and reused. If a call comes back ``SessionExpired``
the client is dropped and the session file is re-read once: that is what makes
"run `vtop login` again" take effect without restarting the server.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
from contextlib import asynccontextmanager

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import __version__
from . import actions, writes
from .keepalive import DEFAULT_INTERVAL, KeepAlive
from . import endpoints as ep
from . import menu as vtop_menu
from .client import VtopClient
from .errors import SessionExpired, VtopError
from .parsers import (
    for_day,
    overall_attendance,
    parse_assignments,
    parse_attendance_detail,
    parse_cgpa,
    parse_courses,
    has_marks,
    parse_events,
    parse_exam_schedule,
    parse_grade_history,
    parse_key_values,
    parse_library_dues,
    parse_online_transfers,
    parse_screen,
    parse_marks,
    parse_receipts,
    parse_feedbacks,
    parse_semesters,
    parse_timetable,
    parse_week,
    resolve_semester,
    under_threshold,
)
from .parsers.html import document, text as flatten
from .session import Session
from .tokens import mask

# stdout belongs to the protocol; stderr is ours.
logging.basicConfig(
    stream=sys.stderr,
    level=logging.WARNING,
    format="%(levelname)s %(name)s: %(message)s",
)

_keepalive: KeepAlive | None = None


def _keepalive_seconds() -> float:
    raw = os.environ.get("VTOP_KEEPALIVE_SECONDS")
    if raw is None:
        return DEFAULT_INTERVAL
    try:
        return float(raw)
    except ValueError:
        logging.getLogger("vtop.keepalive").warning(
            "VTOP_KEEPALIVE_SECONDS is not a number; using %s", DEFAULT_INTERVAL
        )
        return DEFAULT_INTERVAL


@asynccontextmanager
async def _lifespan(_server):
    """Hold the session open for as long as the server runs.

    Stays armed after an expiry: when the user runs `vtop login` again, the
    provider reloads the session file and pings resume without a restart.
    """
    global _keepalive
    seconds = _keepalive_seconds()
    if seconds >= 30:
        _keepalive = KeepAlive(
            _client_or_raise,
            interval=seconds,
            on_event=lambda message: logging.getLogger("vtop.keepalive").info("%s", message),
            on_expired=_reset_client,
            resume_on_expiry=True,
        ).start_background()
        logging.getLogger("vtop.keepalive").info(
            "keep-alive armed every %.0fs", seconds
        )
    else:
        logging.getLogger("vtop.keepalive").info("keep-alive disabled")
    try:
        yield {}
    finally:
        if _keepalive is not None:
            _keepalive.stop()


server = MCPServer(
    name="vtop",
    title="VIT VTOP",
    version=__version__,
    lifespan=_lifespan,
    instructions=(
        "Read-only access to the student's own VIT VTOP account. Data covers the "
        "current semester: CGPA and credits, courses with attendance, upcoming "
        "assignments, scheduled events, feedback forms, and the proctor message. "
        "If a tool reports an expired session, the user must run `vtop login` in "
        "a terminal; you cannot re-authenticate."
    ),
)

_client: VtopClient | None = None
_lock = threading.Lock()


def _client_or_raise() -> VtopClient:
    global _client
    with _lock:
        if _client is None:
            _client = VtopClient(session=Session.load())
        return _client


def _reset_client() -> None:
    global _client
    with _lock:
        if _client is not None:
            _client.close()
            _client = None


def _as_tool_error(error: VtopError) -> ToolError:
    """ToolError is the one exception whose message the model actually reads."""
    message = f"{error} {('— ' + error.hint) if error.hint else ''}".strip()
    return ToolError(message)


def _call(operation):
    """Run ``operation(client)``, healing a stale client once, mapping errors."""
    try:
        return operation(_client_or_raise())
    except SessionExpired:
        # The session file may have been refreshed by `vtop login` since we
        # loaded it, so re-read it once before giving up.
        _reset_client()
        try:
            return operation(_client_or_raise())
        except VtopError as error:
            raise _as_tool_error(error) from error
    except VtopError as error:
        raise _as_tool_error(error) from error


def _semester(client: VtopClient, requested: str | None = None):
    """Newest semester, or the one the caller named."""
    options = parse_semesters(client.fetch(ep.TIMETABLE_PAGE))
    return resolve_semester(options, requested, None)


# --------------------------------------------------------------------- tools
@server.tool(description="Whether the saved VTOP session still works, and its age.")
def session_status() -> dict:
    client = _client_or_raise()
    session = client.require_session()
    alive = client.liveness()
    return {
        "live": alive,
        "age": session.describe_age(),
        "authorized_id": mask(session.authorized_id),
        "hint": "" if alive else "Run `vtop login` in a terminal to capture a fresh session.",
    }


@server.tool(description="Current CGPA, earned credits, credits required, placement remark.")
def cgpa() -> dict:
    def operation(client: VtopClient) -> dict:
        return parse_cgpa(client.fetch(ep.CGPA_CREDITS)).to_dict()

    return _call(operation)


@server.tool(description="Registered courses for the current semester, with type and attendance %.")
def courses() -> dict:
    def operation(client: VtopClient) -> dict:
        return parse_courses(client.fetch(ep.COURSE_DETAILS)).to_dict()

    return _call(operation)


@server.tool(
    description=(
        "Attendance per course for a semester: attended/total classes, percentage, "
        "debar status, plus the courses below a threshold (default 75%)."
    )
)
def attendance(threshold: float = 75.0, semester: str | None = None) -> dict:
    def operation(client: VtopClient) -> dict:
        chosen = _semester(client, semester)
        if chosen is None:
            raise RuntimeError("VTOP listed no semesters.")
        rows = parse_attendance_detail(
            client.fetch(ep.ATTENDANCE_DETAIL, semesterSubId=chosen.id)
        )
        marked = [row for row in rows if row.percent is not None]
        risky = [row for row in marked if row.percent is not None and row.percent < threshold]
        return {
            "semester": chosen.label,
            "threshold": threshold,
            "marked_courses": len(marked),
            "unmarked_courses": len(rows) - len(marked),
            "below_threshold": [row.to_dict() for row in risky],
            "courses": [row.to_dict() for row in rows],
        }

    return _call(operation)


@server.tool(description="Semester ids and labels, newest first.")
def semesters() -> list[dict]:
    def operation(client: VtopClient) -> list[dict]:
        return [semester.to_dict() for semester in parse_semesters(client.fetch(ep.TIMETABLE_PAGE))]

    return _call(operation)


@server.tool(
    description=(
        "Registered courses for a semester with course type, credits, slot, venue "
        "and faculty. Defaults to the newest semester."
    )
)
def timetable(semester: str | None = None) -> dict:
    def operation(client: VtopClient) -> dict:
        chosen = _semester(client, semester)
        if chosen is None:
            raise RuntimeError("VTOP listed no semesters.")
        body = client.fetch(ep.TIMETABLE, semesterSubId=chosen.id)
        return parse_timetable(body, semester=chosen.label).to_dict()

    return _call(operation)


@server.tool(
    description=(
        "Class times for one weekday (MON…SAT), from the weekly timetable grid. "
        "day defaults to today."
    )
)
def classes_today(day: str | None = None, semester: str | None = None) -> list[dict]:
    import datetime as _dt

    def operation(client: VtopClient) -> list[dict]:
        chosen = _semester(client, semester)
        if chosen is None:
            raise RuntimeError("VTOP listed no semesters.")
        slots = parse_week(client.fetch(ep.TIMETABLE, semesterSubId=chosen.id))
        wanted = (day or _dt.date.today().strftime("%a")).upper()[:3]
        return [slot.to_dict() for slot in for_day(slots, wanted)]

    return _call(operation)


@server.tool(description="Every scheduled class in the week: day, time, course, venue.")
def week(semester: str | None = None) -> list[dict]:
    def operation(client: VtopClient) -> list[dict]:
        chosen = _semester(client, semester)
        if chosen is None:
            raise RuntimeError("VTOP listed no semesters.")
        slots = parse_week(client.fetch(ep.TIMETABLE, semesterSubId=chosen.id))
        return [slot.to_dict() for slot in slots]

    return _call(operation)


@server.tool(
    description=(
        "Exam schedule for a semester: exam type (CAT1/CAT2/FAT), date, session, "
        "reporting time, venue and seat. Empty when VTOP has not published one yet."
    )
)
def exams(semester: str | None = None) -> dict:
    def operation(client: VtopClient) -> dict:
        chosen = _semester(client, semester)
        if chosen is None:
            raise RuntimeError("VTOP listed no semesters.")
        body = client.fetch(ep.EXAM_SCHEDULE, semesterSubId=chosen.id)
        entries = parse_exam_schedule(body)
        return {
            "semester": chosen.label,
            "published": bool(entries),
            "exams": [entry.to_dict() for entry in entries],
        }

    return _call(operation)


@server.tool(
    description=(
        "Assessment-level marks for a semester (CATs, quizzes, assignments): max "
        "mark, weightage, scored and weighted score per course, plus the weighted "
        "total. Empty when marks are not published yet."
    )
)
def marks(semester: str | None = None, course: str | None = None) -> dict:
    def operation(client: VtopClient) -> dict:
        chosen = _semester(client, semester)
        if chosen is None:
            raise RuntimeError("VTOP listed no semesters.")
        body = client.fetch(ep.MARKS, semesterSubId=chosen.id)
        if not has_marks(body):
            return {"semester": chosen.label, "published": False, "courses": []}
        courses = parse_marks(body)
        if course:
            courses = [row for row in courses if row.code.lower() == course.lower()]
        return {
            "semester": chosen.label,
            "published": True,
            "courses": [row.to_dict() for row in courses],
        }

    return _call(operation)


@server.tool(description="Grade history: CGPA, credits, and every graded course by exam month.")
def grades() -> dict:
    def operation(client: VtopClient) -> dict:
        return parse_grade_history(client.fetch(ep.GRADE_HISTORY)).to_dict()

    return _call(operation)


@server.tool(description="Student profile as label/value rows (programme, branch, contacts, family).")
def profile() -> dict:
    def operation(client: VtopClient) -> dict:
        return parse_key_values(client.fetch(ep.PROFILE))

    return _call(operation)


@server.tool(description="Fee receipts with amounts, total paid, and the payment breakdown.")
def fees() -> dict:
    def operation(client: VtopClient) -> dict:
        return parse_receipts(client.fetch(ep.FEES_RECEIPTS))

    return _call(operation)


@server.tool(
    description=(
        "List VTOP's 116 menu screens: label, route and group (Academics, "
        "Examinations, Finance, Hostels, Services...). Use it to find the route "
        "for read_screen."
    )
)
def list_screens(group: str | None = None) -> list[dict]:
    items = vtop_menu.MENU
    if group:
        items = tuple(item for item in items if group.lower() in item.group.lower())
    return [{"label": item.label, "route": item.route, "group": item.group} for item in items]


@server.tool(
    description=(
        "Read any VTOP menu screen by route or label. Returns label/value details, "
        "tables of rows, and a text excerpt. Credential, password and token "
        "columns are always redacted."
    )
)
def read_screen(route: str) -> dict:
    def operation(client: VtopClient) -> dict:
        try:
            item = vtop_menu.lookup(route)
        except KeyError as error:
            raise RuntimeError(str(error.args[0])) from error
        body = client.fetch_route(item.route)
        return parse_screen(body, route=item.route, label=item.label).to_dict()

    return _call(operation)


@server.tool(description="Library dues (Koha, LibSys, total).")
def library_dues() -> dict:
    def operation(client: VtopClient) -> dict:
        return parse_library_dues(client.fetch_route("finance/libraryPayments"))

    return _call(operation)


@server.tool(description="Online transfer configuration: chosen bank and past transactions.")
def transfers() -> dict:
    def operation(client: VtopClient) -> dict:
        return parse_online_transfers(client.fetch_route("finance/getOnlineTransfer"))

    return _call(operation)


@server.tool(
    description=(
        "File a hostel mess complaint. Two-step: call without confirm to get a "
        "preview of exactly what would be sent, then call again with confirm=true. "
        "Disabled if the server runs with VTOP_DISABLE_WRITES=1."
    )
)
def submit_mess_complaint(text: str, file_path: str, confirm: bool = False) -> dict:
    def operation(client: VtopClient) -> dict:
        return actions.submit_mess_complaint(client, text, file_path, confirm=confirm)

    return _call(operation)


@server.tool(
    description=(
        "Apply for hostel leave (home town, vacation, emergency, with-parent…). "
        "Two-step: call without confirm for a preview, then again with confirm=true. "
        "The request goes to the student's proctor for approval."
    )
)
def apply_leave(
    leave_type: str,
    from_date: str,
    to_date: str,
    place: str,
    reason: str,
    from_time: str = "08:00",
    to_time: str = "18:00",
    confirm: bool = False,
) -> dict:
    def operation(client: VtopClient) -> dict:
        return actions.apply_leave(
            client,
            leave_type=leave_type,
            from_date=from_date,
            to_date=to_date,
            from_time=from_time,
            to_time=to_time,
            place=place,
            reason=reason,
            confirm=confirm,
        )

    return _call(operation)


@server.tool(description="Whether writes are enabled for this installation, and where they are audited.")
def write_status() -> dict:
    return {
        "writes_enabled": writes.enabled(),
        "audit_log": str(writes.audit_path()),
        "available_writes": ["apply_leave", "submit_mess_complaint"],
        "hint": "" if writes.enabled() else "Unset VTOP_DISABLE_WRITES (or drop --no-writes) to allow writes.",
    }


@server.tool(description="Upcoming digital assignments with their last dates.")
def assignments() -> list[dict]:
    def operation(client: VtopClient) -> list[dict]:
        return [row.to_dict() for row in parse_assignments(client.fetch(ep.ASSIGNMENTS))]

    return _call(operation)


@server.tool(description="Scheduled events with dates, category and organizer.")
def events() -> list[dict]:
    def operation(client: VtopClient) -> list[dict]:
        return [row.to_dict() for row in parse_events(client.fetch(ep.EVENTS))]

    return _call(operation)


@server.tool(description="Recent feedback forms and whether each is still pending.")
def feedback() -> list[dict]:
    def operation(client: VtopClient) -> list[dict]:
        return [row.to_dict() for row in parse_feedbacks(client.fetch(ep.FEEDBACKS))]

    return _call(operation)


@server.tool(description="Proctor message shown on the dashboard, if there is one.")
def proctor_message() -> dict:
    def operation(client: VtopClient) -> dict:
        body = client.fetch(ep.PROCTOR_MESSAGE)
        message = flatten(document(body)) if body.strip() else ""
        return {"message": message, "present": bool(message)}

    return _call(operation)


def main() -> None:
    try:
        server.run(transport="stdio")
    finally:
        _reset_client()


if __name__ == "__main__":  # pragma: no cover
    main()
