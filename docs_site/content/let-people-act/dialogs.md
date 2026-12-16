---
title: "Ask for a few values in a dialog"
description: "A dialog declared once, with its fields, a check on the server before it opens, and a submit checked like a form."
api:
  - "ui.dialog"
  - "ui.open_dialog"
---

Some changes need a few values and nothing more: a new name, a deadline, a reason. `ui.dialog` declares such a
dialog once - its title, what it says, its fields, the handler that receives them and a check that runs before it
opens - and `ui.button(..., opens=...)` opens it. lex.ui keeps which dialog is open: your state has no open flag, no
open or close handler and no setter.

## A dialog on every row

```python exec
from lex import ui
from docs_site.sandbox.models import Fund


class Renaming(ui.State):
    name: str = ""

    @ui.rows
    def rows(self):
        return self.api.all(Fund, ordering="name")

    @ui.action(requires=ui.edit(Fund))
    def start(self, pk: int):
        fund = self.api.get(Fund, pk)
        if fund["status"] == "closed":
            raise ui.Refuse(f"{fund['name']} is closed: its name stays.")
        self.name = fund["name"]

    @ui.action(requires=ui.edit(Fund))
    def rename(self, pk: int, values):
        if values["name"] == self.api.get(Fund, pk)["name"]:
            raise ui.Refuse("That is its name already.")
        self.api.update(Fund, pk, {"name": values["name"]})
        return ui.toast("Fund renamed.", tone="success")


RENAME = ui.dialog(
    "Rename the fund",
    ui.note("Investors see the new name on their next statement."),
    fields=[ui.field("name", required=True, value=Renaming.name)],
    submit=Renaming.rename,
    submit_label="Rename",
    check=Renaming.start,
)
```

```python
from lex import ui
from myproject.models import Fund


class Renaming(ui.State):
    name: str = ""

    @ui.rows
    def rows(self):
        return self.api.all(Fund, ordering="name")

    @ui.action(requires=ui.edit(Fund))
    def start(self, pk: int):
        fund = self.api.get(Fund, pk)
        if fund["status"] == "closed":
            raise ui.Refuse(f"{fund['name']} is closed: its name stays.")
        self.name = fund["name"]

    @ui.action(requires=ui.edit(Fund))
    def rename(self, pk: int, values):
        if values["name"] == self.api.get(Fund, pk)["name"]:
            raise ui.Refuse("That is its name already.")
        self.api.update(Fund, pk, {"name": values["name"]})
        return ui.toast("Fund renamed.", tone="success")


RENAME = ui.dialog(
    "Rename the fund",
    ui.note("Investors see the new name on their next statement."),
    fields=[ui.field("name", required=True, value=Renaming.name)],
    submit=Renaming.rename,
    submit_label="Rename",
    check=Renaming.start,
)
```

```python demo
ui.table(
    Renaming.rows,
    columns=["name", ui.column("status", kind="status")],
    row_actions=lambda row: [ui.button("Rename", row["id"], opens=RENAME)],
)
```

Click **Rename** on a fund. The check runs on the server first: for a closed fund it refuses in a toast and the
dialog stays closed; for the others it fills `Renaming.name`, and the dialog opens with the fund's name in the
field. Send the name unchanged and the refusal shows inside the dialog, which stays open; send a new one and the
dialog closes with a toast.

## How it works

- **The values after the label** are the dialog's: `ui.button("Rename", row["id"], opens=RENAME)` passes the
  row's key to the check and then to the submit, before `values`. The server holds them from the moment the
  dialog opens and passes those same values to the check and the submit; the browser names them only once, when
  the button is pressed, so the handlers still check them, as `start` and `rename` do above. The check and the
  submit must take as many values as the button passes (`def start(self, key)` for one): one that does not
  stops the page when it is built, naming it. A button with `opens=` runs the dialog's submit, so a handler
  among its values is refused where the button is written: leave the handler out.
