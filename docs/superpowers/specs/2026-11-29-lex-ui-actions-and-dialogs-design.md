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

### Review rulings (binding; R1-R13, they replace C7, C12, C16 where they differ)

- R1 (Critical 1, Important 5). A `ui.dialog` with `check=` and a `ui.confirm(acknowledge=)` are enforced on the
  server with one-time keys from `review.py`'s store: a key is issued when the dialog opens (`ui_dialog` after the
  check, `ui_ask` for a confirmation), and when the dialog is sent the server checks again -- `ui_dialog_submit`
  refuses unless the dialog is the open one, uses the values it holds (`ui_asking_args`), re-runs the check;
  `ui_confirm` counts the ticks -- then arms a key bound to the tab, the person, the handler and those values. The
  guarded handler (registered at build: `review.guard`) spends it as it starts: none is "This dialog is no longer
  current. Open it again." (a toast), a spent one is ignored silently. `ui_ask` refuses ids of `ui.dialog`s. A
  plain-string `confirm=` stays browser-only, as documented. A guarded handler runs only from its dialog, on
  every page. Every `ui.dialog` submit (also without a check) goes through `ui_dialog_submit`, with the held
  values. Replaces C7.
- R2 (Important 1). The exclusive refusal is checked again, atomically with the hold being taken and the run
  marked started, in the job's last lock block before it starts; the early check stays as a fast path. An action
  holds the tab's lock throughout: checked and taken at once.
- R3 (Important 2). Holds are kept per page: `_ui_exclusive = {page: {key, words, working}}`, in the refusal,
  `ui_open`, the release and the sweep. A run on page B never frees page A.
- R4 (Important 3). `_ui_lines_keys` (stored, keys only) drives the clears and the merge, so a clear reaches the
  browser after a stored round trip; the text is kept in the process's memory per tab (`runs._LINES`, at most
  2000 tabs), so writing one handler's lines keeps the others'.
- R5 (Important 4). No source inspection: every action/job button of a section, a page's actions and a form's
  submit get an inert lines slot, registered per page at build (`vocab.slot`); when the page the tab shows has no
  slot for a handler, its lines are toasts, one per line, tone kept. No line is lost. Replaces C16.
- R6 (M1). `latest=True` with `exclusive=True`, `limit=1` or `claim=` is refused at decoration, saying why (each
  keeps the newer run from starting, so it could never take over; any claim, not only a tab one, holds the second
  start). The running exclusive job pressed again is ignored silently, as a repeat; only other handlers get
  "Please wait".
- R7 (M2). Docs: `exclusive=` is a page guard for the person in front of it; `claim=` is the integrity guard.
- R8 (M3). The results dialog's restorer is drawn only while a result is shown.
- R9 (M4). Test 1.721 asserts exactly one dialog bound to the log dialog's open flag.
- R10 (M5). `ui.results`, `ui.lines`, `ui.line`, `ui.lines_of`, `ui.reveal` docstrings give the way out.
- R11 (M6). The `latest=True` docs example is a runnable demo.
- R12 (M7). Tests: the hold is released after a failing and after a stopped run.
- R13. Tests: batch 1fz, scenarios 1.1241-1.1247; each bypass test fails on the code before the fix (checked by
  reverting the source: 1.1241, 1.1242, 1.1243, 1.1244, 1.1245, 1.1246 fail; 1.1247, a minor, passed before).

### Re-review rulings (binding; S1-S6, they replace R5's shared "" bucket and R1's build-time guard)

- S1 (new Important 1). No shared bucket for parts without a route. Every page lex.ui builds registers in
  `_SLOTS` (an empty set too: `vocab.page_built`, from `Kind.build`); parts without a route (`ui.embed` in a raw
  page, `@ui.dashboard`) register nowhere, since lex.ui does not know the page holding them. `_lines_shown`
  toasts each line whenever the tab's page is unregistered or has no slot for the handler.
- S2 (new Important 2). Guards are registered at declaration: `ui.dialog(..., check=)` guards its submit (with
  its check), `ui.button(confirm=ui.confirm(acknowledge=...))` guards its handler. Plain uses are registered too:
  a `ui.button` (also with `ask=`), a `ui.form`'s `submit=`, a dialog without `check=`, a toast's `action=`.
  Whichever comes second is refused, saying to give it a handler of its own or open the same dialog /
  confirmation; two dialogs with different checks on one submit are refused; the same check or confirmation
  declared again is allowed. A guarded handler is never shared, whatever the build order.
