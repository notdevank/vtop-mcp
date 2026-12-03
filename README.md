# vtop-mcp

Ask your own VIT VTOP account real questions — **"what's my attendance in DBMS?"**,
**"when is my CAT-2?"**, **"how many marks did I lose in Assessment 2?"** — from
Claude, Cursor, or any MCP client, or straight from the terminal.

Reads are the point: attendance, timetable, marks, exams, fees, and all 116
portal screens. **Writes are typed, previewed before they send, and audited** —
see [Writes](#writes). There is no generic "submit anything" escape hatch, and an
install can be made read-only with one flag.

```
$ vtop attendance
│ BMEE210L │ Mechatronics and Measurement Systems │      1/1 │ 100% │
│ BMEE212L │ Quality Control and Improvement      │        — │    — │

$ vtop today
│ THU │ 08:00–08:50 │ THEORY │ BMEE409E (ETH) │ GDN120 │
│ THU │ 10:00–10:50 │ THEORY │ BMEE212L (TH)  │ MB214  │
```

## Install

Needs Python 3.11+.

```bash
# recommended: an isolated tool install
uv tool install "git+https://github.com/notdevank/vtop-mcp"

# or
pipx install "git+https://github.com/notdevank/vtop-mcp"

# or inside a virtualenv
pip install "git+https://github.com/notdevank/vtop-mcp"
```

For the one-command login (below) add the browser extra:

```bash
uv tool install "vtop-mcp[browser]" --from "git+https://github.com/notdevank/vtop-mcp"
playwright install chromium
```

## Connect your account

VTOP protects its login with a CAPTCHA — sometimes an image, sometimes Google
reCAPTCHA v3 — so no program can sign in for you. This tool does the honest
thing instead: **you log in, it keeps the session.**

```bash
vtop login --browser
```

A browser window opens on the VTOP login page. Log in normally, solve the
CAPTCHA, and once the dashboard appears the session is captured and saved to
your machine. That is the whole setup.

If you would rather not install Playwright, `vtop login` (no flag) asks you to
paste the `JSESSIONID` cookie from a logged-in tab instead.

Check it anytime:

```bash
vtop status      # ● live  session age 4m
vtop doctor      # portal reachable? which CAPTCHA is it serving?
```

VTOP sessions expire after a while. When one does, run `vtop login --browser`
again — nothing else changes.

**Holding a session open.** VTOP forgets a session after a stretch of
inactivity, so:

- the **MCP server** pings `/vtop/content` every 10 minutes for as long as it
  runs (tune with `VTOP_KEEPALIVE_SECONDS`, `0` disables). It stays armed after
  an expiry: run `vtop login --browser` and it resumes without a restart.
- the **CLI** can do the same on demand: `vtop keep-alive` — useful before a long
  agent session, or in a spare terminal.

Pings can't beat an absolute lifetime or a login somewhere else (VTOP keeps one
session per account, so opening VTOP on your phone ends this one).

## Use it from an agent

Print the exact config for your client:

```bash
vtop mcp-config --client claude     # Claude Desktop
vtop mcp-config --client cursor     # Cursor
vtop mcp-config --client dsh        # DeepSeek Harness
```

The generic form is the usual MCP stdio stanza:

```json
{
  "mcpServers": {
    "vtop": {
      "command": "/path/to/vtop-python",
      "args": ["-m", "vtop_mcp.mcp_server"]
    }
  }
}
```

`vtop mcp-config` fills in the right interpreter path for your install — copying
it by hand from `which python` is the most common way this goes wrong.

**21 read-only tools:** `session_status`, `cgpa`, `courses`, `attendance`,
`semesters`, `timetable`, `classes_today`, `week`, `exams`, `marks`, `grades`,
`profile`, `fees`, `library_dues`, `transfers`, `list_screens`, `read_screen`,
`assignments`, `events`, `feedback`, `proctor_message`, plus `write_status` and
`submit_mess_complaint`.

If the session has expired, tools say so plainly and tell you to run
`vtop login --browser`. An agent cannot re-authenticate, by design.

## Commands

| command | what it does |
| --- | --- |
| `vtop login [--browser]` | Connect (browser-assisted, or paste a cookie) |
| `vtop status` / `vtop logout` / `vtop doctor` | Session state and diagnostics |
| `vtop keep-alive [--minutes] [--count]` | Hold the session open with a periodic request |
| `vtop cgpa` | CGPA, earned credits, credits required |
| `vtop courses` | Current-semester courses with attendance |
| `vtop attendance [--semester]` | Attended/total per course, %, debar status |
| `vtop timetable [--semester]` | Slots, venues, faculty, credits |
| `vtop week` / `vtop today [--day MON]` | Real class times |
| `vtop exams [--semester]` | Dates, sessions, venues, seat numbers |
| `vtop marks [--semester] [--detail]` | Every assessment with weightage |
| `vtop grades` | Grade history by exam month, CGPA, credits |
| `vtop semesters` | Semester ids, newest first |
| `vtop fees` / `vtop library` / `vtop transfers` | Money |
| `vtop profile` | Profile fields |
| `vtop screens` / `vtop screen <route>` | All 116 VTOP menu screens, read generically |
| `vtop leave` / `vtop complaint` | Hostel writes — preview by default, `--confirm` to send |
| `vtop assignments` / `vtop events` / `vtop feedback` / `vtop proctor` | The rest |

