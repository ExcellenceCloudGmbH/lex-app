# lex.ui family F — raw Reflex and lex.ui working together — design

**Date:** 2026-11-30
**Status:** Decided by the controller under the goal "make your own decisions", after the first adoption pass in the
reviewed project stalled on these gaps. The implementer refines against the code and records every change here and in
the roadmap's decision log.
**Why:** the roadmap's rule "lex.ui is as powerful as raw Reflex; a project can drop to raw Reflex for one part without
leaving lex.ui for the page" holds for putting raw parts inside lex.ui, but not the other way round, nor for raw code
reaching lex.ui's server-side pieces. A project moving a large page a part at a time needs both directions.

## Decisions

### F-1 — Raw parts can start lex.ui's dialogs, confirmations and reviews

`ui.opens(DIALOG, *args)`, `ui.asks(State.handler, *args)` (the handler's `confirm=`/`ask=` or `ui.review`) return the
Reflex event(s) a raw component puts in `on_click`; the server-side rules are the same as for a `ui.button` (keys,
checks, guards, exclusive). The dialog, confirmation or review itself is drawn by lex.ui: a page holding such an event
gets the overlay the way a `ui.button` would place it (the raw part registers it at build through the event helper).
A raw use counts as a plain or guarded use in the declaration registries exactly as the matching `ui.button` would.

### F-2 — `ui.embed` takes any lex.ui part

`ui.embed(part)` accepts every lex.ui part (buttons, dialogs, steps, cards, stats, messages, outcomes, queue tables,
exports, forms), not only tables and sections, and places the overlays (dialogs, results dialog, working line) those
parts need inside the embed. Lines of an embedded part's handler are shown in the embed when it holds a slot.

### F-3 — Raw code reads lex.ui's server pieces through public calls

`ui.workspace` areas can be reached outside a lex.ui handler with `area_of(WS, state)` (the tab and person from a raw
state, refused when nobody is signed in) and from a raw block route or API route with `area_for_request(WS, request)`
(the person from lex-app's session cookie, the tab from a header/query parameter the page passes). Read-only helpers
for `ui.private` values from raw states (`private.read(State, "_field")`) are documented as public.

### F-4 — Handing on raw events

A lex.ui action or job may return or yield raw Reflex events (`rx.call_script`, `rx.redirect`, another state's raw
handler) next to lex.ui results; `ui.script(js, callback=None)` is the documented form for scripts. `on_end=` takes a
`@ui.custom` raw handler too. `on_leave` receives the address the tab went to (`to`).

### F-5 — Table rows and columns the old lists need

`ui.table(group_by=..., group_cells={"amount": "sum" | handler})`: a group row may show its own cells (a sum, a count,
a handler of the group's rows), a two-line label (`group_label=lambda group: ...` from the group's first row), and a
tick for the whole group when `select="many"` (ticks every selectable row of the group, checked on the server).
`ui.column(..., hidden=True)` starts a column hidden (the person may show it with choose_columns), and `visible=State.flag`
makes a column follow a state switch.

## Tests and docs

Cluster 1, next free letters; each decision through public entry points; docs: make-it-your-app/your-own-reflex.md
(F-1..F-4), show-your-data/tables.md (F-5), workspace docs (F-3).
