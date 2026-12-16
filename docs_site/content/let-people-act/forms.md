---
title: "Ask for input with a form"
description: "A page where the user enters something and a handler receives it, checked and typed."
api:
  - "ui.form"
  - "ui.field"
  - "ui.repeat"
  - "ui.field_rows"
  - "ui.check"
  - "ui.preview"
  - "ui.pick"
---

`ui.form` is a page kind for entering something: a list of fields, a submit button, and a handler
that receives what was entered. lex-app checks every field before your handler runs, hands it the
values already typed (a date as a `date`, an amount as a `Decimal`), shows the handler running, and
shows a problem at the field it belongs to. You write no setters, no busy flags and no checks of
your own.

A form shown a step at a time, and a button that confirms or asks first, are on
[Steps, and confirmations](/let-people-act/steps-and-confirmations). A form that starts a
long run and lays out what it produced is a [tool page](/long-running-work/tools).

## A form that creates a record

```python exec
from lex import ui
from docs_site.sandbox.models import Fund


class NewFund(ui.State):
    made: str = ""

    @ui.action(requires=ui.create(Fund))
    def create(self, values):
        fund = self.api.create(Fund, {**values, "status": "open"})
        self.made = f"{fund['name']} ({fund['vintage']}, {fund['currency']})"
        return ui.toast(f"{fund['name']} was created.", tone="success")
```

```python
from lex import ui
from myproject.models import Fund


class NewFund(ui.State):
    made: str = ""

    @ui.action(requires=ui.create(Fund))
    def create(self, values):
        fund = self.api.create(Fund, {**values, "status": "open"})
        self.made = f"{fund['name']} ({fund['vintage']}, {fund['currency']})"
        return ui.toast(f"{fund['name']} was created.", tone="success")
```

```python demo
ui.form(
    title="New fund",
    fields=[
        ui.field("name", required=True),
        ui.field("vintage", kind="year", required=True),
        ui.field("currency", options=["EUR", "USD"], required=True),
        ui.field("size", kind="money", currency="EUR", help="The target size, in euros."),
    ],
    submit=NewFund.create,
    result=[ui.section("Created", ui.fact("Fund", NewFund.made))],
)
```

Press **Create** with the name empty: the message appears at the field and nothing is sent to your
handler. Type a year like `20x5` and the year field says so. Fill it in properly and the handler
runs once, a toast confirms it, and the **Created** section appears under the form. As a Viewer,
`requires=ui.create(Fund)` is not met and you are told you are not permitted to do this.

## What the handler receives

The submit handler is an `@ui.action` (or an `@ui.job`: see [Tool pages](/long-running-work/tools)) whose last argument is named
`values`. It is a dict from each field's key to what was entered, already checked and converted:

