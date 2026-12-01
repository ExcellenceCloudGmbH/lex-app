"""lex.ui calculation pages: one run -- followed while it goes, then its result, its error, its log.

Intent: the same calculation page with ``?run=<key>`` is that run's page. While the run goes, the page
reads the record through lex-app's API, as the user, until its status settles -- the same whether
lex-app runs it in its own process (Celery off) or a worker runs it and reports when it ends (Celery
on), because the record's status is the truth either way. Then it shows the result written with the
model's own fields (``RegionReport.orders``), or the calculation's error in its own words, and the
run's log. A regression is a page that says "running" for ever, a result shown before the run ended,
a traceback shown to a user, or a run shown to someone the model does not let read it.

Cluster 1eg -- scenarios 1.985-1.990, 1.999, 1.1116. Type: E (the handlers run against lex-app's real views; 1.1116 U).
Covers: lex/lex_app/reflex/ui/pages/calculation.py (the run's view, the result with the model's
fields; the run view's ticker), lex/lex_app/reflex/ui/calculations.py (open, read again by the ticker; error_words,
newest_line). Since fix batch B7 (S3-5, S3-DC2) the view follows the run from the browser: its ticker sends
ui_refresh with the run view's own read (watch; fix round 1), which these tests send as the ticker would.
Run: python -m lex pytest lex/test_project/tests/init/test_1eg_ui_calculation_run.py -v
"""

from __future__ import annotations

import asyncio
import threading
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth.models import Group
from django.test import SimpleTestCase
from reflex.compiler.compiler import compile_page

from lex import ui
from lex.core.models.CalculationModel import CalculationModel
from lex.lex_app.reflex.ui import calculations, handlers, runs
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.test_project.tests._e2e_test_case import E2ETestCase
from lex.test_project.tests.init._ui_calc_aids import Session, settled
from lex.test_project.tests.init.models import UI_CALC_MODELS, UiRegionReport, UiRegionReportLine

pytestmark = pytest.mark.init

ROUTE = "/reports/regions"
CTX = Build(page="region_reports", route=ROUTE, requires=())      # a @ui.page without requires=


def region_reports(**changes):
    given = dict(title="Region report",
                 fields=[ui.field("region", required=True), ui.field("year", kind="year", required=True)],
                 result=[UiRegionReport.orders,
                         ui.fact("Revenue", UiRegionReport.revenue, kind="money"),
                         ui.text("{n} orders were read.", n=UiRegionReport.orders),
                         ui.section("Lines", ui.table(UiRegionReportLine, where={"report": UiRegionReport.id},
                                                      columns=["customer", ui.column("amount", kind="money")]))])
    given.update(changes)
    return ui.calculation(UiRegionReport, **given)


