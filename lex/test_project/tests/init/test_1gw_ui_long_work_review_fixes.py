"""Family E as reviewed: refreshes that pile up stay refreshes and a visit starts clean; a queue's page hears from
it a few times a second at most; a queue's table is guarded per page; a failed run leaves no row running; a queue's
declarations, sources and copies; a fresh download link per press; another person's run is never followed.

Intent: a live part's ticker can send a second refresh before the first one has begun -- it must not turn into a
full load that blanks the part, and a refresh that never began must not turn the next real visit into one. A queue
of fast rows must not send the page an update per row. A queue's table on two pages reads its rows under the
page's own requirements. A run that fails part way says what became of every row. Each documented refusal holds.
A regression blanks a live part, floods the page, reads rows for a page that refuses the person, leaves rows
running forever, or shows one person another's run.
Cluster 1gw -- scenarios 1.1337-1.1346. Type: U.
Covers: lex/lex_app/reflex/ui/handlers.py (rerun, load: refresh), lex/lex_app/reflex/ui/state.py (ui_open),
lex/lex_app/reflex/ui/queues.py (queue refusals, _body: throttled hand-ons, rows of a failed run, put, trim),
lex/lex_app/reflex/ui/pages/queueparts.py (QueueView.open: requires per page), lex/lex_app/reflex/ui/pages/jobparts.py
(OutcomeView.download), lex/lex_app/reflex/ui/follow.py (start).
Run: python -m lex pytest lex/test_project/tests/init/test_1gw_ui_long_work_review_fixes.py -v
"""

from __future__ import annotations

import asyncio
import os
import tempfile
import threading
import time
from unittest import mock

import pytest
import reflex as rx
from django.contrib.auth.models import Group
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import follow, guard, handlers, private, queues, results, testing, workspace
from lex.lex_app.reflex.ui.pages import declare
from lex.lex_app.reflex.ui.pages.jobparts import OutcomeView
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.pages.queueparts import QueueView

pytestmark = pytest.mark.init

READS: list = []
GATE = threading.Event()
HELD = threading.Event()
MANY = {"count": 50}
BIG = {"on": False, "twice": False}
EXPORTS = ui.workspace("export-1gw")


class Pile(ui.State):
    """A live section's load that waits for the test."""

    value: str = ""

    @ui.load
    def read(self):
        READS.append(1)
        GATE.wait(5)
        self.value = f"read {len(READS)}"


class Fast(ui.State):
    """Many rows, each done at once; a queue that fails part way."""

    @ui.rows
    def rows(self):
        if BIG["on"]:
            return [{"id": n} for n in range(queues.MAX_ROWS + 1)]
        if BIG["twice"]:
            return [{"id": 1}, {"id": 1}]
        return [{"id": n, "name": f"Row {n}", "secret": "kept only while running"} for n in range(MANY["count"])]

    @ui.queue(rows="rows")
    def each(self, row):
        return "ok"

    @ui.queue(rows="rows")
    def wrong(self, row):
        return 42 if row["id"] == 1 else "ok"

    @ui.queue(rows="rows")
    def held(self, row):
        if row["id"] == 1:
            HELD.wait(5)
        return "ok"


class Source(ui.State):
    """Rows another state's queue reads."""

    @ui.rows
    def items(self):
        return [{"id": "x", "name": "X"}, {"id": "y", "name": "Y"}]


class Borrower(ui.State):
    """A queue over another state's rows."""

    @ui.queue(rows=Source.items)
    def take(self, row):
        return f"took {row['name']}"


class QueueMixin(rx.State, mixin=True):
    """A queue every state using the mixin has as its own."""

    @ui.rows
    def items(self):
        return [{"id": 1, "name": "One"}]

    @ui.queue(rows="items")
    def handle(self, row):
        return "handled"


class MixedA(QueueMixin, ui.State):
    pass


class Prepared(ui.State):
    """A file prepared for a card."""

    @ui.job(workspace=EXPORTS)
    def build(self):
        return ui.download(file=self.workspace(EXPORTS).stage_file("a.csv", b"a,b\n"))


class Watched(ui.State):
    """A job and a load that follows it."""

    value: str = ""

    @ui.job
    def export(self):
        return None

    @ui.load
    def opened(self):
        return ui.follow(Watched.export)


CARD = ui.export("A", prepare=Prepared.build)
ROUTE = "/t1gw/pile"
KEY = handlers.load_id(Pile.read)


def _pile_page():
    return ui.record(title="Pile", sections=[ui.section("Value", ui.text(Pile.value), load=Pile.read, live=5)])


WATCH = "/t1gw/watch"


def _watch_page():
    return ui.record(title="Watch", sections=[ui.section("Run", ui.text(Watched.value), load=Watched.opened)])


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


