"""The `vtop` command line.

Shape of the tool: one interactive command (`login`) that captures a browser
session, one diagnostic (`doctor`), one dump (`capture`), and then thin verbs
over parsers. Everything prints human output and exits non-zero with an
actionable hint on failure.
"""

from __future__ import annotations

import argparse
import getpass
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.table import Table

from . import endpoints as ep
from . import menu
from .client import VtopClient
from .endpoints import DASHBOARD_ENDPOINTS
from .errors import VtopError
from .parsers import (
    overall_attendance,
    parse_assignments,
    parse_cgpa,
    parse_courses,
    parse_attendance_detail,
    parse_events,
    parse_exam_schedule,
    parse_feedbacks,
    parse_semesters,
    for_day,
    has_marks,
    parse_grade_history,
    parse_key_values,
    parse_library_dues,
    parse_online_transfers,
    parse_screen,
    parse_marks,
    parse_receipts,
    parse_fees_intimation,
    parse_profile,
    parse_timetable,
    parse_week,
    resolve_semester,
    under_threshold,
)
from .parsers.html import document, text as flatten
from .portal import describe, discover_login_challenge
from .session import Session, default_session_path
from .tokens import mask

# When piped (CI, a log, this tool's own output) rich assumes 80 columns and
# starts breaking inside words. A wider floor keeps captured output readable
# without changing anything for an interactive terminal.
console = Console(stderr=False, width=None if sys.stdout.isatty() else 120)
error_console = Console(stderr=True)

ATTENDANCE_WARN = 75.0


# --------------------------------------------------------------------------- helpers
def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")


def _load_client(args: argparse.Namespace) -> VtopClient:
    """Build a client bound to the saved session."""
    session_path = Path(args.session).expanduser() if getattr(args, "session", None) else None
    session = Session.load(session_path)
    return VtopClient(session=session)


def _die(error: VtopError) -> int:
    error_console.print(f"[bold red]✗[/] {error}")
    if error.hint:
        error_console.print(f"  [dim]{error.hint}[/]")
    return 1


def _attendance_style(value: float | None) -> str:
    if value is None:
        return "dim"
    if value < ATTENDANCE_WARN:
        return "bold red"
    if value < 80:
        return "yellow"
    return "green"


# --------------------------------------------------------------------------- commands
def cmd_login(args: argparse.Namespace) -> int:
    raw_cookie = args.cookie
    if raw_cookie == "-":
        raw_cookie = sys.stdin.read().strip()
    if not raw_cookie:
        console.print(
            "\n[bold]Log in once in your browser, then hand the session to this tool.[/]\n"
            "  1. Open [cyan]https://vtop.vit.ac.in/vtop/login[/] and log in normally.\n"
            "  2. Open DevTools → [bold]Application[/] → [bold]Cookies[/] → "
            "[cyan]https://vtop.vit.ac.in[/].\n"
            "  3. Copy the value of [bold]JSESSIONID[/] (or paste the whole "
            "[bold]Cookie:[/] request header from the Network tab).\n"
        )
        raw_cookie = getpass.getpass("Paste the JSESSIONID / Cookie header: ").strip()
        if not raw_cookie:
            error_console.print("[red]Nothing pasted; nothing to do.[/]")
            return 2

    try:
        cookies = VtopClient.parse_cookie_header(raw_cookie)
    except VtopError as error:
        return _die(error)

    session_path = Path(args.session).expanduser() if args.session else None
    client = VtopClient()
    try:
        session = client.authenticate(cookies, landing_url=args.url)
    except VtopError as error:
        client.close()
        return _die(error)
    finally:
        client.close()

    saved = session.save(session_path)
    console.print(
        f"[bold green]✓[/] Session captured and saved to [cyan]{saved}[/]\n"
        f"  authorizedID [dim]{mask(session.authorized_id)}[/] · "
        f"csrf [dim]{mask(session.csrf)}[/]\n"
        f"  [dim]VTOP sessions are short-lived; when `vtop status` says expired, "
        f"repeat `vtop login`.[/]"
    )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    try:
        client = _load_client(args)
    except VtopError as error:
        return _die(error)
    try:
        session = client.require_session()
        alive = client.liveness()
    except VtopError as error:
        return _die(error)
    finally:
        client.close()

    if alive:
        console.print(
            f"[bold green]● live[/]  session age {session.describe_age()} · "
            f"authorizedID [dim]{mask(session.authorized_id)}[/]"
        )
        return 0
    error_console.print("[bold red]● expired[/]  VTOP no longer accepts this session.")
    error_console.print("  [dim]Run `vtop login` to capture a fresh one.[/]")
    return 1


