# lex.ui family A — page lifecycle and feedback — design

**Date:** 2026-11-29
**Status:** Built (2026-11-29) on `feat/reflex-ui-lifecycle`. D1-D9 as decided; section 4 records what the build
decided where the design left it open, and where the code proved a decision wrong.
**Roadmap:** `docs/superpowers/specs/2026-11-29-lex-ui-component-roadmap.md` (family A, first in order).
**Builds on:** `feat/reflex-ui-workspace` (lex.ui workspace and job options).

---

## 1. Purpose

Every lex.ui page behaves the same way when it opens, loads, takes long, fails and is left, and says what is
happening in the same few standard parts — so a project writes none of that by hand.

## 2. Decisions

### D1 — A real leave drops what the page showed, by default

**Decided:** on a real leave, every lex.ui page's states go back to their declared defaults and its tables forget their
rows. `keep=` on the page, a state or a field opts out. `on_leave=Handler` adds work (cancel something, clear a
store).

**Why:** the data a page showed no longer sits in the stored state (Redis) once the person moved on; the reviewed
project's nine hand-copied leave blocks go; coming back already reloads, so nothing visible changes.

**Considered:** opt-in per page (each page must remember; forgetting leaves personal data stored); a hook only (every
page still writes a leave handler).

**Cost:** a page that deliberately shows the last visit's data on return says `keep=`.

### D2 — Every load has a slow notice and a Try again

**Decided:** every lex.ui load — a page's, a section's, a table's — shows its skeleton; after 30 seconds, "This is
taking longer than usual." with **Try again**, which restarts that load only; on failure, the incident reference and
**Try again**. `slow_after=` on the page or section changes the wait.

**Why:** removes the copied loading, failed and slow-notice helpers and the `phase` flags; every project gets the same
behaviour. 30 seconds is the reviewed project's own value.

**Considered:** failure Try again only (the slow notices stay hand-made); opt-in per load (each page must ask).

**Cost:** a load that is slow on purpose shows the notice unless it sets `slow_after=`.

### D3 — A leave is detected on the server, at the next page open

**Decided:** every lex.ui page open already reaches the server (`ui_open`), and every page in lex-app's frame,
`ui.reflex_page`s included, sends `ui_frame_open`. When a tab opens a different page, lex.ui drops what the previous
page held there.

**Why:** no browser cleanup is involved, so React's development double-mount cannot fake a leave; telling the two
apart cost the reviewed project three fix passes.

**Considered:** a leave sent from the page root's unmount, told apart by the address the browser shows (drops at once,
also when leaving the frame, but relies on React's cleanup timing); both together (carries that timing risk).

**Cost:** leaving for a page outside lex-app's frame, or closing the tab, drops nothing until that tab opens another
lex.ui page or its stored state expires.

### D4 — Which states a leave resets (section 1, approved by the goal "make your own decisions")

