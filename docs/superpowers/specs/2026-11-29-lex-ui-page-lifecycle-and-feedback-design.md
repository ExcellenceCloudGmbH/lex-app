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