def cmd_logout(args: argparse.Namespace) -> int:
    session_path = Path(args.session).expanduser() if args.session else None
    removed = Session.delete(session_path)
    console.print("[green]✓[/] Session file removed." if removed else "[dim]No session file existed.[/]")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    console.print(f"[bold]vtop-mcp doctor[/]  base [cyan]{args.base_url}[/]\n")

    try:
        challenge = discover_login_challenge(args.base_url)
    except VtopError as error:
        _die(error)
        challenge = None

    if challenge is not None:
        mark = "[green]✓[/]" if challenge.reachable else "[red]✗[/]"
        console.print(f"  {mark} portal: {describe(challenge)}")
        if challenge.sitekey:
            console.print(f"    [dim]reCAPTCHA sitekey {challenge.sitekey}[/]")

    session_path = Path(args.session).expanduser() if args.session else default_session_path()
    if session_path.exists():
        try:
            session = Session.load(session_path)
        except VtopError as error:
            console.print(f"  [red]✗[/] saved session unreadable: {error}")
        else:
            console.print(
                f"  [green]✓[/] saved session: age {session.describe_age()}, "
                f"authorizedID {mask(session.authorized_id)}"
            )
            console.print(f"    [dim]{session_path}[/]")
    else:
        console.print(f"  [yellow]·[/] no saved session at [dim]{session_path}[/]")

    console.print(
        "\n[dim]If the challenge is reCAPTCHA, a scripted login is impossible by design —\n"
        "log in through the browser and use `vtop login` with the resulting cookie.[/]"
    )
    return 0 if challenge is None or challenge.reachable else 1


def cmd_endpoints(args: argparse.Namespace) -> int:
    table = Table(title="VTOP endpoints", show_lines=False, header_style="bold")
    table.add_column("name")
    table.add_column("method")
    table.add_column("path", min_width=40, overflow="fold")
    table.add_column("description", overflow="fold")
    for endpoint in ep.ENDPOINTS.values():
        table.add_row(endpoint.name, endpoint.method, endpoint.path, endpoint.description)
    console.print(table)
    return 0


def _capture_dir(base: str | None) -> Path:
    root = Path(base).expanduser() if base else Path("captures") / time.strftime("%Y%m%d-%H%M%S")
    root.mkdir(parents=True, exist_ok=True)
    return root


def cmd_capture(args: argparse.Namespace) -> int:
    try:
        client = _load_client(args)
    except VtopError as error:
        return _die(error)

    targets = (
        [ep.lookup(args.endpoint)] if args.endpoint else list(DASHBOARD_ENDPOINTS)
    )
    destination = _capture_dir(args.out)
    table = Table(title=f"captures → {destination}", header_style="bold")
    table.add_column("endpoint")
    table.add_column("bytes", justify="right")
    table.add_column("note")

    failures = 0
    try:
        for endpoint in targets:
            try:
                body = client.fetch(endpoint)
            except VtopError as error:
                failures += 1
                table.add_row(endpoint.name, "—", f"[red]{error}[/]")
                continue
            path = destination / f"{endpoint.name}.html"
            path.write_text(body, encoding="utf-8")
            note = "[dim]empty (ok)[/]" if not body.strip() and endpoint.allow_empty else "[green]ok[/]"
            table.add_row(endpoint.name, str(len(body)), note)
    finally:
        client.close()

    console.print(table)
    return 1 if failures else 0


def cmd_fetch(args: argparse.Namespace) -> int:
    try:
        endpoint = ep.lookup(args.endpoint)
    except KeyError as error:
        error_console.print(f"[red]{error.args[0]}[/]")
        return 2
    try:
        client = _load_client(args)
    except VtopError as error:
        return _die(error)
    try:
        body = client.fetch(endpoint)
    except VtopError as error:
        return _die(error)
    finally:
        client.close()

    if args.out:
        Path(args.out).expanduser().write_text(body, encoding="utf-8")
        console.print(f"[green]✓[/] wrote {len(body)} bytes to {args.out}")
    else:
        print(body)
    return 0


def cmd_cgpa(args: argparse.Namespace) -> int:
    try:
        client = _load_client(args)
    except VtopError as error:
        return _die(error)
    try:
        body = client.fetch(ep.CGPA_CREDITS)
    except VtopError as error:
        return _die(error)
    finally:
        client.close()

    try:
        result = parse_cgpa(body)
    except VtopError as error:
        return _die(error)
    if args.json:
        json.dump(result.to_dict(), sys.stdout, indent=2)
        print()
        return 0

    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="dim")
    table.add_column(style="bold")
    if result.current_cgpa is not None:
        table.add_row("CGPA", f"{result.current_cgpa:g}")
    if result.earned_credits is not None:
        table.add_row("credits earned", f"{result.earned_credits:g}")
    if result.credits_required is not None:
        table.add_row("credits required", f"{result.credits_required:g}")
    console.print(table)
    return 0


