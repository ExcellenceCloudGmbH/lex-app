"""lex.ui final review, fix batch B12: the Minor findings parked by the earlier batches' reviews, and server checks
that only a mutation would have found unpinned.

Intent: a tab's reconnect learns what was added off the event loop, so other tabs never wait for a page build. A
dialog's check decides in its own body: one that hands on to another handler and then refuses keeps the dialog
closed in its own words, and the handler it handed to never runs. A stop_on_leave job started in a new visit shows
why nothing starts yet -- it is marked running and its progress says "Waiting for the last run to stop" -- while the
last visit's run stops. The working copies a job of a process that ended held are no reason to keep a left page's
data: the tab's next page open resets it. A record whose key is only dots ("." or "..") is still asked for by its
key, never by another route; DRF's `format` and `api_key` are lex-app's own, never a filter. A private value is read
only by the copy of the state that wrote it; a file planted in a staged file's place (a link) is never served; a tab
never follows its own run; a grant on one model never meets another model's `requires=`; a file dropped for an
earlier visit of the same page is never staged. A test reads the router as the app writes it (`/index`, `/404`, the
route's values in the params, `x_y` for `x-y`) and its arguments as a browser sends them (NaN as None). A handler
taking values before a `/` is refused a button; a plain table is never drawn while another build has RFDS's builder
swapped. A regression blocks every tab while a page is learned, runs a handler a refused check handed on, leaves a
person pressing a button that does nothing for ten seconds, keeps personal data stored until it expires, reaches the
wrong route, serves a file outside the area, lets a grant on one model read another, or passes a test that fails in
the app.
Cluster 1ie -- scenarios 1.1608-1.1622. Type: I (Reflex's event processor through ui.testing.Harness), E (lex-app's
views in-process: 1.1612, 1.1613) and U (the download routes: 1.1615; builds: 1.1620, 1.1621).
Covers: lex/lex_app/reflex/ui/pages/declare.py (learn_again), lex/lex_app/reflex/ui/handlers.py (run_check,
_older_visits_stopped, the job's wind-up), lex/lex_app/reflex/ui/runs.py (held, drop_held, sweep, WAITING),
lex/lex_app/reflex/ui/state.py (ui_open, ui_after_job), lex/lex_app/reflex/ui/leave.py (_job_running),
lex/lex_app/reflex/ui/context.py (_draft_of), lex/lex_app/reflex/data.py (_key, control_params),
lex/lex_app/reflex/ui/private.py (peek), lex/lex_app/reflex/ui/workspace.py (serve, serve_preview),
lex/lex_app/reflex/ui/follow.py (running_elsewhere, start), lex/lex_app/reflex/ui/guard.py (granted),
lex/lex_app/reflex/ui/uploads.py (receive's visit check), lex/lex_app/reflex/ui/testing.py (_route_of,
_route_values, _router_data, _as_browser_sends), lex/lex_app/reflex/ui/pages/vocab.py (Button.takes_values),
lex/lex_app/reflex/ui/pages/table_parts.py (data_table).
Run: python -m lex pytest lex/test_project/tests/init/test_1ie_ui_parked_minor_fixes.py -v
"""

from __future__ import annotations

import asyncio
import contextvars
import os
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from django.contrib.auth.models import Group, Permission
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import follow, private, queues, review, runs, testing, workspace
from lex.lex_app.reflex.ui.pages import declare
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State
from lex.test_project.tests._e2e_test_case import E2ETestCase
from lex.test_project.tests.init.models import UI_FUND_MODELS
from lex.test_project.tests.init.test_1hm_ui_server_checks import DONE, _Backend, _toasts
from lex.test_project.tests.init.test_1hu_ui_long_work_lifecycle import _finalize_only, _open, _session, _until
from lex.test_project.tests.init.test_1hw_ui_data_layer_and_checks import _BookReader

pytestmark = pytest.mark.init

GATE = threading.Event()
STARTS: list = []
HANDED: list = []
SMALL = ui.workspace("b12-small", max_mb=1)


class B12Watch(ui.State):
    """A stop_on_leave job that waits between its yields."""

    @ui.job(stop_on_leave=True)
    def watch(self):
        STARTS.append(1)
        yield ui.progress(0, "watching")
        GATE.wait(5)
        yield ui.progress(0, "still watching")


class B12Shown(ui.State):
    """Another state a job writes through self.state(...)."""

    text: str = ""


