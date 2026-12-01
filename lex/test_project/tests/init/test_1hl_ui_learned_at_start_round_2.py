"""lex.ui final review, fix batch B2, fix round 2: learning off the event loop, at the first event, and what it shows.

Intent: a page function may read the database, and Django refuses that on an event loop's thread -- so lex-app never
builds pages there: when uvicorn makes the app inside its running loop, the pages are built on a worker thread, learned
normally, and the worker stays out of its refusal mode. If the server never ran lex-app's learning (a project replaced
the transformers), the first event of the process learns before it is handled. In refusal mode (a part failed at the
start), lex.ui's own follow-ups of a handler that was allowed -- a job's `on_end=`, a review summary's `then=` -- still
run, and so does an action a raw component of a learned page sends. The embeds made outside any page are not kept once
the app has started. A regression builds a page on the loop (a database read turns the whole worker to refusals),
leaves a plain page unlearned at the first event, refuses a follow-up or a raw page's own button, or keeps every loose
embed's tree.
Cluster 1hl -- scenarios 1.1448-1.1452. Type: I.
Covers: lex/lex_app/reflex/ui/pages/declare.py (learn_off_loop, ensure_learned, learn_again, install),
lex/lex_app/reflex/session.py (LexSessionMiddleware.preprocess), lex/lex_app/reflex/ui/handlers.py (on_end follow-up),
lex/lex_app/reflex/ui/pages/jobparts.py (ReviewView.open then=), lex/lex_app/reflex/ui/leave.py (seen, _handler_state),
lex/lex_app/reflex/ui/pages/raw.py (_LOOSE), lex/lex_app/reflex/ui/state.py (ui_open's reconnect).
Run: python -m lex pytest lex/test_project/tests/init/test_1hl_ui_learned_at_start_round_2.py -v
"""

from __future__ import annotations

import asyncio
import gc
import logging
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import reflex as rx
import rfds
from django.test import SimpleTestCase, TestCase

from lex import ui
from lex.lex_app.reflex import dashboards, session, shell
from lex.lex_app.reflex.ui import handlers, leave, private, review, table_actions, testing, workspace
from lex.lex_app.reflex.ui.pages import declare, dialogs, frame, jobparts, links, raw, steps
from lex.lex_app.reflex.ui.pages import forms as page_forms

pytestmark = pytest.mark.init

DONE: list = []
UNSTARTED = "A page of this app could not be started"

REGISTRIES = (declare._DECLARED, handlers._PAGES, leave._PAGES, leave._RAW, review._GUARDED, review._PLAIN,
              steps._GATED, steps._PLACED, steps._STEPS, table_actions._HELD, table_actions._PLAIN,
              table_actions._TABLES, dialogs._OPENED, dialogs._BUILT_ON, page_forms._ACKNOWLEDGED,
              page_forms._ACKNOWLEDGED_ON, links._REFLEX_PAGES, shell._PLACES)


class OrmDesk(ui.State):
    @ui.action
    def purge(self, key: int):
        DONE.append(("purge", key))


def orm_page():
    """A plain page whose function reads the database while it is built."""
    from django.contrib.contenttypes.models import ContentType

    kinds = ContentType.objects.count()
    return rfds.card(ui.embed(ui.button("Purge", OrmDesk.purge, 1, confirm=ui.confirm(
        f"Purge {kinds} kinds?", acknowledge=["I am sure"])), name="purge"), title="Orm")


class FirstDesk(ui.State):
    @ui.action
    def zap(self, key: int):
        DONE.append(("zap", key))


def first_page():
    return rfds.card(ui.embed(ui.button("Zap", FirstDesk.zap, 1, confirm=ui.confirm(
        "Zap it?", acknowledge=["I am sure"])), name="zap"), title="First")


TOOL = ui.workspace("t1hl-tool")


class FollowDesk(ui.State):
    plan: str = ""

    @ui.job(workspace=TOOL, on_end="after")
    def run_it(self, key: int):
        DONE.append(("run_it", key))

    @ui.action
    def after(self, ending: dict):
        DONE.append(("after", ending.get("status")))

    @ui.action
    def replan(self, ident: str):
        DONE.append(("replan", ident))

    def _plan_summary(self, ident: str):
        return ui.summary(ui.fact("Item", ident), then=[FollowDesk.replan(ident)])

    @ui.job(confirm=ui.review("Replan", summary="_plan_summary", summary_writes=True))
    def replan_it(self, ident: str):
        DONE.append(("replan_it", ident))


class RawDesk(ui.State):
    @ui.action
    def act(self, key: int):
        DONE.append(("act", key))


