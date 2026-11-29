"""lex.ui pages drop what they showed when the user leaves them.

Intent: once a person moves on to another page, the data the page showed must not stay in the stored state (Redis)
for its idle lifetime, and no project should hand-copy a leave block per page to clear it. A leave is decided on the
server, at the next page open in the tab, so React's development double mount cannot fake one. What a page shares
with the next page stays; what the author says to keep stays; a running job keeps its state until it ends. A
regression keeps personal data stored after a leave, resets a state the next page shows, loses a kept value, wipes a
running job's state under it, or treats a reload as a leave.
Cluster 1fm -- scenarios 1.1186-1.1193. Type: U.
Covers: lex/lex_app/reflex/ui/leave.py, lex/lex_app/reflex/ui/state.py (ui_open, ui_left, keep=),
lex/lex_app/reflex/ui/pages/declare.py (ui.page keep=, on_leave=), lex/lex_app/reflex/shell.py (lex_page),
lex/lex_app/reflex/ui/handlers.py (job wind-up).
Run: python -m lex pytest lex/test_project/tests/init/test_1fm_ui_leave.py -v
"""

from __future__ import annotations

import asyncio
import threading
import time

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import shell
from lex.lex_app.reflex.ui import private, testing, workspace
from lex.lex_app.reflex.ui.pages import declare

pytestmark = pytest.mark.init

LEFT: list = []
GATE = threading.Event()
TOOL = ui.workspace("tool-1fm")


class FundsView(ui.State):
    """The funds page's own state: filled by its load."""

    name: str = ""
    picked: list[str] = []
    filter_text: str = "all"
    _note: str = ""
    _report: dict = ui.private()
    _remembered: dict = ui.private(keep=True)

    @ui.load(keep=("filter_text",))
    def open(self):
        self.name = "North Fund"
        self.picked = ["a", "b"]
        self._note = "seen"
        self._report = {"total": 3}

    @ui.action
    def tidy(self):
        LEFT.append(self.name)

    @ui.action
    def remember(self):
        self._remembered = {"draft": "kept"}

    @ui.action
    def use_area(self):
        self.workspace(TOOL)["plan"] = [1, 2, 3]


class Shared(ui.State):
    """Shown on the funds page and on the regions page."""

    region: str = ""

    @ui.load
    def open(self):
        self.region = "North"


class RawCounter(rx.State):
    """A raw Reflex state, used by a custom block only."""

    count: int = 0

    @rx.event
    def bump(self):
        self.count += 1


class Lines(ui.State):
    """The state of a table's rows handler."""

    region_filter: str = ""

    @ui.rows
    def lines(self):
        return [{"id": 1, "name": "one"}]


class KeptSums(ui.State, keep=True):
    """A state declared keep=True."""

    total: int = 0


class DraftView(ui.State):
    """The state of a page declared keep=True."""

    draft: str = ""


class Sender(ui.State):
    """A job that waits for the test's gate before it finishes."""

    sent: int = 0

    @ui.job
    def send(self):
        self.sent = 1
        yield ui.progress(0.5, "Half sent")
        GATE.wait(5)
        self.sent = 2


class Calm(ui.State):
    """Another page's state."""

    words: str = ""


class RawOnly(rx.State):
    """The state of a raw lex_page."""

    note: str = ""


def _funds():
    return ui.record(
        title=FundsView.name, load=FundsView.open,
        facts=[ui.fact("Region", Shared.region), ui.fact("Total", KeptSums.total)],
        sections=[ui.section("Lines", ui.table(Lines.lines, columns=["name"])),
                  ui.section("Raw", ui.custom_block(rx.button("Bump", on_click=RawCounter.bump),
                                                    reason="a counter of its own")),
                  ui.section("Picked", ui.each(FundsView.picked, lambda one: ui.text(one)),
                             ui.button("Tidy", FundsView.tidy))],
    )


def _regions():
    return ui.record(title="Regions", sections=[ui.section("Region", ui.fact("Region", Shared.region))])


def _draft():
    return ui.record(title="Draft", sections=[ui.section("Draft", ui.text(DraftView.draft))])


