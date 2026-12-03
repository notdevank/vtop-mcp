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