def raw_tools():
    """A raw lex_page whose own button sends a lex.ui action straight (no dialog: on_click=RawDesk.act(3))."""
    return rfds.card(rfds.button("Act", on_click=RawDesk.act(3)), title="Raw tools")


def broken_raw():
    raise RuntimeError("the raw page needs a service that is not there")


class LooseRows(ui.State):
    @ui.rows
    def entries(self):
        return [{"id": 1, "name": "row"}]


def loose_page():
    return rfds.card(ui.embed(ui.table(LooseRows.entries, columns=["name"]), name="t1hl-loose"), title="Loose")


def _bare_app():
    pages: dict = {}

    def add_page(component=None, route=None, **kwargs):
        from reflex_base.utils.format import format_route

        pages[format_route(route)] = SimpleNamespace(component=component, route=route)

    return SimpleNamespace(add_page=add_page, register_lifespan_task=lambda task: None, _unevaluated_pages=pages,
                           _evaluated_pages=set(), api_transformer=[])


def _served(app):
    asgi = object()
    for one in app.api_transformer:
        asgi = one(asgi) if callable(one) else asgi
    return asgi


class _Isolated:
    """The registries of a fresh process, for each test."""

    def _isolate(self):
        review.clear()
        workspace.clear()
        private.clear()
        DONE.clear()
        for registry in REGISTRIES:
            target = patch.dict(registry, clear=True)
            target.start()
            self.addCleanup(target.stop)
        for target in (patch.object(shell, "_NAV", []), patch.object(frame, "_FRAME", None),
                       patch.object(leave, "_UNKNOWN", set()), patch.object(leave, "_UNKNOWN_USES", set()),
                       patch.object(leave, "_PARTS", set()), patch.object(leave, "_SEEN", set()),
                       patch.object(dashboards, "_FIRST", {}), patch.object(declare, "_APP", None),
                       patch.object(declare, "_SERVED", False, create=True),
                       patch.object(declare, "_SERVING", None, create=True),
                       patch.object(rx, "page", lambda **kwargs: (lambda fn: fn)),
                       patch.object(dashboards, "load_structure", lambda *a, **k: None),
                       patch.object(dashboards, "dashboard_models", lambda *a, **k: {})):
            target.start()
            self.addCleanup(target.stop)

    def _start(self, app):
        with patch("lex.lex_app.reflex.ui.state.check_app_routes", lambda app: None):
            declare.install(app)
        return app


class TestCluster01hl_LearnedOffTheLoop(_Isolated, TestCase):
    """Cluster 1hl: a page that reads the database, built when uvicorn makes the app."""

    def setUp(self):
        self._isolate()

    # -- 1.1448 -----------------------------------------------------------------------------------------------------
    def test_01_1448_a_page_that_reads_the_database_is_learned_when_the_app_is_made_inside_a_running_loop(self):
        """
        Scenario 1.1448: uvicorn makes the app inside its running event loop
        Given: a plain page whose function counts rows with the ORM and embeds a confirmation with a box to tick
        When: the app starts, the page is added, and the server makes the app from inside a running event loop
        Then: nothing is logged; the page is learned -- its handler is guarded; the worker is not in refusal mode
        """
        app = self._start(_bare_app())
        app.add_page(orm_page, route="/t1hl/orm")

        async def uvicorn_factory():
            asyncio.get_running_loop()                  # as uvicorn's Server._serve calls config.load()
            return _served(app)

        with self.assertNoLogs("lex.lex_app.reflex.ui.leave", level=logging.WARNING):
            asyncio.run(uvicorn_factory())
        self.assertEqual(review.guarded(OrmDesk.purge.fn.__ui_fn__), "confirm", "the page was built and learned")
        self.assertEqual(set(leave._UNKNOWN), set(), "a database read at build is no failure: no refusal mode")