def _send():
    return ui.record(title="Send", sections=[ui.section("Send", ui.fact("Sent", Sender.sent, kind="number"),
                                                        ui.button("Send", Sender.send))])


def _calm():
    return ui.record(title="Calm", sections=[ui.section("Calm", ui.text(Calm.words))])


ROUTES = {"/t1fm/funds": dict(fn=_funds, on_leave=FundsView.tidy), "/t1fm/regions": dict(fn=_regions),
          "/t1fm/draft": dict(fn=_draft, keep=True), "/t1fm/send": dict(fn=_send), "/t1fm/calm": dict(fn=_calm)}
RAW = "/t1fm/raw"


def _raw_page():
    return rx.box(rx.text(RawOnly.note), rx.text(FundsView.name))


async def _open(h, url, *, sid="s1"):
    """The browser opens ``url`` over the socket ``sid``: the page's opener, and what it started."""
    data = {**testing._router_data(url), "sid": sid}
    if not h._opened:
        await h.open_tab(url)
    await (await h.send(rx.State, "set_is_hydrated", _router_data=data, value=True))
    await (await h.send(ui.State, "ui_open", _router_data=data, page=url.split("?")[0])).wait_all()


async def _until(check, what):
    deadline = time.monotonic() + 5
    while not await check():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} never happened")
        await asyncio.sleep(0.01)


def _finalize_only(routes):
    """Register these pages as lex-app does at start-up, leaving aside pages other tests declared and left."""
    others = {route: one for route, one in declare._DECLARED.items() if route not in routes and not one.done}
    for route in others:
        declare._DECLARED.pop(route)
    try:
        declare.finalize()
    finally:
        declare._DECLARED.update(others)


