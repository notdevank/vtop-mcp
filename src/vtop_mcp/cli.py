"""The `vtop` command line.

Shape of the tool: one interactive command (`login`) that captures a browser
session, one diagnostic (`doctor`), one dump (`capture`), and then thin verbs
over parsers. Everything prints human output and exits non-zero with an
actionable hint on failure.
"""

from __future__ import annotations

import argparse
import getpass
import os
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

from .console import Console, Table, escape

from . import actions, browser_login
from . import http_server
from .keepalive import DEFAULT_INTERVAL, KeepAlive
from . import writes
from . import endpoints as ep
from . import menu
from . import __version__
from .client import VtopClient
from .endpoints import DASHBOARD_ENDPOINTS
from .errors import ConfigError, VtopError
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
    return VtopClient(session=session, base_url=session.base_url)


def _die(error: VtopError) -> int:
    error_console.print(f"[bold red]✗[/] {escape(str(error))}")
    if error.hint:
        error_console.print(f"  [dim]{escape(error.hint)}[/]")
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
    if args.browser:
        return _login_with_browser(args)

    raw_cookie = args.cookie
    if raw_cookie == "-":
        raw_cookie = sys.stdin.read().strip()
    if not raw_cookie:
        console.print(
            "\n[bold]Log in once in your browser, then hand the session to this tool.[/]\n"
            "  [dim]Easier: `vtop login --browser` opens a browser and does this for you.[/]\n"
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

    base_url = args.base_url or os.environ.get("VTOP_BASE_URL") or "https://vtop.vit.ac.in"
    return _save_session(args, cookies, args.url, base_url)


def _login_with_browser(args: argparse.Namespace) -> int:
    base_url = args.base_url or os.environ.get("VTOP_BASE_URL") or "https://vtop.vit.ac.in"
    if not browser_login.available():
        return _die(
            ConfigError(
                "Browser login needs Playwright, which is not installed.",
                hint=f"Install it with: {browser_login.INSTALL_COMMAND} "
                "— or run `vtop login` and paste a JSESSIONID.",
            )
        )
    try:
        cookies, landing = browser_login.harvest(
            base_url,
            timeout=args.timeout,
            headless=args.headless,
            notify=lambda message: console.print(f"[dim]{message}[/]"),
        )
    except VtopError as error:
        return _die(error)

    console.print("[green]✓[/] Login detected — verifying the session…")
    return _save_session(args, cookies, landing, base_url)


def _save_session(args: argparse.Namespace, cookies, landing, base_url: str) -> int:
    session_path = Path(args.session).expanduser() if args.session else None
    client = VtopClient(base_url=base_url)
    try:
        session = client.authenticate(cookies, landing_url=landing)
    except VtopError as error:
        return _die(error)
    finally:
        client.close()

    session.base_url = base_url
    saved = session.save(session_path)
    console.print(
        f"[bold green]✓[/] Session captured and saved to [cyan]{saved}[/]\n"
        f"  authorizedID [dim]{mask(session.authorized_id)}[/] · "
        f"csrf [dim]{mask(session.csrf)}[/]\n"
        f"  [dim]VTOP sessions are short-lived; when `vtop status` says expired, "
        f"run `vtop login --browser` again.[/]"
    )
    return 0


def _mcp_command() -> tuple[str, list[str]]:
    """The command that starts this installation's MCP server.

    A packaged install runs ``-m vtop_mcp.mcp_server``. A checkout (zero-install)
    has to go through ``vtop.py``, because ``src/`` is not on the path — printing
    the module form there would produce a config that cannot start.
    """
    # Decided by how this command was started, not by where the code lives:
    # an editable install also resolves to the checkout, but its console script
    # puts src/ on the path, so the module form is correct there.
    started_from_launcher = Path(sys.argv[0]).name == "vtop.py"
    launcher = Path(sys.argv[0]).resolve() if started_from_launcher else None
    if launcher is not None and launcher.exists():
        return sys.executable, [str(launcher), "mcp"]
    return sys.executable, ["-m", "vtop_mcp.mcp_server"]


def cmd_mcp_config(args: argparse.Namespace) -> int:
    """Print the exact MCP client config for this installation."""
    command, arguments = _mcp_command()
    if args.client == "dsh":
        error_console.print(
            "[dim]Save as dsh/dsh-vtop-mcp/cordis.patch.yml, then install the bundle:[/]"
        )
        print(
            "- insert:\n"
            "    - id: mcp-vtop\n"
            "      name: '@deepseek-ai/dsh-mcp-client'\n"
            "      config:\n"
            "        serverName: vtop\n"
            "        transport: stdio\n"
            f"        command: {command}\n"
            f"        args: {json.dumps(arguments)}\n"
            "        toolCallTimeoutMs: 60000"
        )
        return 0

    config = {
        "mcpServers": {
            "vtop": {
                "command": command,
                "args": arguments,
            }
        }
    }
    # stdout stays pure JSON so it can be piped straight into a config file.
    print(json.dumps(config, indent=2))
    if args.client == "claude":
        error_console.print(
            "[dim]Paste into claude_desktop_config.json "
            "(macOS: ~/Library/Application Support/Claude/, Windows: %APPDATA%\\Claude\\)[/]"
        )
    elif args.client == "cursor":
        error_console.print("[dim]Paste into .cursor/mcp.json (project) or ~/.cursor/mcp.json[/]")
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

    if writes.enabled():
        console.print(f"  [green]✓[/] writes enabled [dim](disable with --no-writes or {writes.DISALLOW_ENV}=1)[/]")
    else:
        console.print(f"  [yellow]·[/] read-only ({writes.DISALLOW_ENV} is set)")

    if browser_login.available():
        console.print("  [green]✓[/] browser login available")
    else:
        console.print("  [yellow]·[/] browser login unavailable (Playwright not installed)")
        console.print(
            f"    [dim]{escape(browser_login.INSTALL_COMMAND)}[/]\n"
            "    [dim]or use `vtop login` to paste a JSESSIONID instead[/]"
        )
    console.print(f"    [dim]session file: {Path(args.session).expanduser() if args.session else default_session_path()}[/]")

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
        "\n[dim]A scripted login is impossible by design when the challenge is reCAPTCHA.\n"
        "`vtop login --browser` opens a browser, you log in, and the session is saved.[/]"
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


def cmd_keep_alive(args: argparse.Namespace) -> int:
    try:
        client = _load_client(args)
    except VtopError as error:
        return _die(error)

    interval = max(0.5, args.minutes) * 60
    if interval < 30:
        error_console.print("[yellow]![/] clamping to 30s so the portal is not hammered")
        interval = 30.0

    keeper = KeepAlive(
        client,
        interval=interval,
        on_event=lambda message: console.print(f"  [dim]{message}[/]"),
    )
    console.print(
        f"[dim]holding the session open every {interval / 60:g} min"
        f"{'' if not args.count else f', {args.count} ping(s)'} — Ctrl-C to stop[/]"
    )
    try:
        report = keeper.run(count=max(0, args.count), duration=max(0.0, args.duration))
    except KeyboardInterrupt:
        report = keeper.report
    finally:
        client.close()

    if report.expired:
        error_console.print(f"[bold red]✗[/] {report.line()}")
        error_console.print("  [dim]Run `vtop login --browser` to reconnect.[/]")
        return 1
    console.print(f"[green]✓[/] {report.line()}")
    return 0


def _print_preview(result: dict) -> None:
    console.print("[bold]This would submit:[/]")
    console.print(f"  {escape(result['summary'])}")
    for key, value in result["fields"].items():
        console.print(f"  [dim]{key}[/] {escape(str(value))}")
    for warning in result["warnings"]:
        console.print(f"  [yellow]![/] {escape(warning)}")
    console.print("\n  [dim]Nothing has been sent. Re-run with --confirm to send it.[/]")


def cmd_leave(args: argparse.Namespace) -> int:
    client = None
    try:
        client = _load_client(args)
        result = actions.apply_leave(
            client,
            leave_type=args.type,
            from_date=args.from_date,
            to_date=args.to_date,
            from_time=args.from_time,
            to_time=args.to_time,
            place=args.place,
            reason=args.reason,
            confirm=args.confirm,
        )
    except VtopError as error:
        return _die(error)
    finally:
        if client is not None:
            client.close()

    if not result.get("sent"):
        _print_preview(result)
        return 0
    mark = "[bold green]✓[/]" if result["likely_success"] else "[bold yellow]?[/]"
    console.print(f"{mark} leave request submitted (HTTP {result['status']})")
    if result["response_excerpt"]:
        console.print(f"  [dim]{escape(result['response_excerpt'][:200])}[/]")
    console.print(f"  [dim]logged to {writes.audit_path()}[/]")
    return 0 if result["likely_success"] else 1


def cmd_complaint(args: argparse.Namespace) -> int:
    """File a mess complaint. Prints the preview unless --confirm is passed."""
    base_url = None
    try:
        client = _load_client(args)
        base_url = client.base_url
        result = actions.submit_mess_complaint(
            client, args.text, args.file, confirm=args.confirm
        )
    except VtopError as error:
        return _die(error)
    finally:
        try:
            client.close()
        except Exception:  # pragma: no cover
            pass

    if not result.get("sent"):
        console.print("[bold]This would submit:[/]")
        console.print(f"  {escape(result['summary'])}")
        for key, value in result["fields"].items():
            console.print(f"  [dim]{key}[/] {escape(str(value))}")
        for warning in result["warnings"]:
            console.print(f"  [yellow]![/] {escape(warning)}")
        console.print("\n  [dim]Nothing has been sent. Re-run with --confirm to file it.[/]")
        return 0

    mark = "[bold green]✓[/]" if result["likely_success"] else "[bold yellow]?[/]"
    console.print(f"{mark} submitted (HTTP {result['status']})")
    if result["response_excerpt"]:
        console.print(f"  [dim]{escape(result['response_excerpt'][:200])}[/]")
    console.print(f"  [dim]logged to {writes.audit_path()}[/]")
    return 0 if result["likely_success"] else 1


def cmd_serve(args: argparse.Namespace) -> int:
    """Serve MCP over HTTP so Claude/ChatGPT web can connect to it."""
    from .mcp_server import INSTRUCTIONS, server as registrar

    token = args.token or http_server.load_or_create_token()
    if args.print_token:
        console.print(token)
        return 0

    remote = http_server.McpHttpServer(
        tools=registrar.tools,
        token=token,
        host=args.host,
        port=args.port,
        allow_writes=args.allow_writes,
        name="vtop",
        version=__version__,
        instructions=INSTRUCTIONS,
        path=args.path,
    )
    local_url = f"http://{args.host}:{args.port}{args.path}"
    console.print(f"[bold]Serving MCP[/] at {local_url}")
    console.print(f"  tools: {len(remote.served_tools)}" + ("" if args.allow_writes else "  [dim](read-only)[/]"))
    console.print(f"  token: [dim]{token[:8]}…[/] (full token: `vtop serve --print-token`)")
    console.print(
        "\n[dim]Browser chats need a public HTTPS URL on port 443 — expose this with:\n"
        f"  cloudflared tunnel --url http://127.0.0.1:{args.port}\n"
        "then paste https://<that-host>/mcp into the client's custom-connector box.[/]"
    )
    try:
        remote.serve_forever()
    except KeyboardInterrupt:
        console.print("\n[dim]stopped[/]")
    finally:
        remote.shutdown()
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
            table.add_row(escape(key), escape(value))
        console.print(table)

    for index, view in enumerate(screen.tables):
        if not view.rows and not any(view.headers):
            continue
        table = Table(header_style="bold", title=f"table {index + 1}" if len(screen.tables) > 1 else None)
        headers = [h for h in view.headers] or [f"c{i + 1}" for i in range(len(view.rows[0]) if view.rows else 0)]
        for header in headers:
            table.add_column(header[:40], overflow="fold")
        for row in view.rows[: args.limit]:
            padded = [escape(cell) for cell in row] + [""] * (len(headers) - len(row))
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
    parser.add_argument("--version", action="version", version=f"vtop-mcp {__version__}")
    parser.add_argument(
        "--no-writes",
        action="store_true",
        help="make this invocation read-only (same as VTOP_DISABLE_WRITES=1)",
    )
    parser.add_argument(
        "--allow-writes",
        action="store_true",
        help="deprecated: writes are on by default; kept for existing scripts",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    login = sub.add_parser("login", help="connect this tool to your VTOP account")
    login.add_argument("--browser", action="store_true",
                       help="open a browser, log in there, and capture the session automatically")
    login.add_argument("--headless", action="store_true", help="run the login browser headless")
    login.add_argument("--timeout", type=float, default=300.0, help="seconds to wait for the login")
    login.add_argument("--cookie", help="Cookie header value, a bare JSESSIONID, or '-' for stdin")
    login.add_argument("--url", help="the authenticated URL you landed on (fallback token source)")
    login.add_argument("--base-url", help="campus origin (default https://vtop.vit.ac.in)")
    login.set_defaults(func=cmd_login)

    mcp = sub.add_parser("mcp-config", help="print MCP client config for this installation")
    mcp.add_argument("--client", choices=("claude", "cursor", "dsh", "generic"), default="generic")
    mcp.set_defaults(func=cmd_mcp_config)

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

    serve = sub.add_parser("serve", help="serve MCP over HTTP for browser chats")
    serve.add_argument("--host", default="127.0.0.1", help="bind address (default 127.0.0.1)")
    serve.add_argument("--port", type=int, default=http_server.DEFAULT_PORT)
    serve.add_argument("--path", default="/mcp", help="endpoint path (default /mcp)")
    serve.add_argument("--token", help="bearer token (default: generated and stored once)")
    serve.add_argument("--print-token", action="store_true", help="print the stored token and exit")
    serve.add_argument("--allow-writes", action="store_true", help="expose the write tools too")
    serve.set_defaults(func=cmd_serve)

    keep_alive = sub.add_parser(
        "keep-alive", help="hold the session open with a periodic request"
    )
    keep_alive.add_argument("--minutes", type=float, default=DEFAULT_INTERVAL / 60,
                            help="interval between pings (default 10)")
    keep_alive.add_argument("--count", type=int, default=0, help="stop after N pings (0 = until Ctrl-C)")
    keep_alive.add_argument("--duration", type=float, default=0.0, help="stop after N seconds")
    keep_alive.set_defaults(func=cmd_keep_alive)

    leave = sub.add_parser("leave", help="apply for hostel leave (previews unless --confirm)")
    leave.add_argument("--type", required=True, help="leave code: " + ", ".join(sorted(actions.LEAVE_TYPES)))
    leave.add_argument("--from", dest="from_date", required=True, help="start date, YYYY-MM-DD")
    leave.add_argument("--to", dest="to_date", required=True, help="end date, YYYY-MM-DD")
    leave.add_argument("--from-time", default="08:00", help="start time, HH:MM (default 08:00)")
    leave.add_argument("--to-time", default="18:00", help="end time, HH:MM (default 18:00)")
    leave.add_argument("--place", required=True, help="visiting place")
    leave.add_argument("--reason", required=True, help="reason for leave")
    leave.add_argument("--confirm", action="store_true", help="actually submit")
    leave.set_defaults(func=cmd_leave)

    complaint = sub.add_parser(
        "complaint",
        help="file a hostel mess complaint (previews unless --confirm)",
    )
    complaint.add_argument("--text", required=True, help="complaint text (max 200 characters)")
    complaint.add_argument("--file", required=True, help="JPG, PNG or PDF to attach (max 5 MB)")
    complaint.add_argument("--confirm", action="store_true", help="actually submit")
    complaint.set_defaults(func=cmd_complaint)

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
    if getattr(args, "allow_writes", False):
        os.environ[writes.ALLOW_ENV] = "1"
    if getattr(args, "no_writes", False):
        os.environ[writes.DISALLOW_ENV] = "1"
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