class TestCluster01hl_LearnedAtStartRound2(_Isolated, SimpleTestCase):
    """Cluster 1hl: the first event learns, follow-ups and raw buttons run, loose embeds are not kept."""

    def setUp(self):
        self._isolate()

    def _session(self, steps_of, route="/"):
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab(route)
                result = await steps_of(h)
                await asyncio.sleep(0.05)
                return h, result

        return asyncio.run(scenario())

    # -- 1.1449 -----------------------------------------------------------------------------------------------------
    def test_02_1449_the_first_event_learns_when_the_server_did_not(self):
        """
        Scenario 1.1449: a project replaced the app's transformers, so making the app learned nothing
        Given: the app started, a plain page with an embedded confirmation was added, and the transformer list was
               replaced before the server made the app
        When: the first event of the process reaches lex-app's session middleware, then a second one
        Then: before it the page is not learned; the first event learns it (its handler is guarded); the second
              learns nothing again
        """
        app = self._start(_bare_app())
        app.add_page(first_page, route="/t1hl/first")
        app.api_transformer = []                        # the project's own list: lex-app's hook is gone
        _served(app)
        self.assertEqual(review.guarded(FirstDesk.zap.fn.__ui_fn__), "", "making the app learned nothing")
        runs: list = []
        real = declare.learn_all

        def counted(*args, **kwargs):
            runs.append(1)
            return real(*args, **kwargs)

        async def two_events():
            middleware = session.LexSessionMiddleware()
            for _ in range(2):
                await middleware.preprocess(None, SimpleNamespace(), SimpleNamespace(name="anything"))

        with patch.object(declare, "learn_all", counted), patch.object(session, "binding_digest", lambda state: ""), \
                patch.object(session, "sign_in_url", lambda state: "/auth/handoff"):
            asyncio.run(two_events())
        self.assertEqual(review.guarded(FirstDesk.zap.fn.__ui_fn__), "confirm", "the first event learned the page")
        self.assertEqual(len(runs), 1, "once per process")

    # -- 1.1450 -----------------------------------------------------------------------------------------------------
    def test_03_1450_lex_uis_own_follow_ups_of_an_allowed_handler_are_never_refused(self):
        """
        Scenario 1.1450: refusal mode and a job's on_end=, a review summary's then=
        Given: a part failed at the start (refusal mode); a page shows the job Run and the reviewed job Replan, but
               neither their on_end= action nor the action the summary hands on
        When: Run is sent; Replan's review is opened
        Then: Run runs and its on_end= action runs after it; the review opens and the handed-on action runs
        """
        leave._UNKNOWN.add("part:something that failed")
        ui.button("Run", FollowDesk.run_it, 1)          # what a page shows: built, so seen
        ui.button("Replan", FollowDesk.replan_it, "A")

        async def steps_of(h):
            await (await h.send(FollowDesk, "run_it", key=1)).wait_all()
            await asyncio.sleep(0.1)
            await (await h.send(jobparts.ReviewView, "open", dialog="t1hl-review",
                                job=f"{__name__}.FollowDesk.replan_it", args=["A"])).wait_all()
            await asyncio.sleep(0.1)

        h, _ = self._session(steps_of)
        refused = [o.message for o in h.outcomes if o.kind == "refused"]
        self.assertFalse(any(UNSTARTED in one for one in refused), refused)
        self.assertIn(("run_it", 1), DONE)
        self.assertIn(("after", "done"), DONE, "its on_end= ran after it")
        self.assertIn(("replan", "A"), DONE, "the summary's hand-on ran")

    # -- 1.1451 -----------------------------------------------------------------------------------------------------
    def test_04_1451_an_action_a_learned_raw_page_sends_runs_in_refusal_mode(self):
        """
        Scenario 1.1451: refusal mode and a raw component's own event
        Given: a raw lex_page whose button sends RawDesk.act(3) straight (no dialog), and another raw page that
               fails to build
        When: the app starts (the second page puts the process into refusal mode), and Act is sent
        Then: Act runs: the raw page's build showed it
        """
        shell.lex_page("/t1hl/raw", title="Raw tools")(raw_tools)
        shell.lex_page("/t1hl/broken", title="Broken")(broken_raw)
        with self.assertLogs("lex.lex_app.reflex.ui.leave", level=logging.WARNING):
            self._start(_bare_app())
        self.assertTrue(leave._UNKNOWN, "refusal mode")

        async def steps_of(h):
            await (await h.send(RawDesk, "act", key=3)).wait_all()

        self._session(steps_of, route="/t1hl/raw")
        self.assertEqual(DONE, [("act", 3)], "an action a learned raw page sends is shown, so it runs")

    # -- 1.1452 -----------------------------------------------------------------------------------------------------
    def test_05_1452_loose_embeds_are_not_kept(self):
        """
        Scenario 1.1452: what is kept of the embeds made outside any page
        Given: a plain page embedding a table (made outside any page lex-app builds)
        When: the app starts; then the plain page is built, and what it returned is dropped
        Then: the register keeps no tree alive: the plain page's embed is listed while its page exists and gone once
              it is dropped
        """
        self._start(_bare_app())
        before = len(raw._LOOSE)
        built = loose_page()
        self.assertEqual(len(raw._LOOSE), before + 1, "listed while the page it is in exists")
        del built
        gc.collect()
        self.assertEqual(len(raw._LOOSE), before, "not kept once the page is dropped: no tree is held for it")
