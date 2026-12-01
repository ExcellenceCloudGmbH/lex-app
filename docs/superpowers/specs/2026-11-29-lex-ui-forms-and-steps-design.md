# lex.ui family D — forms and steps — design

**Date:** 2026-11-29
**Status:** Decided by the controller under the goal "make your own decisions"; the implementer refines against the code
and records every change here and in the roadmap's decision log.
**Builds on:** families A and B (same branch); `ui.workspace` (staged files).

## 1. Purpose

A form takes any input a tool needs — files, repeating rows, fields that depend on each other, a value chosen or newly
typed — and a tool page can walk the person through steps, without hand-written upload handlers, staging, step
counters or guards.

## 2. Decisions

### D-1 — A file field

`ui.field("statement", kind="file", accept=[".pdf"], max_mb=20, max_files=1, check=check_pdf)`. The browser sends the
file in chunks (Reflex's chunked upload); lex.ui stages it into a workspace area of the form's state — the form's
`workspace=` if given, else lex.ui's own per-tab area for forms — never into Reflex's public upload folder. The field
shows RFDS's drop zone, a progress bar while it arrives, the staged files with Remove, and each problem in words
(too large, wrong kind, too many, `check` refused). `check(name, head: bytes) -> str | None` returns a sentence to refuse
(e.g. a PDF signature check). The submit handler receives `values["statement"]` as a `ui.StagedFile` (a list when
`max_files` > 1). A new visit or a submitted form clears them. `ui.preview(file)` shows a staged PDF or image inline
through the owner-only download route (inline disposition).

### D-2 — Repeating rows

`ui.repeat("holders", [ui.field("name"), ui.field("share", kind="number")], min=1, max=None, add_label="Add a
holder")`. The person adds and removes rows; with `grow=True` a new empty row appears when the last is typed into.
The handler receives `values["holders"]` as a list of dicts. Each row's fields are checked like any field.

### D-3 — Fields that depend on another field

`ui.field("other_reason", visible_when=("reason", "other"))` shows a field only while another field has that value
(decided in the browser, also checked on the server: a hidden field's value is dropped). `options=` of a field may be a
`@ui.rows` handler that reads `self.values` (the form's current values) so a choice narrows another.

### D-4 — Choose or add new

`ui.field("company", options=State.companies, allow_new=True)`: the person picks a match or keeps what they typed; the
handler receives `{"value": ..., "new": bool}`.

### D-5 — Dates, help, and the unsaved-changes guard

`kind="date"` (and `"datetime"`) on `ui.field` with RFDS's date input, returned as `date`/`datetime`. `help=` from
family A. `ui.form(guard=True)`: leaving the page with unsent changes asks "Leave without sending?" (the browser's
leave prompt and lex-app's in-app navigation).

### D-6 — Steps on a tool page

`ui.steps([ui.step("Choose the plan", body=[...], done=State.plan_done), ui.step("Review", body=[...],
locked=State.why_review_locked)], query="step", bar=ui.next_bar(State.next_sentence, ui.button(...)))`. The step list
shows each step's done mark and a locked step's reason; only the open step's body is shown; the open step is kept in
the address (`?step=`); a locked step cannot be opened (checked on the server too). `bar=` is RFDS's sticky action bar
at the page's bottom: one sentence and one primary button, both from the state. Distinct from a form wizard's
`ui.step` fields, which stay as they are (the same `ui.step` name takes `body=` for page steps and fields for wizard
steps; a mix is refused at build).

## 3. Tests and docs

Cluster 1, next free letters; each decision through public entry points (uploads through Reflex's upload handler
with a test client or the Harness's upload path). Docs: let-people-act/forms.md (file, repeat, depends, allow_new,
date, guard), steps-and-confirmations.md (page steps and bar).

## 4. As built — refinements E1-E17 (2026-11-29)

Recorded as the build met the code; the roadmap's decision log line 15 points here.

- **E1 (D-1) Chunked upload, never Reflex's folder.** The drop zone's `on_drop` is Reflex's
  `rx.upload_files_chunk` to `State.ui_upload`, a background event taking an `UploadChunkIterator`; each chunk is
  written straight into the area (`Area.begin` -> `Staging.write/commit`). Reflex mounts its upload route once an
  upload is used, but lex.ui puts nothing in its public folder (tested with the folder pointed at an empty one).
- **E2 Stored under lex.ui's own name.** `StagedFile.stored` is the file's name in the area (`lex-upload-<hex>`);
  `name` stays the person's. An upload never takes or replaces a file the project staged. `StagedFile.open()` and
  `.read()` read a file wherever it is (a handler does not know lex.ui's own area).
- **E3 Where.** `ui.form(workspace=)` (new) names the area; without it lex.ui's workspace `lex.ui.forms` is declared
  on first use (30 idle minutes, 8 hours, at least 200 MB and at least the largest field). Fields of `ui.dialog` and
  `ask=` use lex.ui's own area.
- **E4 Owner-bound, in memory.** What a field holds is kept in this process by (area, field); the browser gets names
  and sizes (`ui_uploads`, never stored; `_ui_upload_fields` stores the ids only). The area is the tab's and the
  signed-in person's: another person on the tab sees and sends nothing; the submit takes the server's files, never
  what the browser sends under the field's key.
- **E5 A drop belongs to its visit.** The upload carries `State.ui_visit`; one not for the current visit stages
  nothing; one that ends after the page was opened again is deleted. A new visit deletes what fields still hold.
- **E6 Refusals are per drop.** The first problem stops reading (Reflex answers the request with 400) and nothing of
  the drop is kept; the sentence is at the field (`ui_invalid`): not a kind it takes, larger than N MB, empty, one
  file / at most N files, the check's own sentence, or "could not be checked" when the check raises (logged).
  `check(name, head)` gets the first 8 KB and runs in a thread.
- **E7 Limits.** `accept=` is required (endings, lower case, with the dot; RFDS's drop zone gets media types from
  them). `max_mb=` counts 1,000,000 bytes, as RFDS's hint does (10 by default); `max_files=` 1-20; with one file a
  new drop replaces it.
- **E8 After the submit.** A success empties the field (`forms.done`); in lex.ui's own area the files the handler
  received are deleted then (for a job, at its end). A refusal keeps them in the field.
- **E9 `ui.preview(State.file)`** is a page part over a state value holding a `StagedFile`; the inline route
  `/_lex/ui/preview/<area>/<stored>` answers the area's person only, PDF and PNG/JPEG/GIF/WebP only (never HTML or
  SVG), `nosniff`, `no-store`. The address is built in the browser from the backend's origin.
- **E10 (D-2) `ui.repeat`.** Every row up to `max=` (20 by default, at most 50) is drawn; a list held in the browser
  says which show; a hidden row is a disabled fieldset, so it is not sent. Fields are sent as `key.<row>.<field>` and
  their messages come back under that name; a row left empty is skipped; `min=`/`max=` counted on the server.
  `grow=True` adds a row when the last one is typed into (an `onInput` on the row). Files and searched choices are
  refused inside rows.
- **E11 (D-3) Depends.** `visible_when=` names an earlier choice, several choices or a box (values the browser holds
  while the user edits); a list of values is allowed. The options of a searched choice read the form's values through
  a `values` parameter of the `@ui.rows` handler, not `self.values`: a property `values` on every state would hide a
  project's own field of that name. The browser sends the held values with each search; the server checks them as the
  form does and leaves out what does not pass; the field empties and searches again when they change.
- **E12 (D-4) `allow_new=True`** is RFDS's combobox with `allow_custom` (also for up to 12 fixed options); a searched
  choice marks the typed text with `<key>__new`, so a typed text that reads like an offered id is still new.
- **E13 (D-5)** `kind="date"`/`"datetime"` were already built; unchanged. `ui.form(guard=True)` is RFDS's
  `RfdsUnsavedChangesGuard` (`rfds.patterns.forms.guard`) with lex.ui's words ("Leave without sending?", "Keep
  editing", "Leave"); its clean snapshot is taken again when the submit starts and ends and on each visit. RFDS's
  router blocker also asks on a step change of the page.
- **E14 (D-6) Steps.** `ui.steps` needs a `@ui.page` (the open step lives in the address) and one per page; the
  server finds the steps by the page's route. A step's id is its title slugged. The list is RFDS's stepper: done and
  open steps are clickable (RFDS's rule), each click `State.ui_step_open(index)`. `ui_open` treats a change of only
  the step parameter as a step change, not a new visit (no loads, nothing reset). A locked step -- from a click, a
  link, `ui.goto("?step=...")`, Back -- is refused with its reason as a toast; the address is put back with a replace
  redirect. A step that locks while open shows its reason instead of its body. `locked=`/`done=` are state values.
- **E15 `ui.next_bar(sentence, button)`** is RFDS's `form_actions(sticky=True)` with the sentence and one button as
  the primary action; a danger button is refused.
- **E16 Tests.** `ui.testing.Harness.upload(handler, key, files)` sends a multipart body through Reflex's own upload
  route. Batch 1ga's test state `Sender` was renamed `ReviewedSender`: `handlers.job_handler` finds a job by its
  key (`Class.handler`) across all states, and with more states defined it found batch 1fm's `Sender.send` first.
- **E17 Docs.** forms.md (file, rows, depends, allow_new, dates, guard), steps-and-confirmations.md (page steps),
  workspace.md (a form's files), dialogs.md (B's two notes); the steps example is code, not a live demo (the docs'
  demos are dashboards without an address).

## 5. Review rulings R1-R13 (2026-11-29)

Binding rulings of the review; batch 1gi (1.1275-1.1281) was written first and failed on the code before each fix.

- **R1 (I-1) A drop is all or nothing.** `uploads.receive` tracks the drop's staged files and, in a `finally` that
  also runs on cancellation, removes every one of them unless the drop reached the field (`_HELD`). A browser that
  goes away part way (Reflex cancels the handler) leaves nothing in the area or on disk.
- **R2 (I-2) A drop belongs to its page and its person.** A file field records the routes of the pages built with it
  (`""` for a part without a route); a drop is read only while the tab shows one of them (a routeless field: while
  the tab shows a page lex.ui did not build). Before any chunk is read the receiving handler's `requires=` and the
  page's permission and rules are asked, as at the submit; a refusal is the field's message.
- **R3 (I-3) One way into a step.** `ui_step_open` checks the lock (a toast when locked) and returns only the
  redirect; the step opens when the address arrives (`ui_open` -> `follow`), which checks again. Docs: what a step
  holds starts over when its step closes; a guarded form asks before a step change.
- **R4 (I-4) A locked step's handlers are refused on the server.** Building `ui.steps` records the actions and jobs
  each locked-capable step's body holds (buttons, their dialogs' check and submit, menus, row actions) in
  `steps._GATED`; `@ui.action` and `@ui.job` refuse such a handler while every step holding it is locked, with the
  step's reason. A handler also used elsewhere is gated there too (it is the same handler).
- **R5 (I-5, family B) A reviewed job is named by its module-qualified id** (`handlers.load_id`): the review
  button's `job=`, `job_handler`, and `job=` in `review.check/spend/spend_bound/issue/arm_for` (also the dialog and
  confirmation guards). `_JOB_MODULE` now refuses only two modules' same-named jobs with `workspace=` (their outcome
  is still found by `Class.handler`); a review's snapshot area is found from the job's own `workspace=`. The 1ga
  rename (E16) is reverted.
- **R6 (M-1)** RFDS's private `_guard_class` is pinned by a props test.
- **R7 (M-2)** A file field puts the ids of the files it holds in a hidden input (`<key>__files`), so a drop makes a
  guarded form unsent; the guard's snapshot is taken again after a success only (`State.ui_sent`, counted in
  `forms.done`) and on a new visit: a refused submit stays unsent.
- **R8 (M-3)** While the receiving handler runs, the drop zone is disabled (`mode=`) and Remove too; a file handed to
  a running handler is never deleted (a new visit, Remove, a replacing drop); `runs.mark_finished` ends the hand-over
  (`uploads.ended`) when no run of the handler is left.
- **R9 (M-4)** `FileField` compares its check by module-qualified name, not identity.
- **R10 (M-5)** `ui.repeat` reads at most `max=` + 1 filled rows; past that the one problem is "At most N rows."
- **R11 (M-6)** `allow_new=True` whose options are `None` (a state field not filled): what was typed is `new: True`.
- **R12 (M-7)** The preview route answers with `Content-Security-Policy: sandbox`.
- **R13 (M-8)** Scenario 1.1272 does a real reload (a new socket on `?step=send`) with a load counter: the step is
  kept, the loads run again once, the visit is the same.

Re-review rulings (batch 1gj, 1.1282-1.1285, written first and failing before each fix):

- **R14 (N-1) Every holding step counts; a lockable step's handler lives in its steps.** Building `ui.steps`
  records each step that holds a handler (not only locked ones) and the gate passes while any of them is open. The
  gate stays global. Every placement of a lex.ui handler is recorded at build (`steps.placed`: a button, a form's
  submit, a dialog's check and submit; `Build.step` marks a step's body); a handler held by a step with `locked=`
  that is also placed on another page or outside the steps (the bar, a section) is refused when the second is built,
  in either order: "give the step its own handler".
- **R15 (N-2)** The preview sandboxes images only; a PDF keeps inline, the server's type, `nosniff`, `no-store`.
- **R16 (N-3)** `uploads.ended` deletes, in lex.ui's own forms area, what a run was handed and no field holds any more
  (the page opened again while it ran), however the run ended.
- **R17 (N-4, docs; c)** Docs name the gate's exceptions (the `bar=` button, raw handlers in a `ui.custom_block`) and
  say a routeless file field is checked by `requires=` only. A job a form starts that leaving does not stop
  (`stop_on_leave=False`) counts as sent when accepted (`forms.accepted` bumps `ui_sent`): the guard stops asking.

Follow-ups carried into family C (batch 1gk, 1.1286-1.1287, written first and failing before each fix):

- **R18 A job form is sent once its run is marked running.** `forms.accepted` (a job a form starts that leaving does
  not stop) now runs where the run is marked running (`runs.mark_started`), after the job's last refusals -- a spent
  review gone stale, the reviewed snapshot's area gone, the late exclusive check -- not when the values pass. A job
  refused after its values were checked has taken nothing: its guarded form stays unsent and the guard still asks.
- **R19 A page rebuilt in the same process records its steps anew.** Before a `@ui.page` is built (the first build
  in `finalize`, and every later compile in the same process), `steps.forget(route)` drops that route's `ui.steps`
  spec and its entries in the placement registries (`_PLACED` places with that route, `_GATED` steps of that
  route); the build then records only what the page holds now. A page whose function changed (a hot reload) is not
  refused for its old build's places, nor its handlers gated by a step it no longer has.

## 6. Final review fix B3 (2026-12-01)

- `ui.step(locked=)` and `done=` are a field or a computed var of a state, of text and of yes/no: the server reads
  the lock as the browser shows it. An expression (`rx.cond`, `State.rows > 0`, `State.reasons["send"]`) carried
  its first field's name, so the server read another value than the browser showed (a gate inverted, a dict shown
  as a toast); it is refused when the page is built, saying to write a computed var.
