# lex.ui family F — raw Reflex and lex.ui working together — plan

**Spec:** `docs/superpowers/specs/2026-11-30-lex-ui-raw-reflex-interop-design.md` (F-1..F-5; refinements go to a new
section of it and one roadmap log line).
**Branch:** `feat/reflex-ui-lifecycle` (families A-E built and reviewed here; their parts are reused).
**Tests:** cluster 1, letters from 1gz, scenarios from 1.1357; `lex/test_project/tests/init/`; every scenario runs
through `ui.testing.Harness`, a state's own events, or a page build. No browser, no `reflex run`.

Every task is test-first: the batch's test file is written and run red, then the code, then green. Nothing a page,
job or table writes today changes unless it uses the new words; the whole cluster runs at the end. Security stays:
the browser names only ids and values; the server's registries decide; a guarded handler started straight is still
refused.

## Task 0 — the final re-review's C-1, M-1 (done first, commit 724eb1c2)

Process-stable `data.stable` and digests; two dialogs behind the same words get two ids.

## Task 1 — F-1 raw parts open lex.ui's dialogs (batch 1gz)

- `pages/raw.py` (new): a "raw build" -- a `Build` held in a context variable while lex-app runs a page function:
  `@ui.page` / `@ui.dashboard` (`declare._kind_of`), a raw `lex_page` (its page wrapper and the function a leave
  learns from, so a production process that never compiles builds it on first open), and nothing else.
- `ui.opens(DIALOG, *args)` and `ui.asks(State.handler, *args, confirm=, ask=, label=, tone=)` make the
  `ui.button` that would do the same (so the plain/guarded registries count the use), and build its click in the
  raw build: the dialog, confirmation or review is registered under a deterministic id and its overlay collected.
  They return the Reflex events for a raw `on_click`. Called with no page being built: a `TypeError` saying where
  they belong.
- The collected overlays are placed: on a `@ui.page` beside the page (the raw build shares the page's overlays and
  ids), on a `lex_page` after its body. A page built again forgets its last build before its function runs.

## Task 2 — F-2 `ui.embed` takes any part (batch 1ha)

- `ui.embed` takes every part, `ui.form` too (the other page kinds stay refused, a `ui.dialog` is refused with the
  way: `ui.opens`); its overlays and, for an exclusive part, the working line are placed in it.
- Inside a raw build the embed knows the address of the page holding it (`Build.address`): its handlers' lines are
  shown where it has a place for them (a section's), and `ui.steps` keep their step in that address.

## Task 3 — F-3 server pieces from raw code (batch 1hb)

- `ui.area_of(WS, state)`: the area of a raw state's tab and signed-in person (refused, `ui.Refuse`, for nobody);
  `await ui.area_for_request(WS, request)`: the person from lex-app's session cookie, the tab from RFDS's
  `X-Reflex-Client-Token` header (or `?lex_tab=`); an existing area only, else `None`.
- `ui.private.read(state, "_field")`: a `ui.private` value read from raw code, raising `ui.Refuse` when gone.

## Task 4 — F-4 handing on raw events (batch 1hc)

- `results.split`/`to_events`: Reflex's own events (`rx.call_script`, `rx.redirect`, ...) are handed on as they are,
  in order with lex.ui's results; `ui.script(js, callback=None)` is the documented form.
- `@ui.job(on_end=)`: a `@ui.custom` handler or a raw state's handler too (by itself or by name).
- `@ui.page(on_leave=)`: an action taking `to` gets the address the tab went to.

## Task 5 — F-5 table rows and columns (batch 1hd)

- `ui.table(group_cells={"amount": "sum" | "count" | function of the group's rows}, group_label=lambda row: ...)`:
  worked out on the server into the group row; drawn in the columns' cells (only when `group_cells=` is given; else
  the group row stays one cell) and a second line from the group's first row.
- `select="many"` with `group_by=`: a tick on each group row; `tick_group(value)` ticks every tickable row of the
  group (or unticks them all), checked on the server; the group's tick state is kept on the server.
- `ui.column(hidden=True)` starts hidden (choose_columns shows it again); `ui.column(visible=State.flag)` follows a
  state value. The first column is always shown.

## Task 6 — docs, test plan, report

- Docs site: `make-it-your-app/your-own-reflex.md` (F-1..F-4), `show-your-data/tables.md` (F-5),
  `long-running-work/workspace.md` (F-3), runnable examples; `lex/ui.py` table rows and `__all__` (test_1cm).
- Test plan: allocation.yaml, batches.md, cluster.md; dashboard rebuilt. Targeted, whole cluster, docs site.
- Report: `.superpowers/goal/F-report.md`.
