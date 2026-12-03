---
title: "Show one record"
description: "One thing on a page - its title, facts, sections and actions."
api:
  - "ui.record"
---

`ui.record` is the page for one thing: a fund, an invoice, a request. It shows a title, an
optional status badge and key facts at the top, then the record's sections, with the page's
actions in its header. You fill the slots; lex-app decides where they sit.

## A fund's record

The state reads the fund when the page opens. A `@ui.rows` handler gives the commitments table
its rows, and an action exports the same rows as a CSV file; both call one helper whose name starts
with `_`, because one handler cannot call another.

```python exec
from lex import ui
from docs_site.sandbox.models import Commitment, Fund, Investor


FUND = 2


class FundPage(ui.State):
    name: str = ""
    vintage: str = ""
    status: str = ""
    size: int = 0
    currency: str = "EUR"

    @ui.load
    def open(self):
        fund = self.api.get(Fund, FUND)
        self.name = fund["name"]
        self.vintage = str(fund["vintage"])
        self.status = fund["status"]
        self.size = fund["size"]
        self.currency = fund["currency"]

    @ui.rows
    def commitments(self):
        return self._commitments()

    @ui.action
    def export(self):
        lines = ["investor,amount", *(f"{row['investor']},{row['amount']}" for row in self._commitments())]
        return ui.download(data="\n".join(lines), filename="commitments.csv")

    def _commitments(self):
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "amount": row["amount"],
             "currency": self.currency}
            for row in self.api.all(Commitment, filters={"fund": FUND}, ordering="signed_on")
        ]


class FundInvestors(ui.State):
    count: int = 0

    @ui.load
    def open(self):
        self.count = len({row["investor"] for row in self.api.all(Commitment, filters={"fund": FUND})})
```

```python
from lex import ui
from myproject.models import Commitment, Fund, Investor


FUND = 2


class FundPage(ui.State):
    name: str = ""
    vintage: str = ""
    status: str = ""
    size: int = 0
    currency: str = "EUR"

    @ui.load
    def open(self):
        fund = self.api.get(Fund, FUND)
        self.name = fund["name"]
        self.vintage = str(fund["vintage"])
        self.status = fund["status"]
        self.size = fund["size"]
        self.currency = fund["currency"]

    @ui.rows
    def commitments(self):
        return self._commitments()

    @ui.action
    def export(self):
        lines = ["investor,amount", *(f"{row['investor']},{row['amount']}" for row in self._commitments())]
        return ui.download(data="\n".join(lines), filename="commitments.csv")

    def _commitments(self):
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "amount": row["amount"],
             "currency": self.currency}
            for row in self.api.all(Commitment, filters={"fund": FUND}, ordering="signed_on")
        ]


class FundInvestors(ui.State):
    count: int = 0

    @ui.load
    def open(self):
        self.count = len({row["investor"] for row in self.api.all(Commitment, filters={"fund": FUND})})
```

```python demo
ui.record(
    title=FundPage.name,
    load=FundPage.open,
    status=ui.status(FundPage.status, tone="info"),
    facts=[
        ui.fact("Vintage", FundPage.vintage),
        ui.fact("Size", FundPage.size, kind="money", currency=FundPage.currency),
    ],
    sections=[
        ui.section(
            "Commitments",
            ui.table(FundPage.commitments, columns=[
                "investor", ui.column("amount", kind="money", currency="currency")]),
        ),
        ui.section("Investors", ui.fact("Investors committed", FundInvestors.count, kind="number"),
                   load=FundInvestors.open),
    ],
    actions=[ui.button("Export commitments", FundPage.export)],
)
```

In your project the record comes from the page's address rather than a fixed number: on a page
declared as `@ui.page("/funds/[key]")`, the load reads `self.params.key`.

## The slots

