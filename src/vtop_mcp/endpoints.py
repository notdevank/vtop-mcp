"""The endpoint registry: one place that knows every VTOP route we touch.

Groups:

* ``dashboard`` — XHR fragments. POST with ``authorizedID`` + ``_csrf`` and an
  ``X-Requested-With`` header; the body is an HTML fragment, not JSON.
* ``page`` — normal navigable pages (full HTML documents).

Adding a route is a one-line change here plus a parser. Nothing else in the
package hardcodes a VTOP path.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Endpoint:
    name: str
    path: str
    method: str = "POST"
    kind: str = "dashboard"
    description: str = ""
    allow_empty: bool = False
    params: tuple[str, ...] = ()


# --- session / navigation ---------------------------------------------------
CONTENT = Endpoint(
    name="content",
    path="/vtop/content",
    method="GET",
    kind="page",
    description="Authenticated shell: carries authorizedID + a fresh _csrf.",
)
MAIN_PAGE = Endpoint(
    name="main_page",
    path="/vtop/main/page",
    method="GET",
    kind="page",
    description="Post-login application frame.",
)

# --- dashboard data (current semester) --------------------------------------
CGPA_CREDITS = Endpoint(
    name="cgpa_credits",
    path="/vtop/get/dashboard/current/cgpa/credits",
    description="CGPA, earned credits, credits required.",
)
COURSE_DETAILS = Endpoint(
    name="course_details",
    path="/vtop/get/dashboard/current/semester/course/details",
    description="Registered courses for the current semester with attendance %.",
)
ASSIGNMENTS = Endpoint(
    name="assignments",
    path="/vtop/get/upcoming/digital/assignments",
    description="Upcoming digital assignments and their last dates.",
)
EVENTS = Endpoint(
    name="events",
    path="/vtop/get/scheduled/events",
    description="Scheduled events grouped by day.",
)
FEEDBACKS = Endpoint(
    name="feedbacks",
    path="/vtop/get/last/five/feedbacks",
    description="Last five feedback submissions.",
)
PROCTOR_MESSAGE = Endpoint(
    name="proctor_message",
    path="/vtop/get/dashboard/proctor/message",
    description="Proctor message shown on the dashboard.",
    allow_empty=True,
)


# --- academic pages + their data fragments --------------------------------
# Each page renders a form; selecting a semester POSTs to a sibling
# ``process*`` route that returns the actual fragment. The page is also the
# source of the semester list, so it is fetched once per lookup.
TIMETABLE_PAGE = Endpoint(
    name="timetable_page",
    path="/vtop/academics/common/StudentTimeTable",
    kind="page",
    description="Timetable form; carries the semester options.",
    params=("semesterSubId",),
)
TIMETABLE = Endpoint(
    name="timetable",
    path="/vtop/processViewTimeTable",
    kind="fragment",
    description="Registered courses with slots, venues and faculty for one semester.",
    params=("semesterSubId",),
)
ATTENDANCE_PAGE = Endpoint(
    name="attendance_page",
    path="/vtop/academics/common/StudentAttendance",
    kind="page",
    description="Attendance form; carries the semester options.",
    params=("semesterSubId",),
)
ATTENDANCE_DETAIL = Endpoint(
    name="attendance_detail",
    path="/vtop/processViewStudentAttendance",
    kind="fragment",
    description="Per-course attended/total classes, percentage and debar status.",
    params=("semesterSubId",),
)
EXAM_SCHEDULE = Endpoint(
    name="exam_schedule",
    path="/vtop/examinations/doSearchExamScheduleForStudent",
    kind="page",
    description="Exam schedule search form.",
    params=("semesterSubId",),
)

# --- examinations & records ------------------------------------------------
MARKS_PAGE = Endpoint(
    name="marks_page",
    path="/vtop/examinations/StudentMarkView",
    kind="page",
    description="Marks form; carries the semester options.",
    params=("semesterSubId",),
)
MARKS = Endpoint(
    name="marks",
    path="/vtop/examinations/doStudentMarkView",
    kind="fragment",
    description="Per-course assessment marks with weightage, for one semester.",
    params=("semesterSubId",),
)
GRADE_HISTORY = Endpoint(
    name="grade_history",
    path="/vtop/examinations/examGradeView/StudentGradeHistory",
    kind="page",
    description="Every course ever taken, with grade and exam month.",
)
PROFILE = Endpoint(
    name="profile",
    path="/vtop/studentsRecord/StudentProfileAllView",
    kind="page",
    description="Student profile as label/value rows.",
)
PROCTOR_DETAILS = Endpoint(
    name="proctor_details",
    path="/vtop/proctor/viewProctorDetails",
    kind="page",
    description="Assigned proctor: id, name, designation, contact.",
)
FEES_RECEIPTS = Endpoint(
    name="fees_receipts",
    path="/vtop/finance/getStudentReceipts",
    kind="page",
    description="Fee receipts/challans and the payment breakdown.",
)
FEES_INTIMATION = Endpoint(
    name="fees_intimation",
    path="/vtop/finance/getStudentFeesIntimation",
    kind="page",
    description="Fee intimation letter entries per term.",
)
CLASS_MESSAGES = Endpoint(
    name="class_messages",
    path="/vtop/academics/common/StudentClassMessage",
    kind="page",
    description="Class messages from faculty.",
)
CALENDAR = Endpoint(
    name="calendar",
    path="/vtop/academics/common/CalendarPreview",
    kind="page",
    description="Academic calendar: events, holidays, instruction days.",
)

ENDPOINTS: dict[str, Endpoint] = {
    endpoint.name: endpoint
    for endpoint in (
        CONTENT,
        MAIN_PAGE,
        CGPA_CREDITS,
        COURSE_DETAILS,
        ASSIGNMENTS,
        EVENTS,
        FEEDBACKS,
        PROCTOR_MESSAGE,
        TIMETABLE_PAGE,
        TIMETABLE,
        ATTENDANCE_PAGE,
        ATTENDANCE_DETAIL,
        EXAM_SCHEDULE,
        MARKS_PAGE,
        MARKS,
        GRADE_HISTORY,
        PROFILE,
        PROCTOR_DETAILS,
        FEES_RECEIPTS,
        FEES_INTIMATION,
        CLASS_MESSAGES,
        CALENDAR,
    )
}

DASHBOARD_ENDPOINTS: tuple[Endpoint, ...] = (
    CGPA_CREDITS,
    COURSE_DETAILS,
    ASSIGNMENTS,
    EVENTS,
    FEEDBACKS,
    PROCTOR_MESSAGE,
)


def lookup(name: str) -> Endpoint:
    """Resolve an endpoint by name, printing the valid names when it is unknown."""
    try:
        return ENDPOINTS[name]
    except KeyError:
        valid = ", ".join(sorted(ENDPOINTS))
        raise KeyError(f"Unknown endpoint {name!r}. Known endpoints: {valid}") from None
