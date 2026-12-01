"""lex.ui final review, fix batch B8: the data layer and the check -- what reaches lex-app's API, and what the
completion check knows.

Intent: `lex reflex check` knows every kind of lex.ui handler -- `@ui.action`, `@ui.job`, `@ui.load`, `@ui.rows`,
`@ui.custom` and `@ui.queue` -- from one list kept beside the decorators: none is reported as an undecorated public
method, and a handler of any kind called from another handler's body is reported. The names a state may not use are
the helpers' own list, everywhere they are said. A browser never sets one of the list API's own parameters -- the
page, the page size (`perPage=-1` answers every row), `ordering`, `as_of`, `serializer`, `pk_only` and the rest:
a raw `lex_table` or `lex_grid` takes filters only on its model's fields, and lex-app alone sets the control
parameters, once; a handler's `self.api.list` refuses a control parameter among its filters and a page size under
one. What a form hands a handler -- a Decimal, a date, a date and time, a time, a UUID -- is sent to lex-app's API
by `self.api.create`/`update` as lex-app reads it, so the forms docs' first example works end-to-end. A record's key
is quoted in every API path: `?`, `#`, `/` or `..` in a key never reaches another record. A refusal the API words
for people is shown; a proxy's page is not (a sentence with the status), and an expired sign-in says so. The files
being dropped into one area at the same time never take more than its `max_mb` on disk; a download whose file went
meanwhile is a 404, never a failure; an area's folder is deleted without holding up every other area; and the
folders of a process that ended are swept while the server runs, not only at its start. A regression reports correct
code as broken, lets a browser read every row in one request or another record by its key, loses a form's write,
shows a proxy's HTML, or fills the disk.
Cluster 1hw -- scenarios 1.1529-1.1540. Type: U (the check, the workspace) and E (lex-app's real views answer the
API in-process: ui.testing.lex_api).
Covers: lex/lex_app/reflex/ui/checks.py (find, _check_class, the docstring), lex/lex_app/reflex/ui/context.py
(HANDLER_DECORATORS, RESERVED, Api.list), lex/lex_app/reflex/data.py (LexApi.list/get/create/update/delete/
calculate, _send, filter_params, scope_params, LexTableState, LexGridState), lex/lex_app/reflex/ui/handlers.py
(_classify), lex/lex_app/reflex/ui/workspace.py (Staging, _delete_files, serve, serve_preview, sweep_dirs),
lex/lex_app/reflex/ui/runs.py (heartbeat).
Run: python -m lex pytest lex/test_project/tests/init/test_1hw_ui_data_layer_and_checks.py -v
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime
import json
import os
import re
import shutil
import tempfile
import textwrap
import threading
import time
import uuid
from decimal import Decimal
from pathlib import Path
from unittest import mock
from urllib.parse import quote, urlsplit

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import data, scaffold
from lex.lex_app.reflex.ui import checks, context, private, runs, testing, workspace
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State
from lex.test_project.tests._e2e_test_case import E2ETestCase
from lex.test_project.tests.init.models import UI_FUND_MODELS, UiFundBook

pytestmark = pytest.mark.init

DOCS = Path(__file__).resolve().parents[4] / "docs_site" / "content"
REF = uuid.UUID("2b1f3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d")
GOT: list = []

#: Every kind of lex.ui handler, each on a correct state, and one handler calling each of them.
EVERY_KIND = '''
from lex import ui

FILES = ui.workspace("files")


class Reader(ui.State):
    note: str = ""

    @ui.load
    def opened(self):
        self.note = "open"

    @ui.action
    def save(self):
        self.note = "saved"

    @ui.job
    def rebuild(self):
        self.note = "rebuilt"

    @ui.rows
    def files(self):
        return []

    @ui.custom
    def raw(self):
        self.note = "raw"

    @ui.queue(rows="files", workspace=FILES)
    def read_one(self, row):
        return "read"

    @property
    def shown(self):
        return self.note


class Caller(Reader):
    @ui.action
    def everything(self):
        self.opened()
        self.save()
        self.rebuild()
        self.files()
        self.raw()
        self.read_one({"id": 1})
'''


def _project(files: dict) -> list:
    folder = tempfile.mkdtemp()
    for name, text in files.items():
        path = Path(folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8")
    return scaffold.check_paths(Path(folder))


class TestCluster01hw_TheCheck(SimpleTestCase):
    """1.1529-1.1530: `lex reflex check` knows every handler kind and the helpers' names."""

    # -- 1.1529 --------------------------------------------------------
    def test_1_1529_every_handler_kind_is_known_to_the_check(self) -> None:
        """
        Scenario 1.1529: a state with one handler of each kind, and a handler calling each of them.
        Given: `_reflex_structure.py` with `@ui.load`, `@ui.action`, `@ui.job`, `@ui.rows`, `@ui.custom` and
               `@ui.queue(rows="files")` on a ui.State (and a property), and a subclass whose action calls each one.
        When:  `lex reflex check`'s lex.ui part reads the project.
        Then:  no handler is reported as a public method without a decorator; the six sibling calls are each an
               error; the custom handler is listed for review; the check's own error message names every
               decorator, @ui.rows and @ui.queue among them; one list says which decorators are handlers.
        """
        found = checks.find(_project({"_reflex_structure.py": EVERY_KIND}))
        undecorated = [f.message for f in found if "no lex.ui decorator" in f.message]
        self.assertEqual(undecorated, [], "every kind of handler is a lex.ui handler")
        calls = sorted(re.search(r"self\.(\w+)\(\)", f.message).group(1) for f in found
                       if f.level == "error" and "calls the handler" in f.message)
        self.assertEqual(calls, ["files", "opened", "raw", "read_one", "rebuild", "save"],
                         "a handler of each kind called from another handler is reported")
        self.assertEqual([f.level for f in found if "custom region" in f.message], ["note"])
        self.assertEqual(sorted(context.HANDLER_DECORATORS), ["action", "custom", "job", "load", "queue", "rows"],
                         "one list beside the decorators")
        for name in context.HANDLER_DECORATORS:
            self.assertTrue(callable(getattr(ui, name)), f"ui.{name} is lex.ui's decorator")
        broken = checks.find(_project({"_reflex_structure.py": "from lex import ui\n\nclass S(ui.State):\n"
                                                                "    def go(self):\n        pass\n"}))
        said = next(f.message for f in broken if "no lex.ui decorator" in f.message)
        for name in context.HANDLER_DECORATORS:
            self.assertIn(f"@ui.{name}", said, "the error names each decorator it would take")

    # -- 1.1530 --------------------------------------------------------
    def test_1_1530_the_reserved_names_are_one_list_everywhere_they_are_said(self) -> None:
        """
        Scenario 1.1530: the names a state may not use.
        Given: context.RESERVED, the helpers' names (`workspace`, `tab_id` and `progress` among them).
        When:  a state declares a field of each name; the check's docstring, what-code-knows.md, check.md and
               addresses.md are read.
        Then:  each field is an error; the docstring and each page name every one of them (what-code-knows.md's
               helper table has `self.workspace(...)` too).
        """
        fields = "".join(f"    {name}: str = ''\n" for name in context.RESERVED)
        found = checks.find(_project({"_reflex_structure.py": f"from lex import ui\n\nclass S(ui.State):\n{fields}"}))
        reported = sorted(re.search(r"S\.(\w+):", f.message).group(1) for f in found if "is reserved" in f.message)
        self.assertEqual(reported, sorted(context.RESERVED))
        self.assertIn("workspace", context.RESERVED)
        for name in context.RESERVED:
            self.assertIn(f"``{name}``", checks.__doc__, f"the check's docstring names {name}")
        for page in ("let-people-act/what-code-knows.md", "test-and-ship/check.md", "show-your-data/addresses.md"):
            text = (DOCS / page).read_text(encoding="utf-8")
            start = text.index("`user`, `api`, `params`")
            named = set(re.findall(r"`(\w+)`", text[start:start + 260]))
            self.assertEqual(set(context.RESERVED) - named, set(), f"{page} names every reserved name")
        helpers = (DOCS / "let-people-act/what-code-knows.md").read_text(encoding="utf-8")
        self.assertIn("| `self.workspace(", helpers, "the helper table lists self.workspace")