def _print_courses(result, *, show_threshold_note: bool) -> None:
    table = Table(
        title=f"Current semester{f' · {result.semester}' if result.semester else ''}",
        header_style="bold",
    )
    table.add_column("#", justify="right", style="dim")
    table.add_column("code")
    table.add_column("course", overflow="fold")
    table.add_column("type", style="dim")
    table.add_column("attendance", justify="right")
    table.add_column("remark", style="dim")

    for index, course in enumerate(result.courses, start=1):
        table.add_row(
            str(index),
            course.code or "—",
            course.title,
            course.course_type,
            f"[{_attendance_style(course.attendance)}]{course.attendance_label}[/]",
            course.remark,
        )
    console.print(table)

    average = overall_attendance(result.courses)
    if average is not None:
        console.print(
            f"  mean attendance [{_attendance_style(average)}]{average:.1f}%[/] "
            f"across {len(result.courses)} courses"
        )
    if show_threshold_note:
        risky = under_threshold(result.courses, ATTENDANCE_WARN)
        if risky:
            console.print(
                f"  [bold red]{len(risky)}[/] below {ATTENDANCE_WARN:g}%: "
                + ", ".join(course.code or course.title for course in risky)
            )


def cmd_courses(args: argparse.Namespace) -> int:
    try:
        client = _load_client(args)
    except VtopError as error:
        return _die(error)
    try:
        body = client.fetch(ep.COURSE_DETAILS)
    except VtopError as error:
        return _die(error)
    finally:
        client.close()

    try:
        result = parse_courses(body)
    except VtopError as error:
        return _die(error)
    if args.json:
        json.dump(result.to_dict(), sys.stdout, indent=2)
        print()
        return 0
    _print_courses(result, show_threshold_note=args.attendance)
    return 0


def cmd_semesters(args: argparse.Namespace) -> int:
    try:
        options = parse_semesters(_fetch_body(args, ep.TIMETABLE_PAGE))
    except VtopError as error:
        return _die(error)

    if args.json:
        json.dump([semester.to_dict() for semester in options], sys.stdout, indent=2)
        print()
        return 0

    table = Table(title="Semesters", header_style="bold")
    table.add_column("id")
    table.add_column("label")
    table.add_column("", style="dim")
    for index, semester in enumerate(options):
        table.add_row(semester.id, semester.label, "current" if index == 0 else "")
    console.print(table)
    return 0


def cmd_timetable(args: argparse.Namespace) -> int:
    try:
        chosen, _ = _choose_semester(args, ep.TIMETABLE_PAGE)
        if chosen is None:
            error_console.print("[red]VTOP listed no semesters to choose from.[/]")
            return 1
        body = _fetch_body(args, ep.TIMETABLE, semesterSubId=chosen.id)
        timetable = parse_timetable(body, semester=chosen.label)
    except VtopError as error:
        return _die(error)
    except LookupError as error:
        error_console.print(f"[red]{error}[/]")
        return 2

    if args.json:
        json.dump(timetable.to_dict(), sys.stdout, indent=2)
        print()
        return 0

    table = Table(title=f"Registered courses · {timetable.semester}", header_style="bold")
    table.add_column("code")
    table.add_column("course", overflow="fold")
    table.add_column("kind", style="dim")
    table.add_column("L-T-P-J-C", style="dim")
    table.add_column("slot · venue")
    table.add_column("faculty", style="dim", overflow="fold")
    for entry in timetable.courses:
        table.add_row(
            entry.code or "—",
            entry.title,
            entry.kind,
            entry.credits,
            entry.where or "—",
            entry.faculty,
        )
    console.print(table)
    if timetable.dropped:
        console.print(
            "  [dim]dropped:[/] "
            + ", ".join(sorted({entry.code for entry in timetable.dropped}))
        )
    return 0


def cmd_attendance(args: argparse.Namespace) -> int:
    try:
        chosen, _ = _choose_semester(args, ep.ATTENDANCE_PAGE)
        if chosen is None:
            error_console.print("[red]VTOP listed no semesters to choose from.[/]")
            return 1
        body = _fetch_body(args, ep.ATTENDANCE_DETAIL, semesterSubId=chosen.id)
        rows = parse_attendance_detail(body)
    except VtopError as error:
        return _die(error)
    except LookupError as error:
        error_console.print(f"[red]{error}[/]")
        return 2

    if args.json:
        json.dump([row.to_dict() for row in rows], sys.stdout, indent=2)
        print()
        return 0

    scored = [row for row in rows if row.percent is not None]
    ordered = sorted(scored, key=lambda row: row.percent) + [
        row for row in rows if row.percent is None
    ]

    table = Table(title=f"Attendance · {chosen.label}", header_style="bold")
    table.add_column("code")
    table.add_column("course", overflow="fold")
    table.add_column("attended", justify="right")
    table.add_column("%", justify="right")
    table.add_column("debar", style="dim")
    for row in ordered:
        attended = "—" if row.attended is None else f"{row.attended}/{row.total}"
        style = "dim" if row.percent is None else _attendance_style(row.percent)
        table.add_row(
            row.code or "—",
            row.title,
            attended,
            f"[{style}]{row.percent_label}[/]",
            row.debar if row.debar not in {"", "-"} else "",
        )
    console.print(table)

    classified = [row for row in rows if row.percent is not None]
    risky = [row for row in classified if row.percent is not None and row.percent < ATTENDANCE_WARN]
    if risky:
        console.print(
            f"  [bold red]{len(risky)}[/] below {ATTENDANCE_WARN:g}%: "
            + ", ".join(row.code or row.title for row in risky)
        )
    else:
        console.print(f"  [green]Every marked course is at or above {ATTENDANCE_WARN:g}%.[/]")
    unmarked = len(rows) - len(classified)
    if unmarked:
        console.print(f"  [dim]{unmarked} course(s) have no classes marked yet.[/]")
    return 0



