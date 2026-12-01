"""lex.ui final review, fix batch B7: long work's lifecycle -- a followed run's mark, a stop_on_leave job started again,
a calculation's run view that follows its run from the browser, a queue whose run another server process holds, model
table class names, and a job step whose merge fails.

Intent: a page that follows the person's run in another tab (``ui.follow``) shows it running only while it is
followed: when the tab ran the job itself meanwhile, both runs ending leave nothing marked running, and the page's
leave reset is not held back for ever by a run that went nowhere. A ``stop_on_leave`` job started again in a new
visit, while the last visit's run has not reached its next yield, runs: the new visit is never mistaken for a repeat of
the run it stops. A ``ui.calculation`` run's view follows its run from the browser -- the live part's ticker, visible
tabs only -- so going from one run's address to another watches the second run to its end, and a view (open, or
closed with its run stuck) holds no thread of the jobs pool: a few watched runs never starve every ``@ui.job`` of the
process. A queue whose run the tab's stored mark says is going (in another backend process, after a reconnect) has no
Start, Continue or Retry, and a Start sent anyway runs no row a second time. A model table's state class is named by
what the table is, never by the order tables were built in, so every process finds the same class under a stored
state's name. A job step whose fields cannot all be written writes none of them. A regression keeps "Running" for
ever, ignores a start, sleeps on a pool thread per watcher, sends every letter twice after a network blip, finds
another table's rows under a stored name, or leaves half a step's writes.
Cluster 1hu -- scenarios 1.1511-1.1519. Type: I (Reflex's event processor through ui.testing.Harness) and U (1.1517).
Covers: lex/lex_app/reflex/ui/follow.py (the follow's own mark), lex/lex_app/reflex/ui/handlers.py (the per-visit
claim of a stop_on_leave run, a queue's start while its stored mark is on), lex/lex_app/reflex/ui/calculations.py and
lex/lex_app/reflex/ui/pages/calculation.py (the run view as a live part), lex/lex_app/reflex/ui/queues.py and
lex/lex_app/reflex/ui/pages/queueparts.py (Start hidden while running elsewhere, the entry made running, the process
memory's clock), lex/lex_app/reflex/data.py (class names), lex/lex_app/reflex/ui/workcopy.py (merge),
lex/lex_app/reflex/ui/workspace.py (warn_if_many_processes), lex/lex_app/reflex/ui/runs.py (lines' clock).
Run: python -m lex pytest lex/test_project/tests/init/test_1hu_ui_long_work_lifecycle.py -v
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from unittest import mock

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import context, follow, handlers, pools, private, queues, runs, testing, workcopy, workspace
from lex.lex_app.reflex.ui.pages import declare
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.test_project.tests.init.models import UiRegionReport

pytestmark = pytest.mark.init

GATE_OTHER = threading.Event()
GATE_OWN = threading.Event()
GATE_WATCH = threading.Event()
WATCH_STARTS: list = []
SENT: list = []
OTHER_STARTED: list = []


class HuExport(ui.State):
    """A job run in another tab and followed here, and run here too for one row."""

    secret: str = ""

    @ui.job
    def export(self, row: str = ""):
        yield ui.progress(0.5, "Half")
        (GATE_OWN if row else GATE_OTHER).wait(5)
        self.secret = f"exported {row or 'all'}"

    @ui.load
    def opened(self):
        self.secret = "anna's figures"
        return ui.follow(HuExport.export)


class HuCalm(ui.State):
    words: str = ""


class HuWatch(ui.State):
    """A stop_on_leave job that waits between its yields."""

    @ui.job(stop_on_leave=True)
    def watch(self):
        WATCH_STARTS.append(1)
        yield ui.progress(0, "watching")
        GATE_WATCH.wait(5)
        yield ui.progress(0, "still watching")
        GATE_WATCH.wait(5)
        yield ui.progress(0, "again")


class HuLetters(ui.State):
    """A queue that sends a letter per row."""

    @ui.rows
    def letters(self):
        return [{"id": 1, "name": "One"}, {"id": 2, "name": "Two"}]

    @ui.queue(rows="letters")
    def send(self, row):
        SENT.append(row["id"])
        return "sent"


class HuOther(ui.State):
    """Another person's plain job, in another tab."""

    @ui.job
    def export(self):
        OTHER_STARTED.append(1)


