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