class B12Writer(ui.State):
    """A job writing B12Shown, then waiting."""

    @ui.job
    def run(self):
        self.state(B12Shown).text = "first"
        yield ui.progress(0.5, "Half")
        GATE.wait(5)


class B12Export(ui.State):
    """A job, and a page load that follows it when it runs in the person's other tab."""

    note: str = ""

    @ui.job
    def export(self):
        yield ui.progress(0.5, "Half")
        GATE.wait(5)

    @ui.load
    def opened(self):
        self.note = "open"
        return ui.follow(B12Export.export)


class B12Calm(ui.State):
    words: str = ""


class B12Secret(ui.State):
    """A private value, written twice; the stamps of the state as a copy stored before the second write held them."""

    note: str = ""
    stamps: dict = {}
    _found: dict = ui.private()

    @ui.action
    def keep(self, name: str):
        self._found = {"name": name}

    @ui.action
    def read_found(self):
        self.note = str(self._found.get("name", "-"))

    @ui.custom
    def copy_stamps(self):
        self.stamps = dict(self._ui_private)

    @ui.custom
    def stored_copy(self):
        """The tab's state as a copy stored before the second write holds it (another process wrote it since)."""
        self._ui_private = dict(self.stamps)


class B12Groups(ui.State):
    count: int = 0

    @ui.action(requires=ui.read(Group))
    def count_groups(self):
        self.count = 1


class B12Rules(ui.State):
    """The shared rule a check hands on to: it records that it ran."""

    @ui.action
    def note_it(self, key: int):
        HANDED.append(key)


class B12Ledger(ui.State):
    """A dialog whose check hands on, then refuses."""

    @ui.action
    def check_edit(self, key: int):
        yield B12Rules.note_it(key)
        raise ui.Refuse("The ledger is closed.")

    @ui.action
    def set_amount(self, key: int, values):
        DONE.append(("amount", key, values["amount"]))


AMOUNT = ui.dialog("Change the amount", fields=[ui.field("amount", kind="number", required=True)],
                   submit=B12Ledger.set_amount, check=B12Ledger.check_edit)


def ledger_home():
    return ui.record(title="Ledger", sections=[ui.section("Entry", ui.button("Change the amount", 7, opens=AMOUNT))])


def _watch_page():
    return ui.record(title="Watch", sections=[ui.section("Watch", ui.button("Watch", B12Watch.watch))])


def _writer_page():
    return ui.record(title="Writer", sections=[ui.section("Writer", ui.text(B12Shown.text),
                                                          ui.button("Run", B12Writer.run))])


def _calm_page():
    return ui.record(title="Calm", sections=[ui.section("Calm", ui.text(B12Calm.words))])


def _export_page():
    return ui.record(title="Export", load=B12Export.opened, sections=[
        ui.section("Export", ui.text(B12Export.note), ui.button("Export", B12Export.export))])


ROUTES = {"/b12/watch": _watch_page, "/b12/writer": _writer_page, "/b12/calm": _calm_page,
          "/b12/calm-again": _calm_page, "/b12/export": _export_page}