- S3 (minor). Line text lives in the backend process's memory: documented in jobs.md and the `ui.lines` /
  `ui.lines_of` docstrings (a reconnect to another process can drop older lines; a clear always arrives).
- S4 (minor). Late hold re-check after a spent review key: chosen "tell in words" (the spend stays where it is).
  When the job's last check refuses or meets the holder itself after its review key was spent, the person is
  told "Please wait: {words} is running. Open the review again." (or "{words} is running. Open the review
  again."), instead of a silent ignore.
- S5 (minor). `ui.dialog`'s docstring and dialogs.md say the check runs on open and again on submit, so it must
  be safe to repeat; dialogs.md says the server holds the dialog's values.
- S6. Tests: batch 1ga, scenarios 1.1248-1.1250, each failing on the code before this fix. The docs' confirm demo
  drops its ticks (its handler is the plain demo's too) and shows the ticked form on a handler of its own; on
  this docs site (raw pages) a demo's lines are toasts.

### Final cross-family review rulings (binding; F1-F7, batch 1gx 1.1347-1.1350 and 1gy 1.1355-1.1356)

- F1 (I-1). Only a page's `ui.button` (or menu entry) opens a job's review. Every other place that runs a handler
  runs it straight, so a reviewed job (`@ui.job(confirm=ui.review(...))`) is refused where it is written, through
  one helper (`review.no_review_here` / `refuse_unreviewed`) with one sentence -- "<place> runs a reviewed job
  (`@ui.job(confirm=ui.review(...))`), and its review cannot open there." and what to write instead: a
  `ui.dialog(submit=)`, a `ui.form(submit=)`, `ui.toast(action=)`, `ui.toggle`, `ui.table(group_actions=)` (in
  `table_parts.checked`, at declaration) and a toolbar button with `needs=` (at build). A group action can never
  open a review with the table's token as its argument.
- F2 (I-3). A dialog's id (`ui.dialog`'s, a button's `confirm=`/`ask=` dialog, a job's review) is the page's or
  part's name, the kind and a SHA-1 digest of the route, the slot, and what it is as written (its button's words
  and values, its title or question, its handlers by module-qualified name; addresses stripped): the same in
  every process whatever order its pages are built in. Two different dialogs of one page with one digest get
  `-2`, `-3` in build order. A rows table's state class is named the same way (`RowsTable_<State>_<rows>_<digest
  of the table as declared>`), since Reflex and the table token find it by that name. File fields and queue
  tables were already keyed by their handler (checked, unchanged).
- F3 (M1). `review.arm_for` replaces an armed, unspent key for the same tab, person, job and call: a dialog with
  `check=` sent twice before its handler started runs the handler once.
- F4 (M2). A new visit (`ui_open`) closes an open review: nothing asked, its facts gone, its key cancelled (an
  opening still under way drops its key when it ends).
- F5 (M4). One wording for a busy refusal: "{name} is running. Try again when it has finished." for `limit=1`,
  a claim held in this tab and `exclusive=` (the refusal, the greyed button's reason and the working line);
  `limit=2`: "{name} is running 2 times. Try again when one has finished."; a claim held in another of the
  person's tabs keeps "... is running in another of your tabs. ..."; a reviewed job refused late: "{name} is
  running. Open the review again when it has finished."
- F6 (M9). A page built again forgets what its last build recorded -- its steps, the handlers its tables held, and
  now its dialogs and confirmations (`declare.forget_built`). The same holds for `part:main`-style parts: the
  project's `main()` dashboard built again forgets its last build first. A `ui.embed` and a model's dashboard hook
  forget nothing: their name is not theirs alone (two raw pages may embed parts under one name, and every model's
  hook may be called `dashboard`), so a rebuild cannot be told from another part -- and forgetting another part's
  held handler would hand that handler the table's token unchecked. The docs ask for a distinct `name=` per embed.
- F7 (M10). Review keys are capped by count (`review.MOST_KEYS`, 20,000; the oldest go first, expired ones too) and
  indexed by (tab, person): `spend_bound` and `arm_for` read only that person's keys in that tab.

### Final re-review rulings (binding; C-1, M-1, batch 1gx 1.1348 extended)

- C-1. F2's digests were not process-stable: `data.stable` wrote a function's constants as `repr(co_consts)` -- a
  set literal compiles to a `frozenset` constant whose order follows `PYTHONHASHSEED` -- and a bound method's
  owner as `id(...)`, an address; a dialog's id took `str()` of a `ui.confirm` whose body could hold a set. In
  production the browser then named a table state (or a dialog) the backend lacked. Now `data.stable` encodes
  every value the same way in every process: a code object as its place, bytecode, names and its constants each
  encoded by `stable` (sets and frozensets sorted by their encoding, nested code as code); a bound method by its
  owner's module and class; an object with `__lex_stable__()` by what it says (`Build`: where it builds, never
  what it has collected); anything else by its text with addresses removed. `parts.digest`/`dialog_id` digest
  `stable(...)` of what they are given (a button's `confirm=` is passed as written, not as `str()`).
- M-1. Two different `ui.dialog`s behind the same words on one page (two `ui.button("About", opens=...)` over two
  `ui.dialog("About", ...)`) shared one id, so one opened the other. Within one build a clash is compared on (the
  text, the declared dialog): another declared dialog gets `-2`, `-3` in build order, the same in every process.

### Final review fix B3 rulings (binding; T1-T5, batch 1hm 1.1453-1.1461)

- T1. A refusal is decided by the run's outcome kind, never by its words. `handlers.Outcome` never carries an empty
  sentence: a refusal without a message says its title (and the title is dropped, so it is said once), and one
  without either says lex-app's standard sentence, "This cannot be done." (`lex.ui.refused`). So `ui.Refuse("")`
  no longer crashes the toast, and every reader of the outcome's text shows words.
- T2. A dialog's check is run by `handlers.run_check(state, check, args)`: the dialog opens (and its submit runs) only
  when the check's body ran and ended `done`, recorded by the action's own run (a per-call `ContextVar`), never read
  back from `ui_failed`. Stricter than the plan's "not refused": a check that ran nothing (a second press ignored)
  has not passed. The check's events are sent once it has ended (it is a short action).
- T3. `runs.mark_finished(error=)` takes the run's `Outcome`; a job refused before it started and a failed load mark
  their failure by the outcome's presence, not by `if message`. Same flaw elsewhere, fixed the same way: a file drop's
  refusal (`uploads._refusal`) is `None` when the person may drop, never `""`; a queue row's refusal and a full area
  say `handlers.said(refusal)`.
- T4. `ui.confirm(acknowledge=)` is accepted only on an `@ui.action` or `@ui.job` handler: `ui.button` (and
  `ui.asks` and `ui.queue_table`, which go through it) raises `TypeError` for an `@ui.custom`, a raw `@rx.event` or
  a bound call (`State.close(3)`), naming a plain `confirm=` or a lex.ui handler; `_acknowledged` refuses the build
  too, for a button made otherwise.
- T5. A state value the server reads with `getattr` is accepted only when it is exactly one field or computed var
  (`parts.state_field`: its own Var's text equals the given one, of the accepted type). Applied to `ui.step(locked=)`
  (text) and `done=` (yes/no; read only in the browser, refused the same way for one rule), to `ui.field(options=)`
  from the state (an `rx.cond`, an item of a dict or a slice made the server check against the whole first field),
  and to the page title `ui.frame(opened=)` hands on (`""` for an expression, not refused: the browser shows it
  correctly and the server only reports it).
- T6 (round 1, N1). A file field's `check(name, head)` takes the file only when it returns `None`. A returned
  sentence (also `""`), a returned or raised `ui.Refuse` (with words or without) refuses it, said by
  `handlers.said` or the standard sentence; a raised refusal is no longer logged as a failed check.
- T7 (round 1, N2). A dialog's check decides in its own body. A check whose body hands on to another state's handler
  cannot be known to pass before the dialog opens (the handler runs as the next event), and a return value cannot be
  refused at build: `run_check` treats it as not passed, drops its hand-ons, tells the person the standard refusal and
  logs an error naming the check and the handler. lex.ui's own table re-reads after a check are not hand-ons.
- T8 (round 1, N3). Batch 1hn 1.1462-1.1464 pins the outcome decisions: reverting `ui_dialog` to the `ui_failed` text
  test fails 1.1463/1.1464, a text-decided file check fails 1.1462. `uploads._refusal`'s `None` vs `""` is equivalent
  to the old truthiness under T1's invariant (an outcome is never wordless), so no test can tell those two apart.

### Final review fix B5 rulings (binding; K1-K9, batch 1hq 1.1478-1.1493)

- K1. **One way to compute the call a one-time key is bound to** (`review.call_of`): the handler's values bound to its
  parameters by name, its first parameter left out by position (whatever it is called), the parameters not given at
  their defaults; `convert=True` converts each given value to its hint as Reflex converts an event (all or nothing,
  as Reflex does). Both sides of every key use it: a review (`jobparts.review_call`, opening and the job's start), a
  dialog's or confirmation's guarded handler (`state._guarded_call`, `handlers._spend_guard`). A table's values are
  bound as `table_actions.given` returns them (unconverted, `view` included), a page button's values converted as
  Reflex will convert them on the way to the job. Replaces `review.bound_call`/`named_args` and `jobparts._call_of`.
- K2. **A review's summary is called the way the job is**: a page button's values in order, a table's values by name
  (`keys=`/`key=`/`group=`, `view=`). This changes G-1 and H-4 ("the summary takes the job's parameters
  positionally, in the job's order"): a summary that named a table's values otherwise is renamed. Keys stay text
  whatever the hint (tables.md says so); no hint is refused at build.
- K3. **A reviewed start refused before its key is spent ends the review**: `review_pending` is set before the first
  refusal, so any refusal (busy, locked step, denied, the page's hold, a changed selection) ends the key and the
  snapshot. A Confirm for a run already going with the same values (`runs.claim` finds it) and a Confirm while any
  exclusive run holds the page are told ("... is running. Open the review again when it has finished.") instead of
  being ignored; the same, spent key again is still a second press, ignored silently. `ReviewView.open` ends a key it
  issued when a later step fails.
- K4. **A table's action is claimed once the table gave its rows**: another selection while a run goes is another
  run (one run per set of arguments, as for any job); the same rows again are a repeat. The plan's "second press with
  another selection -> told" is read this way: the press is no longer swallowed as a repeat of the token -- it runs.
  A start that never claimed releases nothing (a repeat no longer touches the running run's claim).
- K5. **Key lives**: a review's key 15 minutes from opening (`KEY_SECONDS`, now tested at 14:59/15:01); an armed key
  30 seconds from arming (`ARMED_SECONDS`): Confirm's key at the job's first look (`review.check`; the spend in the
  same start may follow a claim's `wait=`), a dialog's armed key at its spend. A held-back handed-on event can no
  longer run the job once the checks may have changed.
- K6. **Key cap per person before the process cap** (`MOST_KEYS_PER_PERSON` = 500, over all the person's tabs; their
  own oldest go first). Per person, not per (tab, person) as the plan said: the tab is the browser's token, so a
  person can make up tabs; per person is the bound that keeps one person from pushing out another's keys.
- K7. `review.arm` with another person's key or another tab's is refused (it was; now tested, S2-10d).
- K8. **Only an action the table holds is given `view`**: a toolbar button without `needs=` or a row's button whose
  handler takes `view` stops the build (`table_parts.view_only_when_held`), naming `needs=` and group actions as the
  way. Holding plain buttons as a `view` kind was not done (it would make them "refused elsewhere").
- K9. **What a run was handed is released however it ends**: `uploads._SENT` is keyed by the job's start, and a start
  refused after its form handed it files ends them (`uploads.ended(run=)`), so Remove and a new visit delete them; one
  run's success never releases another's files. A `ui.export` job's file handed over before its run failed or
  stopped is removed (it is never offered). `_drive` forgets its reporter in an inner `finally`, also when cancelled
  while it waits for the body's cleanup.
- K10 (round 1, N1). A run keeps the review key it started with (`runs.Run.review`): a reviewed start that finds the
  run of its call going with its own key is that start sent twice (a replay) and is ignored, so it never ends the key
  the first start is about to spend.
- K11 (round 1, N2). A refusal because the job's own run goes (a reviewed repeat, the job itself holding the page) is
  a toast only: it is not written to `ui_failed`, where it would outlive that run's success.
- K12 (round 1, N5, ruling on the second press). A plain toolbar or row button whose own values reach `view`'s place
  passes it itself and builds; only a button that would need lex.ui to supply `view` is refused. Two runs of one
  table job with other rows are kept (K4): they share the toolbar's bar, and Stop stops both (tables.md says so).

### Final review fix B10 rulings (binding; W1-W8, batch 1hy 1.1551-1.1560)

- W1. **Rule: a button sends its handler the values written after it and nothing of the browser's click.** Reflex
  hands a clicked button's pointer event to every parameter its event leaves out -- also for an `EventSpec` that
  already carries values (`EventSpec.add_args`), and it type-checks those parameters against the pointer event
  (a hint `fmt: str = "csv"` did not build). The plan's fix (`Button.click` always returns `handler(*args)`) was
  verified not to be enough. `vocab.pressed(events)` hands a button's `on_click` a function taking nothing that
  returns the events (Reflex calls it and adds nothing): `Button._render` and a `confirm=` dialog's confirm button
  use it. A menu entry's `on_select` (Radix: no arguments) keeps the plain events, which RFDS's `rx.cond` greying
  needs. `Button.click` returns `handler(*args)` for a handler (so a parameter left out gets its server default).
  **Downstream (changes how handlers receive arguments):** before, `ui.button("Export", State.export)` with
  `def export(self, fmt="csv")` ran with `fmt={"button": 0, "client_x": ...}`; now with `"csv"`. A handler that
  relied on the click (never documented) gets its default.
- W2. A parameter without a default that the button does not give (or more values than parameters) is refused at
  build, naming the handler's parameters (`Button.takes_values`); skipped for a table's own buttons (`needs=`, group
  actions: the table gives `keys`/`view`), `ask=` (the dialog's `values` follows; `_receiver` checks it) and a
  queue's Start (given `""`).
- W3. A dialog's `check=` is bound to the button's values at build (`dialogs._check_takes`), as `_receiver` binds the
  submit's: a check taking no value opened with a key, or the reverse, stops the page. `opens=` with an
  `EventHandler` or `EventSpec` among the values is refused by `ui.button` itself ("leave the handler out").
- W4. A form's or dialog's action holds what its body sends (`ui.goto`, toasts) until `forms.done` and yields it then:
  the browser receives the `ui_sent` bump before the redirect, so RFDS's guard is clean before it is asked (the
  plan's "one update" cannot be had: Reflex 0.9's event processor emits a handler's delta and its events as separate
  updates, in the order they happen; the order is what the test pins). A job
  submit's final events are held until its `forms.done` too (another place: a `stop_on_leave` job behind
  `guard=True` was asked "Leave without sending?" the same way; a job without `stop_on_leave` was already clean at
  `forms.accepted`). A failed body's held events are sent before its refusal, in their order.
- W5. **A dialog drawn once for a looped button uses no item's words** (plan: refuse, not per-item dialogs). `Build.loop`
  holds the loop variables in scope (`ui.each`'s item, a table's or card's row in `row_actions`); `forms.own_words`
  refuses a `confirm=`/`ask=` dialog, a `ui.confirm(acknowledge=)` dialog and a reviewed job's review dialog whose
  rendered text names one ("give the button fixed words"). Checked on the rendered dialog, so a label, a question,
  a `ui.confirm` body and a field's start value are all caught, and a state value in a loop is not.
- W6. Other places Reflex's payload could reach a handler, checked: a menu entry (no arguments), a toast's action
  (sonner: no arguments), a card's switch and a form's submit (a function given the value), lex.ui's own internal
  events (all parameters given) -- sound. Leaked before W1: a row's button with values and an optional parameter
  after them, a `needs=` button (`view`/later parameters got the click), a bound call (`State.purge(3)`), and the
  `confirm=` dialog's confirm button (the same `on_confirm` list) -- all through `pressed` now.
- W7. A looped button's fixed words are documented in steps-and-confirmations.md, `ui.each` and `ui.button`; the
  handler's arguments with a before/after in buttons-and-links.md ("What the handler receives"); the check's values
  in dialogs.md.
- W8. A guard's "sent" is documented in forms.md (a handler sending the person on counts as sent first).

### Final review fix B10, round 1 (binding; W9-W13, batch 1ib 1.1577-1.1581)

- W9. **A guarded form's navigation waits for the page's new snapshot** (review I-1; replaces W4's server order for
  guarded forms). The browser applies `_redirect` in the same task it receives it, before React has drawn the
  "sent" mark and RFDS's guard re-took its snapshot, so the server order alone could still ask "Leave without
  sending?" (or let `blocker.reset()` drop the navigation). The guard's own state is RFDS's (vendored) and cannot
  be set from outside in the same task, so the fix is on the event path: the run keeps the navigation server-side
  (`State._ui_going`) and ends with a `_call_script` that waits two animation frames and calls back `State.ui_go`,
  which hands the navigation out once. The browser names nothing (a tab cannot send itself elsewhere this way). An
  unguarded form's navigation goes at once, after its mark (`forms.GUARDED`, filled by `_guard` at build).
- W10. Only a navigation is held (review m-3): a form's toasts and downloads yielded partway reach the browser when
  yielded.
- W11. A table's `expand=` details are a loop like `row_actions` (review I-2): `_parts` draws them with the row in
  `Build.loop`, so a dialog using the row's words is refused at build.
- W12. The loop refusal names a button whose label is a Var by where its label comes from and its handler
  (review m-1), never the Var's raw text.
- W13. A button's values bind as Reflex binds them (review m-2): in order to the named parameters, keyword-only ones
  included; a `*args` handler given values is refused (Reflex hands it one value under its name and the call fails).
