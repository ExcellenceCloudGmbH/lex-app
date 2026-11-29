# lex.ui family A — page lifecycle and feedback — design

**Date:** 2026-11-29
**Status:** In design. Decisions are recorded below as they are made; the sections fill in as the design is approved.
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

Cluster 1, next free letters, scenarios after the current `max_scenario`. Through public entry points (`ui.testing.Harness`,
page builds, the docs site's own tests): a leave resets the left page's fields and not one the new page shares;
`keep=` stops it; a running job delays the reset; `on_leave` runs once; a reload is no leave; return reloads; the slow
notice appears after `slow_after` and Try again restarts only that load; a failed load shows its reference and Try again
reruns it; status/message tones from state; `ui.messages`, `ui.note`, `ui.help`, `ui.stat(s)` build with RFDS's
components; `ui.NotFound` from a load shows the not-found page; docs-site tests pass with the new pages.