# -- the list API's control parameters ----------------------------------------------------------------------


class _Recorded(testing.LexViews):
    """lex-app's views in-process, each request's query and the number of rows answered kept for the test."""

    def __init__(self, client):
        super().__init__(client)
        self.queries: list = []
        self.answered: list = []

    async def request(self, method, url, *, params=None, json=None, headers=None):  # noqa: A002
        self.queries.append((method, urlsplit(url).path, list(params or [])))
        response = await super().request(method, url, params=params, json=json, headers=headers)
        with contextlib.suppress(Exception):
            body = response.json()
            self.answered.append(len(body.get("results", body.get("ids", []))) if isinstance(body, dict) else -1)
        return response


def _keys(query) -> list:
    return [key for key, _ in query]


class _BookReader(ui.State):
    """A handler reading the books through self.api, as a project's code does."""

    seen: list = []

    @ui.action
    def lookup(self, filters: dict, per_page: int = 25):
        self.seen = [row["name"] for row in self.api.list(UiFundBook, filters=filters, per_page=per_page)]

    @ui.action
    def peek(self, key: str):
        self.seen = [self.api.get(UiFundBook, key)["name"]]

    @ui.action
    def rename(self, key: str):
        self.api.update(UiFundBook, key, {"name": "Renamed"})

    @ui.action
    def drop(self, key: str):
        self.api.delete(UiFundBook, key)


