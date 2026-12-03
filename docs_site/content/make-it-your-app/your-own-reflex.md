---
title: "Mix in your own Reflex"
description: "A page you write in Reflex yourself, with lex.ui parts inside."
api:
  - "ui.embed"
  - "ui.opens"
  - "ui.asks"
  - "ui.script"
---

Most pages are a [page kind](/show-your-data/addresses) and never need Reflex directly. A raw Reflex page is
for the rare page the kinds cannot express, and for a project that already has Reflex pages and
moves them to lex.ui one table at a time. On such a page you lay out components yourself, and you
can still use lex.ui's parts, links and handlers inside it.

## A raw page with a lex.ui table

```python exec
import reflex as rx
import rfds

from lex import ui
from docs_site.sandbox.models import Fund


class Picker(rx.State):
    """A raw Reflex state: the status the reader picked."""

    status: str = "investing"

    @rx.event
    def pick(self, value: str | list[str]):
        self.status = value[0] if isinstance(value, list) else value  # the picker sends a list or a str
        return ui.refresh(FundsByStatus.rows)


class FundsByStatus(ui.State):
    @ui.rows
    def rows(self):
        status = self.state(Picker).status
        return self.api.all(Fund, filters={"status": status}, ordering="name")
```

```python
import reflex as rx
import rfds

from lex import ui
from myproject.models import Fund


class Picker(rx.State):
    """A raw Reflex state: the status the reader picked."""

    status: str = "investing"

    @rx.event
    def pick(self, value: str | list[str]):
        self.status = value[0] if isinstance(value, list) else value  # the picker sends a list or a str
        return ui.refresh(FundsByStatus.rows)


class FundsByStatus(ui.State):
    @ui.rows
    def rows(self):
        status = self.state(Picker).status
        return self.api.all(Fund, filters={"status": status}, ordering="name")
```

```python demo
rfds.card(
    rfds.segmented_control(
        {"value": "investing", "label": "Investing"},
        {"value": "fundraising", "label": "Fundraising"},
        {"value": "closed", "label": "Closed"},
        value=Picker.status,
        on_change=Picker.pick,
        label="Status",
    ),
    ui.embed(ui.table(FundsByStatus.rows, columns=["name", "vintage", "status"]), name="Funds"),
    title="Funds by status",
)
```

The card and the status picker are RFDS components on a raw Reflex state; the table is a lex.ui
part. Pick a status: the raw handler `Picker.pick` changes its field and returns
`ui.refresh(FundsByStatus.rows)`, so the lex.ui table reads its rows again, as the user, with the
new status.

## The page itself

Write the page as a function that returns components, and register it with `lex_page`, lex-app's
counterpart of Reflex's `@rx.page`. It puts the page in lex-app's frame, requires a sign-in, loads
the user's grants, and can list the page in the navigation:

```python
import rfds

from lex import ui
from lex.lex_app.reflex import lex_page, permission


@lex_page("/funds-by-status", title="Funds by status", nav="Funds", requires=permission(Fund, "read"))
def funds_by_status():
    return rfds.page(
        rfds.page_header(title="Funds by status", path="/funds-by-status"),
        rfds.card(..., ui.embed(ui.table(FundsByStatus.rows, columns=["name", "vintage"]), name="Funds")),
    )
```

`requires=` here is a permission string, which `permission(Model, scope)` spells for you; a user
without it sees an access-denied notice. `on_load=` takes the page's `@ui.load` handlers, which
lex-app starts once the user's grants are known, as for a page kind. A load in `on_load=` declared
with `@ui.load(optional=True)` starts after the others have succeeded and fails only in place.

Choose this over a page kind only when you have to: a raw page has no slots to check, so lex-app
cannot tell you at start-up that something is in the wrong place, and its layout is yours to keep
in line with lex-app's look.

## Parts inside a raw page

