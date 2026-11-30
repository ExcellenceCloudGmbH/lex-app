"""@ui.queue and ui.queue_table: a function run for each row of a @ui.rows source, one at a time, each row's status
shown, Stop between rows, Retry per failed row and for every failed row.

Intent: "read each uploaded file", "send each letter" -- written by hand that is a background job with a loop, a
status per row in a state field (stored with the state), a counter, a stop flag checked between rows, and retry
buttons that trust the row the browser names. Declared, the queue reads the rows as the person when a run starts,
runs the function for each row in order on the jobs pool, keeps each row's status (Waiting, Running, Done, Failed
with its words, Stopped) in the server's memory for the tab and person -- never in the stored state -- and its table
shows them with the progress, Start, Stop, Retry on a failed row and Retry all failed. A failure the function did not
foresee is logged with a reference; its text never reaches the page. One run per tab at a time. With a workspace the
run's end is recorded as an outcome. A regression stores the rows, shows an exception's text, runs two runs at once,
lets the browser retry a row that did not fail, or loses the rows a stop did not reach.
Cluster 1gt -- scenarios 1.1320-1.1326. Type: U.
Covers: lex/lex_app/reflex/ui/queues.py (queue, put, targets, view, read, _one, _body),
lex/lex_app/reflex/ui/pages/queueparts.py (QueueView, QueueTable, queue_table), lex/lex_app/reflex/ui/handlers.py
(job: one run per tab for a queue, its rows' view read at the end), lex/ui.py (queue, queue_table).
Run: python -m lex pytest lex/test_project/tests/init/test_1gt_ui_queue.py -v
"""

from __future__ import annotations

import asyncio
import pickle
import threading
import time

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, queues, testing, workspace
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.pages.queueparts import QueueView

pytestmark = pytest.mark.init

FILES = ui.workspace("queue-1gt")
RAN: list = []
GATE = threading.Event()
HOLD = {"on": False}
SECRET = "the parser's private detail"
ROWS = [{"id": "a.pdf", "name": "a.pdf", "kind": "ok", "pages": 3},
        {"id": "b.txt", "name": "b.txt", "kind": "bad", "pages": 0},
        {"id": "c.pdf", "name": "c.pdf", "kind": "broken", "pages": 0},
        {"id": "d.pdf", "name": "d.pdf", "kind": "ok", "pages": 7}]
KEY = "QueueState.read_one"


class QueueState(ui.State):
    """Files read one by one: one reads, one is refused, one breaks."""

    @ui.rows
    def files(self):
        return [dict(row) for row in ROWS]

    @ui.queue(rows="files")
    def read_one(self, row):
        if HOLD["on"]:
            GATE.wait(5)
        RAN.append(row["id"])
        if row["kind"] == "bad":
            raise ui.Refuse("Not a PDF.")
        if row["kind"] == "broken":
            raise RuntimeError(SECRET)
        return f"{row['pages']} pages"

    @ui.queue(rows="files", workspace=FILES)
    def kept(self, row):
        RAN.append(row["id"])
        return ui.Refuse("Skipped.") if row["kind"] != "ok" else None


TABLE = ui.queue_table(QueueState.read_one, columns=["name"], start="Read all")
KEPT_TABLE = ui.queue_table(QueueState.kept, columns=["name"])


def _session(steps, user="anna"):
    async def scenario():
        async with testing.Harness(user=user) as h:
            await h.open_tab("/files")
            return await steps(h)

    return asyncio.run(scenario())


def _statuses(view: dict) -> dict:
    return {row["_key"]: (row["_status"], row["_words"]) for row in view["rows"]}


async def _running(h, key=KEY):
    deadline = time.monotonic() + 5
    while not dict((await h._state(ui.State)).ui_running).get(key):
        if time.monotonic() > deadline:
            raise AssertionError(f"{key} never started")
        await asyncio.sleep(0.01)