class TestCluster01hw_ControlParameters(E2ETestCase):
    """1.1531-1.1533: the browser never sets the list API's own parameters."""

    e2e_models = UI_FUND_MODELS

    def setUp(self) -> None:
        super().setUp()
        for number in range(30):
            UiFundBook.objects.create(name=f"Oak {number:02d}", vintage=2025, currency="EUR")
        self.views = _Recorded(self.client)

        async def as_user(_state):
            return data.LexApi("test-token", base_url="http://testserver", client=self.views)

        patcher = mock.patch.object(data, "lex_api", as_user)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _events(self, state, steps) -> list:
        async def scenario():
            async with testing.Harness(user="e2e_user") as h:
                await h.open_tab()
                out = []
                for name, kwargs in steps:
                    try:
                        await (await h.send(state, name, **kwargs))
                    except Exception as exc:  # noqa: BLE001 - a refused event: noted, the next one still runs
                        out.append(("raised", name, type(exc).__name__))
                    shown = await h._state(state)
                    out.append((name, dict(getattr(shown, "filters", {}) or {}), dict(shown.scope)))
                return out

        return asyncio.run(scenario())

    # -- 1.1531 --------------------------------------------------------
    def test_1_1531_a_raw_lex_tables_browser_never_sets_a_control_parameter(self) -> None:
        """
        Scenario 1.1531: lex_table(UiFundBook) on a raw page, 30 books, 25 rows a page.
        Given: the table's state, read through lex-app's list view as the user.
        When:  the browser opens it with fixed filters naming perPage=-1, as_of, serializer, pk_only, page,
               `perPage!` and a field the model does not have beside `vintage`; then sends
               apply_filter("perPage" / "serializer" / "ordering", ...) and a filter on `name`.
        Then:  every request carries one `page`, one `perPage` (25) and none of the other control parameters
               nor the unknown field; the API answers 25 rows, never all 30; the stored scope keeps only `vintage`;
               the control filters are refused and never stored; the `name` filter is sent as a filter.
        """
        data.lex_table(UiFundBook, fields=["name", "vintage"])
        state = data.table_state(UiFundBook, columns=data.lex_columns(UiFundBook, ["name", "vintage"]),
                                 search_field="name", page_size=25)
        hostile = {"perPage": "-1", "as_of": "2020-01-01", "serializer": "default", "pk_only": "true", "page": "2",
                   "perPage!": "-1", "ordering": "-id", "nosuch": "1", "vintage": "2025"}
        out = self._events(state, [
            ("open", {"scope": hostile}),
            ("apply_filter", {"key": "perPage", "value": {"op": "eq", "value": "-1"}}),
            ("apply_filter", {"key": "serializer", "value": {"op": "eq", "value": "default"}}),
            ("apply_filter", {"key": "ordering", "value": {"op": "eq", "value": "-id"}}),
            ("apply_filter", {"key": "name", "value": {"op": "contains", "value": "Oak 1"}}),
        ])
        lists = [query for method, path, query in self.views.queries if path.endswith("/list")]
        self.assertTrue(lists, "the table read its rows")
        control = {"page", "perPage", "ordering", "as_of", "serializer", "pk_only", "startRow", "endRow", "ag_request"}
        for query in lists:
            keys = _keys(query)
            self.assertEqual((keys.count("page"), keys.count("perPage")), (1, 1), f"one page and page size: {query}")
            self.assertEqual(dict(query)["perPage"], "25", "lex-app's page size, never the browser's")
            self.assertEqual({k.rstrip("!") for k in keys} & control - {"page", "perPage", "ordering"}, set(),
                             f"no other control parameter: {query}")
            self.assertNotIn("nosuch", keys, "only the model's fields filter")
            self.assertNotIn("ordering", keys, "no sort was asked for: no ordering")
        self.assertTrue(all(count <= 25 for count in self.views.answered), f"never every row: {self.views.answered}")
        self.assertEqual(out[0][2], {"vintage": "2025"}, "the stored scope keeps the model's own field only")
        stored = [step[1] for step in out if step[0] == "apply_filter"]
        self.assertTrue(all(set(one) <= {"name"} for one in stored), f"no control filter is stored: {stored}")
        self.assertIn(("name__icontains", "Oak 1"), lists[-1], "a filter on a field still filters")

    # -- 1.1532 --------------------------------------------------------
    def test_1_1532_a_raw_lex_grids_browser_never_sets_a_control_parameter(self) -> None:
        """
        Scenario 1.1532: lex_grid(UiFundBook) on a raw page.
        Given: the grid's state, read through lex-app's list view as the user.
        When:  the browser mounts it with fixed filters naming perPage=-1, pk_only, as_of, serializer, a field
               the model does not have, and `currency`.
        Then:  the request carries one `page`, one `perPage` (the grid's 2,000) and the `currency` filter only;
               the grid holds the 30 books (pk_only would have answered none) and its scope keeps `currency`.
        """
        data.lex_grid(UiFundBook, fields=["name"])
        state = data.grid_state(UiFundBook, fields=["name"])
        out = self._events(state, [("open", {"scope": {"perPage": "-1", "pk_only": "true", "as_of": "2020-01-01",
                                                       "serializer": "default", "nosuch": "x", "currency": "EUR"}})])
        method, path, query = self.views.queries[-1]
        self.assertEqual(sorted(_keys(query)), ["currency", "page", "perPage"])
        self.assertEqual(dict(query)["perPage"], str(data.GRID_ROW_LIMIT))
        self.assertEqual(out[0][2], {"currency": "EUR"})
        self.assertEqual(self.views.answered[-1], 30, "every book, read as the grid reads them")

    # -- 1.1533 --------------------------------------------------------
    def test_1_1533_self_api_list_refuses_a_control_parameter_in_words(self) -> None:
        """
        Scenario 1.1533: a handler's self.api.list with a control parameter among its filters, or no page size.
        Given: a handler listing the books with the filters and page size it is given.
        When:  it runs with filters={"perPage": "-1"}, {"as_of": ...}, {"pk_only": "true"}, {"page": "2"},
               {"perPage!": "1"}, then per_page=-1 and per_page=0, then a plain filter.
        Then:  each of the first seven fails before a request is made (nothing reaches the API, the failure is
               logged saying which parameter is lex-app's own); the plain filter lists its rows.
        """
        bad = [({"perPage": "-1"}, 25), ({"as_of": "2020-01-01"}, 25), ({"pk_only": "true"}, 25), ({"page": "2"}, 25),
               ({"perPage!": "1"}, 25), ({}, -1), ({}, 0)]
        api = testing.lex_api(self.client)
        for filters, per_page in bad:
            with self.subTest(filters=filters, per_page=per_page), \
                    self.assertLogs("lex.lex_app.reflex.ui.handlers", level="ERROR") as logged:
                ran = testing.run(_BookReader, "lookup", user="e2e_user", api=api, filters=filters, per_page=per_page)
                self.assertEqual(ran.fields["seen"], [])
                self.assertTrue(any(o.kind == "error" for o in ran.outcomes))
                why = " ".join(str(r.exc_info[1]) for r in logged.records if r.exc_info)
                self.assertRegex(why, r"lex-app's own|page size")
        self.assertEqual(api.calls, [], "nothing reached the API")
        ran = testing.run(_BookReader, "lookup", user="e2e_user", api=api, filters={"name": "Oak 07"})
        self.assertEqual(ran.fields["seen"], ["Oak 07"])