- **`check=`** is an `@ui.action`, run on the server before the dialog opens, as it runs when pressed - its
  `requires=` included. A `ui.Refuse` from it is a toast and the dialog stays closed. It may set the state values
  the fields start from. A refusal may offer a way on, as every refusal may: `raise ui.Refuse("This page is out of
  date.", action=ui.button("Reload page", Invites.reload_page))` - the toast carries the button, the browser sends
  only its place, and the server runs the declared handler under its own `requires=`; the dialog stays closed until
  the next opening's check passes. It runs again when the dialog is sent, so it must be safe to repeat: it reads and
  refuses, or fills those values, and changes nothing else. The dialog opens only when the check's body ran and
  ended without refusing; that is decided by how it ended, never by its words. A `ui.Refuse(self.reason)` whose
  reason is empty refuses too, told by its title, or by lex-app's standard sentence "This cannot be done." when it
  has none; a check that is denied by its `requires=`, or fails, keeps the dialog closed as well.
  A check decides in its own body: one that hands on to another handler (`return Rules.may_edit(key)`)
  keeps the dialog closed, says "This cannot be done." and logs an error naming both, because that
  handler would run only after the dialog had opened. A check that hands on and then refuses keeps the
  dialog closed in its own words, and the handler it handed on to never runs. Share a rule as a method
  of the state (`self._may_edit(key)`), which the check calls.
- **The check is enforced.** The dialog is sent to the server, which uses the values it holds for the open
  dialog, runs the check again, and only then arms a one-time key that the submit spends as it starts. So
  `rename` never runs for a closed fund: not when the fund closed while the dialog was open (the check refuses
  when it is sent), and not from `rename`'s event sent straight to the server ("This dialog is no longer
  current. Open it again."). A submit guarded so runs only from its dialog: giving it to a plain button, a form
  or a dialog with another check is refused where that use is written - as its module loads, or, written inside a
  page function, when that page is built as the app starts - saying to give that place a handler of its own or to
  open the same dialog there.
- **`fields=`** are [`ui.field`](/let-people-act/forms)s, checked on the server as a form's are: a required field
  left empty, or a value of the wrong kind, gets its message at the field and the submit does not run. Each field
  starts from its `value=` as the state holds it when the dialog opens.
- **`submit=`** is an `@ui.action` or an `@ui.job` taking the button's values, then `values`. A `ui.Refuse` from
  an action is shown inside the dialog, above its buttons; the dialog closes when the action succeeds. A job's
  dialog closes when the job starts, and the job shows its progress where its button is.
