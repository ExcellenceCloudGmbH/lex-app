---
title: "List and find records"
description: "A page that lists things, with a title, a table and actions."
api:
  - "ui.list"
  - "ui.cards"
  - "ui.toggle"
---

`ui.list` is the page for finding things: a title, one table to search, sort and open rows from,
and the page's actions in its header.

## Open funds, and a new one

```python exec
from lex import ui
from docs_site.sandbox.models import Fund


class OpenFunds(ui.State):
    @ui.rows
    def rows(self):
        return self.api.all(Fund, filters={"status__in": ["investing", "fundraising"]}, ordering="-vintage")

    @ui.action(requires=ui.create(Fund))
    def new_fund(self):
        number = self.api.list(Fund).count + 1
        fund = self.api.create(Fund, {"name": f"New fund {number}", "vintage": 2026, "status": "fundraising",
                                      "size": 0, "currency": "EUR"})
        return ui.toast(f"{fund['name']} created.", tone="success")
```

```python
from lex import ui
from myproject.models import Fund


class OpenFunds(ui.State):
    @ui.rows
    def rows(self):
        return self.api.all(Fund, filters={"status__in": ["investing", "fundraising"]}, ordering="-vintage")

    @ui.action(requires=ui.create(Fund))
    def new_fund(self):
        number = self.api.list(Fund).count + 1
        fund = self.api.create(Fund, {"name": f"New fund {number}", "vintage": 2026, "status": "fundraising",
                                      "size": 0, "currency": "EUR"})
        return ui.toast(f"{fund['name']} created.", tone="success")
```

```python demo
ui.list(
    title="Open funds",
    table=ui.table(
        OpenFunds.rows,
        columns=["name", "vintage",
                 ui.column("status", kind="status", tones={"investing": "info", "fundraising": "warning"})],
        search=True,
    ),
    actions=[ui.button("New fund", OpenFunds.new_fund)],
)
```

Click **New fund**: the fund is created through `self.api`, a toast says so, and the table reads
its rows again, as a table does after an action of its own state succeeds. As a Viewer, the
action is refused: `requires=ui.create(Fund)` is not met.

## The slots