# -- what a form hands a handler, sent on to the API -----------------------------------------------------------


class _NewFund(ui.State):
    """The forms docs' first example, as a project writes it, plus a time and a UUID of its own."""

    made: str = ""

    @ui.action(requires=ui.create(UiFundBook))
    def create(self, values):
        GOT.append(dict(values))
        fund = self.api.create(UiFundBook, {**values, "status": "open", "cut_off": datetime.time(17, 30), "ref": REF})
        self.api.update(UiFundBook, fund["id"], {"size": values["size"] * 2,
                                                 "signed_on": values["signed_on"] + datetime.timedelta(days=1)})
        self.made = f"{fund['name']} ({fund['vintage']}, {fund['currency']})"
        return ui.toast(f"{fund['name']} was created.", tone="success")


def _fund_form():
    return ui.form(
        title="New fund",
        fields=[
            ui.field("name", required=True),
            ui.field("vintage", kind="year", required=True),
            ui.field("currency", options=["EUR", "USD"], required=True),
            ui.field("size", kind="money", currency="EUR", help="The target size, in euros."),
            ui.field("signed_on", kind="date"),
            ui.field("closes_at", kind="datetime"),
        ],
        submit=_NewFund.create,
        result=[ui.section("Created", ui.fact("Fund", _NewFund.made))],
    )