def _fetch_body(args: argparse.Namespace, endpoint, **overrides: str) -> str:
    """Load the session, fetch one endpoint, always close the client."""
    client = _load_client(args)
    try:
        return client.fetch(endpoint, **overrides)
    finally:
        client.close()


def _choose_semester(args: argparse.Namespace, page_endpoint):
    """Read the semester list off an academic page and pick one.

    Academic pages render the full history newest-first, so the default is the
    first option and `--semester` overrides it by id or label.
    """
    options = parse_semesters(_fetch_body(args, page_endpoint))
    return resolve_semester(options, getattr(args, "semester", None), None), options


def _weekly_slots(args: argparse.Namespace):
    """Fetch the newest semester's timetable and turn its grid into slots."""
    chosen, _ = _choose_semester(args, ep.TIMETABLE_PAGE)
    if chosen is None:
        raise LookupError("VTOP listed no semesters to choose from.")
    body = _fetch_body(args, ep.TIMETABLE, semesterSubId=chosen.id)
    return chosen, parse_week(body)


def _print_slots(chosen, slots, title: str) -> None:
    if not slots:
        console.print(f"[dim]{title}: no classes.[/]")
        return
    table = Table(title=f"{title} · {chosen.label}", header_style="bold")
    table.add_column("day", style="bold")
    table.add_column("time", no_wrap=True)
    table.add_column("kind", style="dim")
    table.add_column("course")
    table.add_column("venue", style="dim")
    for slot in slots:
        table.add_row(slot.day, f"{slot.start}–{slot.end}", slot.kind, slot.label, slot.venue or "—")
    console.print(table)


def cmd_week(args: argparse.Namespace) -> int:
    try:
        chosen, slots = _weekly_slots(args)
    except VtopError as error:
        return _die(error)
    except LookupError as error:
        error_console.print(f"[red]{error}[/]")
        return 2

    if args.json:
        json.dump([slot.to_dict() for slot in slots], sys.stdout, indent=2)
        print()
        return 0
    _print_slots(chosen, slots, "Week")
    return 0


def cmd_today(args: argparse.Namespace) -> int:
    try:
        chosen, slots = _weekly_slots(args)
    except VtopError as error:
        return _die(error)
    except LookupError as error:
        error_console.print(f"[red]{error}[/]")
        return 2

    day = args.day.upper()[:3] if args.day else datetime.now().strftime("%a").upper()[:3]
    todays = for_day(slots, day)

    if args.json:
        json.dump([slot.to_dict() for slot in todays], sys.stdout, indent=2)
        print()
        return 0
    _print_slots(chosen, todays, f"{day}")
    return 0


def cmd_screens(args: argparse.Namespace) -> int:
    items = menu.MENU
    if args.group:
        items = tuple(item for item in items if args.group.lower() in item.group.lower())
    if args.json:
        json.dump([{"label": i.label, "route": i.route, "group": i.group} for i in items], sys.stdout, indent=2)
        print()
        return 0
    table = Table(title=f"VTOP menu · {len(items)} screens", header_style="bold")
    table.add_column("group", style="dim")
    table.add_column("label")
    table.add_column("route", overflow="fold")
    for item in items:
        table.add_row(item.group, item.label, item.route)
    console.print(table)
    return 0


