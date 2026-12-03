---
title: "Load data when a page opens"
description: "A handler that fills a page when it opens."
api:
  - "@ui.load"
  - "ui.NotFound"
  - "ui.keep"
---

`@ui.load` marks the handler that fills a page's fields when the page opens: it reads the record
the page is about and puts what the page shows into the state. You write a plain function; lex-app
starts it at the right moment, shows the page's skeleton until it has finished, and shows its
failure when it fails.

## A page that loads

```python exec
import time

from lex import ui
from docs_site.sandbox.models import Commitment, Fund


class FundView(ui.State):
    name: str = ""
    vintage: str = ""
    status: str = ""
    investors: int = 0

    @ui.load
    def open(self):
        time.sleep(1)  # a slow source, so that you can see the page wait
        pk = self.params.get("key", 3)  # the page's [key]; this site has none, so fund 3
        fund = self.api.get(Fund, pk)
        self.name = fund["name"]
        self.vintage = str(fund["vintage"])
        self.status = fund["status"]
        self.investors = self.api.list(Commitment, filters={"fund": pk}).count


class Valuation(ui.State):
    net_asset_value: int = 0

    @ui.load
    def open(self):
        raise ui.Refuse("No valuation has been published for this fund yet.")
```

```python
import time

from lex import ui
from myproject.models import Commitment, Fund


class FundView(ui.State):
    name: str = ""
    vintage: str = ""
    status: str = ""
    investors: int = 0

    @ui.load
    def open(self):
        time.sleep(1)  # a slow source, so that you can see the page wait
        pk = self.params.get("key", 3)  # the page's [key]; this site has none, so fund 3
        fund = self.api.get(Fund, pk)
        self.name = fund["name"]
        self.vintage = str(fund["vintage"])
        self.status = fund["status"]
        self.investors = self.api.list(Commitment, filters={"fund": pk}).count


class Valuation(ui.State):
    net_asset_value: int = 0

    @ui.load
    def open(self):
        raise ui.Refuse("No valuation has been published for this fund yet.")
```

```python demo
ui.record(
    title=FundView.name,
    load=FundView.open,
    status=ui.status(FundView.status, tone="info"),
    facts=[ui.fact("Vintage", FundView.vintage), ui.fact("Investors", FundView.investors, kind="number")],
    sections=[
        ui.section("Strategy", ui.text("Core infrastructure in Europe and North America.")),
        ui.section("Valuation", ui.fact("Net asset value", Valuation.net_asset_value, kind="money"),
                   load=Valuation.open),
    ],
)
```

For a second the page shows a skeleton: `FundView.open` is still reading. Then the fund appears,
and the Valuation section shows its own failure in its place, because its load refused. The rest
of the page is not affected.

## How a load is attached

A load is not called by a button. You hand it to the page, and lex-app starts it:

- **`load=` on a page kind** - `ui.record(load=...)` or `ui.list(load=...)` - is the page's load.
  Until it has finished, the whole page shows a skeleton, header included, so that nobody clicks
  an action before the data it acts on has arrived.
- **`load=` on a `ui.section`** is that section's load. The section shows its own skeleton and,
  if the load fails, its own message. Section loads start once the page's load has succeeded (at
  once, on a page without one).

```python
@ui.page("/funds/[key]", requires=ui.read(Fund))
def fund():
    return ui.record(
        title=FundView.name,
        load=FundView.open,
        sections=[ui.section("Valuation", ..., load=Valuation.open)],
    )
```

Pass the handler itself, `load=FundView.open`, not a call: a load given to a page takes no
arguments. It reads the page's address from `self.params` - `self.params.key` for the route's
`[key]`, `self.params.get("w")` for an optional query value. Giving `load=` something that is not
an `@ui.load`, or one load to two places on the same page, stops the app from starting with an
error that names the page.

```md alert info
`@ui.page` has no `load=` of its own: the load belongs to the page kind or the section the page
function returns. The page's `requires=` only decides whether the loads start at all; what a load
may read is decided by its own `requires=` and by lex-app's API.
```

## When it runs