| `kind=` | Entered as | Your handler gets |
| --- | --- | --- |
| `text` (the default) | a line of text, or several with `lines=` | `str`, trimmed; `""` when empty |
| `number` | a number | `int`, or `Decimal` when it has decimals |
| `money` | an amount in `currency=` | `Decimal` |
| `percent` | a percentage | `Decimal` as a ratio: 5.25 % arrives as `0.0525` |
| `date` | a day | `datetime.date` |
| `datetime` | a day and a time | `datetime.datetime`, in the app's time zone |
| `year` | four digits | `int` |
| `bool` | a box to tick | `bool`; `False` when not ticked |
| `choice` | one of `options=` | the option itself, checked against the options: `str` or `int` |
| `choices` | several of `options=` | a `list` of the options in their order, `[]` when none |
| `file` | files dropped or chosen: see [A file](/let-people-act/forms#a-file) | a `ui.StagedFile`, or a `list` with `max_files=` |

Other kinds arrive as `None` when nothing was entered. A field with `options=` is a choice even
without `kind="choice"`. Values for fields the page did not declare never reach the handler.

The values can go straight on to lex-app's API, as the first example does with
`self.api.create(Fund, {**values, "status": "open"})`: `self.api.create` and `self.api.update`
send a `Decimal` as its digits, a date, a date and time or a `datetime.time` in ISO form, and a
`uuid.UUID` as text, which is how lex-app reads them. A file's `ui.StagedFile` is not a value the
API takes: read it (`handle.read()`) and send what your model stores.

### What each kind accepts

The server reads every value by one plain form, whatever the browser sends, and refuses anything
else at the field at once:

- **`number`, `money` and `percent`**: at most 30 digits before the point and 12 after it, with an
  optional sign. No exponent (`1e3`), no `_`, no spaces inside, no other script's digits: those
  are "Enter a number, such as 1250.50.". RFDS's inputs never send them, so a person typing never
  meets the limit.
- **`year`**: four digits, from `0001`.
- **`email`**: an address's shape - a local part of at most 64 characters, one `@`, a domain of two
  labels or more, no spaces, no `..` - trimmed, as typed; otherwise "Enter an e-mail address, such as
  name@example.com.". The browser shows its e-mail keyboard and offers the person's saved addresses.
  Whether the address reaches anyone is not known here: confirm it by a mail when that matters.
- **`date`**: `YYYY-MM-DD`, a day that exists.
- **`datetime`**: `YYYY-MM-DDTHH:MM`, seconds optional, read as the app's wall time (see
  [Dates](/let-people-act/forms#dates)). A value sent with an offset (`Z`, `+01:00`) -- which the
  page never sends, a script might -- is the same instant in the app's zone; one whose instant
  has no wall time there (the edge of year 1 or 9999) is "Enter a date and a time.".

## Fields

```python
ui.field("name")                                     # a line of text, labelled "Name"
ui.field("signed_on", label="Signed", kind="date", required=True)
ui.field("currency", options=["EUR", "USD"])         # a dropdown
ui.field("year", options=[2024, 2025, 2026])         # the handler gets an int
ui.field("country", options={"DE": "Germany", "FR": "France"})  # value -> what the user reads
ui.field("investor", options=Lookup.investor_names)  # options held in a field of the state
ui.field("regions", kind="choices", options=["North", "South", "East", "West"])  # several
ui.field("rate", kind="percent", help="Per year.")
ui.field("notes", lines=6)                           # several lines of text
ui.field("customer", options=Orders.customers)       # a @ui.rows handler: searched on the server
```

- **`label=`** is what the user reads; by default it is the key with a capital letter.
- **`required=True`** refuses an empty value, at the field.
- **`help=`** is a sentence under the field.
- **`value=`** is what the field starts with: a value, or a field of the state your page's `load=`
  filled. A value that changes with each visit, such as today's date, belongs in the state: a
  value written in the page is fixed when the page is built.
- **`options=`** is a list of texts or whole numbers, each once, or a dict from each value to the
  words the user reads. Up to 12 fixed options make a dropdown; with more, or with options held in
  a state field, it is a box that filters the options as the user types. Either way the chosen
  value is checked on the server, and the handler receives the option itself, of its own type:
  `options=[2024, 2025]` gives an `int`, as does `{1: "Q1", 2: "Q2"}`. Options held in the state are a
  field or a computed var of the state whose handler receives the form, which the server reads as the
  browser shows it; a list worked out in the page (an `rx.cond`, an item of a dict, a part of a list) is
  refused when the page is built: make it a computed var. While that field holds nothing (`None`:
  the load has not filled it yet, or it refused), the field offers nothing and the server accepts
  no value for it -- unless the choice has `allow_new=True`, where what was typed is the user's own.
- **`kind="choices"`** lets the user choose several: boxes to tick for up to 12 fixed options, a
  list to pick from above that. `required=True` then means at least one. A **Clear** button beside
  the field empties it at once, in the browser; it shows while something is chosen.
- **`lines=`** makes a text field that many lines high, 2 or more: see
  [Several lines of text](/let-people-act/forms#several-lines-of-text).
- **`options=` a `@ui.rows` handler** searches the options on the server as the user types: see
  [A choice searched on the server](/let-people-act/forms#a-choice-searched-on-the-server).
- **`visible_when=`** shows a field only while another has a value; **`allow_new=True`** lets the user keep
  what they typed in a choice: see [Fields that depend on another](/let-people-act/forms#fields-that-depend-on-another)
  and [Choose or add new](/let-people-act/forms#choose-or-add-new).

Apart from that search and a file's upload, nothing reaches the server while the user types: the
one event a form sends is its submit.

## A file

`kind="file"` takes a file. It is sent to the server as soon as it is dropped or chosen, in
chunks, with a progress bar, and kept on the server for this tab and this person: in a
[workspace](/long-running-work/workspace) area, never in Reflex's upload folder, which Reflex
serves to anyone. The field lists it with **Remove**; the submit hands your handler a
`ui.StagedFile`. A field taking one file (the default, `max_files=1`) is worded for one: "Drag a file here or
choose one", "Choose a file", "One file, up to 5 MB".

```python exec
from lex import ui

STATEMENTS = ui.workspace("statements", idle_minutes=30, max_mb=50)


def is_pdf(name, head):
    if not head.startswith(b"%PDF-"):
        return f"{name} is not a PDF."
    return None


class Statements(ui.State):
    statement: ui.StagedFile | None = None
    summary: str = ""

    @ui.action
    def check_statement(self, values):
        statement = values["statement"]
        if statement.size < 200:
            raise ui.Refuse(f"{statement.name} is too short to be a bank statement.")
        self.statement = statement
        self.summary = f"{statement.name}, {statement.size:,} bytes, for {values['month']:%B %Y}."
```

```python
from lex import ui

STATEMENTS = ui.workspace("statements", idle_minutes=30, max_mb=50)


def is_pdf(name, head):
    if not head.startswith(b"%PDF-"):
        return f"{name} is not a PDF."
    return None


class Statements(ui.State):
    statement: ui.StagedFile | None = None
    summary: str = ""

    @ui.action
    def check_statement(self, values):
        statement = values["statement"]
        if statement.size < 200:
            raise ui.Refuse(f"{statement.name} is too short to be a bank statement.")
        self.statement = statement
        self.summary = f"{statement.name}, {statement.size:,} bytes, for {values['month']:%B %Y}."
```

```python demo
ui.form(
    title="Check a statement",
    workspace=STATEMENTS,
    fields=[
        ui.field("month", kind="date", required=True),
        ui.field("statement", kind="file", accept=[".pdf"], max_mb=10, check=is_pdf, required=True,
                 help="The bank's statement, as a PDF."),
    ],
    submit=Statements.check_statement,
    result=[ui.section("Received", ui.text(Statements.summary), ui.preview(Statements.statement))],
)
```

Drop a PDF on the field: a bar shows how far it has come, then the field lists it with its size.
Drop a text file renamed to `.pdf` and the field says it is not a PDF: `check=` read its first
bytes. Press **Check statement** and the result shows the statement itself, in the page.

- **`accept=`** is required: the endings the field takes (`[".pdf"]`, `[".csv", ".xlsx"]`). RFDS's
  drop zone refuses other files at once; the server checks again.
- **`max_mb=`** is the largest file, in megabytes of 1,000,000 bytes (10 by default; a
  [workspace's](/long-running-work/workspace) `max_mb` counts mebibytes), **`max_files=`** how many (1 by default, up to
  500). With one, a new drop replaces the file; with several, the handler gets a `list`. A drop of
  a few hundred files is checked file by file as it arrives, like one. The forms' files share one
  area of 200 MB per tab and person; a field that needs more (`max_mb` times `max_files`: 500
  files of 10 MB is 5,000 MB) has an area of its own, sized for it, so it never widens the bound
  of any other form's files. A form with `workspace=` is bounded by that workspace's `max_mb` (a
  drop that does not fit is refused in words).
- **`check=`** is a function `check(name, head)`: the file's name and its first 8 KB. It returns
  `None` to take the file. Anything else refuses it: a sentence, or a `ui.Refuse` returned or
  raised, shown in its words (an empty one in its title or "This cannot be done."). It runs on the
  server while the file arrives; any other failure refuses the file and is logged.
- **Each problem is a sentence at the field** -- too large, not a kind it takes, too many, empty,
  refused by the check -- and nothing of that drop is kept.
- **The handler gets a `ui.StagedFile`:** `.name`, `.size`, `.open()` to read it in parts,
  `.read()` for its bytes. What the browser sends under the field's key is never used: the
  server hands over the files it holds for this tab and person.
- **Where the files go:** with `workspace=` on the form, to that workspace's area, where they stay
  until the area goes or you remove them (`self.workspace(STATEMENTS).remove_file(statement)`);
  without it, to lex-app's own area for forms, which deletes them once your handler has finished.
- **When the field empties:** a successful submit empties it; a refusal (`ui.Refuse`) leaves the
  file there, so the user can fix another field and send again. A new visit to the page deletes
  what the field still holds, and so does another person signing in on the tab -- except a file a
  running handler was handed: it stays until the handler ends. While the handler runs, the drop
  zone and **Remove** wait. An upload that ends after the user left the page, or that the browser
  abandons part way, leaves nothing behind.
- **Who may drop:** a file is taken only while the tab shows the page that holds the field, and
  only for a person the receiving handler's `requires=` (and the page's permission and rules) lets
  in -- asked before a byte is read; otherwise the field says why. A file field in a part without an
  address of its own (`ui.embed` in a raw page, a dashboard) is checked by `requires=` only: lex-app
  does not know which raw page holds it.
- **`ui.preview(State.file)`** shows a staged PDF in the browser's viewer, or an image, in the
  page. lex-app serves it to the person whose area it is only; anyone else gets "not found". An
  image is served sandboxed; a PDF is not (the browser's viewer does not open in a sandbox), with
  its type fixed by the server. Other kinds are not shown inline: offer them with
  `ui.download(file=...)`.
- **A limit that follows a value:** `max_mb=Minutes.limit_mb` reads the limit from a field of the
  receiving handler's state - which another field's `on_change=` sets - on the server, when a drop
  starts and again when the form is sent (a file larger than the limit then is marked at the field);
  the hint shows the value; at most 200 MB, or the ceiling given as `max_mb=(Minutes.limit_mb, 20)`,
  which also sizes the field's area. A value that is no positive number takes no file ("No file can be added
  now.").
- **A check of the whole file:** `check_file=no_twice` runs `no_twice(file, held)` once a file has
  arrived whole - the size limit stops a larger one before more is read. `file` is the
  `ui.StagedFile`, with `.sha256` worked out as its bytes arrived (nothing is read again, nothing is
  held in memory), and `held` the files the field holds already, this drop's earlier ones included.
  It returns `None` to take the file, a sentence or a `ui.Refuse` to refuse the drop: a duplicate by
  content is `"Already added." if file.sha256 in {one.sha256 for one in held} else None`. It runs in
  a thread and may read the file in parts (`file.open()`).
- **Each file as it arrives:** `one_by_one=True` (with `max_files=` above 1) makes each file of a
  drop the field's as soon as it has arrived: it is listed at once, and the field's `on_change=` runs
  with the files held so far while the next one arrives - a job started there reads one file while
  more come. A later file's problem refuses that file and the ones after it (the drop stops reading there);
  the ones before it stay.
- **A draft keeps no file:** a form with `draft=True` starts its file fields empty after a reload
  ([A draft that survives a reload](#a-draft-that-survives-a-reload)).

## Rows the user adds

`ui.repeat` puts rows of the same fields in a form, for a list entered in one go: the holders of
an account, the lines of an order. The user adds and removes rows in the browser; the handler
gets a list of dicts, one per row.

```python exec
class Holders(ui.State):
    listed: str = ""

    @ui.action
    def open_account(self, values):
        shares = sum(row["share"] for row in values["holders"])
        if shares != 1:
            raise ui.Refuse(f"The shares add up to {shares:.0%}, not 100%.")
        self.listed = ", ".join(f"{row['name']} ({row['share']:.0%})" for row in values["holders"])
```

```python
class Holders(ui.State):
    listed: str = ""

    @ui.action
    def open_account(self, values):
        shares = sum(row["share"] for row in values["holders"])
        if shares != 1:
            raise ui.Refuse(f"The shares add up to {shares:.0%}, not 100%.")
        self.listed = ", ".join(f"{row['name']} ({row['share']:.0%})" for row in values["holders"])
```

```python demo
ui.form(
    title="Open a joint account",
    guard=True,
    fields=[
        ui.field("account", required=True),
        ui.repeat("holders", [ui.field("name", required=True), ui.field("share", kind="percent", required=True)],
                  min=2, max=4, add_label="Add a holder"),
    ],
    submit=Holders.open_account,
    result=[ui.text(Holders.listed)],
)
```

Two rows are there to start with. Fill in one and press **Open account**: the empty row is
skipped, and "Fill in at least 2 rows." appears under the rows. Fill in a name without a share and
the message is at that row's share.

- **`min=`** rows are drawn at the start (at least one), and fewer filled in is refused; **`max=`**
  is the most: the app's cap, 20 without it, up to 500. The row is drawn once, for the rows the
  browser lists, so the cap costs the page nothing: a form of 500 rows weighs what a form of 20
  does. **Add a holder** stops there and says so beside it ("At most 4 rows."), and the server
  refuses more in the same words; removing a row frees its place. **Remove** shows on every row
  while there are more than `min=`, and the other rows keep what was typed in them. A `min=` above
  the cap - more than 20 without `max=` - is refused where it is written: such a form could never
  be sent.
- Screen readers hear each row as a group, "Row 2", and its **Remove** as "Remove row 2" - the
  row's place among the rows shown. A file field's **Remove** is named after its file.
- **`grow=True`** adds an empty row as the user types into the last one, for a list typed in
  quickly.
- **A row left empty is skipped**; every other row's fields are checked like any field.
- A row holds text, numbers, dates, boxes and choices from fixed options. A file or a choice
  searched on the server goes beside the rows.
- Rows the server keeps and changes one at a time -- records already saved -- are a
  [table](/show-your-data/tables) with `row_actions=` instead.

### Rows that start from the state

`value=State.lines` fills the rows from a state value: a list of dicts keyed by the row's fields,
which the page's load (or a dialog's check) filled -- a template, or rows saved earlier and read
back to be edited. There are as many rows as it holds (at least `min=`, at most `max=`), each field
starting from its row's value, shown as its kind shows it (a date and time in the app's zone, a
choice whose options are numbers by its option). They stay the person's: they edit, add and remove
rows, and what is sent is checked on the server like any rows. A fixed list of dicts works the same
way.

```python exec
TEMPLATES = {
    "Quarterly": [{"item": "Capital account statement", "copies": 1}, {"item": "Valuation report", "copies": 1}],
    "Annual": [{"item": "Audited accounts", "copies": 2}, {"item": "Tax statement", "copies": 1}],
}


class Mailing(ui.State):
    lines: list[dict] = []
    sent: str = ""

    @ui.load
    def open(self):
        self.lines = list(TEMPLATES["Quarterly"])

    @ui.action
    def send_mailing(self, values):
        self.sent = ", ".join(f"{row['item']} x{row['copies']}" for row in values["lines"])
```

```python
TEMPLATES = {
    "Quarterly": [{"item": "Capital account statement", "copies": 1}, {"item": "Valuation report", "copies": 1}],
    "Annual": [{"item": "Audited accounts", "copies": 2}, {"item": "Tax statement", "copies": 1}],
}


class Mailing(ui.State):
    lines: list[dict] = []
    sent: str = ""

    @ui.load
    def open(self):
        self.lines = list(TEMPLATES["Quarterly"])

    @ui.action
    def send_mailing(self, values):
        self.sent = ", ".join(f"{row['item']} x{row['copies']}" for row in values["lines"])
```

```python demo
ui.form(
    title="Investor mailing",
    load=Mailing.open,
    fields=[ui.repeat("lines", [ui.field("item", required=True), ui.field("copies", kind="number", required=True)],
                      value=Mailing.lines, max=6, add_label="Add a document")],
    submit=Mailing.send_mailing,
    result=[ui.text(Mailing.sent)],
)
```

The two rows of the quarterly template are there when the form opens. Change a number of copies
to `two` and press **Send mailing**: the message is at that row, and nothing is sent.

- A row does not keep a key of its own: to know which saved record a row was, the handler compares
  what it receives with what it read (kept in a `_` field of its state).
- In a [dialog](/let-people-act/dialogs) the rows are put back to the value each time it opens;
  in a form with a [field that runs a handler](#a-field-that-runs-a-handler-as-it-changes) they
  follow the value whenever a handler changes it (a template chosen in another field).

## Fields that depend on another

`visible_when=("reason", "Other")` shows a field only while the field `reason` has that value (or
one of a list of values). The browser decides from what the user chose, at once; the server
decides again: a hidden field's value arrives empty, whatever was sent, and `required=` is not
asked of it. The field named is a choice, several choices or a box written before it.

A choice searched on the server can depend on another too: its `@ui.rows` handler takes `values`,
what the earlier choices and boxes of the form hold now, checked as the form checks them. When one
of them changes, the field empties and searches again. Like any rows handler it may read another
state of the person with `self.state(Other)` -- favourites kept elsewhere, to put first -- and
reads it only.

```python exec
REGIONS = {"Europe": ["Berlin", "Lisbon", "Oslo"], "Asia": ["Osaka", "Seoul"]}


class Visit(ui.State):
    planned: str = ""

    @ui.rows
    def cities(self, search, values):
        return [{"id": city, "label": city} for city in REGIONS.get(values.get("region"), [])
                if search.casefold() in city.casefold()]

    @ui.action
    def plan_visit(self, values):
        reason = values["other_reason"] or values["reason"]
        self.planned = f"{values['city']}: {reason}"
```

```python
REGIONS = {"Europe": ["Berlin", "Lisbon", "Oslo"], "Asia": ["Osaka", "Seoul"]}


class Visit(ui.State):
    planned: str = ""

    @ui.rows
    def cities(self, search, values):
        return [{"id": city, "label": city} for city in REGIONS.get(values.get("region"), [])
                if search.casefold() in city.casefold()]

    @ui.action
    def plan_visit(self, values):
        reason = values["other_reason"] or values["reason"]
        self.planned = f"{values['city']}: {reason}"
```

```python demo
ui.form(
    title="Plan a visit",
    fields=[
        ui.field("region", options=["Europe", "Asia"], required=True),
        ui.field("city", options=Visit.cities, required=True),
        ui.field("reason", options=["Annual meeting", "Due diligence", "Other"], required=True),
        ui.field("other_reason", label="What for", required=True, visible_when=("reason", "Other")),
    ],
    submit=Visit.plan_visit,
    result=[ui.text(Visit.planned)],
)
```

Choose **Asia** and open the city: Osaka and Seoul. Switch to **Europe** and the city empties;
open it again for Europe's three. **What for** appears only once the reason is **Other**.

## A field that runs a handler as it changes

`on_change=State.handler` on a field runs that `@ui.action` while the form is being filled in,
each time the field's value changes: a choice that loads what another field offers, a date that
proposes another, a file read as soon as it is dropped. The handler takes the form's values,
`def fund_changed(self, values)`, and may set state values; the fields follow:

- **Options from a state field** (`options=Order.classes`) show what the handler set, at once,
  and the submit is checked against that list, as always.
- **A field whose `value=` is a state value** shows the value again whenever a handler changes
  it. A field the person typed into is overwritten only then: a handler that proposes a value
  checks `values[...]` first, as `fund_changed` does below with the date.

`ui.form(missing=True)` adds a line above the submit button that names the required fields still
empty, "Still missing: Fund, Settlement date", as the person fills the form in.

```python exec
import datetime

CLASSES = {"Harbour Infrastructure": ["A", "B"], "Cedar Venture III": ["Founders", "Standard"]}
SETTLES_AFTER = {"Harbour Infrastructure": 10, "Cedar Venture III": 30}


class Order(ui.State):
    classes: list[str] = []
    settles: str = ""
    _proposed: str = ""
    placed: str = ""

    @ui.action
    def fund_changed(self, values):
        self.classes = CLASSES.get(values["fund"] or "", [])
        typed = str(values["settles"] or "")
        if values["fund"] and typed in ("", self._proposed):      # the person has not chosen a date of their own
            days = SETTLES_AFTER[values["fund"]]
            self.settles = self._proposed = str(datetime.date.today() + datetime.timedelta(days=days))

    @ui.action
    def place_order(self, values):
        self.placed = f"{values['amount']} in {values['fund']} ({values['share_class']}), settles {values['settles']}"
```

```python
import datetime

CLASSES = {"Harbour Infrastructure": ["A", "B"], "Cedar Venture III": ["Founders", "Standard"]}
SETTLES_AFTER = {"Harbour Infrastructure": 10, "Cedar Venture III": 30}


class Order(ui.State):
    classes: list[str] = []
    settles: str = ""
    _proposed: str = ""
    placed: str = ""

    @ui.action
    def fund_changed(self, values):
        self.classes = CLASSES.get(values["fund"] or "", [])
        typed = str(values["settles"] or "")
        if values["fund"] and typed in ("", self._proposed):      # the person has not chosen a date of their own
            days = SETTLES_AFTER[values["fund"]]
            self.settles = self._proposed = str(datetime.date.today() + datetime.timedelta(days=days))

    @ui.action
    def place_order(self, values):
        self.placed = f"{values['amount']} in {values['fund']} ({values['share_class']}), settles {values['settles']}"
```

```python demo
ui.form(
    title="Place a subscription",
    missing=True,
    fields=[
        ui.field("fund", options=list(CLASSES), required=True, on_change=Order.fund_changed),
        ui.field("share_class", options=Order.classes, required=True),
        ui.field("settles", kind="date", value=Order.settles, required=True, label="Settlement date"),
        ui.field("amount", kind="money", required=True),
    ],
    submit=Order.place_order,
    result=[ui.text(Order.placed)],
)
```

"Still missing: Fund, Share class, Settlement date, Amount" is there from the start. Choose
**Cedar Venture III**: the share classes become Founders and Standard, the settlement date is
proposed 30 days ahead, and the line shrinks. Choose another date, then the other fund: your date
stays, since it is not the one proposed.

How it works:

- **The browser sends the whole form, never a field's name**: once as the form appears, then
  300 ms after the person's last change -- each live form on its own timer, so a change in one
  never holds back another. The server works out which fields changed since the last time this
  tab sent the form and runs their handlers, each once, in the order of the fields. A form opened
  from another page runs its handlers from the first change (what the form held as it appeared
  is kept for the new page; a form the server has no copy of is compared with the empty form).
- **Every value is read by its field's rules**, as when the form is sent. A value that does not
  pass yet (a year of two digits, a date half typed) arrives empty -- `None`, `""`, `False`, `[]`
  -- instead of stopping the handler, because the person is still typing; rows past a
  `ui.repeat`'s `max=` arrive as no rows. Nothing is marked: no message at a field, no result, the
  form not sent.
- **The handler is an `@ui.action` taking only `values`**, with its own `requires=`. Its
  `ui.Refuse` is a toast. The same handler's event sent straight from a browser gets values read
  the same way. A job, a handler taking other values, the form's own submit and a field of a
  button's `ask=` are refused when the page is built; a field of a `ui.repeat` row takes the row
  first ([below](#a-field-of-a-row-that-runs-a-handler)).
- **"Still missing"** lists the required fields the form shows (`visible_when=` respected; in a
  [wizard](/let-people-act/steps-and-confirmations#a-form-in-steps), those of the steps up to the
  open one) that hold nothing. It is a help, never a check: the submit still checks every field.
- It works in a `ui.form` and in a [`ui.dialog`](/let-people-act/dialogs)'s fields (`missing=` is
  a form's only). In a dialog the handler takes the values the dialog holds -- the record it is
  for -- before `values`, as the dialog's submit does: `def fund_changed(self, pk, values)`. It
  runs only while that dialog is open in the tab, for the person it was opened for, and always
  with the values the server holds for it: its event sent straight with another key, or after the
  dialog closed, runs nothing of the browser's choosing.

### Rules across fields

A rule that compares fields -- a deadline after the meeting, a title for each item that is sent --
is a `ui.check` in the form's `checks=`. The server judges it as it judges a field: at the press it
is marked at the first of its fields, in its own words, and the handler does not run; with
`missing=True` it joins the "Still missing:" line after the empty fields as the person types.

```python exec
class Meeting(ui.State):
    planned: str = ""

    @ui.action
    def plan_meeting(self, values):
        self.planned = f"{values['subject']} on {values['held_on']}, replies by {values['deadline']}"
```

```python
class Meeting(ui.State):
    planned: str = ""

    @ui.action
    def plan_meeting(self, values):
        self.planned = f"{values['subject']} on {values['held_on']}, replies by {values['deadline']}"
```

```python demo
ui.form(
    title="Plan a meeting",
    missing=True,
    fields=[
        ui.field("subject", required=True),
        ui.field("held_on", kind="date", required=True, label="Day"),
        ui.field("deadline", kind="date", required=True, label="Replies by"),
    ],
    checks=[
        ui.check("Replies by a day before the meeting",
                 lambda values: values["deadline"] < values["held_on"], fields=["deadline", "held_on"]),
    ],
    submit=Meeting.plan_meeting,
    result=[ui.text(Meeting.planned)],
)
```

Choose a day, then a reply date after it: "Still missing: Replies by a day before the meeting".
Press **Plan meeting** anyway: the words are at **Replies by** and nothing is planned.

- **`holds(values)`** gets the values as the submit does, each read by its field's rules, and
  says whether the rule is kept. It is judged only once every field it names in `fields=` holds a
  value that passed its own rules -- an empty field is missing by itself, a date half typed is
  marked by its kind -- so it compares without guarding against `None`. A box's `False` is a
  value; a repeat with no rows is not.
- **The words say what is missing** while the rule is not kept: they are the line's, and the
  field's message at the press. In a wizard a rule is listed once all its fields are in the steps
  reached, and marked at its first field's step.
- **A button beside the submit** judges the rules as the submit does; with `needs=` only the
  rules whose fields it all needs (a draft is saved whatever order the dates are in).
- **A rule gets a copy of the values**: changing them changes nothing the handler receives.
- **A rule that raises** is your mistake: it is logged (once per opening of the form), and the form
  is not taken.
- `ui.fields(checks=)` takes them too. A [`ui.dialog`](/let-people-act/dialogs) judges itself
  with its `check=` handler.

When to use something else: a check that only matters when the form is sent belongs in the submit
handler; a field that narrows a choice searched on the server needs no handler (its `@ui.rows`
handler [takes `values`](#fields-that-depend-on-another)). The way out: RFDS's inputs in a
`ui.custom_block` with events of your own (`@ui.custom`).

### A file read as it is dropped

On a file field, `on_change=` runs once the server has taken a drop -- every check passed and the
files are staged -- and the handler finds them in `values` as `ui.StagedFile`s, which it may read
(`.read()`, `.open()`) to fill other fields. A refused drop runs nothing; the files stay in the
field until the form is sent, as always.

```python exec
import csv
import io


class Prices(ui.State):
    summary: str = ""
    imported: str = ""

    @ui.action
    def read_prices(self, values):
        staged = values["prices"]
        if staged is None:
            return
        rows = list(csv.DictReader(io.StringIO(staged.read().decode("utf-8", "replace"))))
        self.summary = f"{len(rows)} prices, from {staged.name}"

    @ui.action
    def import_prices(self, values):
        self.imported = f"Imported: {values['summary']}"
```

```python
import csv
import io


class Prices(ui.State):
    summary: str = ""
    imported: str = ""

    @ui.action
    def read_prices(self, values):
        staged = values["prices"]
        if staged is None:
            return
        rows = list(csv.DictReader(io.StringIO(staged.read().decode("utf-8", "replace"))))
        self.summary = f"{len(rows)} prices, from {staged.name}"

    @ui.action
    def import_prices(self, values):
        self.imported = f"Imported: {values['summary']}"
```

```python demo
ui.form(
    title="Import prices",
    fields=[
        ui.field("prices", kind="file", accept=[".csv"], max_mb=5, required=True, on_change=Prices.read_prices),
        ui.field("summary", value=Prices.summary, help="Worked out from the file as it arrives."),
    ],
    submit=Prices.import_prices,
    result=[ui.text(Prices.imported)],
)
```

Drop a CSV of prices: as soon as it is in, the summary reads "12 prices, from prices.csv".

### A field of a row that runs a handler

A field of a `ui.repeat` row takes `on_change=` too. Its handler takes the row's place before the
form's values, `def item_changed(self, row, values)`: `values["lines"][row]` is the row that changed,
among the rows as the submit would get them (empty rows skipped). It runs once for each row whose field
changed, in the rows' order; the rows follow their `value=` when the handler sets it.

```python exec
UNITS = {"Paper": "ream", "Ink": "bottle", "Toner": "cartridge"}


class Supplies(ui.State):
    lines: list[dict] = [{"item": "", "quantity": 1, "unit": ""}]
    template: list[dict] = []
    ordered: str = ""

    @ui.action
    def item_changed(self, row, values):
        lines = [dict(line) for line in values["lines"]]
        if not lines[row]["unit"]:                      # the person has not written a unit of their own
            lines[row]["unit"] = UNITS.get(lines[row]["item"] or "", "")
        self.lines = lines

    @ui.action
    def save_template(self, values):
        self.template = values["lines"]
        return ui.toast(f"Saved {len(values['lines'])} lines as the template.", tone="success")

    @ui.action
    def place_order(self, values):
        self.ordered = ", ".join(f"{line['quantity']} {line['unit']} of {line['item']}" for line in values["lines"])
```

```python
UNITS = {"Paper": "ream", "Ink": "bottle", "Toner": "cartridge"}


class Supplies(ui.State):
    lines: list[dict] = [{"item": "", "quantity": 1, "unit": ""}]
    template: list[dict] = []
    ordered: str = ""

    @ui.action
    def item_changed(self, row, values):
        lines = [dict(line) for line in values["lines"]]
        if not lines[row]["unit"]:                      # the person has not written a unit of their own
            lines[row]["unit"] = UNITS.get(lines[row]["item"] or "", "")
        self.lines = lines

    @ui.action
    def save_template(self, values):
        self.template = values["lines"]
        return ui.toast(f"Saved {len(values['lines'])} lines as the template.", tone="success")

    @ui.action
    def place_order(self, values):
        self.ordered = ", ".join(f"{line['quantity']} {line['unit']} of {line['item']}" for line in values["lines"])
```

```python demo
ui.form(
    title="Order supplies",
    fields=[ui.repeat("lines", [ui.field("item", options=list(UNITS), required=True,
                                         on_change=Supplies.item_changed),
                                ui.field("quantity", kind="number", required=True), ui.field("unit")],
                      value=Supplies.lines, max=6, add_label="Add a line")],
    submit=Supplies.place_order,
    buttons=[ui.button("Save as template", Supplies.save_template)],
    result=[ui.text(Supplies.ordered)],
)
```

Choose **Toner** in the first line: its unit becomes "cartridge". Add a line and choose **Paper**:
that line's handler runs, with `row` 1, and the first line keeps what it holds.

- **The server works out which row changed**, as it does for a field: the browser sends the whole
  form, never a row's name or number. A row left empty, or past `max=`, runs nothing.
- **Keep a row's handler cheap**: one change of the form can run it once for each row that changed,
  so up to `max=` times (at most 500). Work that takes long belongs to the submit.
- **`row` is checked**: the same handler's event sent straight runs only with a whole number naming
  one of the rows the checked values hold.
- A row's `on_change=` is refused in a [dialog](/let-people-act/dialogs): put it on a field of the
  dialog, whose handler reads the rows from `values`.

### A button that acts on what the form holds

`buttons=[ui.button("Save as template", Supplies.save_template)]` puts buttons beside the submit -
**Save as template** above. Each runs its `@ui.action` with what the form holds now, and the form is
not sent: no result, the files stay in their fields, and a person who goes on sends the form as
usual.

- **Its values are checked as the submit's**: a value that does not pass is shown at its field and the
  handler does not run. Choose an item in the first line, clear its quantity and press **Save as
  template**: the message is at that quantity, and nothing is saved. The checks read the submit's
  state - its rows and its options, the ones the form shows - even when the button's handler is on
  another state (a `Templates` state of its own), and so do a field's `on_change=` handlers.
- **It marks nothing else**: its refusal (`ui.Refuse`) is a toast, never the message above the submit
  button, and nothing counts as sent.
- It takes an `@ui.action` taking only `values`, with no values of its own and no `confirm=`, `ask=`,
  `opens=` or `to=` - those belong in the page's `actions=`. A wizard has none: its **Continue** judges
  one step at a time. `ui.fields` takes `buttons=` too.

A button that must run on a half-filled form says which fields it needs:
`ui.button("Save draft", Plans.save_draft, needs=["title"])`. Those must be filled for it; every
other field may be empty (a repeat may have no rows, a row of `ui.field_rows` its `required` is not
asked), and each value is still read by its kind - a date that is no date is still marked. So the
submit's fields can stay `required=True` while **Save draft** runs, and `ui.form(missing=True)`
names them as the person types ("Still missing: Title, Deadline"). A name the form does not hold
stops the page when it is built.

Use it for an action on unsent input - a template saved, a draft checked. An action that needs
nothing of the form goes in `actions=`. The way out: a raw button in a `ui.custom_block` whose
`@ui.custom` handler receives what you send it, and checks it itself.

## Rows the server gives, each its own field

`ui.field_rows("steps", QuarterClose.steps)` edits a fixed list of rows the server gives, where each
row is a field of its own kind - a date, a choice, a text, a number - all saved in one action. The rows
are a field of the handler's state, a list of dicts the load filled:

```python exec
class QuarterClose(ui.State):
    steps: list[dict] = []
    saved: str = ""

    @ui.load
    def open(self):
        self.steps = [
            {"key": "valuation", "label": "Valuation date", "kind": "date", "value": "2026-03-31",
             "required": True},
            {"key": "basis", "label": "Valuation basis", "kind": "choice", "options": ["Fair value", "Cost"],
             "value": "Fair value"},
            {"key": "copies", "label": "Printed reports", "kind": "number", "value": 2},
            {"key": "audited", "label": "Audited", "kind": "bool"},
            {"key": "note", "label": "Note to investors", "kind": "text", "help": "Shown on the cover page."},
        ]

    @ui.action
    def save_steps(self, values):
        steps = values["steps"]
        self.saved = f"Valued at {steps['valuation']} ({steps['basis']}), {steps['copies']} printed reports."
```

```python
class QuarterClose(ui.State):
    steps: list[dict] = []
    saved: str = ""

    @ui.load
    def open(self):
        self.steps = [
            {"key": "valuation", "label": "Valuation date", "kind": "date", "value": "2026-03-31",
             "required": True},
            {"key": "basis", "label": "Valuation basis", "kind": "choice", "options": ["Fair value", "Cost"],
             "value": "Fair value"},
            {"key": "copies", "label": "Printed reports", "kind": "number", "value": 2},
            {"key": "audited", "label": "Audited", "kind": "bool"},
            {"key": "note", "label": "Note to investors", "kind": "text", "help": "Shown on the cover page."},
        ]

    @ui.action
    def save_steps(self, values):
        steps = values["steps"]
        self.saved = f"Valued at {steps['valuation']} ({steps['basis']}), {steps['copies']} printed reports."
```

```python demo
ui.form(
    title="Close the quarter",
    load=QuarterClose.open,
    fields=[ui.field_rows("steps", QuarterClose.steps, label="Steps")],
    submit=QuarterClose.save_steps,
    result=[ui.text(QuarterClose.saved)],
)
```

Each row is drawn as its own input, starting from its value. Change the date and the copies and press
**Save steps**: the handler receives `values["steps"]` as `{"valuation": date(...), "basis": "Fair
value", "copies": 3, "audited": False, "note": ""}`, in the rows' order. Empty the date: "Enter a
value." is at that row, and nothing is saved.

- **A row** is `{"key", "label", "kind", "value"}`, with `"required": True` to ask for it,
  `"options"` (a list, or a dict of value to words) for a choice and `"help"` for a sentence under it.
  `kind` is `text` (the default), `number`, `date`, `year`, `bool` or `choice`. A row takes no
  placeholder: RFDS keeps hints out of the input, where they vanish as the person types, so what helps
  the person fill a row in is its `"help"` line under it.
- **The server decides what each row is**: when the form is sent it reads the rows the state holds
  then, and checks each value by that row's kind, `required` and options. The browser sends only the
  values, each beside its row's key; when the rows changed after the page drew them - another key at a
  place, or a row the page drew that the state no longer holds - the whole field is refused ("These
  rows changed while you edited them. Check them and send again."), so a value is never filed under
  another row, nor dropped without a word.
- **`max=`** rows are drawn (20 without it, at most 50). More rows, a row of another kind, or a key
  that is missing, used twice or not 1-64 letters, digits, `_` or `-` is a mistake in the code: the
  handler does not run, the person reads lex-app's sentence and the log says which field.
- It works in `ui.form`, [`ui.fields`](/let-people-act/steps-and-confirmations#a-form-in-a-step) and
  a [`ui.dialog`](/let-people-act/dialogs)'s `fields=`; with `missing=True` a required row left empty
  counts as missing.

A choice row with `"allow_new": True` keeps what the person typed when it is not an option - RFDS's
box offers it beside the options - and the handler gets the option, or that text with its spaces
collapsed (at most 200 characters).

A row edited elsewhere is of the kind `"dialog"`: `ui.field_rows("steps", Setup.steps,
opens=PARTICIPANTS)` draws its label and its value as a button - the value is the button's words,
the dialog's title while it is empty - that opens `PARTICIPANTS` for that row, the row's key its
first value (checked against the rows the state holds, as an item's key). The dialog's submit,
`def save_participants(self, key, values)`, writes the row's `"value"` in the state (a summary such
as "3 people"). The form never sends a dialog row's value: the handler gets the one the state holds,
and a `"required"` row still empty is marked "Fill this in.". Several dialogs:
`opens={"people": PEOPLE, "accounts": ACCOUNTS}` and `"dialog": "people"` on the row.

When not to use it: rows the person adds and removes, all of one shape, are a
[`ui.repeat`](#rows-the-user-adds); a value chosen among thousands is a searched
[`ui.field`](#a-choice-searched-on-the-server); rows the server keeps and changes one at a time are a
[table](/show-your-data/tables) with `row_actions=`. The way out: RFDS's inputs in a
`ui.custom_block`, with an `@ui.custom` handler that checks what it receives.

### Other cells beside a row, and rows a filter hides

A row often needs more than its input: where it stands, a button that acts on it, what a check found in it with a
way to accept each finding. `beside=` is a function of the row that returns those parts, drawn in the row's line
beside its input. A row whose `"hidden"` is `True` is not shown - a filter the server applies - and is still saved:

```python exec
class ClosingSteps(ui.State):
    steps: list[dict] = [
        {"key": "valuation", "label": "Valuation date", "kind": "date", "value": "2026-03-31", "state": "open",
         "findings": [{"id": "after", "text": "The date is after the quarter's end."}]},
        {"key": "basis", "label": "Valuation basis", "kind": "choice", "options": ["Fair value", "Cost"],
         "value": "Cost", "state": "done", "findings": []},
        {"key": "note", "label": "Note to investors", "kind": "text", "state": "open", "findings": []},
    ]
    only_open: bool = False
    said: str = ""

    @ui.action
    def remind(self, key):
        self.said = f"A reminder about {key} was sent."

    @ui.action
    def accept(self, key, finding):
        self.steps = [{**row, "findings": [one for one in row["findings"] if one["id"] != finding]}
                      if row["key"] == key else row for row in self.steps]

    @ui.action
    def filter_open(self):
        self.only_open = not self.only_open
        self.steps = [{**row, "hidden": self.only_open and row["state"] != "open"} for row in self.steps]

    @ui.action
    def save_steps(self, values):
        self.said = f"Saved: {', '.join(f'{key} = {value}' for key, value in values['steps'].items())}."
```

```python
class ClosingSteps(ui.State):
    steps: list[dict] = [
        {"key": "valuation", "label": "Valuation date", "kind": "date", "value": "2026-03-31", "state": "open",
         "findings": [{"id": "after", "text": "The date is after the quarter's end."}]},
        {"key": "basis", "label": "Valuation basis", "kind": "choice", "options": ["Fair value", "Cost"],
         "value": "Cost", "state": "done", "findings": []},
        {"key": "note", "label": "Note to investors", "kind": "text", "state": "open", "findings": []},
    ]
    only_open: bool = False
    said: str = ""

    @ui.action
    def remind(self, key):
        self.said = f"A reminder about {key} was sent."

    @ui.action
    def accept(self, key, finding):
        self.steps = [{**row, "findings": [one for one in row["findings"] if one["id"] != finding]}
                      if row["key"] == key else row for row in self.steps]

    @ui.action
    def filter_open(self):
        self.only_open = not self.only_open
        self.steps = [{**row, "hidden": self.only_open and row["state"] != "open"} for row in self.steps]

    @ui.action
    def save_steps(self, values):
        self.said = f"Saved: {', '.join(f'{key} = {value}' for key, value in values['steps'].items())}."
```

```python demo
ui.form(
    title="Close the quarter",
    fields=[ui.field_rows("steps", ClosingSteps.steps, label="Steps", beside=lambda row: [
        ui.status(row["state"], tones={"open": "info", "done": "success"}),
        ui.button("Remind", ClosingSteps.remind, row["key"]),
        ui.each(row["findings"], lambda finding: [
            ui.text(finding["text"]),
            ui.button("Accept", ClosingSteps.accept, row["key"], finding["id"]),
        ]),
    ])],
    submit=ClosingSteps.save_steps,
    actions=[ui.button("Only open steps", ClosingSteps.filter_open)],
    result=[ui.text(ClosingSteps.said)],
)
```

Change the basis, press **Only open steps** (the basis row goes), then **Save steps**: the basis you chose is
saved with the others.

- **`beside=`** returns one part or a list of them: a status or a tag, buttons, a `ui.menu`, a `ui.each` of the
  row's findings with an action each. The parts are built once for every row, as `ui.each`'s are, so a button that
  asks first (`confirm=`) has fixed words. Their handlers are their own: they never receive the form's values, and
  pressing them does not send the form.
- **Keyed by the row**: a `ui.pick` there, and a `ui.button` whose first value is `row["key"]`, run only for a row
  the state holds now - otherwise "This item is no longer here." and nothing runs.
- **`"hidden": True`** is the server's: the row's line is not shown, its input stays in the form, so its value is
  sent and checked by its kind with the others. A hidden row whose value does not pass is marked at its row and
  named above the rows - "Rows the filter hides need attention: Valuation basis." - so the person can show it and
  fix it. `hidden` is `True` or `False`; anything else is a mistake in the code (the handler does not run).
- **A filter, never a secret**: a hidden row - its label, its value, its options - still reaches the browser (its
  input must stay in the form to be saved), where the person's tools can show it and change it; what comes back is
  checked by its kind as any row's. A value the person may not see does not belong in the rows at all.
- What the server changes in a row's other cells - its state, its findings, `hidden` - keeps what the person
  typed in its input; a new `value` from the server shows.

When not to use it: cells that are only read, with an action per row, are a [table](/show-your-data/tables) with
`row_actions=`; a filter the person decides alone, with nothing to save, is a table's `filters=`. The way out: the
row's cells in a `ui.custom_block` beside a `ui.field_rows` without `beside=`, or RFDS's inputs with an
`@ui.custom` handler.

### A finding at a row, headings, zebra rows and sections

```python
class EventSetup(ui.State):
    morning: list[dict] = []
    evening: list[dict] = []
    evening_shown: bool = False
    evening_title: str = ""
    morning_saved: dict = {}

    @ui.load
    def open(self):
        self.morning = [
            {"key": "m-headcount", "label": "Headcount", "kind": "number", "value": 120,
             "finding": "More than the hall seats.", "state": "check"},
            {"key": "m-guests", "label": "Guests", "kind": "dialog", "value": "", "state": "open"},
        ]
        self.evening = [{"key": "e-guests", "label": "Guests", "kind": "dialog", "value": "", "state": "open"}]
        self.evening_shown, self.evening_title = True, "Evening"

    @ui.action
    def save_setup(self, values):
        self.morning_saved = values["morning"]  # {"m-headcount": 120, "m-guests": "Ada, Grace"}

    @ui.action
    def save_guests(self, key, values):     # one dialog for the guests rows of both lists
        for name in ("morning", "evening"):
            setattr(self, name, [{**row, "value": values["names"]} if row["key"] == key else row
                                 for row in getattr(self, name)])


GUESTS = ui.dialog("Guests", fields=[ui.field("names", required=True)], submit=EventSetup.save_guests)

ui.fields([
    ui.field_rows("morning", EventSetup.morning, label="Morning", opens=GUESTS, headings=["Setting", "State"],
                  zebra=True, beside=lambda row: ui.status(row["state"])),
    ui.field_rows("evening", EventSetup.evening, label=EventSetup.evening_title, opens=GUESTS,
                  visible=EventSetup.evening_shown),
], submit=EventSetup.save_setup, guard=True)
```

- **`"finding"`** on a row is a sentence the server worked out about it - "More than the hall seats." - drawn
  at the row as a problem is, while the last send left no problem there (a problem from the send takes its
  place until the next send). It stays until the server drops it from the row, and it never stops a send. It
  is text of at most 300 characters; anything else is a mistake in the code: it is dropped (not drawn) and the
  log says which row, and the send goes on.
- **`headings=["Setting", "State"]`** draws a heading over each column: the rows' inputs, then `beside=`'s parts
  - one heading without `beside=`, two with it; another number is refused when the page is declared.
- **`zebra=True`** lays every second shown row on the look's stripe (`stripe` in the
  [look's tokens](/make-it-your-app/look), light and dark, the ink and the muted words at 4.5:1 or more on it).
  A row the server hides counts for nothing, so the stripes stay even.
- **`visible=EventSetup.evening_shown`** shows the whole list only while that True/False field of the rows'
  state holds. The server reads it when the form is sent, whatever the browser drew: while it does not hold,
  the handler gets the list empty (`{}`) and nothing in it is read or checked. Its dialog and its `beside=`
  buttons open nothing and run nothing for its rows while it is hidden ("This item is no longer here."). The
  rows themselves still reach the browser, as a hidden row's do: a filter, never a secret.
- **Sections defined at run time**: with `label=` a state value and `visible=`, declare as many lists as the
  form may need and let the load fill and show the ones it uses.
- **One dialog for several rows lists**: `opens=GUESTS` on each list draws the same dialog for their dialog
  rows. Its key is checked against the rows each of those lists of one state holds now - a key none holds opens
  nothing and runs nothing, and a key two of them hold is refused ("This row's key is in two lists. Nothing was
  done.") and logged - so give the rows keys of their own across the lists (`"e-guests"`) and find the row
  by its key in the handler. The same goes for a `beside=` button's handler shared by several rows lists. A
  handler of a `ui.each` list's or a table's buttons still takes that list's keys only.

## Choose or add new

`allow_new=True` on a choice lets the user keep what they typed when it is not an option: RFDS's
box offers it as "Use ...". The handler receives `{"value": ..., "new": True}` for it, and
`{"value": option, "new": False}` for an option (the option itself, of its own type). It works
with fixed options, options from the state, and a choice searched on the server.

```python exec
class Tags(ui.State):
    said: str = ""

    @ui.action
    def tag_fund(self, values):
        tag = values["tag"]
        self.said = f"New tag: {tag['value']}." if tag["new"] else f"Tagged {tag['value']}."
```

```python
class Tags(ui.State):
    said: str = ""

    @ui.action
    def tag_fund(self, values):
        tag = values["tag"]
        self.said = f"New tag: {tag['value']}." if tag["new"] else f"Tagged {tag['value']}."
```

```python demo
ui.form(
    title="Tag a fund",
    fields=[ui.field("tag", options=["core", "value-add", "opportunistic"], allow_new=True, required=True)],
    submit=Tags.tag_fund,
    result=[ui.text(Tags.said)],
)
```

## Dates

`kind="date"` is RFDS's date input and arrives as a `datetime.date`; `kind="datetime"` is a day
and a time (the browser's own input in RFDS's field), arriving as a `datetime.datetime` in the
app's time zone. A value that is not a date is "Enter a date." at the field.

A date and time is the app's wall time, in the zone `LEX_TIME_ZONE` names (UTC when none is set),
the zone RFDS shows dates and times in -- not the zone of the person's computer. Its `value=`
is shown the same way: a fixed `datetime` or a state field holding one (with a time zone, as
Django gives it, or without one, meant in the app's zone) appears as that zone's wall time, to
the minute.

What arrives:

- **Sent back unchanged**, the field's value is exactly its `value=`: its seconds and their
  fraction, and in the hour the autumn clock change repeats, the right one of the two. The field
  carries its start beside what it shows, and the server takes it only when its wall time is
  what was sent.
- **Changed**, it is the minute the person chose, with no seconds, in the app's zone. A wall time
  in the repeated autumn hour is its first occurrence; one in the hour skipped in spring is
  moved forward by that hour.

## Before unsent input is lost

`ui.form(guard=True)` asks "Leave without sending?" before the page is left while the form holds
what was not sent: a reload, closing the tab, a link, the navigation, Back, another step of the
page. It compares what the form holds -- the files a file field holds included -- with what it held
when it opened or was last sent with success, so a form the user has not touched, or has just sent,
never asks -- also when its handler sends the user on (`return ui.goto(...)`): the browser leaves
only once the page has drawn the form as sent (a moment later, two frames), so the guard never takes
the navigation for unsent input. A browser holds a background tab's frames, so there the person is sent on
when the tab is shown again: later, never lost. A form whose handler refused (`ui.Refuse`) still holds what was
not taken, and asks.
Only the navigation waits for the end: a toast or a download the handler yields partway reaches the
browser at once. A
form whose `@ui.job` was started counts as sent from then on, unless the job is
`stop_on_leave=True` (leaving would stop it, so the guard still asks while it runs). The
account form above is guarded: type a name and click a link in the navigation. What a page step
holds starts over when its step closes (see [Steps on a page](/let-people-act/steps-and-confirmations#steps-on-a-page)):
the guard is what keeps it from being lost by a step change.

A form that is a part of a page asks the same: `ui.fields([...], submit=..., guard=True)` (or `guard="save"`)
puts the leave question on that form, and the page keeps its own heading - the part adds none.

`guard="save"` asks with three answers: **Save and continue**, **Discard** and **Back to editing**.
Save and continue sends the form exactly as its button does and leaves only once the server says it
was sent; a value marked at its field or a refusal keeps the person on the form, with what went
wrong shown. Pressed while an earlier send of the form still runs, it waits for that one and then
sends its own; only its own success leaves. The page is left the way the person meant: a link or
a step as written, Back as Back, Forward as Forward; when the browser does not say which way a
history move went, the person stays on the form (never sent the wrong way). A reload or a closed
tab still gets the browser's own question - a browser offers no third answer. It goes with an
`@ui.action` submit and a form without steps (a job's success comes
later; a wizard's Continue sends one step): elsewhere the page stops when it is built.

### A draft that survives a reload

`ui.form(draft=True)` keeps what the person types: 800 ms after their last change the browser sends
what the form holds, and the server keeps it as it keeps a `ui.private` value - in its memory,
never in the state Reflex stores, never in the browser's storage - for this tab, this person and
this page's address (another record's page is another address). When the page is opened again in
the tab - a reload included - the form is drawn from the draft. It goes when the form is sent with
success, on the guard's **Discard**, when the person signs out or another person signs in on the
tab, an hour after it was last kept or drawn from, and eight hours after it was first kept -- each draft
by itself. A tab keeps the drafts of ten forms (the oldest goes first), each of at most 5,000 names and
256 KB: a larger one is not kept. Input typed before the draft arrives wins: the form is then not redrawn.
In the browser it lives only while the page shows that address; moving to another record of the same
page asks again, and a form with no draft there starts from its own values. The submit checks restored
values as any input.

Some things are never kept: **files** (a file field starts empty - the person drops them again), a
choice searched on the server (only what the server offered may be chosen), and a field written
`ui.field("code", draft=False)`. Mark so anything as sensitive as a `ui.private` value - a
one-time code, an identity number: it is then kept nowhere, not in the browser either.

### Enter that does not send

`ui.form(enter_submits=False)` (and `ui.fields(..., enter_submits=False)`): Enter in a one-line
input does nothing, for a form filled in over time where a stray Enter would send it half done.
The submit button still sends it, and Enter in a text of several lines is a new line as before.

## Several lines of text

`ui.field("names", lines=5)` is a text box five lines high, as wide as the form: for notes, a
reason, or a list pasted from somewhere else. The handler still receives a `str`, with its line
breaks, trimmed at the ends; `values["names"].splitlines()` gives the lines.

```python exec
from lex import ui
from docs_site.sandbox.models import Fund


class LookUp(ui.State):
    _found: list[dict] = []
    _missing: list[dict] = []

    @ui.action
    def look_up(self, values):
        self._found, self._missing = [], []
        funds = {row["name"].casefold(): row for row in self.api.all(Fund)}
        for number, line in enumerate(values["names"].splitlines(), start=1):
            name = line.strip()
            fund = funds.get(name.casefold())
            if fund and all(row["id"] != fund["id"] for row in self._found):
                self._found.append({"id": fund["id"], "name": fund["name"], "vintage": fund["vintage"],
                                    "status": fund["status"]})
            elif name and not fund:
                self._missing.append({"id": number, "line": name})
        if not self._found:
            raise ui.Refuse("None of these lines is the name of a fund.", title="No fund found")

    @ui.rows
    def found(self):
        return self._found

    @ui.rows
    def missing(self):
        return self._missing
```

```python
from lex import ui
from myproject.models import Fund


class LookUp(ui.State):
    _found: list[dict] = []
    _missing: list[dict] = []

    @ui.action
    def look_up(self, values):
        self._found, self._missing = [], []
        funds = {row["name"].casefold(): row for row in self.api.all(Fund)}
        for number, line in enumerate(values["names"].splitlines(), start=1):
            name = line.strip()
            fund = funds.get(name.casefold())
            if fund and all(row["id"] != fund["id"] for row in self._found):
                self._found.append({"id": fund["id"], "name": fund["name"], "vintage": fund["vintage"],
                                    "status": fund["status"]})
            elif name and not fund:
                self._missing.append({"id": number, "line": name})
        if not self._found:
            raise ui.Refuse("None of these lines is the name of a fund.", title="No fund found")

    @ui.rows
    def found(self):
        return self._found

    @ui.rows
    def missing(self):
        return self._missing
```

```python demo
ui.form(
    title="Look up funds",
    fields=[ui.field("names", lines=5, required=True, help="One fund name a line.")],
    submit=LookUp.look_up,
    result=[
        ui.section("Found", ui.table(LookUp.found, columns=["name", "vintage", ui.column("status", kind="status")])),
        ui.section("Not found", ui.table(LookUp.missing, columns=["line"]), collapsed=True),
    ],
)
```

Paste these four lines and press **Look up**:

```text
Harbour Infrastructure
Cedar Venture III
Oak Partners
birch secondaries
```

Three funds are found. The third line is in **Not found (1)**, a section that stays closed
until you open it ([Laying out a result](/long-running-work/tools#laying-out-a-result)). Now enter only
`Oak Partners`: the handler refuses, and its message appears in the form, above the button.

- `lines=` goes with text only. On any other kind the page stops with an error saying so, and a
  number below 2 is refused where the field is written: one line is the default.
- `required=True` refuses a text of only spaces and empty lines, at the field.
- Without `max_length=` there is no limit on the length and no character count.

## A limit on the length

`max_length=280` on a text field -- one line or several -- stops the field at 280 characters and
counts them under it as they are typed ("12 / 280"). The server checks again when the form is
sent: a longer value is "At most 280 characters." at the field, and the handler does not run.

```python exec
class Notice(ui.State):
    posted: str = ""

    @ui.action
    def post_notice(self, values):
        self.posted = f"{values['headline']}: {values['body']}"
```

```python
class Notice(ui.State):
    posted: str = ""

    @ui.action
    def post_notice(self, values):
        self.posted = f"{values['headline']}: {values['body']}"
```

```python demo
ui.form(
    title="Post a notice to investors",
    fields=[
        ui.field("headline", max_length=60, required=True),
        ui.field("body", lines=4, max_length=280, required=True),
    ],
    submit=Notice.post_notice,
    result=[ui.text(Notice.posted)],
)
```

- The server counts the characters of the text trimmed at both ends, a line break as one -- as
  the browser counts it, though a form sends each line break as two characters -- which is never
  more than the browser counted: a text the field let through is never refused for its length.
  The handler receives the text as it was sent.
- A counter whose field starts from a state value that holds nothing starts at 0.
- `max_length=` is a whole number from 1 to 100,000, on a text field only; anything else is
  refused where the field is written.
- When to use something else: a limit that depends on other values (a longer note for a larger
  amount) is a check in the handler, which raises `ui.Refuse`.

## A choice on each item of a list

A decision per item - keep or drop each document, include each investor - where a whole form would be too much is
a `ui.pick` on each item of a keyed `ui.each`. Each change reaches a `@ui.action` at once, with the item's key:

```python exec
class Decisions(ui.State):
    documents: list[dict[str, str]] = [
        {"id": "1", "name": "Subscription agreement", "decision": "keep", "include": ""},
        {"id": "2", "name": "Side letter", "decision": "keep", "include": ""},
    ]

    @ui.action
    def decide(self, key, value):
        self.documents = [{**one, "decision": value} if one["id"] == key else one for one in self.documents]

    @ui.action
    def include(self, key, value):
        self.documents = [{**one, "include": "yes" if value else ""} if one["id"] == key else one
                          for one in self.documents]
```

```python
class Decisions(ui.State):
    documents: list[dict[str, str]] = [
        {"id": "1", "name": "Subscription agreement", "decision": "keep", "include": ""},
        {"id": "2", "name": "Side letter", "decision": "keep", "include": ""},
    ]

    @ui.action
    def decide(self, key, value):
        self.documents = [{**one, "decision": value} if one["id"] == key else one for one in self.documents]

    @ui.action
    def include(self, key, value):
        self.documents = [{**one, "include": "yes" if value else ""} if one["id"] == key else one
                          for one in self.documents]
```

```python demo
ui.section("Documents",
           ui.each(Decisions.documents, lambda doc: ui.pick(doc["name"], Decisions.decide, value=doc["decision"],
                                                            options={"keep": "Keep", "drop": "Drop"}), key="id"),
           ui.each(Decisions.documents, lambda doc: ui.pick("Include in the pack", Decisions.include,
                                                            value=doc["include"]), key="id"))
```

- **`ui.each(..., key="id")`** names the items' field that tells them apart; the items are a list field of a state,
  which the server reads.
- **`ui.pick(label, handler, value=, options=)`** is a choice of `options` (value to words), or without `options=` a
  tick box. `value=` is the item's field showing the current value.
- **The handler takes the key and the value**, both checked on the server before it runs: the key must be an item
  the state holds now and the value one the pick offers (a tick's `True` or `False`). Otherwise the person reads
  "This item is no longer here." or "That choice is not offered." and nothing runs. The page's build teaches the
  server which list a handler's keys come from, as the app starts, so the check holds in every process; one handler
  takes its keys from one list.

### An item of several parts

An item often needs more than one input: a tick, what was found in it - a line each, in its tone - a choice and a
button. The function given to `ui.each` returns a list of parts, drawn in order as the item's group:

```python exec
class Review(ui.State):
    documents: list[dict] = [
        {"id": "1", "name": "Subscription agreement", "include": True, "owner": "legal",
         "lines": [{"tone": "success", "text": "Signed by both parties."}]},
        {"id": "2", "name": "Side letter", "include": False, "owner": "",
         "lines": [{"tone": "warning", "text": "No date on page 2."}, {"tone": "info", "text": "3 pages."}]},
    ]
    opened: str = ""

    @ui.action
    def include(self, key, value):
        self.documents = [{**one, "include": value} if one["id"] == key else one for one in self.documents]

    @ui.action
    def assign(self, key, value):
        self.documents = [{**one, "owner": value} if one["id"] == key else one for one in self.documents]

    @ui.action
    def open_document(self, key):
        self.opened = f"Document {key} would open here."
```

```python
class Review(ui.State):
    documents: list[dict] = [
        {"id": "1", "name": "Subscription agreement", "include": True, "owner": "legal",
         "lines": [{"tone": "success", "text": "Signed by both parties."}]},
        {"id": "2", "name": "Side letter", "include": False, "owner": "",
         "lines": [{"tone": "warning", "text": "No date on page 2."}, {"tone": "info", "text": "3 pages."}]},
    ]
    opened: str = ""

    @ui.action
    def include(self, key, value):
        self.documents = [{**one, "include": value} if one["id"] == key else one for one in self.documents]

    @ui.action
    def assign(self, key, value):
        self.documents = [{**one, "owner": value} if one["id"] == key else one for one in self.documents]

    @ui.action
    def open_document(self, key):
        self.opened = f"Document {key} would open here."
```

```python demo
ui.section("Documents", ui.text(Review.opened), ui.each(Review.documents, lambda doc: [
    ui.pick(doc["name"], Review.include, value=doc["include"]),
    ui.messages(doc["lines"]),
    ui.pick("Owner", Review.assign, value=doc["owner"], options={"legal": "Legal", "operations": "Operations"}),
    ui.button("Open", Review.open_document, doc["id"]),
], key="id"))
```

- The group is the item's: with `key=` it is keyed by the item, so a list the server changes keeps each group with
  its item. `ui.messages(doc["lines"])` draws the item's lines, each in its tone.
- **A button whose first value is the item's key** (`doc["id"]`) is checked as a pick is: its `@ui.action` or
  `@ui.job` runs only for a key the state holds now - also after a `confirm=` or an `ask=` - and otherwise the
  person reads "This item is no longer here." A button's other values are its handler's to check, as anywhere.
- **Such a handler belongs to its list.** An event never says which button sent it, so the check holds for every
  call of the handler: it takes that list's keys only. lex-app decides this when the pages are built: a handler run
  by a keyed list's buttons and also placed anywhere else - a button of another list or of another page, a form's
  submit, a dialog opened elsewhere - stops the build, naming both places, whichever is built first. Give the other
  use a handler of its own (a method of a few lines calling the shared one). A handler that hands on to it
  (`return Review.open_document(key)`) is not a place the build can see: it is checked as a press is, so it passes
  a key the list holds.
- An empty list, a list inside the list, or a section in it stops the page when it is built.

When not to use it: an item that is a row of figures is a [table](/show-your-data/tables) with `expand=` for its
details; a decision that needs several values sent together is a [`ui.dialog`](/let-people-act/dialogs) the item's
button opens. The way out: one `ui.custom_block` per item, its buttons on `@ui.action`s that check the key.

For several values entered together and sent once, use a [form](#rows-the-user-adds); for a table's rows, `select=`
or `row_actions=`. The way out: raw inputs in a [custom block](/make-it-your-app/your-own-reflex) whose
`@ui.action` checks the key and the value itself.

## When the handler says no

A handler that cannot do what was asked raises `ui.Refuse("...")`, as any handler does. In a
form, its sentence is shown where the user is looking: above the submit button, under the
`title=` when the refusal has one, as the demo above shows. It stays there until the form is
sent again, and it is not also a toast.

```python
raise ui.Refuse("No order in this region has an invoice.", title="Nothing to export")
```

A check the server makes - or another system's finding - can be drawn at the field it is about, as
that field's own message: `raise ui.Refuse("", fields={"email": "This address is taken.",
"steps.valuation": "After the period."})`. A name is a field's key, or a `ui.field_rows` row as
`"<rows key>.<row key>"` (found among the rows the state holds); one the form does not hold marks
nothing and is logged. Without words of its own the refusal says "Check the marked fields." above
the submit. It works for a form's submit, a dialog's, and a button beside the submit.

When the user lacks what the handler's `requires=` names, or lex-app's API refuses a call, the
form shows that refusal the same way. An unexpected failure is still a toast with a
reference, since nothing in the form can fix it. Outside a form, a refusal is a toast with the
title as its first line ([`@ui.action`](/let-people-act/clicks#when-it-fails)).

## A choice searched on the server

A choice among thousands, or among names the user must not all see, cannot travel with the page.
Give `options=` a `@ui.rows` handler instead: as the user types, lex-app runs it on the server, as
the user, and sends the browser only a page of matches. Each row gives `id`, the value the
handler receives, and `label`, the words the user reads.

```python exec
from docs_site.sandbox.models import Commitment, Investor


class ByInvestor(ui.State):
    _rows: list[dict] = []

    @ui.rows
    def investors(self, search):
        found = self.api.list(Investor, search=search, ordering="name", per_page=50)
        return [{"id": row["id"], "label": row["name"]} for row in found]

    @ui.action
    def list_commitments(self, values):
        funds = {row["id"]: row for row in self.api.all(Fund)}
        found = self.api.all(Commitment, filters={"investor": values["investor"]}, ordering="signed_on")
        self._rows = [{"id": row["id"], "fund": funds[row["fund"]]["name"], "signed_on": row["signed_on"],
                       "amount": row["amount"], "currency": funds[row["fund"]]["currency"]} for row in found]

    @ui.rows
    def commitments(self):
        return self._rows
```

```python
from myproject.models import Commitment, Investor


class ByInvestor(ui.State):
    _rows: list[dict] = []

    @ui.rows
    def investors(self, search):
        found = self.api.list(Investor, search=search, ordering="name", per_page=50)
        return [{"id": row["id"], "label": row["name"]} for row in found]

    @ui.action
    def list_commitments(self, values):
        funds = {row["id"]: row for row in self.api.all(Fund)}
        found = self.api.all(Commitment, filters={"investor": values["investor"]}, ordering="signed_on")
        self._rows = [{"id": row["id"], "fund": funds[row["fund"]]["name"], "signed_on": row["signed_on"],
                       "amount": row["amount"], "currency": funds[row["fund"]]["currency"]} for row in found]

    @ui.rows
    def commitments(self):
        return self._rows
```

```python demo
ui.form(
    title="Commitments of an investor",
    fields=[ui.field("investor", options=ByInvestor.investors, required=True)],
    submit=ByInvestor.list_commitments,
    result=[ui.table(ByInvestor.commitments,
                     columns=["fund", ui.column("signed_on", label="Signed", kind="date"),
                              ui.column("amount", kind="money", currency="currency")],
                     totals={"amount": "sum"})],
)
```

Open the box: the first matches are already there. Type `fund` and the server's search leaves
the two investors whose names contain it. Choose one and press **List commitments**: the handler
receives the investor's `id`, a number, and lists their commitments.

- A rows handler that takes `search` receives what the user typed and searches itself. One
  without `search` returns every row, and lex-app matches the typed words against the labels.
- The browser gets at most 50 matches at a time, each its `id` and `label`: nothing else of the
  row. The first page is asked for when the field appears.
- **One search at a time per field.** What the user types while a search runs is not searched
  beside it: when the running search ends, the newest text is searched, and the texts typed in
  between never are. A field searches at most four times a second.
- **The matches are never stored** with the state, since a label is your data. After the browser
  loses its connection and gets it back, the field shows no matches until it is opened or typed
  into again, which searches anew.
- The server accepts only a value it offered to this browser tab, so a value made up in the
  browser is refused at the field ("Choose one of the options."). A value offered by an earlier
  search stays valid while the user types on -- also after the form's other values changed: an
  offer is not tied to the `values` it was searched with. In the visit planner above, the page
  empties the city when the region changes, but a submit sent with region Europe and Osaka (offered earlier, for Asia) is
  accepted. When the pair must match, the submit handler checks it again.
- The handler receives the row's `id` itself, of its own type: a number stays a number, a UUID
  stays a UUID.
- A searched choice starts empty and chooses one: `value=` and `kind="choices"` are refused when
  the page is built.
- It works in a form, in a wizard's step and in a button's `ask=`, like every field.

### A line about the list, groups, and an option that cannot be picked

The rows handler may say something about the list it searched, and shape each option:

```python
class Booking(ui.State):
    @ui.rows
    def rooms(self, search):
        found = [{"id": room.id, "label": room.name, "group": room.wing,
                  "note": f"{room.seats} seats",
                  "disabled": "Booked all day." if room.booked else ""}
                 for room in rooms_of(self.params["site"], search)]
        return ui.matches(found[:50], note=f"Showing {min(len(found), 50)} of {len(found)} rooms.")
```

- **`ui.matches(rows, note=...)`**: the note is shown under the field until its next search, as the
  server worked it out. A table's rows handler returns a plain list; `ui.matches` there is refused.
- **`"group"`**: a heading over the rows that follow with the same group, in the order given (sort
  them by group). Screen readers hear the group with each option.
- **`"note"`**: a second line under the option's label.
- **`"disabled"`**: the reason the option cannot be picked, a sentence. It is drawn disabled, with the
  reason as its second line, and the server never accepts it: it is left out of what the form takes,
  an earlier offer of the same value is withdrawn, and a form sending it is refused at the field in
  the reason's words -- also with `allow_new=True`, when the person types its value or its label as
  their own text (spaces and case do not matter); a label shared by a disabled and an enabled option
  is refused as typed text whatever the rows' order (pick the enabled one instead). The server keeps only digests of a disabled
  option's value and label with the stored state; its reason stays in the process's memory, so
  after a reconnect to another process the refusal says "This option cannot be chosen." instead.
- Each text is at most 300 characters; a reason that is not text is the handler's mistake (the
  field says the search failed, and the log says why).

## When something is wrong in the page

A form is checked when the page is built, and a mistake stops the app with a sentence that says
what to write instead: a submit handler that is a `@ui.load`, a handler whose last argument is not
named `values`, two fields with the same key, a `kind=` lex-app does not know, `lines=` on a field
that is not text, a searched choice with `value=` or `kind="choices"`, `tabs=True` without two
sections, or one handler used by two forms with different fields (a handler receives one set of
fields). So is a file field without `accept=`, `visible_when=` naming a later field or a text field,
`allow_new=` on anything but a choice, and a file or a searched choice inside `ui.repeat`. So is
`max_length=` on a field that is not text, `on_change=` that is not an `@ui.action` taking only
`values` (or is the form's own submit, or sits in a button's `ask=`; in a `ui.repeat` row, one taking
the row and `values`, outside a dialog), a `ui.repeat(value=)` that is neither a state value nor a list
of dicts keyed by the row's fields, a `buttons=` entry that is not a plain `ui.button` of an
`@ui.action` taking only `values` (or is on a wizard), and `ui.field_rows` over another state's field.

## When not to use it

- **Showing a record**: a [record page](/show-your-data/one-record). A form is for what a person enters.
- **One or two values asked before a click**: the button's `ask=[ui.field(...)]`, or a
  [`ui.dialog`](/let-people-act/dialogs) for a dialog of its own.
- **A model's record created or edited with all of lex-app's own fields and rules, as lex-app shows them**:
  lex-app's own form, framed with [`lex_view("investor/create")`](/make-it-your-app/inside-lex-app#lex-app-inside-a-dashboard).

## The way out to raw Reflex

1. **A field the kinds do not have**: there is no field of your own. Put RFDS's input (`rfds.text_input`,
   `rfds.money_input`, `rfds.multi_select`, ...) in a section's
   [`ui.custom_block`](/make-it-your-app/your-own-reflex#a-raw-component-inside-a-lex-ui-page), with an `@ui.custom` handler that receives
   its value: lex.ui checks only what it drew, so that handler checks the value itself.
2. **The whole form**: `rfds.form(...)` on a [raw page](/make-it-your-app/your-own-reflex), with raw handlers; or keep this form and place it
   in a raw page with [`ui.embed(ui.form(...), name=...)`](/make-it-your-app/your-own-reflex#parts-inside-a-raw-page).
