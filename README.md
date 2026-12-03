# vtop-mcp

A small, read-only bridge to **VIT VTOP** (`https://vtop.vit.ac.in`).

It does not log in for you. It takes a session you already established in a
browser and reuses it, then answers questions like *"what's my attendance in
DBMS?"* over plain HTTP.

```
vtop login      capture the browser session (one paste)
vtop status     is that session still alive?
vtop courses    current-semester courses + attendance
vtop cgpa       CGPA and credits
vtop today      today's classes, with times and rooms
vtop exams      exam dates, sessions, venues and seat numbers
vtop marks      every assessment: max, weightage, scored, weighted
vtop grades     grade history by exam month, with CGPA
vtop profile    your details as label/value rows
vtop fees       receipts and total paid
vtop library    library dues
vtop screens    every menu screen VTOP publishes, with its route
vtop screen X   read any screen generically (tables + details)
vtop week       the whole weekly timetable
vtop events     scheduled events, with dates and organizers
vtop capture    dump raw HTML so parsers can be written/revised
```

## Why it works this way

VTOP's credential form is protected by a **risk-selected CAPTCHA**. `vtop doctor`
prints which one your IP is currently being served:

```
$ vtop doctor
vtop-mcp doctor  base https://vtop.vit.ac.in

  ✓ portal: Google reCAPTCHA v3 — browser login required
    reCAPTCHA sitekey 6LfzijMUAAAAACRHPUtzyKDeqEtqSmWOuJS3duAj
```

The page ships `var captchaType=2` and posts a `gResponse` field containing a
token minted by `grecaptcha.execute()`. That token cannot be produced by an HTTP
client — it comes from Google's JS, scored against the browser, the IP, and the
session. Some sessions get `captchaType=1` (a plain image CAPTCHA) instead.

So there are exactly two honest designs, and this is the first one:

1. **Harvest a real session** (what this tool does). You log in normally in a
   browser; the tool reuses the cookies. No credentials, no CAPTCHA code.
2. Automate a real browser with Playwright and let reCAPTCHA execute naturally.
   Workable, but it degrades exactly when unattended use is the point.

Everything else — OCR, solver services, replaying a token — is either broken or
a fast route to a flagged account. Not interested.

## Install

```bash
cd ~/Projects/vtop-mcp
uv venv
uv pip install -e ".[dev]"
```

## Capture a session

1. Open <https://vtop.vit.ac.in/vtop/login> and log in normally.
2. DevTools → **Application** → **Cookies** → `https://vtop.vit.ac.in`.
3. Copy the value of **`JSESSIONID`**
   (or copy the whole `Cookie:` request header from the Network tab).
4. ```bash
   vtop login
   ```
   Paste when prompted. It verifies the cookie against `/vtop/content` and saves
   what it needs to `~/.local/state/vtop-mcp/session.json` (`0600`).

If the paste has no `JSESSIONID`, or VTOP hands back the login page, the command
says so and exits non-zero. Nothing is saved from a failed login.

Sessions are short-lived on VTOP's side. When one dies:

```
$ vtop status
● expired  VTOP no longer accepts this session.
  Run `vtop login` to capture a fresh one.
```

## Commands