def cmd_screen(args: argparse.Namespace) -> int:
    try:
        item = menu.lookup(args.target)
    except KeyError as error:
        error_console.print(f"[red]{error.args[0]}[/]")
        return 2
    try:
        client = _load_client(args)
        try:
            body = client.fetch_route(item.route)
        finally:
            client.close()
        screen = parse_screen(body, route=item.route, label=item.label)
    except VtopError as error:
        return _die(error)

    if args.json:
        json.dump(screen.to_dict(), sys.stdout, indent=2)
        print()
        return 0

    console.print(f"[bold]{item.label}[/] [dim]· {item.route}[/]")
    if screen.title and screen.title != item.label:
        console.print(f"  [dim]{screen.title}[/]")
    if screen.redacted:
        console.print("  [yellow]⚠ sensitive columns masked[/]")

    if screen.details:
        table = Table(show_header=False, box=None, padding=(0, 2))
        table.add_column(style="dim", overflow="fold")
        table.add_column(overflow="fold")
        for key, value in list(screen.details.items())[: args.limit]:
            table.add_row(key, value)
        console.print(table)

    for index, view in enumerate(screen.tables):
        if not view.rows and not any(view.headers):
            continue
        table = Table(header_style="bold", title=f"table {index + 1}" if len(screen.tables) > 1 else None)
        headers = [h for h in view.headers] or [f"c{i + 1}" for i in range(len(view.rows[0]) if view.rows else 0)]
        for header in headers:
            table.add_column(header[:40], overflow="fold")
        for row in view.rows[: args.limit]:
            padded = list(row) + [""] * (len(headers) - len(row))
            table.add_row(*padded[: len(headers)])
        console.print(table)
        if view.truncated or len(view.rows) > args.limit:
            console.print(f"  [dim]truncated to {args.limit} rows[/]")

    if not screen.details and not screen.tables:
        console.print(f"  [dim]{screen.text[:600]}[/]")
    return 0


def cmd_library(args: argparse.Namespace) -> int:
    try:
        client = _load_client(args)
        try:
            dues = parse_library_dues(client.fetch_route("finance/libraryPayments"))
        finally:
            client.close()
    except VtopError as error:
        return _die(error)
    if args.json:
        json.dump(dues, sys.stdout, indent=2)
        print()
        return 0
    total = dues["total"] or 0.0
    style = "red" if total > 0 else "green"
    console.print(f"[{style}]Library due ₹{total:,.2f}[/]")
    console.print(f"  [dim]Koha ₹{dues['koha'] or 0:,.2f} · LibSys ₹{dues['libsys'] or 0:,.2f}[/]")
    return 0


def cmd_transfers(args: argparse.Namespace) -> int:
    try:
        client = _load_client(args)
        try:
            result = parse_online_transfers(client.fetch_route("finance/getOnlineTransfer"))
        finally:
            client.close()
    except VtopError as error:
        return _die(error)
    if args.json:
        json.dump(result, sys.stdout, indent=2)
        print()
        return 0
    if not result["configured"]:
        console.print("[dim]No online transfer configured on the portal.[/]")
        return 0
    console.print(f"[bold]Bank[/] {result['bank'] or '—'} · {len(result['transactions'])} transaction(s)")
    if result["transactions"]:
        table = Table(header_style="bold")
        for column in ("year", "amount", "currency", "purpose", "type", "date"):
            table.add_column(column)
        for row in result["transactions"]:
            table.add_row(
                str(row.get("year", "")),
                f"₹{row['amount']:,.2f}" if row.get("amount") is not None else "—",
                row.get("currency", ""),
                row.get("purpose", ""),
                row.get("type", ""),
                row.get("date", ""),
            )
        console.print(table)
    return 0


def cmd_marks(args: argparse.Namespace) -> int:
    try:
        chosen, _ = _choose_semester(args, ep.MARKS_PAGE)
        if chosen is None:
            error_console.print("[red]VTOP listed no semesters to choose from.[/]")
            return 1
        body = _fetch_body(args, ep.MARKS, semesterSubId=chosen.id)
    except VtopError as error:
        return _die(error)
    except LookupError as error:
        error_console.print(f"[red]{error}[/]")
        return 2

    if not has_marks(body):
        console.print(
            f"[dim]No marks published for {chosen.label} yet.[/]\n"
            "  [dim]Try a finished semester: `vtop marks --semester VL20262701`[/]"
        )
        return 0

    try:
        courses = parse_marks(body)
    except VtopError as error:
        return _die(error)

    if args.course:
        courses = [course for course in courses if course.code.lower() == args.course.lower()]
        if not courses:
            error_console.print(f"[red]No course matching {args.course!r} in this semester.[/]")
            return 2

    if args.json:
        json.dump([course.to_dict() for course in courses], sys.stdout, indent=2)
        print()
        return 0

    if args.detail:
        for course in courses:
            console.print(f"\n[bold]{course.code}[/] {course.title} [dim]· {course.faculty}[/]")
            table = Table(header_style="bold", box=None, padding=(0, 2))
            table.add_column("assessment", overflow="fold")
            table.add_column("max", justify="right")
            table.add_column("weight %", justify="right")
            table.add_column("scored", justify="right")
            table.add_column("weighted", justify="right")
            table.add_column("status", style="dim")
            for mark in course.marks:
                table.add_row(
                    mark.title,
                    f"{mark.max_mark:g}" if mark.max_mark is not None else "—",
                    f"{mark.weightage_percent:g}" if mark.weightage_percent is not None else "—",
                    f"{mark.scored:g}" if mark.scored is not None else "—",
                    f"{mark.weightage_mark:g}" if mark.weightage_mark is not None else "—",
                    mark.status,
                )
            console.print(table)
            console.print(
                f"  [bold]{course.total_weightage_mark:g}[/] / {course.total_weightage_percent:g} weighted"
            )
        return 0

    table = Table(title=f"Marks · {chosen.label}", header_style="bold")
    table.add_column("code")
    table.add_column("course", overflow="fold")
    table.add_column("assessments", justify="right")
    table.add_column("weighted", justify="right")
    table.add_column("faculty", style="dim", overflow="fold")
    for course in courses:
        table.add_row(
            course.code,
            course.title,
            str(len(course.marks)),
            f"{course.total_weightage_mark:g}/{course.total_weightage_percent:g}",
            course.faculty,
        )
    console.print(table)
    console.print("  [dim]`vtop marks --detail` shows every assessment[/]")
    return 0


