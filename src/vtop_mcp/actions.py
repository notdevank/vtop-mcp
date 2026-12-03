"""Typed write actions. Each one is a small, named, validated operation.

Not a generic "post this form" escape hatch — deliberately. Every action here
has its own endpoint, its own validation, and its own preview text, so a caller
cannot repurpose it to submit something else.

The only write implemented so far is the hostel mess complaint: one text field
and one photo/PDF, which the portal itself validates arm-tightly. It is the
safest useful write to start with. Leave requests and course registration are
queued for the same treatment, not for a generic writer.
"""

from __future__ import annotations

from . import writes
from .client import VtopClient
from .parsers.html import document, text as visible_text

MESS_COMPLAINT_PATH = "/vtop/hostels/messComplaint/save"
LEAVE_APPLY_PATH = "/vtop/hostels/student/leave/3"

# The portal's own leave codes, from the <select> on hostels/student/leave/2.
LEAVE_TYPES = {
    "WV": "Winter Vacation",
    "HT1": "Home Town",
    "EY1": "Emergency Leave",
    "LG1": "Local Guardian",
    "WP": "With Parent Leave",
    "SV": "Summer Vacation",
    "EP": "Official Leave (gate / campus interview)",
}

_OK_MARKERS = ("success", "submitted", "recorded", "thank", "received")
_FAIL_MARKERS = ("error", "failed", "invalid", "not allowed", "cannot", "must ", "please ")


def _classify(body: str) -> tuple[bool, str]:
    """Best-effort read of VTOP's HTML reply. Honest about being a heuristic."""
    excerpt = visible_text(document(body))[:300]
    lowered = excerpt.lower()
    if any(marker in lowered for marker in _FAIL_MARKERS):
        return False, excerpt
    if any(marker in lowered for marker in _OK_MARKERS):
        return True, excerpt
    return True, excerpt  # HTTP 200 with no error markers


def _check_date(raw: str, field: str):
    from datetime import date

    try:
        return date.fromisoformat((raw or "").strip())
    except ValueError:
        raise writes.WriteRefused(
            f"{field} must be a date like 2026-12-12 — got {raw!r}.",
            hint="Nothing was sent.",
        ) from None


def _check_time(raw: str, field: str) -> str:
    from datetime import time as clock

    try:
        parsed = clock.fromisoformat((raw or "").strip())
    except ValueError:
        raise writes.WriteRefused(
            f"{field} must be a time like 08:00 — got {raw!r}.",
            hint="Nothing was sent.",
        ) from None
    return parsed.strftime("%H:%M")


def apply_leave(
    client: VtopClient,
    *,
    leave_type: str,
    from_date: str,
    to_date: str,
    from_time: str = "08:00",
    to_time: str = "18:00",
    place: str,
    reason: str,
    confirm: bool = False,
) -> dict:
    """Apply for hostel leave (home town, vacation, emergency…).

    Mirrors the portal's own form: the submit button on
    ``hostels/student/leave/2`` POSTs to ``hostels/student/leave/3`` with the
    serialized ``LeaveRequestForm`` plus csrf/authorizedID.
    """
    writes.require_enabled()

    code = (leave_type or "").strip().upper()
    if code not in LEAVE_TYPES:
        raise writes.WriteRefused(
            f"Unknown leave type {leave_type!r}. Known: {', '.join(sorted(LEAVE_TYPES))}.",
            hint="Nothing was sent.",
        )
    start = _check_date(from_date, "--from")
    end = _check_date(to_date, "--to")
    start_time = _check_time(from_time, "--from-time")
    end_time = _check_time(to_time, "--to-time")
    if end < start:
        raise writes.WriteRefused(
            f"Leave ends ({end}) before it starts ({start}).", hint="Nothing was sent."
        )
    if end == start and end_time <= start_time:
        raise writes.WriteRefused(
            "Same-day leave must end after it starts.", hint="Nothing was sent."
        )
    visiting = (place or "").strip()
    why = (reason or "").strip()
    if not visiting:
        raise writes.WriteRefused("VTOP requires the visiting place.", hint="Nothing was sent.")
    if not why:
        raise writes.WriteRefused("VTOP requires a reason.", hint="Nothing was sent.")

    preview = writes.Preview(
        action="leave_apply",
        summary=(
            f"Apply for {LEAVE_TYPES[code]} leave: {start} {start_time} → {end} {end_time} "
            f"({visiting})"
        ),
        target=LEAVE_APPLY_PATH,
        fields={
            "leaveCode": f"{code} — {LEAVE_TYPES[code]}",
            "from": f"{start} {start_time}",
            "to": f"{end} {end_time}",
            "visitingPlace": visiting,
            "reason": why,
        },
        warnings=[
            "This goes to your proctor for approval and is a real request.",
            "You can cancel a pending leave from the portal's leave status screen.",
        ],
    )
    if not confirm:
        return preview.to_dict()

    response = client.post_form(
        LEAVE_APPLY_PATH,
        {
            "leaveCode": code,
            "visitingPlace": visiting,
            "leaveFromDate": start.isoformat(),
            "fromTime": start_time,
            "leaveToDate": end.isoformat(),
            "toTime": end_time,
            "reason": why,
            "form": "LeaveRequestForm",
            "control": "submitControl2",
        },
    )
    likely_ok, excerpt = _classify(response.text or "")
    ok = bool(likely_ok and response.status_code == 200)
    writes.record("leave_apply", preview.summary, "submitted" if ok else "unclear", excerpt)
    return {
        "action": "leave_apply",
        "sent": True,
        "status": response.status_code,
        "likely_success": ok,
        "response_excerpt": excerpt,
        "note": "VTOP replies with HTML; check the leave status screen if this looks wrong.",
    }


def submit_mess_complaint(
    client: VtopClient,
    complaint: str,
    attachment: str,
    *,
    confirm: bool = False,
) -> dict:
    """File a hostel mess complaint. Preview unless ``confirm=True``."""
    writes.require_enabled()

    text = writes.check_complaint_text(complaint)
    path, mime = writes.check_upload(attachment)

    preview = writes.Preview(
        action="mess_complaint",
        summary=f"File a hostel mess complaint ({len(text)} characters) with {path.name}",
        target=MESS_COMPLAINT_PATH,
        fields={"complaintData": text, "attachment": f"{path.name} ({mime})"},
        warnings=[
            "This is a real submission to the hostel office and cannot be undone here.",
            f"VTOP caps the text at {writes.MAX_COMPLAINT_CHARS} characters and requires an attachment.",
        ],
    )
    if not confirm:
        return preview.to_dict()

    response = client.post_multipart(
        MESS_COMPLAINT_PATH,
        fields={"complaintData": text},
        upload_name="complaintFile",
        upload_path=path,
        upload_mime=mime,
    )
    likely_ok, excerpt = _classify(response.text or "")
    writes.record(
        "mess_complaint",
        text,
        "submitted" if likely_ok and response.status_code == 200 else "unclear",
        excerpt,
    )
    return {
        "action": "mess_complaint",
        "sent": True,
        "status": response.status_code,
        "likely_success": bool(likely_ok and response.status_code == 200),
        "response_excerpt": excerpt,
        "note": "VTOP replies with HTML, not JSON; inspect response_excerpt if this looks wrong.",
    }