class TestCluster01ie_Lifecycle(SimpleTestCase):
    """1.1608, 1.1610, 1.1611, 1.1614, 1.1616, 1.1617: through ui.testing.Harness."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for route, fn in ROUTES.items():
            page = (lambda made: (lambda: made()))(fn)
            page.__name__ = "b12_" + route.rsplit("/", 1)[-1].replace("-", "_")
            declare.page(route)(page)
        _finalize_only(ROUTES)

    def setUp(self):
        GATE.clear()
        self.addCleanup(GATE.set)
        STARTS.clear()
        private.clear()
        workspace.clear()
        follow.clear()
        queues.clear()

    # -- 1.1608 --------------------------------------------------------------------------------------------------------
    def test_01_1608_a_reconnect_learns_off_the_event_loop(self):
        """
        Scenario 1.1608: a tab's socket reconnects on the page it shows (review B2's gap)
        Given: the calm page open
        When: the socket reconnects (same address, a new connection) and ui_open runs again
        Then: what was added since the start is learned once, on a worker thread: not on the event loop that serves
              every tab
        """
        seen: list = []

        def learn_all(*args, **kwargs):
            try:
                asyncio.get_running_loop()
                seen.append("on the loop")
            except RuntimeError:
                seen.append("off the loop")

        async def steps(h):
            await _open(h, "/b12/calm", sid="s1")
            with mock.patch.object(declare, "learn_all", learn_all):
                await _open(h, "/b12/calm", sid="s2")

        _session(steps)
        self.assertEqual(seen, ["off the loop"])

    # -- 1.1610 --------------------------------------------------------------------------------------------------------
    def test_02_1610_a_new_visits_start_says_it_waits_for_the_last_run(self):
        """
        Scenario 1.1610: a stop_on_leave start in a new visit while the last visit's run still goes (review B7, n-1)
        Given: the watch page at ?run=1, its job waiting before its next yield
        When: ?run=2 is opened and the job started again; then the old run is let reach its yield
        Then: while it waits, the job is marked running and its progress says it waits for the last run to stop
              (runs.WAITING, which the bar says in words), and the browser is sent so; once the old run stopped the
              new one runs, and nothing is left running or waiting
        """
        key = runs.key_of(B12Watch.watch)

        async def steps(h):
            await _open(h, "/b12/watch?run=1")
            first = await h.send(B12Watch, "watch")

            async def going():
                return bool(dict((await h._state(ui.State)).ui_running).get(key))

            await _until(going, "the first run")
            await _open(h, "/b12/watch?run=2")
            h.sent.clear()
            second = await h.send(B12Watch, "watch")

            async def waiting():
                return dict((await h._state(ui.State)).ui_progress_message).get(key) == runs.WAITING

            await _until(waiting, "the wait shown")
            marks = list(dict((await h._state(ui.State)).ui_running).get(key, []))
            told = [dict(one.fields).get("ui_progress_message", {}).get(key) for one in h.sent]
            GATE.set()
            await first.wait_all()
            await second.wait_all()
            base = await h._state(ui.State)
            return marks, told, len(STARTS), dict(base.ui_running), dict(base.ui_progress_message).get(key)

        marks, told, starts, running, message = _session(steps)
        self.assertEqual(len(marks), 2, "the old run's mark and the waiting start's")
        self.assertIn(runs.WAITING, told, "the browser is told it waits")
        self.assertEqual(starts, 2)
        self.assertEqual(running, {})
        self.assertNotEqual(message, runs.WAITING)

    # -- 1.1611 --------------------------------------------------------------------------------------------------------
    def test_03_1611_a_dead_processs_working_copy_does_not_hold_a_left_pages_reset(self):
        """
        Scenario 1.1611: the process that ran a job ended (review B7, n-2)
        Given: the writer page; its job wrote "first" into B12Shown through self.state(...) and waits; the person
               opened another page (the reset of B12Shown waits for the job)
        When: the backend process is another one now (the one that ran the job ended) and the person opens a page
        Then: the dead process's working copy no longer holds the reset: B12Shown is reset at that page open
        """
        key = runs.key_of(B12Writer.run)

        async def steps(h):
            await _open(h, "/b12/writer")
            job = await h.send(B12Writer, "run")

            async def wrote():
                return (await h.fields(B12Shown))["text"] == "first" and \
                    bool(dict((await h._state(ui.State)).ui_running).get(key))

            await _until(wrote, "the job's first write")
            await _open(h, "/b12/calm")
            held = (await h.fields(B12Shown))["text"]
            with mock.patch.object(runs, "BOOT", "a-process-started-after"):
                await _open(h, "/b12/calm-again")
                after = (await h.fields(B12Shown))["text"]
            GATE.set()
            await job.wait_all()
            return held, after

        held, after = _session(steps)
        self.assertEqual(held, "first", "the reset waits while the job runs")
        self.assertEqual(after, "", "reset at the next page open once its process is gone")

    # -- 1.1614 --------------------------------------------------------------------------------------------------------
    def test_04_1614_a_private_value_is_read_only_by_the_copy_that_wrote_it(self):
        """
        Scenario 1.1614: the private stamp (S9-11, M3)
        Given: a private value written as "Ada", then as "Bea"
        When: the tab's state is a copy stored before the second write (another process wrote it since) and a
              handler reads the value; then the copy that wrote "Bea" reads it
        Then: the older copy is told the value is gone -- never shown "Bea", written for another copy; the writing
              copy reads "Bea"
        """
        async def steps(h):
            await h.open_tab()
            await (await h.send(B12Secret, "keep", name="Ada")).wait_all()
            await (await h.send(B12Secret, "copy_stamps")).wait_all()
            await (await h.send(B12Secret, "keep", name="Bea")).wait_all()
            await (await h.send(B12Secret, "read_found")).wait_all()
            fresh = (await h.fields(B12Secret))["note"]
            await (await h.send(B12Secret, "stored_copy")).wait_all()
            h.outcomes.clear()
            await (await h.send(B12Secret, "read_found")).wait_all()
            return fresh, (await h.fields(B12Secret))["note"], [one.message for one in h.outcomes]

        async def scenario():
            async with testing.Harness(user="anna") as h:
                return await steps(h)

        fresh, stale, said = asyncio.run(scenario())
        self.assertEqual(fresh, "Bea")
        self.assertEqual(stale, "Bea", "the handler was refused: nothing it would write was kept")
        self.assertIn("This is no longer available: it is kept only for a while. Start again.", said)

    # -- 1.1616 --------------------------------------------------------------------------------------------------------
    def test_05_1616_a_tab_never_follows_its_own_run(self):
        """
        Scenario 1.1616: ui.follow in the tab that runs the job (S9-11, FO2)
        Given: anna's export page, whose load follows her export when it runs in another tab
        When: the export runs in this very tab and the page opens there; then it runs in her other tab and the page
              opens in this one
        Then: this tab follows nothing for its own run (one running mark: its own); it follows the other tab's run
        """
        key = runs.key_of(B12Export.export)

        async def steps(h):
            await _open(h, "/b12/calm")
            own = await h.send(B12Export, "export")

            async def going():
                return bool(dict((await h._state(ui.State)).ui_running).get(key))

            await _until(going, "the run in this tab")
            await _open(h, "/b12/export")
            base = await h._state(ui.State)
            mine = (list(base.ui_following), list(dict(base.ui_running).get(key, [])))
            GATE.set()
            await own.wait_all()
            GATE.clear()
            other = h.tab()
            await other.open_tab("/b12/calm")
            theirs = await other.send(B12Export, "export")
            await _until(lambda: bool(follow.running_elsewhere("anna", key, h.token)), "the run in the other tab")
            await _open(h, "/b12/calm-again")
            await _open(h, "/b12/export")
            following = list((await h._state(ui.State)).ui_following)
            GATE.set()
            await theirs.wait_all()
            return mine, following

        (followed, marks), following = _session(steps)
        self.assertEqual(followed, [], "its own run is not followed")
        self.assertEqual(len(marks), 1, "its own run's mark only")
        self.assertEqual(following, [key], "the other tab's run is followed")

    # -- 1.1617 --------------------------------------------------------------------------------------------------------
    def test_06_1617_a_grant_on_one_model_never_meets_anothers_requires(self):
        """
        Scenario 1.1617: requires=ui.read(Group) (S9-11, M2)
        Given: a handler that requires reading groups
        When: it runs for a person granted read on permissions only; on groups with another scope; on groups
        Then: the first two are denied and the body never runs; the third runs
        """
        for grants, runs_it in (([(Permission, "read")], False), ([(Group, "edit")], False), ([(Group, "read")], True)):
            with self.subTest(grants=grants):
                ran = testing.run(B12Groups, "count_groups", grants=grants)
                self.assertEqual(ran.fields["count"], 1 if runs_it else 0)
                if not runs_it:
                    self.assertTrue(any(one.kind == "denied" for one in ran.outcomes), ran.outcomes)


class TestCluster01ie_DialogCheck(_Backend):
    """1.1609: a dialog's check that hands on, then refuses, in a production backend."""

    def setUp(self):
        super().setUp()
        HANDED.clear()
        review.guard(B12Ledger.set_amount, "dialog", B12Ledger.check_edit)

    # -- 1.1609 --------------------------------------------------------------------------------------------------------
    def test_01_1609_a_check_that_hands_on_and_then_refuses_runs_nothing_it_handed_on(self):
        """
        Scenario 1.1609: a dialog's check yields another state's handler, then raises ui.Refuse (review B3, N4)
        Given: main()'s Amount dialog, whose check hands on to B12Rules.note_it(key) and then refuses
        When: the app starts and Amount is pressed
        Then: the dialog stays closed with the check's own words; the handed-on handler never runs; nothing is saved
        """
        amount, = self._compiled(ui.dashboard(ledger_home), AMOUNT)
        self._start(structure=SimpleNamespace(main=ui.dashboard(ledger_home), __name__="b12_structure"))

        async def steps_of(h):
            await (await h.send(State, "ui_dialog", dialog=amount, args=[7])).wait_all()
            await asyncio.sleep(0.05)              # a handed-on event would be the next one: give it its turn
            return (await h._state(State)).ui_asking

        h, opened = self._session(steps_of)
        self.assertEqual(opened, "", "the check refused")
        self.assertIn(("The ledger is closed.", "warning"), _toasts(h))
        self.assertEqual(HANDED, [], "the handler it handed on to never ran")
        self.assertEqual(DONE, [])