- **`title=`** is a sentence or a state value, as here.
- **`load=`** is the `@ui.load` that fills the page. Until it has finished the whole page shows a
  skeleton. If it fails on a `@ui.page`, the user is taken to an error page that says why; on a
  dashboard, like the demo above, the failure shows in place.
- **`status=`** is one `ui.status(word, tone=)`, a small badge at the top of the page. The tones are
  neutral, info, success, warning and danger.
- **`facts=`** is a list of `ui.fact(label, value)`. `kind=` formats the value for the user's
  locale: `"text"` (the default), `"number"`, `"money"` (with `currency=`, a code such as `"EUR"`
  or a state value), `"percent"` (a ratio: 0.6 shows 60%) or `"datetime"`.
- **`sections=`** is a list of `ui.section(title, ...)`. A record page needs at least one, and
  each section needs its own title, in fixed words: the page lists them under "On this page".
  Sections do not nest.
- **`actions=`** are buttons in the page's header. The first is the primary one, unless it is
  dangerous (`tone="danger"`) or a link. The header has room for one button besides the primary one:
  a single action besides the primary one is that button, and two or more go into a "More actions"
  menu. A dangerous or link first action is not the primary one, so it and one more are two
  actions besides the primary one: both go into the menu.
- **`tabs=True`** shows one section at a time, as tabs, when there are two or more; otherwise the
  page shows every section, one below the other, with links to each. A record of one section has no
  "On this page" list: there is nowhere else to go on the page, so the section takes the whole width.
- **A first section named as the page** - `ui.record(title="Investors", sections=[ui.section("Investors",
  ui.table(...))])`, the usual page of one table - draws no heading of its own: the page's title says the
  name once, and screen readers name the section by that title. With more sections it keeps its entry
  under "On this page", and the others keep their headings. A section with `help=` keeps its heading, for
  its "?" to stand after; with `tabs=True` the tab is the heading.

```md alert info
An action whose label has the word "Save" in it is refused: a page header cannot show the
last-saved time that goes with one. Name the action for what it does.
```

## Sections