- **`title=`** is a sentence or a state value.
- **`table=`** is one `ui.table(...)`, over a model or a `@ui.rows` handler, or
  [`ui.cards(...)`](#items-as-cards). Everything a table can do is on [Tables](/show-your-data/tables).
- **`actions=`** are buttons in the page's header, placed as on a [record page](/show-your-data/one-record#the-slots):
  the first is the primary one (unless it is dangerous or a link), a single action besides the primary
  one is a button, and two or more besides the primary one go into a "More actions" menu.
- **`load=`** is a `@ui.load` to run before the page shows. Until it has finished, the whole page
  shows a skeleton, so no action can be clicked before the data it acts on has arrived.

On a `@ui.page`, the search box of a list page's table over a `@ui.rows` handler (or `ui.cards`)
is kept in the address's `q` parameter: a link such as `/funds?q=growth` opens the list already
searched, and what the user types is written back to the address, so a reload or a copied link
keeps the search. A model table's search is not kept in the address (`ui.table(Fund, ...)`): to
link to a searched list, give the page a `@ui.rows` handler.

```python
@ui.page("/funds", nav="Funds", requires=ui.read(Fund))
def funds():
    return ui.list(
        title="Open funds",
        table=ui.table(OpenFunds.rows, columns=["name", "vintage"], search=True),
        actions=[ui.button("New fund", OpenFunds.new_fund)],
    )
```

## Items as cards

`ui.cards` shows the rows of a `@ui.rows` handler as cards in a grid: a heading, a few facts, a
status, actions and a switch on each. The heading leads the card with the status and the switch on its
right; each fact is a label and its value on one line. The cards stand side by side while the width
allows. It goes wherever a table goes, a list page's `table=` included, and reads, pages and searches
its rows on the server the same way.

```python exec
class WatchedFunds(ui.State):
    watched: list[int] = [2]

    @ui.rows
    def rows(self):
        return [{**fund, "watched": fund["id"] in self.watched} for fund in self.api.all(Fund, ordering="name")]

    @ui.action
    def watch(self, key, on):
        self.watched = sorted({*self.watched, int(key)} if on else set(self.watched) - {int(key)})

    @ui.action
    def details(self, key):
        return ui.toast(f"Fund {key}.")
```

```python
class WatchedFunds(ui.State):
    watched: list[int] = [2]

    @ui.rows
    def rows(self):
        return [{**fund, "watched": fund["id"] in self.watched} for fund in self.api.all(Fund, ordering="name")]

    @ui.action
    def watch(self, key, on):
        self.watched = sorted({*self.watched, int(key)} if on else set(self.watched) - {int(key)})

    @ui.action
    def details(self, key):
        return ui.toast(f"Fund {key}.")
```

```python demo
ui.cards(
    WatchedFunds.rows,
    title="name",
    facts=["vintage", ui.column("size", kind="money", currency="currency")],
    status=ui.column("status", kind="status", tones={"investing": "info", "fundraising": "warning"}),
    actions=lambda row: [ui.button("Details", WatchedFunds.details, row["id"])],
    toggle=ui.toggle("watched", WatchedFunds.watch, label="Watch"),
)
```

Turn a card's **Watch** switch: `watch` runs with the card's `key` and `on`, and the cards read
their rows again - because `watch` is a handler of the cards' own state, `WatchedFunds`, like any
action of a table's state. A toggle handler on another state returns `ui.refresh(WatchedFunds.rows)`
to the same end. The key is checked on the server against the rows the cards hold, as a table's
are.

- **`title=`** names the row's field shown as the heading; **`facts=`** are up to six fields or
  `ui.column(...)`s, formatted by their kind; **`status=`** a field, or a status column with tones.
- **`actions=`** is a function of the row, as a table's `row_actions=`; a `ui.link` there is drawn
  as a link (in the link colour, underlined), where a table's row shows a small button.
- **`toggle=ui.toggle(field, handler, label=)`** shows the row's true-or-false `field` as a switch;
  the handler takes `key` and `on`, and runs only from its cards: the same handler used elsewhere
  too stops the page when it is built.
- `search=True`, `empty=`, `page_size=` (24 by default) and `key=` work as on a table. The rows are
  never stored with the state.
- A search that finds nothing - the cards' own box, or a [`ui.find`](/show-your-data/tables#a-search-the-address-starts-and-parts-that-follow-it)
  box - shows one quiet line in the grid's place, "Nothing matches “zz”.", not the empty grid's "Nothing here
  yet" (or `empty=`), which says the list itself is empty. A part of the page that follows the grid's rows with
  `found_in(..., otherwise="No supplier matches “{text}”.")` says it in its own words instead: that line is
  the only one.

Use cards for a few dozen items a person scans and switches on or off; for many rows to compare,
sort and export, use a table.

### Tiles that open a page

A catalogue - reports, tools, the places a person goes from here - is cards with an icon or a picture, each one
link:

```python demo
ui.cards(WatchedFunds.rows, title="name", facts=["vintage"], icon="folder")
```

```python
@ui.page("/funds/[key]", requires=ui.read(Fund))
def fund():
    ...


class Catalogue(ui.State):
    @ui.rows
    def tiles(self):
        return [{"id": row["id"], "name": row["name"], "kind": row["kind"], "logo": row["logo_url"],
                 "page": ui.address(fund, key=row["id"])} for row in self.api.all(Fund)]


ui.cards(Catalogue.tiles, title="name", icon=("kind", {"report": "file-text", "tool": "wrench"}),
         picture="logo", open="page")
```

- **`icon=`** is an RFDS icon for every card, or `(field, {value: icon})`: the icon the row's value names, none for
  another value. An unknown icon stops the page when it is built, with RFDS's suggestion.
- **`picture=`** names the row's field holding an image's address, shown at the card's top. Only an address of the
  app (`/static/logo.png`) or an `https://` one is kept - checked on the server as the rows are read; anything else
  (`javascript:`, `//elsewhere`) reaches the browser as nothing. Icons and pictures are decorative: the title names
  the card for screen readers.
- **`open=`** names the row's field holding a `ui.address(...)`: the card's title becomes its link and the whole card
  opens it. It is one tab stop, read as the title; the card's own buttons and switch stay above the link and keep
  their own keys. A row whose field holds no address has a plain title.

For a tile drawn otherwise (a corner star, a closed tile), `rfds.card` under `rx.foreach` in a
[custom block](/make-it-your-app/your-own-reflex).

## When not to use it

- **One thing and its parts**: a [record page](/show-your-data/one-record).
- **A table inside another page**: put a [`ui.table`](/show-your-data/tables) in that page's section; `ui.list`
  is a whole page.
- **A few dozen items scanned and switched on or off**: [cards](#items-as-cards), which a list page holds too.

## The way out to raw Reflex

1. **One component the page lacks**: a list page has no sections, so a component beside the table needs a
   record page's section and [`ui.custom_block`](/make-it-your-app/your-own-reflex#a-raw-component-inside-a-lex-ui-page), or a raw page.
2. **The whole page**: write it with `lex_page` and RFDS's `templates.list_report` - the template a list page is
   drawn with - and give it the lex.ui table with [`ui.embed(ui.table(...), name=...)`](/make-it-your-app/your-own-reflex#parts-inside-a-raw-page).
   On a raw page, `lex_table(Model, ...)` from `lex.lex_app.reflex` is RFDS's server-paged table over a model
   without lex.ui; it stores the rows it shows with the state ([What reaches the
   browser](/show-your-data/tables#what-reaches-the-browser-and-what-is-kept)).