class TestCluster01ie_KeysAndParameters(E2ETestCase):
    """1.1612-1.1613: what reaches lex-app's API."""

    e2e_models = UI_FUND_MODELS

    def setUp(self) -> None:
        super().setUp()
        private.clear()

    # -- 1.1612 --------------------------------------------------------------------------------------------------------
    def test_1_1612_a_key_of_dots_is_asked_for_by_its_key(self) -> None:
        """
        Scenario 1.1612: a record's key "." or ".." (review B8, R1)
        Given: a handler that reads, renames and deletes the book whose key it is given
        When: it runs with "." and ".." as the key
        Then: each request's path ends in the key with its dots written %2E -- no dot segment an HTTP client would
              remove, so the request reaches the record's own route; nothing is found, and nothing fails
        """
        for key in (".", ".."):
            api = testing.lex_api(self.client)
            for handler in ("peek", "rename", "drop"):
                with self.subTest(key=key, handler=handler):
                    ran = testing.run(_BookReader, handler, user="e2e_user", api=api, key=key)
                    self.assertTrue(ran.outcomes and ran.outcomes[-1].kind in ("denied", "missing", "refused"),
                                    f"not found, never a failure: {ran.outcomes}")
            for method, path in api.calls:
                self.assertTrue(path.endswith("/one/" + key.replace(".", "%2E")), f"{method} {path}")

    # -- 1.1613 --------------------------------------------------------------------------------------------------------
    def test_1_1613_format_and_api_key_are_never_a_filter(self) -> None:
        """
        Scenario 1.1613: DRF's format and api_key among a handler's filters (review B8, N1)
        Given: a handler listing the books with the filters it is given
        When: it runs with {"format": "json"} and {"api_key": "x"}
        Then: each fails before a request is made, the log saying the parameter is lex-app's own
        """
        api = testing.lex_api(self.client)
        for filters in ({"format": "json"}, {"api_key": "x"}, {"format!": "json"}):
            with self.subTest(filters=filters), \
                    self.assertLogs("lex.lex_app.reflex.ui.handlers", level="ERROR") as logged:
                ran = testing.run(_BookReader, "lookup", user="e2e_user", api=api, filters=filters)
                self.assertEqual(ran.fields["seen"], [])
                self.assertTrue(any(o.kind == "error" for o in ran.outcomes))
                why = " ".join(str(r.exc_info[1]) for r in logged.records if r.exc_info)
                self.assertIn("lex-app's own", why)
        self.assertEqual(api.calls, [], "nothing reached the API")