class TestCluster01gt_Queue(SimpleTestCase):
    """Cluster 1gt: @ui.queue and ui.queue_table."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for table in (TABLE, KEPT_TABLE):
            table.build(Build(page="files", route="/files", caption="Files"))

    def setUp(self):
        queues.clear()
        workspace.clear()
        private.clear()
        RAN.clear()
        GATE.clear()
        HOLD["on"] = False
        self.addCleanup(GATE.set)

    def test_01_1320_each_row_in_order_with_its_status(self):
        """
        Scenario 1.1320: a run reads the rows and runs the function for each, in order, one at a time
        Given: four files; the function returns "3 pages", raises ui.Refuse("Not a PDF."), raises a RuntimeError
               carrying a private detail, returns "7 pages"
        When: Start is pressed (the queue sent without arguments) and the run ends
        Then: the rows ran in order, each once; a.pdf and d.pdf are Done with their sentences, b.txt Failed "Not a PDF.",
              c.pdf Failed "Something went wrong. Reference: ..." (the detail nowhere, a reference logged); counts
              2 done, 2 failed; the run's toast says "2 of 4 done, 2 failed."; nothing is running
        """
        async def steps(h):
            await (await h.send(QueueState, "read_one")).wait_all()
            view = dict((await h._state(QueueView)).queues)[KEY]
            return view, [o for o in h.outcomes if o.kind == "error"], list(h.results), \
                dict((await h._state(ui.State)).ui_running)

        view, errors, said, running = _session(steps)
        self.assertEqual(RAN, ["a.pdf", "b.txt", "c.pdf", "d.pdf"])
        rows = _statuses(view)
        self.assertEqual(rows["a.pdf"], ("done", "3 pages"))
        self.assertEqual(rows["d.pdf"], ("done", "7 pages"))
        self.assertEqual(rows["b.txt"], ("failed", "Not a PDF."))
        self.assertEqual(rows["c.pdf"][0], "failed")
        self.assertTrue(rows["c.pdf"][1].startswith("Something went wrong. Reference: "), rows["c.pdf"])
        self.assertNotIn(SECRET, repr(view))
        self.assertEqual(len(errors), 1)
        self.assertIn(errors[0].reference, rows["c.pdf"][1])
        self.assertEqual((view["total"], view["done"], view["failed"], view["running"]), (4, 2, 2, False))
        self.assertEqual([row["name"] for row in view["rows"]], ["a.pdf", "b.txt", "c.pdf", "d.pdf"])
        self.assertNotIn("kind", view["rows"][0], "only the table's fields reach the browser")
        self.assertIn("2 of 4 done, 2 failed.", [getattr(one, "message", None) for one in said])
        self.assertEqual(running, {})

    def test_02_1321_the_rows_are_never_stored_and_belong_to_their_person(self):
        """
        Scenario 1.1321: QueueView is RowsNotStored; the statuses are kept per tab and person
        Given: anna ran the queue
        When: QueueView's state is pickled as Reflex stores it; the page is hydrated again (restore); bob opens the
              table on the same tab
        Then: the pickle holds no row; restore shows anna's statuses again; bob's open reads the rows afresh, all
              Waiting (anna's statuses are not his)
        """
        async def steps(h):
            await (await h.send(QueueState, "read_one")).wait_all()
            view = await h._state(QueueView)
            stored = pickle.dumps(view.__getstate__())
            view.queues = {}
            view._rows_dropped = True
            await (await h.send(QueueView, "restore"))
            return stored, dict((await h._state(QueueView)).queues)[KEY]

        stored, again = _session(steps)
        self.assertNotIn(b"a.pdf", stored)
        self.assertNotIn(b"Not a PDF.", stored)
        self.assertEqual(_statuses(again)["b.txt"], ("failed", "Not a PDF."), "read again after the restore")

        async def bob(h):
            await (await h.send(QueueView, "open", key=KEY))
            return dict((await h._state(QueueView)).queues)[KEY]

        seen = _session(bob, user="bob")
        self.assertEqual({status for status, _ in _statuses(seen).values()}, {"waiting"})

    def test_03_1322_stop_between_rows_then_continue(self):
        """
        Scenario 1.1322: Stop takes effect between rows; Continue runs the rows a stop did not reach
        Given: the first row is held while it runs
        When: Stop is pressed, then the row is let go; afterwards the queue is sent with "rest" (Continue)
        Then: a.pdf finished (Done); the other three are Stopped and did not run; the run says "Stopped after 1 of 4.";
              Continue runs b.txt, c.pdf and d.pdf only, in order
        """
        HOLD["on"] = True

        async def steps(h):
            job = await h.send(QueueState, "read_one")
            await _running(h)
            await (await h.send(ui.State, "ui_cancel", key=KEY))
            GATE.set()
            await job.wait_all()
            stopped = dict((await h._state(QueueView)).queues)[KEY]
            said = [getattr(one, "message", None) for one in h.results]
            HOLD["on"] = False
            await (await h.send(QueueState, "read_one", only="rest")).wait_all()
            return stopped, said, dict((await h._state(QueueView)).queues)[KEY]

        stopped, said, after = _session(steps)
        rows = _statuses(stopped)
        self.assertEqual(rows["a.pdf"], ("done", "3 pages"))
        self.assertEqual({rows[key][0] for key in ("b.txt", "c.pdf", "d.pdf")}, {"stopped"})
        self.assertIn("Stopped after 1 of 4.", said)
        self.assertEqual(RAN, ["a.pdf", "b.txt", "c.pdf", "d.pdf"], "Continue ran the three a stop did not reach")
        self.assertEqual(_statuses(after)["d.pdf"], ("done", "7 pages"))
        self.assertEqual(_statuses(after)["a.pdf"], ("done", "3 pages"), "a done row keeps its status")

    def test_04_1323_retry_a_failed_row_and_every_failed_row(self):
        """
        Scenario 1.1323: Retry runs a failed row; Retry all failed the failed rows; a row that did not fail is refused
        Given: a run ended with b.txt and c.pdf failed
        When: the queue is sent with "row:b.txt"; then with "row:a.pdf" (done); then with "rest"
        Then: the first runs b.txt only; the second is refused "This row has not failed: there is nothing to retry."
              and runs nothing; the third runs b.txt and c.pdf only
        """
        async def steps(h):
            await (await h.send(QueueState, "read_one")).wait_all()
            RAN.clear()
            await (await h.send(QueueState, "read_one", only="row:b.txt")).wait_all()
            one = list(RAN)
            await (await h.send(QueueState, "read_one", only="row:a.pdf")).wait_all()
            refused = [o.message for o in h.outcomes if o.kind == "refused"]
            RAN.clear()
            await (await h.send(QueueState, "read_one", only="rest")).wait_all()
            return one, refused, list(RAN)

        one, refused, rest = _session(steps)
        self.assertEqual(one, ["b.txt"])
        self.assertEqual(refused, ["This row has not failed: there is nothing to retry."])
        self.assertEqual(rest, ["b.txt", "c.pdf"])

    def test_05_1324_one_run_per_tab(self):
        """
        Scenario 1.1324: a press while a run goes is ignored, whatever it asks
        Given: the first row is held while it runs
        When: Start and "rest" are pressed again meanwhile, then the row is let go
        Then: each row ran once; one run only
        """
        HOLD["on"] = True

        async def steps(h):
            job = await h.send(QueueState, "read_one")
            await _running(h)
            again = [await h.send(QueueState, "read_one"), await h.send(QueueState, "read_one", only="rest")]
            for one in again:
                await one
            GATE.set()
            await job.wait_all()

        _session(steps)
        self.assertEqual(RAN, ["a.pdf", "b.txt", "c.pdf", "d.pdf"])

    def test_06_1325_with_a_workspace_the_end_is_an_outcome(self):
        """
        Scenario 1.1325: @ui.queue(workspace=) records the run's end in the area, as @ui.job does
        Given: kept, a queue with workspace=, refusing every row that is not ok
        When: it runs to the end
        Then: the area holds a "done" ending saying "2 of 4 done, 2 failed."; ui.outcome(QueueState.kept) is accepted
        """
        async def steps(h):
            await (await h.send(QueueState, "kept")).wait_all()
            area = workspace.find(FILES.name, tab=h.token, owner="anna")
            return workspace.ending_of(area, "QueueState.kept")

        ending = _session(steps)
        self.assertEqual((ending.status, ending.message), ("done", "2 of 4 done, 2 failed."))
        ui.outcome(QueueState.kept)

    def test_07_1326_the_table_and_what_is_refused(self):
        """
        Scenario 1.1326: ui.queue_table draws the rows, the status and the controls; misdeclared queues are refused
        Given: the queue's table built on a page
        When: it appears (QueueView.open) before any run; its build output is read; wrong declarations are made
        Then: every row is Waiting; the output has the Start words, Stop, Retry all failed, Continue, the Status
              and Result headers and a Retry per row; refused: a table without columns, a plain job, a generator
              function, a function of two arguments, rows= that is no rows handler; a row without its key fails the
              open in words with a reference
        """
        async def opens(h):
            await (await h.send(QueueView, "open", key=KEY))
            return dict((await h._state(QueueView)).queues)[KEY]

        view = _session(opens)
        self.assertEqual({status for status, _ in _statuses(view).values()}, {"waiting"})
        built = str(ui.queue_table(QueueState.read_one, columns=["name"], start="Read all").build(
            Build(page="files", route="/files", caption="Files")))
        for words in ("Read all", "Stop", "Retry all failed", "Continue", "Status", "Result", "Retry", "row:"):
            self.assertIn(words, built)

        with self.assertRaises(PageError):
            ui.queue_table(QueueState.read_one, columns=[]).build(Build(page="files", route="/files"))
        with self.assertRaises(TypeError):
            ui.queue_table(QueueState.files, columns=["name"])
        with self.assertRaises(TypeError):
            @ui.queue(rows="files")
            def made_of_yields(self, row):
                yield
        with self.assertRaises(TypeError):
            @ui.queue(rows="files")
            def two(self, row, other):
                return None
        with self.assertRaises(TypeError):
            ui.queue(rows=42)

        ROWS.append({"name": "no key", "kind": "ok", "pages": 1})
        self.addCleanup(ROWS.pop)
        broken = _session(opens)
        self.assertTrue(broken["error"].startswith("Something went wrong. Reference: "), broken)