class HuSteps(ui.State):
    """A job whose step writes a field and a private value too big to keep."""

    count: int = 0
    _rows: list = ui.private()

    @ui.job
    def build(self):
        self.count = 5
        self._rows = [f"{n} " + "x" * 4096 for n in range(64)]
        yield ui.progress(0.5, "Half")

    def _summary(self, *args):
        return [ui.fact("Letters", "2")]

    @ui.job(confirm=ui.review("Send the letters", summary="_summary"))
    def send_all(self):
        return None


def _export_page():
    return ui.record(title="Export", load=HuExport.opened,
                     sections=[ui.section("Export", ui.text(HuExport.secret),
                                          ui.button("Export", HuExport.export, "7"))])


def _calm_page():
    return ui.record(title="Calm", sections=[ui.section("Calm", ui.text(HuCalm.words))])


def _watch_page():
    return ui.record(title="Watch", sections=[ui.section("Watch", ui.button("Watch", HuWatch.watch))])


ROUTES = {"/t1hu/export": _export_page, "/t1hu/calm": _calm_page, "/t1hu/third": _calm_page,
          "/t1hu/watch": _watch_page}
CALC_ROUTE = "/t1hu/calc"


def _finalize_only(routes):
    others = {route: one for route, one in declare._DECLARED.items() if route not in routes and not one.done}
    for route in others:
        declare._DECLARED.pop(route)
    try:
        declare.finalize()
    finally:
        declare._DECLARED.update(others)


async def _open(h, url, sid="s1"):
    data = {**testing._router_data(url), "sid": sid}
    if not h._opened:
        await h.open_tab(url)
    await (await h.send(rx.State, "set_is_hydrated", _router_data=data, value=True))
    await (await h.send(ui.State, "ui_open", _router_data=data, page=url.split("?")[0])).wait_all()


async def _send_as(h, token, state_cls, handler, **arguments):
    """An event from another tab of the same person (its own token)."""
    from reflex_base.event import Event

    name = f"{state_cls.get_full_name()}.{handler}"
    future = await h._processor.enqueue(token, Event(name=name, router_data={}, payload=arguments))
    return testing._Watched(future, h._processor, name)


async def _until(check, what, seconds=5):
    deadline = time.monotonic() + seconds
    while True:
        found = check()
        if asyncio.iscoroutine(found):
            found = await found
        if found:
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} never happened")
        await asyncio.sleep(0.01)


def _session(steps, user="anna"):
    async def scenario():
        async with testing.Harness(user=user) as h:
            return await steps(h)

    return asyncio.run(scenario())


# -- the calculation page, as built --------------------------------------------------------------------------------


def _calc_page():
    return ui.calculation(UiRegionReport, title="Hu report",
                          fields=[ui.field("region", required=True), ui.field("year", kind="year", required=True)],
                          result=[UiRegionReport.orders])