class TestCluster01ie_PlantedLinks(SimpleTestCase):
    """1.1615: a file planted in a staged file's place."""

    def setUp(self):
        workspace.clear()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        target = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(Path(folder.name) / "ws")})
        target.start()
        self.addCleanup(target.stop)
        self.outside = Path(folder.name) / "outside.pdf"
        self.outside.write_bytes(b"%PDF-1.7 not anna's")

    # -- 1.1615 --------------------------------------------------------------------------------------------------------
    def test_1_1615_a_link_planted_in_a_staged_files_place_is_never_served(self):
        """
        Scenario 1.1615: the staged file is replaced by a symbolic link to a file outside the area (S9-11, W4/W7)
        Given: anna's staged PDF with a download link and a preview address
        When: the file is replaced by a link to another file, and each route answers anna
        Then: each answers 404 with an empty body: the other file is never sent; with the file itself, 200
        """
        area = workspace.reach_for(SMALL, tab="t1", owner="anna")

        async def who(_request):
            return "anna"

        async def answer(path, plant):
            handle = area.stage_file("report.pdf", b"%PDF-1.7 report")
            link = workspace.issue_link(handle) if path == "link" else \
                f"{workspace.PREVIEW_PREFIX}{area.ident}/{handle.key}"
            if plant:
                staged = area.path_of(handle)
                os.unlink(staged)
                os.symlink(self.outside, staged)
            scope = {"type": "http", "method": "GET", "path": link, "headers": [], "query_string": b"",
                     "asgi": {"version": "3.0", "spec_version": "2.4"}}
            serve = workspace.serve if path == "link" else workspace.serve_preview
            response = await serve(scope, principal=who)
            sent = []

            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(message):
                sent.append(message)

            await response(scope, receive, send)
            start = next(m for m in sent if m["type"] == "http.response.start")
            return start["status"], b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")

        async def scenario():
            return {(path, plant): await answer(path, plant) for path in ("link", "preview") for plant in (False, True)}

        out = asyncio.run(scenario())
        for path in ("link", "preview"):
            with self.subTest(path=path):
                self.assertEqual(out[path, False][0], 200)
                self.assertEqual(out[path, True], (404, b""))