| command | what it does |
| --- | --- |
| `vtop login [--cookie X] [--url URL]` | Verify + save a browser session |
| `vtop status` | Live check against `/vtop/content` |
| `vtop logout` | Delete the saved session |
| `vtop doctor` | Portal reachability + which CAPTCHA it serves |
| `vtop endpoints` | List every route the client knows |
| `vtop capture [--endpoint NAME] [--out DIR]` | Save raw responses to `captures/<ts>/` |
| `vtop fetch NAME [--out FILE]` | Print one endpoint's raw body |
| `vtop courses [--json] [--attendance]` | Dashboard view: courses + attendance remark |
| `vtop semesters [--json]` | Semester ids and labels, newest first |
| `vtop timetable [--semester] [--json]` | Registered courses with type, credits, slot, venue, faculty |
| `vtop week [--semester] [--json]` | Weekly grid as real class times |
| `vtop today [--day MON…SAT] [--json]` | One day's classes |
| `vtop exams [--semester] [--json]` | Exam schedule: type, date, session, venue, seat |
| `vtop marks [--semester] [--course] [--detail] [--json]` | Per-assessment marks with weightage |
| `vtop grades [--json]` | Every graded course by exam month, CGPA and credits |
| `vtop profile [--json]` | Profile as label/value rows |
| `vtop fees [--json]` | Receipts, total paid, payment breakdown |
| `vtop library [--json]` | Library dues (Koha / LibSys) |
| `vtop transfers [--json]` | Online transfer bank and transactions |
| `vtop screens [--group] [--json]` | All 116 menu screens with routes |
| `vtop screen <route\|label> [--limit] [--json]` | Generic reader: details, tables, text |
| `vtop attendance [--semester] [--json]` | Attended/total per course, %, debar status |
| `vtop cgpa [--json]` | CGPA, earned credits, credits required |
| `vtop assignments [--json]` | Upcoming digital assignments |
| `vtop events [--json]` | Scheduled events with dates and organizers |
| `vtop feedback [--json]` | Recent feedback forms, pending ones flagged |
| `vtop proctor` | Proctor message, if there is one |

## MCP server

The same client is exposed over stdio for an agent:

```bash
.venv/bin/python -m vtop_mcp.mcp_server
```

Twenty-one read-only tools: `session_status`, `cgpa`, `courses`, `attendance`,
`semesters`, `timetable`, `classes_today`, `week`, `exams`, `marks`, `grades`,
`profile`, `fees`, `library_dues`, `transfers`, `list_screens`, `read_screen`,
`assignments`, `events`, `feedback`, `proctor_message`.

Expected failures (expired session, changed markup) come back as `ToolError`,
whose text the model actually reads — the SDK deliberately replaces arbitrary
exceptions with "Error executing tool <name>", which would tell an agent
nothing actionable.

## Layout

```
src/vtop_mcp/
  client.py      HTTP: manual redirects, expiry detection, dashboard POSTs
  tokens.py      find _csrf / authorizedID in HTML and URLs
  session.py     session persistence (0600, atomic, XDG state dir)
  endpoints.py   the one place that knows VTOP paths
  portal.py      unauthenticated look at the login challenge
  parsers/       pure HTML -> models, no I/O
  cli.py         the `vtop` command
  mcp_server.py  stdio MCP surface over the same client
```

Two invariants worth keeping:

- **Expiry is a redirect.** `follow_redirects=False` and a manual walk means
  "302 to `/vtop/login`" becomes a precise `SessionExpired` instead of an
  HTML parse failure. Some endpoints re-render the login page with HTTP 200, so
  that is checked too.
- **Parsers never do I/O.** They take a string and either return a model or
  raise `ParseFailed` naming the capture command that will show what changed.

## Security

- Credentials are never requested, stored, or sent. Only cookies and tokens from
  an existing session.
- The session file is `0600` in a `0700` directory, written atomically; a
  loosened file is tightened on load.
- CSRF tokens, `authorizedID`, and cookie values are registered with the
  redaction filter, so log lines can be pasted into an issue safely.
- Every request is serialised with a minimum interval (`0.8 s`).

## Status

Working and verified against a live account: login, status, doctor, capture,
fetch, cgpa, courses, semesters, timetable, week, today, attendance, exams,
marks, grades, profile, fees, assignments, events, feedback, proctor — and all
of it over MCP too.

### The portal's own menu is the feature map

