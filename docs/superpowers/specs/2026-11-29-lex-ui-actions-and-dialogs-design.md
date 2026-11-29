# lex.ui family B — actions and dialogs — design

**Date:** 2026-11-29
**Status:** Decided by the controller under the goal "make your own decisions". The implementer may refine a decision
against the code; every change is recorded here and in the roadmap's decision log.
**Roadmap:** `docs/superpowers/specs/2026-11-29-lex-ui-component-roadmap.md` (family B, second in order).
**Builds on:** family A (same branch).

## 1. Purpose

A page's buttons open dialogs, ask before they act, run one operation at a time, and report what happened — all
declared, with no open/close flags, setters, busy flags, idempotency keys or result-dialog state written by hand.

## 2. What the reviewed project writes by hand (generic description)

- About 50 dialogs, each with an `*_open` flag, open/close/setter handlers, a remount key, and a save handler that
  re-checks preconditions; confirm dialogs with consequence text, "cannot be undone" and ticked acknowledgements.
- About 45 "busy lock" jobs: press a button, every other control greys out with "Please wait: <what runs>", a
  delayed "working" line, then result lines (info, warning, error; success as a toast) kept for the visit that pressed.
- Eight review-confirm-run-once-result flows: a pre-check, a dialog with counts, a "show the skipped ones" fold and a
  risk line, an idempotency key, then a result dialog with one line per item.
- "Latest wins" counters on reruns; an Undo toast that runs a handler; "More" menus revealing an inline panel.

## 3. Decisions

### B1 — `ui.dialog`: a declared dialog with fields

`EDIT = ui.dialog("Change the deadline", ui.note(...), fields=[ui.field("deadline", kind="date", value=State.deadline)],
submit=State.set_deadline, submit_label="Save", check=State.can_edit)` declared once (module level or in the page),
opened by `ui.button("Change deadline", opens=EDIT)` (also as a row or menu entry, passing the row's values). lex.ui
keeps which dialog is open in its own state (as `confirm=`/`ask=` dialogs do today); no project flag or handler.
Fields start from `value=` (a state value) and are checked like form fields; `submit` receives `values` as a form's
handler does and may raise `ui.Refuse` (shown inside the dialog). `check=` is a lex.ui action run on the server before
the dialog opens; a `ui.Refuse` from it refuses the open in words. Cancel, Esc and focus return come from RFDS. A body
may hold any lex.ui part and `ui.custom_block`. Without `fields=`, it is an information dialog with one Close.

### B2 — `ui.confirm`: a richer question before a button acts

`ui.button(..., confirm=ui.confirm("Delete this draft?", body=[ui.note(...)], irreversible=True, acknowledge=["..."]))`.
A plain string keeps working. `irreversible=True` adds RFDS's "This cannot be undone." line and the danger tone.
`acknowledge=` ticks are checked on the server as `ui.review` checks them. This is the button-level question; a job that
must be reviewed uses `ui.review`.

### B3 — `ui.review` takes a body and shows a result

The summary may return `ui.summary(*parts, value=..., skipped=[...])`: parts are any lex.ui display parts (facts,
messages, notes, stats); `skipped=` is a list of `{"label", "reason"}` shown as a closed "Show the N skipped" fold.
`ui.review(..., note=ui.field("note", label=..., required=False))` asks for a note, handed to the job as `note=`.
A reviewed job may `return ui.results(items, title=...)` where items are `{"label", "tone", "text"}`: lex.ui shows them
in a result dialog after the run, and records them with the outcome (`ui.outcome` gains the list). The one-time key
stays as built.

### B4 — One operation at a time on a page

`@ui.job(exclusive=True)` (also `@ui.action(exclusive=True)`): while it runs in a tab, every other lex.ui button and
menu entry of that page whose handler is an action or job is disabled with the reason "Please wait: {words} is
running." ({words} = the running handler's button words), and pressing one is refused on the server with the same
words. A "working" line naming the job appears under the page header after one second. Read-only parts (tables, loads,
links) stay usable. This is per tab and per page; `claim=`/`one_at_a_time=` (workspace) remain the cross-tab tool.

### B5 — Result lines

Any lex.ui action or job may `return ui.lines(ui.line("3 reminders sent.", tone="success"), ui.line("2 had no
address.", tone="warning"))` (or yield it as a step). Lines with tone success only become one toast; otherwise the
lines show under the button's section (or the page's action area) via `ui.lines_of(State.handler)`, which a page kind
places automatically below its actions for its own handlers. Lines belong to the visit: a new visit or a new run of the
handler replaces them. They are kept out of the stored state (as outcomes are).

### B6 — Latest run wins

`@ui.job(latest=True)`: starting the job again in the tab stops the running run (as Stop does) and discards its
results; only the newest run writes. Replaces hand-written sequence counters.

### B7 — A toast that runs a handler

`ui.toast("Moved to the archive.", action=ui.button("Undo", State.undo, row_id))`. The action runs as the button
would (permission, confirm). RFDS keeps an action toast open for 10 seconds.

### B8 — A "More" menu and sections revealed on demand

`ui.menu("More", [ui.button(...), ui.reveal("Corrections")])` renders RFDS's menu button; `ui.reveal(title)` shows the
page's `ui.section(title, hidden=True)` and scrolls to it; the section's close hides it again. The open/closed state
is lex.ui's own (per visit).

## 4. Tests

Cluster 1, next free letters. Each decision through public entry points: dialog open/check refused/submit/refuse in
dialog/cancel; confirm with ticks checked on the server; review body, skipped fold, note, results dialog and outcome;
exclusive disables other buttons with the words and refuses a direct event; lines (toast for success-only, otherwise
shown, replaced by a new run, not stored); latest-wins stops the older run and discards it; toast action runs the
handler with its row; menu and reveal.

## 5. Docs

docs_site content: let-people-act/buttons-and-links.md (confirm, menu, reveal), a dialogs section or page
(let-people-act/dialogs.md), steps-and-confirmations.md (review body/results), long-running-work/jobs.md (exclusive,
latest, lines).