# -- the B11 review's harness and build findings (m-1, n-1, n-2, n-5; m-3's visit check) ---------------------------


class B12Router(ui.State):
    """What a handler reads of the page it runs on, and what it was sent."""

    path: str = ""
    seen_params: dict = {}
    got: str = ""

    @ui.action
    def look(self):
        self.path = str(self.router.page.path)
        self.seen_params = dict(self.router.page.params)

    @ui.action
    def take(self, value: float | None = None):
        self.got = repr(value)

    @ui.action
    def by_position(self, key, /):
        self.got = str(key)


class B12Lines(ui.State):
    @ui.rows
    def lines(self):
        return [{"id": 1, "name": "One"}]


class TestCluster01ie_HarnessAndBuild(SimpleTestCase):
    """1.1618-1.1621: the harness's router and arguments as the app's; two build-time guards."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        page = lambda: _calm_page()  # noqa: E731
        page.__name__ = "b12_order"
        declare.page("/b12/orders/[key]")(page)
        _finalize_only({"/b12/orders/[key]": page})

    # -- 1.1618 --------------------------------------------------------------------------------------------------------
    def test_1_1618_a_handler_reads_the_router_as_in_the_app(self):
        """
        Scenario 1.1618: the page's path and params a handler reads (B11 review, m-1)
        Given: a page /b12/orders/[key]
        When: a handler reads the router on /b12/orders/7?x-y=1, on / and on a path no page has
        Then: as Reflex's app writes it: the route /b12/orders/[key] with params {"key": "7", "x_y": "1"} (the route's
              values in the params, "-" in a query key as "_"); /index for /; /404 for the unknown path
        """
        async def look(h, url):
            await h.open_tab(url)
            await (await h.send(B12Router, "look")).wait_all()
            fields = await h.fields(B12Router)
            return fields["path"], fields["seen_params"]

        async def scenario():
            async with testing.Harness(user="anna") as h:
                return [await look(h, url) for url in ("/b12/orders/7?x-y=1", "/", "/b12/nowhere")]

        order, index, unknown = asyncio.run(scenario())
        self.assertEqual(order, ("/b12/orders/[key]", {"key": "7", "x_y": "1"}))
        self.assertEqual(index[0], "/index")
        self.assertEqual(unknown[0], "/404")

    # -- 1.1619 --------------------------------------------------------------------------------------------------------
    def test_2_1619_nan_and_infinity_arrive_as_a_browser_sends_them(self):
        """
        Scenario 1.1619: a float that JSON cannot hold (B11 review, n-1)
        When: a handler is sent NaN, Infinity and -Infinity, then 1.5
        Then: the first three arrive as None, as a browser's JSON.stringify writes them; 1.5 arrives as itself
        """
        for value, got in ((float("nan"), "None"), (float("inf"), "None"), (float("-inf"), "None"), (1.5, "1.5")):
            with self.subTest(value=value):
                self.assertEqual(testing.run(B12Router, "take", value=value).fields["got"], got)

    # -- 1.1620 --------------------------------------------------------------------------------------------------------
    def test_3_1620_a_handler_taking_values_before_a_slash_is_refused_a_button(self):
        """
        Scenario 1.1620: def by_position(self, key, /) behind a button (B11 review, n-5)
        When: a page is built with ui.button("Open", B12Router.by_position, 7), and with no value
        Then: both are refused, naming the parameter and saying to drop the "/": the browser hands values by name
        """
        for args in ((7,), ()):
            with self.subTest(args=args), self.assertRaises(PageError) as refused:
                ui.record(title="Orders", sections=[ui.section("Order", ui.button(
                    "Open", B12Router.by_position, *args))]).build(Build(page="orders", route="/b12/pos"))
            self.assertIn("`key`", str(refused.exception))
            self.assertIn("drop the `/`", str(refused.exception))

    # -- 1.1621 --------------------------------------------------------------------------------------------------------
    def test_4_1621_a_plain_table_is_drawn_only_while_no_other_build_swaps_rfdss_builder(self):
        """
        Scenario 1.1621: RFDS's data-table builder swapped by another thread's build (B11 review, n-2)
        Given: another thread's grouped table holding lex.ui's builder swapped in (the swap's lock held)
        When: a plain table (no group, no greyed ticks, no served details) is built meanwhile
        Then: its build waits until the swap is put back, and is drawn once it is
        """
        from lex.lex_app.reflex.ui.pages import table_parts

        done = threading.Event()
        failed: list = []
        table = ui.table(B12Lines.lines, columns=["name"])

        def build():
            try:
                table.build(Build(page="p", route="/b12/plain", caption="P"))
            except Exception as exc:  # noqa: BLE001 - reported by the assertion below
                failed.append(repr(exc))
            done.set()

        with table_parts._SWAP:
            worker = threading.Thread(target=contextvars.copy_context().run, args=(build,))  # as a compile thread
            worker.start()
            waited = not done.wait(0.5)
        worker.join(10)
        self.assertEqual(failed, [])
        self.assertTrue(waited, "the plain build waited for the swap")
        self.assertTrue(done.is_set(), "and was drawn once it was put back")


class TestCluster01ie_DropForAnEarlierVisit(SimpleTestCase):
    """1.1622: the visit check of a file drop."""

    def setUp(self):
        from lex.test_project.tests.init import test_1gb_ui_file_field as gb

        self.gb = gb
        workspace.clear()
        private.clear()
        gb.RECEIVED.clear()
        gb.CHECKING["wait"] = False
        gb.CHECKING["called"].clear()
        gb.CHECKING["go"].clear()
        self.addCleanup(gb.CHECKING["go"].clear)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(Path(folder.name) / "ws"),
                                               "REFLEX_UPLOADED_FILES_DIR": str(Path(folder.name) / "public")})
        patcher.start()
        self.addCleanup(patcher.stop)
        gb._build()

    # -- 1.1622 --------------------------------------------------------------------------------------------------------
    def test_1_1622_a_drop_for_an_earlier_visit_of_the_same_page_stages_nothing(self):
        """
        Scenario 1.1622: the statement page opened twice; a drop still naming the first visit (B11 review, m-3: U4)
        Given: the statement form open, its visit noted; the same page opened again (a new visit, same page)
        When: a PDF is dropped naming the first visit; then one naming the current visit; then the form is sent
        Then: the first drop is refused before a byte is read (the field's check never runs), and is neither listed,
              nor on disk, nor handed to the submit; the second is listed and sent
        """
        gb = self.gb

        async def steps(h):
            first = int((await gb._ui(h)).ui_visit)
            await (await h.send(State, "ui_open", page="/statement")).wait_all()
            gb.CHECKING["go"].set()                 # the field's check notes that it read a file, and goes on
            gb.CHECKING["wait"] = True
            try:
                await h.upload(gb.StatementState.send, "statement", {"old.pdf": gb.PDF}, visit=first)
            finally:
                gb.CHECKING["wait"] = False
            stale = (dict((await gb._ui(h)).ui_uploads), gb._on_disk(gb._area()), gb.CHECKING["called"].is_set())
            await h.upload(gb.StatementState.send, "statement", {"march.pdf": gb.PDF})
            listed = [one["name"] for files in dict((await gb._ui(h)).ui_uploads).values() for one in files]
            await (await h.send(gb.StatementState, "send", values={"month": "March"})).wait_all()
            return stale, listed

        (shown, on_disk, read), listed = gb._session(steps)
        self.assertFalse(read, "the earlier visit's drop is refused before a byte is read: its check never ran")
        self.assertEqual(shown, {}, "nothing listed for the earlier visit's drop")
        self.assertEqual(on_disk, [], "nothing staged on disk")
        self.assertEqual(listed, ["march.pdf"])
        self.assertEqual([handle.name for handle, _ in gb.RECEIVED], ["march.pdf"], "only the current drop is sent")