- **`submit_label=`** are the submit button's words; without it, the handler's name ("Rename").
- **Declare a dialog beside its state**, as above, or inside a page function. A dialog declared beside its
  state guards its submit as the module loads. One declared inside a page function guards it once that page is
  built, and every server process builds every page before it serves anyone:
  - as the app is imported: every `@ui.page`, raw `lex_page` and `ui.raw_build` page, `main()`, each model's
    dashboard hook and the frame's header;
  - when the server makes the app, before the first request: the app's own pages - `app.add_page(fn)` and
    `@rx.page`, also those added after `create_app` - and again on a tab's reconnect, for a page added later still.

  A page that cannot be built then is logged as an error, and that process refuses what it might have guarded: see
  [Learned as the app starts](/make-it-your-app/your-own-reflex#learned-as-the-app-starts). In a test, build the page
  (or start the app) before you send its handler.
- **Only its dialog starts a guarded submit.** A raw start -- an `@ui.custom` handler that hands the submit's
  event on, an `rx.button` in a `ui.custom_block` that sends it -- is refused with "This dialog is no longer
  current." Open the dialog with `ui.button(..., opens=...)` instead.
- **Without `fields=`** a dialog is information: its title, its body and one **Close**:

```python
ABOUT = ui.dialog("About fund names", ui.text("A fund keeps its name for its whole life, closed or not."))

ui.button("About names", opens=ABOUT)
```

The body holds what a section holds - `ui.note`, `ui.text`, `ui.fact`, `ui.message`, a table,
`ui.custom_block(...)` - and never a button: a dialog's buttons are its submit and **Cancel**. **Cancel**, **Esc**
and the focus going back to the button come from RFDS.

```md alert info
A button with `opens=` works wherever a button does: in a section, in a page's `actions=` (also as an entry of
its "More actions" menu), in a table's `row_actions=` and in a [`ui.menu`](/let-people-act/buttons-and-links#more-actions-in-a-menu).
```

## A title that names the record

The title may be a state value, which the check fills before the dialog opens: "Edit: Cedar
Venture III" rather than "Edit the fund". Its body takes state values too, as a section does
(`ui.text(State.summary)`, `ui.fact("Vintage", State.vintage)`).

```python exec
class Retitle(ui.State):
    title: str = ""
    name: str = ""

    @ui.action(requires=ui.edit(Fund))
    def start(self, pk: int):
        fund = self.api.get(Fund, pk)
        self.title, self.name = f"Rename {fund['name']}", fund["name"]

    @ui.action(requires=ui.edit(Fund))
    def retitle(self, pk: int, values):
        self.api.update(Fund, pk, {"name": values["name"]})
        return ui.toast("Fund renamed.", tone="success")


RETITLE = ui.dialog(Retitle.title, fields=[ui.field("name", required=True, value=Retitle.name)],
                    submit=Retitle.retitle, submit_label="Rename", check=Retitle.start)
```

```python
class Retitle(ui.State):
    title: str = ""
    name: str = ""

    @ui.action(requires=ui.edit(Fund))
    def start(self, pk: int):
        fund = self.api.get(Fund, pk)
        self.title, self.name = f"Rename {fund['name']}", fund["name"]

    @ui.action(requires=ui.edit(Fund))
    def retitle(self, pk: int, values):
        self.api.update(Fund, pk, {"name": values["name"]})
        return ui.toast("Fund renamed.", tone="success")


RETITLE = ui.dialog(Retitle.title, fields=[ui.field("name", required=True, value=Retitle.name)],
                    submit=Retitle.retitle, submit_label="Rename", check=Retitle.start)
```

```python demo
ui.table(Renaming.rows, columns=["name"], row_actions=lambda row: [ui.button("Rename", row["id"], opens=RETITLE)])
```

The title is a field (or a computed var) of a state, never words worked out in the page: it is
shown as the server set it. While it is empty (nothing has filled it yet) the dialog is named by
its submit's words, so it always has a name a screen reader can say.

## A button that is the item's value

A choice that is rarely changed reads best as its current value, shown as the button that changes it: "North",
or "Choose a region" while there is none. The button's label is the item's own value; the dialog it opens is one
for every item:

```python exec
class Lines(ui.State):
    lines: list[dict] = [{"id": "1", "name": "Office rent", "region": "North"},
                         {"id": "2", "name": "Travel", "region": ""}]
    region: str = ""

    @ui.rows
    def rows(self):
        return [dict(line) for line in self.lines]

    @ui.action
    def start(self, key):
        line = next((one for one in self.lines if one["id"] == key), None)
        if line is None:
            raise ui.Refuse("This line is no longer here.")
        self.region = line["region"]

    @ui.action
    def choose(self, key, values):
        self.lines = [{**one, "region": values["region"]} if one["id"] == key else one for one in self.lines]


CHOOSE = ui.dialog("Choose a region", fields=[ui.field("region", options=["North", "South", "East"],
                                                       required=True, value=Lines.region)],
                   submit=Lines.choose, submit_label="Choose", check=Lines.start)
```

```python
class Lines(ui.State):
    lines: list[dict] = [{"id": "1", "name": "Office rent", "region": "North"},
                         {"id": "2", "name": "Travel", "region": ""}]
    region: str = ""

    @ui.rows
    def rows(self):
        return [dict(line) for line in self.lines]

    @ui.action
    def start(self, key):
        line = next((one for one in self.lines if one["id"] == key), None)
        if line is None:
            raise ui.Refuse("This line is no longer here.")
        self.region = line["region"]

    @ui.action
    def choose(self, key, values):
        self.lines = [{**one, "region": values["region"]} if one["id"] == key else one for one in self.lines]


CHOOSE = ui.dialog("Choose a region", fields=[ui.field("region", options=["North", "South", "East"],
                                                       required=True, value=Lines.region)],
                   submit=Lines.choose, submit_label="Choose", check=Lines.start)
```

```python demo
ui.section("Lines", ui.table(Lines.rows, columns=["name", ui.column(
    "region", show=lambda row: ui.button(row["region"], row["id"], opens=CHOOSE))]))
```

In `ui.each` the button is the same:

```python
ui.each(Lines.lines, lambda line: ui.button(line["region"], line["id"], opens=CHOOSE), key="id")
```

- The label is the item's value, drawn from the server's data. While it is empty the button says the dialog's title
  ("Choose a region"), so it is never blank; a screen reader hears the title and the value ("Choose a region:
  North").
- It works in [`ui.each`](/let-people-act/forms#an-item-of-several-parts), in a table's `row_actions=`, in a
  `ui.field_rows(beside=)`, and as a table's cell: `ui.column("region", show=lambda row: ui.button(...))`, a small
  button in the cell.
- The one dialog opens for the item pressed only. When the button's first value is the item's key (`line["id"]` in
  a keyed `ui.each`, `row["key"]` in `ui.field_rows(beside=)`, `row["id"]` in a `@ui.rows` table's cell), the server
  opens it only for a key the list - or the table, as it holds its rows for this person now - holds
  - with or without a `check=` - and its submit runs only for such a key ("This item is no longer here." otherwise),
  also when it is sent straight. Its `check=`, when it has one, then runs with that item's values, and its submit
  runs once, with them. The submit is then that list's handler: see
  [an item of several parts](/let-people-act/forms#an-item-of-several-parts) for where else it may sit.
- A button whose words are the item's cannot ask with `confirm=` or `ask=`: that question is one dialog for every
  item, which cannot carry one item's words, and the page stops when it is built, pointing here.

When not to use it: a value changed often, or by people who should see every choice at once, is a
[`ui.pick`](/let-people-act/forms#a-choice-on-each-item-of-a-list) with `options=`. The way out: a raw button in a
`ui.custom_block` opening the dialog with [`ui.opens`](/make-it-your-app/your-own-reflex).

## Boxes the check works out

`acknowledge=State.findings` asks for one box per sentence of a list the check works out as the
dialog opens -- one per finding, as many as there are. The server copies the list as the dialog
opens; the submit runs only when every box of that copy is ticked, checked on the server. The
check runs again when the dialog is sent: if the list changed meanwhile (a finding came or went),
nothing runs and the dialog says it is no longer current, so a finding is never confirmed unseen.
The boxes are lex.ui's own: a field of the dialog may have any key, `ack` too.

```python exec
class Closing(ui.State):
    findings: list[str] = []

    @ui.action(requires=ui.edit(Fund))
    def review_close(self, pk: int):
        fund = self.api.get(Fund, pk)
        self.findings = []
        if fund["status"] != "closed":
            self.findings.append(f"{fund['name']} is still {fund['status']}: investors are told it closes today.")
        if int(fund["vintage"]) >= 2020:
            self.findings.append(f"{fund['name']} is younger than five years: its fees are refunded pro rata.")

    @ui.action(requires=ui.edit(Fund))
    def close_fund(self, pk: int, values):
        self.api.update(Fund, pk, {"status": "closed"})
        return ui.toast("Fund closed.", tone="success")


CLOSE = ui.dialog("Close the fund", ui.note("Tick each point to confirm you have seen it."),
                  submit=Closing.close_fund, submit_label="Close fund", check=Closing.review_close,
                  acknowledge=Closing.findings)
```

```python
class Closing(ui.State):
    findings: list[str] = []

    @ui.action(requires=ui.edit(Fund))
    def review_close(self, pk: int):
        fund = self.api.get(Fund, pk)
        self.findings = []
        if fund["status"] != "closed":
            self.findings.append(f"{fund['name']} is still {fund['status']}: investors are told it closes today.")
        if int(fund["vintage"]) >= 2020:
            self.findings.append(f"{fund['name']} is younger than five years: its fees are refunded pro rata.")

    @ui.action(requires=ui.edit(Fund))
    def close_fund(self, pk: int, values):
        self.api.update(Fund, pk, {"status": "closed"})
        return ui.toast("Fund closed.", tone="success")


CLOSE = ui.dialog("Close the fund", ui.note("Tick each point to confirm you have seen it."),
                  submit=Closing.close_fund, submit_label="Close fund", check=Closing.review_close,
                  acknowledge=Closing.findings)
```

```python demo
ui.table(Renaming.rows, columns=["name", "vintage"],
         row_actions=lambda row: [ui.button("Close", row["id"], opens=CLOSE)])
```

- `acknowledge=` is a field or computed var of a state holding a list of sentences, and needs
  `check=` (it works the list out, and runs again when the dialog is sent). A dialog with
  `acknowledge=` may have no fields.
- At most 50 sentences of 500 characters each; a longer list keeps the dialog closed, says
  "This cannot be done." and logs an error: a box is never dropped or cut short.
- Fixed boxes, the same each time, are a button's
  [`confirm=ui.confirm(..., acknowledge=[...])`](/let-people-act/buttons-and-links#a-question-that-says-what-will-happen);
  boxes a reviewed job's summary works out are
  [`ui.summary(acknowledge=[...])`](/let-people-act/steps-and-confirmations#a-review-that-works-something-out).

## A dialog after the work

A handler can ask a follow-up question once its work is done: it returns
`ui.open_dialog(DIALOG, *values)`. The dialog opens as its button's `opens=` would open it: its
check runs first with those values (a refusal is a toast, and nothing opens), it gets its one-time
key, and its submit receives the values, then what was entered.

```python exec
class Onboarding(ui.State):
    notify_title: str = ""

    @ui.action(requires=ui.create(Fund))
    def add_fund(self, values):
        fund = self.api.create(Fund, {"name": values["name"], "vintage": values["vintage"], "status": "open"})
        return ui.open_dialog(TELL_INVESTORS, fund["id"])

    @ui.action(requires=ui.read(Fund))
    def may_tell(self, pk: int):
        self.notify_title = f"Tell investors about {self.api.get(Fund, pk)['name']}?"

    @ui.action(requires=ui.read(Fund))
    def tell(self, pk: int, values):
        return ui.toast(f"Investors will hear: {values['message']}", tone="success")


TELL_INVESTORS = ui.dialog(Onboarding.notify_title, fields=[ui.field("message", lines=3, required=True)],
                           submit=Onboarding.tell, submit_label="Tell investors", check=Onboarding.may_tell)
```

```python
class Onboarding(ui.State):
    notify_title: str = ""

    @ui.action(requires=ui.create(Fund))
    def add_fund(self, values):
        fund = self.api.create(Fund, {"name": values["name"], "vintage": values["vintage"], "status": "open"})
        return ui.open_dialog(TELL_INVESTORS, fund["id"])

    @ui.action(requires=ui.read(Fund))
    def may_tell(self, pk: int):
        self.notify_title = f"Tell investors about {self.api.get(Fund, pk)['name']}?"

    @ui.action(requires=ui.read(Fund))
    def tell(self, pk: int, values):
        return ui.toast(f"Investors will hear: {values['message']}", tone="success")


TELL_INVESTORS = ui.dialog(Onboarding.notify_title, fields=[ui.field("message", lines=3, required=True)],
                           submit=Onboarding.tell, submit_label="Tell investors", check=Onboarding.may_tell)
```

The page that holds it:

```python
@ui.page("/funds/new", nav="Funds", requires=ui.create(Fund))
def new_fund():
    return ui.form(title="Add a fund", fields=[ui.field("name", required=True), ui.field("vintage", kind="year")],
                   submit=Onboarding.add_fund, overlays=[TELL_INVESTORS])
```

```python demo
ui.form(title="Add a fund", fields=[ui.field("name", required=True), ui.field("vintage", kind="year")],
        submit=Onboarding.add_fund, overlays=[TELL_INVESTORS])
```

Add a fund: once it is saved, "Tell investors about ...?" opens with the new fund's name, and its
message goes with that fund's key.

- **The page holds the dialog**: a button on it opens the same dialog (`opens=`), or the page lists
  it in `overlays=[TELL_INVESTORS]` (`ui.record`, `ui.list`, `ui.form`, `ui.calculation`). A
  dialog the page does not hold opens nothing: the person reads "This cannot be done." and the log
  names the dialog and the page.
- **The values never cross the browser.** The handler's run keeps them in the tab's state, for the
  person it ran for, and the dialog opens from there as the next event. A dialog listed in
  `overlays=` opens only that way: a browser's event naming it opens nothing and runs no check.
  Its submit runs only by spending the one-time key its opening issued -- also without `check=`
  -- so the submit's event sent straight runs nothing, and the submit receives exactly the values
  the handler gave. This holds in every process: the page's build registers it as the app starts.
- Such a submit belongs to its dialog: a page that lists a dialog without `check=` in `overlays=`
  is refused when its submit also runs from a button, a form or another dialog. A button of another
  page may still open that dialog (`opens=`) with values written in the page
  (`ui.button("Note", "k-3", opens=NOTE)`): it opens only with exactly those. One passing values
  from the page's state or a row, which a browser could pick, is refused when the page is built --
  give the dialog a `check=` then: it runs on the server with those values and may refuse them.
- While the submit runs, the page shows it running without its values.
- It is what an `@ui.action` or an `@ui.job` returns, at its end (a job: when it has finished). A
  `@ui.load` returning it is refused.
- For a question before the work, give the button `confirm=` or `opens=`; for a dialog opened by
  raw code, `ui.opens(DIALOG, ...)` in a [raw component](/make-it-your-app/your-own-reflex).

## Buttons inside a dialog, and notes between its fields

A dialog's body and its `fields=` may hold buttons that do something without sending the dialog --
read again, try again, enter a value by hand -- and notes, texts, facts and messages between or
below the fields, drawn where they are written.

```python
class Rooms(ui.State):
    free: list[str] = []
    by_hand: bool = False

    @ui.action
    def may_move(self, booking_id: int):
        if self.api.get(Booking, booking_id)["status"] == "closed":
            raise ui.Refuse("This booking is closed.")

    @ui.action
    def read_rooms(self, booking_id: int):
        self.free = free_rooms_for(booking_id)

    @ui.action
    def enter_by_hand(self, booking_id: int):
        self.by_hand = True

    @ui.action
    def move(self, booking_id: int, values):
        self.api.update(Booking, booking_id, {"room": values["room"]})


MOVE = ui.dialog("Move the booking", ui.each(Rooms.free, lambda room: ui.text(room)),
                 ui.button("Read again", Rooms.read_rooms),
                 fields=[ui.field("room", required=True), ui.note("The guests are told by mail."),
                         ui.button("Enter by hand", Rooms.enter_by_hand)],
                 submit=Rooms.move, check=Rooms.may_move)
```

- **A button in a dialog runs with the dialog's values**, as its check does: `read_rooms` takes
  `booking_id`, the value the dialog was opened with. It takes no values of its own, and no
  `confirm=`, `ask=`, `opens=` or `to=` (refused when the dialog is declared); it may return what any
  handler returns -- `ui.goto(...)` leaves the page, `ui.toast(...)` says something, a state value
  the body shows changes. What was typed into the fields stays.
- **The server decides.** The browser sends only the dialog and the button's place
  (`State.ui_dialog_press`); the server runs the button only while that dialog is open, for the
  person it was opened for, runs the dialog's check once more first (a refusal closes it, as a send's
  does) and hands the handler the values it holds. The handler runs only by spending a one-time key
  the press armed: its event sent straight runs nothing. It belongs to its dialog: a page's
  `ui.button` of the same handler is refused when the page is built.

## A second write: read what it reaches, write once, say what happened

A first write may ask a second question ("Move the other bookings too?") whose answer is a second
write. `load=` reads what it would reach once the dialog has opened, a button reads it again,
`once=True` writes once per opening, and what happened to each item stays in the dialog.

```python
class Moving(ui.State):
    reached: list[str] = []

    @ui.action
    def save(self, booking_id: int, values):
        self.api.update(Booking, booking_id, {"room": values["room"]})
        return ui.open_dialog(OTHERS, booking_id)

    @ui.action
    def may_move_others(self, booking_id: int):
        return None

    @ui.job
    def read_others(self, booking_id: int):
        yield ui.progress(0, "Reading the other bookings")
        self.reached = [row["title"] for row in same_event_bookings(booking_id)]

    @ui.action
    def move_others(self, booking_id: int, values):
        return ui.results([{"label": title, "tone": tone, "text": text}
                           for title, tone, text in move_with(booking_id)], title="Other bookings")


OTHERS = ui.dialog("Move the other bookings too?", ui.each(Moving.reached, lambda one: ui.text(one)),
                   ui.button("Read again", Moving.read_others),
                   submit=Moving.move_others, check=Moving.may_move_others, load=Moving.read_others,
                   once=True, submit_label="Move them")
```

- **`load=`** is an `@ui.action` or an `@ui.job` taking the dialog's values, run by the server once
  the dialog has opened (after its check). The dialog is "reading" from the moment the server hands
  the load on -- before it has started -- until it ends, however it ends (a load whose server process
  is gone ends when lex.ui clears its run, at the next page open): the submit is greyed
  ("Still checking."), and a send that arrives anyway is refused in those words. A job runs off the
  tab's lock, its progress shown in the dialog. A button with the same handler reads again without
  closing. Until the load has written, the body shows what the state holds: when an earlier
  opening's values must not show, let the check empty them.
- **`once=True`**: the submit runs once per opening. The opening's one-time key is the write's
  idempotent key: once the submit's body has started (its fields passed), that key is spent, every
  start of the submit already armed on the tab ends, and the write itself refuses a written opening,
  so a second send -- a double click, an event sent again, one armed while a job's write was
  starting -- runs nothing, and neither do the dialog's buttons. It needs
  `check=`, or a dialog only `ui.open_dialog` opens (a button opening it without a check is refused
  when the page is built).
- **What happened stays in the dialog.** Once written, the dialog shows, under its body, a job's
  progress while it runs (it no longer closes when a job starts), then the submit's `ui.results`
  lines, its refusal or its failure -- or "Done." when it said nothing -- and Close. The lines reach
  the browser and are never stored with the state. A run whose dialog was closed meanwhile shows its
  results in the results dialog, as any run. A `ui.Refuse` of a job's write is what happened too: its
  refusal stands in the dialog, in its words, never as a toast.

## A confirmation with no fields

A dialog with `submit=` and no fields is a confirmation the server runs: its body may list what it
will reach (a table, `ui.each`, facts), its submit is keyed as a dialog's -- the check runs again at
the send, then a one-time key -- and receives `values`, an empty dict.

```python
CANCEL = ui.dialog("Cancel these bookings?", ui.each(Bookings.reached, lambda one: ui.text(one)),
                   submit=Bookings.cancel_all, check=Bookings.may_cancel, submit_label="Cancel them")
```

It needs `check=` (which works out `reached` as it opens), or a dialog only `ui.open_dialog` opens.
For a question with no list and no server check, a button's `confirm=` is enough.

## Words that follow the state

The title and the submit's words may both be state values, so one dialog serves two flows:
`ui.dialog(Flow.title, ..., submit_label=Flow.action)`. While the submit's value is empty, the
button is named by its handler.

## A submit that waits, Cancel's words, and a dismissal

```python
MOVE = ui.dialog("Move the booking", fields=[ui.field("room")], submit=Rooms.move, check=Rooms.may_move,
                 disabled=(Rooms.locked, "The plan is locked by someone else."),
                 cancel_label="Keep editing", on_dismiss=Rooms.drop_hold)
```

- **`disabled=(State.flag, "reason")`** holds the submit back while the state value holds: the button
  is greyed and says the reason, and a send anyway is refused on the server in the same words. The
  server reads the value wherever the submit is reached -- the dialog's send, or the submit's own
  event sent straight. It refuses that handler wherever that handler is used, so a handler that is
  also a form's submit elsewhere, or another dialog's, is refused there too while the value holds:
  give a dialog with `disabled=` a submit of its own. The value is a field or computed var of a state.
- **`cancel_label="Keep editing"`** is Cancel's words.
- **`on_dismiss=State.drop_hold`** is an `@ui.action` taking nothing, run when the dialog is dismissed
  unsent -- Cancel, its X, Escape, or the page left -- to drop what it held for its opening (a
  reservation, a lock). A dismissal never follows a write: it ends a send that has not started (its
  armed start runs nothing, so the dismissal is the one outcome), and it skips the handler
  while the send runs. For an `@ui.job` submit the send runs from the moment the dialog is sent
  until the job ends, its wait for a claim or a place included, so a dismissal in that time skips
  the handler too. It does not run after a successful send, nor after a `once=True` write. A
  dialog with `on_dismiss=` needs `check=` (or only `ui.open_dialog` opens it), so its send is keyed
  and can be ended. It is an action like any: what it drops, it finds in the server's state. A job
  refused or failed before it ran still had its send under way, so a dismissal meanwhile never ran
  `on_dismiss=`: what the dialog held stays held - drop it in the job's own refusal path, or let it expire.

## Enter in a field

`ui.dialog(..., enter_submits=False)` keeps Enter in a one-line input from sending the dialog, as
`ui.form(enter_submits=False)` does for a form: the submit button still sends it, and Enter in a text
area is still a new line. Use it where a person types several values and a stray Enter would save
half of them.

## One handler for several dialogs

Dialogs of one shape may share their check and submit. Give each a `name=`; the handlers read it as
`self.dialog_name`:

```python
DEADLINE = ui.dialog("Change the deadline", fields=[ui.field("day", kind="date")], submit=Plan.set_day,
                     check=Plan.may_edit, name="deadline")
START = ui.dialog("Change the start", fields=[ui.field("day", kind="date")], submit=Plan.set_day,
                  check=Plan.may_edit, name="start")


class Plan(ui.State):
    days: dict[str, str] = {}

    @ui.action
    def may_edit(self, key):
        if self.dialog_name not in ("deadline", "start"):
            raise ui.Refuse("This day cannot be changed here.")

    @ui.action
    def set_day(self, key, values):
        self.days = {**self.days, self.dialog_name: str(values["day"])}
```

The name comes from the server: it is the dialog the server holds open when the handler runs as its
submit, its `load=` or one of its buttons, or the dialog whose check runs. The browser sends no
name and nothing it sends is read as one. A job's body still reads it after its dialog closed. A
handler that runs for no named dialog (a button on the page) reads `""`. `name=` is a short name on
one line. The name is the open dialog's while the handler is one of its handlers: for a dialog without
`check=`, whose submit is a plain handler, that includes the submit's event sent on its own while the
dialog is open (it is that dialog's submit, its values checked as a send's). A handler can never read
another dialog's name - never another dialog's than the one open, and only for its own handlers.

## A job's save that may still refuse

A dialog's `@ui.job` submit runs off the tab's lock, and its dialog closes when the job starts.
When the job checks something slow first (an address looked up elsewhere) and may refuse,
`stays_open=True` keeps the dialog open while it runs:

```python
ADDRESS = ui.dialog("Change the address", fields=[ui.field("street"), ui.field("city")],
                    submit=Office.move, check=Office.may_move, stays_open=True)


class Office(ui.State):
    @ui.job
    def move(self, key, values):
        if not address_book.has(values["street"], values["city"]):      # seconds, off the tab's lock
            raise ui.Refuse("That street is not in that city.", fields={"city": "Not found for that street."})
        self.api.update(Site, key, {"street": values["street"], "city": values["city"]})
```

- While the job runs, the submit spins and the job's bar (its message, Stop) shows in the dialog; the
  page stays free. A second send meanwhile runs nothing - also of another dialog sharing that job - and
  a toast says the job is running.
- Its `ui.Refuse` stands in the dialog, above its submit and at its fields (`fields=`), and the
  fields keep what was typed: the person corrects it and sends again.
- When the job is done the dialog closes. A failure (not a refusal) is a toast, and the dialog stays.
- Only the opening that sent it: the dialog closed meanwhile (Cancel, the page left) or opened again
  is never closed by the job, and its refusal is then a toast.
- It needs an `@ui.job` submit (an action's dialog already stays open until it succeeds), and not
  `once=True`, which keeps the dialog to show what happened instead of its fields.

## When to use something else

- A whole page of input, or input in steps: [`ui.form`](/let-people-act/forms).
- A question before a handler runs, with no values to enter:
  [`confirm=`](/let-people-act/buttons-and-links#a-question-that-says-what-will-happen).
- One or two values for one button only: `ui.button(..., ask=[ui.field(...)])`, the short form of the same dialog.
- A dialog drawn otherwise: `rfds.dialog(...)` in a `ui.custom_block`, opened by a `@ui.custom` handler of your
  own.
