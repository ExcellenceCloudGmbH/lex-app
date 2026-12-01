"""lex.ui final review, fix batch B7, fix round 1: a follow placed once per run, a calculation run view whose reading
stays in place and stops when the run settles, one stop_on_leave run per tab, the queue memory's cap, and a leave
reset that waits for every state a job writes and for its on_end.

Intent: a page that follows the person's run in another tab marks it running once, however often its load runs
again in the visit (a reconnect, Try again): when the run ends nothing stays marked running. A calculation run's view
reads its run through a read of its own: one failed reading -- a gateway's 502, a revoked grant -- is said in the
view, with the last values kept, and never sends the person to the error page; the next tick reads again. Its ticker
is paused unless a run is shown and still going, so the form and a finished run read nothing again; a settled run is
read once. A stop_on_leave job started in a new visit waits for the last visit's run to stop, or is refused in words
when it does not stop in time: one run per tab. The queue rows kept in memory are bounded in size, the oldest idle
first. A page left while a job writes another state through self.state(Other), or while its end will run an on_end
writing its own state, is reset after those writes, not before. A regression keeps a phantom "Running", throws a
person off a run's page for one failed read, reads a finished run for ever, stacks runs of one job in a tab, grows
memory without bound, or leaves a left page's data stored.
Cluster 1hv -- scenarios 1.1520-1.1528. Type: I (Reflex's event processor through ui.testing.Harness) and U (1.1525).
Covers: lex/lex_app/reflex/ui/follow.py (start), lex/lex_app/reflex/ui/calculations.py (watch, open),
lex/lex_app/reflex/ui/pages/calculation.py (the run view's ticker and failure line), lex/lex_app/reflex/ui/handlers.py
(a refresh never page-bound, _older_visits_stopped, the job's wind-up: drafts and on_end), lex/lex_app/reflex/ui/runs.py
(older_visits), lex/lex_app/reflex/ui/leave.py (_job_running, after_job), lex/lex_app/reflex/ui/context.py (_draft_of),
lex/lex_app/reflex/ui/state.py (ui_after_job), lex/lex_app/reflex/ui/queues.py (MAX_MB).
Run: python -m lex pytest lex/test_project/tests/init/test_1hv_ui_long_work_lifecycle_round_1.py -v
"""

from __future__ import annotations

import asyncio
import re
import threading
from unittest import mock

import pytest
from django.test import SimpleTestCase
from reflex.compiler.compiler import compile_page

from lex import ui
from lex.lex_app.reflex.data import LexApiError
from lex.lex_app.reflex.ui import follow, handlers, private, queues, runs, testing, workspace
from lex.lex_app.reflex.ui.pages import declare
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.test_project.tests.init.test_1hu_ui_long_work_lifecycle import (
    _calc_page,
    _CalcHarness,
    _finalize_only,
    _open,
    _RunsApi,
    _screen_events,
    _send_as,
    _session,
    _until,
)

pytestmark = pytest.mark.init

GATE = threading.Event()
WATCH_STARTS: list = []
ENDED: list = []
ALLOWED = {"on": True}
TOOL = ui.workspace("tool-1hv")


class HvExport(ui.State):
    """A job run in another tab and followed here."""

    secret: str = ""

    @ui.job
    def export(self):
        yield ui.progress(0.5, "Half")
        GATE.wait(5)

    @ui.load
    def opened(self):
        self.secret = "figures"
        return ui.follow(HvExport.export)


class HvWatch(ui.State):
    """A stop_on_leave job that waits between its yields."""

    @ui.job(stop_on_leave=True)
    def watch(self):
        WATCH_STARTS.append(1)
        yield ui.progress(0, "watching")
        GATE.wait(5)
        yield ui.progress(0, "still watching")


class HvShown(ui.State):
    """Another state a job writes through self.state(...)."""

    text: str = ""


class HvWriter(ui.State):
    """A job writing HvShown before and after a wait."""

    @ui.job
    def run(self):
        shown = self.state(HvShown)
        shown.text = "first"
        yield ui.progress(0.5, "Half")
        GATE.wait(5)
        shown.text = "second"


class HvEnding(ui.State):
    """A workspace job whose on_end writes its own state."""

    note: str = ""

    @ui.job(workspace=TOOL, on_end="ended")
    def run(self):
        yield ui.progress(0.5, "Half")
        GATE.wait(5)

    @ui.action
    def ended(self, ending: dict):
        ENDED.append(ending.get("status"))
        self.note = "ended"