- `ui.field(options=<state value>)` is the same: a field or a computed var of the receiving handler's state.
- Rulings T1-T5 of the actions-and-dialogs spec; batch 1hm (1.1453-1.1461).

## 7. Final review fix B4 (2026-12-01): form values

Rule: **what a browser sends is read by one strict form per kind, in a few steps whatever was sent.**

- **V1 One grammar for numeric text** (`forms._NUMBER`): an optional sign, at most 30 ASCII digits before the point
  and 12 after it; no exponent, no `_`, no space inside, no other script's digits. `number`, `money` and `percent`
  use it in a submit, a wizard's step, a `ui.repeat` row and a searched choice's `values`; a JSON number or a test's
  `Decimal` must fit the same bounds. "1e10000000" (13 characters) had frozen a worker for about 25 minutes
  (`int(Decimal)` is quadratic); it is now refused in under a millisecond. Downstream: exponent text is refused.
- **V2 Year, day and date-and-time have one form each**: a year is four ASCII digits from 0001 (0000 was taken as
  0); a day is `YYYY-MM-DD` (the compact `20261130` and the week `2026-W48-1` that `fromisoformat` takes are
  refused); a date and time is `YYYY-MM-DDTHH:MM`, seconds, a fraction and an offset optional. One sent with an
  offset is converted to the app's zone (it kept the offset before; the instant is unchanged).