class TestCluster01fm_Leave(SimpleTestCase):
    """Cluster 1fm: a leave drops what the page showed."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for route, given in ROUTES.items():
            options = {k: v for k, v in given.items() if k != "fn"}
            fn = given["fn"]
            fn.__name__ = route.rsplit("/", 1)[1]
            declare.page(route, **options)(fn)
        _finalize_only(ROUTES)
        shell.lex_page(RAW, title="Raw")(_raw_page)
        from reflex_base.registry import RegistrationContext

        for page_fn, kwargs in RegistrationContext.ensure_context().decorated_pages:
            if kwargs.get("route") == RAW:
                page_fn()                   # what Reflex does when it compiles the page

    @classmethod
    def tearDownClass(cls):
        for route in ROUTES:
            declare._DECLARED.pop(route, None)
        super().tearDownClass()

    def setUp(self):
        LEFT.clear()
        GATE.clear()
        private.clear()
        workspace.clear()

    def test_01_1186_a_leave_resets_what_the_left_page_showed(self):
        """
        Scenario 1.1186: what a page showed goes back to its defaults when the tab opens another page
        Given: the funds page opened; its load filled FundsView (a field, a list, a backend field, a private
               value); the custom block's raw counter was pressed; the table's rows state, the section's state
               were changed; the filter text was changed (kept by the load's keep=)
        When: the tab opens the calm page
        Then: FundsView's fields, the raw counter, the rows handler's state are back to their defaults; the
              private value is empty; the filter text kept by the load is kept
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fm/funds")
                await (await h.send(RawCounter, "bump"))
                await h.set_fields(Lines, region_filter="north")
                await h.set_fields(FundsView, filter_text="south")
                before = await h.fields(FundsView)
                counted = (await h._state(RawCounter)).count
                await _open(h, "/t1fm/calm")
                after = await h.fields(FundsView)
                return before, counted, after, (await h._state(RawCounter)).count, await h.fields(Lines)

        before, counted, after, count, lines = asyncio.run(scenario())
        self.assertEqual((before["name"], before["picked"], before["_note"], before["_report"]),
                         ("North Fund", ["a", "b"], "seen", {"total": 3}), "the load filled the page")
        self.assertEqual(counted, 1)
        self.assertEqual((after["name"], after["picked"], after["_note"]), ("", [], ""), "back to the defaults")
        self.assertIn(after["_report"], ({}, testing.GONE), "the private value is not kept")
        self.assertEqual(after["filter_text"], "south", "a field the load keeps is kept on a leave too")
        self.assertEqual(count, 0, "the custom block's raw state is the page's too")
        self.assertEqual(lines["region_filter"], "", "the table's rows handler's state is the page's too")

    def test_02_1187_a_state_the_next_page_shows_stays(self):
        """
        Scenario 1.1187: a state the next page also uses is not reset
        Given: the funds page opened; Shared.region is "North"; the regions page shows Shared.region and has no load
        When: the tab opens the regions page
        Then: Shared.region is still "North"; FundsView, used only by the funds page, is reset
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fm/funds")
                await h.set_fields(Shared, region="North")
                await _open(h, "/t1fm/regions")
                return (await h.fields(Shared))["region"], (await h.fields(FundsView))["name"]

        region, name = asyncio.run(scenario())
        self.assertEqual(region, "North", "shared with the next page: kept")
        self.assertEqual(name, "", "the left page's own state is reset")

    def test_03_1188_keep_opts_out(self):
        """
        Scenario 1.1188: keep=True on the page, on a state class, on a private field keeps it
        Given: the draft page is declared @ui.page(keep=True) and its DraftView holds "my draft"; KeptSums is
               declared class KeptSums(ui.State, keep=True) and shown on the funds page; FundsView._remembered is
               ui.private(keep=True) and holds a value; keep= that is not True or False is refused
        When: the tab leaves the draft page, then the funds page
        Then: DraftView keeps "my draft"; KeptSums keeps its total; the kept private value is still there
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fm/draft")
                await h.set_fields(DraftView, draft="my draft")
                await _open(h, "/t1fm/funds")
                await h.set_fields(KeptSums, total=5)
                await (await h.send(FundsView, "remember"))
                await _open(h, "/t1fm/calm")
                return ((await h.fields(DraftView))["draft"], (await h.fields(KeptSums))["total"],
                        (await h.fields(FundsView))["_remembered"])

        draft, total, remembered = asyncio.run(scenario())
        self.assertEqual(draft, "my draft", "a page declared keep=True drops nothing")
        self.assertEqual(total, 5, "a state declared keep=True is kept")
        self.assertEqual(remembered, {"draft": "kept"}, "a private field declared keep=True is kept")
        with self.assertRaises(TypeError) as wrong:
            type("Wrong", (ui.State,), {"__module__": __name__}, keep="yes")
        self.assertIn("keep=", str(wrong.exception))
        with self.assertRaises(TypeError) as wrong_page:
            declare.page("/t1fm/wrong-keep", keep="yes")
        self.assertIn("keep=", str(wrong_page.exception))

    def test_04_1189_a_running_job_delays_the_reset(self):
        """
        Scenario 1.1189: a state with a running job is reset when the job ends, if the tab is still elsewhere
        Given: the send page opened and Sender.send running (it has written sent=1)
        When: the tab opens the calm page; then the job ends; and, in a second tab, the tab comes back to the
              send page before the job ends
        Then: while the job runs Sender keeps sent=1; once it ended Sender is reset (sent=0); in the second
              tab, which came back, the job's end leaves sent=2
        """
        async def scenario(come_back):
            GATE.clear()
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fm/send")
                job = await h.send(Sender, "send")
                await _until(lambda: _sent_is(h, 1), "the job's first write")
                await _open(h, "/t1fm/calm")
                during = (await h.fields(Sender))["sent"]
                if come_back:
                    await _open(h, "/t1fm/send")
                GATE.set()
                await job.wait_all()
                await _until(lambda: _not_running(h), "the job's end")
                return during, (await h.fields(Sender))["sent"]

        during, ended = asyncio.run(scenario(False))
        self.assertEqual(during, 1, "the job's state is not reset under it")
        self.assertEqual(ended, 0, "reset at the job's end: the tab is still elsewhere")
        during, ended = asyncio.run(scenario(True))
        self.assertEqual(ended, 2, "the tab came back: nothing is reset")

    def test_05_1190_on_leave_runs_once_before_the_reset(self):
        """
        Scenario 1.1190: on_leave= runs once on the leave, as an action of its state, before the reset
        Given: the funds page declared with on_leave=FundsView.tidy, which records the name it sees
        When: the tab opens the calm page, then the regions page
        Then: tidy ran once and saw "North Fund" (before the reset); leaving calm runs nothing; on_leave that is
              not a @ui.action without arguments is refused when the page is declared
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fm/funds")
                await _open(h, "/t1fm/calm")
                await _open(h, "/t1fm/regions")

        asyncio.run(scenario())
        self.assertEqual(LEFT, ["North Fund"], "once, and before the reset")
        for wrong in (FundsView.open, Sender.send, lambda: None, "tidy"):
            with self.subTest(wrong=wrong), self.assertRaises(TypeError) as refused:
                declare.page("/t1fm/wrong-leave", on_leave=wrong)
            self.assertIn("on_leave=", str(refused.exception))

    def test_06_1191_a_reload_a_reconnect_or_the_same_page_is_no_leave(self):
        """
        Scenario 1.1191: the same page again is no leave
        Given: the funds page opened over socket s1; the raw counter was pressed
        When: the page is opened again over socket s2 (a reload, a reconnect); then the same route again (a link
              to the same page)
        Then: the raw counter keeps its count each time, and on_leave never ran
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fm/funds", sid="s1")
                await (await h.send(RawCounter, "bump"))
                await _open(h, "/t1fm/funds", sid="s2")
                reloaded = (await h._state(RawCounter)).count
                await _open(h, "/t1fm/funds?tab=2", sid="s2")
                return reloaded, (await h._state(RawCounter)).count

        reloaded, again = asyncio.run(scenario())
        self.assertEqual((reloaded, again), (1, 1), "no leave: nothing is reset")
        self.assertEqual(LEFT, [], "no leave: on_leave does not run")

    def test_07_1192_coming_back_reloads(self):
        """
        Scenario 1.1192: a page left and opened again shows its data again
        Given: the funds page opened, then the calm page (FundsView was reset)
        When: the tab opens the funds page again
        Then: its load ran again: FundsView.name is "North Fund"
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fm/funds")
                await _open(h, "/t1fm/calm")
                left = (await h.fields(FundsView))["name"]
                await _open(h, "/t1fm/funds")
                return left, (await h.fields(FundsView))["name"]

        self.assertEqual(asyncio.run(scenario()), ("", "North Fund"))

    def test_08_1193_raw_pages_and_workspace_areas(self):
        """
        Scenario 1.1193: a raw lex_page is a page open; a workspace area is not the page's state
        Given: the funds page opened; its action put a plan into the tool's workspace area; the raw page (a
               lex_page) shows FundsView.name and RawOnly.note
        When: the tab opens the raw page, then the calm page
        Then: opening the raw page is a leave of the funds page (its raw counter is reset) but FundsView, which the
              raw page shows, stays; leaving the raw page resets nothing (RawOnly keeps its note); the workspace
              area still holds the plan
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fm/funds")
                await (await h.send(FundsView, "use_area"))
                await (await h.send(RawCounter, "bump"))
                await _open(h, RAW)
                on_raw = ((await h.fields(FundsView))["name"], (await h._state(RawCounter)).count)
                await h.set_fields(RawOnly, note="written on the raw page")
                await _open(h, "/t1fm/calm")
                area = workspace.find(TOOL.name, tab=h.token, owner="anna")
                return on_raw, (await h._state(RawOnly)).note, area.get("plan") if area else None

        on_raw, note, plan = asyncio.run(scenario())
        self.assertEqual(on_raw, ("North Fund", 0), "a leave; the state the raw page shows stays")
        self.assertEqual(note, "written on the raw page", "a raw page drops nothing")
        self.assertEqual(plan, [1, 2, 3], "a workspace area has its own rules")


async def _sent_is(h, value):
    return (await h.fields(Sender))["sent"] == value


async def _not_running(h):
    return not (await h.fields(Sender))["ui_running"].get("Sender.send")