class _Refusing(testing.LexViews):
    """A proxy in front of lex-app: answers every request with the given status and body."""

    def __init__(self, client, status, body, kind):
        super().__init__(client)
        self.status, self.body, self.kind = status, body, kind

    async def request(self, method, url, *, params=None, json=None, headers=None):  # noqa: A002
        self.calls.append((method, urlsplit(url).path))
        answer = type("Answer", (), {})()
        answer.status_code, answer.headers = self.status, {"content-type": self.kind}
        answer.content = self.body.encode()
        answer.text = self.body
        body = self.body

        def parsed():
            import json as json_mod

            return json_mod.loads(body)

        answer.json = parsed
        return answer


class TestCluster01hw_WritesAndPaths(E2ETestCase):
    """1.1534-1.1536: what is sent to lex-app's API, where, and what its refusals say."""

    e2e_models = UI_FUND_MODELS

    def setUp(self) -> None:
        super().setUp()
        GOT.clear()
        private.clear()

    # -- 1.1534 --------------------------------------------------------
    def test_1_1534_the_forms_docs_first_example_writes_its_values_through_lex_apps_api(self) -> None:
        """
        Scenario 1.1534: "A form that creates a record" (forms.md), with a date, a date and time, a time and a UUID.
        Given: the form (name, vintage year, currency choice, size money, signed_on date, closes_at datetime) on a
               page; a handler that creates the record from the values through self.api.create, adding a time and a
               UUID, then updates it with a Decimal and a date; lex-app's views answering in-process as the user.
        When:  the person sends Oak, 2025, EUR, 1250.50, 2026-11-30, 2026-12-15T09:30.
        Then:  the handler got a Decimal, a date and a date and time; the record exists with each value as given
               (size 2501.00 after the update, signed_on a day later, the time and the UUID); the result says
               "Oak (2025, EUR)" and a success toast is shown; nothing failed.
        """
        _fund_form().build(Build(page="t1hw-fund", route="/t1hw/fund"))

        async def scenario():
            async with testing.Harness(user="e2e_user", grants=[(UiFundBook, "create")],
                                       api=testing.lex_api(self.client)) as h:
                await h.open_tab("/t1hw/fund")
                await (await h.send(State, "ui_open", page="/t1hw/fund"))
                await (await h.send(_NewFund, "create", values={
                    "name": "Oak", "vintage": "2025", "currency": "EUR", "size": "1250.50",
                    "signed_on": "2026-11-30", "closes_at": "2026-12-15T09:30"}))
                return await h.fields(_NewFund), list(h.outcomes), list(h.results)

        fields, outcomes, said = asyncio.run(scenario())
        self.assertEqual([o.kind for o in outcomes if o.kind != "ok"], [], f"nothing failed: {outcomes}")
        got = GOT[0]
        self.assertIsInstance(got["size"], Decimal)
        self.assertIsInstance(got["signed_on"], datetime.date)
        self.assertIsInstance(got["closes_at"], datetime.datetime)
        book = UiFundBook.objects.get(name="Oak")
        self.assertEqual((book.vintage, book.currency, book.status), (2025, "EUR", "open"))
        self.assertEqual(book.size, Decimal("2501.00"), "the Decimal, doubled by the update")
        self.assertEqual(book.signed_on, datetime.date(2026, 12, 1), "the date, a day later by the update")
        expected = got["closes_at"]
        self.assertEqual(book.closes_at.timestamp() if expected.tzinfo else book.closes_at.replace(tzinfo=None),
                         expected.timestamp() if expected.tzinfo else expected, "the date and time as the form read it")
        self.assertEqual((book.cut_off, book.ref), (datetime.time(17, 30), REF))
        self.assertEqual(fields["made"], "Oak (2025, EUR)")
        self.assertIn("Oak was created.", [getattr(one, "message", "") for one in said])

    # -- 1.1535 --------------------------------------------------------
    def test_1_1535_a_records_key_is_quoted_in_every_api_path(self) -> None:
        """
        Scenario 1.1535: keys that would change the request.
        Given: two books, a and b; a handler that reads, renames and deletes the book whose key it is given.
        When:  it runs with `<b>?x=1`, `<b>#top`, `<a>/../<b>` and `a/b` as the key, then with b's own key.
        Then:  each made-up key is sent quoted (`%3F`, `%23`, `%2F`) in the request's path and finds no book: b is
               never read, renamed or deleted through it; b's own key reads it.
        """
        a, b = UiFundBook.objects.create(name="A", vintage=2024, currency="EUR"), \
            UiFundBook.objects.create(name="B", vintage=2025, currency="EUR")
        for key in (f"{b.pk}?x=1", f"{b.pk}#top", f"{a.pk}/../{b.pk}", "a/b"):
            api = testing.lex_api(self.client)
            for handler in ("peek", "rename", "drop"):
                with self.subTest(key=key, handler=handler):
                    ran = testing.run(_BookReader, handler, user="e2e_user", api=api, key=key)
                    self.assertEqual(ran.fields.get("seen", []), [], "b is not read through a made-up key")
                    self.assertTrue(ran.outcomes and ran.outcomes[-1].kind in ("denied", "missing", "refused"),
                                    f"refused: {ran.outcomes}")
            for method, path in api.calls:
                self.assertTrue(path.endswith("/one/" + quote(key, safe="")),
                                f"{method} {path} carries the key quoted")
        b.refresh_from_db()
        self.assertEqual(b.name, "B", "b was neither renamed nor deleted")
        ran = testing.run(_BookReader, "peek", user="e2e_user", api=testing.lex_api(self.client), key=str(b.pk))
        self.assertEqual(ran.fields["seen"], ["B"])

    # -- 1.1536 --------------------------------------------------------
    def test_1_1536_an_api_refusal_is_said_in_words_for_people(self) -> None:
        """
        Scenario 1.1536: what a refusal of lex-app's API says.
        Given: a handler reading a book; in front of lex-app, a proxy answering 413 with its HTML page, 502 with
               text, 401 (an expired sign-in), or lex-app's own 400 with `{"detail": ...}`.
        When:  the handler runs behind each.
        Then:  the 413 says the request was refused with its status and never the HTML; the 401 says the sign-in
               ended; lex-app's own words are shown as they are; the 502 is a failure with a reference.
        """
        html = "<html><body><h1>413 Request Entity Too Large</h1><hr>nginx</body></html>"
        cases = [(413, html, "text/html"), (401, '{"detail": "Token expired"}', "application/json"),
                 (400, '{"detail": "The vintage is in the future."}', "application/json"),
                 (502, "Bad gateway", "text/plain")]
        said = {}
        for status, body, kind in cases:
            ran = testing.run(_BookReader, "peek", user="e2e_user", api=_Refusing(self.client, status, body, kind),
                              key="1")
            said[status] = (ran.outcomes[-1].kind, ran.outcomes[-1].message)
        self.assertNotIn("<", said[413][1], "never a proxy's HTML")
        self.assertIn("413", said[413][1], "the status is said")
        self.assertEqual(said[413][0], "refused")
        self.assertIn("sign-in has ended", said[401][1].lower())
        self.assertEqual(said[400], ("refused", "The vintage is in the future."))
        self.assertEqual(said[502][0], "error")


