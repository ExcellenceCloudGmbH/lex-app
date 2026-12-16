# lex.ui batch R: Enter in a dialog, one handler for several dialogs, a job's refusal in its dialog, a switch for one chip (2026-12-14)

An internal tool ran into four gaps around dialogs and a table's switch (G87-G90). Each item below is a general lex.ui
capability with neutral examples; raw Reflex stays possible for anything else. Tests: cluster 1, batch 1jb
(1.2157 onwards). Roadmap decision 79. The look stays batch T's: no colour is written, `look.py` stays the only
colour source; what is drawn is RFDS's (a job's bar, an empty state's line, a switch).

The rules every item keeps: the server decides; a value a handler gets comes from the server; what is kept for a
person is bound to the tab, the person and the page; memory is bounded. Batch O's `once=` and batch Q's sending and
dismissal rules are unchanged.

## G87: `ui.dialog(enter_submits=False)`

Enter in one of the dialog's one-line inputs does not send it; its submit button still does, and a text area's Enter
is a new line. The dialog's form carries the same key handler `ui.form(enter_submits=False)` puts on a form
(`forms._no_enter()`, `data-lex-enter="off"`). It changes only what the browser does with a key: the server's send
is the same event, checked the same way. Checked when declared: `True` or `False`.

## G88: `ui.dialog(name=)` and `self.dialog_name`

Several dialogs of one shape share one submit; each says which it is:

```python
DEADLINE = ui.dialog("Change the deadline", fields=[ui.field("day", kind="date")], submit=Plan.set_day,
                     check=Plan.may_edit, name="deadline")
START = ui.dialog("Change the start", fields=[ui.field("day", kind="date")], submit=Plan.set_day,
                  check=Plan.may_edit, name="start")

class Plan(ui.State):
    @ui.action
    def set_day(self, values):
        self.days[self.dialog_name] = values["day"]
```

- **From the server only.** `self.dialog_name` is the `name=` of the dialog the handler runs for, read from what
  the server holds: the open dialog (`State.ui_asking`, an id the server registered with its declaration) when the
  handler is that dialog's submit, `load=` or one of its buttons, taken under the tab's lock as the run starts; for
  the dialog's `check=`, the dialog `run_check` runs it for. The browser sends no name, and nothing it sends is
  read as one. `""` for a run that is no dialog's (a button on a page), or a dialog without `name=`.
- **Kept with the run.** The name is written into the run's `context.Invocation` (`dialog`), so a job's body reads
  it from its thread after the dialog closed, and a second dialog opened meanwhile changes nothing.
- `name=` is a sentence of at most 100 characters on one line, checked when declared; it is part of the dialog's
  name (`dialogs.name_of`), so two dialogs differing only in it are two dialogs.
- `dialog_name` joins the names a state may not use (`context.RESERVED`), as `tab_id` did.
- Chosen over the dialog's name as a leading value of the submit (like a button's values): those cross the
  browser for a dialog without `check=`, and the five wrappers' signatures would all change. Chosen over a keyword
  argument the wrappers inject (`reviewed=` style): every check of a submit's signature (the button's values, the
  check's) would have to leave it out.

## G89: `ui.dialog(stays_open=True)`

A dialog whose save has a slow step off the tab's lock: the submit is an `@ui.job`, and the dialog stays open while
it runs.

```python
ADDRESS = ui.dialog("Change the address", fields=[ui.field("street"), ui.field("city")], submit=Office.move,
                    check=Office.may_move, stays_open=True)

class Office(ui.State):
    @ui.job
    def move(self, key, values):
        if not lookup(values["street"], values["city"]):       # seconds, off the tab's lock
            raise ui.Refuse("That street is not in that city.", fields={"street": "Not found in that city."})
        self.api.update(Office_, key, values)
```

- **Open while it runs.** The submit greys and spins; the job's bar (its message, Stop) shows in the dialog. The
  tab is free meanwhile.
- **A refusal stands in it.** A `ui.Refuse` (with `fields=` or without) is shown in the dialog, above its submit, as
  an action's is; the fields keep what was typed (nothing is redrawn). The person corrects and sends again (a new
  key armed by the send, as always).