def cmd_grades(args: argparse.Namespace) -> int:
    try:
        history = parse_grade_history(_fetch_body(args, ep.GRADE_HISTORY))
    except VtopError as error:
        return _die(error)

    if args.json:
        json.dump(history.to_dict(), sys.stdout, indent=2)
        print()
        return 0

    name = history.student.get("Name", "")
    programme = history.student.get("Programme and Branch", "")
    console.print(
        f"[bold]{name}[/] [dim]· {programme}[/]\n"
        f"  CGPA [bold]{history.cgpa if history.cgpa is not None else '—'}[/] · "
        f"credits {history.summary.get('credits_earned', history.credits_earned):g}"
        f"/{history.summary.get('credits_registered', 0):g} registered"
    )
    for month, courses in history.by_exam_month().items():
        table = Table(title=f"{month}", header_style="bold")
        table.add_column("code")
        table.add_column("course", overflow="fold")
        table.add_column("type", style="dim")
        table.add_column("cr", justify="right")
        table.add_column("grade", justify="center")
        for course in courses:
            grade_style = {"S": "bold green", "A": "green", "B": "cyan", "C": "yellow", "D": "yellow", "E": "red", "F": "bold red"}.get(course.grade, "dim")
            table.add_row(
                course.code,
                course.title,
                course.course_type,
                f"{course.credits:g}" if course.credits else "—",
                f"[{grade_style}]{course.grade or '—'}[/]",
            )
        console.print(table)
    return 0


def cmd_profile(args: argparse.Namespace) -> int:
    try:
        details = parse_key_values(_fetch_body(args, ep.PROFILE))
    except VtopError as error:
        return _die(error)
    if args.json:
        json.dump(details, sys.stdout, indent=2)
        print()
        return 0
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="dim", overflow="fold")
    table.add_column(overflow="fold")
    for key, value in details.items():
        table.add_row(key, value)
    console.print(table)
    return 0


def cmd_fees(args: argparse.Namespace) -> int:
    try:
        receipts = parse_receipts(_fetch_body(args, ep.FEES_RECEIPTS))
    except VtopError as error:
        return _die(error)
    if args.json:
        json.dump(receipts, sys.stdout, indent=2)
        print()
        return 0

    console.print(f"[bold]Paid to date[/] ₹{receipts['total_paid']:,.2f} across {len(receipts['receipts'])} receipts")
    table = Table(header_style="bold")
    table.add_column("date")
    table.add_column("invoice")
    table.add_column("receipt")
    table.add_column("amount", justify="right")
    for row in sorted(receipts["receipts"], key=lambda item: item.get("date") or ""):
        amount = row.get("amount")
        table.add_row(
            row.get("date", ""),
            row.get("invoice", ""),
            row.get("receipt", ""),
            f"₹{amount:,.2f}" if amount is not None else "—",
        )
    console.print(table)
    if receipts["breakdown"]:
        console.print("  [dim]payment breakdown[/]")
        for row in receipts["breakdown"]:
            console.print(
                f"    {row.get('invoice','')} → {row.get('beneficiary','')} "
                f"₹{row.get('total') or 0:,.2f} (charges ₹{row.get('charges') or 0:,.2f})"
            )
    return 0


def cmd_exams(args: argparse.Namespace) -> int:
    try:
        chosen, _ = _choose_semester(args, ep.EXAM_SCHEDULE)
        if chosen is None:
            error_console.print("[red]VTOP listed no semesters to choose from.[/]")
            return 1
        body = _fetch_body(args, ep.EXAM_SCHEDULE, semesterSubId=chosen.id)
        entries = parse_exam_schedule(body)
    except VtopError as error:
        return _die(error)
    except LookupError as error:
        error_console.print(f"[red]{error}[/]")
        return 2

    if args.json:
        json.dump([entry.to_dict() for entry in entries], sys.stdout, indent=2)
        print()
        return 0

    if not entries:
        console.print(
            f"[dim]No exam schedule published for {chosen.label} yet.[/]\n"
            "  [dim]VTOP answers with the search form until the schedule is released.\n"
            "  Try a past semester: `vtop exams --semester VL20262701`[/]"
        )
        return 0

    table = Table(title=f"Exam schedule · {chosen.label}", header_style="bold")
    table.add_column("exam", style="bold")
    table.add_column("date", no_wrap=True)
    table.add_column("session", style="dim")
    table.add_column("code")
    table.add_column("course", overflow="fold")
    table.add_column("venue · seat")
    for entry in entries:
        seat = " · ".join(part for part in (entry.venue, entry.seat_location, entry.seat) if part)
        table.add_row(entry.exam_type, entry.date, entry.session, entry.code, entry.title, seat or "—")
    console.print(table)
    console.print(f"  [dim]{len(entries)} exam(s) across {len({e.exam_type for e in entries})} type(s)[/]")
    return 0


