---
title: "Test your dashboard"
description: "Test a dashboard's handlers and tables without a browser."
api:
  - "ui.testing"
---

`ui.testing` runs your handlers in an ordinary test, the way a browser would run them: through
Reflex's own event processing, for a signed-in user you name, with the grants you give them. No
browser, no running server, no Keycloak. You hand it a stand-in for `self.api`, so a test decides
exactly what lex-app "answers".

Most tests need two functions: `ui.testing.run` runs one handler, and `ui.testing.rows` reads a table's
rows. `ui.testing.search` reads what a searched field offers, `ui.testing.Harness` drives a tab through
several steps, `ui.testing.lex_api` answers `self.api` with lex-app's own views, and `ui.testing.GONE`
stands for a private value that has gone; each has its section below.

## A first test

Take a state with a table of open funds, a load and an action:

```python
# myproject/_dashboards/funds.py
from lex import ui
from myproject.models import Fund


class Funds(ui.State):
    selected: str = ""

    @ui.rows
    def open_funds(self):
        return self.api.all(Fund, filters={"status": "investing"})

    @ui.load
    def open(self):
        self.selected = str(self.params.get("fund") or "")

    @ui.action(requires=ui.edit(Fund))
    def close(self, pk: int):
        fund = self.api.get(Fund, pk)
        if fund["status"] == "closed":
            raise ui.Refuse(f"{fund['name']} is already closed.")
        self.api.update(Fund, pk, {"status": "closed"})
        self.selected = ""
        return ui.toast(f"{fund['name']} closed.", tone="success")
```

The tests give it a stand-in for `self.api` with the methods the handlers call, and check what
happened:

```python
# tests/test_funds.py
from lex import ui
from myproject._dashboards.funds import Funds
from myproject.models import Fund


class FakeApi:
    """Stands in for self.api: answers from a dict and records what was written."""

    def __init__(self, funds):
        self.funds = {fund["id"]: dict(fund) for fund in funds}
        self.updates = []

    def all(self, model, *, filters=None, **options):
        wanted = (filters or {}).items()
        return [f for f in self.funds.values() if all(f.get(k) == v for k, v in wanted)]

    def get(self, model, pk):
        return self.funds[pk]

    def update(self, model, pk, data):
        self.updates.append((pk, data))
        self.funds[pk].update(data)
        return self.funds[pk]


FUNDS = [
    {"id": 1, "name": "Alpine Growth I", "status": "investing"},
    {"id": 2, "name": "Harbor Credit II", "status": "closed"},
]


def test_an_editor_closes_a_fund():
    api = FakeApi(FUNDS)
    result = ui.testing.run(Funds, "close", pk=1, grants=[(Fund, "edit")], api=api,
                            fields={"selected": "1"})
    assert api.updates == [(1, {"status": "closed"})]
    assert result.fields["selected"] == ""
    assert [toast.message for toast in result.toasts] == ["Alpine Growth I closed."]
    assert result.error == ""


def test_a_closed_fund_is_refused():
    api = FakeApi(FUNDS)
    result = ui.testing.run(Funds, "close", pk=2, grants=[(Fund, "edit")], api=api)
    assert result.refused == "Harbor Credit II is already closed."
    assert api.updates == []


def test_a_viewer_cannot_close_a_fund():
    api = FakeApi(FUNDS)
    result = ui.testing.run(Funds, "close", pk=1, grants=[(Fund, "read")], api=api)
    assert result.denied
    assert api.updates == []


def test_the_load_reads_the_page_parameter():
    result = ui.testing.run(Funds, "open", params={"fund": "7"})
    assert result.fields["selected"] == "7"


def test_the_table_lists_the_open_funds():
    rows = ui.testing.rows(Funds.open_funds, api=FakeApi(FUNDS))
    assert [row["name"] for row in rows] == ["Alpine Growth I"]
```

Run them with `lex pytest`, like the project's other tests: it sets Django up before the tests
import `lex.ui`.

## Running a handler

```python
result = ui.testing.run(State, "handler", user=..., grants=..., params=..., fields=..., api=..., claims=...,
                        **arguments)
```

It runs the handler to the end - an action, a load or a job - and returns what it did. The
handler's own arguments are passed as keywords: `pk=1` above. A handler that hands on to another
(`return Other.handler`) has ended only when that one has too: `run` returns once every handler
it handed on has run, however long they take.

Each call runs in a fresh browser tab, against a server that remembers nothing of the last test:
no workspace area, private value, review key or running job of an earlier `run` is seen.

The arguments reach the handler as a browser sends them - through JSON:

