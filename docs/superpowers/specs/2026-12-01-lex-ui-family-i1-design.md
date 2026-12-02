# lex.ui family I1: fields, forms and dialogs the fourth adoption pass needed

Date 2026-12-01. Builds on families B (dialogs, confirmations, reviews) and D (forms, file fields, repeating rows), and
on the final review's rules (every value checked on the server, guards learned at start in every process, refusals
decided by outcome, keys bound to the tab and the person, no browser-named id trusted, bounded memory, numbers read by
`ui/forms.py`'s one grammar). Tests: batch 1if, scenarios 1.1630-1.1679. Docs: `forms.md`, `dialogs.md`,
`steps-and-confirmations.md`.

Each gap is stated generically; the simplest design that serves it is chosen, raw Reflex stays possible, and a form,
a dialog or a review without the new options builds and behaves exactly as before.

## One mechanism for live fields (G23, G28, G30)

Three gaps need the server to hear about a form while it is being filled in: a field that runs a handler when its
value changes (G30), a file read as soon as it is dropped (G28), and a "still missing" line (G23). They share one
mechanism rather than three:

- **A form is live** when one of its fields has `on_change=` or the form has `missing=True`. Only then does anything
  new reach the browser (a form that is not live is drawn exactly as before).
- **The browser sends the whole form, never a field's name.** A change of any field (typing, a choice, a box, a row
  added or removed, a drop the server took) bumps a counter the browser holds; 300 ms after the last change
  (Reflex's `debounce`) the page sends `State.ui_form_live(form, values)`, where `form` is the receiving handler's
  module-qualified id and `values` is what the form holds (RFDS's own `rfdsFormEntries`, the payload a submit sends).
  When the form mounts it sends the same event once with `start=True`.
- **The server decides what changed.** `ui_form_live` looks the form up in the fields registered when its page was
  built (an id no page built is ignored), and keeps, per tab and form, a digest of each field's last value
  (`_ui_live_seen`; a file field's digest is the staged files the server holds, never what the browser names). The
  `start=True` event only sets that baseline. Every later event compares, and for each field whose value changed
  and which declares `on_change=`, hands on that handler with the values as sent (each handler once, in the order of
  the fields). Memory is bounded: one digest per declared field per form, forgotten on a new visit.
- **The handler's values are checked as a form's are**, in a "live" mode: the handler is registered with the form's
  fields (`Receives(live=True)`), so whatever reaches it -- by `ui_form_live`, or an event sent straight -- is read by
  each field's own rules (`forms.clean`); a value that does not pass arrives empty (`None`, `""`, `False`, `[]`)
  instead of stopping the handler, because the person is still typing. A live handler marks nothing: no field
  message, no "sent", no result, no wizard step, no file handed over, no dialog closed. A refusal from it is a toast.
- **`on_change=` is an `@ui.action` taking `values`** (`def year_changed(self, values)`), checked when the page is
  built: a job, a handler taking other parameters, the form's own submit, or a field inside a `ui.repeat` row or a
  button's `ask=` is refused, saying what to write. Its `requires=` is asked as for any action.

## G30 A field that runs a handler when its value changes

`ui.field(..., on_change=State.handler)` on any kind of field of a `ui.form` or a `ui.dialog`. The handler may set
state values: the options of a choice taken from a state field follow at once (they always have), and **in a live
form a field whose `value=` is a state value shows that value again whenever a handler changes it** (an input the
browser keeps is mounted anew with it; a choice, a box, a date or an amount is set to it). That is how one field
changes another. A field the person typed into is overwritten only when the handler changes the state value it starts
from: a handler that proposes a value checks `values[...]` first (see G23). Outside a live form a field starts from
its value once, as before.

Rejected: a field-level event naming the field (`ui_changed(field, value)`): the browser would name what changed,
and two fields changed within the debounce would lose one; the server's diff needs neither.

## G28 A file read as it is dropped

`ui.field("bundle", kind="file", ..., on_change=State.read_bundle)`: once the server has taken a drop (all of its
checks passed and the files are staged), the field's file list changes in the browser, which is a change like any
other; the handler receives `values["bundle"]` as the `ui.StagedFile` (or list) the server holds, reads it
(`.open()`, `.read()`), and may fill state values other fields show. A drop that was refused changes nothing and runs
nothing. The files stay in the field until the form is sent, as before.

## G29 More files per drop

`max_files=` takes up to 500 (`MOST_FILES`, was 20). Each file is still checked as it arrives (ending, `max_mb=`,
`check=`), a drop is still all or nothing, and the area holding them is sized for the field (`max_mb` times
`max_files`, at least 200 MB); a form with `workspace=` is bounded by that workspace's `max_mb` (a drop that does not fit
is refused in words). The bound is documented beside the option.

## G23 A field that follows another, and a "still missing" line

- **Follows** is G30 used one way: `ui.field("start", kind="date", on_change=State.propose_end)` and
  `ui.field("end", kind="date", value=State.end)`; the handler sets `self.end` from `values["start"]` unless the person
  has typed an end of their own (`values["end"]` differs from the last proposal). Options that follow are a state field
  the handler fills (`options=State.cities`), checked against the state's list when the form is sent, as before.
- **`ui.form(missing=True)`** shows a line above the submit button, "Still missing: Name, Deadline", worked out on the
  server by `ui_form_live`: the required fields the form shows (`visible_when=` respected; in a wizard, the steps up to
  the one open) that hold nothing, in the order of the form. The server keeps only their keys (`ui_missing`); the
  browser words them with the fields' own labels. It is a help for the person, never a check: the submit checks every
  field as before. Not on `ui.dialog` (a dialog has a few fields; its submit says what is missing).

## G35 A text field's maximum length, counted as it is typed

`ui.field("note", max_length=280)` on a text field (one line or `lines=`): the browser stops at that many characters
and shows "n / 280" under the field as the person types (RFDS's counter: `textarea(show_count=)`, and the same
`rfdsCountChars` on a one-line input); the server refuses a longer value at the field ("At most 280 characters.").
The server counts the characters of the trimmed text (code points), which is never more than the browser counted, so a
value the browser let through is never refused. `max_length=` is a whole number from 1 to 100,000; on any other kind it
is refused when the field is declared.

## G21 Rows filled from the state

`ui.repeat("lines", [...], value=State.lines)`: the rows start from a state value -- a list of dicts, each holding the
row's field keys (a template the load filled, or saved rows read back for editing); a fixed list of dicts works too.
`min=` rows are drawn when it holds fewer, `max=` rows at most. The rows stay the person's: they edit, add and remove
them in the browser, and what is sent is checked on the server like any rows (each field's kind, `required=`, `min=`,
`max=`). In a dialog the rows are put back to the value each time it opens; in a live form they follow the value when a
handler changes it. A key a row should keep (the saved record's id) is not a field: the handler matches the rows to
what it read, in its own `_` field.

## G22 A dialog that names its record

`ui.dialog(State.dialog_title, ...)`: the title may be a state value (a field or computed var), which the dialog's
`check=` fills before it opens ("Edit: Fund III"). Its body already takes state values (`ui.text(State.summary)`,
`ui.fact("Fund", State.name)`). The dialog's id is the digest of the value's text, the same in every process.

## G27 Boxes worked out when a confirmation opens

- **A review:** its summary returns `ui.summary(*facts, acknowledge=[...])`: one box per finding it worked out, after
  the review's fixed `acknowledge=` boxes. The review's one-time key counts them (`boxes=`), so Confirm runs the job only
  with every box ticked, checked on the server as before. At most 50 boxes; more is the summary's failure.
- **A `ui.dialog`:** `acknowledge=State.findings` (a field or computed var holding a list of sentences) with `check=`:
  the check fills the list as the dialog opens; the server copies it then (`ui_asking_ticks`, what the browser draws: a
  box group named `ack`), and the submit runs only when every box of that copy is ticked. The check runs again when
  the dialog is sent; a list that changed meanwhile makes the dialog "no longer current" (a new finding is never
  confirmed unseen). Without `check=` it is refused (nothing would work the list out, and nothing would guard the
  submit). At most 50 boxes of 500 characters each; more keeps the dialog closed with lex-app's standard sentence and an
  error in the log.
- **`ui.confirm(acknowledge=State.x)`** stays refused: a confirmation has nothing that works the list out when it
  opens; the refusal names the two ways above.

## G33 A handler opens a dialog as its follow-up

An `@ui.action` or `@ui.job` returns `ui.open_dialog(NOTIFY, key)`. The dialog opens after the handler, with the
same server rules as a button's `opens=`: its check runs first with those values (a refusal is a toast and nothing
opens), it gets its one-time key, and its submit runs only from it.

- **Where it is drawn:** the dialog must be on the tab's page: a page that has a button with `opens=NOTIFY`, or that
  lists the dialog in `overlays=[NOTIFY]` (record, list, form and calculation pages; a `ui.dialog` there is drawn by
  lex.ui, a raw component as before). The page's build registers it, so every process knows it from the start.
- **No value crosses the browser:** the handler's values are kept in the tab's state (`_ui_dialog_next`, server side)
  and the handler hands on `State.ui_dialog_next()`, which takes them back once. That event sent straight from a
  browser opens nothing (nothing is kept for it), and the values belong to the tab and its person (a person change
  starts the tab's state over).
- **A dialog that is not on the page** is the project's mistake: nothing opens, the person reads lex-app's standard
  sentence and the log names the dialog and the page.
- `ui.open_dialog` is what an action or a job returns; a load returning it is refused, as for `ui.results`.

Rejected: a new page slot (`dialogs=`): `overlays=` already means "drawn beside the page".

## Ways out

Each piece stays optional: a raw `rfds.dialog` opened by an `@ui.custom` handler, raw RFDS inputs in a
`ui.custom_block` with their own events, and a raw upload component remain documented on the same pages.

## Concerns

- The live mechanism is checked as built output (the events and their debounce in the page's code) and on the server
  through `ui.testing`; how it feels in a browser (the 300 ms, a counter's position) was not seen (rules: no browser).
- A live form sends its values to the server as the person types; personal data in it reaches the server earlier than
  on submit (it always reached it on submit). The handler should not store what it does not need.

## Fix round 1 (review I1; roadmap decision 60; tests 1ik)

- **A follow-up dialog opens only from its handler (I1-1).** The ids a page builds for `overlays=` are follow-only:
  `State.ui_dialog` refuses them, so a browser can neither open one nor pick its values. Its submit always spends the
  one-time key its opening issued: a dialog without `check=` listed in `overlays=` is guarded when the page is built
  (`review.guard_follow_up`) -- in every process, since the build runs as the app starts -- and a plain use of that
  submit elsewhere (a button, a form) is refused at build. `_ui_dialog_next` holds the person's id: another person on
  the tab takes nothing. Rejected: requiring `check=` on a follow-up (it would refuse the simplest dialog, a note).
- **Values stay on the server (I1-2).** A `ui.dialog`'s values (a button's or a handler's) are held in the backend
  var `_ui_dialog_args`; `ui_asking_args` stays for `confirm=`/`ask=`, whose browser code reads it.
- **Matched by name (M5).** `name_of` digests the whole declaration (title, submit, check, words, field keys, boxes);
  `on_page(name, page)` matches by that name and opens the dialog as the page built it, a follow-up's id first.
  `_BY_NAME` is gone; the follow-only ids and the live forms are forgotten with the page's build (`forget_built`).
- **The box group is `_ack` (I1-3)**, popped only for a dialog with `acknowledge=`; a field key never starts with `_`.
  The bounds are the review's (`review.BOXES_MOST`, `BOX_CHARS`).
- **A live form after a navigation (I1-4).** The form's mount may reach the server before the page's opener:
  `ui_open` keeps the baselines and missing lines of the forms the opened page holds (`forms.live_on`), and a form
  without a baseline is compared with the empty form, so a first change is never lost.
- **Lengths as the browser counts (I1-5):** CRLF counts as one character; the text is kept as sent.
- Minors: rows past `max=` reach a live handler as `[]` (M1); each live form waits on a timer keyed by its DOM id,
  not Reflex's `debounce`, which is keyed by the shared event name (M2); repeat cells are converted per kind in the
  browser (M3); a counter starts from `String(value ?? '')` (M4); a live handler in a dialog takes the dialog's values
  before `values` and runs only while that dialog is open (M6); Confirm on a review whose summary worked out boxes
  runs the summary again (`ReviewView.recheck`) and starts the job only when the boxes are the same (M7); a file field
  needing more than 200 MB has an area of its own (`uploads.forms_space(mb, field)`), the shared area stays 200 MB
  (M8); a state title nothing filled falls back to the submit's words (M9); the session file and `lex/ui.py`'s line
  length were already fixed by the merge (M10).
- **Suite order (M11).** The example project's raw pages, imported by one test, stay registered in the process; a
  later harness that learns the app (a reconnect) failed to build them and marked the process's start as failed
  (`leave._UNKNOWN`), which refuses every handler no build has shown, in every later test. A `ui.testing.Harness` is a
  server: what its start decided now ends with it (the start verdicts are put back as they were when it opened).

## Fix round 2 (re-review of 2d3d3867; roadmap decision 62; tests 1il)

- **A button may open a follow-up only with the server's values (R1-1).** A dialog without `check=` that a page lists
  in `overlays=` can also be opened by another page's `opens=` button. Its values must still be the server's: a
  button whose values are all written in the page pins them (`dialogs._PINNED`; `State.ui_dialog` opens that dialog
  only with exactly those, compared as they cross the browser), and a button passing values from the page (a state
  value, an item's or a row's -- a browser could pick them) is refused when the second of the two pages is built,
  whichever comes first. Rejected: refusing every `opens=` button for such a dialog (a fixed button is harmless) and
  requiring `check=` for every follow-up (the simplest note dialog needs none).
- **A dialog's live handler is bound to the open dialog (R1-2).** Its `Receives` names the dialog's submit
  (`live_dialog`); `forms.receive` runs it only while the tab's open dialog is that one, opened for the person signed
  in now (`_ui_dialog_for`), and replaces its leading values with `_ui_dialog_args`. Otherwise it runs nothing.
- **No values in `ui_running` (R1-3):** a submit guarded by a dialog has no argument key.
- **R1-4:** 1.1848 binds the pending follow-up to the person its handler ran for.