def cmd_assignments(args: argparse.Namespace) -> int:
    try:
        rows = parse_assignments(_fetch_body(args, ep.ASSIGNMENTS))
    except VtopError as error:
        return _die(error)

    if args.json:
        json.dump([row.to_dict() for row in rows], sys.stdout, indent=2)
        print()
        return 0
    if not rows:
        console.print("[green]✓[/] Nothing due right now.")
        return 0

    table = Table(title="Upcoming digital assignments", header_style="bold")
    table.add_column("course", overflow="fold")
    table.add_column("title", overflow="fold")
    table.add_column("last date")
    for row in rows:
        table.add_row(row.course, row.title, row.last_date or "—")
    console.print(table)
    return 0


def cmd_events(args: argparse.Namespace) -> int:
    try:
        rows = parse_events(_fetch_body(args, ep.EVENTS))
    except VtopError as error:
        return _die(error)

    if args.json:
        json.dump([row.to_dict() for row in rows], sys.stdout, indent=2)
        print()
        return 0
    if not rows:
        console.print("[dim]No scheduled events.[/]")
        return 0

    table = Table(title="Scheduled events", header_style="bold")
    table.add_column("when")
    table.add_column("title", overflow="fold")
    table.add_column("category", style="dim")
    table.add_column("organizer", style="dim", overflow="fold")
    for row in rows:
        table.add_row(row.when, row.title, row.category or "—", row.organizer or "—")
    console.print(table)
    return 0


def cmd_feedback(args: argparse.Namespace) -> int:
    try:
        rows = parse_feedbacks(_fetch_body(args, ep.FEEDBACKS))
    except VtopError as error:
        return _die(error)

    if args.json:
        json.dump([row.to_dict() for row in rows], sys.stdout, indent=2)
        print()
        return 0
    if not rows:
        console.print("[dim]No feedback entries.[/]")
        return 0

    table = Table(title="Feedback", header_style="bold")
    table.add_column("feedback", overflow="fold")
    table.add_column("category", style="dim")
    table.add_column("status")
    for row in rows:
        style = "yellow" if row.pending else "green"
        table.add_row(row.title, row.category or "—", f"[{style}]{row.status or '—'}[/]")
    console.print(table)
    pending = sum(1 for row in rows if row.pending)
    if pending:
        console.print(f"  [yellow]{pending}[/] still to complete")
    return 0


def cmd_proctor(args: argparse.Namespace) -> int:
    try:
        body = _fetch_body(args, ep.PROCTOR_MESSAGE)
    except VtopError as error:
        return _die(error)

    message = flatten(document(body)) if body.strip() else ""
    if not message:
        console.print("[dim]No proctor message right now.[/]")
        return 0
    console.print(message)
    return 0