**Decided:** when a tab opens a page (`ui_open`, or `ui_frame_open` for a raw page in the frame), lex.ui resets the
previous page's states to their declared defaults. A page's states are learned when the page is built: the states its
parts read and whose handlers they call (Reflex records the state of every value), raw parts in `ui.custom_block`
included. Not reset: states the new page also uses (a tool's pages may share one); `keep=True` states
(`ui.page(..., keep=True)`, `class S(ui.State, keep=True)`, `ui.private(keep=True)` as today); workspace areas (own
rules); a state with a running job — its reset waits for the job's end and happens then if the tab is still elsewhere
(`stop_on_leave=True` jobs stop as today). `on_leave=Handler` on a page runs once on that leave, as a lex.ui action of
its state, before the reset. A reload or reconnect of the same page is no leave.

### D5 — Status words and tones from the state, everywhere

**Decided:** `ui.status(value, tones={...}, words={...})` takes a state value; the tone is chosen per value as table
status columns already do (`ui.column(kind="status", tones=)`), so one rule serves both. `ui.message(text,
tone=...)` takes a state value as its tone, limited to the tones. An unknown value shows neutral.

### D6 — A list of messages is one part

**Decided:** `ui.messages(State.lines)` shows a list of `{"tone": ..., "text": ...}` dicts, one RFDS inline message
each, in order; an empty list shows nothing. The handler writes the list; family B adds result lines a handler
returns.

### D7 — Small standard parts for what every page repeats

**Decided:** `ui.note(text)` (a small muted line under a heading or a control: RFDS's caption); `ui.help(text)` and
`help=` on `ui.field`, `ui.button`, `ui.fact` and `ui.section` (RFDS's toggletip "?" beside the label); `ui.stat(label,
value, kind=, tone=)` (one RFDS KPI tile; several in a list are one RFDS metrics bar, `ui.stats([...])`). Each has no
styling argument.

### D8 — A load can say "not found"

**Decided:** `raise ui.NotFound()` in a load (or `ui.NotFound("This report no longer exists.")`) shows lex-app's
not-found page for that address, as a missing record does; `ui.Refuse` keeps meaning "refused in words". This replaces
hand-written `rx.redirect("/404")`.

### D9 — Docs live in the lex.ui docs site

**Decided:** the lex.ui docs site (`docs_site/`, from the docs-site branch, merged into this branch) is where every
component is documented: the reference page is built from docstrings, and each family extends the content pages
(`docs_site/content/...`). The workspace and job-option drafts in `docs/_drafts/lex-ui-docs/` move there. Each
component's docstring states its purpose in its first sentence, when to use it and not, an example, and the way out
to raw Reflex.

## 3. Tests

Built as cluster 1, batches 1fm-1fp, scenarios 1.1186-1.1207 (`lex/test_project/tests/init/test_1f[m-p]_*.py`).
Cluster 1, next free letters, scenarios after the current `max_scenario`. Through public entry points (`ui.testing.Harness`,
page builds, the docs site's own tests): a leave resets the left page's fields and not one the new page shares;
`keep=` stops it; a running job delays the reset; `on_leave` runs once; a reload is no leave; return reloads; the slow
notice appears after `slow_after` and Try again restarts only that load; a failed load shows its reference and Try again
reruns it; status/message tones from state; `ui.messages`, `ui.note`, `ui.help`, `ui.stat(s)` build with RFDS's
components; `ui.NotFound` from a load shows the not-found page; docs-site tests pass with the new pages.

## 4. Decided while building (2026-11-29)

The goal's rule "make your own decisions" applies; each is logged in the roadmap (decision 9).

**B1 — The leave is noticed in `ui_open` only (D3 corrected).** Every `lex_page` sends `ui_open(route)`: the
`@ui.page` pages, raw `lex_page` pages and the start page. `ui_frame_open` is not used for it: Reflex sends a mount
event with the address of the page the browser left (see `@ui.load`'s docstring), so a mount cannot say which page
opened. A raw page drawn with `lex_chrome(...)` alone is no page open; D3's cost already covers leaving for it.

**B2 — How a page's states are learned.** From the component `finalize` builds anyway: every var's state (and the
states its `useContext` hooks name), every event handler in its triggers, components held in props, `rx.match`
cases; plus the page kind's own tree (loads, rows handlers, buttons, values). No second render. A leave may reset a
`ui.State` subclass (lex-app's generated ones included) and a project's own raw `rx.State` (a custom block); never
lex-app's base state, nor a state lex-app, RFDS or Reflex made: the tables' states forget their rows on every new
visit already. A raw `lex_page` is learned when Reflex compiles it, only so that a state it shares stays; a raw page
drops nothing ("every lex.ui page").

**B3 — The reset is an event of its own.** `ui_open` returns `[on_leave, ui_left, *the new page's loads]`: the
project's action runs first (D4: "before the reset"), then `ui_left` resets, then the new page loads. The page to
reset is noted on the server (`_ui_leaving`); the browser never names it, so a forged `ui_left` does nothing.

**B4 — `keep=` on a state class needs a class maker.** Reflex's metaclass refuses unknown class keywords, so
`ui.State` has its own (`_StateMeta`) that takes `keep=` and passes the rest on; a subclass of a kept state is kept.

**B5 — A leave keeps more than D4 lists.** Also the fields a state's loads keep (`@ui.load(keep=(...))`) and the
state of a kept form (`ui.form(keep=True)`): both were declared to outlive a reset already.

**B6 — `on_leave=` is a `@ui.action` without arguments,** refused when the page is declared otherwise. It runs
after the tab opened the next page: `self.params` are that page's.

**B7 — The same route again is no leave** (another record of `/funds/[key]`): the page's loads reset their states
on every visit already.

**B8 — Where the slow notice is timed.** A load's notice is decided on the server: the load's driver yields a
"slow" mark once its body has run `slow_after` seconds, the load writes `ui_slow[key]`, and its part shows the notice
under the skeleton (testable without a browser). A table reads in RFDS's own (non-background) load, so the browser
times it with RFDS's `deferred_loading`, keyed by a `retries` count so that Try again starts the wait anew.

**B9 — Try again.** On a page it sends `ui_retry(<load id>)`: the server starts only a load registered for the page
the tab shows, after asking the page's permission and rules again. The run it starts replaces the older one: an
opener-started run now also checks it is its load's latest run (as mount-started runs did), so a slow first run
that ends later is dropped. On a dashboard or in `ui.embed` Try again is the load event itself. A table's Try again
is its new `retry` event (`data.ReadAgain`, on both table states).

**B10 — Failures.** A page's required load keeps the error page, which already showed the reference and a Try
again link back. Failures in place (sections, mounted loads) get a Try again button beside the message; a table
keeps RFDS's own failure with its Try again.

**B11 — `slow_after=` is on `@ui.page` and `ui.section` only;** a section's wins; dashboards and `ui.embed` wait
30 s. The wait is registered per load when its part is built (a load used on two pages takes the last built one).

**B12 — `ui.field(help=)` stays the hint line under the field (D7 corrected).** It existed before and is RFDS's form
standard; the "?" `help=` is on `ui.fact`, `ui.button`, `ui.section` and `ui.stat`.

**B13 — `ui.note` is RFDS's hint text.** RFDS has no caption component; the note is the small muted line RFDS gives
a field's hint (`rfds-field-hint`).

**B14 — `ui.stat` has no `tone=` (D7 corrected).** RFDS's KPI tile has none: RFDS keeps tones for system state,
never for data sentiment. `ui.stat(label, value, kind=, currency=, help=)`; kinds number (a whole number as RFDS's
count), money, percent, date, datetime, year, text. Stats that follow one another in a section are one metrics bar
on their own; `ui.stats([...], label=)` names the bar ("Key figures" by default); more than six are refused.

**B15 — `ui.help` is left out of `import *`,** as `ui.list` is: it would hide Python's `help`. The reference lists it.

**B16 — A button with `help=` that RFDS shows as a menu entry is refused** when the page is built: a menu has no
room for its "?".

**B17 — A section's "?"** sits first in its heading's row (RFDS's section header). On a record page or a tab, whose
heading holds words only, it sits at the top of the section.

**B18 — `ui.NotFound` is a `ui.Refuse`** whose outcome is "missing": a page's load sends the browser to `/ui-error`,
which then draws "Page not found" and lex-app's not-found notice with the load's sentence (else "This does not exist,
or no longer does."); nothing is logged as an error. In a section's load the sentence shows in place; in an action
or a job it is a warning toast. A 404 from lex-app's API stays a refusal until the load raises `ui.NotFound` for it.

**B19 — Docs.** `show-your-data/on-open` gains the slow notice, Try again, not-found and the leave;
`show-your-data/say-what-happens` is new for the feedback parts; the workspace and job-option drafts are
`long-running-work/workspace` and `long-running-work/job-options`. The reference groups every export (the docs
site's own test failed on the workspace names before this branch).

### Review rulings (2026-11-29, binding; tests 1fq, 1.1208-1.1212)

**R1 — A leave never touches fields the browser stores.** `rx.LocalStorage`, `rx.SessionStorage` and `rx.Cookie`
fields keep their values: a reset would make Reflex write the defaults into the browser (`leave._kept_fields`).

**R2 — Raw `lex_page`s are learned on their first open (B2 corrected).** A production server never compiles the pages
(REFLEX_SKIP_COMPILE, stateful pages), so learning only at compile left raw pages unknown and their shared states
reset. `lex_page` registers its function (`leave.raw_page`); `leave.page()` builds it the first time a tab opens it in
the process and caches what it learned. A raw page whose function cannot be built is unknown: a leave towards it (or
while the tab shows it) resets nothing, and the failure is logged once at debug level. 1.1193 no longer builds the page
by hand.

**R3 — Leaves are queued and numbered (B3 corrected).** `_ui_leaving` is an ordered list of `[number, page left, page
opened]`; `ui_open` returns `[on_leave, ui_left(number)]`, and each `ui_left` resets exactly its own leave, after its
own `on_leave`. A -> B -> C opened before B's events ran resets A and B once each. What stays is what the page that
leave opened and the page the tab shows now use.

**R4 — Raw states the project does not own are never reset; `ui.keep` (B2 corrected).** (a) A raw `rx.State` is reset
only when the project defines it: its module is the app's, or a file under `PROJECT_ROOT` (else the working directory)
that is not in site-packages or dist-packages; a library's state is never reset. (b) `ui.keep(SomeState)`, also a class
decorator, keeps any state, raw or `ui.State`; exported, documented on the on-open page, tested.

**M1 — A load still running for a reset state is dropped.** The reset removes the run tokens of the state's loads
(`_ui_load_runs`), so a load started on mount that ends after the reset is stale and writes nothing.

**M2 — Tests see `ui.NotFound`.** `ui.testing.Result.not_found` and `Harness.not_found` give its sentence; the testing
page lists it.

**M4 — "This page could not be opened"** in the error page's header is translated (`say`). **M6** — 1.1189's docstring
says what it does: a second run in the same tab.

**Follow-ups after the re-review (asserted inside 1.1208-1.1210, no new scenarios):**
F1 a leave whose opened page, or the page the tab shows, is not known to lex.ui -- never learned (a page added with
`app.add_page`, such as `/`) or a raw page that failed to build -- resets nothing; a job's delayed reset likewise.
F2 at most 8 leaves wait for their reset (`leave.MAX_LEAVES`); an older one is dropped from the list and its
`ui_left` resets nothing (fail safe). F3 a raw page that fails to build is logged once as a warning with its route
and the exception's type (R2 said debug). F4 `workcopy.reset` itself never resets a field the browser stores, so a
state's own `@ui.load` keeps them too, not only a leave.

**Accepted as they are:** a state read only inside an `rx.memo` body is not learned (use `ui.keep` for it); `ui.note`
uses RFDS's field-hint class; the tests use lex.ui's private helpers where no public entry exists; built parts are
asserted on Reflex's rendered output.

### Final cross-family review (2026-11-30; tests 1gx 1.1350, 1gw 1.1338)

- A new visit closes an open job review and clears the marks of a run the tab only followed (actions-and-dialogs
  spec F4, long-work spec F1). `lex/ui.py`'s docstring table is grouped: handlers and returns; page structure;
  parts; forms, dialogs, confirm, steps; tables and cards; long work; ways out (lines still at most 110 wide).
- Docs: the "Stays" table on on-open.md lists a queue's statuses and a table's own state (ticks per visit, kept
  filters); one load in two parts with two `slow_after=` values waits as the part built last says.
