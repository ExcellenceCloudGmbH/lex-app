"""ui.section(live=), ui.table(live=) and ui.follow: a part that reads again while it is watched, with a switch to
pause it, and a page that shows the person's run of a job going in another tab.

Intent: a status board, a queue's counters, an inbox -- written by hand that is a timer component, a pause flag, a
"last good data" copy so a failed refresh does not blank the part, and a poll of another tab's job. Declared, the
part's load (or the table's rows) runs again every N seconds while the tab is visible and the part is on screen,
without its skeleton and without resetting what the page holds; a failed refresh keeps the last data and says what
failed, with Try again; "Pause updates" stops it until the next visit. A load may return ui.follow(State.job): the
page then shows the person's run of that job going in another tab -- running, its progress, Stop -- until it ends,
and then reads again. A regression blanks the part on each refresh, loses its data on a failure, refreshes while
paused, follows another person's run, or keeps a run marked running after it ended.
Cluster 1gu -- scenarios 1.1327-1.1332. Type: U.
Covers: lex/lex_app/reflex/ui/pages/kinds.py (section live=, states), lex/lex_app/reflex/ui/pages/live.py (Ticker,
bar, follow_ticker), lex/lex_app/reflex/shell.py (the frame's follow ticker), lex/lex_app/reflex/ui/state.py (ui_refresh, ui_pause, ui_follow_tick, ui_cancel),
lex/lex_app/reflex/ui/handlers.py (load: a refresh, ui.follow), lex/lex_app/reflex/ui/follow.py,
lex/lex_app/reflex/ui/pages/rows_table.py (LiveRows), lex/lex_app/reflex/ui/pages/tables.py (table live=),
lex/lex_app/reflex/ui/results.py (follow).
Run: python -m lex pytest lex/test_project/tests/init/test_1gu_ui_live_and_follow.py -v
"""

from __future__ import annotations

import asyncio
import re
import threading
import time

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import follow, handlers, testing
from lex.lex_app.reflex.ui.pages import declare, rows_table
from lex.lex_app.reflex.ui.pages.parts import Build

pytestmark = pytest.mark.init

SOURCE = {"value": "first", "fail": False}
LOADS: list = []
ITEMS = {"rows": [{"id": 1, "name": "one"}], "fail": False}
GATE = threading.Event()
OPENED: list = []
FINISHED: list = []


class Live(ui.State):
    """A feed read by a live section; `other` is something else the page holds."""

    value: str = ""
    other: str = "as it was"

    @ui.load
    def read(self):
        LOADS.append(1)
        if SOURCE["fail"]:
            raise RuntimeError("the feed is away")
        self.value = SOURCE["value"]


class NotLive(ui.State):
    """A section load that is not live."""

    value: str = ""

    @ui.load
    def read(self):
        self.value = "x"


class LiveRowsState(ui.State):
    """Rows a live table reads again."""

    @ui.rows
    def items(self):
        if ITEMS["fail"]:
            raise RuntimeError("the list is away")
        return [dict(row) for row in ITEMS["rows"]]


class Watched(ui.State):
    """A job run in one tab and followed from another."""

    @ui.job
    def export(self):
        yield ui.progress(0.5, "Half way")
        GATE.wait(5)
        yield ui.progress(0.9, "Nearly")
        FINISHED.append(1)

    @ui.load
    def opened(self):
        OPENED.append(1)
        return ui.follow(Watched.export)

    @ui.action
    def wrong(self):
        return ui.follow(Watched.export)


def _live_page():
    return ui.record(title="Live", sections=[ui.section("Feed", ui.text(Live.value), load=Live.read, live=5),
                                             ui.section("Still", ui.text(NotLive.value), load=NotLive.read)])


ROUTE = "/t1gu/live"
KEY = handlers.load_id(Live.read)


def _finalize_only(routes):
    others = {route: one for route, one in declare._DECLARED.items() if route not in routes and not one.done}
    for route in others:
        declare._DECLARED.pop(route)
    try:
        declare.finalize()
    finally:
        declare._DECLARED.update(others)


async def _open(h, url):
    data = {**testing._router_data(url), "sid": "s1"}
    if not h._opened:
        await h.open_tab(url)
    await (await h.send(rx.State, "set_is_hydrated", _router_data=data, value=True))
    return await h.send(ui.State, "ui_open", _router_data=data, page=url)


