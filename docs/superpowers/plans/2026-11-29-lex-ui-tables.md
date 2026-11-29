# lex.ui family C — tables — plan

**Spec:** `docs/superpowers/specs/2026-11-29-lex-ui-tables-design.md` (C-1..C-6; refinements go to its section 4 and
one roadmap log line). Two family D follow-ups go to the forms/steps spec's section 5 and one roadmap log line.
**Branch:** `feat/reflex-ui-lifecycle` (families A, B, D are built here; their parts are reused).
**Tests:** cluster 1, letters from 1gk, scenarios from 1.1286; `lex/test_project/tests/init/`; every scenario runs
through `ui.testing.Harness`/`rows`, a table state's own events, or a page build. No browser, no `reflex run`.

Every task is test-first: the batch's test file is written and run red, then the code, then green. A table without
the new options is built and behaves exactly as before; the whole cluster runs at the end.

## Task 0 — family D follow-ups (batch 1gk)

- `handlers.py`: a job form's `forms.accepted` moves from the values' check to where the run is marked running,
  after the last refusals (spent review gone stale, the snapshot's area gone, the late exclusive check).
- `pages/steps.py` + `pages/declare.py`: a page rebuilt in the same process first forgets that route's steps and
  its entries in `_PLACED` / `_GATED`, then records them again.
- Tests: a late-refused guarded job form is not counted as sent; a page rebuilt with its handler moved out of the
  steps is built and that handler is no longer gated.

## Task 1 — C-6 column details (batch 1gl)

- `pages/tables.py`: `ui.column(digits=)` (number, money, percent: RFDS's `digits`), `label=` a state value (the
  header from the state), `ui.table(total_row=State.total)` (a `@ui.rows` handler giving one row, shown as RFDS's
  total row, never stored), `sticky_header=` (False: the table grows with the page; True: RFDS's sticky header in
  its fixed-height scroll region, the default as before).

## Task 2 — C-1 selection and the actions that need it (batch 1gm)

- `pages/rows_table.py`: a selecting table state (RFDS's `SelectionMixin`); every tick checked on the server against
  the rows the table holds now and `select_if=`; the selection pruned on each read, cleared on open/reopen/close.
- `pages/tables.py`: `select="one"|"many"`, `select_if=`, `actions=[ui.button(..., needs=)]` in the toolbar with
  the count; RFDS's tick column through a builder that greys rows `select_if` refuses.
- `pages/vocab.py`: `ui.button(needs="one"|"many")`, disabled with "Choose a row in the table first." /
  "Choose one row." until the selection fits; the click names the table, never the keys.
- `handlers.py` + a new `ui/table_actions.py`: a handler a table holds as a selection (or group) action gets
  `keys` / `key` from the table state, checked against its rows now; a call that does not come from its table,
  or names a row the table does not hold, is refused.

## Task 3 — C-2 grouped rows (batch 1gn)

- `rows_table.py`: `group_by=` flattens the matching rows into group rows (value, count, open/closed) and rows,
  `more_after=` cuts a group with a "Show N more" row; open/closed and shown-all per visit; paging over the result.
- `tables.py`: the group row (toggle, count, `group_actions=` receiving the group's value checked on the server).

## Task 4 — C-3 expandable rows (batch 1go)

- `tables.py`: `expand=lambda row: [...]` (RFDS's disclosure, lex.ui parts over the row), or `expand=State.detail`
  (`@ui.rows` taking `key`) with `expand_columns=`: opened on the server, the key checked, the detail rows never
  stored.

## Task 5 — C-4 chips, switches, remembered filters (batch 1gp)

- `ui.chips(name, options, counts=)`, `ui.switch_filter(name, label)`; the rows handler takes `view`; `remember=
  "browser"` keeps the table's dropdowns, ranges, chips and switches in the browser per table, checked on return.

## Task 6 — C-5 cards (batch 1gq)

- `ui.cards(State.items, title=, facts=, status=, actions=, toggle=ui.toggle(field, handler))`: RFDS cards in a
  responsive grid over the same server-paged state (rows never stored), the toggle's key checked on the server.

## Task 7 — exports, docs, test plan, report

- `lex/ui.py` (`cards`, `chips`, `switch_filter`, `toggle`), test_1cm; docs site: show-your-data/tables.md
  (selection, grouping, expand, chips and switches, remember, column details), list.md (cards), runnable examples;
  allocation.yaml, batches.md, cluster.md, dashboard; spec section 4 + roadmap log; `.superpowers/goal/C-report.md`.