def _screen_events(component, state_cls) -> list:
    """What the built page sends by itself: each mount's and each ticker's event of the page's state or of
    ui.State -- (trigger, state class, handler name, arguments) -- as the browser would send them (read from the
    event chain, or from the callback Reflex memoized it into)."""
    import re

    from reflex.event import EventChain, EventSpec
    from reflex.vars.base import Var
    from reflex_base.components.component import BaseComponent, Component

    owners = {state_cls.get_full_name(): state_cls, ui.State.get_full_name(): ui.State}
    found, seen, stack = [], set(), [component]
    while stack:
        node = stack.pop()
        if id(node) in seen or not isinstance(node, BaseComponent):
            continue
        seen.add(id(node))
        if isinstance(node, Component):
            for trigger, chain in (node.event_triggers or {}).items():
                if trigger not in ("on_mount", "on_tick"):
                    continue
                if isinstance(chain, EventChain):
                    for spec in chain.events:
                        if isinstance(spec, EventSpec) and spec.handler.state in owners.values():
                            arguments = {str(name): json.loads(str(value)) for name, value in spec.args}
                            found.append((trigger, spec.handler.state, spec.handler.fn.__name__, arguments))
                elif isinstance(chain, Var):                    # memoized: useCallback(... ReflexEvent(name, args))
                    data = chain._get_all_var_data()
                    code = "\n".join(str(one) for one in (data.hooks if data else ()))
                    for name, body in re.findall(r'ReflexEvent\("([^"]+)", \(\{(.*?)\}\)', code):
                        state_name, _, handler = name.rpartition(".")
                        if state_name in owners:
                            arguments = {key: json.loads(value) for key, value in
                                         re.findall(r'\["(\w+)"\] : ("(?:[^"\\]|\\.)*"|[^,}\s]+)', body)}
                            found.append((trigger, owners[state_name], handler, arguments))
            for _, value in node._iter_set_props():
                if isinstance(value, BaseComponent):
                    stack.append(value)
                elif isinstance(value, (list, tuple)):
                    stack.extend(one for one in value if isinstance(one, BaseComponent))
        for case in getattr(node, "match_cases", None) or ():
            stack.extend(one for one in (case if isinstance(case, (list, tuple)) else (case,))
                         if isinstance(one, BaseComponent))
        default = getattr(node, "default", None)
        if isinstance(default, BaseComponent):
            stack.append(default)
        stack.extend(child for child in getattr(node, "children", None) or () if isinstance(child, BaseComponent))
    return found


class _RunsApi:
    """lex-app's API as the page reads it: runs going until the test ends them."""

    def __init__(self, **status):
        self.status = {str(key): value for key, value in status.items()}
        self.reads: list[str] = []

    def get(self, model, key):
        self.reads.append(str(key))
        return {"id": int(key), "is_calculated": self.status[str(key)], "short_description": f"run {key}",
                "region": "north", "year": 2026}

    def log(self, model, key):
        return [f"## Step of run {key}"]


class _CalcHarness:
    """A Harness whose page parameters are the browser's address, as lex-app's own resolver reads them."""

    def __init__(self, api):
        self.harness = testing.Harness(user="anna", api=api)

    async def __aenter__(self):
        h = await self.harness.__aenter__()
        api = self.harness._session_args[3]

        async def resolve(state):
            async def token():
                return "test-token"

            async def permissions():
                return []

            return context.Session(user=context.User(id="anna", name="anna", username="anna"),
                                   params=context._params_of(workcopy.raw(state)), token=token,
                                   permissions=permissions, api=api, api_client=None, tab=h.token)

        self._previous = context.set_resolver(resolve)
        return h

    async def __aexit__(self, *exc):
        h = self.harness
        try:
            base = await h._state(ui.State)
            for key in dict(base.ui_running):               # nothing the test started is left going
                runs.request_cancel(h.token, key)
        finally:
            context.set_resolver(self._previous)
            await h.__aexit__(*exc)


