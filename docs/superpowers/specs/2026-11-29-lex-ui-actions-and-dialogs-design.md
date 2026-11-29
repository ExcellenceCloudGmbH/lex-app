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

## 6. Refinements made while building (C1-C22)

Each refines a decision of section 3 against the code; the roadmap's decision log has one line for them.

**B1 — `ui.dialog`.**
- C1. `ui.dialog(...)` returns a declaration (`pages/dialogs.py`), not a slot part: it is placed by the button
  that opens it, once per page and button as written, beside the page (as `ask=` dialogs are).
- C2. With `opens=`, the values after the label are the dialog's: `ui.button("Edit", row["id"], opens=EDIT)`. The
  check and the submit receive them; the submit then receives `values`.
- C3. `State.ui_dialog(dialog, args)` runs the check by driving the check action's own wrapper on the server
  (its `requires=`, its refusal as a toast, its `ui.failed`), then opens through `ui_asking`/`ui_asking_args` --
  the mechanics of `confirm=`/`ask=`, no parallel ones. The browser names only the dialog's id.
- C4. Fields start from `value=` as the state holds it when the dialog opens: the dialog's content puts each
  field back to it when it mounts (Radix mounts it on open), so a value the check just set is shown; the
  click-time reset of `ask=` dialogs stays too.
- C5. A dialog with `submit=` and no fields is refused (a question before a handler is `confirm=`); its body
  refuses buttons, menus and reveals (its buttons are its submit and Cancel); `submit_label` defaults to the
  handler's name, as a form's submit.

**B2 — `ui.confirm`.**
- C6. RFDS has no "cannot be undone" line: lex.ui writes "This cannot be undone." (translated) and gives the
  danger tone, on any button.
- C7. With `acknowledge=`, the boxes are a form sent to `State.ui_confirm`, which counts the ticks on the server
  and only then hands on the button's handler with the values held for the open dialog. It stays the button's
  question: the handler's own event sent straight still runs it; the write the server must guard is a job with
  `ui.review`. `acknowledge=` together with `ask=` is refused (one form per dialog).

**B3 — richer `ui.review`, `ui.results`.**
- C8. A summary returns any value part worked out on the server (fact, text, note, message, a list given to
  messages, stat), never a state value: facts first as one list (unchanged), then the other parts in order;
  `skipped=` behind a closed "Show the N skipped" (RFDS's collapsible section). All of it is never stored.
- C9. `note=` is kept with the review's key when Confirm arrives (checked there when `required=True`) and handed
  to the job as `note=`; a `note` sent with the job's event is dropped. The body must take `note`.
- C10. `ui.results` may end any action or job, not only a reviewed one. Its dialog sits in lex-app's chrome, once
  per page (as the calculation-log dialog), so a `ui.embed` in a raw page outside the frame shows none. With
  `workspace=` the items are recorded with the outcome (`Ending.items`; `as_dict()` carries `items` only when
  there are some) and `ui.outcome` lists them. A load returning `ui.results` fails, saying so.
- C11. Results and lines take the handler tones (info, success, warning, error); error is drawn as RFDS's danger.

**B4 — `exclusive=True`.**
- C12. The page held is the tab's page when the run started; `ui_exclusive` shows the hold on that page only
  (`ui_open`), so the tab's other pages are free. While held, any lex.ui action or job pressed there is refused
  in words as a toast (also a form's or a dialog's submit: it is about the press). Loads, tables, links and Stop
  stay usable. A mark whose process is gone is cleared by `runs.sweep`.
- C13. A page is built with the "Please wait" reasons only when it holds an exclusive handler (found from its
  parts, a table's row actions asked for one row); every other page is built as before. The exclusive handler's
  own buttons are not greyed by it; a form page's submit is greyed with the others.
- C14. The working line is timed on the server: the driver's slow mark after one second (family A's mechanism
  for loads). It sits in a record page's header, above a form, above a list's table; parts in a raw page
  (`ui.embed`) show the greyed buttons, not the line.

**B5 — `ui.lines`.**
- C15. Success-only lines are one toast joining their sentences. Other lines are kept in `ui_lines` (dropped from
  the stored state, as `ui_matches`), replaced at the handler's next start and dropped by a new visit. A load's
  lines are toasts.
- C16. A page places lines only for handlers whose body says `ui.lines` (read from the code): at the top of the
  section holding the button, under a record's header, above a list's table, under a form. Other pages are built
  as before; a helper's lines, a table's row actions and `ui.each` take `ui.lines_of`.

**B6 — `latest=True`.**
- C17. Each run of a `latest=True` job claims its own place, so a restart with the same values is not ignored;
  a run that starts (after every refusal) supersedes the others, which stop at their next yield and write
  nothing more -- fields, toast, lines, outcome, `on_end`. A body that never yields runs to its end and is
  discarded.

**B7 — toast action.**
- C18. A toast's button runs a handler only, as its button would (requires, refusals, its values); `to=`,
  `confirm=`, `ask=`, `opens=`, `visible=` and `disabled=` are refused there, and a toast takes `link=` or
  `action=`.

**B8 — menus and hidden sections.**
- C19. `ui.menu` sits in a section and a section's `actions=`; a page's `actions=` (which RFDS already folds into
  "More actions") and a row's actions refuse it. `ui.reveal` is a button or a menu entry, also in a page's
  actions.
- C20. A hidden section needs a fixed title and is not also collapsed; a record page and tabs, which list their
  sections, refuse it. The ids shown are `ui_revealed` (at most 50, cleared by a new visit); the reveal's event
  returns the scroll, after the section is drawn.

**Docs.**
- C21. The review's body, note and `ui.results` are documented where `ui.review` is (job-options), with pointers
  from steps-and-confirmations; dialogs have a page of their own (let-people-act/dialogs).
- C22. Tests: batches 1fr-1fy, scenarios 1.1213-1.1240, in letter order.