# --------------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vtop",
        description="Read-only bridge to VIT VTOP (vtop.vit.ac.in).",
    )
    parser.add_argument("--session", help="path to the session file (default: XDG state dir)")
    parser.add_argument("-v", "--verbose", action="store_true", help="log HTTP traffic")
    parser.add_argument("--version", action="version", version="vtop-mcp 0.1.0")

    sub = parser.add_subparsers(dest="command", required=True)

    login = sub.add_parser("login", help="capture a browser session")
    login.add_argument("--cookie", help="Cookie header value, a bare JSESSIONID, or '-' for stdin")
    login.add_argument("--url", help="the authenticated URL you landed on (fallback token source)")
    login.set_defaults(func=cmd_login)

    status = sub.add_parser("status", help="check whether the saved session still works")
    status.set_defaults(func=cmd_status)

    logout = sub.add_parser("logout", help="delete the saved session")
    logout.set_defaults(func=cmd_logout)

    doctor = sub.add_parser("doctor", help="check portal reachability and login challenge type")
    doctor.add_argument("--base-url", default="https://vtop.vit.ac.in")
    doctor.set_defaults(func=cmd_doctor)

    sub.add_parser("endpoints", help="list known endpoints").set_defaults(func=cmd_endpoints)

    capture = sub.add_parser("capture", help="save raw responses for parser work")
    capture.add_argument("--endpoint", help="one endpoint name instead of all dashboard endpoints")
    capture.add_argument("--out", help="output directory")
    capture.set_defaults(func=cmd_capture)

    fetch = sub.add_parser("fetch", help="print one endpoint's raw body")
    fetch.add_argument("endpoint")
    fetch.add_argument("--out", help="write to a file instead of stdout")
    fetch.set_defaults(func=cmd_fetch)

    cgpa = sub.add_parser("cgpa", help="current CGPA and credits")
    cgpa.add_argument("--json", action="store_true")
    cgpa.set_defaults(func=cmd_cgpa)

    courses = sub.add_parser("courses", help="current-semester courses with attendance")
    courses.add_argument("--json", action="store_true")
    courses.add_argument("--attendance", action="store_true", help="also flag courses under 75%%")
    courses.set_defaults(func=cmd_courses)

    semesters = sub.add_parser("semesters", help="semester ids, newest first")
    semesters.add_argument("--json", action="store_true")
    semesters.set_defaults(func=cmd_semesters)

    timetable = sub.add_parser("timetable", help="registered courses with slots and venues")
    timetable.add_argument("--semester", help="semester id or label (default: newest)")
    timetable.add_argument("--json", action="store_true")
    timetable.set_defaults(func=cmd_timetable)

    attendance = sub.add_parser("attendance", help="attended/total per course, with debar status")
    attendance.add_argument("--semester", help="semester id or label (default: newest)")
    attendance.add_argument("--json", action="store_true")
    attendance.set_defaults(func=cmd_attendance)

    exams = sub.add_parser("exams", help="exam schedule for a semester")
    exams.add_argument("--semester", help="semester id or label (default: newest)")
    exams.add_argument("--json", action="store_true")
    exams.set_defaults(func=cmd_exams)

    screens = sub.add_parser("screens", help="every VTOP menu screen and its route")
    screens.add_argument("--group", help="filter by menu group")
    screens.add_argument("--json", action="store_true")
    screens.set_defaults(func=cmd_screens)

    screen = sub.add_parser("screen", help="read any menu screen generically")
    screen.add_argument("target", help="route or menu label, e.g. 'Class Messages'")
    screen.add_argument("--limit", type=int, default=40, help="max rows per table")
    screen.add_argument("--json", action="store_true")
    screen.set_defaults(func=cmd_screen)

    library = sub.add_parser("library", help="library dues")
    library.add_argument("--json", action="store_true")
    library.set_defaults(func=cmd_library)

    transfers = sub.add_parser("transfers", help="online transfer configuration and transactions")
    transfers.add_argument("--json", action="store_true")
    transfers.set_defaults(func=cmd_transfers)

    marks = sub.add_parser("marks", help="per-assessment marks for a semester")
    marks.add_argument("--semester", help="semester id or label (default: newest)")
    marks.add_argument("--course", help="only this course code")
    marks.add_argument("--detail", action="store_true", help="show every assessment")
    marks.add_argument("--json", action="store_true")
    marks.set_defaults(func=cmd_marks)

    grades = sub.add_parser("grades", help="grade history by exam month, with CGPA")
    grades.add_argument("--json", action="store_true")
    grades.set_defaults(func=cmd_grades)

    profile = sub.add_parser("profile", help="profile details as label/value rows")
    profile.add_argument("--json", action="store_true")
    profile.set_defaults(func=cmd_profile)

    fees = sub.add_parser("fees", help="fee receipts and total paid")
    fees.add_argument("--json", action="store_true")
    fees.set_defaults(func=cmd_fees)

    week = sub.add_parser("week", help="every class in the week, with times")
    week.add_argument("--semester", help="semester id or label (default: newest)")
    week.add_argument("--json", action="store_true")
    week.set_defaults(func=cmd_week)

    today = sub.add_parser("today", help="today's classes")
    today.add_argument("--day", help="override the weekday (MON…SAT)")
    today.add_argument("--semester", help="semester id or label (default: newest)")
    today.add_argument("--json", action="store_true")
    today.set_defaults(func=cmd_today)

    assignments = sub.add_parser("assignments", help="upcoming digital assignments")
    assignments.add_argument("--json", action="store_true")
    assignments.set_defaults(func=cmd_assignments)

    events = sub.add_parser("events", help="scheduled events")
    events.add_argument("--json", action="store_true")
    events.set_defaults(func=cmd_events)

    feedback = sub.add_parser("feedback", help="recent feedback forms and their status")
    feedback.add_argument("--json", action="store_true")
    feedback.set_defaults(func=cmd_feedback)

    proctor = sub.add_parser("proctor", help="dashboard proctor message")
    proctor.set_defaults(func=cmd_proctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _setup_logging(args.verbose)
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        error_console.print("\n[dim]interrupted[/]")
        return 130
    except VtopError as error:
        return _die(error)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
