# lex.ui family E — long work — design

**Date:** 2026-11-29
**Status:** Decided by the controller under the goal "make your own decisions"; the implementer refines against the code
and records every change here and in the roadmap's decision log.
**Builds on:** families A-D; `@ui.job`, `ui.workspace`, `ui.download(file=)`.

## 1. Purpose

Work over many rows runs one row at a time with each row's status visible and failed rows retryable; a part of a page
can stay current while it is watched; an export is prepared and then downloaded — all without hand-written polling,
sequence counters or download state.

## 2. Decisions

### E-1 — A queue over rows

`@ui.queue(rows=State.files, workspace=WS)` on `def read_one(self, row) -> str | ui.Refuse | None`: lex.ui runs the
function for each row in order on the jobs pool, one at a time per tab, with Stop between rows (`ui.Stopped`), and
keeps each row's status (Waiting, Running, Done, Failed with its words, Stopped) outside the stored state.
`ui.queue_table(State.read_one, columns=[...])` shows the rows with a status column, the progress ("3 of 12") and
Stop; failed rows have Retry, and Retry all failed. The queue's end is recorded as an outcome when it has a workspace.

### E-2 — A live part

`ui.section(..., load=State.read, live=5)` runs the section's load again every 5 seconds while the section is on screen
and the tab is visible, with a "Pause updates" switch; `live=` also on `ui.table`. A failed refresh keeps the last data
and shows the failure line (family A). `@ui.load` may `return ui.follow(State.job)` to show a job already running
elsewhere (a run started by another tab or a schedule) until it ends.

### E-3 — Prepare, then download

`ui.export("Signed documents", about="All signed PDFs in one ZIP.", prepare=State.build_zip)` where `build_zip` is a
`@ui.job(workspace=WS)` that ends with `return ui.download(file=area.stage_file(...))`. The card shows Prepare; while it
runs, its progress; then Download (the staged file, owner-only) and "Prepare again"; a failure in words. The card's
state is the job's outcome and the staged file — no flags.

## 3. Tests and docs

Cluster 1, next free letters. Docs: long-running-work/jobs.md (queue, follow), long-running-work/tools.md (export),
show-your-data (live).
