---
title: "Ask for a few values in a dialog"
description: "A dialog declared once, with its fields, a check on the server before it opens, and a submit checked like a form."
api:
  - "ui.dialog"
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
  the fields start from. It runs again when the dialog is sent, so it must be safe to repeat: it reads and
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

## When to use something else

- A whole page of input, or input in steps: [`ui.form`](/let-people-act/forms).
- A question before a handler runs, with no values to enter:
  [`confirm=`](/let-people-act/buttons-and-links#a-question-that-says-what-will-happen).
- One or two values for one button only: `ui.button(..., ask=[ui.field(...)])`, the short form of the same dialog.
- A dialog drawn otherwise: `rfds.dialog(...)` in a `ui.custom_block`, opened by a `@ui.custom` handler of your
  own.
