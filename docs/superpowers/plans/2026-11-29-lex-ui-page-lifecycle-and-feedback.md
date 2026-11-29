# lex.ui family A — page lifecycle and feedback — plan

**Spec:** `docs/superpowers/specs/2026-11-29-lex-ui-page-lifecycle-and-feedback-design.md` (D1-D9, tests).
**Branch:** `feat/reflex-ui-lifecycle`. Test-first: each task writes its cluster-1 tests, sees them fail, then builds.
**Tests:** cluster 1, letters `fm`-`fp`, scenarios 1.1186 onward, in `lex/test_project/tests/init/`.

## Task 1 — drop on leave (D1, D3, D4) — `test_1fm_ui_leave.py`

- New `lex/lex_app/reflex/ui/leave.py`: the route -> page states registry, learned when a page is built (the
  built component's vars, hooks and event handlers, plus the kind's loads, rows handlers and buttons); `keep=True`
  states; what a leave resets; the reset a running job delays.
- `ui/state.py`: `State.__init_subclass__(keep=)`; `ui_open` notes the leave and returns `[on_leave, ui_left]`
  before the new page's loads; new `ui_left` event; fields `_ui_leaving`, `_ui_leave_pending`.
- `ui/pages/declare.py`: `ui.page(keep=, on_leave=)`; `finalize` learns the page's states from its first build.
- `shell.lex_page`: a raw page's states are learned too (shared states are never reset; a raw page drops nothing).
- `ui/handlers.py` job wind-up: a reset that waited for the job happens at its end if the tab is still elsewhere.
- Tests: a leave resets the left page's fields; a shared state is kept; page/state/private/load `keep`; a running
  job delays the reset; `on_leave` runs once, before the reset; a reload, a reconnect, the same route again are no
  leave; coming back reloads; states learned from custom blocks, tables, sections; workspace areas survive; a raw
  page counts as an open.

## Task 2 — slow notice and Try again (D2) — `test_1fn_ui_load_slow_retry.py`

- `ui/state.py`: `ui_slow` field, `ui_retry(load)` event (only a load of the page the tab shows).
- `ui/handlers.py` load: the run races its body against `slow_after`; then `ui_slow[key]`; a newer run of the
  same load (Try again) makes the older one stale for opener-started runs too.
- `ui/pages/parts.py` `Build.slow_after`; `kinds.states()` draws the slow notice and Try again beside a failure;
  `ui.section(slow_after=)`, `ui.page(slow_after=)`.
- Tables (`tables.py`, `data.py`, `rows_table.py`): RFDS's deferred notice after `slow_after` while the table
  reads, Try again restarts the read (`retry`, which also restarts the notice's wait).
- Tests: the notice after `slow_after`, not before, gone when done; Try again restarts only that load and drops
  the older run; an in-place failure shows its reference and Try again reruns it; built parts; tables.

## Task 3 — feedback parts (D5, D6, D7) — `test_1fo_ui_feedback_parts.py`

- `ui/pages/vocab.py`: `status(value, tones=, words=)` on one rule shared with the table's status column;
  `message(tone=<state value>)`; `messages`; `note`; `help`; `stat`/`stats`; `help=` on fact, button, section.
- `kinds._stacked`: stats in a row are one metrics bar.
- Tests: tones from state and the table share the rule; unknown -> neutral; messages per line; RFDS components
  (caption-style hint, toggletip, KPI tile, metrics bar); help= placements; refusals with what to write.

## Task 4 — not found (D8) — `test_1fp_ui_not_found.py`

- `ui/results.py` `NotFound(Refuse)`; `handlers._classify` kind `missing`; a page's load -> `/ui-error` as the
  not-found page; elsewhere in place / a toast. `state.error_page` and `shell.not_found_notice(description=)`.

## Task 5 — the public names

- `lex/ui.py`: exports, `__all__` sorted, a docstring row each (lines <= 110). `test_1cm` pins the new names.

## Task 6 — docs site (D9)

- `show-your-data/on-open.md`: slow notice, Try again, not found, what a leave drops (`keep=`, `on_leave=`).
- New `show-your-data/say-what-happens.md` for the feedback parts; nav entry.
- `docs/_drafts/lex-ui-docs/{workspace,job-options}.md` -> `long-running-work/{workspace,job-options}.md`; nav.
- `docs_site/docs_site/reference.py` groups every export (the baseline already failed on the workspace names).
- Docs-site tests pass.

## Task 7 — record and finish

- Spec: decisions made while building; roadmap decision log lines.
- Test plan: `allocation.yaml`, `batches.md`, `cluster.md`; regenerate the dashboard.
- Runs: 1f* + new + pinned files; the whole cluster; the docs site. Report to `.superpowers/goal/A-report.md`.