class TestCluster01eg_CalculationRun(E2ETestCase):
    """1.985-1.990, 1.999: the run's view; followed with Celery off and on; a failure; a run not the reader's;
    leaving; a reconnect."""

    e2e_models = UI_CALC_MODELS
    #: The live log is lex-app's own cache: a failed atomic run's log is kept from it.
    e2e_unpatch = {"store_message", "build_cache_key"}

    def setUp(self) -> None:
        super().setUp()
        UiRegionReport.gate, UiRegionReport.may_create, UiRegionReport.may_read = None, True, True
        self.addCleanup(self._release)
        self.page = region_reports()
        self.page.build(CTX)
        self.state = self.page.state
        handlers.register_page(ROUTE, *self.page.loads(), "")      # as @ui.page does when lex-app starts

    @staticmethod
    def _release() -> None:
        if UiRegionReport.gate is not None:
            UiRegionReport.gate.set()
        UiRegionReport.gate, UiRegionReport.may_create, UiRegionReport.may_read = None, True, True

    def _created(self, region: str = "north") -> UiRegionReport:
        response = self.client.post(self.url_create("uiregionreport"), data={"region": region, "year": 2026},
                                    format="json")
        self.assertEqual(response.status_code, 201, response.content)
        return UiRegionReport.objects.get(pk=response.data["id"])

    def _calculate(self, record: UiRegionReport) -> None:
        response = self.client.patch(self.url_detail("uiregionreport", record.pk, f"uiregionreport_{record.pk}_update_t"),
                                     data={"calculate": "true"}, format="json")
        self.assertEqual(response.status_code, 202, response.content)

    async def _fields(self, session) -> dict:
        return await session.harness.fields(self.state)

    async def _tick(self, session, **router) -> None:
        """The run view's ticker, once: the run view's read (watch) reads the run again (``ui_refresh`` with its id)."""
        from lex.lex_app.reflex.ui.state import State

        await (await session.harness.send(State, "ui_refresh", load=handlers.load_id(self.state.watch),
                                          **({"_router_data": router["at"]} if router else {}))).wait_all()

    async def _ticks_until(self, session, condition, failure: str, **router) -> None:
        """The ticker goes on while the run view shows, until ``condition`` holds."""
        async def ticked():
            await self._tick(session, **router)
            return await condition()

        await session.until(ticked, failure)

    # -- 1.985 ---------------------------------------------------------
    def test_1_985_the_runs_view_shows_the_model_fields_as_the_runs_values(self) -> None:
        """
        Scenario 1.985: the run's view, as declared.
        Given: a result written with the model's own fields -- alone, in a fact, in a sentence, and as
               the value a related table is narrowed by.
        When:  the page is built and compiled.
        Then:  it compiles; a field alone is a fact labelled as the model labels it; every field is the
               run's value (the state's run), never the model's descriptor; the view has the status
               badge, the progress whose ticker reads the run again (ui_refresh with the run view's read, only
               while the tab is visible) when it shows, the error, and the log; a field of another model is
               refused, saying how to show records of another model.
        """
        _, module = compile_page(ROUTE, self.page.build(CTX))
        text = str(self.page.build(CTX))
        self.assertIn('"Orders"', text, "a field alone is a fact labelled with the model's verbose name")
        self.assertIn('"Revenue"', text)
        self.assertIn(".run", module, "the result reads the run's values")
        self.assertNotIn("DeferredAttribute", module, "no model descriptor reaches the page")
        self.assertIn("rfds-progress-bar", module, "the progress of a run that goes")
        self.assertIn('"Done"', text, "the status badge words a run's status")
        self.assertIn("ui_refresh", module, "the progress part reads the run again while it shows")
        self.assertIn(handlers.load_id(self.state.watch), module, "with the run view's own read")
        self.assertIn("visibilityState", module, "only while the tab is visible")
        self.assertIn('"Log"', text, "the run's log")
        with self.assertRaises(PageError) as other:
            region_reports(result=[Group.name]).build(CTX)
        self.assertIn("`Group.name` is a field of Group; this page is about UiRegionReport", str(other.exception))
        self.assertIn("ui.table(Group", str(other.exception))

    # -- 1.986 ---------------------------------------------------------
    def test_1_986_a_run_in_lex_apps_process_is_followed_until_it_ends(self) -> None:
        """
        Scenario 1.986: following a run with Celery off.
        Given: a run started through lex-app and held open inside calculate(), in lex-app's process.
        When:  the run's address is opened and the run view's ticker reads it; then the run is let go.
        Then:  while it is held the page says IN_PROGRESS and its progress line is the newest line the run
               logged, or none (the bar says "Running"); nothing runs on the server for the view; once it
               ended the page holds SUCCESS, the run's values (orders 3, the revenue) and its log; the run's
               name heads it.
        """
        UiRegionReport.gate = threading.Event()
        record = self._created()
        self._calculate(record)

        async def scenario():
            async with Session(self.client) as session:
                await session.visit(f"{ROUTE}?run={record.pk}")
                opened = await self._fields(session)
                await self._tick(session)
                during = await self._fields(session)
                UiRegionReport.gate.set()

                async def ended():
                    return (await self._fields(session))["run_status"] != "IN_PROGRESS"

                await self._ticks_until(session, ended, "the page never saw the run end")
                return opened, during, await self._fields(session)

        opened, during, after = asyncio.run(scenario())
        self.assertEqual((opened["run_id"], opened["run_status"]), (str(record.pk), "IN_PROGRESS"),
                         "the run's address opens that run, running")
        self.assertEqual(opened["run_name"], "north 2026", "the run is named as lex-app names the record")
        self.assertEqual(during["run_status"], "IN_PROGRESS", "read again while held")
        self.assertIn(during["run_note"], ("", "Reading the orders of north."), "the run's own reporting, or none")
        self.assertEqual(during["ui_running"], {}, "nothing runs on the server for the view")
        self.assertEqual(after["run_status"], "SUCCESS", "followed until it settled")
        self.assertEqual((after["run"]["orders"], after["run"]["revenue"]), (3, "1250.50"), "the run's values")
        self.assertTrue(any("Reading the orders of north." in entry for entry in after["run_log"]), "and its log")
        self.assertEqual(after["ui_running"], {}, "nothing left running")

    # -- 1.987 ---------------------------------------------------------
    def test_1_987_a_run_on_a_worker_is_followed_until_the_worker_reports(self) -> None:
        """
        Scenario 1.987: following a run with Celery on.
        Given: Celery in use; the run is handed to a worker (recorded), so it stays IN_PROGRESS.
        When:  the run's view reads it for a while (its ticker); then the worker runs it and reports, as
               lex-app's worker does (its task's success callback writes SUCCESS).
        Then:  meanwhile the page still says IN_PROGRESS, nothing ran in the API's process and nothing runs on
               the server for the view; after the report the page holds SUCCESS and what the worker computed.
        """
        from lex.lex_app.celery_tasks import calc_and_save

        record = self._created("south")
        with patch.object(UiRegionReport, "should_use_celery", return_value=True), \
                patch.object(UiRegionReport, "dispatch_calculation_task", return_value=MagicMock(id="task-1")) as worker:
            self._calculate(record)
            self.assertTrue(_waited(lambda: worker.called), "the run was handed to a worker")

        def the_worker_runs_and_reports() -> None:
            on_worker = UiRegionReport.objects.get(pk=record.pk)
            on_worker.calculate()
            on_worker.save(skip_hooks=True)
            calc_and_save.on_success(None, "task-1", ([on_worker],), {})

        async def scenario():
            async with Session(self.client) as session:
                await session.visit(f"{ROUTE}?run={record.pk}")
                await self._tick(session)
                await self._tick(session)
                meanwhile = await self._fields(session)
                await asyncio.to_thread(the_worker_runs_and_reports)

                async def ended():
                    return (await self._fields(session))["run_status"] != "IN_PROGRESS"

                await self._ticks_until(session, ended, "the page never saw the worker's report")
                return meanwhile, await self._fields(session)

        meanwhile, after = asyncio.run(scenario())
        self.assertEqual(meanwhile["run_status"], "IN_PROGRESS", "the worker has not reported: still running")
        self.assertEqual(meanwhile["ui_running"], {}, "followed from the browser: nothing runs on the server")
        self.assertEqual(after["run_status"], "SUCCESS", "the worker's report is what the page shows")
        self.assertEqual(after["run"]["orders"], 3, "with what the worker computed")

    # -- 1.988 ---------------------------------------------------------
    def test_1_988_a_failed_run_shows_its_error_in_its_own_words(self) -> None:
        """
        Scenario 1.988: a run that fails.
        Given: a run whose calculate() raises "There is no region called nowhere.".
        When:  it has ended and its address is opened.
        Then:  the page holds ERROR and the error in the calculation's own words, without the
               traceback lex-app stored after it; the failed run's log is kept and shown.
        """
        record = self._created("nowhere")
        self._calculate(record)
        self.assertEqual(settled(record), CalculationModel.ERROR)
        self.assertIn("Traceback", record.calculation_error_message, "lex-app keeps the traceback")

        async def scenario():
            async with Session(self.client) as session:
                await session.visit(f"{ROUTE}?run={record.pk}")
                return await self._fields(session)

        fields = asyncio.run(scenario())
        self.assertEqual(fields["run_status"], "ERROR")
        self.assertEqual(fields["run_error"], "There is no region called nowhere.", "its own words, no traceback")
        self.assertTrue(fields["run_log"], "the failed run's log is shown")
        self.assertEqual(calculations.error_words("Boom\n\nTraceback (most recent call last):\n  x"), "Boom")
        self.assertEqual(calculations.error_words(""), "")

    # -- 1.989 ---------------------------------------------------------
    def test_1_989_a_run_the_reader_may_not_read_is_no_run_to_them(self) -> None:
        """
        Scenario 1.989: the run's address, opened by a reader the model refuses, or for nothing.
        Given: a finished run; then a model whose permission_read refuses the reader.
        When:  its address is opened; and the address of a key that is no run.
        Then:  nothing of the run reaches the page, and the reader gets the error page saying there is
               no such run -- lex-app answers a record the reader may not read as one that does not
               exist, and the page does not tell them otherwise; a key that is no run says the same.
        """
        record = self._created()
        self._calculate(record)
        settled(record)
        UiRegionReport.may_read = False

        async def scenario(url):
            from lex.lex_app.reflex.ui.state import State

            async with Session(self.client) as session:
                await session.visit(url)
                return await self._fields(session), await session.harness.fields(State)

        refused, refused_base = asyncio.run(scenario(f"{ROUTE}?run={record.pk}"))
        self.assertEqual((refused["run"], refused["run_status"]), ({}, ""), "nothing of the run reaches the page")
        self.assertEqual(refused_base["ui_error"].get("message"), f"There is no run {record.pk}.",
                         f"the error page: {refused_base['ui_error']}")
        UiRegionReport.may_read = True
        _, missing_base = asyncio.run(scenario(f"{ROUTE}?run=999999"))
        self.assertEqual(missing_base["ui_error"].get("message"), "There is no run 999999.")

    # -- 1.990 ---------------------------------------------------------
    def test_1_990_leaving_stops_the_watching_never_the_run(self) -> None:
        """
        Scenario 1.990: the user leaves a running run's page.
        Given: a run held open in lex-app's process, read by the run view's ticker.
        When:  the user opens another page (the ticker goes with the view); then the run is let go.
        Then:  nothing is left running for the tab, and the run itself still ends in SUCCESS: watching is
               the page's, the run is lex-app's.
        """
        UiRegionReport.gate = threading.Event()
        record = self._created()
        self._calculate(record)

        async def scenario():
            async with Session(self.client) as session:
                await session.visit(f"{ROUTE}?run={record.pk}")
                await self._tick(session)
                watching = await self._fields(session)
                await session.visit("/elsewhere")
                return watching, await self._fields(session)

        watching, after = asyncio.run(scenario())
        self.assertEqual(watching["run_status"], "IN_PROGRESS")
        self.assertEqual((watching["ui_running"], after["ui_running"]), ({}, {}), "nothing runs for the tab")
        UiRegionReport.gate.set()
        self.assertEqual(settled(record), CalculationModel.SUCCESS, "the run went on and ended")


    # -- 1.999 ---------------------------------------------------------
    def test_1_999_a_reconnect_keeps_following_the_run_and_does_not_open_the_page_again(self) -> None:
        """
        Scenario 1.999: the socket drops while a run is followed (merge of the calculation page with the
        review's same visit and the frame's opened=).
        Given: ui.frame(opened=) recording each opening; a run held open in lex-app's process; its
               address opened and read by the run view's ticker.
        When:  the socket drops and Reflex reconnects on the same address (``hydrate`` and ``on_load``
               again, on a new connection): the page's load runs again and the ticker, mounted again,
               goes on; then the run is let go.
        Then:  the reconnect is the same visit; the load read the run again; the page was opened once;
               the ticker reads the run to its end, SUCCESS; nothing ran on the server for the view.
        """
        import reflex as rx

        from lex.lex_app.reflex.ui.pages import frame
        from lex.lex_app.reflex.ui.state import State

        opened: list = []
        unframed = patch.object(frame, "_FRAME", None)
        unframed.start()
        self.addCleanup(unframed.stop)
        ui.frame(opened=lambda user, page: opened.append(page.address))
        UiRegionReport.gate = threading.Event()
        record = self._created()
        self._calculate(record)
        url = f"{ROUTE}?run={record.pk}"

        def at(sid: str) -> dict:
            return {"pathname": ROUTE, "asPath": url, "query": {"run": str(record.pk)}, "sid": sid}

        async def scenario():
            async with Session(self.client) as session:
                harness, key = session.harness, runs.key_of(self.state.open)

                async def connect(sid: str) -> None:
                    await (await harness.send(rx.State, "hydrate", _router_data=at(sid)))
                    await (await harness.send(State, "ui_open", page=ROUTE, _router_data=at(sid)))

                    async def loaded():
                        return (await harness.fields(State))["ui_loaded"].get(key)

                    await session.until(loaded, "the page's load never finished")

                await connect("socket-1")
                visit = (await harness.fields(State))["ui_visit"]
                await self._tick(session, at=at("socket-1"))
                await session.until(lambda: opened, "the page was never opened")
                await harness.set_fields(self.state, run_name="")              # what the load reads again
                await connect("socket-2")
                await self._tick(session, at=at("socket-2"))
                during = await self._fields(session)
                during["ui_visit"] = (await harness.fields(State))["ui_visit"]
                UiRegionReport.gate.set()

                async def ended():
                    return (await self._fields(session))["run_status"] != "IN_PROGRESS"

                await self._ticks_until(session, ended, "the page never saw the run end", at=at("socket-2"))
                return visit, during, await self._fields(session)

        visit, during, after = asyncio.run(scenario())
        self.assertEqual(during["ui_visit"], visit, "the reconnect is the same visit")
        self.assertEqual((during["run_status"], during["run_name"]), ("IN_PROGRESS", "north 2026"),
                         "the load read the run again")
        self.assertEqual(opened, [url], "the page was opened once")
        self.assertEqual(after["run_status"], "SUCCESS", "followed until it settled")
        self.assertEqual((during["ui_running"], after["ui_running"]), ({}, {}), "nothing ran on the server for it")