A section holds the components that fill a page: `ui.text`, `ui.fact`, `ui.table`, `ui.message`,
`ui.status`, `ui.link`, `ui.button`, `ui.fields` (a form, [below](#sections)), and `ui.each` and `ui.switch` for
repetition and choice. Facts
next to each other are shown as one list of labels and values.

`ui.each(items, render)` repeats a part for every item of a list in the state: `render` is a function of one
item that returns a `ui.*` part, or a list of them drawn as the item's group
([an item of several parts](/let-people-act/forms#an-item-of-several-parts)). `ui.switch(value, cases)` shows the case whose key equals the value - the keys
are fixed values - and nothing when none does:

```python
ui.section(
    "Status",
    ui.switch(FundPage.status, {
        "investing": ui.message("The fund is investing.", tone="info"),
        "closed": ui.message("The fund is closed: its commitments are final.", tone="warning"),
    }),
    ui.each(FundPage.notes, lambda note: ui.text(note)),
)
```

Both take `visible=`. A part that is a section of its own cannot come out of either: sections do not nest.

With `load=`, a section loads on its own - after the page's `load=` when the page has one,
at once when it does not - and shows its own skeleton and its own
failure - the "Investors" section above. A load belongs to the page or to one section, not both.

```python
ui.section("Investors", ui.fact("Investors committed", FundInvestors.count, kind="number"),
           load=FundInvestors.open)
```

`empty=` is the sentence a section's table shows when it has no rows.

A record page's sections are always open: `collapsed=True`, which closes a section in a
[form's result](/long-running-work/tools#laying-out-a-result), stops a record page with an error. To show one
section at a time, give the record `tabs=True`.

A record page names its sections itself, so a title from the state, which a [form's
result](/long-running-work/tools#laying-out-a-result) allows, stops the page here: put the value inside the
section, as a `ui.fact` or a `ui.text`. A handler can still bring a section into view by its title, with
[`ui.scroll_to("Commitments")`](/long-running-work/tools#bringing-a-part-into-view).

**Buttons in a section's heading.** `actions=[...]` on a record page's section puts its buttons (and links,
menus, reveals) in the section's heading, beside its title - for what acts on that part of the record only:

```python demo
ui.record(title=FundPage.name, load=FundPage.open, sections=[
    ui.section("Commitments", ui.table(FundPage.commitments, columns=["investor", "amount"]),
               actions=[ui.button("Export", FundPage.export)]),
])
```

With `tabs=True` the tab is the section's heading, so its buttons sit at the top of the tab. A button for the
whole record belongs in the page's `actions=`.

**A section shown by the state.** A section's `visible=` takes a permission, such as `visible=ui.read(Investor)`:
a user without it still sees the section's heading, with a note that they may not see it. It also takes a state
value: the section, and its entry under "On this page", are there only while the value is true - a "This fund has
been closed" section that replaces the others once a handler closed it:

```python
ui.record(title=FundPage.name, load=FundPage.open, sections=[
    ui.section("Commitments", ui.table(FundPage.commitments, columns=["investor", "amount"]),
               visible=~FundPage.closed),
    ui.section("Closed", ui.message("This fund has been closed."), visible=FundPage.closed),
])
```

A section can also follow a search box, shown while it holds text or once its table has a match:
[`visible=FIND.found_in(State.rows)`](/show-your-data/tables#a-search-the-address-starts-and-parts-that-follow-it),
and say in its place that nothing was found (`found_in(State.rows, otherwise="No fund matches “{text}”.")`).
`visible=` decides what is shown, never what is allowed: a handler keeps its own `requires=`. To show different
content inside one section, put a `ui.switch(...)` in it. With `tabs=True` a state value shows or hides a tab;
the page opens on its first tab, so that one cannot depend on the state. The way out is a raw section in a
[custom block](/make-it-your-app/your-own-reflex) under `rx.cond`.

```python
ui.record(title=FundPage.name, load=FundPage.open, tabs=True, sections=[
    ui.section("Commitments", ui.table(FundPage.commitments, columns=["investor", "amount"])),
    ui.section("Distributions", ui.table(FundPage.distributions, columns=["paid_on", "amount"]),
               visible=FundPage.has_distributions),
])
```

**A form in a section.** `ui.fields([...], submit=State.handler)` puts a form in a section: its fields, its
submit button and what it says, for settings that belong to one part of the record. Its fields are a
[form's](/let-people-act/forms) - `on_change=`, file fields, `missing=True` included - checked on the server as a
form's:

```python exec
class FundReporting(ui.State):
    languages: list[str] = ["English"]
    saved: str = ""

    @ui.action
    def region_changed(self, values):
        self.languages = ["English", "German"] if values["region"] == "Europe" else ["English"]

    @ui.action
    def save_reporting(self, values):
        self.saved = f"Reports in {values['language']} for {values['region']}."
```

```python
class FundReporting(ui.State):
    languages: list[str] = ["English"]
    saved: str = ""

    @ui.action
    def region_changed(self, values):
        self.languages = ["English", "German"] if values["region"] == "Europe" else ["English"]

    @ui.action
    def save_reporting(self, values):
        self.saved = f"Reports in {values['language']} for {values['region']}."
```

```python demo
ui.record(title=FundPage.name, load=FundPage.open, sections=[
    ui.section("Reporting", ui.text(FundReporting.saved), ui.fields(
        [ui.field("region", options=["Europe", "Americas"], required=True, on_change=FundReporting.region_changed),
         ui.field("language", options=FundReporting.languages, required=True)],
        submit=FundReporting.save_reporting, submit_label="Save")),
])
```

Choose **Europe**: German joins the languages. A page that is a form is a [`ui.form`](/let-people-act/forms); a
few values one button asks for are its `ask=`. In a step of a tool page, a locked step refuses the form's handlers:
see [A form in a step](/let-people-act/steps-and-confirmations#a-form-in-a-step). The way out: RFDS's inputs in a
`ui.custom_block` with an `@ui.custom` handler.

## A dialog beside the page, not in a section

`overlays=[...]` holds raw components drawn beside the page, outside every section: a raw dialog
(`rfds.dialog(...)`) with an AG-Grid or a PDF frame in it, opened by a raw button or `ui.opens`. They
are no part of any section, so the grids inside them are not counted among the page's four tables.
`ui.list`, `ui.form` and `ui.calculation` take `overlays=` too.

```python
@ui.page("/funds/[key]", requires=ui.read(Fund))
def fund():
    return ui.record(
        title=FundState.name,
        sections=[ui.section("Documents", ui.custom_block(documents_button(), reason="opens the viewer"))],
        overlays=[viewer_dialog()],        # a raw rfds.dialog holding a PDF frame, never counted as a table
    )
```

It must be a raw Reflex component; a lex.ui part belongs in a section, and a dialog lex.ui draws is a
`ui.dialog`. A section that holds the raw dialog instead counts its grids.

A lex.ui table placed in the raw dialog with `ui.embed(ui.table(...))` follows the page's `requires=`, as a
section's table does: its rows are read only for users the page grants, also when its read is sent by name. The
same holds for a `ui.embed` in a section's `ui.custom_block`.

## At most four tables

A record page shows at most four tables, counted over all its sections, with `tabs=True` too.
This is a rule of RFDS, the design system lex-app draws with, for one page. A fifth stops the
page with a sentence that names how many tables there are and in which sections.

Every table a section holds counts, wherever it sits:

- a table inside another part of the section counts as one;
- each case of a `ui.switch` counts, shown or not, since every case is on the page;
- a table that `ui.each` repeats counts as any number, so it stops the page on its own.

A `ui.cards` part is not counted: RFDS's limit is on data tables, and cards draw none.

The way out is a page of their own for the further tables, led to from a section of the record:

```python
class OrderInvoices(ui.State):
    order: str = ""

    @ui.load
    def open(self):
        self.order = str(self.params.key)


@ui.page("/orders/[key]/invoices", nav="Orders", requires=ui.read(Invoice))
def order_invoices():
    return ui.list(title="Invoices", load=OrderInvoices.open,
                   table=ui.table(Invoice, columns=["number", "amount"], where={"order": OrderInvoices.order}))


# a section of the order's record page
ui.section("Invoices", ui.link("All invoices", to=order_invoices, key=OrderState.key))
```

The record page keeps its four most important tables; the invoices page lists the order's
invoices, its table's `where=` naming the order.

## When not to use it

- **Several things to find, compare or sort**: that is a list page, [`ui.list`](/show-your-data/list).
- **Values a person enters**: that is a [form](/let-people-act/forms). A record page shows; a few values asked
  for one of its actions go in that button's `ask=` or a [`ui.dialog`](/let-people-act/dialogs).
- **More than four tables**: see [At most four tables](#at-most-four-tables) above.
- **A layout the slots cannot hold** - two panels side by side, a chart that is the page's whole subject: a raw
  page (below).

## The way out to raw Reflex

Go one step at a time, the smallest first:

1. **One component the parts lack**: put it in a section with
   [`ui.custom_block(component, reason=...)`](/make-it-your-app/your-own-reflex#a-raw-component-inside-a-lex-ui-page); the rest of the record
   stays as it is.
2. **The whole page**: write it with `lex_page` and RFDS's own components - `templates.object_page` is the
   template a record page is drawn with - and keep lex.ui's parts inside it with
   [`ui.embed`](/make-it-your-app/your-own-reflex#parts-inside-a-raw-page). `ui.record` itself is not embedded: a raw page lays its header
   and sections out itself, and `lex_page(on_load=[...])` starts its `@ui.load`s.
