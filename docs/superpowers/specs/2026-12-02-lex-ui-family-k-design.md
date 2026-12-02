# lex.ui family K: a job's bar where the page wants it, items and rows of several parts, a button that is its value, a search that says it found nothing

Date 2026-12-02. Five generic gaps found by rewriting a reviewed project onto lex.ui (G45-G49). Builds on the job
runner (family A), `ui.each`/`ui.pick` (family C), `ui.dialog` (I1), `ui.find` and `ui.field_rows` (I2, J), and on
the final review's rules: the server decides, values only from the server, keys bound to the tab and the person,
guards learned at start in every process, refusals by outcome, bounded memory, no injection. Tests: batch 1io,
scenarios 1.1874-1.1883. Docs: `jobs.md`, `one-record.md`, `forms.md`, `dialogs.md`, `tables.md`.

Each gap is stated generically; the simplest design that serves it is chosen after looking for a mechanism that
already does the job; a page without the new options builds and behaves exactly as before; raw Reflex stays possible.

## G45 A job's progress where the page places it: `ui.job_progress`

A job is often started by another handler -- a load handing on (`return State.prepare`), a field's `on_change=`, a
job handing on to a follower -- and has no button, form or card of its own to show its bar.

**`ui.job_progress(State.prepare, label="Preparing")`** is a part: while the tab's run of that `@ui.job` goes it
shows RFDS's progress bar with the job's latest message (`label=`, or "Working", until it says one), and Stop when
the job can stop (`runs.can_stop`: it yields or calls `self.progress`); nothing otherwise. It is the very bar a form's
submit and an export card draw (`forms.job_progress`), now placeable anywhere a part goes (a section, a step's body,
a record's section, a dashboard).

- **Owned by the tab and its person, re-attached after a reload.** It reads the tab's run marks (`State.ui_running`,
  `ui_progress`), stored with the tab's state as the button's spinner is: a reload of the tab draws the bar again
  while the run goes; Stop sends `ui_cancel(key)`, which asks only this tab's runs (and a run it follows,
  `ui.follow`) to stop. A run of the person's in another tab is shown with `ui.follow`, as before.
- **Refused when the page is built:** a handler that is not a `@ui.job` (an action has no progress), a `@ui.queue`
  job (its `ui.queue_table` shows each row), and the part inside `ui.each` or a table's rows: a job's bar is one per
  job, never one per item (`ui.running(State.job, item["id"])` there).

