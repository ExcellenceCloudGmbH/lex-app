---
title: "Buttons and links"
description: "Buttons that run handlers, links to pages and records."
api:
  - "ui.button"
  - "ui.link"
  - "ui.confirm"
  - "ui.menu"
  - "ui.reveal"
---

`ui.button` runs a handler when the user clicks it. `ui.link` goes somewhere: a page of your
dashboards, a record in lex-app, or another site. Both work in a section, in a page's `actions=`
and in a table's `row_actions=`.

## A button per row

```python exec
from lex import ui
from docs_site.sandbox.models import Fund


class Closing(ui.State):
    @ui.rows
    def rows(self):
        return [
            {**fund, "why_not": "This fund is already closed." if fund["status"] == "closed" else ""}
            for fund in self.api.all(Fund, ordering="name")
        ]

    @ui.action(requires=ui.edit(Fund))
    def close(self, pk: int):
        fund = self.api.get(Fund, pk)
        if fund["status"] == "closed":
            raise ui.Refuse(f"{fund['name']} is already closed.")
        self.api.update(Fund, pk, {"status": "closed"})
        return ui.toast(f"{fund['name']} closed.", tone="success")
```

```python
from lex import ui
from myproject.models import Fund


class Closing(ui.State):
    @ui.rows
    def rows(self):
        return [
            {**fund, "why_not": "This fund is already closed." if fund["status"] == "closed" else ""}
            for fund in self.api.all(Fund, ordering="name")
        ]

    @ui.action(requires=ui.edit(Fund))
    def close(self, pk: int):
        fund = self.api.get(Fund, pk)
        if fund["status"] == "closed":
            raise ui.Refuse(f"{fund['name']} is already closed.")
        self.api.update(Fund, pk, {"status": "closed"})
        return ui.toast(f"{fund['name']} closed.", tone="success")
```

```python demo
ui.table(
    Closing.rows,
    columns=["name", ui.column("status", kind="status")],
    row_actions=lambda row: [
        ui.button("Close", Closing.close, row["id"], tone="danger",
                  confirm="Close this fund?", disabled=row["why_not"]),
    ],
)
```

Click **Close** on a fund: it asks "Close this fund?" first. While the action runs, that row's button shows it is busy, then a toast
confirms it and the fund's button turns grey. Point at a grey button, or reach it with the
keyboard, and it says why it cannot be pressed.

## `ui.button`

```python
ui.button(label, handler=None, *values, to=None, confirm=None, ask=(), tone="neutral", icon=None, visible=None, disabled=None,
          help=None, opens=None, needs=None, **page_values)
```

- **The handler** is what runs: an `@ui.action`, an `@ui.job`, or `ui.cancel(State.job)` for a
  Cancel button. Values after it are passed to it - `row["id"]` above. They come back from the
  browser, so check them in the handler. The handler receives those values and nothing else: a
  parameter with a default that the button leaves out receives its default, and a parameter without
  one needs its value on the button (or the page stops with an error naming it). The values go to
  the parameters in order, keyword-only ones (after `*`) included; a parameter before a `/` (positional-only)
  cannot be given a button's value either - the page stops, saying to drop the `/`; a handler taking `*args` cannot
  be given values - the page stops, saying to name its parameters.
- **`to=`** opens a page instead of running a handler, with the page's values by name:
  `ui.button("New fund", to=new_fund)`. A button takes a handler or `to=`, not both.
- **`confirm=`** asks a question before the handler runs, in a dialog with the button's label and
  Cancel. Write the question so it names the action - `"Close this fund?"`; a question that does
  not end in `?`, or "Are you sure?", stops the page with an error saying so.
- **`ask=`** asks for values first: a list of [`ui.field`](/let-people-act/forms)s in a dialog. They are
  checked like a form's and passed to the handler as its last argument, `values`.