def _session(steps, user="anna", grants=()):
    async def scenario():
        async with testing.Harness(user=user, grants=grants) as h:
            return await steps(h)

    return asyncio.run(scenario())


def _loaded_flags(h) -> list:
    return [update["ui_loaded"].get("Pile.read") for update in h.updates if "ui_loaded" in update]


def _hand_ons(h, name="load") -> int:
    return sum(1 for item in h.results if getattr(getattr(item, "handler", None), "fn", None) is not None
               and item.handler.fn.__name__ == name and "queue_view" in item.handler.state_full_name)


class TestCluster01gw_LongWorkReviewFixes(SimpleTestCase):
    """Cluster 1gw: family E as reviewed."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        _pile_page.__name__ = "pile"
        declare.page(ROUTE)(_pile_page)
        _watch_page.__name__ = "watch"
        declare.page(WATCH)(_watch_page)
        _finalize_only({ROUTE, WATCH})
        for queue in (Fast.each, Fast.wrong, Fast.held, Borrower.take, MixedA.handle):
            ui.queue_table(queue, columns=["name"]).build(Build(page="q", route="/t1gw/q", caption="Rows"))

    def setUp(self):
        READS.clear()
        GATE.clear()
        self.addCleanup(GATE.set)
        HELD.clear()
        self.addCleanup(HELD.set)
        queues.clear()
        workspace.clear()
        private.clear()
        follow.clear()
        MANY["count"] = 50
        BIG.update(on=False, twice=False)

    def test_01_1337_two_ticks_queued_are_one_refresh(self):
        """
        Scenario 1.1337 (I-1): a second tick before the first refresh began is no full load
        Given: the live page opened and read once
        When: two ticks (ui_refresh) are sent before either refresh begins, then the load is let go
        Then: the load read once more, not twice; no update set it back to not loaded (no skeleton)
        """
        async def steps(h):
            GATE.set()
            await (await _open(h, ROUTE)).wait_all()
            GATE.clear()
            h.updates.clear()
            first = await h.send(ui.State, "ui_refresh", load=KEY)
            second = await h.send(ui.State, "ui_refresh", load=KEY)
            await asyncio.sleep(0.2)
            GATE.set()
            await first.wait_all()
            await second.wait_all()
            return len(READS), _loaded_flags(h)

        reads, flags = _session(steps)
        self.assertEqual(reads, 2, "one extra read")
        self.assertNotIn(False, flags, "never shown as loading")

    def test_02_1338_a_visit_starts_clean(self):
        """
        Scenario 1.1338 (I-1, minor 7; final review I-2): a refresh that never began, and a follow, end with the visit
        Given: the tab holds a refresh id that never began and follows a run; then a page whose load follows anna's
               run going in another tab, its state showing a value
        When: the page is opened anew (a real visit); then another page is opened
        Then: the load shows its skeleton (loaded set to false) and reads as a first load; nothing is refreshing or
              followed any more; the followed run's marks (running, progress, its message) are gone, and the left
              page's state is reset (no reset waits for a run this tab never ran)
        """
        async def steps(h):
            await h.open_tab(ROUTE)
            await h.set_fields(ui.State, _ui_refreshing=[KEY], _ui_following={"Watched.export": "x"},
                               ui_following=["Watched.export"])
            GATE.set()
            await (await _open(h, ROUTE)).wait_all()
            base = await h._state(ui.State)
            return _loaded_flags(h), list(base._ui_refreshing), dict(base._ui_following), list(base.ui_following)

        flags, refreshing, following, shown = _session(steps)
        self.assertIn(False, flags, "a real visit shows the skeleton")
        self.assertEqual((refreshing, following, shown), ([], {}, []))

        # The final review (I-2): a run followed for real leaves no marks behind, and the left page's state resets.
        follow.began("anna", "Watched.export", "anna-other-tab")
        self.addCleanup(follow.ended, "anna", "Watched.export", "anna-other-tab")

        async def followed(h):
            await (await _open(h, WATCH)).wait_all()
            base = await h._state(ui.State)
            during = (list(base.ui_following), dict(base.ui_running).get("Watched.export"))
            await h.set_fields(Watched, value="shown")
            GATE.set()
            await (await _open(h, ROUTE)).wait_all()
            base = await h._state(ui.State)
            marks = [key for name in ("ui_running", "ui_progress", "ui_progress_message")
                     for key in dict(getattr(base, name)) if key == "Watched.export"]
            return during, marks, list(base._ui_leave_pending), (await h._state(Watched)).value

        during, marks, pending, value = _session(followed)
        self.assertEqual(during, (["Watched.export"], [""]), "the other tab's run was followed and marked")
        self.assertEqual(marks, [], "no mark of the followed run is left after the new visit")
        self.assertEqual((pending, value), ([], ""), "the left page's state was reset, not held for a phantom run")

    def test_03_1339_a_fast_queue_hands_on_a_few_times(self):
        """
        Scenario 1.1339 (I-2): no hand-on for "running" marks; done rows at most one per 0.5 s, the last kept
        Given: a queue of 50 rows, each done at once
        When: it runs to its end
        Then: the run's steps handed QueueView.load on at most 3 times (the start, at most one more; the end's is
              the run's own follow-up), none per row; every row is done. A row that holds (three rows, the second
              waits) is seen Running by the page while it holds (final review I-4)
        """
        async def steps(h):
            await h.open_tab("/t1gw/q")
            await (await h.send(Fast, "each")).wait_all()
            return _hand_ons(h), dict((await h._state(QueueView)).queues)["Fast.each"]

        count, view = _session(steps)
        self.assertLessEqual(count, 3, count)
        self.assertGreaterEqual(count, 1, count)
        self.assertEqual((view["done"], view["total"]), (50, 50))

        # The final review (I-4): the row about to run is marked before the update is sent, so a row that holds is
        # seen Running -- even when its own mark comes late (marking a row running is made slow here).
        MANY["count"] = 3
        marked = queues.mark

        def slowly(entry, key, status, words=""):
            if status == "running":
                time.sleep(0.3)
            marked(entry, key, status, words)

        async def held(h):
            await h.open_tab("/t1gw/q")
            with mock.patch.object(queues, "SHOW_EVERY", 0), mock.patch.object(queues, "mark", slowly):
                run = await h.send(Fast, "held")
                await asyncio.sleep(1.2)
                seen = [row["_status"] for row in dict((await h._state(QueueView)).queues)["Fast.held"]["rows"]]
                HELD.set()
                await run.wait_all()
            return seen

        self.assertEqual(_session(held), ["done", "running", "waiting"], "the held row is seen Running")

    def test_04_1340_a_queue_table_is_guarded_per_page(self):
        """
        Scenario 1.1340 (M3): the table's requires= is kept per queue and page
        Given: the same queue's table built on a page requiring read of Group and on a page requiring nothing
        When: a person without that grant opens it on each page
        Then: on the guarded page the table says "You are not permitted to do this." and holds no rows; on the other
              page the rows are read
        """
        ui.queue_table(Borrower.take, columns=["name"]).build(
            Build(page="g", route="/t1gw/guarded", caption="Rows", requires=guard.normalise(ui.read(Group))))
        ui.queue_table(Borrower.take, columns=["name"]).build(Build(page="o", route="/t1gw/open", caption="Rows",
                                                                    requires=()))

        def on(route):
            async def steps(h):
                await h.open_tab(route)
                await h.set_fields(ui.State, _ui_page=route)
                await (await h.send(QueueView, "open", key="Borrower.take"))
                return dict((await h._state(QueueView)).queues)["Borrower.take"]

            return _session(steps)

        guarded = on("/t1gw/guarded")
        self.assertEqual((guarded["error"], guarded["rows"]), ("You are not permitted to do this.", []))
        self.assertEqual(on("/t1gw/open")["total"], 2)

    def test_05_1341_a_failed_run_leaves_no_row_running(self):
        """
        Scenario 1.1341 (M4, M9; final review M10): a row returning what a queue does not take fails that row; a run
        that breaks off says what became of every row
        Given: wrong returns 42 for row 1 of three; then the run itself breaks on row 1 (its row handling raises)
        When: each runs
        Then: the wrong return fails row 1 with a reference and the others are done; the broken run fails with a
              reference, row 0 done, row 1 failed, row 2 stopped; nothing is running
        """
        MANY["count"] = 3

        async def steps(h):
            await h.open_tab("/t1gw/q")
            await (await h.send(Fast, "wrong")).wait_all()
            return [o.kind for o in h.outcomes], dict((await h._state(QueueView)).queues)["Fast.wrong"]

        kinds, view = _session(steps)
        self.assertEqual([row["_status"] for row in view["rows"]], ["done", "failed", "done"])
        self.assertRegex(view["rows"][1]["_words"], "[Rr]eference")
        self.assertFalse(view["running"])
        handled = queues._one

        def breaks(fn, target, row, qid, user):
            if row["id"] == 1:
                raise RuntimeError("the queue's own bookkeeping broke")
            return handled(fn, target, row, qid, user)

        with mock.patch.object(queues, "_one", breaks):
            kinds, view = _session(steps)
        self.assertIn("error", kinds)
        statuses = [row["_status"] for row in view["rows"]]
        self.assertEqual(statuses, ["done", "failed", "stopped"])
        self.assertFalse(view["running"])

    def test_06_1342_a_running_entry_is_kept_and_a_finished_one_trimmed(self):
        """
        Scenario 1.1342 (M5, M6): a late put does not replace a run's rows; after a run only the table's fields stay
        Given: a run's entry marked running
        When: rows are put for the same tab and person (a table's late open)
        Then: the running entry is the one kept; after a full run the kept rows hold only the key and the table's
              fields (the private field is gone)
        """
        entry = queues.put("tab1", "anna", "Fast.each", [{"id": 1, "name": "A"}], "id")
        entry.running = True
        again = queues.put("tab1", "anna", "Fast.each", [{"id": 2, "name": "B"}], "id")
        self.assertIs(again, entry)
        self.assertIs(queues.found("tab1", "anna", "Fast.each"), entry)
        queues.clear()
        MANY["count"] = 3

        async def steps(h):
            await h.open_tab("/t1gw/q")
            await (await h.send(Fast, "each")).wait_all()
            return queues.found(h.token, "anna", "Fast.each")

        kept = _session(steps)
        self.assertEqual({tuple(sorted(row)) for row in kept.rows.values()}, {("id", "name")})

    def test_07_1343_what_a_queue_refuses(self):
        """
        Scenario 1.1343 (M9, ruling): the documented refusals
        Given: a source of 1,001 rows; one with two rows of one key; @ui.queue with a job option it does not take; a
               second module declaring a queue of the same class and name
        When: the queues run, or are declared
        Then: 1,001 rows refused in words; two keys an error with a reference; latest=, limit=, claim=, confirm= each
              refused saying a queue runs one run per tab; the second module refused
        """
        BIG["on"] = True

        async def steps(h):
            await h.open_tab("/t1gw/q")
            await (await h.send(Fast, "each")).wait_all()
            BIG.update(on=False, twice=True)
            await (await h.send(Fast, "each")).wait_all()
            return [(o.kind, o.message) for o in h.outcomes]

        said = _session(steps)
        self.assertEqual(said[0], ("refused", "There are 1,001 rows; a queue runs at most 1,000 at a time. Narrow "
                                              "them down first."))
        self.assertEqual(said[1][0], "error")
        for option in (dict(latest=True), dict(limit=2), dict(claim="write"), dict(confirm=ui.review("Go", summary="_s"))):
            with self.subTest(option=option), self.assertRaisesRegex(TypeError, "one run per tab"):
                ui.queue(rows="rows", **option)

        def twin(self, row):
            return None

        twin.__qualname__, twin.__module__ = "Fast.each", "another.module"
        with self.assertRaisesRegex(ValueError, "two modules"):
            ui.queue(rows="rows")(twin)

    def test_08_1344_another_states_rows_and_a_mixin_queue(self):
        """
        Scenario 1.1344 (M9): rows=Other.handler, and a queue a state takes from a mixin
        Given: Borrower.take over Source.items; MixedA using QueueMixin's queue
        When: each runs
        Then: Borrower's rows are Source's, each done with its words; MixedA's queue is its own (key MixedA.handle) and
              its row is done "handled"
        """
        async def steps(h):
            await h.open_tab("/t1gw/q")
            await (await h.send(Borrower, "take")).wait_all()
            await (await h.send(MixedA, "handle")).wait_all()
            shown = dict((await h._state(QueueView)).queues)
            return shown["Borrower.take"], shown.get("MixedA.handle")

        borrowed, mixed = _session(steps)
        self.assertEqual([row["_words"] for row in borrowed["rows"]], ["took X", "took Y"])
        self.assertEqual([row["_words"] for row in mixed["rows"]], ["handled"], "kept under MixedA.handle")

    def test_09_1345_a_fresh_link_per_press(self):
        """
        Scenario 1.1345 (M9): Download issues a new link at each press
        Given: a prepared file
        When: Download is pressed twice
        Then: two downloads of the file, with different links
        """
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)

        async def steps(h):
            await h.open_tab("/t1gw/q")
            await (await h.send(Prepared, "build")).wait_all()
            for _ in range(2):
                await (await h.send(OutcomeView, "download", key="Prepared.build"))
            return [one.url for one in h.results if isinstance(one, results.Download)]

        with mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": folder.name}):
            links = _session(steps)
        self.assertEqual(len(links), 2)
        self.assertNotEqual(links[0], links[1])

    def test_10_1346_another_persons_run_is_not_followed(self):
        """
        Scenario 1.1346 (M9): bob's own tab does not follow anna's run
        Given: anna's export runs in another tab
        When: bob's load returns ui.follow(Watched.export) in his own tab
        Then: nothing is followed and nothing marked running in bob's tab
        """
        follow.began("anna", "Watched.export", "anna-tab")
        self.addCleanup(follow.ended, "anna", "Watched.export", "anna-tab")

        async def steps(h):
            await h.open_tab("/t1gw/q")
            await (await h.send(Watched, "opened")).wait_all()
            base = await h._state(ui.State)
            return list(base.ui_following), dict(base.ui_running)

        self.assertEqual(_session(steps, user="bob"), ([], {}))