| You pass | The handler receives |
| --- | --- |
| `when=date(2026, 11, 30)` | `"2026-11-30"` (text; a parameter typed `date` is converted back, as in the app) |
| `amount=Decimal("1.00")` | `1.0` (a number) |
| `picks={7: True}` | `{"7": True}` (a dict's keys are text) |
| `item=object()` | nothing: `run` raises `TypeError`, since no browser can send it |
| `ratio=float("nan")` (or an infinity) | `None`, as a browser's `JSON.stringify` writes it |

So a test passes only when the app would: pass what the page sends, and seed anything else with
`fields=`.

| Argument | What it does |
| --- | --- |
| `user="tester"` | the signed-in user's username; `self.user.name` is the same, and the e-mail is `<user>@example.test` |
| `grants=()` | what the user is granted: `(Model, "scope")` pairs, or strings such as `"myproject.Fund:edit"`; without them the user is granted nothing. A string without its `:scope` raises `ValueError` |
| `params=None` | the page's parameters, as `self.params` reads them: `{"fund": "7"}`. In a `Harness`, a tab reads them from its address too, as a browser's router does (`/funds/7?tab=notes`: `key` and `tab`); `params=` wins over the address |
| `claims=None` | the claims of the person's access token, as the server verified them: `self.user.claims`, `.roles`, `.auth_time` and a `@ui.rule` read them (`{"realm_access": {"roles": ["admin"]}, "auth_time": 1764590400}`); without them, none |
| `fields=None` | values for the state's fields before the handler runs: what the page already shows |
| `api=None` | the object `self.api` returns. A handler that uses `self.api` needs one: without it, the call fails and the run ends as an unexpected error |

`requires=` is checked as it is in the app: without the grant, the body never runs and
`result.denied` is true.

## What a run returns

| `result.` | Holds |
| --- | --- |
| `fields` | the state's fields after the run, as a dict |
| `toasts` | the toasts shown, each with `.message`, `.tone` and `.description` |
| `goto` | the address of the last `ui.goto`, or `None` |
| `downloads` | the files handed to the user, each with `.filename` and `.data` (or `.url`) |
| `refused` | the message shown for an expected refusal - a `ui.Refuse`, or lex-app's API turning a request down as invalid - else `""` |
| `denied` | whether the user was told they are not permitted to do this |
| `not_found` | the sentence of a `ui.NotFound` the handler raised (lex-app's own when it gave none), else `""`; a `testing.Harness` has it too |
| `error` | the "Something went wrong" message of an unexpected error, with its reference, else `""` |
| `running`, `failed` | what `ui.running` and `ui.failed` read after the run |
| `updates` | each change the browser was sent, in order, as a dict of field values |
| `events` | what the browser was told to run itself, in order - a navigation (`_redirect`), a script - each Reflex's `Event`, with `.name` and `.payload` |

A failure does not raise in the test: it is reported, as the user would see it. When a handler
breaks unexpectedly, `result.error` is set and the traceback is logged.

**A guarded form's navigation.** When the submit of a [`ui.form(guard=True)`](/let-people-act/forms#before-unsent-input-is-lost)
returns `ui.goto(...)`, `result.goto` names where it sends the person, but the browser is not sent there yet:
`result.events` holds a script instead, which waits until the page has drawn the form as sent (two animation
frames) and then asks the server for the navigation, with `ui.State`'s event `ui_go`. A test of the whole way
sends that event itself, in a `Harness` (below), with the form's page built as when lex-app starts:

```python
async with ui.testing.Harness(api=api) as h:
    await h.open_tab("/orders/new")
    await (await h.send(NewOrder, "create", values={"name": "Acme"})).wait_all()
    await (await h.send(ui.State, "ui_go")).wait_all()
    assert [event.name for event in h.events][-1] == "_redirect"
```

The navigation is handed out once: a second `ui_go` answers nothing.

## Reading a table's rows

```python
rows = ui.testing.rows(Funds.open_funds, user=..., grants=..., params=..., api=..., fields=...,
                       search="", filters=None, table=None)
```

It returns the rows a table over that `@ui.rows` handler would get, after its search and filters.
Here a mistake raises, so the test fails on it, instead of the table showing an error:

- a handler with `requires=` that the user is not granted raises `PermissionError`;
- a handler that changes the state raises an error naming the field;
- a handler that returns something other than a list of dicts raises an error that says what to
  return.

Pass the table itself to see exactly what its browser receives - only the table's columns and the
row's `id`, through the table's own search:

```python
def test_the_search_box_finds_a_fund():
    table = ui.table(Funds.open_funds, columns=["name"], search=True)
    rows = ui.testing.rows(Funds.open_funds, api=FakeApi(FUNDS), table=table, search="alpine")
    assert rows == [{"id": "1", "name": "Alpine Growth I"}]
```

`filters=` maps a field to the one value its rows must have: `filters={"status": "investing"}`.
With `table=`, it may only name the table's filters that offer a list of choices; any other name
- a date filter too - raises an error that lists the ones it takes.

## What a searched field offers

A [searched choice](/let-people-act/forms#a-choice-searched-on-the-server) asks its `@ui.rows` handler as
the user types. `ui.testing.search` types for you and returns what the browser would be offered.
Take the form of that section, on a page of its own:

```python
@ui.page("/commitments/by-investor")
def commitments_of_an_investor():
    return ui.form(title="Commitments of an investor",
                   fields=[ui.field("investor", options=ByInvestor.investors, required=True)],
                   submit=ByInvestor.list_commitments,
                   result=[ui.table(ByInvestor.commitments, columns=["fund", "amount"])])


def test_the_investor_field_searches_by_name():
    ui.dashboard(commitments_of_an_investor)()   # builds the page, as lex-app does when it starts
    offered = ui.testing.search(ByInvestor.list_commitments, "investor", "fund", api=investors)
    assert [one["label"] for one in offered] == ["Fjord Sovereign Fund", "Rhine Pension Fund"]
```

Here `investors` is a stand-in whose `list` answers the investors, as `FakeApi` answers funds.

- Name the form by its `submit=` handler and the field by its key. It takes the same `user=`,
  `grants=`, `params=` and `api=` as `run`.
- Each match is `{"value": ..., "label": ...}`, exactly as the browser gets it.
- The form's page must be built first, as lex-app builds it when it starts: `ui.dashboard(page)()`
  builds it in a test. A key that is not a searched field of that form raises an error that says
  what one is.
- A field narrowed by the form ([its handler takes `values`](/let-people-act/forms#fields-that-depend-on-another))
  gets what the form holds, as the browser sends it with each search: `values={"region": "Europe"}`
  is what the person chose in the choices and boxes before the field. A field the browser does not
  send with the search -- a text box, a field after this one -- given there raises an error, as does
  `values=` for a handler that takes none. In a `Harness`, a search without `values=` sends what
  `h.fill` last gave the form.

## A private value that is gone

A [`ui.private`](/long-running-work/private-results) value is kept only for a while. To test what a
handler does once it is gone, seed it with `ui.testing.GONE`:

```python
def test_a_gone_report_asks_to_start_again():
    result = ui.testing.run(Report, "export", fields={"_report": ui.testing.GONE})
    assert result.refused.startswith("This is no longer available")
```

The field is seeded through its own store, as lex-app keeps it, and a value you seed instead is
read as written.

## Against lex-app's own API

A stand-in such as `FakeApi` answers what you tell it to. To check what lex-app itself does with
the handler's calls - the model's permissions, validation, lifecycle hooks, audit entries and
calculations - give the handler `ui.testing.lex_api(client)`:

```python
from django.test import TransactionTestCase


class Investors(ui.State):
    names: list[str] = []

    @ui.action
    def find_pension_funds(self):
        self.names = [row["name"] for row in self.api.list(Investor, filters={"kind": "pension"})]


class InvestorsTest(TransactionTestCase):
    def test_lists_the_pension_funds(self):
        Investor.objects.create(name="Rhine Pension Fund", kind="pension")
        # self.client is signed in as "analyst", the way your project's API tests sign in
        api = ui.testing.lex_api(self.client)
        result = ui.testing.run(Investors, "find_pension_funds", user="analyst", api=api)
        assert result.fields["names"] == ["Rhine Pension Fund"]
        assert api.calls == [("GET", "/api/model_entries/investor/list")]
```

The views answer on a thread of their own, with their own database connection, so put such tests
in a `TransactionTestCase`, as for [handlers that query the
database](#handlers-that-query-the-database).

- Every call of `self.api` is answered in the test's own process by lex-app's views, through
  Django's test client: no server, no HTTP.
- `client` is Django's or Django REST framework's test client, signed in the way your project's
  API tests sign in. lex-app's API acts as the client's user, as it acts as the signed-in user in
  the browser.
- **`user=` must be the client's user**, by its username, id or e-mail, since it is what the
  handler reads as `self.user`. The first call refuses a test where the two differ, saying the
  `user=` to write; a client signed in as nobody is refused too.
- `.calls` lists the requests made, as `(method, path)`.

## Handlers that query the database

A handler with `requires=` may query the database directly. Its body runs on a worker thread with
its own database connection, so it does not see rows a test created inside an open transaction.
Put such tests in Django's `TransactionTestCase`, whose data every connection sees:

```python
from django.test import TransactionTestCase

from lex import ui
from myproject.models import Fund


class FundCount(ui.State):
    count: int = 0

    @ui.action(requires=ui.read(Fund))
    def recount(self):
        self.count = Fund.objects.count()


class FundCountTest(TransactionTestCase):
    def test_counts_the_funds(self):
        Fund.objects.create(name="Alpine Growth I", status="investing")
        result = ui.testing.run(FundCount, "recount", grants=[(Fund, "read")])
        self.assertEqual(result.fields["count"], 1)
```

Without `requires=`, the same query fails: a handler without it reaches data only through
`self.api`.

## Several steps in one test

`ui.testing.run` starts a fresh browser tab for each call. To run several handlers in one tab - a
load, then an action on what it loaded - use `ui.testing.Harness`, which `run` is built on:

```python
import asyncio


def test_open_then_close():
    api = FakeApi(FUNDS)

    async def scenario():
        async with ui.testing.Harness(grants=[(Fund, "edit")], params={"fund": "1"}, api=api) as h:
            await h.open_tab()
            await (await h.send(Funds, "open"))
            opened = await h.fields(Funds)
            await (await h.send(Funds, "close", pk=1))
            return opened, await h.fields(Funds)

    opened, closed = asyncio.run(scenario())
    assert opened["selected"] == "1"
    assert closed["selected"] == ""
```

`Harness` takes the same `user`, `grants`, `params` and `api` as `run`. `send` sends one event and
returns something to `await` until it has run; `fields` reads a state; `h.updates` and `h.results`
hold what the browser was sent and what the handlers returned. `send` passes its arguments through
JSON, as `run` does.

What the tab's browser received is public:

| `h.` | Holds |
| --- | --- |
| `updates`, `update_times` | each change the tab was sent, as a dict of field values, and when (seconds since the harness opened) |
| `events` | what the tab was told to run itself - a navigation (`_redirect`), a script - each Reflex's `Event` |
| `sent` | every update in order, changes and events alike: each has `.fields`, `.states` (the changes per state, as sent), `.events` and `.time` |
| `results`, `outcomes` | what the tab's handlers returned, and how each ended |

Each read of `updates`, `update_times`, `events` or `sent` returns a new list, what the tab was sent
so far: a list kept from an earlier read does not grow, so read it again after the next events.
`.clear()` on any of them forgets what the tab was sent so far, so the next read starts there.

### A Harness is a server and a tab

A `Harness` stands for a new server process and a new browser tab:

- Its tab has an id of its own: `h.token`, a fresh one each time unless you pass `token=`. Every
  event carries it as Reflex's socket does, so `self.tab_id` and `self.router.session.client_token`
  are the same, and the router names the page by its route (`/orders/[key]` for `/orders/7`), as
  in the app: `/index` for `/` and `/404` for a path no page has; the route's values are in the
  page's params with the address's query (`{"key": "7"}`), a query key's `-` written `_`.
- When the next `Harness` opens (or `run`, `rows`, `search`), everything the process kept for the
  last one's tabs ends, as when the person leaves: running jobs stop, private values, workspace
  areas, review keys, followed runs, queue rows and kept table rows go. A later `Harness` - even
  with the same `token=` - starts with nothing. Until then, a link the handlers handed out still
  answers: a test may fetch the file of `result.downloads[0].url` after `run` returned.
- **One `Harness` is open at a time.** Opening a second while one is open raises `RuntimeError`:
  the two would be one server. For another tab, of the same person or another, use `h.tab()`:

```python
async def scenario():
    async with ui.testing.Harness(user="anna", grants=[(Fund, "edit")], api=api) as anna:
        await anna.open_tab()
        bob = anna.tab(user="bob", grants=[(Fund, "read")])     # bob's tab, on the same server
        await bob.open_tab()
        await (await anna.send(Funds, "close", pk=1))
        await (await bob.send(Funds, "close", pk=2))
        return anna.outcomes, bob.outcomes
```

  A tab's events run as its person, in its tab; its `updates`, `events`, `results` and `outcomes`
  are its own. `h.tab()` alone is another tab of the same person, with the harness's grants,
  parameters and API; for another `user=` they default to none. A tab closes with its harness: do
  not `async with` it.
- `h.sign_in("bob", grants=[...])` signs another person in on the same tab: it keeps its id, as a
  browser tab does, and the next events are bob's - to test what the server does when a tab
  changes hands. `Harness(claims=...)`, `h.tab(claims=...)` and `h.sign_in(..., claims=...)` give the person's
  token claims.
- `await h.navigate("/funds/8")` moves the tab to another address: `self.params` follows it, as it does in the
  browser (a `ui.export(record="key")` card then drops fund 7's file).
- The app's event middleware does not run: the person is the one you name, and a raw handler's
  `lex_event(auth=...)` check (which that middleware makes) is not made here. lex.ui's own handlers
  check `requires=` themselves, so for them nothing changes.

`await h.search(Orders.create, "customer", "acme")` is `ui.testing.search` inside a longer test,
as `send` is `run`; `values=` there too, or the form's choices from the last `h.fill`.

A live form -- a field with [`on_change=`](/let-people-act/forms#a-field-that-runs-a-handler-as-it-changes),
or `ui.form(missing=True)` -- is filled in with `h.fill`: what the page sends as the form appears
(`start=True`), then what it holds after the person's changes. Each call returns once the handlers
of the fields that changed have run:

```python
async with ui.testing.Harness(user="anna") as h:
    await h.fill(Order.place_order, {"fund": "", "settles": ""}, start=True)
    await h.fill(Order.place_order, {"fund": "Cedar Venture III", "settles": ""})
    assert (await h.fields(Order))["classes"] == ["Founders", "Standard"]
    assert (await h.fields(ui.State))["ui_missing"]["Order.place_order"] == ["share_class", "settles", "amount"]
```

Build the form's page first, as when lex-app starts. A field's handler can also be run on its own,
`ui.testing.run(Order, "fund_changed", values={...})`: its values are read as the live form reads
them.

Some events start others that run in the background. Awaiting what `send` returns waits for the
event itself only; await its `.wait_all()` to wait for those too:
`await (await h.send(...)).wait_all()`.

`ui.testing.run`, `ui.testing.rows` and `ui.testing.search` start their own event loop, so call them from ordinary
test functions, not from `async def` tests.

## Tests written for the earlier `ui.testing`

`ui.testing` now behaves as a browser tab does in more ways. A test that leaned on the old
shortcuts fails where the app would; this is what to change:

| Before | Now | What to write |
| --- | --- | --- |
| Every `run`, `rows`, `search` and `Harness` used the tab `"tab1"`, and what one test left for it - workspace areas, private values, review keys, runs - was there for the next | each has a fresh tab; the next one to open forgets everything kept for the last one's tabs | do several steps in one `Harness`; use `h.token` as the tab's id; pass `token="tab1"` only where a test needs a fixed id |
| `run` read the result 50 ms after the handler, whether or not what it handed on had ended | `run` returns when the handler and everything it handed on have run | nothing; drop any `sleep` added to wait for a hand-on |
| arguments reached the handler as the Python objects passed | they cross JSON, as from a browser | pass what the page sends (`"2026-11-30"`, `"7"`), or type the parameter (`when: date`); seed other objects with `fields=` |
| `self.router.session.client_token` was `""` and the page's path was the address | the token is the tab id and the path is the page's route | nothing; code keyed by the router's token is now tested as it runs |
| two `Harness` objects could be open at once and shared one person | a second raises `RuntimeError` | open another tab with `h.tab(user=...)` |
| `grants=["app.Model"]` granted an empty scope | it raises `ValueError` | write `"app.Model:read"` |
| the events the browser was sent could only be read by replacing the harness's private record | `h.events`, `h.sent` and `result.events` | read them |
| `h.updates` (and the harness's other records) was the live list, growing as events ran | each read is a new list of what was sent so far | read `h.updates` again after the events, instead of keeping the list from an earlier read |
| a guarded form's `ui.goto` reached the browser with the handler's own updates | the browser asks for it two frames after the form was drawn as sent | assert `result.goto`, or send `ui.State`'s `ui_go` in a `Harness` and read the `_redirect` (above) |

## When not to use it

- **What only a browser shows** - the layout, the focus, a script's effect, what React draws: an end-to-end test
  in a browser.
- **A raw handler's `lex_event(auth=...)` check**: the app's event middleware does not run here
  ([A Harness is a server and a tab](#a-harness-is-a-server-and-a-tab)).
- **Plain Python a handler calls** - a method whose name starts with `_`, a calculation: test it directly.

## The way out to raw Reflex

- A raw `rx.State`'s methods are tested as plain Python, or end to end in a browser.
- A `@ui.custom` handler of a `ui.State` is sent like any other, `await h.send(State, "handler", ...)` in a
  `Harness`; lex.ui checks nothing in it, so the test asserts what the handler checks itself.
