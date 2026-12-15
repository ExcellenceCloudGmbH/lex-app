---
title: "Tables: columns, filters, selection, groups"
description: "Tables for a page, from a model or from rows you provide."
api:
  - "ui.table"
  - "ui.column"
  - "@ui.rows"
  - "ui.chips"
  - "ui.switch_filter"
  - "ui.find"
---

`ui.table` shows rows on a page: from a `@ui.rows` handler on your state, or straight from a model.
lex-app pages them (25 rows a page), sorts them by column, shows an error in place if reading
fails and "No rows match" with a way to clear the search. Only the fields the table uses reach
the browser.

## Rows from a handler

A `@ui.rows` handler returns every row, as a list of dicts, each with an `id` (or give the table
`key=` to name another field that tells rows apart). lex-app calls it
as the user when the table appears, and again on refresh and after an action of the same state;
it then searches, filters, sorts and pages the rows itself. The handler only reads: setting a
field of the state there fails. How long lex-app keeps the rows it gave is in
[When the handler runs again](#when-the-handler-runs-again).

Return every row, not one page: `self.api.list` returns one page of records at a time (25 by
default), so a handler that returns it directly shows, searches and totals only that page.
`self.api.all` reads every matching record, up to 10,000; see
[Every record](/show-your-data/records#every-record).

```python exec
from lex import ui
from docs_site.sandbox.models import Commitment, Fund, Investor


class Commitments(ui.State):
    @ui.rows
    def rows(self):
        funds = {row["id"]: row for row in self.api.all(Fund)}
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "fund": funds[row["fund"]]["name"],
             "amount": row["amount"], "currency": funds[row["fund"]]["currency"]}
            for row in self.api.all(Commitment, ordering="-amount")
        ]
```

```python
from lex import ui
from myproject.models import Commitment, Fund, Investor


class Commitments(ui.State):
    @ui.rows
    def rows(self):
        funds = {row["id"]: row for row in self.api.all(Fund)}
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "fund": funds[row["fund"]]["name"],
             "amount": row["amount"], "currency": funds[row["fund"]]["currency"]}
            for row in self.api.all(Commitment, ordering="-amount")
        ]
```

```python demo
ui.table(
    Commitments.rows,
    columns=["investor", "fund", ui.column("amount", kind="money", currency="currency")],
    search=True,
    totals={"amount": "sum"},
    export=True,
)
```

`search=True` adds a search box over the table's text columns and its `tags` columns; case and
accents do not count ("zurich" finds "Zürich"). `totals={"amount": "sum"}` adds a
totals row over every matching row, not only the visible page - one per currency, since these
commitments are in euros and dollars. Search for "Rhine" and the totals follow. `export=True`
adds an export menu: the file holds every matching row, as the search left them.

A handler that takes a `search` argument receives the search text and does the search itself, for
a ranked search or a search in another system:

```python
@ui.rows
def rows(self, search):
    return my_search(self.user, search)
```

## When the handler runs again

A table over a `@ui.rows` handler keeps the rows the handler gave in the server's memory, for that
browser tab, user and table, and turns pages, sorts, filters and searches among them there. A page
turn or a sort does not call the handler again. It is called again when:

- the table appears, or its page opens again (a new record on the same page);
- `ui.refresh(State.rows)` is returned, an action of the same state succeeds, or a job of it ends
  without failing (a load, or a handler that fails, reads nothing again);
- the user opens a page anew (a new visit);
- a search is typed, if the handler takes a `search` argument and searches itself;
- the rows have not been used for 10 minutes, or the table has left the screen.

Each time the handler is called again, a row open with its [details](#a-row-s-details) has its details read
again too, so they never show what the data said before. A handler that searches for itself has the rows of
the search shown kept, and its rows without a search when `totals_of_all=True` sums them: typing a search
does not keep a copy per word typed.

So when a handler changes what **another** state's rows handler reads, it returns
`ui.refresh(Other.rows)`: the table over `Other.rows` reads its rows again only then. See
[Keep other tables up to date](/let-people-act/keep-tables-current).

The rows are kept in the memory of the server process that read them, never in a stored state,
like a [private value](/long-running-work/private-results); with several server processes, each
keeps its own.

## Who a table reads for

On a `@ui.page` with `requires=`, its tables read rows only for users the page's `requires=`
grants: permissions from the user's Keycloak grants, and [rules](/who-can-do-what/permissions#a-rule-of-your-own)
asked on a worker thread with the page's values. A refused user sees no table on the page, but a
table's events can be sent by name, so every read asks first, model tables and rows tables alike.
Refused, nothing is read, and the table shows the refusal's sentence.

A table on a `@ui.dashboard` or in `ui.embed` has no page `requires=` to follow: the rows handler's
own `requires=` and lex-app's API, which acts as the user, guard what it reads.

## What reaches the browser, and what is kept

The rows a table shows reach the browser, as everything a page shows does. They are never stored
with the state: Reflex keeps each user's state in Redis (on disk while you develop), and every
`ui.table` - over a `@ui.rows` handler or a model - leaves out of it the page of rows it shows, its
totals, its filters' choices and its rows' addresses. So a table over a
[`ui.private`](/long-running-work/private-results) value keeps the rows' content out of the store too, though
not every value of it: the keys of the rows ticked (`select=`) and of the rows open with their details
(`expand=`), the values chosen in its filters, and the group values of its open, shown-in-full or ticked
groups (`group_by=`) are stored with the table's state. Key a private table by an id rather than a
person's name, and filter or group it by something that is not personal, when that matters.

What is kept is how the user left the table: the page, the sort, the search, the filters and the
row count. When the browser loses its connection and gets it back, every table reads its rows
again, from where the user left them: on a `@ui.page`, a `@ui.dashboard` and in
[`ui.embed`](/make-it-your-app/your-own-reflex#parts-inside-a-raw-page) alike.

- **The cost**: after a reconnect, or when another of the server's workers answers the user, the
  table reads its rows again: from the server's memory while that process still keeps a rows
  handler's rows, otherwise the handler runs, or lex-app's API is asked, once more.
- What the user typed in the search box and chose in a filter is stored, as the table's state.
- A table drawn with `lex_table` on a [raw page](/make-it-your-app/your-own-reflex) still stores its
  rows, since no lex.ui page tells it to read them again.
- What a browser sends a table or a grid over a model (`ui.table(Model)`, and `lex_table` or
  `lex_grid` on a raw page) filters only on the model's own fields. lex-app alone sets the page,
  the page size and the order it asks its API for: a filter named `perPage`, `page`, `ordering`,
  `as_of`, `serializer`, `pk_only`, `format` or `api_key` is refused when the browser sets it, and left
  out of the request when it arrives any other way (a filter the table already holds), so no browser
  makes the server read every row at once or answer in another form.

## Columns

`columns=` lists field names, or `ui.column(...)` for a column that needs more than its name.
The first column names the row, so it is shown as plain text.

```python
ui.column("amount", kind="money", currency="EUR")       # a fixed currency code
ui.column("amount", kind="money", currency="currency")  # the row's field that holds the code
ui.column("status", kind="status", tones={"open": "info", "late": "warning"})
ui.column("signed_on", label="Signed", kind="date")
```

- **`kind=`** says what the values are: `text`, `number`, `money`, `percent`, `date`, `datetime`,
  `status` (a word with a tone), `tag` (one label), `tags` (a list of labels), `progress` (a share from
  0 to 1, drawn as a progress bar), `name` (a person's
  or a company's name) or `code` (a short identifier such as an order number, kept
  narrow). There is no width argument: a number, an amount, a share and a date column is as wide as its
  values, the text columns share the rest, and the first column (the row's name) keeps room for a name on one line.
- **A `date` column** shows a day. lex-app's API answers a date and time field as an instant
  (`"2024-03-30T23:00:00+00:00"`); the column shows its day in lex-app's time zone (`LEX_TIME_ZONE`) - 23:00 UTC on
  30 March is 31 March in Berlin. A `ui.fact` or a `ui.stat` of `kind="date"` does the same.
- **A `number` column** without `digits=` shows a whole number without decimals ("4", never "4.00") and any other
  with two, as a `ui.fact` and a `ui.stat` do.
- **`progress`** shows `0.4` as a bar named by the column's heading ("40%"); a value outside 0 to 1 is
  cut to it (a percent written `40` shows a full bar: give the share, `0.4`), and an empty cell - or
  one that holds no number, such as "n/a" - shows the empty mark. The first column cannot be one. A group row's
  cell may be one too: `group_cells={"done": lambda rows: sum(r["done"] for r in rows) / len(rows)}`
  gives the group's share, worked out from all its rows. An export holds the share as a ratio.
- **`label=`** is the column's heading; by default it is the field name with spaces for
  underscores, capitalized (`signed_on` becomes "Signed on").
- **`tones=`** goes with `kind="status"`: which tone each word gets. A word it does not name takes the tone
  its meaning has - "Done" and "Approved" success, "Waiting" and "Pending" warning, "Failed" danger,
  "Running" info - and any other word is neutral, so `tones=` is needed only for your own words (here
  "investing" and "fundraising"), or to take a meaning back: `tones={"open": "neutral"}`.
- **`show=`** draws a cell no kind describes: a function of the row that returns `ui.text`,
  `ui.status`, `ui.link` or `ui.button` - a value as the button that changes it,
  `show=lambda row: ui.button(row["region"], row["id"], opens=CHOOSE)`
  ([a button that is the item's value](/let-people-act/dialogs#a-button-that-is-the-item-s-value)). Its first value
  `row["id"]` is checked on the server against the rows the table holds for this person now - the dialog opens, and
  its handler runs, for such a row only - so a `ui.button` in a cell goes on a `@ui.rows` table (a model table
  refuses it when it is built), and its handler is that table's (it sits nowhere else).
- **`tag=`** draws another field of the row as a small tag beside the cell's text - "3 records" beside a name
  ([below](#a-tag-beside-a-cell-s-text)).

A table's columns share the width it has. While every value fits on its line, it stays there; when they would not
fit, a text cell wraps between its words (never inside one) before the table scrolls, while numbers, amounts,
shares and dates keep their one line. Only when the columns do not fit even then does the table scroll sideways.
The first column stays in place while the table scrolls sideways, on every table, with nothing to
write: it names the row, so the reader never loses track of which row they are reading.

A progress column, with a cell that holds no number:

```python exec
class Closing(ui.State):
    @ui.rows
    def rows(self):
        return [{"id": 1, "fund": "Northbridge Growth I", "done": 0.8},
                {"id": 2, "fund": "Birch Secondaries", "done": 0.35},
                {"id": 3, "fund": "Harbour Infrastructure", "done": "n/a"}]
```

```python
class Closing(ui.State):
    @ui.rows
    def rows(self):
        return [{"id": 1, "fund": "Northbridge Growth I", "done": 0.8},
                {"id": 2, "fund": "Birch Secondaries", "done": 0.35},
                {"id": 3, "fund": "Harbour Infrastructure", "done": "n/a"}]
```

```python demo
ui.table(Closing.rows, columns=["fund", ui.column("done", label="Closing done", kind="progress")])
```

### A tag beside a cell's text

A row that stands for several records, or that carries a short mark, says so beside its name rather than in a
column of its own. `ui.column("name", tag="records")` draws the row's `records` field as a small tag beside the
name, while it holds text:

```python exec
class Holders(ui.State):
    @ui.rows
    def rows(self):
        return [{"id": 1, "name": "Northbridge Partners", "records": "3 records", "city": "Leeds", "since": "new"},
                {"id": 2, "name": "Birch Family Office", "records": "", "city": "Basel", "since": ""}]
```

```python
class Holders(ui.State):
    @ui.rows
    def rows(self):
        return [{"id": 1, "name": "Northbridge Partners", "records": "3 records", "city": "Leeds", "since": "new"},
                {"id": 2, "name": "Birch Family Office", "records": "", "city": "Basel", "since": ""}]
```

```python demo
ui.table(Holders.rows, columns=[ui.column("name", tag="records"), ui.column("city", tag="since")], search=True)
```

- It goes on a text, name or code column of a `@ui.rows` table - the first column too: the row's link stays the
  link, with the tag beside it, also in the narrow card view.
- The tag's field reaches the browser with the row; it is not a column of its own, and it is not searched, sorted
  or exported (search for "records" above: nothing matches).
- Refused where it is written: a column with `show=` or `open=`, another kind, the column's own field. On a model
  table the page stops when it is built: its rows are the model's fields.

When not to use it: a mark people filter or sort by is a column of its own (`kind="tag"`, `filters=`). The way
out: `show=lambda row: ui.text(...)` on a column other than the first.

### Columns shown on demand

```python exec
import rfds


class Details(ui.State):
    details: bool = False

    @ui.rows
    def rows(self):
        investors = {row["id"]: row for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]]["name"], "amount": row["amount"],
             "country": investors[row["investor"]]["country"], "kind": investors[row["investor"]]["kind"],
             "signed_on": row["signed_on"]}
            for row in self.api.all(Commitment, ordering="signed_on")
        ]

    @ui.action
    def set_details(self, on: bool):
        self.details = bool(on)
```

```python
import rfds


class Details(ui.State):
    details: bool = False

    @ui.rows
    def rows(self):
        investors = {row["id"]: row for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]]["name"], "amount": row["amount"],
             "country": investors[row["investor"]]["country"], "kind": investors[row["investor"]]["kind"],
             "signed_on": row["signed_on"]}
            for row in self.api.all(Commitment, ordering="signed_on")
        ]

    @ui.action
    def set_details(self, on: bool):
        self.details = bool(on)
```

```python demo
ui.section(
    "Commitments",
    ui.custom_block(rfds.switch(checked=Details.details, on_change=Details.set_details, name="details",
                                label="Show details"),
                    reason="A switch of the page that adds two columns."),
    ui.table(
        Details.rows,
        columns=["investor", ui.column("amount", kind="number"),
                 ui.column("country", visible=Details.details), ui.column("kind", visible=Details.details),
                 ui.column("signed_on", label="Signed", kind="date", hidden=True)],
        choose_columns=True,
        page_size=5,
    ),
)
```

- **`ui.column(..., hidden=True)`** starts the column hidden; the person shows it from the table's **Columns**
  menu, which `choose_columns=True` adds (a hidden column on a table without it is refused when the page is
  built).
- **`ui.column(..., visible=State.flag)`** shows the column only while that state value holds - here "Show
  details" adds two columns - whatever the person chose in the menu.
- Both decide what is shown: the column's values still reach the browser with each row, and an export holds every
  column. The first column is always shown.

## Wide tables and long ones

```python exec
class Register(ui.State):
    @ui.rows
    def rows(self):
        funds = {row["id"]: row for row in self.api.all(Fund)}
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "reference": f"C-{row['id']:04d}",
             "fund": funds[row["fund"]]["name"], "signed_on": row["signed_on"], "amount": row["amount"],
             "currency": funds[row["fund"]]["currency"]}
            for row in self.api.all(Commitment, ordering="signed_on")
        ]
```

```python
class Register(ui.State):
    @ui.rows
    def rows(self):
        funds = {row["id"]: row for row in self.api.all(Fund)}
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "reference": f"C-{row['id']:04d}",
             "fund": funds[row["fund"]]["name"], "signed_on": row["signed_on"], "amount": row["amount"],
             "currency": funds[row["fund"]]["currency"]}
            for row in self.api.all(Commitment, ordering="signed_on")
        ]
```

```python demo
ui.table(
    Register.rows,
    columns=[ui.column("investor", kind="name"), ui.column("reference", kind="code"), "fund",
             ui.column("signed_on", label="Signed", kind="date"),
             ui.column("amount", kind="money", currency="currency")],
    search=True,
    totals={"amount": "sum"},
    totals_of_all=True,
    page_size=5,
    choose_columns=True,
)
```

The ten commitments make two pages of five, so a pager sits under the table. Narrow the window and
scroll the table sideways: the investor, the first column, stays in place. Open **Columns** to
hide a column, move it, or type its width. Search for "Rhine": two rows are left, the pager goes
away because they fit one page, and the totals row, now labelled "Total of all rows", still sums
all ten, one total per currency.

- **`page_size=`** is how many rows a page shows: 25 by default, any number from 1 to 200. 200 is
  the most a table holds in the browser, so `page_size=200` shows a file's rows in one scroll.
- **The pager comes only when it is needed.** While the rows fit one page, the table shows no
  pager and no choice of rows per page; once there are more, both appear under it, with 25, 50,
  100 and 200 rows (and your `page_size=`) to choose from.
- **`choose_columns=True`** adds a **Columns** menu where the user hides, orders and sizes the
  columns (a width from 40 to 1,200 pixels, typed in). The first column always shows and stays
  first, since it names the row. The choice lasts until the browser tab is closed.
- **`totals={"amount": "sum"}`** totals the rows the search and filters leave. Add
  **`totals_of_all=True`** to total every row instead, whatever the user narrows. While a search or
  a filter is on, the label says which: "Total of matching rows" or "Total of all rows"; otherwise
  it reads "Total". `totals_of_all=True` without `totals=` is refused when the page is built.

## Filters

`filters=` names columns the user can filter on. lex-app picks the control from the column's kind:
a dropdown of the values in the column, or, for a `date` or `datetime` column, a range of days. The toolbar shows
the filters - columns, chips and switches - in the order `filters=` lists them. Its row count ("4 results") shows
once the rows have arrived, as does a total's rounding note.

```python exec
class AllFunds(ui.State):
    @ui.rows
    def rows(self):
        return self.api.all(Fund, ordering="name")
```

```python
class AllFunds(ui.State):
    @ui.rows
    def rows(self):
        return self.api.all(Fund, ordering="name")
```

```python demo
ui.table(
    AllFunds.rows,
    columns=["name", "vintage",
             ui.column("status", kind="status", tones={"investing": "info", "fundraising": "warning"})],
    filters=["status"],
)
```

A dropdown offers at most 50 values. If a filtered column of a `@ui.rows` table holds more, the table
shows no dropdown for that column and still shows its rows; a choice made on it before is let go, so no
row is hidden by a filter the user cannot see. The log says once which column has too many values to
filter. Search such a column instead, with `search=True`. The dropdown comes back when the rows hold 50
values or fewer again.

A dropdown's choice is checked on the server: only a value the column holds is taken, however long it is
(a folder's full path filters as any other value). Something else sent from the browser changes nothing.

## One search box for several tables

A page that finds one thing across several lists - funds and investors under one box - gives each table the same
`ui.find` box as its `search=`, and places the box once:

```python exec
FIND = ui.find("Search funds and investors")


class AllInvestors(ui.State):
    @ui.rows
    def rows(self, search):
        found = self.api.all(Investor, ordering="name")
        return [row for row in found if search.lower() in row["name"].lower()]
```

```python
FIND = ui.find("Search funds and investors")


class AllInvestors(ui.State):
    @ui.rows
    def rows(self, search):
        found = self.api.all(Investor, ordering="name")
        return [row for row in found if search.lower() in row["name"].lower()]
```

```python demo
ui.section("Directory",
           FIND,
           ui.table(AllFunds.rows, columns=["name", "vintage"], search=FIND),
           ui.table(AllInvestors.rows, columns=["name"], search=FIND))
```

Type in the box: once you pause, both tables search on the server, each as its own search would - a handler that
takes `search` is asked for the text, any other table matches its text columns - with its own loading state and
"No rows match". The tables draw no box of their own. The box names nothing the server trusts: it sends its text,
and the server searches exactly the tables this page's build gave the box (text cut to 200 characters). The text is
kept for the visit, so a table shown later - a closed section opened - starts with it. For one table, `search=True`
is its own box. The way out: an `rfds.search_input` in a custom block whose handler writes a state field your
`@ui.rows` handlers read, then returns `ui.refresh(...)` of them.

### A search the address starts, and parts that follow it

`ui.find("Search", query="q")` starts the box from the page's address: a page opened at
`/directory?q=Harbour` - a link from another page, `ui.link("Find it", to=directory, q=name)` on a page declared
`@ui.page("/directory", params=["q"])` - opens with "Harbour" in the box and its tables searched for it. Typing
writes the text back to the address, so a reload or a copied link keeps the search. Typing is not a new visit: a
step moved on the same page (`ui.steps`), or the connection coming back, keeps what the visit holds - the files
staged in a form, its messages, the sections revealed. A link to the same page with another `q` puts that text in
the box and searches with it, in the same visit: the address and the box always agree.

A part follows the box with `visible=`: `FIND.searching` shows it while the box holds text, and
`FIND.found_in(State.rows)` once the table over that `@ui.rows` handler - searched by the box, built before the
part or inside it - has a match. A page can be the box alone until something is typed:

```python exec
DIRECTORY = ui.find("Search funds and investors", query="q")
```

```python demo
ui.record(title="Directory", sections=[
    ui.section("Search", DIRECTORY, ui.note("Results appear as you type.", visible=DIRECTORY.searching)),
    ui.section("Funds", ui.table(AllFunds.rows, columns=["name", "vintage"], search=DIRECTORY),
               visible=DIRECTORY.found_in(AllFunds.rows)),
    ui.section("Investors", ui.table(AllInvestors.rows, columns=["name"], search=DIRECTORY),
               visible=DIRECTORY.found_in(AllInvestors.rows)),
])
```

Type `har`: the note appears, and of the two sections only the one whose table has a match - with its entry
under "On this page". The text is the server's, read from the address when the page opens (cut to 200 characters,
as the box cuts it) and kept for the visit; a new visit without `q` starts empty.

- A section that follows `found_in` is there while the box holds text, so its table searches, and drawn once the
  table counts a row: its table reads its rows though the section is not shown yet.
- They decide what is shown, never what is allowed. A part following a box the page does not show, or a table the
  box does not search on the page, is refused when the page is built. A tab of a tabbed record cannot follow the
  box: the page opens on a tab.

**Saying that nothing was found.** A section that is simply not drawn can leave the person wondering whether the
search ran. `otherwise=` puts a quiet line in its place once its table has read the search and found nothing:

```python exec
EVERYONE = ui.find("Search funds and investors", query="who")
```

```python demo
ui.record(title="Everyone", sections=[
    ui.section("Search", EVERYONE),
    ui.section("Funds", ui.table(AllFunds.rows, columns=["name", "vintage"], search=EVERYONE),
               visible=EVERYONE.found_in(AllFunds.rows, otherwise="No fund matches “{text}”.")),
    ui.section("Investors", ui.table(AllInvestors.rows, columns=["name"], search=EVERYONE),
               visible=EVERYONE.found_in(AllInvestors.rows, otherwise="No investor matches “{text}”.")),
])
```

Type `har`: one section shows its rows, the other says "No investor matches “har”." (or the other way round).

- The line shows while the box holds text and every table the part follows has read that text - not still
  reading, without an error - and holds no row. `{text}` is the box's text, drawn as text; the sentence is the
  page's own words, translated like any other.
- On a record page the line takes the section's place, and the section's entry under "On this page" stays hidden.
  On any other part (`ui.text(..., visible=FIND.found_in(...))`) the line stands where the part would be.
- `otherwise=` goes with `found_in` only, and fills `{text}` only: any other brace - `{0}`, `{ text }` - and an
  apostrophe are shown as written.
- Not needed for a single table searched by its own box: it already says "No rows match", with a way to clear the
  search. Its way out: `visible=State.x` on a `ui.note`, with `x` a state field your rows handler sets.

When not to use it: a list of one kind of thing searched by its own box is a [list page](/show-your-data/list),
whose search is in the address already. The way out: a state field your handler sets, read by `visible=State.x`.

## Filtering by date

A `date` or `datetime` column in `filters=` gets a date-range picker instead of a dropdown. The
user picks a first and a last day, and the table keeps the rows whose date falls on one of those
days, the last day included.

```python exec
class Signings(ui.State):
    @ui.rows
    def rows(self):
        funds = {row["id"]: row for row in self.api.all(Fund)}
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "fund": funds[row["fund"]]["name"],
             "signed_on": row["signed_on"], "amount": row["amount"],
             "currency": funds[row["fund"]]["currency"]}
            for row in self.api.all(Commitment, ordering="signed_on")
        ]
```

```python
class Signings(ui.State):
    @ui.rows
    def rows(self):
        funds = {row["id"]: row for row in self.api.all(Fund)}
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "fund": funds[row["fund"]]["name"],
             "signed_on": row["signed_on"], "amount": row["amount"],
             "currency": funds[row["fund"]]["currency"]}
            for row in self.api.all(Commitment, ordering="signed_on")
        ]
```

```python demo
ui.table(
    Signings.rows,
    columns=["investor", "fund", ui.column("signed_on", label="Signed", kind="date"),
             ui.column("amount", kind="money", currency="currency")],
    filters=["fund", "signed_on"],
)
```

Pick 1 January 2020 to 31 December 2021: three commitments are left. Choose a fund as well, and
the table keeps the rows both filters allow.

- A row's date may be a `date`, a `datetime` or ISO text such as `"2020-06-30"`. A `datetime`
  counts on its day: one at 23:59 on the last day is kept. The day is the one the value itself
  carries (for a stored `datetime`, usually UTC), not the day in the person's time zone: a row
  stored at 23:30 UTC on 31 December counts on 31 December, though a person in Berlin sees
  1 January.
- A first day alone keeps everything from then on; a last day alone, everything until then.
- A row without a date never matches a range.
- **Clear filters** removes the range, and the picker is empty again.

## Opening rows, row actions and export

```python
ui.table(
    Funds.rows,
    columns=["name", "vintage"],
    open=fund,                                    # a @ui.page with one route argument: the row's id goes there
    row_actions=lambda row: [ui.button("Close", Funds.close, row["id"])],
    export=True,                                  # CSV and Excel of every matching row
    empty="No funds yet.",
)
```

- **`open=`** makes each row a link to a page declared with `@ui.page` and one route argument,
  such as `"/funds/[key]"`. For rows that lead to different pages, put a `ui.address(...)` in a
  field of each row and give `open=` that field's name; `ui.column("fund", open="fund_page")`
  makes one cell a link the same way. See [Buttons and links](/let-people-act/buttons-and-links#addresses-in-rows).
- **`row_actions=`** is a function of the row returning `ui.button`s or `ui.link`s. A value after
  the handler, such as `row["id"]`, is passed to it; it comes back from the browser, so check it in
  the handler. [Your first dashboard](/start-here/first-dashboard#the-page) has one.
- **`export=True`** adds an export menu for CSV and Excel files of every matching row. Every
  column is exported under its own header: a money column whose currency is a row's field brings
  a "Currency" column beside it, named after its amount ("Currency (Commit)") when the table has
  more than one; two columns sharing a `label=` are both exported, the second as "Value (2)".
- **`empty=`** is the sentence shown when there are no rows.

## Rows people tick and act on

`select="many"` puts a tick in front of every row and one in the header for the whole page;
`select="one"` lets one row be ticked at a time. The table's `actions=` stand in its toolbar, and a
button with `needs=` acts on the ticked rows.

```python exec
class Reminders(ui.State):
    @ui.rows
    def rows(self):
        funds = {row["id"]: row for row in self.api.all(Fund)}
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "fund": funds[row["fund"]]["name"],
             "open": funds[row["fund"]]["status"] != "closed"}
            for row in self.api.all(Commitment, ordering="signed_on")
        ]

    @ui.action
    def remind(self, keys):
        return ui.toast(f"{len(keys)} reminders sent.", tone="success")

    @ui.action
    def show_one(self, key):
        return ui.toast(f"Commitment {key} chosen.")
```

```python
class Reminders(ui.State):
    @ui.rows
    def rows(self):
        funds = {row["id"]: row for row in self.api.all(Fund)}
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "fund": funds[row["fund"]]["name"],
             "open": funds[row["fund"]]["status"] != "closed"}
            for row in self.api.all(Commitment, ordering="signed_on")
        ]

    @ui.action
    def remind(self, keys):
        return ui.toast(f"{len(keys)} reminders sent.", tone="success")

    @ui.action
    def show_one(self, key):
        return ui.toast(f"Commitment {key} chosen.")
```

```python demo
ui.table(
    Reminders.rows,
    columns=["investor", "fund"],
    select="many",
    select_if="open",
    actions=[ui.button("Send reminders", Reminders.remind, needs="many"),
             ui.button("Show the one", Reminders.show_one, needs="one")],
)
```

Tick two rows: the toolbar says "2 selected" and **Send reminders** can be pressed; **Show the
one** stays greyed and says "Choose one row." The commitments of the closed fund cannot be ticked:
`select_if="open"` names the row's field that says whether it can.

- **The handler takes `keys`** (`needs="one"`: `key`): the ticked rows' keys, as text. The browser
  never sends them: the button names its table, and lex-app takes the ticks from the table's own
  state and checks each against the rows the table holds now. A row that went meanwhile, a row
  `select_if` refuses, or a call that does not come from the table is refused before the handler
  runs ("A row you chose is no longer in the table. Check the selection and try again.").
- **Until rows are ticked, the button is greyed** with "Choose a row in the table first." (or
  "Choose one row."), and says so when pointed at.
- **The ticks belong to the visit.** A new visit, or the table leaving the screen, ticks nothing;
  a tick on a row the search, a filter or a new read leaves out is dropped.
- **The header's tick ticks the page's rows that may be ticked**: never a group row or a row
  `select_if` greys, and it shows fully ticked once they all are. A row's key may be as long as
  your data has it; one event names at most the table's 2,000 ticked rows (and 1,000,000
  characters of keys), so a browser cannot keep the server busy with one.
- `confirm=` and `ask=` work on such a button as on any other; with `ask=` the handler takes
  `keys` and then `values`.
- **A handler a table holds runs only from that table.** A toolbar action with `needs=`, a group
  action and a card's switch get their rows from the table; the same handler used anywhere else as
  well (a plain button, a form, a dialog) stops the page when it is built, whichever comes first.
  Give the other use a handler of its own, a method of a few lines calling the shared one.
- A button without `needs=` in `actions=` is a plain toolbar button.
- **A job started from the table shows its progress in the toolbar.** A `@ui.job` behind a toolbar
  button (`needs=` or plain), a group action, or the dialog a toolbar button opens shows its progress
  bar beside the buttons while it runs, as a form shows its submit's (a page's plain button shows
  only its spinner). The progress is the job's own (`yield ui.progress(...)`); until it reports one
  the bar is named after the job. **Stop**, named after the job for screen readers, shows only for
  a job that can stop - one whose body yields, or calls `self.progress`, itself or in a method of its state it calls: a body that does neither runs to its end whatever is pressed. An `@ui.action`
  shows none.
- **An action the table holds may take `view`**: what the person chose with the table's chips and switches
  (`view["scope"]`), read from the server when the button is pressed, never from the browser. A toolbar
  action with `needs=`, a group action and the review of one (the summary takes `view` by name too) all see
  it, so an action whose meaning depends on the chip can use chips. A reviewed job's key binds to it: if the
  chip changes while the review is open, the review is no longer current. A table without chips or switches
  refuses a handler that takes `view`.
- **A plain button is not given `view`.** A toolbar button without `needs=` and a row's button
  (`row_actions=`) run their handler with what the browser sends, so a handler of theirs that takes `view`
  stops the page when it is built: hold it in the table (`needs="many"`, or a group action), or read what it
  needs on the server.

### Ticks the server sets and keeps

When the ticks are data - rows a rule ticks before the person looks, a choice that must survive a reload and
drive a count - keep them in a `list[str]` field of the rows handler's state and give it as `ticked=`:

```python exec
class Invitations(ui.State):
    invited: list[str] = []

    @ui.rows
    def rows(self):
        return [{"id": str(row["id"]), "name": row["name"]} for row in self.api.all(Investor, ordering="name")]

    @ui.action
    def invite_all(self):
        self.invited = [row["id"] for row in self.api.all(Investor)][:3]
```

```python
class Invitations(ui.State):
    invited: list[str] = []

    @ui.rows
    def rows(self):
        return [{"id": str(row["id"]), "name": row["name"]} for row in self.api.all(Investor, ordering="name")]

    @ui.action
    def invite_all(self):
        self.invited = [row["id"] for row in self.api.all(Investor)][:3]
```

```python demo
ui.section("Invitations",
           ui.button("Tick the first three", Invitations.invite_all),
           ui.table(Invitations.rows, columns=["name"], select="many", ticked=Invitations.invited))
```

Each read of the rows takes the ticks from the field - **Tick the first three** sets it, and the table reads again
- and each tick the person makes is written back to it, so a handler reads `self.invited` as the person left it.
Only keys of rows the table holds and may tick (`select_if=`) are kept, at most the table's 2,000; a tick on a row a
search or filter hides is dropped, as on any table. A toolbar action still gets its `keys` from the table, checked.
Leave `ticked=` out when the ticks are only the selection for an action: they belong to the visit then. The way
out: RFDS's own selection on a `ui.custom_block` table.

### A reviewed job on ticked rows

A write that changes another system is a [reviewed job](/long-running-work/job-options#confirm-ui-review-a-review-that-the-server-enforces),
and it may be a table's action: a `needs="many"` (or `"one"`) button, or a group's action. Pressing the button
opens the review, and the summary is given what the server found for the ticked rows - `keys` (`key`, or `group`) -
never what the browser sent (the press names only the table, and the server reads the ticked rows from it). The
summary receives them **by name**, as the job does: `keys=` (`key=`, `group=`), and
`view=` when the job takes `view`; name its parameters the same way, in any order. It never receives the review's
note (the person writes it after the summary). The keys come sorted, so the order the rows were ticked in never
matters, and the review's key is bound to the rows and to the table: another table's selection cannot spend it. The
review's one-time key is bound to exactly those rows.

```python exec
class Payments(ui.State):
    @ui.rows
    def rows(self):
        return [{"id": row["id"], "investor": row["name"]} for row in self.api.all(Investor)]

    def _payment_summary(self, keys):
        return [ui.fact("Investors", len(keys), kind="number")]

    @ui.job(confirm=ui.review("Send the payments", summary="_payment_summary", acknowledge=["I checked them"]))
    def pay(self, keys):
        return ui.toast(f"{len(keys)} payments sent.", tone="success")
```

```python
class Payments(ui.State):
    @ui.rows
    def rows(self):
        return [{"id": row["id"], "investor": row["name"]} for row in self.api.all(Investor)]

    def _payment_summary(self, keys):
        return [ui.fact("Investors", len(keys), kind="number")]

    @ui.job(confirm=ui.review("Send the payments", summary="_payment_summary", acknowledge=["I checked them"]))
    def pay(self, keys):
        return ui.toast(f"{len(keys)} payments sent.", tone="success")
```

```python demo
ui.table(Payments.rows, columns=["investor"], select="many",
         actions=[ui.button("Send payments", Payments.pay, needs="many")])
```

Tick two rows and press **Send payments**: the review lists "Investors 2", asks for the box, and **Confirm**
starts the job with the same two keys. The job takes the rows from the table again as it starts, so:

- **A key armed for one selection starts no other.** Change the ticks while the review is open and Confirm says
  "This review is no longer current. Open it again."; the job does not run.
- **A row that went meanwhile is refused**, as for any table action ("A row you chose is no longer in the table.
  ..."), and the review ends with it.
- A group action works the same way: the summary takes `group`, the group's value. The button gives the review
  no question of its own: leave `confirm=` and `ask=` off it, the review asks.
- **The keys are text.** `key` and `keys` arrive as the text the table holds (`"2"`), whatever the parameter's type
  hint says: a `def pay(self, key: int)` gets `"2"`. Convert them in the body (`int(key)`).
- **Other rows are another run.** While a run goes, a second press with other rows ticked starts its own run; the
  same rows again are a repeat and are ignored (for a reviewed job, Confirm says "Send payments is running. Open
  the review again when it has finished."). The runs share the toolbar's progress bar, which stays until the last
  one ends, and **Stop** stops both.
- A reviewed job is still refused where its review cannot open: a dialog's or form's `submit=`, a toast's button
  and a card's switch.

The summary of a table's reviewed job used to be called with the table's values in the job's order, whatever its
parameters were called; it is now called with them by name. A summary written for the positional call is renamed
to the job's own parameter names (in any order):

```python
class Payments(ui.State):
    # positional, as it used to be called -- the names did not matter
    def _send_summary(self, rows, chips):
        return [ui.fact("Payments", len(rows)), ui.fact("Scope", chips["scope"])]


class Payments(ui.State):
    # by name, as it is called now -- the job's parameter names
    def _send_summary(self, keys, view):
        return [ui.fact("Payments", len(keys)), ui.fact("Scope", view["scope"])]

    @ui.job(confirm=ui.review("Send the payments", summary="_send_summary", note=ui.field("note", label="Note")))
    def pay(self, keys, note="", view=None):
        ...
```

## Rows in groups

`group_by=` names the field that groups the rows: each group gets a row with its value and count,
which opens and closes it. `more_after=` shows a long group's first rows and a "Show N more" row.

```python exec
class ByFund(ui.State):
    @ui.rows
    def rows(self):
        funds = {row["id"]: row["name"] for row in self.api.all(Fund)}
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "fund": funds[row["fund"]],
             "amount": row["amount"]}
            for row in self.api.all(Commitment, ordering="fund")
        ]

    @ui.action
    def approve(self, group):
        return ui.toast(f"Every commitment to {group} approved.", tone="success")
```

```python
class ByFund(ui.State):
    @ui.rows
    def rows(self):
        funds = {row["id"]: row["name"] for row in self.api.all(Fund)}
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "fund": funds[row["fund"]],
             "amount": row["amount"]}
            for row in self.api.all(Commitment, ordering="fund")
        ]

    @ui.action
    def approve(self, group):
        return ui.toast(f"Every commitment to {group} approved.", tone="success")
```

```python demo
ui.table(
    ByFund.rows,
    columns=["investor", ui.column("amount", kind="number")],
    group_by="fund",
    more_after=1,
    group_actions=[ui.button("Approve all", ByFund.approve)],
)
```

- **The groups come in the order of their rows**: sort a column and they follow.
- **`group_actions=`** are buttons on every group row; the handler takes `group`, the group's
  value as text (a group of `7`s gets `"7"`), which lex-app checks against the groups the table
  holds before the handler runs. Like a toolbar action, it runs only from its table.
- **A group action acts on the whole group**, not only on the rows the person sees: it gets the
  group's value, not the table's filters or search. Narrow in the handler as the table does: a
  handler that also takes `view` gets the table's [chips and switches](#chips-and-switches).
- A group's name may be as long as the data has it (a folder's full path): it opens, closes, is
  shown in full and ticked like any other.
- Which groups are closed and shown in full belongs to the visit. The toolbar counts the rows,
  not the group rows; paging goes over the lines as shown.

### What a group row shows

A group row can say more than its name and count: cells of its own under the columns, a second line under its
name, and, when you ask for it, a tick that picks the whole group.

```python exec
def earliest(rows):
    """The group's first signing: the earliest date of its rows."""
    return min(row["signed_on"] for row in rows)


class ByFundTotals(ui.State):
    @ui.rows
    def rows(self):
        funds = {row["id"]: row for row in self.api.all(Fund)}
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "fund": funds[row["fund"]]["name"],
             "vintage": funds[row["fund"]]["vintage"], "amount": row["amount"],
             "currency": funds[row["fund"]]["currency"], "signed_on": row["signed_on"]}
            for row in self.api.all(Commitment, ordering="fund")
        ]

    @ui.action
    def remind(self, keys):
        return ui.toast(f"{len(keys)} investors reminded.", tone="success")
```

```python
def earliest(rows):
    """The group's first signing: the earliest date of its rows."""
    return min(row["signed_on"] for row in rows)


class ByFundTotals(ui.State):
    @ui.rows
    def rows(self):
        funds = {row["id"]: row for row in self.api.all(Fund)}
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [
            {"id": row["id"], "investor": investors[row["investor"]], "fund": funds[row["fund"]]["name"],
             "vintage": funds[row["fund"]]["vintage"], "amount": row["amount"],
             "currency": funds[row["fund"]]["currency"], "signed_on": row["signed_on"]}
            for row in self.api.all(Commitment, ordering="fund")
        ]

    @ui.action
    def remind(self, keys):
        return ui.toast(f"{len(keys)} investors reminded.", tone="success")
```

```python demo
ui.table(
    ByFundTotals.rows,
    columns=["investor", ui.column("amount", kind="money", currency="currency"),
             ui.column("signed_on", label="Signed", kind="date")],
    group_by="fund",
    group_cells={"amount": "sum", "signed_on": earliest},
    group_label=lambda row: ui.text("In {currency}", currency=row["currency"]),
    select="many",
    group_tick=True,
    actions=[ui.button("Remind", ByFundTotals.remind, needs="many")],
)
```

- **`group_cells=`** gives the group row a cell under each named column: `"sum"` (a number, money or percent
  column; money sums only when the group's rows share a currency, and shows it), `"count"` (how many rows), or a
  function of the group's rows returning the value, drawn as the column draws its values. Everything is worked
  out on the server from every row of the group the table holds, not the rows on the page; the function gets the
  rows with the fields the table uses, their values as the server holds them: a `number`, `money` or `percent`
  column's values as `Decimal` (a number the handler gave as `int` or `float` stays one), a `date` column's as
  `date` and a `datetime` column's as `datetime`, so `sum(r["amount"] for r in rows)` and `min(r["signed_on"]
  for r in rows)` work as written. The first column holds the group's name.
- **`group_label=`** is a second line under the group's name, from the group's first row: a function returning
  `ui.text`, `ui.status` or `ui.link`, as a column's `show=`.
- **`group_tick=True`** (needs `select="many"` and `group_by=`) gives each group row a tick; a grouped
  `select="many"` table without it has none. It ticks every row of the group the person may tick
  (`select_if=` is respected), or, when they all are, unticks them; it shows half-ticked when some are. The rows
  are the server's: the browser names only the group.

## A row's details

`expand=` opens an area under a row. Give it parts over the row, drawn in the browser from the
fields the row already carries:

```python
ui.table(Funds.rows, columns=["name", "vintage"],
         expand=lambda row: [ui.fact("Status", row["status"]), ui.fact("Size", row["size"], kind="number")])
```

Or give it a `@ui.rows` handler of the same state that takes `key`, and the details' columns: the
details are read on the server when the row opens, for a key lex-app checks against the table's rows.

```python exec
class FundLines(ui.State):
    @ui.rows
    def rows(self):
        return self.api.all(Fund, ordering="name")

    @ui.rows
    def commitments(self, key):
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [{"investor": investors[row["investor"]], "amount": row["amount"], "signed_on": row["signed_on"]}
                for row in self.api.all(Commitment, filters={"fund": int(key)})]
```

```python
class FundLines(ui.State):
    @ui.rows
    def rows(self):
        return self.api.all(Fund, ordering="name")

    @ui.rows
    def commitments(self, key):
        investors = {row["id"]: row["name"] for row in self.api.all(Investor)}
        return [{"investor": investors[row["investor"]], "amount": row["amount"], "signed_on": row["signed_on"]}
                for row in self.api.all(Commitment, filters={"fund": int(key)})]
```

```python demo
ui.table(
    FundLines.rows,
    columns=["name", "vintage"],
    expand=FundLines.commitments,
    expand_columns=["investor", ui.column("amount", kind="number"), ui.column("signed_on", kind="date")],
)
```

- **The details are data:** they reach the browser and are never stored with the state, like the
  rows; after a reconnect they are read again for the rows still open.
- A row's details show up to 50 rows; if reading them fails, the area says so with a reference.
- Only rows of the page shown stay open, at most 20 at a time.

## Chips and switches

`ui.chips` and `ui.switch_filter` go in `filters=` beside the columns' dropdowns. They are choices
the rows handler answers: it takes `view` and reads them there, and is asked again when one changes.
The toolbar shows every filter on one line, in the order of `filters=`: each dropdown and each group
of chips with its name beside it ("Status", "Currency"), each switch with its words, then the row
count and the table's actions on the right. On a narrow screen the line wraps.

```python exec
class FundsInView(ui.State):
    @ui.rows
    def rows(self, view):
        funds = self.api.all(Fund, ordering="name")
        if view["currency"] != "all":
            funds = [fund for fund in funds if fund["currency"] == view["currency"]]
        if not view["closed"]:
            funds = [fund for fund in funds if fund["status"] != "closed"]
        return funds
```

```python
class FundsInView(ui.State):
    @ui.rows
    def rows(self, view):
        funds = self.api.all(Fund, ordering="name")
        if view["currency"] != "all":
            funds = [fund for fund in funds if fund["currency"] == view["currency"]]
        if not view["closed"]:
            funds = [fund for fund in funds if fund["status"] != "closed"]
        return funds
```

```python demo
ui.table(
    FundsInView.rows,
    columns=["name", "vintage",
             ui.column("status", kind="status", tones={"investing": "info", "fundraising": "warning"})],
    filters=["status", ui.chips("currency", {"all": "All", "EUR": "Euro", "USD": "Dollar"}),
             ui.switch_filter("closed", "Show closed")],
    remember="browser",
)
```

- **`ui.chips(name, {value: label})`**: one choice among two to eight; the first is chosen at
  first. `counts=State.currency_counts` (a state value such as `{"EUR": 4, "USD": 2}`) shows a
  count on each chip. `view["currency"]` is always one of the values.
- **`ui.switch_filter(name, label)`**: off at first; `view["closed"]` is `True` or `False`.
- **A switch for one chip**: `ui.switch_filter("closed", "Show closed", visible_when=("queue", "open"))`
  shows the switch only while the chips `queue` hold `"open"` (or one of a list of values). The
  server decides what the handler reads: while the chips hold another value, `view["closed"]` is
  `False`, whatever was switched, and a switch sent meanwhile is ignored.
- **What the switch hides**: with `hidden="{count} closed hidden"` and the table's `empty="No open
  requests"`, a handler that returns no rows while the switch is off is asked once more with it on,
  and the empty state says "No open requests" with "3 closed hidden" under it. Only the count is
  kept, and only for an empty table; one switch of a table may say `hidden=`. So an empty table reads its
  rows handler a second time - on each refresh and search that comes back empty - bounded by the rows the
  switch would show.
- A value the table does not offer, sent from the browser, is ignored. Use a column's dropdown
  (`filters=["status"]`) for a column's values, and chips for what only the handler knows, such as
  "For me".

## Keep the filters for the next visit

`remember="browser"` keeps a table's dropdowns, date ranges, chips and switches in the browser, one
entry per table, so a person returning to the page sees the table as they left it. In the demo
above, choose "Dollar" and reload the page.

- What comes back from the browser is checked like anything else from it: a filter on a field the
  table does not filter, a value a chip does not offer, a switch that is not on or off is dropped.
- The entry applies only to the person it was kept for: it carries a short digest of who was
  signed in, and another person in the same browser starts afresh. Signing out clears nothing in the
  browser, but the entry no longer applies. The digest is made with the server's `SECRET_KEY`: a new
  key starts every person afresh, once.
- A table's own `needs=` toolbar actions and group actions may take `view` too (see "Rows people tick and act
  on"); a plain toolbar button and a row's button may not.
- A handler that takes `view` belongs to a table with chips or switches, and one that takes `key`
  to `expand=`: given anywhere else, the page is refused when built.
- The search is not kept, and nothing is kept on the server: another browser starts afresh.

## Column details

```python
ui.column("rate", kind="percent", digits=4)               # four decimals
ui.column("amount", kind="money", label=Report.year_label)  # the header from a state value
ui.table(Report.rows, columns=[...], total_row=Report.total)  # the data's own total row
ui.table(Report.rows, columns=[...], sticky_header=False)      # grows with the page
```

- **`digits=`** goes with `number`, `money` and `percent`: 0 to 12 decimals.
- **`label=`** may be a state value: the header follows it. An exported file names such a column
  by its field.
- **`total_row=`** is a `@ui.rows` handler of the same state returning one row: the total as your
  data has it (from the system that computed it), shown as the table's total row, read with the
  rows and never stored. Its first column's value is the row's label, such as "Total". It takes
  the place of `totals=`. It is the data's total, so it stays as it is while a search or a filter
  narrows the rows: say so in its label ("Total of all funds") when the table has `search=` or
  `filters=`.
- **`sticky_header=False`**: by default a long table scrolls in its own region under a header that
  stays (70% of the window's height); without it the table grows with the page.

## A table that stays current

`live=10` reads the rows again every 10 seconds while the table is watched - the tab visible, the table on
screen - without its loading state. A **Pause updates** switch above it stops that until the table is opened
again, and a failed read keeps the rows shown and says what failed, with **Try again**; an unexpected failure
is logged with the reference the table shows. Each refresh reads an open row's details again too. It works on a table over a
`@ui.rows` handler; see [a part that stays current](/show-your-data/on-open) for a section.

## Rows from a model

`ui.table(Model, ...)` reads a model through lex-app's API, as the user, one page at a time.
`where=` chooses which rows to show; who may see them is decided by the model's own permissions,
never by `where=`.

```python
ui.table(Commitment, columns=["investor", "amount", "signed_on"], where={"fund": FundState.id},
         search=True, filters=["signed_on"])
```

```md alert info
A model table reads lex-app's API directly, with the signed-in user's token, so it is not live
on this site. The demos here use `@ui.rows` tables over sample data.
```

- **It is shown only to users who may read the model.**
- **A foreign key shows the related record's name.** `"investor"` above is a foreign key: its
  column shows each investor's name, as lex-app's grid does, from the investor model's `__str__`.
  Sorting the column sorts by the key, as lex-app's grid sorts it. A row action still gets the id,
  and `where=` and filters still work on the key. To show something else of the related record,
  give the column `related=`: a field of it, `ui.column("investor", related="code")`, or a function
  of the record as lex-app's API sends it (a dict of its fields),
  `related=lambda investor: f"{investor['code']} {investor['name']}"`. The page's related records
  are read through lex-app's API as the user, one request per column; one the user may not read
  keeps its name, and so does one whose field the user may not see, or whose function fails. The
  column still sorts by the key, and `search=True` still searches the model's own text columns:
  neither follows the words `related=` shows, so a search for a code shown there finds nothing.
  `related=` is for a model table's foreign key: a `@ui.rows` handler puts the words in its rows
  itself, and its search and sort follow them.
- **`search=True`** searches the first text column it shows that your model declares itself; a
  field lex-app adds to every model, such as `created_by`, only when it shows no other.
- **`filters=`** takes fields with choices, yes/no fields, and date or date-and-time fields, which
  get the same range of days as a [rows table](#filtering-by-date). Other fields are refused when
  the page is built: search them instead.
- **It cannot export or total**, because it reads one page at a time. `export=`, `totals=` or
  `totals_of_all=` on it stop the page with a sentence that says what to write instead: read the
  rows with `self.api.all` in a `@ui.rows` handler, and table that. The same holds for `select=`,
  `select_if=`, `actions=`, `group_by=` and every group option (`group_actions=`, `group_cells=`,
  `group_label=`, `group_tick=`, `more_after=`), `expand=` and `expand_columns=`, chips and switches,
  `remember=` and `total_row=`, which need every row, and for `live=`: none of them is ever ignored.

```python
class FundCommitments(ui.State):
    @ui.rows
    def commitments(self):
        return self.api.all(Commitment, filters={"fund": self.params.key}, ordering="signed_on")


ui.table(FundCommitments.commitments,
         columns=[ui.column("investor__short_description", label="Investor"),
                  ui.column("amount", kind="number")],
         totals={"amount": "sum"}, export=True)
```

A row from `self.api` carries the related record's name beside each foreign key, under
`<field>__short_description` ([Related records](/show-your-data/records#related-records)), so a
rows table names that column itself. Its first column stays in place too, and `page_size=` and
`choose_columns=True` work on a model table as on any table.

## When not to use it

- **A few dozen items a person scans and switches**: [cards](/show-your-data/list#items-as-cards).
- **One record's values**: facts on a [record page](/show-your-data/one-record), not a table of one row.
- **A grid with AG Grid's own tools**: `lex_grid(Model, ...)` from `lex.lex_app.reflex`, RFDS's AG Grid over a
  model's rows, on a raw page or in a `ui.custom_block`.

## The way out to raw Reflex

1. **A cell no kind draws**: `ui.column(show=lambda row: ...)` returning `ui.text`, `ui.status` or `ui.link`, before
   anything raw.
2. **A table of your own beside lex.ui's**: in a section's
   [`ui.custom_block`](/make-it-your-app/your-own-reflex#a-raw-component-inside-a-lex-ui-page), `lex_table(Model, ...)` (RFDS's server-paged
   table over a model) or RFDS's `rfds.data_table` over a state of your own built on RFDS's `DataTableMixin`. Such a
   table stores the rows it shows, and its handlers check their values themselves.
3. **A raw page with lex.ui's table**: [`ui.embed(ui.table(...), name=...)`](/make-it-your-app/your-own-reflex#parts-inside-a-raw-page) keeps
   everything on this page - rows never stored, values checked on the server.