class HvCalm(ui.State):
    words: str = ""


@ui.rule
def hv_still_allowed(user, params):
    return True if ALLOWED["on"] else "You may no longer read these runs."


def _ticker_load(built, state_cls) -> str:
    """The load the built page's ticker refreshes, as the browser sends it."""
    return next(args["load"] for trigger, _, name, args in _screen_events(built, state_cls)
                if trigger == "on_tick" and name == "ui_refresh")


def _export_page():
    return ui.record(title="Export", load=HvExport.opened, sections=[ui.section("Export", ui.text(HvExport.secret))])


def _calm_page():
    return ui.record(title="Calm", sections=[ui.section("Calm", ui.text(HvCalm.words))])


def _watch_page():
    return ui.record(title="Watch", sections=[ui.section("Watch", ui.button("Watch", HvWatch.watch))])


def _writer_page():
    return ui.record(title="Writer", sections=[ui.section("Writer", ui.text(HvShown.text),
                                                          ui.button("Run", HvWriter.run))])


def _ending_page():
    return ui.record(title="Ending", sections=[ui.section("Ending", ui.text(HvEnding.note),
                                                          ui.button("Run", HvEnding.run))])


ROUTES = {"/t1hv/export": _export_page, "/t1hv/calm": _calm_page, "/t1hv/watch": _watch_page,
          "/t1hv/writer": _writer_page, "/t1hv/ending": _ending_page}
CALC = "/t1hv/calc"
GUARDED = "/t1hv/guarded"


class _FlakyApi(_RunsApi):
    """Runs going; the next reading answers a gateway's 502 when asked to."""

    def __init__(self, **status):
        super().__init__(**status)
        self.fail_next = False
        self.logs = 0

    def get(self, model, key):
        if self.fail_next:
            self.fail_next = False
            raise LexApiError(502, {"detail": "Bad gateway"})
        return super().get(model, key)

    def log(self, model, key):
        self.logs += 1
        return super().log(model, key)