`/vtop/content` contains all 116 menu items with their routes in `data-url`
attributes, grouped into Academics (32), Examinations (22), Services (27),
Events (11), Hostels (10), Finance (7), SAP/IR (4), Feedback (2), Admissions (1).
That is the authoritative list of what VTOP can do; extracting it is how the
remaining features were found, and it is worth re-extracting after an upgrade:

```python
doc = lxml.html.fromstring(shell_html)
doc.xpath("//a[@data-url]/@data-url")   # every page route
```

### Where marks were

`examinations/StudentMarkView` is the page; it posts to
`examinations/doStudentMarkView` with `semesterSubId`. Every earlier guess
(doGetMarks, get/marks, CoursePageConsolidated) was a 404 or a different page.
Marks are only published for finished terms, so the current term returns the
search form — `vtop marks` says so instead of failing.

### "Nothing published" looks exactly like "wrong request"

`vtop exams` with no `--semester` prints *no schedule published* for the
current term, because VTOP answers the search with the form and no table until
the schedule is released. The same response is what a malformed request
returns, so the parser treats a table-less answer as an empty schedule and the
CLI prints the past-semester hint. That distinction cost a round of probing:
the protocol was right all along, the term simply had no exams yet.

### Coverage of all 116 screens

[docs/coverage.md](docs/coverage.md) lists every menu route with its status:

| status | screens |
| --- | ---: |
| typed (own parser + command) | 10 |
| generic (tables via `vtop screen`) | 18 |
| form (data appears after a choice) | 19 |
| action + form (readable, never automated) | 13 |
| static / informational | 51 |
| not applicable to this account | 5 |

The generic reader is what makes "every screen" true without 116 bespoke
parsers: `vtop screen <route>` returns label/value details, every table as
rows, and a text excerpt.

**Sensitive columns are redacted in that reader.** The Credentials screen hands
back the student's real default passwords for Gmail and Teams; any column whose
header mentions credential, password, secret, token or OTP is masked
(`«redacted»`) before it reaches a terminal or a model.

### Deliberately out of scope

Roughly 60 of the 116 menu items are **actions**, not views: course
registration, leave requests, payments, room booking, arrear registration,
password changes, transcript requests. This project stays read-only — an
agent-side bridge that can mutate an academic record is a footgun, and these
flows all have confirmation steps that a scripted POST would skip.

### Academic pages hide their data behind a `process*` route

Semester selection is not an API call. Each academic page renders a form, and
changing the select POSTs to a sibling route that returns the fragment:

| page | data route |
| --- | --- |
| `/vtop/academics/common/StudentTimeTable` | `/vtop/processViewTimeTable` |
| `/vtop/academics/common/StudentAttendance` | `/vtop/processViewStudentAttendance` |
| `/vtop/academics/common/StudentExamSchedule` | `/vtop/examinations/doSearchExamScheduleForStudent` |

The page is also where the **semester ids** come from (`VL20262705` =
Winter Semester 2026-27), because the dashboard never exhales them. `vtop
semesters` is just that page's `<select>`.

The timetable's weekly grid is parsed into real clock times, including the
separate 50-minute lab clock — that is what makes `vtop today` possible without
guessing a slot table.

### The parsers are pinned to real markup

`tests/fixtures/real_*.html` are verbatim responses from the portal
(captured 2026-12-03), and the parser tests assert against them — including the
quirks that break naive scraping:

- data tables start with a `#` column rendered as `<th scope="row">`, so a row
  mixes `th` and `td` and positional indexing shifts every value by one;
  columns are resolved **by header name** instead;
- adjacent spans are concatenated with no whitespace (`BMEE210L- Mech…`,
  `Non-graded Core Requirement` + `9.0`), so numbers are split off by regex;
- "nothing due" is a header row with an **empty tbody**, not an empty response;
- semester labels include `WINSEM`, not just `FALL`/`WINTER`/`SUMMER`.

When VTOP changes, re-run `vtop capture`, update the fixture, and the failing
test names the parser that needs work.

Unofficial. Not affiliated with VIT.
