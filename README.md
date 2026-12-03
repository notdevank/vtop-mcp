# vtop-mcp

**Your VIT VTOP account, as an MCP server and a CLI.**

Ask an agent — or your terminal — the questions you actually have: *what's my
attendance in DBMS? when is my CAT-2? how many marks did I lose in Assessment 2?
am I debarred?* Then, when you mean it, file a leave request or a mess complaint
without opening the portal.

```
$ vtop today
             THU · Winter Semester 2026-27
┏━━━━━┳━━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━━━━━━┳━━━━━━━━┓
┃ day ┃ time        ┃ kind   ┃ course         ┃ venue  ┃
┡━━━━━╇━━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━━━━━━╇━━━━━━━━┩
│ THU │ 08:00–08:50 │ THEORY │ BMEE409E (ETH) │ GDN120 │
│ THU │ 10:00–10:50 │ THEORY │ BMEE212L (TH)  │ MB214  │
│ THU │ 11:00–11:50 │ THEORY │ BMEE306L (TH)  │ MB218  │
└─────┴─────────────┴────────┴────────────────┴────────┘
```

[![version](https://img.shields.io/badge/version-2.2.0-blue)](https://github.com/notdevank/vtop-mcp/releases)
[![dependencies](https://img.shields.io/badge/runtime%20deps-0-brightgreen)](pyproject.toml)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![python](https://img.shields.io/badge/python-3.11%2B-yellow)](pyproject.toml)
[![mcp](https://img.shields.io/badge/MCP-24%20tools-purple)](src/vtop_mcp/mcp_server.py)
[![tests](https://img.shields.io/badge/tests-169-brightgreen)](tests)

Unofficial. Not affiliated with or endorsed by VIT.

---

## Quick start

**No dependencies.** Python 3.11+ and the standard library — HTTP, HTML parsing,
table output and the MCP server itself are all in the stdlib. Nothing to install
to read data:

```bash
git clone https://github.com/notdevank/vtop-mcp
cd vtop-mcp

python vtop.py cgpa          # runs straight from the checkout
python vtop.py --help
python vtop.py mcp           # the MCP server on stdio
```

Install it as a command on your `PATH` (still no dependencies):

```bash
uv tool install "vtop-mcp @ git+https://github.com/notdevank/vtop-mcp"
# or: pipx install "vtop-mcp @ git+https://github.com/notdevank/vtop-mcp"
```

Connect your account — a browser opens, you log in, done. This is the one
optional piece: it uses Playwright to drive a real browser.

```bash
pip install playwright && playwright install chromium
vtop login --browser
vtop mcp-config --client claude    # or cursor / dsh / generic
```

No password is ever typed into this program, and the browser step is optional:
without Playwright, `vtop login` asks you to paste a `JSESSIONID` instead.

<details>
<summary>Other installs</summary>

```bash
pip install "vtop-mcp @ git+https://github.com/notdevank/vtop-mcp"
uv tool install "vtop-mcp[browser] @ git+https://github.com/notdevank/vtop-mcp"
```

The `[browser]` extra only adds Playwright. Everything else installs empty —
`pip` will report no dependencies to resolve.

</details>

---

## What you get

### 24 MCP tools

| area | tools |
| --- | --- |
| Session | `session_status`, `write_status` |
| Grades | `cgpa`, `marks`, `grades` |
| Courses | `courses`, `attendance`, `semesters`, `timetable` |
| Schedule | `classes_today`, `week`, `exams`, `assignments`, `events` |
| Money | `fees`, `library_dues`, `transfers` |
| Records | `profile`, `feedback`, `proctor_message` |
| Everything else | `list_screens`, `read_screen` |
| Writes | `apply_leave`, `submit_mess_complaint` |

`list_screens` returns the portal's own 116-item menu; `read_screen` reads any
of them generically — label/value details, tables, and a text excerpt.

### CLI

| command | what it does |
| --- | --- |
| `vtop login [--browser]` | Connect (browser-assisted, or paste a cookie) |
| `vtop serve [--port] [--allow-writes]` | Serve MCP over HTTP for browser chats |
| `vtop status` · `logout` · `doctor` | Session state, diagnosis, write mode |
| `vtop keep-alive [--minutes]` | Hold the session open |
| `vtop cgpa` · `grades` | CGPA and full grade history by exam month |
| `vtop marks [--semester] [--detail]` | Every assessment: max, weightage, scored |
| `vtop courses` · `attendance [--semester]` | Attendance %, attended/total, debar status |
| `vtop timetable` · `week` · `today [--day]` | Slots, venues, faculty, real class times |
| `vtop exams [--semester]` | Exam dates, sessions, venues, seat numbers |
| `vtop semesters` | Semester ids, newest first |
| `vtop fees` · `library` · `transfers` | Receipts, dues, transfer setup |
| `vtop profile` · `feedback` · `proctor` | Records |
| `vtop assignments` · `events` | Deadlines and what's on |
| `vtop screens` · `screen <route>` | All 116 portal screens |
| `vtop leave` · `complaint` | Hostel writes — preview by default, `--confirm` to send |

Every command takes `--json`. Add `--semester <id or label>` for a past term.

---

## Writes

Writes are on, because it's your account. They are never silent:

```bash
vtop leave --type HT1 --from 2026-12-12 --to 2026-12-14 \
    --place Jaipur --reason "Family function"
```

```
This would submit:
  Apply for Home Town leave: 2026-12-12 08:00 → 2026-12-14 18:00 (Jaipur)
  leaveCode HT1 — Home Town
  visitingPlace Jaipur
  ! This goes to your proctor for approval and is a real request.

  Nothing has been sent. Re-run with --confirm to send it.
```

Four rules, identical for every action:

1. **Preview by default.** Without `--confirm`, nothing leaves the machine.
2. **Confirm to send.** An agent has to be told to add that flag.
3. **Audited.** Each real submission appends a line to
   `~/.local/state/vtop-mcp/writes.jsonl` (0600): what, when, how it ended.
4. **Switchable off.** `--no-writes` per call, or `VTOP_DISABLE_WRITES=1` for the
   whole install. (`VTOP_ALLOW_WRITES=1` forces them back on and wins if both
   are set.)

| action | command | notes |
| --- | --- | --- |
| Hostel leave | `vtop leave --type HT1 …` | Types: `WV` winter, `HT1` home town, `EY1` emergency, `LG1` local guardian, `WP` with parent, `SV` summer, `EP` official |
| Mess complaint | `vtop complaint --text … --file …` | 200 characters, JPG/PNG/PDF up to 5 MB |

Validation happens locally, the way the portal validates: dates that end before
they start, unknown leave codes, oversized attachments and 201-character
complaints are all refused *before* anything is sent.

Deliberately not built: course registration, fee payment, password changes,
transcript requests. Those cost money, a seat, or an irreversible change, and
each has a confirmation chain a scripted POST would skip.

---

## Sessions

VTOP holds the session server-side and forgets it after a stretch of inactivity,
so this tool does two things about it:

- **The MCP server keeps it warm.** A request every 10 minutes while it runs
  (`VTOP_KEEPALIVE_SECONDS`, `0` disables). It stays armed after an expiry: run
  `vtop login --browser` and it resumes without a restart.
- **The CLI can too.** `vtop keep-alive` for a long agent session.

What it can't beat: VTOP keeps one session per account, so opening VTOP on your
phone ends this one. When that happens, every tool says so plainly.

---

## How it works

VTOP has no public API. This talks to the portal the way a browser does —
cookies, `_csrf` tokens, `authorizedID` — over plain HTTP, with no browser needed
after login.

**Zero dependencies.** `urllib` for HTTP, `http.cookiejar` for the session,
`html.parser` behind a ~200-line tree for the markup, and a ~180-line JSON-RPC
server for MCP. The trade-offs are deliberate: one less supply chain to trust,
and it runs on a machine where you cannot install anything.

Four decisions worth knowing:

**Login is not automated, on purpose.** The portal protects sign-in with a
risk-selected CAPTCHA, sometimes Google reCAPTCHA v3, whose token only exists
inside a real browser. `vtop login --browser` opens one, you solve it, and the
session is harvested. `vtop doctor` tells you which challenge your IP is being
served right now.

**Expiry is a redirect.** A bounce to `/vtop/login` becomes a precise
`SessionExpired`, not an HTML parse failure. Some endpoints re-render the login
page with HTTP 200, so that's checked too.

**Parsers are pinned to real markup.** Test fixtures are verbatim captures, so a
VTOP redesign fails a named test instead of quietly returning wrong numbers.

**There is no generic "POST anything" helper.** Each write knows its own fields,
endpoint and validation, so a caller can't point it somewhere else.

---

## Coverage

All **116** screens the portal publishes are reachable:

| status | screens | how |
| --- | ---: | --- |
| typed (own parser + command) | 10 | `vtop marks`, `timetable`, `fees`… |
| typed write | 2 | `vtop leave`, `vtop complaint` |
| generic (tables + details) | 18 | `vtop screen <route>` |
| form (needs a parameter) | 19 | readable; data appears after a choice |
| action + form | 13 | readable; writes only where a typed action exists |
| static / informational | 49 | `vtop screen` (text) |
| not applicable to this account | 5 | portal reports nothing |

Full route-by-route table: [docs/coverage.md](docs/coverage.md).

---

## Security

- **Your password is never requested, stored, or sent.** Only the session your
  browser created.
- The session file is `0600` in a `0700` directory, written atomically, in your
  OS state dir (`~/.local/state/vtop-mcp` on Linux,
  `~/Library/Application Support` on macOS, `%LOCALAPPDATA%` on Windows).
- Logs redact cookies, CSRF tokens and `authorizedID`.
- The generic screen reader masks any column labelled credential, password,
  secret, token or OTP — VTOP's Credentials screen really does return your
  default passwords in plaintext.
- Requests are paced (`0.8 s` minimum) and serialised; auth failures are never
  retried.

---

## Troubleshooting

| symptom | fix |
| --- | --- |
| `● expired` | `vtop login --browser` (or leave `vtop keep-alive` running) |
| `Browser login needs Playwright` | `pip install playwright && playwright install chromium` (then re-run `vtop login --browser`) |
| No browser window appears | Run `vtop doctor`; set `VTOP_BROWSER_PATH` to a Chrome/Chromium/Helium binary |
| `VTOP served the login page instead of your account` | The cookie is stale — log in again |
| Numbers look wrong or empty | `vtop capture` dumps raw HTML; the failing test names the parser |
| On VIT Chennai / AP / Bhopal | `VTOP_BASE_URL=https://vtopcc.vit.ac.in vtop login --browser`. Parsers are tuned for Vellore; expect rough edges |

---

## Layout

```
src/vtop_mcp/
  client.py        HTTP: hand-walked redirects, expiry detection, guarded writes
  actions.py       typed write actions, one per real portal operation
  writes.py        the four gates: enable/disable, preview, audit, validation
  tokens.py        find _csrf / authorizedID in HTML and URLs
  session.py       session persistence (0600, atomic, per-OS state dir)
  endpoints.py     the one place that knows VTOP paths
  menu.py          all 116 menu routes, extracted from the portal
  keepalive.py     hold the session open
  browser_login.py Playwright-assisted login
  parsers/         pure HTML → models, no I/O
  cli.py           the `vtop` command
  mcp_server.py    the stdio MCP surface
```

## Development

```bash
uv venv && uv pip install -e ".[dev]"     # dev extra: pytest, Playwright, mcp
pytest -q                                 # 169 tests, no network
python -m vtop_mcp capture                # refresh fixtures from the live portal
```

The `mcp` and `playwright` dev dependencies exist to *test* this project against
real implementations: the MCP tests drive the hand-rolled server with the official
SDK client, and the browser-login tests drive a real Chromium. Neither ships in
the runtime.

Bumping a release: `__version__` in `src/vtop_mcp/__init__.py` and `pyproject.toml`,
then `uv build`, `git tag -a vX.Y.Z`, push.

## License

[MIT](LICENSE).