# -- the workspace's disk -------------------------------------------------------------------------------------

SMALL = ui.workspace("small-1hw", max_mb=0.1)          # 104,857 bytes
LIMIT = int(0.1 * 1024 * 1024)
DROPS = ui.workspace("drops-1hw", max_mb=0.1)


class _Scans(ui.State):
    @ui.action
    def keep(self, values):
        GOT.append(list(values["scans"]))


def _drop_form():
    return ui.form(title="Scans", submit=_Scans.keep, workspace=DROPS, fields=[
        ui.field("scans", kind="file", accept=[".pdf"], max_files=3, max_mb=0.09)])


def _on_disk(folder: Path) -> int:
    """Every byte in an area's folder, part files included."""
    total = 0
    with contextlib.suppress(FileNotFoundError):
        for one in folder.iterdir():
            with contextlib.suppress(FileNotFoundError):
                total += one.stat().st_size
    return total


class TestCluster01hw_WorkspaceDisk(SimpleTestCase):
    """1.1537-1.1540: an area's disk, its downloads, its deletion and the sweep of ended processes."""

    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.public = Path(self.dir.name) / "reflex-uploads"
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(Path(self.dir.name) / "ws"),
                                               "REFLEX_UPLOADED_FILES_DIR": str(self.public)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)
        workspace.clear()
        private.clear()
        GOT.clear()

    # -- 1.1537 --------------------------------------------------------
    def test_1_1537_files_dropped_at_the_same_time_never_exceed_max_mb_on_disk(self) -> None:
        """
        Scenario 1.1537: drops into one area at the same time (max_mb=0.1, about 104 KB).
        Given: two files of 60 KB being staged into one area, part by part, at the same time; then three drops of
               60 KB on a form's file field through Reflex's upload route at the same time.
        When:  their parts are written in turns.
        Then:  the file whose part would take the two past max_mb is refused while it is written, with the area's
               sentence; the area's folder never holds more than max_mb; the other is committed whole; once it is
               removed, a file of 60 KB fits again. Through the route, the disk never holds more than max_mb while
               the drops arrive, and at most one drop is kept.
        """
        area = workspace.reach_for(SMALL, tab="t1", owner="anna")
        writers = {"first": area.begin("first.bin"), "second": area.begin("second.bin")}
        folder = writers["first"].folder
        part = b"x" * 10_000
        refused: dict = {}
        try:
            for _ in range(6):
                for name, writing in writers.items():
                    if name in refused:
                        continue
                    try:
                        writing.write(part)
                    except ui.Refuse as exc:
                        refused[name] = exc.message
                        writing.abort()
                    self.assertLessEqual(_on_disk(folder), LIMIT, "never more than max_mb on disk")
            self.assertEqual(len(refused), 1, f"one of the two is refused while it is written: {refused}")
            self.assertIn("over its limit", next(iter(refused.values())))
            survivor = next(writing for name, writing in writers.items() if name not in refused)
            handle = survivor.commit()
        finally:
            for writing in writers.values():
                writing.abort()
        self.assertEqual(handle.size, 60_000, "the other is committed whole")
        area.remove_file(handle)
        again = area.begin("second.bin")
        try:
            for _ in range(6):
                again.write(part)
            self.assertEqual(again.commit().size, 60_000, "the room is back once the first is gone")
        finally:
            again.abort()

        workspace.clear()
        _drop_form().build(Build(page="t1hw-drops", route="/t1hw/drops"))
        peak = [0]
        watching = threading.Event()

        def watch():
            root = Path(self.dir.name) / "ws"
            while not watching.is_set():
                for found in root.glob("*/*"):
                    if found.is_dir():
                        peak[0] = max(peak[0], _on_disk(found))
                time.sleep(0.0005)

        async def scenario():
            async with testing.Harness(user="anna", token="tab1") as h:
                await h.open_tab("/t1hw/drops")
                await (await h.send(State, "ui_open", page="/t1hw/drops"))
                pdf = b"%PDF-1.7\n" + b"x" * 60_000
                statuses = await asyncio.gather(*(h.upload(_Scans.keep, "scans", {f"s{n}.pdf": pdf}, chunk=2048)
                                                  for n in range(3)))
                kept = workspace.find("drops-1hw", tab=h.token, owner="anna")     # before the tab is forgotten
                return statuses, len(kept.files) if kept is not None else 0

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            statuses, kept = asyncio.run(scenario())
        finally:
            watching.set()
            watcher.join(5)
        self.assertLessEqual(peak[0], LIMIT, f"the drops never held more than max_mb on disk: {peak[0]}")
        self.assertLessEqual(kept, 1, f"at most one 60 KB drop fits: {statuses}")

    # -- 1.1538 --------------------------------------------------------
    def test_1_1538_a_download_whose_file_went_meanwhile_is_a_404(self) -> None:
        """
        Scenario 1.1538: the file goes between the route's checks and the response.
        Given: a staged PDF with a download link and a preview address, for anna.
        When:  each route answers, and the file is removed before the answer is sent.
        Then:  each answers 404 with an empty body; with the file there, the same answers send it (200).
        """
        area = workspace.reach_for(SMALL, tab="t1", owner="anna")

        async def who(_request):
            return "anna"

        async def answer(path):
            handle = area.stage_file("report.pdf", b"%PDF-1.7 report")
            link = workspace.issue_link(handle) if path == "link" else \
                f"{workspace.PREVIEW_PREFIX}{area.ident}/{handle.key}"
            scope = {"type": "http", "method": "GET", "path": link, "headers": [], "query_string": b"",
                     "asgi": {"version": "3.0", "spec_version": "2.4"}}
            serve = workspace.serve if path == "link" else workspace.serve_preview
            response = await serve(scope, principal=who)
            return response, scope, handle

        async def send_it(response, scope):
            sent = []

            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(message):
                sent.append(message)

            await response(scope, receive, send)
            start = next(m for m in sent if m["type"] == "http.response.start")
            return start["status"], b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")

        async def scenario():
            out = {}
            for path in ("link", "preview"):
                response, scope, handle = await answer(path)
                out[path, "there"] = await send_it(response, scope)
                response, scope, handle = await answer(path)
                os.unlink(area.path_of(handle))
                try:
                    out[path, "gone"] = await send_it(response, scope)
                except Exception as exc:  # noqa: BLE001 - what the server would turn into a 500
                    out[path, "gone"] = (500, type(exc).__name__.encode())
            return out

        out = asyncio.run(scenario())
        for path in ("link", "preview"):
            self.assertEqual(out[path, "there"], (200, b"%PDF-1.7 report"), f"{path}: the file is sent")
            self.assertEqual(out[path, "gone"], (404, b""), f"{path}: a vanished file is the same empty 404")

    # -- 1.1539 --------------------------------------------------------
    def test_1_1539_a_dropped_areas_folder_is_deleted_without_holding_up_the_others(self) -> None:
        """
        Scenario 1.1539: anna signs out while her area holds a large staged file whose deletion is slow.
        Given: anna's area with a staged file, bob's area; deleting a folder takes as long as the test says.
        When:  anna's areas are dropped (her sign-out) and, while her folder is still being deleted, bob stages
               and lists a file.
        Then:  the drop returns at once, anna's folder is no longer where it was; bob's work finishes within a
               second; anna's files are deleted once the deletion goes on.
        """
        anna = workspace.reach_for(SMALL, tab="t1", owner="anna")
        bob = workspace.reach_for(SMALL, tab="t2", owner="bob")
        place = anna.path_of(anna.stage_file("big.bin", b"x" * 1000)).parent
        go, deleting = threading.Event(), threading.Event()
        real = shutil.rmtree

        def slow(path, *args, **kwargs):
            deleting.set()
            go.wait(10)
            return real(path, *args, **kwargs)

        with mock.patch.object(shutil, "rmtree", slow):
            dropper = threading.Thread(target=workspace.forget, args=("anna",), daemon=True)
            started = time.monotonic()
            dropper.start()
            dropper.join(2)
            dropped_in = time.monotonic() - started
            self.assertTrue(deleting.wait(2), "the deletion started")
            done = threading.Event()

            def bobs_work():
                bob.stage_file("small.bin", b"y")
                _ = bob.files
                done.set()

            threading.Thread(target=bobs_work, daemon=True).start()
            bob_finished = done.wait(1)
            gone_from_its_place = not place.exists()
            go.set()
        self.assertLess(dropped_in, 1.5, "the drop does not wait for the deletion")
        self.assertTrue(bob_finished, "another area's work is not held up by the deletion")
        self.assertTrue(gone_from_its_place, "the dropped area's folder is gone from its place at once")
        bobs = bob.path_of("small.bin").parent.name

        def leftovers() -> list:
            return [one.name for one in place.parent.iterdir() if one.name not in (bobs, ".alive")]

        deadline = time.monotonic() + 5
        while leftovers() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertEqual(leftovers(), [], "anna's files are deleted")

    # -- 1.1540 --------------------------------------------------------
    def test_1_1540_ended_processes_folders_are_swept_while_the_server_runs(self) -> None:
        """
        Scenario 1.1540: a process ended just before this one started (a crash, a quick restart).
        Given: the heartbeat running; a folder of a process that ended, too young to sweep at start-up, which ages
               while this process runs.
        When:  the heartbeat beats on.
        Then:  the folder is removed while the server runs, not only at the next start; this process's own folder
               stays.
        """
        area = workspace.reach_for(SMALL, tab="t1", owner="anna")
        ours = area.path_of(area.stage_file("a.bin", b"x")).parent.parent
        dead = workspace.root() / "endedboot"
        dead.mkdir(parents=True)
        (dead / "file.bin").write_bytes(b"left behind")

        async def gone(_boot):
            return False

        async def scenario():
            with mock.patch.object(runs, "HEARTBEAT_SECONDS", 0.01), \
                    mock.patch.object(runs, "SWEEP_DIRS_SECONDS", 0.05, create=True), \
                    mock.patch.object(runs, "alive", gone), mock.patch.object(runs, "_redis", lambda: None):
                async with runs.heartbeat(None):
                    await asyncio.sleep(0.1)
                    self.assertTrue(dead.exists(), "too young at start-up: left")
                    old = time.time() - 3600
                    os.utime(dead, (old, old))
                    deadline = time.monotonic() + 3
                    while dead.exists() and time.monotonic() < deadline:
                        await asyncio.sleep(0.02)
                    return dead.exists()

        self.assertFalse(asyncio.run(scenario()), "swept by the heartbeat")
        self.assertTrue(ours.exists(), "this process's own folder stays")
