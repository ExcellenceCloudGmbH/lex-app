# lex.ui family E — long work — plan

**Spec:** `docs/superpowers/specs/2026-11-30-lex-ui-long-work-design.md` (E-1..E-3; refinements go to its section 4
and one roadmap log line). Three family C follow-ups go to the tables spec's section 5 and one roadmap log line.
**Branch:** `feat/reflex-ui-lifecycle` (families A, B, D, C are built here; their parts are reused).
**Tests:** cluster 1, letters from 1gs, scenarios from 1.1317; `lex/test_project/tests/init/`; every scenario runs
through `ui.testing.Harness`, a state's own events, or a page build. No browser, no `reflex run`.

Every task is test-first: the batch's test file is written and run red, then the code, then green. A job, load,
section or table without the new options behaves exactly as before; the whole cluster runs at the end.

## Task 0 — family C follow-ups (batch 1gs)

- `pages/table_parts.py`: `_SWAP` becomes `threading.RLock()`: a table drawn inside a table's builder (a nested
  build in the same thread) no longer waits on itself.
- `handlers.py` (`@ui.action`): the table's local `held` becomes `held_by_table`, apart from the exclusive `held`.
- `pages/rows_table.py` (`RememberRows._who`): the person digest is an HMAC-SHA256 of the user id keyed with the
  server's secret (Django's `SECRET_KEY`); entries kept with the old bare SHA-256 no longer match and are ignored.
- Tests: a nested swap in one thread completes; an exclusive action held by a table gets its keys and frees the
  page; the digest is the keyed HMAC, differs under another secret, and an old SHA-256 entry does not apply.

## Task 1 — E-1 a queue over rows (batch 1gt)

- `ui/queues.py` (new): `@ui.queue(rows=, key="id", workspace=, requires=, ...)` builds a `@ui.job` whose body reads
  the rows (the `@ui.rows` handler, as the person), then runs the function for each row in order on the jobs pool;
  a yield between rows lets Stop end the run there (rows not reached: Stopped). Each row's status (Waiting, Running,
  Done, Failed with its words, Stopped) is kept in this process's memory per tab and person, never in the state.
  One run per tab: a press while it runs is ignored. Start runs every row; `"rest"` runs the failed and stopped
  ones; `"row:<key>"` one failed row (checked on the server).
- `pages/queueparts.py` (new): `QueueView` (`RowsNotStored`; the rows shown are never stored, read again on a
  reconnect) and `ui.queue_table(State.read_one, columns=[...])`: progress "N of M", Start, Stop, Retry all failed
  (Continue after a stop), the rows with a status column and Retry on a failed row.
- `handlers.py`: the queue's job counts any press as the same run; after its end the queue's view reads again.

## Task 2 — E-2 a live part (batch 1gu)

- `ui.section(..., load=, live=5)` and `ui.table(..., live=5)`: a browser ticker (no DOM) sends a refresh every N
  seconds while the tab is visible and the part is on screen, unless paused; a "Pause updates" switch.
- Section: `State.ui_refresh(load)` checks the load is the page's (or a live part's on a dashboard), skips while it
  runs or is paused, and runs it as a refresh: no reset, no skeleton; a failed refresh keeps the data and shows the
  failure line with Try again; a later success clears it. `State.ui_pause(key, on)`; pauses end with the visit.
- Table: a `LiveRows` mixin (only for `live=` tables): `live_refresh` reads the rows again without the loading
  state; a failure keeps the rows and shows its line; `set_live_paused`.
- `ui.follow(State.job)` returned by a `@ui.load`: this tab shows the person's run of that job going in another tab
  (this process): its running mark and progress, refreshed by a ticker in lex-app's frame; Stop reaches it; when
  it ends the follow ends and the load that followed runs again.

## Task 3 — E-3 prepare, then download (batch 1gv)

- `ui.export(title, about=, prepare=State.job)`: a card from the job's outcome (`ui.outcome`'s view) and its staged
  file: Prepare; progress and Stop while it runs; Ready with Download (a fresh owner-only link issued on the server
  at the press) and Prepare again; a failure or stop in words. The job's `ui.download(file=)` is recorded with its
  outcome and offered by the card instead of being started.
- `workspace.Ending` gains the staged file; `results.Download` keeps its handle.

## Task 4 — exports, docs, test plan

- `lex/ui.py`: `queue`, `queue_table`, `follow`, `export` (sorted `__all__`, docstring rows); test_1cm.
- Docs: long-running-work/jobs.md (queue, follow), tools.md (export), show-your-data/on-open.md (live), with
  runnable examples; reference group; docs-site tests.
- Spec section 4 (decisions), tables spec section 5, roadmap log lines; allocation.yaml, batches.md, cluster.md,
  dashboard rebuilt; report.
