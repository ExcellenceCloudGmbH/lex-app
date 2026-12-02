---
title: "Tool pages: a form, a run, a result"
description: "A form whose submit runs for a while, shows its progress, and lays out what it produced."
api:
  - "ui.form"
  - "ui.export"
---

A form that starts work which takes a while is a tool page. It puts together a
[form](/let-people-act/forms) and a [job](/long-running-work/jobs).

## A tool: a form with a long run and a result

A tool is a form whose submit is an `@ui.job` and whose `result=` shows what the run produced. The
button turns into a progress bar while the job runs - with **Stop** when the job can stop (it yields, or calls
`self.progress`: [job options](/long-running-work/job-options#a-job-a-table-starts)) - and the result appears when
it succeeds.

```python exec
from lex import ui
from docs_site.sandbox.models import Commitment, Fund


class Signed(ui.State):
    _rows: list[dict] = []

    @ui.job
    def build_list(self, values):
        self._rows = []                     # before the first yield: an old result never shows
        funds = {row["id"]: row for row in self.api.all(Fund)}
        found = self.api.all(Commitment, ordering="signed_on")
        rows = []
        for i, row in enumerate(found, start=1):
            yield ui.progress(i / len(found), "Reading commitments")
            day = row["signed_on"]          # the API answers with the ISO text of the day
            if day and values["start"].isoformat() <= day <= values["end"].isoformat():
                fund = funds[row["fund"]]
                rows.append({"id": row["id"], "fund": fund["name"], "signed_on": day,
                             "amount": row["amount"], "currency": fund["currency"]})
        self._rows = rows

    @ui.rows
    def rows(self):
        return self._rows
```

```python
from lex import ui
from myproject.models import Commitment, Fund


class Signed(ui.State):
    _rows: list[dict] = []

    @ui.job
    def build_list(self, values):
        self._rows = []                     # before the first yield: an old result never shows
        funds = {row["id"]: row for row in self.api.all(Fund)}
        found = self.api.all(Commitment, ordering="signed_on")
        rows = []
        for i, row in enumerate(found, start=1):
            yield ui.progress(i / len(found), "Reading commitments")
            day = row["signed_on"]          # the API answers with the ISO text of the day
            if day and values["start"].isoformat() <= day <= values["end"].isoformat():
                fund = funds[row["fund"]]
                rows.append({"id": row["id"], "fund": fund["name"], "signed_on": day,
                             "amount": row["amount"], "currency": fund["currency"]})
        self._rows = rows

    @ui.rows
    def rows(self):
        return self._rows
```

```python demo
ui.form(
    title="Commitments signed",
    fields=[ui.field("start", kind="date", required=True), ui.field("end", kind="date", required=True)],
    submit=Signed.build_list,
    result=[ui.section("Signed in that period", ui.table(
        Signed.rows,
        columns=["fund", ui.column("signed_on", label="Signed", kind="date"),
                 ui.column("amount", kind="money", currency="currency")],
        totals={"amount": "sum"},
        export=True,
    ))],
)
```

Enter 2020-01-01 to 2021-12-31 and press **Build list**: the progress bar moves, then the table
appears with its totals. Send the form again and the old table goes until the new run succeeds.

- The submit button is named after the handler: `build_list` reads **Build list**.
- The result stays until the form is sent again or the user opens the page again. A reload, or a
  lost connection that comes back, is not opening it again: the result stays. With
  `ui.form(..., keep=True)` it is still there when the user comes back:
  [Keep a result private](/long-running-work/private-results#a-result-that-waits-for-the-user).
- Keep what the result shows in the state. Large data goes in a field whose name starts with `_`:
  it stays on the server and never reaches the browser. A `@ui.rows` handler reads it. Personal
  data goes in a [`ui.private`](/long-running-work/private-results) field, which also stays out of the
  stored state.
- A job's changes before a `yield` are kept even if the job is refused later. Clear the old result
  before the first `yield`, as above.

## Laying out a result

A result can hold what a section holds, or `ui.section`s. A section in a result has a heading of
its own, so it can be closed, take its title from the state, and carry buttons.

```python exec
class Vintages(ui.State):
    summary: str = "Summary"
    count: int = 0
    largest: str = ""
    _funds: list[dict] = []

    @ui.action
    def look(self, values):
        self._funds = self.api.all(Fund, filters={"vintage__gte": values["since"]}, ordering="vintage")
        self.count = len(self._funds)
        self.largest = max(self._funds, key=lambda row: row["size"])["name"] if self._funds else ""
        self.summary = f"Summary: {self.count} funds since {values['since']}"

    @ui.rows
    def funds(self):
        return self._funds

    @ui.action
    def show_list(self):
        return ui.scroll_to(Vintages.funds)
```

```python
class Vintages(ui.State):
    summary: str = "Summary"
    count: int = 0
    largest: str = ""
    _funds: list[dict] = []

    @ui.action
    def look(self, values):
        self._funds = self.api.all(Fund, filters={"vintage__gte": values["since"]}, ordering="vintage")
        self.count = len(self._funds)
        self.largest = max(self._funds, key=lambda row: row["size"])["name"] if self._funds else ""
        self.summary = f"Summary: {self.count} funds since {values['since']}"

    @ui.rows
    def funds(self):
        return self._funds

    @ui.action
    def show_list(self):
        return ui.scroll_to(Vintages.funds)
```

```python demo
ui.form(
    title="Funds by vintage",
    fields=[ui.field("since", options=[2018, 2020, 2022], required=True)],
    submit=Vintages.look,
    result=[
        ui.section(Vintages.summary,
                   ui.fact("Funds", Vintages.count, kind="number"),
                   ui.fact("Largest", Vintages.largest),
                   collapsed=True,
                   actions=[ui.button("Show the list", Vintages.show_list)]),
        ui.section("Funds", ui.table(Vintages.funds, columns=["name", "vintage", ui.column("status", kind="status")])),
    ],
)
```

Choose 2020 and press **Look**: the closed section is titled "Summary: 4 funds since 2020". Open
it: its facts appear, and its **Show the list** button brings the table into view.

**`collapsed=True`** keeps a section closed until the user opens it, for a detail most users
skip - the lines that matched nothing in [Several lines of text](/let-people-act/forms#several-lines-of-text). It opens
and closes in the browser, without asking the server.

- What it holds appears when the user first opens it, and stays, so a chart in it fits the space
  it is shown in.
- A table is the exception: it reads its rows at once, so that the closed section's title can say
  how many there are, "Not found (1)". A closed section without a table shows its title alone.
- It works in a form's `result=` and in a section shown on its own with
  [`ui.embed`](/make-it-your-app/your-own-reflex). A record page's sections are always open, and
  `collapsed=True` there stops the page with an error that points to `tabs=True`.

**A title from the state**, `ui.section(Vintages.summary, ...)`, is a field your handler fills: a
title with a count, "Lines (12)". It works wherever the section has a heading of its own - a
form's result, `ui.embed`. A record page lists its sections under "On this page" and a tab names
its section, both with fixed words, so a state title there stops the page with an error.

**`actions=[ui.button(...)]`** puts buttons, or links, in the section's heading. In a closed
section they appear when it is opened, never on the closed heading itself, which is the one place
a user clicks to open it. A record page's section and a tab have no heading of their own: there
`actions=` stops the page, saying to put the buttons inside the section or in the page's
`actions=`.

### Bringing a part into view

A handler returns **`ui.scroll_to(...)`** to bring a part of the page into view, as the demo's
**Show the list** does:

```python
return ui.scroll_to("Errors found")          # the section with that title
return ui.scroll_to(Vintages.funds)          # the table over that @ui.rows handler
```

- A section is named by its title, as the page names it. Two sections of one title on a page
  get two ids, and `ui.scroll_to` reaches the first. A title with no letters an address can hold
  ("История") gets an id of its own from its words, so each such section is found as itself.
- A table is named by its `@ui.rows` handler. Two tables over one handler on a page get two ids
  (each live table watches its own), and `ui.scroll_to` reaches the first. A model table cannot be named: name the section
  that holds it.
- A section whose title is a state value is reached through a table it holds.
- A part that is not on the page is not scrolled to, and nothing fails.
- It happens in order with the handler's other results: a toast, then the scroll.

### Tabs

**`ui.form(..., tabs=True)`** shows the result's sections one at a time, as tabs, the way
`tabs=True` does on a [record page](/show-your-data/one-record). Each section's title is its tab:

```python exec
class ByStatus(ui.State):
    has_closed: bool = False
    _open: list[dict] = []
    _closed: list[dict] = []

    @ui.action
    def sort_funds(self, values):
        funds = self.api.all(Fund, filters={"vintage__gte": values["since"]}, ordering="name")
        self._open = [row for row in funds if row["status"] != "closed"]
        self._closed = [row for row in funds if row["status"] == "closed"]
        self.has_closed = bool(self._closed)

    @ui.rows
    def open_funds(self):
        return self._open

    @ui.rows
    def closed_funds(self):
        return self._closed
```

```python
class ByStatus(ui.State):
    has_closed: bool = False
    _open: list[dict] = []
    _closed: list[dict] = []

    @ui.action
    def sort_funds(self, values):
        funds = self.api.all(Fund, filters={"vintage__gte": values["since"]}, ordering="name")
        self._open = [row for row in funds if row["status"] != "closed"]
        self._closed = [row for row in funds if row["status"] == "closed"]
        self.has_closed = bool(self._closed)

    @ui.rows
    def open_funds(self):
        return self._open

    @ui.rows
    def closed_funds(self):
        return self._closed
```

```python demo
ui.form(
    title="Funds by status",
    fields=[ui.field("since", options=[2018, 2020, 2022], required=True)],
    submit=ByStatus.sort_funds,
    tabs=True,
    result=[
        ui.section("Not closed", ui.table(ByStatus.open_funds, columns=["name", "vintage", "status"])),
        ui.section("Closed", ui.table(ByStatus.closed_funds, columns=["name", "vintage"]),
                   visible=ByStatus.has_closed),
    ],
)
```

Choose 2018 and press **Sort funds**: two tabs, and **Closed** lists the one closed fund. Choose
2020 and send it again: no fund since 2020 is closed, and the **Closed** tab is gone.

- What comes before the first section is shown above the tabs; anything after a section is
  refused.
- It needs two or more sections, each with its own fixed title, and none of them `collapsed=True`.
- `visible=` on a section takes a permission, such as `visible=ui.read(Investor)`: a user without
  it does not get that tab. Or a state value, as **Closed** above: the tab shows while it is true.
  The page opens on its first tab, so a state value there is refused: put a tab that is always
  there first.
- A table in a tab reads its rows when its tab is opened.

## Prepare, then download

A file that takes a while to make - every signed PDF in one ZIP, a year of statements - is prepared on request,
and the person takes it when it is ready. `ui.export` is that card: **Prepare**, the run's progress, then
**Download** and **Prepare again**. Its `prepare=` is a [job](/long-running-work/jobs) with a
[workspace](/long-running-work/workspace) that stages the file and returns `ui.download(file=...)`:

```python exec
import csv
import io
import time

from lex import ui
from docs_site.sandbox.models import Commitment

EXPORTS = ui.workspace("exports")


class Statements(ui.State):
    @ui.job(workspace=EXPORTS)
    def build_csv(self):
        rows = self.api.all(Commitment)
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["id", "fund", "investor", "amount", "signed_on"])
        for done, row in enumerate(rows, start=1):
            time.sleep(0.2)
            writer.writerow([row["id"], row["fund"], row["investor"], row["amount"], row["signed_on"]])
            yield ui.progress(done / len(rows), f"{done} of {len(rows)} commitments")
        area = self.workspace(EXPORTS)
        return ui.download(file=area.stage_file("commitments.csv", out.getvalue().encode()))
```

```python
import csv
import io
import time

from lex import ui
from myproject.models import Commitment

EXPORTS = ui.workspace("exports")


class Statements(ui.State):
    @ui.job(workspace=EXPORTS)
    def build_csv(self):
        rows = self.api.all(Commitment)
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["id", "fund", "investor", "amount", "signed_on"])
        for done, row in enumerate(rows, start=1):
            time.sleep(0.2)
            writer.writerow([row["id"], row["fund"], row["investor"], row["amount"], row["signed_on"]])
            yield ui.progress(done / len(rows), f"{done} of {len(rows)} commitments")
        area = self.workspace(EXPORTS)
        return ui.download(file=area.stage_file("commitments.csv", out.getvalue().encode()))
```

```python demo
ui.section(
    "Exports",
    ui.export("Every commitment", about="All commitments as one CSV file.", prepare=Statements.build_csv),
)
```

Press **Prepare**: the card shows the progress with **Stop** (the job yields, so it can stop; a job that neither
yields nor calls `self.progress` shows no Stop); when the file is ready, its name and size with
**Download** and **Prepare again**. A failure is said in its words, with **Prepare again**.

- The card's state is the job's latest [outcome](/long-running-work/job-options) and the file it staged, nothing
  else: there is no "ready" flag to keep right. A file that was removed, or went with its area (idle, sign-out, a
  restart), is no longer offered: the card says Prepare again.
- The file is not sent when the job ends. **Download** asks the server for a fresh link to the person's own file;
  anyone else who has the link gets "not found".
- `prepare=` must be a `@ui.job(workspace=...)`; anything else is refused when the page is built.

For a file made in a moment, return `ui.download(...)` from a button's handler instead. The way out:
`ui.outcome(Statements.build_csv)` and buttons of your own in a `ui.custom_block`.

### A file for the record shown, or one stored earlier

On a page that shows one of many records - `/funds/[key]` - a prepared file belongs to the record it was made
for. `record="key"` names the page parameter that says which record that is; `stored=` offers a file kept earlier
without running the job:

```python exec
from docs_site.sandbox.models import Fund


class FundReport(ui.State):
    @ui.job(workspace=EXPORTS)
    def make_report(self):
        fund = self.api.get(Fund, self.params.key)
        text = f"{fund['name']}: vintage {fund['vintage']}, size {fund['size']} {fund['currency']}.\n"
        return ui.download(file=self.workspace(EXPORTS).stage_file(f"fund-{self.params.key}.txt", text.encode()))

    def _stored_report(self):
        try:
            found = self.api.file(Fund, self.params.key, "report")
        except ui.ApiError as error:
            if error.status == 404:
                return None                                     # nothing stored yet: the card offers Prepare
            raise
        if "data" not in found:
            return None                                         # kept at an address of its own: link to found["url"]
        return ui.download(data=found["data"], filename=f"fund-{self.params.key}-report.txt")
```

```python
from myproject.models import Fund


class FundReport(ui.State):
    @ui.job(workspace=EXPORTS)
    def make_report(self):
        fund = self.api.get(Fund, self.params.key)
        text = f"{fund['name']}: vintage {fund['vintage']}, size {fund['size']} {fund['currency']}.\n"
        return ui.download(file=self.workspace(EXPORTS).stage_file(f"fund-{self.params.key}.txt", text.encode()))

    def _stored_report(self):
        try:
            found = self.api.file(Fund, self.params.key, "report")
        except ui.ApiError as error:
            if error.status == 404:
                return None                                     # nothing stored yet: the card offers Prepare
            raise
        if "data" not in found:
            return None                                         # kept at an address of its own: link to found["url"]
        return ui.download(data=found["data"], filename=f"fund-{self.params.key}-report.txt")
```

```python
@ui.page("/funds/[key]", requires=ui.read(Fund))
def fund():
    return ui.record(title="Fund", sections=[ui.section("Report", ui.export(
        "Report", prepare=FundReport.make_report, record="key", stored="_stored_report"))])
```

`self.api.file` gives a record's file as `{"data": bytes}`, or `{"url": ...}` when a storage serves it itself; it
refuses with status 404 when the record has none.

- **`record=`**: the run keeps the parameter's value as the server read the page's address with the start's event:
  the address the person's browser reported, so it decides only which of the person's own files is shown. The card
  offers the file only while its page shows that record. Opened on another record, the card drops the outcome and
  removes the file, so record 7's report never shows on record 8's page; any other page (the list of funds, a page
  without the card) leaves it as it is, and back on record 7 it is still there. A run still going when the person
  moves to another record shows its progress until it ends, then goes the same way. The card must be on a page
  lex-app builds - a `@ui.page`, a `lex_page` or a [`ui.raw_build`](/make-it-your-app/your-own-reflex) page - so that
  it knows that page; in a page added with a plain `app.add_page(fn)` a `record=` card stops the page with that
  sentence.
- **`stored=`** names a method of the job's own state (start it with `_`: a public method would be a handler the
  browser could call) for a file made earlier - yesterday's report - that should not be made again just to be
  offered: for a job that writes, running it again is not the same thing. When the card opens and has nothing to
  offer, lex-app calls it on the server, as the person and under the job's `requires=`, on a read-only copy of the
  state (what it assigns is dropped). It returns `ui.download(data=..., filename=...)` or `None`. A file is staged
  in the job's area and offered as a prepared one, with **Download** and **Prepare again**; a failure is the card's
  failed outcome, with a reference and **Prepare again**. It is called only when the card opens with nothing to
  offer, so a stored file is read once.

Leave `record=` out on a page that is not about one record (an export of everything), and `stored=` out when
nothing is kept between runs. The way out is the same: `ui.outcome(...)` and buttons of your own in a custom block.
