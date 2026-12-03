# lex.ui batch O: a dialog's second write, a searched choice that speaks, buttons in a dialog (2026-12-03)

A pass over an internal tool kept four dialog and choice needs raw (G71-G74), and a later pass three more (G75-G77).
Each item below is a general lex.ui capability with neutral examples; raw Reflex stays possible for anything else.
Tests: cluster 1, batch 1iz (from 1.2106). Roadmap decision 77. The look stays batch T's: no colour is written here,
every rule reads the look's tokens or RFDS's.

The rules every item keeps: the server decides; a value a handler gets comes from the server; what is kept for a
person is bound to the tab, the person and the page; a refusal is decided by its outcome, in words; memory is bounded.

## G73 first: a button inside a dialog, and parts between its fields

G71 and G75 build on it.

- **A button in a dialog.** A `ui.dialog`'s body, or its `fields=`, may hold `ui.button("Read again",
  State.reach)`: an `@ui.action` or `@ui.job` that takes the dialog's values, as its `check=` does
  (`def reach(self, key)`). Pressing it runs the handler without sending the dialog (what was typed stays). The
  browser sends only the dialog's id and the button's place (`State.ui_dialog_press(dialog, number)`); the server
  finds the button the page built, runs it only while that dialog is the open one, for the person it was opened for,
  runs the dialog's check once more first (a refusal closes the dialog, as a send's does), and hands the handler the
  values the server holds for the dialog. The handler is guarded as a dialog's submit is (`review.guard`): it runs
  only by spending a one-time key the press armed, so its event sent straight runs nothing, and it is refused when
  declared anywhere else. Such a button takes no values of its own, no `confirm=`, `ask=`, `opens=`, `to=` or
  `needs=`, and no reviewed job: refused when the dialog is declared, in words. It returns what any handler returns
  -- `ui.goto(...)` leaves the page (G75's "button that navigates"), `ui.toast`, a state change the body shows.
  Chosen over a field-like "mode" switch: one mechanism serves "Try again", "Read again" and "Enter by hand".
- **Parts between and below the fields.** `fields=` may hold `ui.note`, `ui.text`, `ui.fact`, `ui.message`,
  `ui.messages` and buttons among the `ui.field`s; each is drawn where it is written. Chosen over a `below=` slot:
  the order written is the order shown, for between and below alike.

## G71: a follow-up question whose answer is a second write

A handler's first write may ask a second question (`ui.open_dialog`): "Move the other bookings too?" The dialog
reads what the second write would reach, writes once, and says what happened to each item.

- **What it will reach, read first: `ui.dialog(load=State.reach)`.** An `@ui.action` or `@ui.job` taking the dialog's values, run
  by the server right after the dialog opened (after its check), as G73's buttons run: guarded, values from the
  server. A job runs off the tab's lock: its progress (`job_progress`) shows inside the dialog, and the submit is
  greyed while it runs ("Still checking."), on the server too (a send while the load runs is refused in those
  words). It fills state values the body shows. **Read again** is a G73 button with the same handler:
  `ui.button("Read again", State.reach)` -- it re-reads without closing. Chosen over a slow `check=`: the check
  runs again at every send under the tab's lock; a load runs once, off it.
- **A one-time write: `ui.dialog(once=True)`.** The submit runs at most once per opening. The opening's key (the one
  `check=` or `ui.open_dialog` issues) is the write's idempotent key: once the submit's body has started for it
  (its fields passed), the dialog is "written" (`State.ui_dialog_written`), and a second send -- a double click, a
  resent event -- runs nothing; nor does a G73 button. A field's problem leaves it unwritten (nothing ran).
  `once=True` needs `check=` or a dialog only `ui.open_dialog` opens (refused at build otherwise: without the
  opening's key the server could not tell two openings apart).
- **What happened, kept in the dialog.** Written, the dialog shows, under its body, the submit's outcome instead of
  its fields: a job's progress while it runs (the dialog no longer closes when a job starts), then the submit's
  `ui.results` lines (`State.ui_dialog_results`, never stored with the state), its refusal, its failure, or "Done."
  when it said nothing; only Close. Results of a run whose dialog was closed meanwhile go to the results dialog as
  before.

## G72: a searched choice that speaks about its list

- **A line about the list.** A searched choice's rows handler may return `ui.matches(rows, note="Showing 3 of 40 rooms.")`:
  the note is shown under the field (beside its help) until the next search, as the server worked it out
  (`State.ui_matches_said`, never stored with the state). A table's rows handler returning it is refused.
- **Groups, a second line, a disabled option.** A row may carry `"group"` (a heading over the rows that follow with
  the same group, in the order given), `"note"` (a second line under the label) and `"disabled"` (the reason, a
  sentence: shown as its second line; the option is drawn disabled and cannot be picked). A disabled option is never
  offered on the server either: it is left out of the values the form accepts (`_ui_offered`), an earlier offer of
  the same value is withdrawn, and a form sending it is refused at the field in the reason's words
  (`_ui_unpickable`, at most 1,000 per field). Texts longer than 300 characters are cut; a reason that is not text is
  the handler's mistake (`RowsError`). Headings are RFDS's command list with a heading line before the first option of
  each group (hidden from screen readers, which read the group on each option instead).

## G74: a reviewed snapshot without a workspace

`ui.review(snapshot=True)` without `@ui.job(workspace=)` keeps the reviewed value in the review's own one-time key
record (`review._Key.value`, in this process's memory, as the key is): pickled when the review opens, at most 64 KB
(`review.SNAPSHOT_BYTES`), at most 4 MB per person and 64 MB in the process (the oldest kept values go first, and
their reviews are no longer current). A larger or unpicklable value is the summary's failure, in words naming
`workspace=`. The job receives a fresh copy as `reviewed=` once its key is spent; a cancelled or stale review drops
it with its key. With `workspace=` nothing changes.

## G75: a dialog opened after a job, on a page that does not hold it

`@ui.job(..., opens_after=DIALOG)` (a `ui.dialog` or a list of them) declares the follow-up with the job: every page
that builds a button (or menu entry) running the job builds the dialog beside it, as `overlays=[DIALOG]` would, so
the job's `ui.open_dialog(DIALOG, ...)` opens it there. Same rules as an overlay: the dialog opens only from the
handler's run, with values only the server holds. Its G73 buttons may navigate (`return ui.goto(...)`).

## G76: a field-less confirmation that only the server may run

`ui.dialog("Cancel 3 bookings?", ui.table(State.reached), submit=State.cancel_all, check=State.may_cancel)`: a dialog
with `submit=` and no fields is a confirmation whose submit is keyed as a dialog's (its check runs again at the send,
then a one-time key), and whose body shows what it will reach (a table, `ui.each`, facts). It needs `check=` or a
dialog only `ui.open_dialog` opens: a button opening it without a check is refused when the page is built. The
submit takes `values` (an empty dict). Replaces the workaround of an empty `acknowledge=`.

## G77: a dialog's words follow a state value

`ui.dialog(State.flow_title, ..., submit_label=State.flow_action)`: the submit's words, like the title, may be a state
value (a field or a computed var), so one dialog serves two flows; while it is empty the submit is named by its
handler. The title already could be.

## How it was checked

Each item has a cluster test through its public entry point (1iz, from 1.2106), written first and failing against
the base commit's source (ce020901). A neutral demo (`~/.cache/lex-rigs/batchO/odemo`, invented events and rooms)
was shot before and after, CPU-only and sandboxed (`~/.cache/lex-rigs/batchO/shots`).

Shots (1440 px, and 390 px for the move dialog): `before-move-dialog`, `after-move-dialog` (the buttons, and a note
between the fields), `before-pick-open`, `after-pick-open` (headings, second lines, a disabled option with its
reason), `after-others-asked` (what a second write reaches, read by `load=`, with "Read again"),
`after-others-written` (the write's result lines kept in the dialog, its buttons gone, Close only). The demo opens
light outside lex-app, as lex-app's rule says (batch T); no dark shot was taken.

## Known limits

- The keys a dialog's buttons and load spend, like every one-time key of lex.ui, live in the process that issued
  them: a press reaching another backend process is refused as no longer current (fails safe).
- A reviewed value kept without `workspace=` lives in that process's memory too, bounded as above.
- Group headings follow the order the rows handler gives; rows of one group given apart draw the heading again.

## Review round 1 (review-O.md: 0 Critical, 1 Important, 6 Minor; tests 1.2117-1.2123)

- **O-1 (Important).** A `once=True` write is anchored to its opening: when "written" is recorded
  (`forms._written_once`) the opening's one-time key is spent and every armed, unspent start of the submit on the tab
  for the person ends (`review.cancel_armed`); and `forms.receive` refuses the write of an opening already written. A
  `@ui.job` submit spends its key outside the tab's lock, so a second send could arm a start in between; that start
  now runs nothing, whether the dialog is still open or was closed (1.2117).
- **O-2.** The dialog is "reading" from the moment the server hands its `load=` on (`State.ui_dialog_reading`, set in
  `_ui_opening`), not only once the load has started; `forms.read_ended` clears it when the load ends, however it ends
  (an action's end, a job's wind-up, started or not), and a new opening or Close clears it too. Sends are refused and
  the submit greyed while it is set (1.2118, the gap reproduced by a load held in its rule). The body shows the state
  until the load writes: documented that the check empties what an earlier opening left.
- **O-3, O-4.** A disabled option's value and label are noted as digests of the folded text (stored, no row data); its
  reason beside them is never stored (`_ui_unpickable_why`, stripped in `__getstate__`). A form refuses them as the
  option or as text typed with `allow_new=True`, in the reason's words, or "This option cannot be chosen." when this
  process no longer holds the reason (1.2119, 1.2120).
- **O-5.** `opens_after=` is built wherever the job runs: a button or menu entry (`Button.click`), a form's or a
  dialog's submit (`forms._receiver` -> `built_after`), a dialog's button or load (`dialogs.opened`) (1.2121).
- **O-6.** The process-wide cap is pinned by 1.2122 (a guard). **O-7.** The value is pickled into a writer that stops
  at `SNAPSHOT_BYTES` (`review._pickled`), so a large value is never pickled whole (1.2123).

## Review round 2 (review-O-r1.md: approved, two Minors; tests 1.2124-1.2125)

- **O-r1-1.** A load whose backend process is gone was cleared by the sweep (`runs.sweep`) but left the dialog
  reading ("Still checking.") until it was closed; the sweep now ends the reading too (`forms.read_ended`) (1.2124).
- **O-r1-2.** Two options sharing a label, one disabled, shared one label digest whose verdict followed the rows'
  order; a disabled option's digest now always wins, so the label typed as text is refused either way -- the safer
  reading; the enabled option is still picked by its value (1.2125).