class TestCluster01hu_LongWorkLifecycle(SimpleTestCase):
    """Cluster 1hu: the final review's fix batch B7."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for route, fn in ROUTES.items():
            fn.__name__ = "t1hu_" + route.rsplit("/", 1)[-1]
            declare.page(route)(fn)
        _finalize_only(ROUTES)
        ui.queue_table(HuLetters.send, columns=["name"]).build(Build(page="q", route="/t1hu/q", caption="Letters"))
        cls.calc = _calc_page()
        cls.calc_built = cls.calc.build(Build(page="t1hu_calc", route=CALC_ROUTE, requires=()))
        cls.calc_state = cls.calc.state
        handlers.register_page(CALC_ROUTE, *cls.calc.loads(), "")

    def setUp(self):
        for gate in (GATE_OTHER, GATE_OWN, GATE_WATCH):
            gate.clear()
            self.addCleanup(gate.set)
        WATCH_STARTS.clear()
        SENT.clear()
        OTHER_STARTED.clear()
        private.clear()
        workspace.clear()
        follow.clear()
        queues.clear()

    # -- 1.1511 --------------------------------------------------------------------------------------------------------
    def test_01_1511_a_followed_mark_goes_once_the_tab_ran_the_job_itself(self):
        """
        Scenario 1.1511: a followed run's mark after the tab ran the job itself (review S3-3)
        Given: anna's export runs in her other tab; this tab's load follows it
        When: here she presses the export of row 7; the frame's tick lands; both runs end and the tick lands again;
              then she opens two other pages
        Then: while both run, row 7's own mark is there beside the followed one; after both ended nothing is marked
              running and nothing is followed; the page's leave reset is not held back (nothing pending) and the left
              page's data is reset
        """
        key = runs.key_of(HuExport.export)

        async def steps(h):
            other = await _send_as(h, "tab-2", HuExport, "export", row="")
            await _until(lambda: follow.running_elsewhere("anna", key, h.token), "the other tab's run")
            await _open(h, "/t1hu/export")
            base = await h._state(ui.State)
            followed = list(dict(base.ui_running).get(key, []))
            own = await h.send(HuExport, "export", row="7")

            async def own_going():
                return "7" in dict((await h._state(ui.State)).ui_running).get(key, [])

            await _until(own_going, "own run")
            await (await h.send(ui.State, "ui_follow_tick")).wait_all()
            both = list(dict((await h._state(ui.State)).ui_running).get(key, []))
            GATE_OTHER.set()
            GATE_OWN.set()
            await other.wait_all()
            await own.wait_all()
            await (await h.send(ui.State, "ui_follow_tick")).wait_all()
            base = await h._state(ui.State)
            ended = (dict(base.ui_running), list(base.ui_following))
            await _open(h, "/t1hu/calm")
            await _open(h, "/t1hu/third")

            async def reset():
                return (await h.fields(HuExport))["secret"] == ""

            await _until(reset, "the left page's reset")
            base = await h._state(ui.State)
            return followed, both, ended, (dict(base.ui_running), list(base._ui_leave_pending))

        followed, both, ended, after = _session(steps)
        self.assertEqual(followed, [""], "the other tab's run shows here")
        self.assertIn("7", both, "row 7's own run is marked beside it")
        self.assertEqual(ended, ({}, []), "both ended: nothing running, nothing followed")
        self.assertEqual(after, ({}, []), "no reset waits for a run that went nowhere")

    # -- 1.1512 --------------------------------------------------------------------------------------------------------
    def test_02_1512_a_stop_on_leave_job_started_again_in_a_new_visit_runs(self):
        """
        Scenario 1.1512: a stop_on_leave job started in a new visit while the last visit's run is still stopping (S3-4)
        Given: the watch page open at ?run=1, its stop_on_leave job going and waiting before its next yield
        When: the person opens ?run=2 (a new visit of the same page) and its view starts the job again; then the old
              run reaches its yield
        Then: the new visit's start runs once the old run stopped (two starts of the body; fix round 1: it waits for
              the old run, see 1.1523); when the new run ends nothing is left marked running
        """
        key = runs.key_of(HuWatch.watch)

        async def steps(h):
            await _open(h, "/t1hu/watch?run=1")
            first = await h.send(HuWatch, "watch")

            async def going():
                return bool(dict((await h._state(ui.State)).ui_running).get(key))

            await _until(going, "the first run")
            await _open(h, "/t1hu/watch?run=2")
            second = await h.send(HuWatch, "watch")
            GATE_WATCH.set()                    # the old run reaches its yield and stops; the new one then runs
            await first.wait_all()
            await second.wait_all()
            return len(WATCH_STARTS), dict((await h._state(ui.State)).ui_running)

        try:
            starts, running = _session(steps)
        finally:
            GATE_WATCH.set()
        self.assertEqual(starts, 2, "the new visit's start ran")
        self.assertEqual(running, {}, "nothing is left running")

    # -- 1.1513 --------------------------------------------------------------------------------------------------------
    def test_03_1513_from_one_runs_address_to_another_the_second_is_watched_to_its_end(self):
        """
        Scenario 1.1513: ?run=1 then ?run=2 on a ui.calculation page (S3-4's calculation symptom, S3-DC2)
        Given: the calculation page as built; runs 1 and 2 both going
        When: the person opens ?run=1 -- the view mounts and its ticker ticks --, then ?run=2 the same way; then run 2
              ends and the view's ticker ticks
        Then: the run view's ticker refreshes the view's own read (ui_refresh with the id of `watch`) and nothing
              else runs for it; run 2 is read again after it ended and the page says SUCCESS, with its log; nothing is left
              marked running
        """
        S = self.calc_state
        api = _RunsApi(**{"1": "IN_PROGRESS", "2": "IN_PROGRESS"})
        events = _screen_events(self.calc_built, S)

        async def shown(h):
            for _, owner, name, arguments in events:
                await (await h.send(owner, name, **arguments)).wait_all()

        async def steps(h):
            await _open(h, f"{CALC_ROUTE}?run=1")
            await shown(h)
            await _open(h, f"{CALC_ROUTE}?run=2")
            opened = (await h.fields(S))["run_id"], (await h.fields(S))["run_status"]
            await shown(h)
            api.status["2"] = "SUCCESS"
            ended_at = len(api.reads)

            async def done():
                await shown(h)                                  # the ticker, while the view says running
                return (await h.fields(S))["run_status"] == "SUCCESS"

            await _until(done, "run 2's end on the page", seconds=3)
            fields = await h.fields(S)
            return opened, fields, api.reads[ended_at:]

        async def scenario():
            async with _CalcHarness(api) as h:
                return await steps(h)

        opened, fields, reads = asyncio.run(scenario())
        refresh = [one for one in events if one[1] is ui.State]
        self.assertEqual([(t, name, args) for t, _, name, args in refresh],
                         [("on_tick", "ui_refresh", {"load": handlers.load_id(S.watch)})],
                         f"the run view refreshes the page's load: {events}")
        self.assertEqual([one for one in events if one[1] is S], [], "nothing of the page's own runs on mount")
        self.assertEqual(opened, ("2", "IN_PROGRESS"))
        self.assertEqual(fields["run_status"], "SUCCESS", "run 2 watched to its end")
        self.assertIn("2", reads, "run 2 read again after it ended")
        self.assertEqual(fields["run_log"], ["## Step of run 2"])
        self.assertEqual(fields["ui_running"], {}, "nothing left running for the view")

    # -- 1.1514 --------------------------------------------------------------------------------------------------------
    def test_04_1514_a_run_view_holds_no_thread_of_the_jobs_pool(self):
        """
        Scenario 1.1514: run views and the jobs pool (S3-5)
        Given: a jobs pool of one thread; a run stuck IN_PROGRESS
        When: its view is opened, mounts and ticks once (then the tab is closed: no more ticks); another person's plain
              @ui.job is started in another tab
        Then: the other job starts and ends at once; the view left nothing running for the tab; the ticker ticks only
              while the tab is visible, and sends ui_refresh with the run view's read
        """
        S = self.calc_state
        api = _RunsApi(**{"9": "IN_PROGRESS"})
        events = _screen_events(self.calc_built, S)
        pools.shutdown()

        async def steps(h):
            await _open(h, f"{CALC_ROUTE}?run=9")
            for _, owner, name, arguments in events:
                await (await h.send(owner, name, **arguments)).wait_all()
            other = await _send_as(h, "tab-2", HuOther, "export")
            try:
                await asyncio.wait_for(other.wait_all(), 3)
                started = list(OTHER_STARTED)
            except asyncio.TimeoutError:
                started = []
            return started, dict((await h._state(ui.State)).ui_running)

        async def scenario():
            async with _CalcHarness(api) as h:
                return await steps(h)

        with mock.patch.dict(os.environ, {"LEX_UI_JOB_THREADS": "1"}):
            try:
                started, running = asyncio.run(scenario())
            finally:
                pools.shutdown()
        self.assertEqual(started, [1], "the other job had a thread at once")
        self.assertEqual(running, {}, "the view runs nothing on the server between ticks")
        hooks = "\n".join(self.calc_built._get_all_hooks())
        for needle in ("setInterval", "visibilityState", "ui_refresh", "2000"):
            self.assertIn(needle, hooks, needle)

    # -- 1.1515 --------------------------------------------------------------------------------------------------------
    def test_05_1515_a_queue_running_elsewhere_has_no_start_and_runs_no_row_again(self):
        """
        Scenario 1.1515: a queue whose stored running mark is on, in a process that does not hold its run (S3-6)
        Given: the tab's stored state says the queue runs (its mark, under another backend process's id, as after a
               reconnect to another process)
        When: the queue's table is built; and a Start is sent anyway
        Then: Start, Continue, Retry all failed and a row's Retry show only while the mark is off; the Start sent runs
              no row and is told that the run goes on; the mark stays the other run's
        """
        from lex.lex_app.reflex.ui.pages.queueparts import QueueTable

        key = runs.key_of(HuLetters.send)
        table = QueueTable(HuLetters.send, ("name",))
        built = str(table.build(Build(page="q", route="/t1hu/q", caption="Letters")))
        shown = ")?(jsx(Fragment,{},jsx(RadixThemesButton"         # a button drawn only while its condition holds
        for words in ("Start", "Retry all failed", "Continue", "Retry"):
            at = built.find(f'rfdsI18n.t("{words}",')
            self.assertGreater(at, -1, words)
            gate = built.rfind(shown, 0, at)
            self.assertGreater(gate, -1, f"{words} is drawn under a condition")
            self.assertNotIn(")?(jsx(", built[gate + 1:at], f"{words}: the condition is its own")
            condition = built[built.rfind("jsx(Fragment,{},(", 0, gate):gate]       # this button's own condition
            self.assertRegex(condition, r'!\(+isTrue\([^?]*ui_running_rx_state_\?\.\["' + key.replace(".", r"\.")
                             + r'"\]\) \? [^:]*: \[\]\)\.length > 0\)',
                             f"{words} shows only while the tab's running mark is off: {condition}")

        async def steps(h):
            await _open(h, "/t1hu/calm")
            await h.set_fields(ui.State, ui_running={key: [""]}, _ui_boots={f"{key}|": "another-process"})
            await (await h.send(HuLetters, "send", only="")).wait_all()
            return dict((await h._state(ui.State)).ui_running), [getattr(r, "message", "") for r in h.results]

        running, told = _session(steps)
        self.assertEqual(SENT, [], "no letter sent a second time")
        self.assertEqual(running, {key: [""]}, "the other run's mark stays")
        self.assertTrue(any("is running" in one for one in told), f"told: {told}")

    # -- 1.1516 --------------------------------------------------------------------------------------------------------
    def test_06_1516_model_table_class_names_are_the_same_in_any_building_order(self):
        """
        Scenario 1.1516: a model table's state class name (S4-9)
        Given: two model tables of one model, filtered differently
        When: they are built in one order (one process), and in the other order (another process)
        Then: each table's state class has the same name both times; the two names differ
        """
        from lex.lex_app.reflex import data

        from reflex_base.registry import RegistrationContext

        def build(order):
            """One process: its own registry of states, its own table cache."""
            names = {}
            token = RegistrationContext.set(RegistrationContext.ensure_context().fork())
            try:
                with mock.patch.dict(data._STATE_CACHE, clear=True), mock.patch.dict(data.__dict__):
                    for which in order:
                        cls = data.table_state(UiRegionReport, columns=[{"field": "region", "label": "Region"}],
                                               filters={"region": f"t1hu-{which}"})
                        names[which] = cls.__name__
            finally:
                RegistrationContext.reset(token)
            return names

        first, second = build(["north", "south"]), build(["south", "north"])
        self.assertEqual(first, second, "the same table, the same name")
        self.assertNotEqual(first["north"], first["south"])

    # -- 1.1517 --------------------------------------------------------------------------------------------------------
    def test_07_1517_a_step_whose_fields_cannot_all_be_written_writes_none(self):
        """
        Scenario 1.1517: a job step's merge fails part way (S3-10)
        Given: a job whose step sets count = 5 and a private value larger than a person may keep
        When: it runs
        Then: the run fails; count is still 0 and no private value is kept: the step wrote nothing
        """
        async def steps(h):
            await _open(h, "/t1hu/calm")
            await (await h.send(HuSteps, "build")).wait_all()
            state = await h._state(HuSteps)
            return (await h.fields(HuSteps))["count"], private.peek(state, "_rows"), \
                dict((await h._state(ui.State)).ui_failed)

        with mock.patch.object(private, "per_user", return_value=64 * 1024):
            count, kept, failed = _session(steps)
        self.assertTrue(failed.get(runs.key_of(HuSteps.build)), "the run failed")
        self.assertEqual(count, 0, "the field was not written")
        self.assertEqual(kept, [], "nor the private value")

    # -- 1.1518 --------------------------------------------------------------------------------------------------------
    def test_08_1518_many_processes_are_warned_of_for_queues_and_reviews_too(self):
        """
        Scenario 1.1518: the start-up warning when several backend processes run (S3-6, S2-10e)
        Given: no workspace declared; a queue and a reviewed job declared
        When: lex.ui starts under two backend processes, then one
        Then: it warns once, naming the queues' rows and the review keys kept in one process; one process: nothing
        """
        with mock.patch.dict(workspace._DECLARED, clear=True), self.assertLogs("lex.lex_app.reflex.ui.workspace",
                                                                              "WARNING") as logged:
            self.assertTrue(workspace.warn_if_many_processes(workers=lambda: 2))
        text = "\n".join(logged.output)
        self.assertIn("queue", text)
        self.assertIn("review", text)
        with mock.patch.dict(workspace._DECLARED, clear=True):
            self.assertFalse(workspace.warn_if_many_processes(workers=lambda: 1))

    # -- 1.1519 --------------------------------------------------------------------------------------------------------
    def test_09_1519_process_memory_leaves_with_the_clock_and_sign_out(self):
        """
        Scenario 1.1519: a tab's lines and a queue's rows in process memory (S3-8)
        Given: a queue's rows kept for anna's tab; lines said in a tab
        When: anna signs out (lex.ui forgets her); and later the lex.ui clock runs past the idle time
        Then: her queue rows go at sign-out; the lines and another person's rows go with the clock; a queue whose run
              goes is never dropped
        """
        queues.put("tab-a", "anna", "Q.send", [{"id": 1}], "id")
        queues.put("tab-b", "bob", "Q.send", [{"id": 1}], "id")
        private.forget("anna")
        self.assertIsNone(queues.found("tab-a", "anna", "Q.send"), "her rows left with her")
        self.assertIsNotNone(queues.found("tab-b", "bob", "Q.send"))
        going = queues.put("tab-c", "carl", "Q.send", [{"id": 1}], "id", run=True)
        with runs._LOCK:
            runs._LINES["tab-x"] = {"K.h": [{"tone": "info", "text": "said"}]}
        later = private._now() + queues.IDLE_SECONDS + 1
        with mock.patch.object(private, "_now", return_value=later):
            queues.sweep()
            runs.sweep_lines()
        self.assertIsNone(queues.found("tab-b", "bob", "Q.send"), "idle rows left with the clock")
        self.assertIs(queues.found("tab-c", "carl", "Q.send"), going, "a run's rows stay")
        self.assertNotIn("tab-x", runs._LINES, "idle lines left with the clock")