Every command takes `--json` for scripting. Add `--semester <id or label>` when
you want a past term instead of the newest one.

## Writes

Writes are **on by default**:
it's your account. What they are not is silent:

```bash
vtop complaint --text "Cold food at dinner" --file photo.jpg      # preview, sends nothing
vtop complaint --text "Cold food at dinner" --file photo.jpg --confirm

vtop leave --type HT1 --from 2026-12-12 --to 2026-12-14 \
    --place Jaipur --reason "Family function"                     # preview
vtop leave ... --confirm                                          # sends to your proctor
```

Leave types are the portal's own codes: `WV` winter vacation, `HT1` home town,
`EY1` emergency, `LG1` local guardian, `WP` with parent, `SV` summer vacation,
`EP` official (gate/interview).

Every write follows the same four gates:

1. **It can be switched off** — `--no-writes` per call, or
   `VTOP_DISABLE_WRITES=1` for the whole install. (`VTOP_ALLOW_WRITES=1` forces
   them back on and wins if both are set.)
2. **Preview by default** — without `--confirm` you get exactly what would be
   sent, and nothing leaves the machine.
3. **Confirm to send** — the same command plus `--confirm`. An agent has to be
   told to add that flag; it cannot wander into it.
4. **Audit** — each real submission appends a line to
   `~/.local/state/vtop-mcp/writes.jsonl` (0600): what, when, how it ended.

Available now:

| command | what it writes |
| --- | --- |
| `vtop leave --type … --from … --to … --place … --reason … [--confirm]` | Hostel leave request (home town, vacation, emergency…) |
| `vtop complaint --text … --file … [--confirm]` | Hostel mess complaint (photo/PDF required, 200-char text cap) |

Deliberately **not** built: course registration, fee payment, leave approval
chains, password changes. Each is either irreversible, financially binding, or
has a multi-step approval that a scripted POST would silently skip. They stay as
read-only screens (`vtop screen …`) until each one gets the same treatment the
complaint got: its own action, its own validation, its own preview text.

## How it works

VTOP has no public API. This talks to the portal the way a browser does:
cookies, `_csrf` tokens, and `authorizedID`, over plain HTTP — no browser
needed after login.

Two design rules worth knowing:

- **Expiry is a redirect.** A bounce to `/vtop/login` becomes a precise
  "session expired" instead of an HTML parse error.
- **Parsers are pinned to real markup.** Test fixtures are verbatim captures, so
  a VTOP redesign fails a named test rather than silently returning wrong
  numbers. Regenerate captures with `vtop capture`.

## Security

- Your password is never requested, stored, or sent by this program. Only the
  session your browser created.
- The session file lives in your OS state directory (`~/.local/state/vtop-mcp`
  on Linux, `~/Library/Application Support` on macOS, `%LOCALAPPDATA%` on
  Windows), is `0600`, and is written atomically.
- Logs redact cookies, CSRF tokens and `authorizedID`.
- The generic screen reader masks any column labelled credential, password,
  secret, token or OTP — VTOP's Credentials screen really does return your
  default passwords in plaintext.
- Requests are paced (`0.8 s` minimum) and never retried on auth failures.
- Writes are previewed before they send, require `--confirm`, are recorded
  locally in `writes.jsonl`, and can be disabled entirely with `--no-writes`.

## Troubleshooting

| symptom | fix |
| --- | --- |
| `● expired` | `vtop login --browser` (or leave `vtop keep-alive` running) |
| `Browser login needs Playwright` | `pip install "vtop-mcp[browser]" && playwright install chromium` |
| Logged in in the browser but it keeps asking | You may have logged in in a different browser profile — use the window this tool opened |
| `VTOP served the login page instead of your account` | The cookie is stale; log in again |
| Numbers look wrong or empty | `vtop capture` dumps raw HTML; the parsers report which shape changed |
| On VIT Chennai / AP / Bhopal | `VTOP_BASE_URL=https://vtopcc.vit.ac.in` and `vtop login --base-url …`. Parsers are tuned for Vellore; expect rough edges. |

## Coverage

All 116 screens the portal publishes are reachable — 10 with purpose-built
parsers, the rest through `vtop screen`. See [docs/coverage.md](docs/coverage.md).

About 60 menu items are **actions** (registration, payments, leave requests).
They are deliberately not automated: an agent-facing bridge that can mutate your
academic record is a footgun.

## License

MIT. Unofficial — not affiliated with or endorsed by VIT.
