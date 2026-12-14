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
