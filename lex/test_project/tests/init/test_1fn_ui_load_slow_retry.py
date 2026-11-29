"""lex.ui loads say when they take long, and every load can be tried again.

Intent: a person looking at a skeleton for half a minute must be told that it takes longer than usual and be able to
start that part again, and a part that failed must say so with its reference and offer Try again -- without each
project copying loading, failed and slow-notice helpers and phase flags. Try again restarts that load only: what
the older run reads later is dropped. A regression leaves the person at a skeleton with no word, restarts the whole
page, lets an old run overwrite the new one's data, or starts a load the page does not have.
Cluster 1fn -- scenarios 1.1194-1.1198. Type: U.
Covers: lex/lex_app/reflex/ui/handlers.py (load: slow notice, a newer run wins, _drive slow_after),
lex/lex_app/reflex/ui/state.py (ui_retry, ui_slow), lex/lex_app/reflex/ui/pages/kinds.py (states, section
slow_after=), lex/lex_app/reflex/ui/pages/declare.py (ui.page slow_after=), lex/lex_app/reflex/ui/pages/tables.py
(slow notice), lex/lex_app/reflex/data.py and ui/pages/rows_table.py (retry).
Run: python -m lex pytest lex/test_project/tests/init/test_1fn_ui_load_slow_retry.py -v
"""

from __future__ import annotations

import asyncio
import itertools
import threading
import time

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import handlers, testing
from lex.lex_app.reflex.ui.pages import declare, rows_table
from lex.lex_app.reflex.ui.pages.parts import Build

pytestmark = pytest.mark.init

GATES: dict[int, threading.Event] = {}
RUNS = itertools.count(1)
OTHER_RUNS: list = []
READS: list = []
FLAKY: list = []


class SlowReport(ui.State):
    """A page load that waits for the test, and says which run wrote its words."""

    words: str = ""

    @ui.load
    def open(self):
        run = next(RUNS)
        GATES.setdefault(run, threading.Event()).wait(5)
        self.words = f"run {run}"


class Other(ui.State):
    """A section's load that only counts its runs."""

    count: int = 0

    @ui.load
    def open(self):
        OTHER_RUNS.append(1)
        self.count = len(OTHER_RUNS)


class Flaky(ui.State):
    """A section's load that fails the first time."""

    value: str = ""

    @ui.load
    def open(self):
        FLAKY.append(1)
        if len(FLAKY) == 1:
            raise RuntimeError("the source was away")
        self.value = "there"


class Counted(ui.State):
    """A rows handler that counts its reads."""

    @ui.rows
    def lines(self):
        READS.append(1)
        return [{"id": 1, "name": "one"}]


def _report():
    return ui.record(title="Report", load=SlowReport.open,
                     sections=[ui.section("Body", ui.text(SlowReport.words)),
                               ui.section("Other", ui.fact("Runs", Other.count, kind="number"), load=Other.open)])


def _flaky():
    return ui.record(title="Flaky", sections=[ui.section("Value", ui.text(Flaky.value), load=Flaky.open,
                                                         slow_after=5)])


ROUTES = {"/t1fn/report": dict(fn=_report, slow_after=0.2), "/t1fn/flaky": dict(fn=_flaky)}


async def _open(h, url):
    data = {**testing._router_data(url), "sid": "s1"}
    if not h._opened:
        await h.open_tab(url)
    await (await h.send(rx.State, "set_is_hydrated", _router_data=data, value=True))
    return await h.send(ui.State, "ui_open", _router_data=data, page=url)


async def _until(check, what, seconds=5):
    deadline = time.monotonic() + seconds
    while not await check():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} never happened")
        await asyncio.sleep(0.01)


async def _base(h):
    return await h._state(ui.State)


def _finalize_only(routes):
    """Register these pages as lex-app does at start-up, leaving aside pages other tests declared and left."""
    others = {route: one for route, one in declare._DECLARED.items() if route not in routes and not one.done}
    for route in others:
        declare._DECLARED.pop(route)
    try:
        declare.finalize()
    finally:
        declare._DECLARED.update(others)