class TestCluster01hv_LongWorkLifecycleRound1(SimpleTestCase):
    """Cluster 1hv: the final review's fix batch B7, fix round 1."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for route, fn in ROUTES.items():
            fn.__name__ = "t1hv_" + route.rsplit("/", 1)[-1]
            declare.page(route)(fn)
        _finalize_only(ROUTES)
        cls.calc = _calc_page()
        cls.calc_built = cls.calc.build(Build(page="t1hv_calc", route=CALC, requires=()))
        cls.S = cls.calc.state
        handlers.register_page(CALC, *cls.calc.loads(), "")
        cls.guarded = ui.calculation(cls.calc.model, title="Hv guarded", fields=list(cls.calc.fields))
        cls.guarded_built = cls.guarded.build(Build(page="t1hv_guarded", route=GUARDED,
                                                    requires=(hv_still_allowed,)))
        handlers.register_page(GUARDED, *cls.guarded.loads(), "")

    def setUp(self):
        GATE.clear()
        self.addCleanup(GATE.set)
        WATCH_STARTS.clear()
        ENDED.clear()
        ALLOWED["on"] = True
        private.clear()
        workspace.clear()
        follow.clear()
        queues.clear()

    # -- 1.1520 --------------------------------------------------------------------------------------------------------
    def test_01_1520_a_follow_is_marked_once_however_often_its_load_runs(self):
        """
        Scenario 1.1520: the followed page's load runs again in the same visit (review B7, I-1)
        Given: anna's export runs in her other tab; this tab's page follows it
        When: the socket reconnects (same address, new connection: the same visit, its loads run again); then the
              run ends, the frame's tick lands, and she opens another page
        Then: the export is marked running once before and after the reconnect; after the run ended nothing is
              marked running and nothing is followed; the left page's reset waits for nothing
        """
        key = runs.key_of(HvExport.export)

        async def steps(h):
            other = await _send_as(h, "tab-2", HvExport, "export")
            await _until(lambda: follow.running_elsewhere("anna", key, h.token), "the other tab's run")
            await _open(h, "/t1hv/export")
            first = list(dict((await h._state(ui.State)).ui_running).get(key, []))
            await _open(h, "/t1hv/export", sid="s2")
            again = list(dict((await h._state(ui.State)).ui_running).get(key, []))
            GATE.set()
            await other.wait_all()
            await (await h.send(ui.State, "ui_follow_tick")).wait_all()
            base = await h._state(ui.State)
            ended = (dict(base.ui_running), list(base.ui_following))
            await _open(h, "/t1hv/calm")
            base = await h._state(ui.State)
            return first, again, ended, (dict(base.ui_running), list(base._ui_leave_pending))

        first, again, ended, after = _session(steps)
        self.assertEqual((first, again), ([""], [""]), "marked once, also after the reconnect")
        self.assertEqual(ended, ({}, []), "nothing running once the run ended")
        self.assertEqual(after, ({}, []), "no reset waits for a phantom run")

    # -- 1.1521 --------------------------------------------------------------------------------------------------------
    def test_02_1521_a_failed_reading_stays_in_the_run_view(self):
        """
        Scenario 1.1521: one reading of a running calculation answered 502 (review B7, I-2)
        Given: run 1 IN_PROGRESS, its view open and read once by its ticker
        When: the next tick's reading fails with a gateway's 502; then the next tick reads again
        Then: no error page (ui_error empty, the visit unchanged); the run view's read says the failure in place, the
              run's values stay; the next tick reads, the failure line goes
        """
        S = self.S
        api = _FlakyApi(**{"1": "IN_PROGRESS"})
        tick = _ticker_load(self.calc_built, S)
        read = f"{S.__name__}.{tick.rsplit('.', 1)[-1]}"           # the ticked read's key in ui_failed

        async def steps(h):
            await _open(h, f"{CALC}?run=1")
            visit = (await h._state(ui.State)).ui_visit
            await (await h.send(ui.State, "ui_refresh", load=tick)).wait_all()
            api.fail_next = True
            await (await h.send(ui.State, "ui_refresh", load=tick)).wait_all()
            base = await h._state(ui.State)
            failed = (dict(base.ui_error), base.ui_visit, dict(base.ui_failed).get(read, ""),
                      (await h.fields(S))["run_status"])
            await (await h.send(ui.State, "ui_refresh", load=tick)).wait_all()
            base = await h._state(ui.State)
            return visit, failed, dict(base.ui_failed).get(read, "")

        async def scenario():
            async with _CalcHarness(api) as h:
                return await steps(h)

        visit, failed, after = asyncio.run(scenario())
        error, visit_then, said, status = failed
        self.assertEqual(error, {}, "one failed reading is no error page")
        self.assertEqual(visit_then, visit, "the visit goes on")
        self.assertTrue(said.startswith("Something went wrong"), f"said in place: {said!r}")
        self.assertEqual(status, "IN_PROGRESS", "the last values stay")
        self.assertEqual(after, "", "the next reading clears it")

    # -- 1.1522 --------------------------------------------------------------------------------------------------------
    def test_03_1522_the_ticker_ticks_only_while_a_shown_run_goes(self):
        """
        Scenario 1.1522: the run view's ticker on the compiled page, and a settled run (review B7, I-3)
        Given: the calculation page as compiled; a run that has ended (SUCCESS)
        When: the page is compiled; the run's address is opened and three ticks are sent anyway
        Then: the ticker's interval is paused unless a run is shown (run_id) and IN_PROGRESS, and it refreshes the run
              view's own read, not the page's load; the settled run's record and log are read once (by the page's
              load) and the ticks read nothing
        """
        S = self.S
        _, module = compile_page(CALC, self.calc_built)
        at = module.find("setInterval")
        self.assertGreater(at, -1)
        guard = module[module.rfind("useEffect(", 0, at):at]
        paused = re.search(r"if \((.*)\) return undefined;", guard)
        self.assertIsNotNone(paused, guard)
        for needle in ("run_id", "run_status", '"IN_PROGRESS"'):
            self.assertIn(needle, paused.group(1), f"paused unless a shown run goes: {paused.group(1)}")
        refreshed = re.findall(r'ui_refresh", \(\{ \["load"\] : "([^"]+)"', module)
        self.assertEqual(set(refreshed), {handlers.load_id(S.watch)},
                         "it refreshes the run view's own read, never the page's load")
        api = _FlakyApi(**{"5": "SUCCESS"})

        async def steps(h):
            await _open(h, f"{CALC}?run=5")
            opened = (len(api.reads), api.logs)
            for _ in range(3):
                await (await h.send(ui.State, "ui_refresh", load=handlers.load_id(S.watch))).wait_all()
            return opened, (len(api.reads), api.logs), (await h.fields(S))["run_status"]

        async def scenario():
            async with _CalcHarness(api) as h:
                return await steps(h)

        opened, after, status = asyncio.run(scenario())
        self.assertEqual(status, "SUCCESS")
        self.assertEqual(opened, (1, 1), "the record and its log, once")
        self.assertEqual(after, opened, "a settled run is not read again")

    # -- 1.1523 --------------------------------------------------------------------------------------------------------
    def test_04_1523_a_new_visits_start_waits_for_the_last_visits_run(self):
        """
        Scenario 1.1523: one stop_on_leave run per tab (review B7, m-1)
        Given: the watch page open at ?run=1, its stop_on_leave job waiting before its next yield
        When: ?run=2 is opened and the job started again; then the old run is let reach its yield
        Then: while the old run goes, the new start has not begun its body; once the old run stopped, the new one
              runs (two starts in all) and nothing is left running
        """
        key = runs.key_of(HvWatch.watch)

        async def steps(h):
            await _open(h, "/t1hv/watch?run=1")
            first = await h.send(HvWatch, "watch")

            async def going():
                return bool(dict((await h._state(ui.State)).ui_running).get(key))

            await _until(going, "the first run")
            await _open(h, "/t1hv/watch?run=2")
            second = await h.send(HvWatch, "watch")
            await asyncio.sleep(0.3)                             # the new start polls for the old run's stop
            waiting = len(WATCH_STARTS)
            GATE.set()
            await first.wait_all()
            await second.wait_all()
            return waiting, len(WATCH_STARTS), dict((await h._state(ui.State)).ui_running)

        waiting, starts, running = _session(steps)
        self.assertEqual(waiting, 1, "the new start waits while the old run goes")
        self.assertEqual(starts, 2, "then it runs")
        self.assertEqual(running, {})

    # -- 1.1524 --------------------------------------------------------------------------------------------------------
    def test_05_1524_a_new_visits_start_is_refused_when_the_old_run_does_not_stop(self):
        """
        Scenario 1.1524: the last visit's run does not stop in time (review B7, m-1)
        Given: the watch page at ?run=1, its job held before its next yield; a stop wait of 0.2 s
        When: ?run=2 is opened and the job started again
        Then: the new start is refused in words naming the job and saying it is still stopping; its body never ran;
              once the old run stops nothing is left running
        """
        key = runs.key_of(HvWatch.watch)

        async def steps(h):
            await _open(h, "/t1hv/watch?run=1")
            first = await h.send(HvWatch, "watch")

            async def going():
                return bool(dict((await h._state(ui.State)).ui_running).get(key))

            await _until(going, "the first run")
            await _open(h, "/t1hv/watch?run=2")
            await (await h.send(HvWatch, "watch")).wait_all()
            refused = (len(WATCH_STARTS), [getattr(one, "message", "") for one in h.results])
            GATE.set()
            await first.wait_all()
            return refused, dict((await h._state(ui.State)).ui_running)

        with mock.patch.object(handlers, "STOPPING_WAIT_SECONDS", 0.2, create=True):
            (starts, told), running = _session(steps)
        self.assertEqual(starts, 1, "the refused start ran nothing")
        self.assertIn("Watch is still stopping on the page you left. Try again in a moment.", told)
        self.assertEqual(running, {})

    # -- 1.1525 --------------------------------------------------------------------------------------------------------
    def test_06_1525_the_queue_rows_in_memory_are_bounded_in_size(self):
        """
        Scenario 1.1525: queues.MAX_MB (review B7, m-4), scaled down
        Given: a cap that holds about two tabs' rows; one tab's queue running
        When: four more tabs' rows are kept, one after another
        Then: the oldest idle rows go first, the newest stay, and the running queue's rows are never dropped
        """
        rows = [{"id": n, "name": "x" * 400} for n in range(10)]
        going = queues.put("tab-run", "anna", "Q.send", rows, "id", run=True)
        size = going.size
        with mock.patch.object(queues, "MAX_MB", (size * 3.5) / (1024 * 1024)):
            for tab in ("tab-1", "tab-2", "tab-3", "tab-4"):
                queues.put(tab, "anna", "Q.send", rows, "id")
        kept = [tab for tab in ("tab-1", "tab-2", "tab-3", "tab-4") if queues.found(tab, "anna", "Q.send")]
        self.assertEqual(kept, ["tab-3", "tab-4"], "the oldest idle went first")
        self.assertIs(queues.found("tab-run", "anna", "Q.send"), going, "a run's rows stay")

    # -- 1.1526 --------------------------------------------------------------------------------------------------------
    def test_07_1526_a_revoked_grant_is_said_in_the_run_view(self):
        """
        Scenario 1.1526: the person may no longer read the runs while a run's view is open (review B7, m-2)
        Given: a calculation page whose handlers require a rule; run 3 IN_PROGRESS, its view open
        When: the rule refuses from now on and the view's ticker ticks
        Then: the run view's read is refused with the rule's sentence, said in place (no error page), and the
              run's record is not read again
        """
        S = self.guarded.state
        api = _FlakyApi(**{"3": "IN_PROGRESS"})
        tick = _ticker_load(self.guarded_built, S)
        read = f"{S.__name__}.{tick.rsplit('.', 1)[-1]}"

        async def steps(h):
            await _open(h, f"{GUARDED}?run=3")
            reads = len(api.reads)
            ALLOWED["on"] = False
            await (await h.send(ui.State, "ui_refresh", load=tick)).wait_all()
            base = await h._state(ui.State)
            return reads, len(api.reads), dict(base.ui_failed).get(read, ""), dict(base.ui_error)

        async def scenario():
            async with _CalcHarness(api) as h:
                return await steps(h)

        before, after, said, error = asyncio.run(scenario())
        self.assertEqual(said, "You may no longer read these runs.", "the refusal, in the run view")
        self.assertEqual(error, {})
        self.assertEqual(after, before, "nothing read for a person refused")

    # -- 1.1527 --------------------------------------------------------------------------------------------------------
    def test_08_1527_a_state_a_job_writes_is_reset_after_the_job(self):
        """
        Scenario 1.1527: a job writes another state through self.state(...) while the page is left (S3-11)
        Given: the writer page; its job wrote "first" into HvShown and waits before writing "second"
        When: the person opens another page (the leave's reset); then the job ends
        Then: HvShown is reset once the job has ended: it holds its default, not the job's last write; nothing waits
        """
        key = runs.key_of(HvWriter.run)

        async def steps(h):
            await _open(h, "/t1hv/writer")
            job = await h.send(HvWriter, "run")

            async def wrote():
                return (await h.fields(HvShown))["text"] == "first" and \
                    bool(dict((await h._state(ui.State)).ui_running).get(key))

            await _until(wrote, "the job's first write")
            await _open(h, "/t1hv/calm")
            GATE.set()
            await job.wait_all()
            base = await h._state(ui.State)
            return (await h.fields(HvShown))["text"], list(base._ui_leave_pending), \
                list(getattr(base, "_ui_drafting", []))

        text, pending, drafting = _session(steps)
        self.assertEqual(text, "", "the left page's state is reset after the job's last write")
        self.assertEqual((pending, drafting), ([], []))

    # -- 1.1528 --------------------------------------------------------------------------------------------------------
    def test_09_1528_a_jobs_state_is_reset_after_its_on_end(self):
        """
        Scenario 1.1528: a workspace job's on_end writes its own state after the page was left (S3-11)
        Given: the ending page; its job (workspace=, on_end="ended") running
        When: the person opens another page; then the job ends and its on_end runs
        Then: on_end ran ("done"); the job's state is reset after it: its note holds the default, nothing waits
        """
        async def steps(h):
            await _open(h, "/t1hv/ending")
            job = await h.send(HvEnding, "run")

            async def going():
                return bool(dict((await h._state(ui.State)).ui_running).get(runs.key_of(HvEnding.run)))

            await _until(going, "the job")
            await _open(h, "/t1hv/calm")
            GATE.set()
            await job.wait_all()
            base = await h._state(ui.State)
            return (await h.fields(HvEnding))["note"], list(base._ui_leave_pending), \
                list(getattr(base, "_ui_holding", []))

        note, pending, holding = _session(steps)
        self.assertEqual(ENDED, ["done"], "on_end ran")
        self.assertEqual(note, "", "the state was reset after on_end wrote into it")
        self.assertEqual((pending, holding), ([], []))