def _waited(condition, seconds: float = 10) -> bool:
    import time

    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False



class SlowRunApi:
    """lex-app's API as a page reading a run sees it: running for ten readings, then done."""

    def __init__(self):
        self.reads, self.logs = 0, 0

    def get(self, model, key):
        self.reads += 1
        status = "IN_PROGRESS" if self.reads <= 10 else "SUCCESS"
        return {"id": int(key), "is_calculated": status, "short_description": "north 2026"}

    def log(self, model, key):
        self.logs += 1
        return [f"## Step {self.reads}"]


class TestCluster01eg_FollowReadsTheLog(SimpleTestCase):
    """1.1116: the run view's ticks read its record each time and its log every few times."""

    # -- 1.1116 --------------------------------------------------------
    def test_1_1116_following_a_run_reads_its_log_every_few_readings(self) -> None:
        """
        Scenario 1.1116: a run read for ten readings (review 2, minor: the log is the heavier read).
        Given: the page's state; a run that is IN_PROGRESS for ten readings of its record, then SUCCESS.
        When:  its address is opened, then the run view's ticker ticks ten times (ui_refresh with the
               run view's read).
        Then:  the record is read each time; the log, for the line the progress shows, every
               calculations.LOG_EVERY readings, and once more when the run has ended; the line shown is
               the newest read.
        """
        from lex.lex_app.reflex.ui import testing
        from lex.lex_app.reflex.ui.state import State

        page = region_reports()
        page.build(CTX)
        handlers.register_page(ROUTE, *page.loads(), "")
        api = SlowRunApi()
        url = f"{ROUTE}?run=7"

        async def scenario():
            async with testing.Harness(api=api, params={"run": "7"}) as h:
                await h.open_tab(url)
                await (await h.send(State, "ui_open", page=ROUTE)).wait_all()
                notes = []
                for _ in range(10):
                    notes.append((await h.fields(page.state))["run_note"])
                    await (await h.send(State, "ui_refresh", load=handlers.load_id(page.state.watch))).wait_all()
                return notes, await h.fields(page.state)

        notes, fields = asyncio.run(scenario())
        self.assertEqual(api.reads, 11, "the record, each reading")
        every = calculations.LOG_EVERY
        self.assertGreater(every, 1)
        self.assertEqual(api.logs, -(-10 // every) + 1, "the log every few readings, and at the end")
        self.assertEqual(fields["run_log"], ["## Step 11"])
        self.assertEqual(notes[-1], "Step 10", "the newest line read, its Markdown marks taken off")