async def _send_as(h, token, state_cls, handler, **arguments):
    """An event from another tab of the same browser session (its own token)."""
    from reflex_base.event import Event

    name = f"{state_cls.get_full_name()}.{handler}"
    future = await h._processor.enqueue(token, Event(name=name, router_data={}, payload=arguments))
    return testing._Watched(future, h._processor, name)


async def _until(check, what, seconds=5):
    deadline = time.monotonic() + seconds
    while not await check():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} never happened")
        await asyncio.sleep(0.01)


def _session(steps, user="anna"):
    async def scenario():
        async with testing.Harness(user=user) as h:
            return await steps(h)

    return asyncio.run(scenario())


class TestCluster01gu_LiveAndFollow(SimpleTestCase):
    """Cluster 1gu: live parts and ui.follow."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        _live_page.__name__ = "live"
        declare.page(ROUTE)(_live_page)
        _finalize_only({ROUTE})

    def setUp(self):
        SOURCE.update(value="first", fail=False)
        ITEMS.update(rows=[{"id": 1, "name": "one"}], fail=False)
        LOADS.clear()
        OPENED.clear()
        FINISHED.clear()
        GATE.clear()
        self.addCleanup(GATE.set)

    def test_01_1327_a_live_section_as_built(self):
        """
        Scenario 1.1327: ui.section(live=5) draws a ticker, a "Pause updates" switch and the failure line
        Given: the live page as built, and the same section on a dashboard
        When: they are built; live= is given wrongly
        Then: the output ticks every 5000 ms with setInterval, only while the tab is visible and the part is on screen
              (visibilityState, getBoundingClientRect), sends ui_refresh with the load's id, and has the switch
              sending ui_pause; the section that is not live has none of it; refused: live= without load=, live=1,
              live="5", live=True
        """
        page = str(_live_page().build(Build(page="live", route=ROUTE)))
        hooks = "\n".join(_live_page().build(Build(page="live", route=ROUTE))._get_all_hooks())
        for needle in ("setInterval", "visibilityState", "getBoundingClientRect", "5000", "ui_refresh", KEY):
            self.assertIn(needle, hooks + page, needle)
        for needle in ("Pause updates", "ui_pause"):
            self.assertIn(needle, page, needle)
        names = {name.removesuffix("-label") for name in re.findall(r"lex-live-[a-z0-9-]+", page)}
        self.assertEqual(len(names), 1, f"only the live section has the switch: {names}")
        self.assertNotIn(f'"{handlers.load_id(NotLive.read)}" }}', hooks, "the other section does not tick")
        mounted = ui.section("Feed", ui.text(Live.value), load=Live.read, live=5).build(Build(page="d", mounts=True))
        self.assertIn("setInterval", "\n".join(mounted._get_all_hooks()))
        for wrong in (dict(live=5), dict(load=Live.read, live=1), dict(load=Live.read, live="5"),
                      dict(load=Live.read, live=True)):
            with self.subTest(wrong=wrong), self.assertRaises((TypeError, ValueError)):
                ui.section("Feed", ui.text(Live.value), **wrong)

    def test_02_1328_a_refresh_keeps_the_page_as_it_is(self):
        """
        Scenario 1.1328: ui_refresh runs the live load again without a skeleton and without resetting its state
        Given: the live page opened ("first" read); `other` changed meanwhile by the person
        When: the source says "second" and the browser sends ui_refresh with the load's id
        Then: the section shows "second"; `other` is still the person's; the load stayed loaded throughout (no update
              set it back to not loaded)
        """
        async def steps(h):
            await (await _open(h, ROUTE)).wait_all()
            await h.set_fields(Live, other="changed")
            SOURCE["value"] = "second"
            h.updates.clear()
            await (await h.send(ui.State, "ui_refresh", load=KEY)).wait_all()
            loaded_states = [update["ui_loaded"].get("Live.read") for update in h.updates if "ui_loaded" in update]
            return await h.fields(Live), loaded_states

        fields, loaded_states = _session(steps)
        self.assertEqual((fields["value"], fields["other"]), ("second", "changed"))
        self.assertNotIn(False, loaded_states, "never shown as loading again")
        self.assertEqual(len(LOADS), 2)

    def test_03_1329_a_failed_refresh_keeps_the_data_and_pause_stops_it(self):
        """
        Scenario 1.1329: a failure keeps the last data and says so; a pause stops refreshes; a later success clears it
        Given: the live page opened ("first" read)
        When: a refresh fails; the person pauses updates and a refresh is sent; Try again is pressed (asked=True)
              while paused and succeeds; a refresh names a load that is not live; the page is opened again
        Then: after the failure the value is still "first", the load still loaded, its failure says
              "Something went wrong. Reference: ..."; while paused the refresh reads nothing; Try again reads and the
              failure is gone; the load that is not live is not started by ui_refresh; a new visit is no longer
              paused
        """
        async def steps(h):
            await (await _open(h, ROUTE)).wait_all()
            SOURCE["fail"] = True
            await (await h.send(ui.State, "ui_refresh", load=KEY)).wait_all()
            base = await h._state(ui.State)
            failed = (await h.fields(Live))["value"], dict(base.ui_loaded).get("Live.read"), \
                dict(base.ui_failed).get("Live.read", "")
            await (await h.send(ui.State, "ui_pause", key=KEY, on=True))
            reads = len(LOADS)
            await (await h.send(ui.State, "ui_refresh", load=KEY)).wait_all()
            paused_reads = len(LOADS) - reads
            SOURCE.update(fail=False, value="back")
            await (await h.send(ui.State, "ui_refresh", load=KEY, asked=True)).wait_all()
            base = await h._state(ui.State)
            asked = (await h.fields(Live))["value"], dict(base.ui_failed).get("Live.read", "")
            before = (await h.fields(NotLive))["value"]
            await h.set_fields(NotLive, value="")
            await (await h.send(ui.State, "ui_refresh", load=handlers.load_id(NotLive.read))).wait_all()
            stray = (await h.fields(NotLive))["value"]
            await (await _open(h, ROUTE)).wait_all()
            return failed, paused_reads, asked, before, stray, list((await h._state(ui.State)).ui_paused)

        failed, paused_reads, asked, before, stray, paused_after = _session(steps)
        self.assertEqual(failed[:2], ("first", True), "the last data stays, still loaded")
        self.assertTrue(failed[2].startswith("Something went wrong. Reference: "), failed)
        self.assertEqual(paused_reads, 0, "paused: nothing read")
        self.assertEqual(asked, ("back", ""), "Try again reads while paused, and the failure goes")
        self.assertEqual((before, stray), ("x", ""), "a load that is not live is not refreshed")
        self.assertEqual(paused_after, [], "a new visit is live again")

    def test_04_1330_a_live_table_keeps_its_rows_on_a_failure(self):
        """
        Scenario 1.1330: ui.table(live=) reads its rows again; a failure keeps the rows and says so; a pause stops it
        Given: a live table over a rows handler, opened with one row
        When: a second row appears and live_refresh is sent; the handler fails and live_refresh is sent; the person
              pauses and live_refresh is sent; Try again (asked) after the handler is back
        Then: two rows; after the failure still two rows, live_error says "Something went wrong. Reference: ..." and
              the table's own error is empty; paused: the rows are not read; Try again reads and clears live_error;
              the built table has the ticker sending live_refresh and the switch; a model table refuses live=; a
              table without live= has no live state
        """
        table = ui.table(LiveRowsState.items, columns=["name"], live=5)
        component = table.build(Build(page="t", route="/t1gu/table", caption="Items"))
        state = rows_table._CACHE_BY_TABLE[table]

        async def steps(h):
            await h.open_tab("/t1gu/table")
            await (await h.send(state, "open"))
            ITEMS["rows"] = [{"id": 1, "name": "one"}, {"id": 2, "name": "two"}]
            await (await h.send(state, "live_refresh"))
            two = len((await h._state(state)).page_rows)
            ITEMS["fail"] = True
            await (await h.send(state, "live_refresh"))
            live = await h._state(state)
            failed = len(live.page_rows), live.live_error, live.error
            await (await h.send(state, "set_live_paused", value=True))
            ITEMS.update(fail=False, rows=[{"id": 3, "name": "three"}])
            await (await h.send(state, "live_refresh"))
            paused = len((await h._state(state)).page_rows)
            await (await h.send(state, "live_refresh", asked=True))
            live = await h._state(state)
            return two, failed, paused, (len(live.page_rows), live.live_error)

        two, failed, paused, asked = _session(steps)
        self.assertEqual(two, 2)
        self.assertEqual(failed[0], 2, "the rows stay")
        self.assertTrue(failed[1].startswith("Something went wrong. Reference: "), failed)
        self.assertEqual(failed[2], "", "the table itself is not in error")
        self.assertEqual(paused, 2, "paused: not read")
        self.assertEqual(asked, (1, ""))
        text = str(component) + "\n".join(component._get_all_hooks())
        for needle in ("setInterval", "live_refresh", "Pause updates", "5000"):
            self.assertIn(needle, text, needle)
        with self.assertRaises(Exception):
            from django.contrib.auth.models import Group

            ui.table(Group, columns=["name"], live=5).build(Build(page="t", route="/t1gu/model"))
        plain = ui.table(LiveRowsState.items, columns=["name"])
        plain.build(Build(page="t", route="/t1gu/plain", caption="Items"))
        self.assertNotIn("live_refresh", rows_table._CACHE_BY_TABLE[plain].event_handlers)

    def test_05_1331_following_a_run_going_in_another_tab(self):
        """
        Scenario 1.1331: a load returns ui.follow(State.job); this tab shows the person's run in another tab
        Given: anna's export runs in her other tab and has said "Half way"
        When: this tab's load returns ui.follow(Watched.export); the frame's ticker sends ui_follow_tick; Stop is
              pressed here; the run ends and the ticker sends ui_follow_tick again
        Then: here the export is running with progress 0.5 "Half way"; Stop here stops the other tab's run; after it
              ended the mark is gone, nothing is followed any more, and the load ran again
        """
        async def steps(h):
            await h.open_tab("/t1gu/follow")
            other = await _send_as(h, "tab-2", Watched, "export")
            await _until(lambda: _followable(h), "the other tab's run")
            await (await h.send(Watched, "opened")).wait_all()
            base = await h._state(ui.State)
            shown = (list(dict(base.ui_running).get("Watched.export", [])), dict(base.ui_progress).get("Watched.export"),
                     dict(base.ui_progress_message).get("Watched.export"), list(base.ui_following))
            await (await h.send(ui.State, "ui_follow_tick")).wait_all()
            await (await h.send(ui.State, "ui_cancel", key="Watched.export"))
            GATE.set()
            await other.wait_all()
            await (await h.send(ui.State, "ui_follow_tick")).wait_all()
            base = await h._state(ui.State)
            return shown, dict(base.ui_running), list(base.ui_following), len(OPENED)

        async def _followable(h):
            return bool(follow.running_elsewhere("anna", "Watched.export", "tab1"))

        shown, running, following, opened = _session(steps)
        self.assertEqual(shown[0], [""], "running here")
        self.assertEqual(shown[1:3], (0.5, "Half way"))
        self.assertEqual(shown[3], ["Watched.export"])
        self.assertEqual(FINISHED, [], "Stop here stopped the other tab's run")
        self.assertEqual(running, {}, "the mark went with the run")
        self.assertEqual(following, [])
        self.assertEqual(opened, 2, "the load that followed read again")

    def test_06_1332_only_the_persons_own_runs_and_only_from_a_load(self):
        """
        Scenario 1.1332: nothing to follow shows nothing; another person's run is not followed; ui.follow belongs in a load
        Given: no run of the export anywhere; a run of anna's export in another tab
        When: the load returns ui.follow(Watched.export); bob asks what runs elsewhere; an action returns ui.follow;
              ui.follow is given a load
        Then: nothing is marked running and nothing is followed; bob sees none of anna's runs; the action fails as a
              programming error with a reference; ui.follow(Watched.opened) is refused
        """
        async def steps(h):
            await h.open_tab("/t1gu/follow")
            await (await h.send(Watched, "opened")).wait_all()
            base = await h._state(ui.State)
            idle = dict(base.ui_running), list(base.ui_following)
            other = await _send_as(h, "tab-2", Watched, "export")
            await _until(lambda: _any(), "the other tab's run")
            seen_by_bob = follow.running_elsewhere("bob", "Watched.export", "tab1")
            GATE.set()
            await other.wait_all()
            await (await h.send(Watched, "wrong"))
            return idle, seen_by_bob, [o.kind for o in h.outcomes]

        async def _any():
            return bool(follow.running_elsewhere("anna", "Watched.export", "tab1"))

        idle, seen_by_bob, kinds = _session(steps)
        self.assertEqual(idle, ({}, []))
        self.assertEqual(seen_by_bob, {})
        self.assertEqual(FINISHED, [1], "nothing stopped it")
        self.assertIn("error", kinds)
        with self.assertRaises(TypeError):
            ui.follow(Watched.opened)
