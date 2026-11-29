# lex.ui family C — tables — design

**Date:** 2026-11-29
**Status:** Decided by the controller under the goal "make your own decisions"; the implementer refines against the code
and records every change here and in the roadmap's decision log.
**Builds on:** families A, B (dialogs, lines), D.

## 1. Purpose

A table lets people pick rows and act on them, see rows grouped and expanded, filter with chips and switches that are
remembered, and see items as cards — with the rows never stored with the state and the handler given only keys it can
trust.

## 2. Decisions

### C-1 — Selection and actions that need it

`ui.table(State.rows, columns=[...], select="many", actions=[ui.button("Send reminders", State.send, needs="many"),
ui.button("Open", State.open_one, needs="one")])`. A tick column (or a click-to-select row for `"one"`) and a
select-all box; the toolbar shows the count; an action that needs a selection is disabled with "Choose a row in the
table first." / "Choose one row." until it has one. The handler receives `keys` — the selected rows' keys, checked on
the server against the rows the table currently holds (a key not among them is refused). `select_if="can_send"` limits
which rows can be ticked. Selection belongs to the visit.

### C-2 — Grouped rows

`group_by="folder"` shows a group row per value (its count, open/closed), with `group_actions=[ui.button("Approve all",
State.approve_folder)]` receiving the group's value. `more_after=5` shows the first rows of a group with "Show N more".

### C-3 — Expandable rows

`expand=lambda row: [ui.fact(...), ...]` (lex.ui parts over the row) or `expand=State.detail_rows` (a `@ui.rows` handler
taking the row's key) opens a detail area under a row.

### C-4 — Chips, switches and remembered filters

`filters=[ui.chips("scope", {"mine": "For me", "all": "All"}, counts=State.scope_counts), ui.switch_filter("details",
"Show details")]`; `remember="browser"` keeps a table's filters and switches in the browser (per table), so a return
shows the same view. Existing `filters=` keep working.

### C-5 — Cards

`ui.cards(State.items, title="name", facts=["owner", "due"], status="state", actions=[...], toggle=ui.toggle("enabled",
State.set_enabled))` — RFDS cards in a responsive grid, rows never stored with the state (as tables), no compile-time
slot counts.

### C-6 — Column details

`ui.column(..., digits=4)` for numbers and percents; `label=` may be a state value; `ui.table(total_row=State.total)`
shows the data's own total row (instead of computed `totals=`); `sticky_header=True` with a fixed height for long
tables.

## 3. Tests and docs

Cluster 1, next free letters; each decision through public entry points (`ui.testing.rows`, Harness, page builds).
Docs: show-your-data/tables.md (selection, grouping, expand, chips, remember, column details), a cards section on the
list page.
