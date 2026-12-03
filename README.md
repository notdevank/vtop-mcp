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
| `vtop courses [--json] [--attendance]` | Courses + attendance table |
| `vtop attendance [--json]` | Attendance, flagged under 75 % |
| `vtop cgpa [--json]` | CGPA, earned credits, credits required |
| `vtop assignments [--json]` | Upcoming digital assignments |
| `vtop events [--json]` | Scheduled events with dates and organizers |
| `vtop feedback [--json]` | Recent feedback forms, pending ones flagged |
| `vtop proctor` | Proctor message, if there is one |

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
fetch, cgpa, courses, attendance, assignments, events, feedback, proctor.

Not yet: timetable, marks/CAT, grade history, exam schedule, semester
selection — these need a `semesterSubId` and the corresponding page endpoints.
`vtop capture` is the way those get added: dump first, parse second.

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
