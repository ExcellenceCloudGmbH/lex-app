---
title: "Ask for input with a form"
description: "A page where the user enters something and a handler receives it, checked and typed."
api:
  - "ui.form"
  - "ui.field"
  - "ui.repeat"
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
`ui.StagedFile`.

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
  20). With one, a new drop replaces the file; with several, the handler gets a `list`.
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
  is the most (20 without it, at most 50). **Add a holder** stops there; **Remove** shows on every
  row while there are more than `min=`.
- **`grow=True`** adds an empty row as the user types into the last one, for a list typed in
  quickly.
- **A row left empty is skipped**; every other row's fields are checked like any field.
- A row holds text, numbers, dates, boxes and choices from fixed options. A file or a choice
  searched on the server goes beside the rows.
- Rows the server keeps -- records already saved -- are a [table](/show-your-data/tables) with
  `row_actions=` instead.

## Fields that depend on another

`visible_when=("reason", "Other")` shows a field only while the field `reason` has that value (or
one of a list of values). The browser decides from what the user chose, at once; the server
decides again: a hidden field's value arrives empty, whatever was sent, and `required=` is not
asked of it. The field named is a choice, several choices or a box written before it.

A choice searched on the server can depend on another too: its `@ui.rows` handler takes `values`,
what the earlier choices and boxes of the form hold now, checked as the form checks them. When one
of them changes, the field empties and searches again.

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
the navigation for unsent input; one whose handler refused (`ui.Refuse`) still holds what was not taken, and asks.
Only the navigation waits for the end: a toast or a download the handler yields partway reaches the
browser at once. A
form whose `@ui.job` was started counts as sent from then on, unless the job is
`stop_on_leave=True` (leaving would stop it, so the guard still asks while it runs). The
account form above is guarded: type a name and click a link in the navigation. What a page step
holds starts over when its step closes (see [Steps on a page](/let-people-act/steps-and-confirmations#steps-on-a-page)):
the guard is what keeps it from being lost by a step change.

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
- There is no limit on the length and no character count.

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

## When something is wrong in the page

A form is checked when the page is built, and a mistake stops the app with a sentence that says
what to write instead: a submit handler that is a `@ui.load`, a handler whose last argument is not
named `values`, two fields with the same key, a `kind=` lex-app does not know, `lines=` on a field
that is not text, a searched choice with `value=` or `kind="choices"`, `tabs=True` without two
sections, or one handler used by two forms with different fields (a handler receives one set of
fields). So is a file field without `accept=`, `visible_when=` naming a later field or a text field,
`allow_new=` on anything but a choice, and a file or a searched choice inside `ui.repeat`.