- **V3 No options is no option.** A choice or several choices whose `options=` is a state field holding `None`
  (not loaded, or the load refused) accepts no value -- before, it accepted any; with `allow_new=True` the text is
  the user's own, as before. Downstream: a form submitted before its options load is refused at the field.
- **V4 A date and time starts as app-zone wall time.** `ui.field(kind="datetime", value=)`: a fixed aware value is
  converted to the app's zone (it showed its own zone's wall time, read back in the app's: shifted); a state value
  is formatted in the browser (`pages.forms.wall_time`, `Intl.DateTimeFormat` with the zone `forms.zone_name()`),
  since Reflex sends `str(datetime)` -- "2026-11-30 10:00:00+00:00" -- which a `datetime-local` input drops (the
  field showed empty and an edit form sent unchanged cleared it). Shown to the minute: seconds are dropped.
- **V5 Offers stay valid (by design, documented).** A searched choice's offered value stays valid across searches,
  also once the form's other values changed; a handler that needs the pair to match checks it again (S4-13).
- **V6 lex.ui's other browser numbers** take ASCII digits only and ignore anything else, never failing:
  `forms.whole` for `ui_step_open`'s step, `ui_left`'s and `ui_search_run`'s number, and a file drop's visit (a
  dict, a list or infinity raised a `TypeError`/`OverflowError` before); a `ui.repeat` row name is 1-3 ASCII digits
  ("²" raised, "٣" was row 3); the hand-off counter `lex_hs` is 1-3 ASCII digits (`²` or 5,000 digits in a link made
  the page's first event and `/auth/start` fail); a date filter's day is ASCII (`data._iso_day`, one rule for model
  and rows tables).

Batch 1ho (1.1465-1.1474); 1.1465 runs the hostile values in a process of its own under a hard timeout.

Fix round 1 (review B4 N1-N4; batch 1hp, 1.1475-1.1477):

- **V7 An instant with no wall time in the app's zone is refused.** A date and time sent with an offset at the edge
  of year 1 or 9999 raised `OverflowError` in the conversion (a logged failure in a submit and in a search); it is
  now "Enter a date and a time." at the field (`forms._in_zone`).
- **V8 An unchanged date and time comes back exactly.** Shown to the minute, a start cannot carry its seconds, and a
  wall time cannot tell the two occurrences of a repeated autumn hour apart. The field therefore carries its start
  beside what it shows (hidden `<key>__was`: the fixed value's ISO text, or Reflex's text of the state value); the
  server takes it only when its own wall time in the app's zone, to the minute, is exactly what was sent, so a
  forged carry can only make the value more precise, never another one (`forms._unchanged`, also in `ui.repeat`
  rows). A changed value is the minute chosen; a repeated wall time is its first occurrence, a skipped one moves on.
  Chosen over showing seconds (`step="1"`): that keeps the fraction lossy and leaves the repeated hour ambiguous.
- **V9 Kept filters read back from the browser are bounded** (`remember="browser"`): longer than
  `REMEMBERED_MOST` (64,000 characters), nested past Python's depth or not JSON, they are ignored and the table
  opens unfiltered.
- 1.1472 now asserts a valid drop is listed before asserting the forged one is not (its old check read `held`
  outside the tab and could not fail).