- **Every time the page opens**, after the user's permissions are known. Opening the same page
  again - another fund, or the same one - starts its loads again and shows the skeleton again.
- **The state starts clean.** The first load of a state in a visit puts the state's own fields
  back to their defaults before it runs, so a fund never shows the previous fund's values. List
  fields that should survive in `keep=`: `@ui.load(keep=("filter_text",))`. The state of a
  [kept form](/long-running-work/private-results#a-result-that-waits-for-the-user) is not reset at all.
- **A reconnect is the same visit.** When the browser loses its connection and gets it back, or
  the user reloads the page, Reflex asks for the page again: its loads run again, so the data is
  fresh, but nothing is reset, no form starts over and no private value is dropped. Following a
  link to the same page is a new visit, and so is a reload after **another person** signed in on
  the tab: theirs never continues the last person's visit
  ([The next user of a browser tab](/make-it-your-app/blocked-pages#the-next-user-of-a-browser-tab)).
- **A result that arrives too late is dropped.** If the user has left the page by the time a load
  finishes, what it read is discarded, and so is its failure. What the page showed is dropped too:
  see [when the user leaves](#when-the-user-leaves).
- **On a page without an address** - a [`@ui.dashboard`](/show-your-data/addresses), or a part placed with
  [`ui.embed`](/make-it-your-app/your-own-reflex) - each load starts when its part of the page appears,
  and clears its state every time it starts. Give each of those loads a state of its own.

The body runs in a worker thread, on a copy of the state: what it changed is written to the state
when it ends, or at each `yield` if it yields partway through.

## When it takes longer than usual

A load that is still reading after 30 seconds says so: under its skeleton the page, or the section,
shows "This is taking longer than usual." with a **Try again** button. Try again starts that load
over and nothing else - the page's other loads and tables keep what they have - and whatever the
first run reads later is dropped. A table does the same while it reads its rows. Try again does not
stop the first run: its body goes on to its end on its worker thread (one of the 16 that actions and
loads share, `LEX_UI_ACTION_THREADS`), only its result is thrown away. A load that hangs and is tried
again many times holds a thread each time; give a slow source a timeout of its own.

A load that is slow on purpose - a report built from a year of transactions - gives its part more
time, so nobody is told it is unusual:

```python
@ui.page("/reports/yearly", slow_after=120)        # every load and table of the page
def yearly():
    return ui.record(
        title="Yearly report",
        load=Yearly.open,
        sections=[ui.section("Transactions", ui.table(Yearly.lines, columns=["day", "amount"]),
                             slow_after=300)],   # this section, its load and its table
    )
```

`slow_after=` is a number of seconds above 0; a section's wins over its page's. One load placed in two parts
with different `slow_after=` values waits as long as the part built last says, on every page: give such a load
one value, or each part a load of its own.

## When it fails

A load fails the way an [action](/let-people-act/clicks) does: `raise ui.Refuse("...")` shows
its sentence as written; a refusal from lex-app's API shows the API's reason, or "You are not
permitted to do this." for a permission; anything else is logged and shows "Something went wrong"
with a reference. Where the message appears depends on the load:

| The load is | When it fails |
| --- | --- |
| a page kind's `load=` | the browser goes to an error page, "This page could not be opened", with the message and a **Try again** link back to the page; for a missing permission it says so instead |
| a section's `load=` | the section shows the message in its place, with **Try again**; the rest of the page stays |
| started when its part appears (a dashboard, `ui.embed`) | the message in its place, with **Try again** |
| a table's rows handler | the table shows the message, with **Try again** |

**Try again** runs that load once more, and only that one: a section's failure never reloads the
page. A refusal that offers a button (`ui.Refuse(..., action=ui.button("Reload page", Desk.reload_page))`) shows
it beside **Try again** - in a section's place, a part's and a table's; the error page a page kind's load goes to
leaves it out ([When it fails](/let-people-act/clicks#when-it-fails)).

## A part that stays current

Some parts change while the page is open: a status board, the counters of a queue, an inbox. `live=10` on a
section with a `load=` reads it again every 10 seconds, as long as the person is watching it:

```python exec
import datetime

from lex import ui
from docs_site.sandbox.models import Commitment


class Board(ui.State):
    commitments: int = 0
    read_at: str = ""

    @ui.load
    def read(self):
        self.commitments = len(self.api.all(Commitment))
        self.read_at = datetime.datetime.now().strftime("%H:%M:%S")
```

```python
import datetime

from lex import ui
from myproject.models import Commitment


class Board(ui.State):
    commitments: int = 0
    read_at: str = ""

    @ui.load
    def read(self):
        self.commitments = len(self.api.all(Commitment))
        self.read_at = datetime.datetime.now().strftime("%H:%M:%S")
```

```python demo
ui.section(
    "Board",
    ui.fact("Commitments", Board.commitments, kind="number"),
    ui.fact("Read at", Board.read_at),
    load=Board.read,
    live=5,
)
```

Watch **Read at**: it moves every five seconds. Switch on **Pause updates** and it stays.

- It reads again only while the tab is visible and the section is on screen; a hidden tab, or a section scrolled
  away, is not read.
- A refresh shows no skeleton and resets nothing: the section keeps what it shows until the new data is in. A
  refresh is skipped while the last one still reads.
- A refresh that fails keeps the last data and says what failed above it, with **Try again**; the next refresh
  that reads takes the line away.
- **Pause updates** stops it until the person switches it off, or opens the page again.
- `live=` is a whole number of seconds from 2 to 3600, and needs `load=`.

A table over a `@ui.rows` handler takes `live=` itself, `ui.table(State.rows, columns=[...], live=10)`: its rows
are read again the same way, with the same switch, and a failed read keeps the rows shown. A model table reads
one page at a time and refuses it.

## When there is nothing to show

A page about one thing - a fund, a report - whose thing is not there should look like an address
that does not exist, not like an error. Raise `ui.NotFound` in the load:

```python
class ReportView(ui.State):
    title: str = ""

    @ui.load
    def open(self):
        try:
            report = self.api.get(Report, self.params.key)
        except ui.ApiError as refused:
            if refused.status == 404:
                raise ui.NotFound("This report no longer exists.") from None
            raise
        self.title = report["title"]
```

The page's load raising it shows lex-app's not-found page, "Page not found", with your sentence
(without one: "This does not exist, or no longer does.") and the way to the overview. Nothing is
logged as an error. In a section's load the sentence shows in the section's place; in an action or
a job it is a toast. `ui.NotFound` is a `ui.Refuse`: code that catches refusals catches it too.
Write it instead of sending the browser to `/404` yourself.

## When the user leaves

When the browser opens another page, what the page it left showed goes back to its defaults: the
fields of every state its parts read - a fact's value, a table's rows handler's state, a section's
load, raw Reflex in a `ui.custom_block` - and its private values. The data no longer sits in the
stored state once the person has moved on, and coming back loads the page afresh, as before. You
write nothing for it. Some things stay:

| Stays | Because |
| --- | --- |
| a state the next page shows too | a tool's pages may share one state: it is still on screen |
| a state declared `class Draft(ui.State, keep=True)`, or given to `ui.keep` | it is meant to outlive the page |
| a raw Reflex state that is not your project's - a library's, installed in site-packages | it is not the page's to drop |
| a field the browser stores: `rx.LocalStorage`, `rx.SessionStorage`, `rx.Cookie` | it is the user's, kept in their browser |
| everything of a page declared `@ui.page(..., keep=True)` | the page shows the last visit's data on return |
| a field a load keeps, `@ui.load(keep=("filter_text",))`, and a `ui.private(keep=True)` value | they say so |
| the result of a [kept form](/long-running-work/private-results#a-result-that-waits-for-the-user) | it waits for the user |
| a state whose `@ui.job` is still running, or that a running job writes through `self.state(...)` | it is reset when the job ends - after its `on_end`, when it has one - if the tab is still elsewhere (a run the tab only [follows](/long-running-work/jobs#a-run-going-in-another-tab) from another tab does not count) |
| a [workspace](/long-running-work/workspace) | it has its own rules |
| a [queue](/long-running-work/jobs#many-rows-one-at-a-time)'s rows and their statuses | they are kept in the server's memory for the tab and the person, never in the state: the queue's table shows what the last run left |
| a table's own state | it is lex-app's: its rows are read again on every visit and its [ticks](/show-your-data/tables#rows-people-tick-and-act-on) belong to one visit; its filters come back only when it [keeps them in the browser](/show-your-data/tables#keep-the-filters-for-the-next-visit) |

`ui.keep` works on any state, a raw Reflex one too, as a call or above the class:

```python
import reflex as rx

from lex import ui


@ui.keep
class Filters(rx.State):            # the region every page of the tool reads
    region: str = ""
```

A raw page in lex-app's frame (`lex_page`) drops nothing itself; the first time a tab opens it, lex-app builds its
function once to learn what it shows, so a state it shares with the page left stays. If that function cannot be built
on its own, a leave for that page resets nothing.

A page that needs to do something itself when it is left - drop a draft held in a workspace, clear
a store of your own - names an action of its state:

```python
PLANS = ui.workspace("plans")


class PlanDraft(ui.State):
    @ui.action
    def discard(self):
        self.workspace(PLANS).drop()          # the draft the page was editing


@ui.page("/plans/edit", on_leave=PlanDraft.discard)
def edit_plan():
    ...
```

It runs once, before the page's states are reset, as the user. A reload, a reconnect or the same
page opened again is not a leave. The leave is noticed when the tab opens its next page in
lex-app's frame, so closing the tab, or going to a site of its own, drops nothing until the stored
state expires.

**Leaving for a raw page.** A page your app adds itself - `app.add_page(tools, route="/tools")` or `@rx.page` - is
a page of the app too: when the server starts, lex-app adds its opener (`ui.State.ui_open("/tools")`) to that page's
load events, after the page's own `on_load`, unless the page sends it already. Opening it is then a leave of the
lex.ui page before it, so that page's `on_leave` runs, given the address (`to="/tools"` when the action takes
`to`). What the lex.ui page showed is reset once the tab opens a page lex-app knows - a lex.ui page, minus what that
page shows too - since lex-app does not know what the raw page shows; back on the page itself, nothing of it is reset.
The visit ends as for any page: a job declared `stop_on_leave=True` stops. lex-app's own pages (signing out, the error
page) are left as they are; a `ui.raw_build` page is your page, and gets the opener like any other. Your page's code is unchanged and nothing is
compiled again; there is no raw unmount handler to write. A page whose `on_load` already sends the opener (a
[`ui.raw_build`](/make-it-your-app/your-own-reflex) page that names it) is left as you wrote it.

A load with `requires=` that the user does not meet does not run its body: it fails as "not
permitted", like any handler.

## Showing its progress yourself

Page kinds show the skeleton and the failure for you. In a part you build yourself, three values
tell you where a load is:

| In a page | Is |
| --- | --- |
| `ui.loaded(FundView.open)` | true once the load has finished in this visit; false again while it runs on the next visit |
| `ui.running(FundView.open)` | true while it runs |
| `ui.failed(FundView.open)` | the message of its last failure, or `""` |

```python
ui.message(ui.failed(Valuation.open), tone="danger", visible=ui.failed(Valuation.open) != "")
```

## When not to use it

- **The rows of a table**: a [`@ui.rows`](/show-your-data/tables) handler, whose table pages, sorts and filters
  them on the server. A load would put every row into a field, and every field reaches the browser.
- **Data that changes while the page is open**: the load with `live=` on its section
  ([A part that stays current](#a-part-that-stays-current)).
- **Work the person starts**: an [`@ui.action`](/let-people-act/clicks) or a [`@ui.job`](/long-running-work/jobs).

## The way out to raw Reflex

- A raw page registered with `lex_page(on_load=[State.open])` starts its `@ui.load`s once the user's grants are
  known, as a page kind does ([The page itself](/make-it-your-app/your-own-reflex#the-page-itself)).
- A part placed with `ui.embed` starts its loads when it appears, as on a `@ui.dashboard`.
- Components of your own show where a load is with `ui.loaded`, `ui.running` and `ui.failed`
  ([Showing its progress yourself](#showing-its-progress-yourself)).