class TestCluster01fn_SlowAndRetry(SimpleTestCase):
    """Cluster 1fn: slow notices and Try again."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for route, given in ROUTES.items():
            fn = given["fn"]
            fn.__name__ = route.rsplit("/", 1)[1]
            declare.page(route, **{k: v for k, v in given.items() if k != "fn"})(fn)
        _finalize_only(ROUTES)

    @classmethod
    def tearDownClass(cls):
        for route in ROUTES:
            declare._DECLARED.pop(route, None)
        super().tearDownClass()

    def setUp(self):
        global RUNS
        RUNS = itertools.count(1)
        GATES.clear()
        OTHER_RUNS.clear()
        READS.clear()
        FLAKY.clear()

    def test_01_1194_the_slow_notice_comes_after_slow_after(self):
        """
        Scenario 1.1194: a load still running after its page's slow_after is marked slow, and only then
        Given: the report page is declared @ui.page(slow_after=0.2); its load waits for the test
        When: the page opens; 0.1 s pass; then more than 0.2 s; then the load is let go
        Then: at 0.1 s ui_slow has no mark; past 0.2 s ui_slow["SlowReport.open"] is true; once the load finished
              the mark is gone and the page is loaded
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                GATES[1] = threading.Event()
                opener = await _open(h, "/t1fn/report")
                await opener
                await asyncio.sleep(0.1)
                early = dict((await _base(h)).ui_slow)
                await _until(lambda: _slow(h, "SlowReport.open"), "the slow mark")
                GATES[1].set()
                await opener.wait_all()
                base = await _base(h)
                return early, dict(base.ui_slow), dict(base.ui_loaded).get("SlowReport.open")

        early, after, loaded = asyncio.run(scenario())
        self.assertEqual(early, {}, "not before slow_after")
        self.assertNotIn("SlowReport.open", after, "gone once the load finished")
        self.assertTrue(loaded)

    def test_02_1195_try_again_restarts_only_that_load(self):
        """
        Scenario 1.1195: Try again starts the load again; the older run's result is dropped; nothing else restarts
        Given: the report page opened; its load's first run is slow (marked slow)
        When: Try again is pressed (ui_retry with the load's id); the second run finishes, then the first
        Then: the page shows "run 2", not "run 1"; the slow mark is gone; the section's load ran once (after the
              page's load succeeded); ui_retry naming a load the page does not have starts nothing
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                GATES[1], GATES[2] = threading.Event(), threading.Event()
                opener = await _open(h, "/t1fn/report")
                await opener
                await _until(lambda: _slow(h, "SlowReport.open"), "the slow mark")
                retry = await h.send(ui.State, "ui_retry", load=handlers.load_id(SlowReport.open))
                await retry
                await _until(lambda: _running(h, "SlowReport.open", 2), "the second run")
                GATES[2].set()
                await _until(lambda: _words(h, "run 2"), "the second run's words")
                GATES[1].set()
                await opener.wait_all()
                await retry.wait_all()
                stray = await h.send(ui.State, "ui_retry", load=handlers.load_id(Flaky.open))
                await stray.wait_all()
                return (await h.fields(SlowReport))["words"], dict((await _base(h)).ui_slow), list(FLAKY)

        words, slow, flaky = asyncio.run(scenario())
        self.assertEqual(words, "run 2", "the newer run wins; the older one's result is dropped")
        self.assertEqual(slow, {}, "no slow mark left")
        self.assertEqual(len(OTHER_RUNS), 1, "only that load restarted")
        self.assertEqual(flaky, [], "a load of another page is never started")

    def test_03_1196_a_failure_in_place_has_its_reference_and_try_again(self):
        """
        Scenario 1.1196: a section's failed load shows its reference; Try again runs it again
        Given: the flaky page; its section's load fails the first time with an unexpected error
        When: the page opens; then Try again is pressed
        Then: the failure says "Something went wrong. Reference: ..."; after Try again the failure is gone, the
              value is there and the load counts as loaded
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await (await _open(h, "/t1fn/flaky")).wait_all()
                failed = dict((await _base(h)).ui_failed).get("Flaky.open", "")
                await (await h.send(ui.State, "ui_retry", load=handlers.load_id(Flaky.open))).wait_all()
                base = await _base(h)
                return failed, dict(base.ui_failed), dict(base.ui_loaded).get("Flaky.open"), \
                    (await h.fields(Flaky))["value"]

        failed, after, loaded, value = asyncio.run(scenario())
        self.assertIn("Reference:", failed, "the failure carries its incident reference")
        self.assertNotIn("Flaky.open", after)
        self.assertTrue(loaded)
        self.assertEqual(value, "there")

    def test_04_1197_the_built_page_says_it_and_offers_try_again(self):
        """
        Scenario 1.1197: a page, a section and a dashboard part draw the slow notice and Try again
        Given: the report page and the flaky page as built; a dashboard section with a load (started on mount)
        When: they are built
        Then: the skeleton is followed by "This is taking longer than usual." shown from ui_slow, with Try again
              sending ui_retry with the load's id; a section's failure has Try again too; on a dashboard Try again
              is the load itself; slow_after= that is not a number of seconds above 0 is refused, on the page
              and on the section
        """
        page = str(_report().build(Build(page="report", route="/t1fn/report", slow_after=0.2)))
        for needle, why in (
                ('rfdsI18n.t("This is taking longer than usual.", "This is taking longer than usual."', "the notice"),
                ('ui_slow_rx_state_?.["SlowReport.open"]', "shown from ui_slow"),
                ('rfdsI18n.t("Try again", "Try again"', "with Try again"),
                (f'ui_retry", ({{ ["load"] : "{handlers.load_id(SlowReport.open)}" }})', "the page's load again"),
                (f'ui_retry", ({{ ["load"] : "{handlers.load_id(Other.open)}" }})', "a section's load has its own")):
            with self.subTest(needle=needle):
                self.assertTrue(needle in page, why)
        mounted = str(ui.section("Value", ui.text(Flaky.value), load=Flaky.open).build(Build(page="d", mounts=True)))
        self.assertFalse("ui_retry" in mounted, "on a dashboard, Try again is the load itself")
        self.assertTrue("flaky.open" in mounted)
        for wrong in (0, -1, "30", True):
            with self.subTest(wrong=wrong):
                with self.assertRaises((TypeError, ValueError)) as page_refused:
                    declare.page("/t1fn/wrong", slow_after=wrong)
                self.assertIn("slow_after=", str(page_refused.exception))
                with self.assertRaises((TypeError, ValueError)) as section_refused:
                    ui.section("Value", ui.text(Flaky.value), load=Flaky.open, slow_after=wrong)
                self.assertIn("slow_after=", str(section_refused.exception))

    def test_05_1198_a_table_says_it_and_reads_again(self):
        """
        Scenario 1.1198: a table that reads for longer than slow_after says so; Try again reads again
        Given: a table over Counted.lines in a section with slow_after=12
        When: it is built; then its Try again (retry) is sent
        Then: the built table holds RFDS's deferred notice, after 12000 ms of reading, with "This is taking longer
              than usual." and Try again sending the table's retry; retry counts the try (the notice waits its full
              time again) and reads the rows again
        """
        table = ui.table(Counted.lines, columns=["name"])
        built = str(ui.section("Lines", table, slow_after=12).build(Build(page="t", route="/t1fn/lines")))
        state = rows_table._CACHE_BY_TABLE[table]
        for needle in ("RfdsDeferredView", "delayMs:12000", 'rfdsI18n.t("This is taking longer than usual."',
                       f"{state.get_full_name()}.retry", f"key:{state.get_full_name().replace('.', '__')}.retries"):
            with self.subTest(needle=needle):
                self.assertTrue(needle in built, f"the table's slow notice has {needle}")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/t1fn/lines")
                await (await h.send(state, "retry")).wait_all()
                return (await h._state(state)).retries

        self.assertEqual(asyncio.run(scenario()), 1)
        self.assertEqual(len(READS), 1, "the rows were read again")


async def _slow(h, key):
    return bool(dict((await _base(h)).ui_slow).get(key))


async def _running(h, key, count):
    return len(dict((await _base(h)).ui_running).get(key, [])) >= count


async def _words(h, words):
    return (await h.fields(SlowReport))["words"] == words