- **Done closes it**, as an action's success does. A failure (not a refusal) is a toast, and the dialog stays open.
- **Only that opening.** The server marks each opening (`State._ui_dialog_opening`, a random token, never sent);
  the run takes the mark as it starts. Its refusal stands in the dialog, and its success closes it, only while that
  same opening is open; a dialog closed meanwhile (Cancel, its X, the page left) or opened again for another record
  is never closed by it, and the refusal is a toast.
- **One send at a time.** While its run goes, a send of the same dialog runs nothing (nothing is armed).
- **Kept intact:** batch Q's dismissal rules (a dismissal while the job runs, its wait for a claim included, skips
  `on_dismiss=`; it does not stop the job); `disabled=`; the check again at the send and its one-time key.
- Checked when declared: the submit is an `@ui.job` (an action's dialog already stays open until it succeeds);
  not with `once=True` (which already keeps the dialog, showing what happened instead of the fields).
- Chosen over a submit that checks in an action and hands on to a job: the hand-on's refusal would arrive after
  the dialog closed, and the check would be split from the work it guards.

## G90: a switch for one chip, and rows it hides

```python
ui.table(Requests.rows, columns=["title", "owner"], empty="No open requests", filters=[
    ui.chips("queue", {"open": "Open", "mine": "Mine"}),
    ui.switch_filter("closed", "Show closed", visible_when=("queue", "open"), hidden="{count} closed hidden"),
])
```

- **`visible_when=("queue", "open")`** (or a list of values): the switch is shown only while the chips `queue` hold
  that value. The server decides what the handler reads: while the chips hold another value, `view["closed"]` is
  `False` whatever was switched, and a switch sent meanwhile is ignored. The chips must be the same table's, the
  values among their options -- checked when the table is declared.
- **`hidden="{count} closed hidden"`**: when the handler returns no rows while the switch is off (and shown), the
  server asks the handler once more with the switch on and keeps only the count; the table's empty state then says
  the table's `empty=` and this line ("No open requests" / "3 closed hidden"). The words are translated in the
  browser with the count filled in; the count is the server's (`view_hidden`, a number). The second read runs only
  for an empty table, as the person, read-only like any rows read; a failure there counts nothing. At most one
  switch of a table says `hidden=`; it needs the table's `empty=` and `{count}` in its words.
- Chosen over a count the project works out in a load (as chips' `counts=`): the handler already knows which rows
  the switch hides, and a second number to keep in step is a second thing to get wrong.

## Left

Nothing of G87-G90.

## Verification

A neutral demo (`~/.cache/lex-rigs/batchR/rdemo`, invented support requests) was screenshotted in CPU-only headless
Chrome (sandboxed, no GPU): a table whose open queue holds only closed requests says "No open requests" with "3 closed
hidden" under it, "Show closed" beside the "Open" chip; a table opening on "Mine" draws no switch. See the batch's
session file (`progress/sessions/2026-12-14-batch-r.md`) for tallies.

## Part 2: a part's leave question, a finding at a row, headings and zebra rows, sections (G91, G93-G95)

Four more gaps an internal tool ran into, around `ui.fields` and `ui.field_rows`. Tests: cluster 1, batch 1jc
(1.2164 onwards). Same rules: the server decides, a value comes from the server, what is kept is bound to the tab,
the person and the page, memory is bounded, and `look.py` is the only colour source.

### G91: `ui.fields(guard=)`

`ui.fields([...], submit=..., guard=True)` puts `ui.form(guard=True)`'s leave question on a part's form ("Leave
without sending?", the same RFDS guard, the same snapshot taken again after each success and visit, the handler's
navigation waiting for it through `GUARDED`); `guard="save"` offers Save and continue, Discard, Back to editing, for
an `@ui.action` submit (a job's form is refused when built). The part draws no page heading: the page keeps its
own. Chosen over an embedded `ui.form` (which brings a page header) and over a guard as its own part (it would have
to name the form it watches, which the part already is). Checked when declared: `True`, `False` or `"save"`.

### G92: declined

A row placeholder is not added. RFDS keeps hints out of the input, where they vanish as the person types; the
lex.ui way is the row's `"help"` line under its input. The docs say so where the rows are described.

### G93: a row's `"finding"`

A row may carry `"finding": "More than the hall seats."`, a sentence the server worked out about it (a load, a
check, a rows read). The slot draws it as its error (RFDS's field error) while the last send left no problem at
that slot; a problem from a send takes its place until the next send (`ROW_PROBLEM_JS`: problem, else finding, else
nothing; anything but text draws nothing). It stays as long as the state's row holds it, so a send that clears the
send's problems leaves it drawn; it never stops a send. A dialog row draws it the same way. `server_rows` checks it:
text of at most 300 characters (`ROW_FINDING_MOST`), else the project's mistake (the handler does not run).
Chosen over a refusal kept across sends: a refusal is the send's answer, a finding is the row's state.

### G94: `headings=` and `zebra=True`

- `headings=["Shift", "State"]`: one heading per column -- the rows' inputs, then `beside=`'s parts -- on the
  grid's first line, the rows one line lower. One heading without `beside=`, two with it; checked when declared.
- `zebra=True`: a band behind each slot's line (`gridColumn: 1 / -1`, drawn first so the cells lie over it), the
  look's `stripe` on every second shown row (`STRIPE_JS`: a row the server hides counts for nothing), cells given
  room on every side. Either makes the rows a grid, as `beside=` does.
- `stripe` is a new token in `look.py`: light `#e5e7eb` (R2-5; first `#f0f2f5`), dark `#1c222b`, apart from the canvas and the panel; the ink reads at
  13.3:1 (light) and 13.4:1 (dark) on it, the muted words at 4.7:1 and 6.4:1. It reaches the page as `--lex-stripe`
  like every token; lex.ui's parts name the variable, never a colour.

### G95: `visible=` per rows list, a dialog for several rows lists

- `ui.field_rows(..., visible=State.evening_shown)`: a True/False field (or computed var) of the rows' state -- the
  handler's state, checked when built. The list is drawn only while it holds; the server reads the field when the
  form is sent (`Expect.shown_field`): while it does not hold, the handler gets the list empty and nothing in it is
  read or checked, whatever the browser sent. With `label=` a state value, a form holds sections the project
  defines at run time: as many lists as it may need, each shown by its field.
- One dialog (`opens=`) or one `beside=` button handler may serve several `ui.field_rows` lists. A keyed handler
  still took one list's keys only (`picks.place_key`); a `ui.field_rows` list's keyed items are now marked
  (`picks.Held.rows`), and a handler may take the keys of several such lists: `_KEYED` holds the lists per place,
  and a key is checked against each (`picks.key_held_any`) -- the dialog's opening (`dialogs._ITEMS`, the lists per
  dialog) and its submit alike. A key none of those lists holds now opens nothing and runs nothing. Any other mix
  -- a `ui.each` list's or a table's buttons beside a rows list -- is still refused when built.
- The handler is not told which list the key came from: the rows' keys are kept apart across the lists by the
  project, which finds the row by its key. Chosen over a value naming the list sent with the press (a browser value)
  and over a new run value like `dialog_name` (the lists' keys already name the row).

### Left

Nothing of G91, G93-G95; G92 declined.

### Review round (review-R2.md)

- **R2-1:** a list hidden by `visible=` is out of reach of its keyed handlers too. The list's field rides in its keyed
  items (`picks.Held.shown`, from `FieldRows._marks`), and `picks.key_held` holds no key of a list whose field does
  not hold: its dialog opens nothing and its submit and `beside=` buttons run nothing ("This item is no longer here.").
- **R2-2:** disjoint keys are a rule for shared lists: `picks.key_refusal` refuses a key two of a handler's lists hold
  ("This row's key is in two lists. Nothing was done.") and logs it, at the dialog's opening and at every keyed run.
- **R2-3:** a finding that is not text of at most 300 characters is dropped and logged (`forms._finding_checked`); the
  send goes on. The browser draws no finding over 300 characters either.
- **R2-4:** dialogs.md: a job refused or failed before it ran never ran `on_dismiss=`, so what the dialog held stays
  held.
- **R2-5:** the light stripe is `#e5e7eb`: 1.16:1 against the canvas and 1.24:1 against the panel; ink 13.3:1, muted
  4.7:1, the error's red 5.3:1 on it.