Rejected: `ui.section(progress=State.job)` (a bar only in a section's head, and one more option on every section);
a generic "status of any handler" part (a load has its own skeleton, an action its spinner).

## G46 An item of several parts: `ui.each` returns a list

`ui.each(State.documents, lambda doc: [ui.pick("Keep", State.keep, value=doc["keep"]), ui.messages(doc["lines"]),
ui.pick("Owner", State.owner, value=doc["owner"], options=OWNERS), ui.button("Open", State.open, doc["id"])],
key="id")` draws one group per item (RFDS's stack, `data-lex-item`): the parts in order, each checked as an item's
part (a section is refused, as for one part), `ui.messages(doc["lines"])` drawing an item's lines each in its tone.

- **Keyed per item, checked against what the server holds.** With `key="id"` the group is keyed by the item, a
  `ui.pick` in it is checked as before (family C: the key an item the state holds now, the value one it offers), and
  **a `ui.button` whose first value is the item's key** (`doc["id"]`) runs its `@ui.action` or `@ui.job` only once
  the server finds that key among the items the state holds now -- otherwise "This item is no longer here." and
  nothing runs. The build registers the handler with its list (`picks.hold_key`), in every process; a handler given
  the keys of two lists is refused at build, as a pick's is. The rule holds for a press that asks first
  (`confirm=`, `ask=`: the handler runs after the dialog) and for the event sent straight.
- **Refused:** an empty list, a list inside the list, a part that cannot sit in a section.

Rejected: a `ui.group(...)` part (one more name for what a list already says); checking every value of a button (a
button's other values are the project's, checked in its handler as before).

## G47 Rows with more than one input: `ui.field_rows(beside=)` and hidden rows

**`ui.field_rows("steps", State.steps, beside=lambda row: [ui.status(row["state"], tones=TONES), ui.button("Remind",
State.remind, row["key"])])`** draws the function's parts in each row's line, beside its input: a status or tag, a
per-row button or menu, a `ui.each(row["findings"], ...)` with an action per finding. The parts are built **once**
for all rows -- an `rx.foreach` over the rows, each group placed on its row's line by a two-column grid (the inputs
keep their fixed slots, which RFDS's named inputs need) -- so a button's dialog is one for every row and has fixed
words (as in `ui.each`). The rows are keyed by `"key"`: a `ui.pick` and a `ui.button` whose first value is
`row["key"]` are checked against the rows the state holds now (G46's rule). The parts' handlers are their own
actions: they never receive the form's values, and the form is not sent.

**`"hidden": True` on a row** (the server's, e.g. a status filter a handler applies): the row's line is not shown,
its input stays in the form, so its value is **still saved with the others and checked by its row's kind**. A
hidden row whose value does not pass is marked at its slot and named above the rows: "Rows the filter hides need
attention: Note, Copies." -- never a refusal the person cannot see. `hidden` is read from the state's rows, never
from the browser; a value other than True/False is the project's mistake (handler not run, log). A slot is keyed by
the row's key, kind, value and options only, so a server change to a row's other cells (its status, its tag,
`hidden`) keeps what the person typed.

Refused at build: `beside=` that is not a function, a part that cannot sit in a section, a dialog that would show a
row's words.

Rejected: a `columns=` table of cells (a table's rows are read-only; these are inputs); hiding rows in the browser
(a filter the browser decides could hide a row the server needs filled); building the parts in each slot (up to 50
copies of each part and of each button's dialog).

## G48 A repeated button that is the item's value

A row's choice is often shown as one large button labelled with the current value ("North", or "Choose a region"
while none), opening a shared dialog that changes it.

- **`ui.button(item["region"], item["id"], opens=CHOOSE)`** in `ui.each`, in `ui.field_rows(beside=)` and in a
  table's `row_actions=`, and now **in a table's cell**: `ui.column("region", show=lambda row:
  ui.button(row["region"], row["id"], opens=CHOOSE))` (`show=` takes a `ui.button`, drawn small as a row's button).
  The label is the item's value, drawn from the server's data; while it is empty the button says the dialog's
  title (fixed words), so it is never blank, and its accessible name is the title and the value ("Choose a region:
  North"). The one dialog opens for the pressed item only: its `check=` runs on the server with that item's values
  before it opens, its submit spends the opening's one-time key (I1).
- **Refused, as before:** `confirm=`/`ask=` on a button whose label is the item's (that one dialog's confirm button
  would carry one item's words); the refusal now points to `opens=` with a `ui.dialog`.

Rejected: a `label=` template on `ui.dialog` (the item is the button's, not the dialog's); a new `ui.choice_button`
part (the button already opens dialogs).

## G49 "Nothing found" in place of a hidden section, and a tag in a cell

- **`visible=FIND.found_in(State.people, otherwise="No one matches “{text}”.")`**: while the box holds text and
  every table the part follows has read that search and holds no row (read, not reading, no error), a quiet line (a
  note, RFDS's field hint) stands where the part would be; `{text}` is the box's text, drawn as text. On a record
  page's section the line takes the section's place and its "On this page" entry stays hidden. The words are the
  page's (a sentence, translated); `otherwise=` goes with `found_in` only (`searching` has no table to find nothing
  in).
- **`ui.column("name", tag="records")`**: the row's field `records` drawn as a small RFDS tag beside the cell's text
  while it holds text -- on the first column too (the row's link stays the link, the tag beside it, in the narrow
  card view as well). A text, name or code column of a `@ui.rows` table; the field reaches the browser with the row
  and is neither a column, searched, sorted nor exported. Refused at build: a model table (its rows are the model's
  fields), a column with `show=` or `open=`, another kind, a name that is not a field name.

Rejected: a `kind="tag"` column beside the name (what the reviewed page had to do); `show=` on the first column (it
is the row's link).

## Ways out

Each piece stays optional: `ui.running`/`ui.progress_of`/`ui.cancel` in raw components for a bar of one's own;
`ui.custom_block` for an item drawn otherwise; RFDS's inputs in a `ui.custom_block` with an `@ui.custom` handler for
rows `ui.field_rows` does not draw; `rx.cond` on a state value the rows handler writes for a "nothing found" line.

## Concerns

- No browser was started (rules): the grid placement of `beside=`, the empty-label fallback and the "nothing found"
  line are checked as built output and, for what the server decides, through `ui.testing`.
- The "nothing found" line is the browser's reading of the tables' state (read, empty); like `found_in`, it decides
  what is shown, never what is allowed.

## Fix round 1 (review K, 2026-12-02; tests 1io extended, 1.1884-1.1887)

- **A value button's dialog opens and submits only for an item the list holds** (K-1). A keyed item's button with
  `opens=` (its first value the item's key) registers its dialog id with the list (`dialogs._ITEMS`): `State.ui_dialog`
  opens it only for a key the list holds now, before the project's `check=` (if any) runs; its submit is that
  list's handler (`picks.place_key`), so the submit -- through the dialog or sent straight -- runs only for such a
  key. No `check=` of the project's is needed.
- **The keyed rule is decided at build** (K-2). A handler run by a keyed list's buttons (or the submit of a dialog
  such a button opens) sits nowhere else: `steps.placed(..., keyed=)` records keyed and plain places
  (`picks.place_key`/`place_plain`, as `table_actions` does for a table's held actions), and the second placement --
  another page's or list's button, a form's submit, the dialog opened from a plain button -- stops its page, naming
  the list and both places, in either order. A hand-on cannot be seen at build: it is checked as a press is and must
  pass a key the list holds (documented). Chosen over keeping the run-time refusal alone (an upgraded page would only
  learn it when pressed).
- **`otherwise=` fills `{text}` only** (m-1): every other brace and the apostrophe are quoted for RFDS's message
  format, so `{0}`, `{ text }` and `{who}` show as written (round 0 refused some of them and let others through).
- **Hidden rows are a filter, never a secret** (m-2): documented -- a hidden row (label, value, options) reaches the
  browser, as its input must stay in the form to be saved. Not sending them was rejected: the value would then be the
  server's, and what the person typed in a row a filter hid would be lost.
- **A rebuilt page forgets its keyed lists** (n-1): `declare.forget_built` calls `picks.forget(route)`.
- The tally the plan recorded (K-3) is replaced by this round's measured run.

## Fix round 2 (re-review R1-1, 2026-12-02; test 1io 1.1888)

- **A table cell's value button acts only on a row the table holds.** A `@ui.rows` table's cell (`ui.column(show=)`)
  sets the build's item to the table's own state with an empty field: a button whose first value is `row["id"]` is
  held as a keyed list's (`picks.place_key`), and `picks.key_held` asks the table's `row_key` -- the check
  `table_actions.given` makes for a table's held actions, over the rows the table holds for this tab and person (no
  second store). The dialog's opening (`State.ui_dialog`) and its submit (also sent straight) refuse any other key,
  with or without `check=`. A cell's button on a model table is refused at build (its rows are lex-app's API's).

## Fix round 3 (re-review R2-1, 2026-12-02; test 1io 1.1889)

- **The cell check reads the table's own key.** The cell's item names `table.key or "id"` (it was `"id"` whatever
  `key=` said); a button passing `row["id"]` counts too, since a rows table's wire form puts the key there as well.
  `row_key` already compares the table's key. No other row identity in family K's code is fixed to `"id"`.