- **`tone="danger"`** marks an action that destroys or cannot be undone. A dangerous button must
  ask first - `confirm=`, `ask=`, `opens=` a [dialog](/let-people-act/dialogs), or a job reviewed with
  [`@ui.job(confirm=ui.review(...))`](/long-running-work/job-options#confirm-ui-review-a-review-that-the-server-enforces);
  without one, the page stops with an error. In a page's `actions=`, a
  dangerous button is never the primary one. `tone=` takes the same tones as `ui.status`, but only
  `"danger"` changes how a button looks.
- **`icon=`** puts an RFDS icon on the button, by its name.
- **`visible=`** decides whether the button is shown: a state value, or a permission such as
  `ui.edit(Fund)`.

```md alert warning
`visible=` and `disabled=` decide what is shown, never what is allowed. The handler still checks:
`requires=` for the user's permission, and its own code for the record's state - the demo's
`close` refuses a closed fund even if a button for it were pressed.
```

### What the handler receives

A button sends its handler the values written after it, never the browser's click:

```python
class Reports(ui.State):
    @ui.action
    def export(self, fmt: str = "csv"):
        return ui.toast(f"Exported as {fmt}.")

ui.button("Export", Reports.export)              # export runs with fmt="csv", its default
ui.button("Export as PDF", Reports.export, "pdf")  # fmt="pdf"
```

Earlier versions of lex-app handed Reflex's click to every parameter it left out: `fmt` above
received the pointer's position and buttons instead of `"csv"`, and with the type hint `fmt: str` the
page did not build at all. A handler that relied on getting the click that way gets its default now;
one whose parameter has no default stops the page with an error naming the parameter, so give the
value after the handler. A raw `rfds.button(on_click=...)` is Reflex's own and still hands the click
to the handler, as Reflex documents.

## Saying why a button is off

`disabled=` takes the reason, as a sentence. The button stays in its place, greyed, and shows the
reason when it is pointed at or focused, so the user does not have to guess why the action is
missing.

```python
ui.button("Post", Invoices.post, disabled="Nothing to post yet.")      # always off, for this reason
ui.button("Post", Invoices.post, row["id"], disabled=row["blocked"])   # off for the rows with a reason
```

A field holding the reason works per row: a row whose field is `""` gets a button that can be
pressed. `disabled=True`, or a yes/no field of the state, is refused with an error asking for the
reason as text.

A button that is off while a state value holds - the current choice of a row of buttons - takes the
value with its reason, as a pair:

```python
ui.button("For me", Inbox.show, "mine", disabled=(Inbox.scope == "mine", "This is shown."))
ui.button("My uploads", Inbox.show, "uploads", disabled=(Inbox.scope == "uploads", "This is shown."))
ui.button("All", Inbox.show, "all", disabled=(Inbox.scope == "all", "This is shown."))
```

The button of the shown choice is greyed and says "This is shown."; the others can be pressed. The
first of the pair is a state value (a comparison on a field is one), the second a sentence; anything
else is refused. For a choice inside a table, `ui.chips` does this itself.

## A question that says what will happen

`confirm=ui.confirm(...)` is the longer form of `confirm="..."`: the question, then what will happen, whether it
can be taken back, and boxes the person ticks first.

```python demo
ui.table(
    Closing.rows,
    columns=["name", ui.column("status", kind="status")],
    row_actions=lambda row: [
        ui.button("Close", Closing.close, row["id"], disabled=row["why_not"], confirm=ui.confirm(
            "Close this fund?",
            body=[ui.note("Its commitments stay as they are; no new ones can be signed.")],
            irreversible=True,
        )),
    ],
)
```

- **`body=`** is what a section holds - `ui.note`, `ui.text`, `ui.fact`, `ui.message` - shown under the question.
- **`irreversible=True`** adds "This cannot be undone." and the danger tone, on any button.
- **`acknowledge=`** lists sentences to tick, enforced on the server: the ticks are counted when the dialog is
  sent, and the handler runs, with the values the dialog was opened for, only by spending a one-time key armed
  then. Its event sent straight to the server runs nothing ("This dialog is no longer current. Open it again."),
  and a second press is ignored. Such a handler runs only from its confirmation: a plain button, a form or a
  dialog on the same handler is refused when it is declared, so give the guarded write a handler of its own.
  Only an `@ui.action` or an `@ui.job` can be guarded so: on an `@ui.custom` or raw Reflex handler, or on a
  call of a handler with its values (`State.close(3)`), the button is refused when it is declared, since nothing
  would count the ticks. Give it a plain `confirm=ui.confirm(...)` and check in the handler, or a lex.ui handler:

```python
ui.button("Close for good", Closing.close_for_good, row["id"], confirm=ui.confirm(
    "Close this fund for good?", irreversible=True, acknowledge=["I told the investors"]))
```

The demo above has no ticks because its `close` is also the first demo's plain button.

A plain `confirm="Close this fund?"` is a question in the browser only: there the handler still checks what
matters, since its event can be sent without the dialog. A job that must show facts the server computed before
it runs takes
[`confirm=ui.review(...)`](/long-running-work/job-options#confirm-ui-review-a-review-that-the-server-enforces).
To ask for values, see [dialogs](/let-people-act/dialogs).

## More actions in a menu

`ui.menu(label, items)` is RFDS's menu button: its entries are `ui.button`s, `ui.link`s and `ui.reveal`s. An entry
runs as its button would - its question, its dialog, its reason for being off. `icon="ellipsis"` draws it as RFDS's
icon button - a page header's "..." - its words then the button's accessible name and its tooltip.

`ui.reveal(title)` shows the page's section declared `ui.section(title, ..., hidden=True)` and scrolls to it. The
section has a **Close** in its heading, and a new visit starts with it hidden again. Which sections are shown is
lex.ui's own, so the state holds no flag for it:

```python exec
import reflex as rx


class FundTools(ui.State):
    @ui.action(requires=ui.edit(Fund))
    def reopen_all(self):
        for fund in self.api.all(Fund):
            if fund["status"] == "closed":
                self.api.update(Fund, fund["id"], {"status": "investing"})
        return ui.toast("Every closed fund is investing again.", tone="success")
```

```python
import reflex as rx


class FundTools(ui.State):
    @ui.action(requires=ui.edit(Fund))
    def reopen_all(self):
        for fund in self.api.all(Fund):
            if fund["status"] == "closed":
                self.api.update(Fund, fund["id"], {"status": "investing"})
        return ui.toast("Every closed fund is investing again.", tone="success")
```

```python demo
rx.fragment(
    ui.embed(ui.section("Fund tools", ui.menu("More", [
        ui.button("Reopen all", FundTools.reopen_all, confirm="Reopen every closed fund?"),
        ui.reveal("Corrections"),
        ui.link("Fund rules", href="https://reflex.dev/docs/"),
    ]))),
    ui.embed(ui.section("Corrections", ui.text("Corrections to a fund are written here."), hidden=True)),
)
```

Open **More** and choose **Corrections**: the section appears and the page scrolls to it; its **Close** hides
it. (The demo puts two parts side by side with `ui.embed`; on a page, both are in its sections.)

- A menu sits in a section or in a section's `actions=`. A page's own `actions=` are folded already: the first is
  the primary one (unless it is dangerous or a link), a single action besides the primary one is a button, and two
  or more besides the primary one go into RFDS's "More actions" menu. Give them the buttons and reveals directly; a
  menu there is refused. A table's row actions are folded by RFDS too.
- A hidden section has a fixed title, which `ui.reveal` finds it by. A record page and tabs list their sections,
  so they refuse `hidden=True`: there a [dialog](/let-people-act/dialogs) shows the panel instead.
- A reveal and its hidden section come in pairs on a page: a `ui.reveal` whose title names no hidden
  section of the page (a typo, or a record page, which has none), and a hidden section nothing on the
  page reveals, stop the page when it is built, saying which.
- `ui.reveal("Corrections", label="Show corrections")` gives the entry other words than the title.

## A button in a toast

A handler may return a toast with a button that runs another handler, written as the button is anywhere else - an
Undo after a quick change:

```python
class Archive(ui.State):
    @ui.action(requires=ui.edit(Fund))
    def archive(self, pk: int):
        self.api.update(Fund, pk, {"status": "archived"})
        return ui.toast("Moved to the archive.", tone="success",
                        action=ui.button("Undo", Archive.restore, pk))

    @ui.action(requires=ui.edit(Fund))
    def restore(self, pk: int):
        self.api.update(Fund, pk, {"status": "investing"})
```

The button runs as it would on the page: `requires=`, refusals, the values given after the handler. RFDS keeps a
toast with a button open for 10 seconds, and asks that what it does can also be done on the page. A toast's button
asks nothing first, so `confirm=`, `ask=` and `opens=` are refused there; a toast takes `link=` or `action=`, one
button.

## `ui.link`

A link takes exactly one of `to=`, `record=` or `href=`.

```python demo
TABLES = ui.reflex_page("/pages/tables")

ui.section(
    "Read more",
    ui.link("How tables work", to=TABLES),
    ui.link("The Reflex documentation", href="https://reflex.dev/docs/"),
)
```

This site's pages are raw Reflex pages, so the demo declares one of them with `ui.reflex_page` and
links to it; in your project `to=` is usually a page function.

| Link | Where it goes |
| --- | --- |
| `ui.link("Open", to=fund, key=7)` | a page declared with `@ui.page`, with its values by name |
| `ui.link("Orders", to=ORDERS)` | a raw Reflex page declared with `ui.reflex_page("/orders")` |
| `ui.link("In lex-app", record=(Fund, 7))` | lex-app's own page for that record |
| `ui.link("Reflex", href="https://reflex.dev")` | another site; the address starts with `https://` or `http://` |

`to=` names a page, never a route string: when the route changes, every link follows. A link in a
page's `actions=` is drawn as a button. Mail and phone links are not supported yet.

`icon=`, `badge=` and `requires=` on a link are words of [the frame](/make-it-your-app/navigation), for
its navigation, header and user menu. In a page they stop the page, saying what to write instead:
`visible=` to decide who sees the link, a `ui.button(..., icon=)` for an icon.

## Linking to a page

A link to a page gives every argument of its route by name. Other values must be listed in the
page's `params=`; they become the query part of the address.

```python
@ui.page("/funds/[key]", params=["tab"], requires=ui.read(Fund))
def fund():
    ...


ui.link("Open fund", to=fund, key=FundList.selected)              # /funds/7
ui.link("Its commitments", to=fund, key=7, tab="commitments")     # /funds/7?tab=commitments
```

The page's loads read the values from `self.params`: `self.params.key`, or
`self.params.get("tab")` for one that may be missing. A value is a fixed value or a state value;
each is encoded as one piece of the address, so a value from data cannot change which page opens.
A link that leaves out an argument, or passes a value the page does not take, stops the app from
starting, with an error that names the page and what it takes.

## Raw Reflex pages

`ui.reflex_page(route)` declares a page written in raw Reflex, registered with `app.add_page`, as
somewhere a lex.ui link may lead. It is for a project that moves to lex.ui one table at a time:

```python
ORDER = ui.reflex_page("/orders/[key]")

ui.table(Orders.rows, columns=["number", "customer"], open=ORDER)   # every row opens its order
ui.link("All orders", to=ui.reflex_page("/orders"))
```

`params=` lists the query values the page reads, as on `@ui.page`. When the app starts, lex-app
checks that each declared route is a page of the app, and stops with an error if it is not.

## Going somewhere from a handler

`ui.goto(path)` sends the browser to a page after a handler has done its work - for example to
the record it just created:

```python
@ui.action(requires=ui.create(Fund))
def new_fund(self):
    fund = self.api.create(Fund, {"name": "New fund", "status": "fundraising"})
    return [ui.toast("Fund created.", tone="success"), ui.goto(ui.address(fund_page, key=fund["id"]))]
```

The path is a page of your dashboards, or a full `http://` or `https://` address such as
`https://example.com`, which loads that site in place of the dashboard. Nothing else is taken:
`ui.goto(row["website"])` with `javascript:...`, `mailto:...`, `//another.site` or an address
holding a tab or newline in the data raises a `ValueError` naming what it got, instead of reaching
the browser. For a page of your dashboards, `replace=True` replaces
the current page in the browser's history, so **Back** skips it. Use `ui.link` when the destination is known before the
click, and `ui.goto` when the handler decides it.

## Addresses in rows

`ui.address(page, **values)` builds the address of a page in Python, with the same values a link
takes. A `@ui.rows` handler puts one in a field of each row when rows lead to different pages, and
the table's `open=` - or a column's - names that field:

```python
class Activity(ui.State):
    @ui.rows
    def rows(self):
        return [
            {"id": item["id"], "title": item["title"],
             "goes_to": ui.address(fund_page, key=item["fund"]) if item["kind"] == "fund"
                        else ui.address(investor_page, key=item["investor"])}
            for item in recent_activity(self.user)
        ]


ui.table(Activity.rows, columns=["title"], open="goes_to")
```

- A value that is `None` or empty leaves that row without a link: `ui.address` returns `""`.
- A table follows only addresses made by `ui.address`. A plain string in the field, such as an
  address read from data, never becomes a link.
- `ui.address` takes a `@ui.page` function or a `ui.reflex_page`; a missing or unknown value
  raises an error that lists what the page takes.

## When not to use them

- **Going somewhere**: `ui.link`, or `ui.button(to=page)` where it should look like a button. A button with a
  handler is for doing something.
- **Acting on rows a person ticks**: `ui.button(..., needs="many")` in the table's `actions=`, not a button per row.
- **Several actions of one kind**: a [menu](#more-actions-in-a-menu) instead of a row of buttons.

## The way out to raw Reflex

- A raw component of your own - `rfds.button(..., on_click=...)` in a section's
  [`ui.custom_block`](/make-it-your-app/your-own-reflex#a-raw-component-inside-a-lex-ui-page) - runs an `@ui.custom` handler, which checks its
  own values and permissions.
- To keep lex.ui's dialogs and checks on a raw component, give it
  [`ui.asks(State.handler, ...)` or `ui.opens(DIALOG, ...)`](/make-it-your-app/your-own-reflex#raw-components-open-lex-ui-s-dialogs) as its
  `on_click`.
- A link to a raw page: declare it with [`ui.reflex_page(route)`](#raw-reflex-pages), and `ui.link` leads there.