`ui.embed(part, name=...)` turns any one lex.ui part into a Reflex component you can place anywhere: a
`ui.table` or a `ui.section`, and just as well a single button, a menu, key figures (`ui.stats`), a notice, a
note or a help mark, a job's outcome, a queue's table, an export card, cards, steps - and a `ui.form`. Its loads
and its table's rows start when it appears. `name` is the table's caption, and names the part in an error. The
other page kinds (`ui.record`, `ui.list`, `ui.calculation`) are refused: they belong on a
[`@ui.page`](/show-your-data/addresses) or a `@ui.dashboard`.

```python
@lex_page("/fund-overview", title="Fund overview", nav="Funds")
def fund_overview():
    return rfds.page(
        rfds.page_header(title="Fund overview", path="/fund-overview"),
        ui.embed(ui.stats([ui.stat("Funds", Overview.funds), ui.stat("Committed", Overview.committed,
                                                                     kind="money", currency="EUR")]),
                 name="Key figures"),
        ui.embed(ui.button("Close the quarter", Overview.close_quarter, confirm="Close the quarter?"),
                 name="Close"),
        ui.embed(ui.form(title="Note", fields=[ui.field("note")], submit=Overview.save_note), name="Note"),
    )
```

What the part needs is placed inside the embed: the dialog its button opens (`confirm=`, `ask=`, `opens=`, a
job's review), and, for a part holding an `exclusive=True` handler, the line saying it is running. The dialog
listing `ui.results` after a run is lex-app's frame's: a `lex_page` has it.

An embedded table reads its rows again by itself after a reconnect, as on a lex.ui page. Embedded in a
`@ui.page` - in a section's `ui.custom_block`, or in a raw dialog of the page's `overlays=` - it follows the page's
`requires=`, as a section's table does: its rows are read only for users the page grants. In a raw page it has no
page `requires=` to follow: what guards its rows is the rows handler's own `requires=` and lex-app's API, which
acts as the user.

In a `lex_page`, lex-app knows the page an embedded part is on. The part's handlers' `ui.lines` then show where it
has a place for them - at the top of an embedded section - and `ui.steps` keep the open step in the page's
address, as on a `@ui.page`. In a page lex-app does not build (a plain `rx.page`), each line is a toast, and steps
are refused.

Give every embedded part a `name=` of its own. What lex-app records for the part - the handlers its tables hold,
its steps - is kept under that name, so two parts under one name are checked as one: a handler one of them's
table holds may not be a plain button in the other, and a message about either names the same part.

## Raw components open lex.ui's dialogs

A raw component - an RFDS button in your own toolbar, a raw grid's row menu - can open the same dialogs a
`ui.button` opens. `ui.opens(DIALOG, *values)` opens a `ui.dialog`; `ui.asks(State.handler, *values, ...)` asks
before a handler runs: `confirm=` a question or a `ui.confirm(...)`, `ask=` fields, or, for a job declared with
`@ui.job(confirm=ui.review(...))`, its review with nothing else to write. Each returns the events to put in
`on_click`:

```python exec
import rfds

from lex import ui
from docs_site.sandbox.models import Fund


class Desk(ui.State):
    name: str = ""

    @ui.action(requires=ui.edit(Fund))
    def start(self, pk: int):
        fund = self.api.get(Fund, pk)
        if fund["status"] == "closed":
            raise ui.Refuse(f"{fund['name']} is closed: its name stays.")
        self.name = fund["name"]

    @ui.action(requires=ui.edit(Fund))
    def rename(self, pk: int, values):
        self.api.update(Fund, pk, {"name": values["name"]})
        return ui.toast("Fund renamed.", tone="success")

    @ui.action(requires=ui.edit(Fund))
    def close(self, pk: int):
        self.api.update(Fund, pk, {"status": "closed"})
        return ui.toast("Fund closed.", tone="success")


RENAME_FUND = ui.dialog(
    "Rename the fund",
    fields=[ui.field("name", required=True, value=Desk.name)],
    submit=Desk.rename,
    submit_label="Rename",
    check=Desk.start,
)
```

```python
import rfds

from lex import ui
from myproject.models import Fund


class Desk(ui.State):
    name: str = ""

    @ui.action(requires=ui.edit(Fund))
    def start(self, pk: int):
        fund = self.api.get(Fund, pk)
        if fund["status"] == "closed":
            raise ui.Refuse(f"{fund['name']} is closed: its name stays.")
        self.name = fund["name"]

    @ui.action(requires=ui.edit(Fund))
    def rename(self, pk: int, values):
        self.api.update(Fund, pk, {"name": values["name"]})
        return ui.toast("Fund renamed.", tone="success")

    @ui.action(requires=ui.edit(Fund))
    def close(self, pk: int):
        self.api.update(Fund, pk, {"status": "closed"})
        return ui.toast("Fund closed.", tone="success")


RENAME_FUND = ui.dialog(
    "Rename the fund",
    fields=[ui.field("name", required=True, value=Desk.name)],
    submit=Desk.rename,
    submit_label="Rename",
    check=Desk.start,
)
```

```python demo
rfds.card(
    rfds.cluster(
        rfds.button("Rename", on_click=ui.opens(RENAME_FUND, 1)),
        rfds.button("Close", intent="danger", on_click=ui.asks(
            Desk.close, 1, label="Close fund", tone="danger",
            confirm=ui.confirm("Close this fund?", irreversible=True, acknowledge=["I told its investors"]))),
        gap="2",
    ),
    title="Fund 1, in raw RFDS",
)
```

The two buttons are raw RFDS; the dialogs are lex.ui's, drawn beside the page. Rename runs `Desk.start` on the
server first, which fills the field (or refuses a closed fund), and the name goes to `Desk.rename` only from that
dialog. Close asks with a box to tick, counted on the server. The rules are those of a `ui.button` with the same
words: a handler a dialog guards (a `ui.dialog` with `check=`, a `ui.confirm(acknowledge=)`, a reviewed job) runs
only from its dialog - an `on_click=Desk.rename(1, {...})` written by hand runs nothing - and a raw use counts as a
button's in lex-app's checks, so the same handler cannot be guarded in one place and plain in another.

Call them while lex-app builds the page: inside a `lex_page` function, a `@ui.page` function (in a
`ui.custom_block`) or a `@ui.dashboard`, or a function those call (`ui.each`'s function included) - lex-app places
the dialogs beside that page. Called at module level, or in a page lex-app does not build, they are refused with a
message saying so: there, put a `ui.button` in `ui.embed(...)`.

### Learned as the app starts

A production server never compiles the pages: it serves the compiled frontend and builds only the pages whose
build makes a state of their own - often not `/`, which shows `main()`. So lex-app does not wait for a page to be
built. Every server process builds every page once before it serves anyone, and learns what each guards (a dialog's
check, a confirmation's ticks), gates by a locked step or hands to a table, and the dialogs its buttons open:

- **As the app is imported** (`create_app`): each `@ui.page`, each raw `lex_page`, the project's `main()`, every
  model's dashboard hook and the frame's header. A `ui.raw_build` page is learned the moment it is handed over.
- **When the server makes the app**, after your module has added its pages and before the first request: the app's
  own pages - `app.add_page(fn)` and `@rx.page` - so a `ui.embed` in them (a confirmation's ticks, a dialog
  declared in the function) is guarded too. If your project replaces `app.api_transformer`, the first event the
  process handles learns them instead, before it runs.
- **On a tab's reconnect**, anything added since.

These builds never run on the server's event loop: where the server makes the app inside its loop, and on a
reconnect, lex-app builds on a worker thread and waits for it, so a page function that reads the database is built
as it would be anywhere else.

A handler guarded there runs only from its dialog before any tab has opened the page, and the page's dialogs open in
every process. A process that compiles uses the start's build of a `@ui.page`, `main()` and the hooks, so those
functions still run once per start; a backend, which never compiles, keeps no page tree.

Building them runs your page functions in every server process as it starts - as the compile already did - so a
page function with a side effect (registering something, logging, reading a file) has it there too. Keep them free
of database reads: read data in a load or a rows handler.

A `@ui.page` that cannot be built stops the start, as it always has. Any other page or part that cannot be built at
the start does not stop the app: it is logged (a raw page as a warning, the others as an error with the traceback),
and the process fails closed:

- a handler it had guarded, gated or handed to a table, or that a table it had made would hold, is refused - also
  where a working page shows it (its table's action, for instance): the failed page might have guarded it;
- every lex.ui action or job that no page built in that process shows is refused too, saying that a page of the
  app could not be started. A handler cannot tell it is guarded until its button is built, and the failed page may
  have been about to build it. Handlers the working pages show run as usual - a button's, a form's, a table's, an
  action a raw component sends - and so do lex.ui's own follow-ups of a handler that ran: a job's `on_end=` and
  what a review's summary hands on (`ui.summary(then=)`). An action that only your raw Reflex code hands on is
  refused.

The refusals last until the process restarts; the error in the log names the page and the cause.

Call `ui.embed` inside the page function (or a function it calls). An embedded table made at module level knows no
page's `requires=`, so a `@ui.page` with `requires=` that shows it is refused at the start, saying so.

## A page you register by hand

A page added with Reflex's own `app.add_page(fn, route="/tools")` is not built by lex-app, so a `ui.asks` or
`ui.opens` in it has no page to place its dialog on (only `ui.embed` works there). Hand `add_page` the page through
`ui.raw_build` and its function stays as it is:

```python
app.add_page(ui.raw_build(tools_page, route="/tools"), route="/tools")
```

lex-app then runs `tools_page` the way it runs a `lex_page`: under a raw build, the dialogs its `ui.asks` and
`ui.opens` make placed after what it returns, built again for every compile. `ui.raw_build` learns the page at once,
in every server process (the handlers it guards, gates or hands to a table run only from there): `app` exists only
once the app has started, and a production server never builds the page. Access, the page's chrome and navigation
stay yours.

`route=` is the same route as `add_page`'s: a page added at another route is refused when the app compiles it, and
a route whose argument is named like a `ui.State` helper (`[user]`, `[state]`...) is refused at once. Give the page
lex.ui's visit as a `lex_page` has it - a new visit drops what the last lex.ui page showed, and the lines and steps
of its embedded parts find their place:

```python
app.add_page(ui.raw_build(tools_page, route="/tools"), route="/tools", on_load=ui.State.ui_open("/tools"))
```

A page that lex-app builds needs none of this: a `lex_page`, or a `@ui.page` with a `ui.custom_block`.

## Linking to a raw page

lex.ui links name pages, never addresses typed as text. To let a lex.ui link, button or table
lead to a raw page, declare it once with `ui.reflex_page`:

```python
ORDER = ui.reflex_page("/orders/[key]")
SEARCH = ui.reflex_page("/search", params=("q",))

ui.table(Orders.rows, open=ORDER, columns=["number", "customer"])   # every row opens its order
ui.link("Search", to=SEARCH, q="open")
ui.button("Open order 7", to=ORDER, key="7")
ui.address(ORDER, key=row["id"])                                     # in a @ui.rows handler
```

`params=` lists the query values the page accepts besides its route's arguments. When the app
starts, lex-app checks that every declared route is a page of the app; one that is not stops the
start with an error naming the route. `nav=` with `title=` also lists the page in an area of the
navigation: see [Navigation, header and menu](/make-it-your-app/navigation#a-raw-reflex-page-in-an-area).
There, `visible=` shows the entry only to users who meet it. It is not `requires=`, because
`ui.reflex_page` cannot guard the page it names: the page checks access itself, for example with
`lex_page(requires=...)` above.

## Raw handlers

- **On a raw `rx.State`**, an `@rx.event` handler is plain Reflex. To make a lex.ui table read
  again, return `ui.refresh(State.rows)`: it is a list of Reflex events, so a raw handler can
  return it as it is, or among its other events.
- **On a `ui.State`**, mark a raw handler `@ui.custom`. It behaves exactly like `@rx.event`
  (`@ui.custom(background=True)` is passed on), and `lex reflex check` lists every one for review.
  An unmarked `@rx.event` on a `ui.State` fails the check.
- **The other way round**, a lex.ui handler can hand on to a raw state: it may return another
  state's handler, `Orders.reload` or `Picker.pick("closed")`, among its results, and the browser
  runs it after the handler. Reflex's own events - `rx.call_script(...)`, `rx.set_clipboard(...)`,
  `rx.redirect(...)` - are handed on as they are, in order with its other results; prefer `ui.goto` and
  `ui.toast` where they fit.
- **A script** the browser runs after a handler is `ui.script(...)`: `return ui.script("window.print()")`.
  `callback=` hands the script's value to a handler of a state, raw or lex.ui:
  `ui.script("window.innerWidth", callback=Layout.set_width)`. The value comes from the browser, so the
  handler checks it. The text is code the browser runs: never join a person's value, or one from the database, into
  it (`f"alert('{name}')"` runs whatever the value says). Write a value in with `json.dumps`:
  `ui.script(f"navigator.clipboard.writeText({json.dumps(text)})")`.
- **A job's end** can be followed by a raw handler: `@ui.job(workspace=SYNC, on_end=SyncTool.write_ended)`
  (a raw state's `@rx.event` taking the outcome), or `on_end="after"` naming a `@ui.custom` handler of the job's
  state. See [job options](/long-running-work/job-options).
- **Leaving a page**: an `on_leave=` action taking `to` gets the address the tab went to, its path and query
  (`def leave(self, to): if not to.startswith("/tools/import"): ...`). It is the browser's report: decide on
  it what to keep, never what is allowed.
- **A tool's working data and private values** are reached from raw code too: `ui.area_of(SYNC, self)` in a raw
  handler, `await ui.area_for_request(SYNC, request)` in a raw route, and `ui.private.read(state, "_field")`.
  See [Keep a tool's working data](/long-running-work/workspace#from-raw-reflex).
- **One operation at a time**, raw and lex.ui together: `ui.hold` takes, sees and gives back lex.ui's per-page
  hold - the one an `exclusive=True` run takes. In a raw background handler (`@ui.custom(background=True)`),
  around work done outside the tab's lock: `async with ui.hold(self, "Saving the plan") as ticket:` - `ticket` is
  `None` while anything holds the page; the hold is taken and given back under the tab's lock however the block
  ends, and while it is on, every lex.ui handler pressed on that page is refused in its words ("Saving the plan is
  running. Try again when it has finished."). For a hold that spans several events: `ticket = await
  ui.hold.take(self, words)` and `await ui.hold.release(self, ticket)` - in a background handler each inside
  `async with self`, the release in a `finally`. A ticket frees its own hold only, on the page it was taken on.
  Leaving the page does not free it - one at a time holds across navigation, as for lex.ui's own runs: a person who
  goes away and comes back still waits. A forgotten hold ends with the tab, or when lex.ui's sweep finds the process
  that took it gone; give it back in a `finally`. `await ui.hold.words(self)` says what holds the page ("" when nothing, a lex.ui
  run's words too), and a raw component reads `ui.hold.shown`, the same words in the browser
  (`disabled=ui.hold.shown != ""`).
  Keep the work inside a hold from blocking the event loop: run synchronous work (a slow library call, a file
  read) with `await asyncio.to_thread(...)`. A process is judged gone when its heartbeat key in Redis has not been
  refreshed for 30 seconds, so a loop stalled that long can look gone to another worker, which then frees the hold.
  For the same reason, run Redis with an eviction policy that keeps keys with an expiry - `noeviction` or an
  `allkeys-*` policy, not a `volatile-*` one - and with persistence if it may restart while work runs.

## A raw component inside a lex.ui page

The opposite case - a lex.ui page that needs one component the vocabulary does not have - does
not need a raw page. Put the component in a section with `ui.custom_block`, and say why:

```python
ui.section(
    "Cash flows",
    ui.custom_block(cash_flow_chart(FundView.flows), reason="A waterfall chart, which lex.ui does not have."),
)
```

`reason=` is required: it tells whoever reads the code why the vocabulary did not do. Like every
part, the block takes `visible=`.
