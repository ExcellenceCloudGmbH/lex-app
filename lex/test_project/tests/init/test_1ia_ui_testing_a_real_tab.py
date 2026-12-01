"""lex.ui final review, fix batch B11: ``ui.testing`` behaves as a browser tab does, and the suite runs in any order.

Intent: ``ui.testing.run``, ``rows`` and ``search`` each open a fresh browser tab, and a ``Harness`` its own: nothing
a test left in the server process for its tab -- workspace areas, private values, review keys, runs -- is seen by
the next one, even when a test names its tab. ``run`` returns once everything the handler handed on has run, however
long that takes. A handler's arguments reach it as a browser sends them: through JSON (a date as text, a Decimal as a
number, a dict's keys as text), and a value no browser can send is refused in the test. The router knows the tab by
the same id as ``self.tab_id``, and the page by its route. One Harness at a time: a second one is refused, and
``h.tab()`` opens another tab -- of the same person or another -- whose events run as that tab's person, with its own
updates, results and outcomes. What the browser is told to do (a navigation, a script) is read from ``h.events`` and
``result.events``. A grant without its scope is refused. A file dropped by a person the page refuses -- by its
permission or its rules -- is refused at the field and stages nothing. ``ui.testing.rows`` refuses a table over
another handler and a filter the table does not have. The test helper that rebuilds lex-app's URLs leaves the URLconf
importable when nothing had imported it before. A regression lets one test's tab leak into the next, reads a run's
result before the handed-on handler ended, passes a test the app would fail, runs one person's event as another's,
lets a refused person stage a file, or makes the suite depend on the order its files run in.
Cluster 1ia -- scenarios 1.1564-1.1576. Type: U (ui.testing.run/rows/Harness; 1.1574 the E2E test helper).
Covers: lex/lex_app/reflex/ui/testing.py (Harness: token, tab, send, events, sent, __aenter__/__aexit__; run; rows;
_grants), lex/lex_app/reflex/ui/uploads.py (_refusal: the page's permission and rules),
lex/test_project/tests/_e2e_test_case.py (_rebuild_urls).
Run: python -m lex pytest lex/test_project/tests/init/test_1ia_ui_testing_a_real_tab.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import decimal
import importlib
import os
import pathlib
import sys
import tempfile
import time
from unittest import mock

import pytest
from django.contrib.auth.models import Group
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import handlers, testing
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SPACE = ui.workspace("b11-tab-space")
SEEN: list = []
PDF = b"%PDF-1.7\n" + b"x" * 3000


@ui.rule
def filing_open_b11(user, params):
    return True if FILING["open"] else "Statements are closed for today."


FILING = {"open": True}


class TabB11(ui.State):
    """Handlers that show what reaches them and what the tab holds."""

    seen: str = ""
    done: str = ""
    got: str = ""
    total: str = ""
    _report: str = ui.private(idle_minutes=5)

    @ui.action
    def choose(self, plan: str):
        self.workspace(SPACE)["plan"] = plan
        self._report = f"report of {plan}"

    @ui.action
    def look(self):
        self.seen = f"{self.workspace(SPACE).get('plan', 'nothing')}|{self._report or 'no report'}"

    @ui.action
    def who(self):
        SEEN.append({"user": self.user.username, "tab": self.tab_id,
                     "router_token": str(self.router.session.client_token),
                     "path": str(self.router.page.path), "raw_path": str(self.router.page.raw_path)})

    @ui.action
    def first(self):
        return TabB11.second_slow

    @ui.action
    def second_slow(self):
        time.sleep(0.3)
        return TabB11.third

    @ui.action
    def third(self):
        self.done = "third ran"

    @ui.action
    def dated(self, when):
        self.got = f"{type(when).__name__}:{when}"

    @ui.action
    def dated_typed(self, when: datetime.date):
        self.got = f"{type(when).__name__}:{when}"

    @ui.action
    def kind_of(self, value):
        self.got = f"{type(value).__name__}:{value}"

    @ui.action
    def summed(self, amount):
        self.total = str(amount + decimal.Decimal("0.10"))

    @ui.action
    def look_plan(self):
        self.seen = str(self.workspace(SPACE).get("plan", "nothing"))

    @ui.action
    def keyed(self, picks):
        self.got = ",".join(sorted(type(key).__name__ for key in picks))

    @ui.action
    def go(self):
        return ui.goto("/b11/elsewhere")

    @ui.action
    def refuse(self):
        raise ui.Refuse("Not in this tab.")

    @ui.action
    def file(self, values):
        SEEN.append(("file", self.user.username, values["statement"].name))

    @ui.rows
    def items(self):
        return [{"id": 1, "name": "One", "kind": "a"}, {"id": 2, "name": "Two", "kind": "b"}]

    @ui.rows
    def other_items(self):
        return []


def _run_in_harness(steps, **harness):
    async def scenario():
        async with testing.Harness(**harness) as h:
            await h.open_tab("/")
            return await steps(h)

    return asyncio.run(scenario())


def _files_under(folder: str) -> list[str]:
    return sorted(str(path.relative_to(folder)) for path in pathlib.Path(folder).rglob("*") if path.is_file())


class TestCluster01ia_TestingARealTab(SimpleTestCase):
    """Cluster 1ia: ui.testing behaves as a browser tab does."""

    def setUp(self):
        SEEN.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {
            "LEX_UI_WORKSPACE_DIR": str(pathlib.Path(self.dir.name) / "ws"),
            "REFLEX_UPLOADED_FILES_DIR": str(pathlib.Path(self.dir.name) / "reflex-uploads")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)

    # -- 1.1564 ---------------------------------------------------------------------------------------------------
    def test_01_1564_each_run_is_a_fresh_tab_and_a_closed_harness_leaves_nothing(self):
        """
        Scenario 1.1564 (S9-2): what one test leaves for its tab is not the next one's
        Given: a run that writes a plan into the tab's workspace area and a private report
        When: a second run reads them; then a Harness named "tab-b11" writes them and closes, and a new Harness
              with the same name reads them
        Then: the second run sees nothing; the two runs had different tabs; the second Harness sees nothing either
        """
        testing.run(TabB11, "choose", plan="left by another test")
        fresh = testing.run(TabB11, "look")
        self.assertEqual(fresh.fields["seen"], "nothing|no report")
        testing.run(TabB11, "who")
        testing.run(TabB11, "who")
        self.assertNotEqual(SEEN[0]["tab"], SEEN[1]["tab"], "each run is its own tab")

        async def write(h):
            await (await h.send(TabB11, "choose", plan="named tab"))
            await (await h.send(TabB11, "look"))
            return (await h.fields(TabB11))["seen"]

        async def read(h):
            await (await h.send(TabB11, "look"))
            return (await h.fields(TabB11))["seen"]

        self.assertEqual(_run_in_harness(write, token="tab-b11"), "named tab|report of named tab")
        self.assertEqual(_run_in_harness(read, token="tab-b11"), "nothing|no report",
                         "a Harness is a new browser and a new server: the tab's last test left nothing")

    # -- 1.1565 ---------------------------------------------------------------------------------------------------
    def test_02_1565_run_waits_for_every_handler_handed_on(self):
        """
        Scenario 1.1565 (S9-3): run() returns when the chain of hand-ons has ended
        Given: first hands on to second_slow (0.3 s), which hands on to third
        When: run(first)
        Then: the result shows third ran
        """
        self.assertEqual(testing.run(TabB11, "first").fields["done"], "third ran")

    # -- 1.1566 ---------------------------------------------------------------------------------------------------
    def test_03_1566_arguments_arrive_as_a_browser_sends_them(self):
        """
        Scenario 1.1566 (S9-4): a handler's arguments cross JSON
        Given: handlers that report the type of what they receive
        When: run with a date, a Decimal, a dict with int keys; and with a value no browser can send
        Then: the date arrives as its ISO text, the Decimal as a number (so adding a Decimal to it fails, as in the
              app), the keys as text; the unsendable value raises TypeError naming the argument
        """
        dated = testing.run(TabB11, "dated", when=datetime.date(2026, 11, 30))
        self.assertEqual(dated.fields["got"], "str:2026-11-30")
        typed = testing.run(TabB11, "dated_typed", when=datetime.date(2026, 11, 30))
        self.assertEqual(typed.fields["got"], "date:2026-11-30", "a typed parameter is converted back, as in the app")
        self.assertEqual(testing.run(TabB11, "kind_of", value=decimal.Decimal("1.00")).fields["got"], "float:1.0")
        summed = testing.run(TabB11, "summed", amount=decimal.Decimal("1.00"))
        self.assertTrue(summed.error, "float + Decimal fails here as it fails in the app")
        self.assertEqual(testing.run(TabB11, "keyed", picks={7: True, 8: False}).fields["got"], "str,str")
        with self.assertRaises(TypeError) as caught:
            testing.run(TabB11, "dated", when=object())
        self.assertIn("when", str(caught.exception))
        self.assertIn("browser", str(caught.exception))

    # -- 1.1567 ---------------------------------------------------------------------------------------------------
    def test_04_1567_the_router_knows_the_tab_and_the_page_as_the_app_does(self):
        """
        Scenario 1.1567 (S9-5): the router's client token is the tab id; the page is its route
        Given: a page registered at /b11/orders/[key]
        When: a Harness opens /b11/orders/7?view=all and sends `who`
        Then: router.session.client_token == self.tab_id == h.token; router.page.path is the route, raw_path the
              address
        """
        handlers.register_page("/b11/orders/[key]", [], [], "")
        self.addCleanup(handlers._PAGES.pop, "/b11/orders/[key]", None)

        async def steps(h):
            await h.navigate("/b11/orders/7?view=all")
            await (await h.send(TabB11, "who"))
            return h.token

        token = _run_in_harness(steps)
        self.assertEqual((SEEN[0]["tab"], SEEN[0]["router_token"]), (token, token))
        self.assertEqual(SEEN[0]["path"], "/b11/orders/[key]")
        self.assertEqual(SEEN[0]["raw_path"], "/b11/orders/7?view=all")

    # -- 1.1568 ---------------------------------------------------------------------------------------------------
    def test_05_1568_one_harness_at_a_time_and_its_tabs_each_their_own(self):
        """
        Scenario 1.1568 (S9-6): a second Harness is refused; h.tab() is another tab, of anyone
        Given: anna's Harness is open
        When: a second Harness is opened; then h.tab(user="bob") is opened and anna, bob, anna send `who`, and bob's
              tab sends `refuse` and `dated`
        Then: the second Harness raises, saying to use h.tab(); anna's events ran as anna in her tab, bob's as bob in
              his; bob's refusal is in his tab's outcomes only; bob's change reaches his tab's updates, not anna's
        """
        async def scenario():
            async with testing.Harness(user="anna") as anna:
                await anna.open_tab()
                with self.assertRaises(RuntimeError) as caught:
                    async with testing.Harness(user="bob"):
                        pass
                bob = anna.tab(user="bob")
                await bob.open_tab()
                await (await anna.send(TabB11, "who"))
                await (await bob.send(TabB11, "who"))
                await (await anna.send(TabB11, "who"))
                await (await bob.send(TabB11, "refuse"))
                await (await bob.send(TabB11, "dated", when="bob's"))
                return (str(caught.exception), anna.token, bob.token, [o.kind for o in anna.outcomes],
                        [o.message for o in bob.outcomes if o.kind == "refused"], anna.updates, bob.updates)

        refused, anna_tab, bob_tab, anna_kinds, bob_refused, anna_updates, bob_updates = asyncio.run(scenario())
        self.assertIn("h.tab(", refused)
        self.assertNotEqual(anna_tab, bob_tab)
        self.assertEqual([(one["user"], one["tab"]) for one in SEEN],
                         [("anna", anna_tab), ("bob", bob_tab), ("anna", anna_tab)])
        self.assertNotIn("refused", anna_kinds)
        self.assertEqual(bob_refused, ["Not in this tab."])
        self.assertIn("str:bob's", [update.get("got") for update in bob_updates], "bob's change reaches bob's tab")
        self.assertNotIn("str:bob's", [update.get("got") for update in anna_updates], "and only bob's")

    # -- 1.1569 ---------------------------------------------------------------------------------------------------
    def test_06_1569_what_the_browser_is_told_to_do_is_public(self):
        """
        Scenario 1.1569 (B10 read the private sink): h.events, h.sent and result.events
        Given: a handler that returns ui.goto("/b11/elsewhere")
        When: it runs through run() and through a Harness
        Then: result.events and h.events hold the browser's navigation to /b11/elsewhere; h.sent lists each update
              with its fields, its states and its events
        """
        ran = testing.run(TabB11, "go")
        self.assertIn("/b11/elsewhere", " ".join(str(event) for event in ran.events))

        async def steps(h):
            await (await h.send(TabB11, "kind_of", value="P"))
            await (await h.send(TabB11, "go"))
            return list(h.events), list(h.sent)

        events, sent = _run_in_harness(steps)
        self.assertIn("/b11/elsewhere", " ".join(str(event) for event in events))
        self.assertTrue(all(event.name.startswith("_") for event in events), "only what the browser runs itself")
        self.assertTrue(any(one.events for one in sent) and any(one.fields for one in sent))
        changed = sorted(name for one in sent for name in one.states)
        self.assertTrue(any(name.endswith("tab_b11") for name in changed),
                        f"each update keeps the states it changes: {changed}")

    # -- 1.1570 ---------------------------------------------------------------------------------------------------
    def test_07_1570_a_grant_without_its_scope_is_refused(self):
        """
        Scenario 1.1570 (S9-12): grants=["auth.Group"] grants nothing in the app
        When: run with a grant string that has no ":scope"
        Then: ValueError saying to write "app_label.Model:scope"
        """
        with self.assertRaises(ValueError) as caught:
            testing.run(TabB11, "look", grants=["auth.Group"])
        self.assertIn(":scope", str(caught.exception))

    # -- 1.1571 ---------------------------------------------------------------------------------------------------
    def test_08_1571_a_file_drop_by_a_person_the_page_refuses_stages_nothing(self):
        """
        Scenario 1.1571 (S9-8): the page's permission and rules are asked again when a file is dropped
        Given: a file field on /b11/permitted (requires auth.Group:read) and on /b11/ruled (a rule: filing is open);
               anna opened each page while she was let in
        When: her grant is taken away (signed in again without it) and she drops a file on /b11/permitted; filing
              closes and she drops one on /b11/ruled; and, as controls, the same drops while she is let in
        Then: the refused drops are told at the field -- lex-app's sentence, and the rule's -- the field lists
              nothing and nothing is on disk; the controls are taken
        """
        field = ui.field("statement", kind="file", accept=[".pdf"], required=True)
        ui.form(title="Permitted", submit=TabB11.file, fields=[field]).build(Build(page="p", route="/b11/permitted"))
        ui.form(title="Ruled", submit=TabB11.file, fields=[field]).build(Build(page="r", route="/b11/ruled"))
        handlers.register_page("/b11/permitted", [], [], "auth.Group:read")
        handlers.register_page("/b11/ruled", [], [], "", rules=(filing_open_b11,))
        self.addCleanup(handlers._PAGES.pop, "/b11/permitted", None)
        self.addCleanup(handlers._PAGES.pop, "/b11/ruled", None)
        self.addCleanup(FILING.update, {"open": True})
        ident = f"{handlers.load_id(TabB11.file)}|statement"
        grant = ["auth.Group:read"]

        def drop(route, *, refuse):
            async def scenario():
                async with testing.Harness(user="anna", grants=grant) as h:
                    FILING["open"] = True
                    await h.navigate(route)
                    await (await h.send(State, "ui_open", page=route))
                    if refuse:
                        h.sign_in("anna")              # signed in again: her grant is gone
                        FILING["open"] = False
                    status = await h.upload(TabB11.file, "statement", {"a.pdf": PDF})
                    state = await h.fields(State)
                    said = next((text for key, text in dict(state["ui_invalid"]).items()
                                 if key.endswith("|statement")), None)      # the field's message
                    return status, dict(state["ui_uploads"]).get(ident, []), said

            return asyncio.run(scenario())

        workspace_dir = str(pathlib.Path(self.dir.name) / "ws")
        permitted = drop("/b11/permitted", refuse=True)
        self.assertEqual((permitted[1], permitted[2]), ([], "You are not permitted to do this."))
        ruled = drop("/b11/ruled", refuse=True)
        self.assertEqual((ruled[1], ruled[2]), ([], "Statements are closed for today."))
        self.assertEqual(_files_under(workspace_dir) if os.path.isdir(workspace_dir) else [], [],
                         "nothing of the refused drops is on disk")
        for route in ("/b11/permitted", "/b11/ruled"):
            with self.subTest(control=route):
                taken = drop(route, refuse=False)
                self.assertEqual(([one["name"] for one in taken[1]], taken[2]), (["a.pdf"], None))

    # -- 1.1572 ---------------------------------------------------------------------------------------------------
    def test_09_1572_rows_refuses_another_tables_handler_and_an_unknown_filter(self):
        """
        Scenario 1.1572 (S9-11): what ui.testing.rows(table=) promises to refuse
        When: rows(TabB11.items, table=<a table over other_items>); rows(TabB11.items, table=<over items, filter
              kind>, filters={"colour": "red"})
        Then: the first raises "the table must read that handler"; the second raises naming colour and the
              filters it takes (kind); filters={"kind": "a"} gives row One
        """
        other = ui.table(TabB11.other_items, columns=["name"])
        with self.assertRaises(ValueError) as caught:
            testing.rows(TabB11.items, table=other)
        self.assertIn("must read that handler", str(caught.exception))
        table = ui.table(TabB11.items, columns=["name", "kind"], filters=["kind"])
        with self.assertRaises(ValueError) as unknown:
            testing.rows(TabB11.items, table=table, filters={"colour": "red"})
        self.assertIn("colour", str(unknown.exception))
        self.assertIn("kind", str(unknown.exception))
        self.assertEqual([row["name"] for row in testing.rows(TabB11.items, table=table, filters={"kind": "a"})],
                         ["One"])

    # -- 1.1573 ---------------------------------------------------------------------------------------------------
    def test_10_1573_a_harness_left_open_by_a_failed_enter_refuses_nothing_later(self):
        """
        Scenario 1.1573: a Harness that could not open, or a test that failed inside one, holds nothing
        Given: a Harness whose steps raise
        When: the test's error propagates; then another Harness opens
        Then: the second opens and runs
        """
        async def failing():
            async with testing.Harness():
                raise KeyError("the test failed here")

        with self.assertRaises(KeyError):
            asyncio.run(failing())
        self.assertEqual(testing.run(TabB11, "look").fields["seen"], "nothing|no report")

    # -- 1.1574 ---------------------------------------------------------------------------------------------------
    def test_11_1574_rebuilt_urls_leave_the_urlconf_importable(self):
        """
        Scenario 1.1574 (S9-1): the suite's E2E helper and a URLconf nobody imported yet
        Given: lex-app's URLconf not imported (as when an E2E test runs first in a process), and Django's own
               register_converter (a run without lex's pytest plugin, which makes it idempotent for the run)
        When: an E2E test case rebuilds the URLs, then the URLconf is imported
        Then: the import succeeds ("Converter 'model' is already registered" would end every later request)
        """
        from django.conf import settings
        from django.urls import clear_url_caches

        from lex.test_project.tests._e2e_test_case import E2ETestCase

        name = settings.ROOT_URLCONF
        before = sys.modules.pop(name, None)

        def restore():
            if before is not None:
                sys.modules[name] = before
            clear_url_caches()

        self.addCleanup(restore)
        # A run without lex's pytest plugin (which makes every registration idempotent for the whole run): Django's
        # own register_converter, which refuses a second registration.
        from django.urls import converters

        from lex.tools.pytest_plugin import CONVERTER_LOOKUP

        with mock.patch(CONVERTER_LOOKUP, converters.register_converter):
            E2ETestCase._rebuild_urls(object.__new__(E2ETestCase))
            importlib.import_module(name)

    # -- 1.1576 ---------------------------------------------------------------------------------------------------
    def test_13_1576_another_person_signs_in_on_the_same_tab(self):
        """
        Scenario 1.1576: h.sign_in() -- a tab changing hands
        Given: anna's tab, where she chose a plan
        When: bob signs in on the same tab and sends `who`, `look_plan` and `look` (which reads anna's report)
        Then: bob's events run as bob in the same tab id; anna's plan is not in bob's area; her private report is
              gone for him ("This is no longer available")
        """
        async def steps(h):
            await (await h.send(TabB11, "choose", plan="anna's"))
            h.sign_in("bob")
            await (await h.send(TabB11, "who"))
            await (await h.send(TabB11, "look_plan"))
            plan = (await h.fields(TabB11))["seen"]
            await (await h.send(TabB11, "look"))
            return h.token, plan, [o.message for o in h.outcomes if o.kind == "refused"]

        token, plan, refused = _run_in_harness(steps, user="anna")
        self.assertEqual((SEEN[0]["user"], SEEN[0]["tab"]), ("bob", token))
        self.assertEqual(plan, "nothing")
        self.assertTrue(refused and refused[0].startswith("This is no longer available"), refused)

    # -- 1.1575 ---------------------------------------------------------------------------------------------------
    def test_12_1575_a_state_first_defined_during_one_test_does_not_break_the_next(self):
        """
        Scenario 1.1575 (R35, "Invalid path"): a state class first imported while a harness is open
        Given: a state whose computed value follows the address, defined while one Harness is open (as a module
               imported lazily by a handler is)
        When: the next Harness opens a tab, moves it to another page and runs a handler
        Then: the events run (no "Invalid path"): the state is in the next tab's tree and follows the address
        """
        import reflex as rx

        async def first():
            async with testing.Harness() as h:
                await h.open_tab("/")

                class FollowsB11(rx.State):
                    @rx.var
                    def where(self) -> str:
                        return str(self.router.page.raw_path)

                return FollowsB11

        follows = asyncio.run(first())

        async def second(h):
            await h.navigate("/b11/somewhere?x=1")
            await (await h.send(TabB11, "who"))
            return (await h._state(follows)).where

        self.assertEqual(_run_in_harness(second), "/b11/somewhere?x=1")
        self.assertEqual(SEEN[0]["raw_path"], "/b11/somewhere?x=1")
