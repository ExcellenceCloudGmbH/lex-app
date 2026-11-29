# lex.ui family D — forms and steps — plan

**Spec:** `docs/superpowers/specs/2026-11-29-lex-ui-forms-and-steps-design.md` (D-1..D-6; refinements go to its
section 4 and one roadmap log line).
**Branch:** `feat/reflex-ui-lifecycle` (families A and B and `ui.workspace` are built here; their parts are reused).
**Tests:** cluster 1, letters 1gb-1gh, scenarios from 1.1251; `lex/test_project/tests/init/`; every scenario runs
through `ui.testing.Harness`/`run`, Reflex's own upload route, or a page build. No browser, no `reflex run`.

Every task is test-first: the batch's test file is written and run red, then the code, then green. A form, field,
wizard or page without the new options is built and behaves exactly as before; the whole cluster runs at the end.

## Task 1 — D-1 the file field (batch 1gb) and `ui.preview` (batch 1gc)

- `lex/lex_app/reflex/ui/uploads.py` (new): the file fields the pages declared (id -> accept, limits, check, the
  workspace), the staging of one upload into the field's area (the form's `workspace=`, else lex.ui's own per-tab
  forms area, declared on first use), the files a field holds (in the area, process memory only), Remove, what a
  submit takes, what a new visit or a success clears.
- `lex/lex_app/reflex/ui/workspace.py`: `StagedFile.stored` (the name on disk; a field's upload never takes the
  project's own names), an inline, owner-only preview route next to the download route.
- `lex/lex_app/reflex/ui/state.py`: `ui_upload` (Reflex's chunked upload, a background event: the chunks never reach
  Reflex's upload folder), `ui_upload_remove`; `ui_uploads` (data, never stored); a new visit clears unsent files.
- `lex/lex_app/reflex/ui/forms.py`: the `file` kind; `check()` reads the field's files on the server, never the browser.
- `lex/lex_app/reflex/ui/pages/forms.py`: `ui.field(kind="file", accept=, max_mb=, max_files=, check=)`, RFDS's
  `file_upload` drop zone with `on_drop=` the chunked upload, a progress bar, the staged files with Remove;
  `ui.form(workspace=)`.
- `lex/lex_app/reflex/ui/pages/vocab.py`: `ui.preview(State.file)` (PDF or image inline, through the route).
- `lex/lex_app/reflex/ui/testing.py`: `Harness.upload(...)` drives Reflex's real upload route.
- Tests: upload staged (not in Reflex's folder), progress wired, handler gets a `StagedFile` / a list, too large /
  wrong kind / too many / check refuses, Remove, cleared on success, kept on a refusal, cleared on a new visit, an
  upload of a gone visit refused, another user's tab sees nothing; preview served inline to the owner only.

## Task 2 — D-2 `ui.repeat` (batch 1gd)

- `pages/forms.py`: `Repeat` part (fields, `min=`, `max=`, `add_label=`, `grow=`); rows drawn up to a fixed number,
  shown by a list held in the browser; Add, Remove; `grow=True` adds a row as the last is typed into.
- `forms.py`: `Expect(kind="repeat")` checks every row's fields like any field, skips rows left empty, counts rows
  against `min`/`max`; the handler gets a list of dicts; messages at the row's field.

## Task 3 — D-3 fields that depend on another (batch 1ge)

- `visible_when=("reason", "other")` (a value or a list): drawn in the browser from the other field's held value;
  on the server a hidden field's value is dropped and its `required=` not asked.
- A searched choice's `@ui.rows` may take `values`: the form's current held values are sent with the search, checked
  as the form checks them; the field searches again (and empties) when they change.

## Task 4 — D-4 choose or add new (batch 1gf)

- `allow_new=True` on a choice: RFDS's combobox with `allow_custom`; the handler gets `{"value": ..., "new": bool}`.

## Task 5 — D-5 dates and the unsaved-changes guard (batch 1gg)

- `kind="date"`/`"datetime"` exist; checked unchanged. `ui.form(guard=True)`: RFDS's unsaved-changes guard on the
  form (reload, tab close, in-app navigation including a step change); clean again after a successful submit.

## Task 6 — D-6 steps on a page (batch 1gh)

- `pages/steps.py` (new): `ui.steps([...], query="step", bar=)`, `ui.step(title, body=[...], done=, locked=)` (the
  same `ui.step` name: `body=` makes a page step, `fields=` a wizard step; a mix refused), `ui.next_bar(sentence,
  button)` (RFDS's sticky `form_actions`).
- `state.py`: `ui_steps` (the open step per steps part), `ui_step_open` (a click: refused while locked, the address
  follows); `ui_open` treats a change of only the step parameter as a step change, not a new visit, and refuses a
  locked step there too.

## Task 7 — exports, docs, test plan

- `lex/ui.py`: `preview`, `repeat`, `steps`, `next_bar` (sorted `__all__`, docstring rows <= 110 chars); test_1cm.
- Docs site: forms.md (file, repeat, depends, allow_new, dates, guard), steps-and-confirmations.md (page steps, bar),
  workspace.md (a form's files), dialogs.md (B's two notes); runnable examples; reference groups.
- allocation.yaml, batches.md, cluster.md; dashboard rebuilt; report.
