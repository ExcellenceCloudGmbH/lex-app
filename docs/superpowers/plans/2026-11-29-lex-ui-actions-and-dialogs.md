# lex.ui family B — actions and dialogs — plan

**Spec:** `docs/superpowers/specs/2026-11-29-lex-ui-actions-and-dialogs-design.md` (B1-B8).
**Branch:** `feat/reflex-ui-lifecycle` (family A is built here; its parts are reused).
**Tests:** cluster 1, letters 1fr-1fy, scenarios from 1.1213; `lex/test_project/tests/init/`; every scenario runs
through `ui.testing.Harness`/`run` or a page build, no browser.

Every task is test-first: the batch's test file is written, run red, then the code, then green. Code that does not use
a new option keeps its behaviour; the whole cluster is run at the end.

## Task 1 — B1 `ui.dialog` and `ui.button(opens=)` (batch 1fr)

- `lex/lex_app/reflex/ui/pages/forms.py`: `Dialog` (declaration, not a slot part) and `dialog_of()`; `opened()` builds
  the dialog once per page and button as written (as `dialog()` builds an `ask=` dialog), registers its fields for the
  submit handler (`Receives(dialog=True)`) and its id -> check/submit on the server.
- `lex/lex_app/reflex/ui/state.py`: `ui_dialog(dialog, args)` runs the check action on the server (driving its own
  wrapper, so `requires=`, refusals and the toast are the action's), then opens through `ui_asking`/`ui_asking_args`.
- `lex/lex_app/reflex/ui/pages/vocab.py`: `Button.opens`, values after the label go to the dialog with `opens=`.
- Fields start from `value=`; an `on_mount` inside the dialog puts each field back to it once the dialog opened, so a
  value the check just set is the one shown.
- Tests: open without check; check refuses (toast, closed); check fills a state value and the dialog opens on the
  row's values; submit checked as a form and receives `values`; `ui.Refuse` inside the dialog; success closes; Cancel
  (`ui_ask_close`); information dialog; misdeclarations refused.

## Task 2 — B2 `ui.confirm` (batch 1fs)

- `lex/lex_app/reflex/ui/pages/vocab.py`: `Confirm`, `confirm()`; `button(confirm=)` takes a string or `ui.confirm`.
- `lex/lex_app/reflex/ui/pages/forms.py`: `dialog()` draws the body, "This cannot be undone." and the danger tone; with
  `acknowledge=` the boxes are a form sent to `State.ui_confirm`, which counts the ticks on the server and only then
  hands on the button's handler with the values held for the open dialog.
- Tests: plain string unchanged; body parts and irreversible line drawn; ticks missing -> handler not run, dialog open;
  all ticked -> runs once with the row's values; a confirm of another dialog is ignored; wrong arguments refused.

## Task 3 — B3 richer `ui.review`, `ui.results` (batch 1ft)

- `review.py`: `summary(*parts, value=, skipped=)`, `review(note=ui.field(...))`; the key keeps the note armed with it.
- `jobparts.py`: `ReviewView` holds the summary's parts as data (`items`, `skipped`, `note`), never stored;
  `review_dialog` draws them (facts, texts, notes, messages, stats), the closed "Show the N skipped" fold and the note.
- `results.py`: `Results`, `results(items, title=)`; `handlers.py`: a job's or action's `ui.results` opens
  `ResultsView` (never stored) and is recorded on the outcome (`workspace.Ending.items`); `ui.outcome` lists them.
- Tests: body parts shown and never stored; skipped fold; note required and handed as `note=` from the key, not from
  the browser; results dialog after the run; recorded with the outcome and shown by `ui.outcome`; `facts` keep working.

## Task 4 — B4 `exclusive=True` (batch 1fu)

- `handlers.py`: `action(exclusive=)`, `job(exclusive=)`; a run takes the tab's exclusive mark (key, words, page)
  under the lock; any other action or job pressed on that page meanwhile is refused "Please wait: {words} is
  running."; after one second the mark says "working" (the driver's slow mark, as family A's loads).
- `state.py`: `ui_exclusive` (what the page shows) and `_ui_exclusive` (the record); `ui_open` shows it only on its page.
- `vocab.py`/`kinds.py`/`forms.py`: on a page that holds an exclusive handler, every action/job button, menu entry and
  dialog submit is disabled with the reason; the working line sits under the page header. Pages without one are built
  as before.
- Tests: mark set and cleared; another job, an action, a dialog submit refused in words; the job's own repeat ignored;
  working after 1 s, not before; another page not blocked; disabled reasons in the built page; nothing added without.

## Task 5 — B5 `ui.lines` (batch 1fv)

- `results.py`: `Line`, `line()`, `Lines`, `lines()`; `vocab.py`: `lines_of(handler)` part.
- `handlers.py`: success-only lines become one toast; others go to `State.ui_lines[key]` (dropped from the stored
  state, as `ui_matches`); a new run of the handler clears them; `ui_open` clears them for a new visit.
- `kinds.py`: a section shows the lines of its buttons' handlers at its top; a record/list/form page those of its
  actions.
- Tests: toast for success only; lines kept, replaced by a new run, cleared by a new visit, absent from `__getstate__`;
  a yielded `ui.lines` from a job; placed automatically; `ui.lines_of` refuses a non-handler.

## Task 6 — B6 `latest=True` (batch 1fw)

- `runs.py`: `Run.superseded`, `supersede(token, key)`; `handlers.py`: a start of a `latest=True` job supersedes the
  running ones; a superseded run writes nothing more, toasts nothing, records no ending.
- Tests: second start stops the first at its next yield; only the newest's fields, toast and ending land; same
  arguments restart (not ignored); without `latest=` a repeat is still ignored.

## Task 7 — B7 `ui.toast(action=)` (batch 1fx)

- `results.py`: `toast(action=ui.button(...))` checked when created (a handler; no `to=`, `confirm=`, `ask=`,
  `opens=`; not with `link=`); `to_events` gives RFDS's `ToastAction` with the handler's event and its values.
- Tests: the toast carries the button's words and the handler's event with the row's value; the handler then runs
  (its `requires=` enforced); refusals.

## Task 8 — B8 `ui.menu`, `ui.reveal`, `ui.section(hidden=True)` (batch 1fy)

- `vocab.py`: `Menu`, `menu()`, `Reveal`, `reveal()`; `kinds.py`: `section(hidden=)`, the Close in its heading;
  `state.py`: `ui_revealed` (per visit), `ui_reveal`, `ui_conceal`.
- Tests: menu entries (buttons, links, reveal) built in RFDS's menu; reveal shows the section and scrolls to it; close
  hides it; a new visit hides it; a record page's section refuses `hidden=`; a menu in page actions refused.

## Task 9 — exports, docs, test plan

- `lex/ui.py`: export `confirm`, `dialog`, `line`, `lines`, `lines_of`, `menu`, `results`, `reveal` (sorted; table rows
  within the docstring's width); `docs_site/docs_site/reference.py` groups.
- Docs: `let-people-act/dialogs.md` (new, in nav), `buttons-and-links.md` (confirm, menu, reveal, toast action),
  `steps-and-confirmations.md` (review body, results), `long-running-work/jobs.md` (exclusive, latest, lines).
- Test plan: `allocation.yaml`, `batches.md`, `cluster.md`; dashboard regenerated.
- Spec decisions refined in the spec's section 3 and one roadmap log line; report in `.superpowers/goal/B-report.md`.
