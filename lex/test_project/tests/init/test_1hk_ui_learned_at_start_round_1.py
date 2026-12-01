"""lex.ui final review, fix batch B2, fix round 1: every page the app holds is learned as it starts, really fail-closed.

Intent: a page handed over with `ui.raw_build` builds under Reflex's own compile, which keys pages by the route without
its slashes; a page lex-app does not build -- `app.add_page(fn)`, `@rx.page` -- is learned in every server process too,
so a `ui.embed` in it (a confirmation's ticks, a dialog declared in the function) is guarded in a backend that never
compiles; once any page or part fails as the app starts, a lex.ui action or job that no completed build has shown runs
nowhere in that process (it may be one the failed build would have guarded), while with no failure such a handler runs
as before; a tab's reconnect learns what was added since; a backend keeps no page tree it will never compile; a table
embedded outside the page function cannot slip past a page's `requires=`. A regression makes a documented raw_build page
stop the compile, lets an embedded confirmation be bypassed in production, runs a handler a failed `main()` would have
guarded, or leaves a real backend start unlearned.
Cluster 1hk -- scenarios 1.1441-1.1447. Type: I.
Covers: lex/lex_app/reflex/ui/pages/declare.py (_added_at, install, learn_all, _learn_app_pages, _learn_when_served,
will_compile, finalize, embed, _holds_table), lex/lex_app/reflex/ui/leave.py (learn_part, _failed, seen, unstarted),
lex/lex_app/reflex/ui/handlers.py (_spend_guard, UNSTARTED), lex/lex_app/reflex/ui/review.py (guard, plain),
lex/lex_app/reflex/ui/table_actions.py (hold, placed), lex/lex_app/reflex/ui/pages/raw.py (loose, refuse_loose),
lex/lex_app/reflex/ui/pages/vocab.py (CustomBlock), lex/lex_app/reflex/ui/pages/kinds.py (overlays),
lex/lex_app/reflex/dashboards.py (learn_dashboards), lex/lex_app/reflex/shell.py (lex_page), lex/lex_app/reflex/ui/state.py
(ui_open's reconnect), lex/lex_app/reflex/app.py.
Run: python -m lex pytest lex/test_project/tests/init/test_1hk_ui_learned_at_start_round_1.py -v
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import reflex as rx
import rfds
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import dashboards, shell
from lex.lex_app.reflex.ui import handlers, leave, private, review, table_actions, testing, workspace
from lex.lex_app.reflex.ui.pages import declare, dialogs, frame, links, raw, steps
from lex.lex_app.reflex.ui.pages import forms as page_forms
from lex.lex_app.reflex.ui.pages.parts import PageError

pytestmark = pytest.mark.init

DONE: list = []
STALE = "This dialog is no longer current. Open it again."
UNSTARTED = "A page of this app could not be started"

REGISTRIES = (declare._DECLARED, handlers._PAGES, leave._PAGES, leave._RAW, review._GUARDED, review._PLAIN,
              steps._GATED, steps._PLACED, steps._STEPS, table_actions._HELD, table_actions._PLAIN,
              table_actions._TABLES, dialogs._OPENED, dialogs._BUILT_ON, page_forms._ACKNOWLEDGED,
              page_forms._ACKNOWLEDGED_ON, links._REFLEX_PAGES, shell._PLACES)


class KitDesk(ui.State):
    """The handlers of hand-registered and plain pages."""

    @ui.action
    def shred(self, key: int):
        DONE.append(("shred", key))

    @ui.action
    def zap(self, key: int):
        DONE.append(("zap", key))

    @ui.action
    def ready(self, key: int):
        pass

    @ui.action
    def retitle(self, key: int, values):
        DONE.append(("retitle", key, dict(values)))

    @ui.action
    def ping(self):
        DONE.append(("ping",))


def kit_page():
    """A raw page for app.add_page: a raw button asking with a box to tick."""
    return rfds.card(rfds.button("Shred", on_click=ui.asks(KitDesk.shred, 3, label="Shred", confirm=ui.confirm(
        "Shred this entry?", acknowledge=["I exported it"]))), title="Kit")


def order_page():
    return rfds.card(rfds.button("Shred", on_click=ui.asks(KitDesk.shred, 4, label="Shred", confirm=ui.confirm(
        "Shred this order?", acknowledge=["I exported it"]))), title="Order")


def plain_page():
    """A plain Reflex page (app.add_page(fn)): an embedded confirmation with a box, and a dialog declared here."""
    retitle = ui.dialog("Retitle the entry", fields=[ui.field("name")], submit=KitDesk.retitle, check=KitDesk.ready)
    return rfds.card(
        ui.embed(ui.button("Zap", KitDesk.zap, 1, confirm=ui.confirm("Zap it?", acknowledge=["I am sure"])), name="zap"),
        ui.embed(ui.button("Retitle", 1, opens=retitle), name="retitle"),
        title="Plain")


class EarlyDesk(ui.State):
    """The handlers of a main() that fails before it reaches its button."""

    @ui.action
    def nuke(self, key: int):
        DONE.append(("nuke", key))

    @ui.action
    def tidy(self):
        DONE.append(("tidy",))


def early_home():
    """A main() whose first line reads a service that is not there at this start."""
    raise ConnectionError("the service main() reads first is not there")


@ui.rule
def t1hk_nobody(user, params):
    return "Only the desk sees this page."


class LooseDesk(ui.State):
    @ui.rows
    def entries(self):
        return [{"id": 1, "name": "loose row"}]


#: Made at module level: outside any page lex-app builds, so it knows no page's requires=.
LOOSE_TABLE = ui.embed(ui.table(LooseDesk.entries, columns=["name"]), name="t1hk-loose")

#: A backend worker's start, as production runs it (run in a subprocess, in an empty project directory).
START = '''
import json, os, sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from lex.tools.django_bootstrap import setup_django

setup_django()

import rfds
from lex import ui


class StartDesk(ui.State):
    @ui.action
    def wipe(self, key: int):
        pass

    @ui.action
    def zap(self, key: int):
        pass


@ui.dashboard
def home():
    return ui.record(title="Home", sections=[ui.section("Tools", ui.button(
        "Wipe", StartDesk.wipe, 3, confirm=ui.confirm("Wipe it?", acknowledge=["I am sure"])))])


def plain_page():
    return rfds.card(ui.embed(ui.button("Zap", StartDesk.zap, 1, confirm=ui.confirm("Zap it?", acknowledge=[
        "I am sure"])), name="zap"), title="Plain")


from lex.bin.lex import _ensure_reflex_config

_ensure_reflex_config(Path.cwd())
structure = SimpleNamespace(__name__="t1hk_structure", main=home)
with patch("lex.lex_app.reflex.dashboards._project_app_label", return_value="lex_app"), \\
        patch("lex.lex_app.reflex.dashboards.load_structure", return_value=structure), \\
        patch("lex.lex_app.reflex.dashboards.dashboard_models", return_value={}), \\
        patch("reflex.compiler.compiler._read_stateful_pages_marker", return_value=[]):
    from lex.lex_app.reflex.ui import review

    app = __import__("lex.reflex_app", fromlist=["app"]).app
    learned = {"wipe at import": review.guarded(StartDesk.wipe.fn.__ui_fn__)}
    app.add_page(plain_page, route="/t1hk/plain")
    learned["zap before app()"] = review.guarded(StartDesk.zap.fn.__ui_fn__)
    app()
    learned["zap after app()"] = review.guarded(StartDesk.zap.fn.__ui_fn__)
    learned["evaluated by Reflex"] = sorted(app._evaluated_pages)
print("T1HK " + json.dumps(learned))
'''


def _refused(h) -> list:
    return [o.message for o in h.outcomes if o.kind == "refused"]


def _toasts(h) -> list:
    return [one.message for one in h.results if hasattr(one, "tone")]


class TestCluster01hk_LearnedAtStartRound1(SimpleTestCase):
    """Cluster 1hk: every page the app holds learned as it starts, really fail-closed."""

    def setUp(self):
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
                       patch.object(leave, "_PARTS", set(), create=True),
                       patch.object(leave, "_SEEN", set(), create=True),
                       patch.object(dashboards, "_FIRST", {}, create=True),
                       patch.object(declare, "_APP", None, create=True),
                       patch.object(rx, "page", lambda **kwargs: (lambda fn: fn)),
                       patch.object(dashboards, "load_structure", lambda *a, **k: None),
                       patch.object(dashboards, "dashboard_models", lambda *a, **k: {})):
            target.start()
            self.addCleanup(target.stop)

    def _app(self):
        """A bare app as create_app hands it to lex-app: pages by route, as Reflex keys them, and its transformers."""
        pages: dict = {}

        def add_page(component=None, route=None, **kwargs):
            from reflex_base.utils.format import format_route

            pages[format_route(route)] = SimpleNamespace(component=component, route=route)

        return SimpleNamespace(add_page=add_page, register_lifespan_task=lambda task: None, _unevaluated_pages=pages,
                               _evaluated_pages=set(), api_transformer=[])

    def _start(self, app, structure=None):
        with patch.object(dashboards, "load_structure", lambda *a, **k: structure), \
                patch("lex.lex_app.reflex.ui.state.check_app_routes", lambda app: None):
            declare.install(app)
        return app

    @staticmethod
    def _served(app):
        """Reflex makes the backend (``app()``): it applies each of the app's transformers to its ASGI app."""
        asgi = object()
        for one in app.api_transformer:
            asgi = one(asgi) if callable(one) else asgi
        return asgi

    def _compiled_ids(self, build, dialog_title=None, handler=None):
        """The ids the browser holds, from a build in another process (the compile); then forgotten here."""
        snapshot = [dict(registry) for registry in REGISTRIES]
        build()
        opened = next((i for i, one in dialogs._OPENED.items() if one.title == dialog_title), None)
        body = handler.fn.__ui_fn__ if handler is not None else None
        ticked = next((i for i, (fn, _) in page_forms._ACKNOWLEDGED.items()
                       if getattr(getattr(fn, "fn", None), "__ui_fn__", fn) is body), None)
        for registry, before in zip(REGISTRIES, snapshot):
            registry.clear()
            registry.update(before)
        return opened, ticked

    def _session(self, steps_of, route="/"):
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab(route)
                result = await steps_of(h)
                await asyncio.sleep(0.05)
                return h, result

        return asyncio.run(scenario())

    # -- 1.1441 -----------------------------------------------------------------------------------------------------
    def test_01_1441_a_documented_raw_build_page_builds_under_reflexs_own_compile(self):
        """
        Scenario 1.1441: ui.raw_build in a real Reflex app
        Given: lex-app's install on a real rx.App
        When: pages are added as the docs write it -- `app.add_page(ui.raw_build(fn, route=r), route=r)`, a plain route
              and one with a route argument -- and Reflex evaluates each as its compile does; and a page handed over
              for one route is added at another
        Then: both documented pages build, with their dialog; the mismatched one is refused when Reflex builds it,
              naming the route it was added at with its slash
        """
        from reflex_base.registry import RegistrationContext

        with RegistrationContext.ensure_context().fork():      # a second App needs a registration context of its own
            app = rx.App()
            with patch.object(app, "register_lifespan_task", lambda task: None), \
                    patch("lex.lex_app.reflex.ui.state.check_app_routes", lambda app: None):
                declare.install(app)
            app.add_page(ui.raw_build(kit_page, route="/t1hk/kit"), route="/t1hk/kit")
            app.add_page(ui.raw_build(order_page, route="/t1hk/orders/[t1hk_ref]"), route="/t1hk/orders/[t1hk_ref]")
            for route in ("t1hk/kit", "t1hk/orders/[t1hk_ref]"):
                with self.subTest(route=route):
                    app._compile_page(route)                    # Reflex's own evaluation of the page
                    self.assertIn("I exported it", str(app._pages[route]), "built, with its dialog")
            app.add_page(ui.raw_build(kit_page, route="/t1hk/tools"), route="/t1hk/toolbox")
            with self.assertRaises(ValueError) as wrong:
                app._compile_page("t1hk/toolbox")
            self.assertIn("'/t1hk/toolbox'", str(wrong.exception))
            self.assertIn("'/t1hk/tools'", str(wrong.exception))

    # -- 1.1442 -----------------------------------------------------------------------------------------------------
    def test_02_1442_a_plain_pages_embedded_confirmation_and_dialog_are_learned_when_the_app_is_served(self):
        """
        Scenario 1.1442: ui.embed in a page lex-app does not build (app.add_page(fn)), in a production backend
        Given: a plain page embedding Zap (ui.confirm(acknowledge=)) and a Retitle dialog declared in its function,
               added after create_app; the compile (another process) built it, this backend evaluates no page
        When: the server makes the app; Zap and Retitle are sent straight; Zap is pressed as built, ticked; Retitle
              is pressed
        Then: both sent straight run nothing; the ticked Zap runs once; Retitle's dialog opens
        """
        opened, ticked = self._compiled_ids(plain_page, "Retitle the entry", KitDesk.zap)
        self.assertTrue(opened and ticked)
        app = self._start(self._app())
        app.add_page(plain_page, route="/t1hk/plain")
        self._served(app)

        async def steps_of(h):
            await (await h.send(KitDesk, "zap", key=4)).wait_all()
            await (await h.send(KitDesk, "retitle", key=4, values={"name": "x"})).wait_all()
            straight = list(DONE)
            await (await h.send(ui.State, "ui_ask", dialog=ticked, args=[1])).wait_all()
            await (await h.send(ui.State, "ui_confirm", dialog=ticked, values={"ack_0": "on"})).wait_all()
            await (await h.send(ui.State, "ui_dialog", dialog=opened, args=[1])).wait_all()
            return straight, (await h._state(ui.State)).ui_asking

        h, (straight, asking) = self._session(steps_of)
        self.assertEqual(straight, [], "an embedded confirmation and a dialog's submit sent straight run nothing")
        self.assertEqual(DONE, [("zap", 1)], "the ticked confirmation runs once")
        self.assertEqual(asking, opened, "the dialog declared in the page function opens")

    # -- 1.1443 -----------------------------------------------------------------------------------------------------
    def test_03_1443_a_handler_no_build_has_shown_runs_nowhere_once_a_part_failed(self):
        """
        Scenario 1.1443: main() fails before it reaches its guarded button
        Given: a main() that raises on its first line, so its Nuke button (ui.confirm(acknowledge=)) is never made
        When: the app starts; Nuke is sent straight; then, in a start where nothing failed, Tidy -- a plain action no
              page shows -- is sent straight
        Then: one error says the start failed and what is refused; Nuke runs nothing and the person reads that a page
              could not be started; with no failure Tidy runs, as before
        """
        structure = SimpleNamespace(main=ui.dashboard(early_home), __name__="t1hk_structure")
        with self.assertLogs("lex.lex_app.reflex.ui.leave", level=logging.ERROR) as logged:
            self._start(self._app(), structure)
        self.assertTrue(any("refused in this process" in line for line in logged.output), logged.output)

        async def nuke(h):
            await (await h.send(EarlyDesk, "nuke", key=4)).wait_all()

        h, _ = self._session(nuke)
        self.assertEqual(DONE, [], "a handler the failed main() may guard runs nowhere")
        self.assertTrue(any(UNSTARTED in one for one in _refused(h) + _toasts(h)), (_refused(h), _toasts(h)))
        leave._UNKNOWN.clear()                              # a start where nothing failed

        async def tidy(h):
            await (await h.send(EarlyDesk, "tidy")).wait_all()

        self._session(tidy)
        self.assertEqual(DONE, [("tidy",)], "without a failure, a handler no page shows runs as before")

    # -- 1.1444 -----------------------------------------------------------------------------------------------------
    def test_04_1444_a_tabs_reconnect_learns_what_was_added_since_the_start(self):
        """
        Scenario 1.1444: ui_open's reconnect
        Given: the app started, then a plain page with an embedded confirmation was added, and the app was not made
               again
        When: a tab on that page reconnects (a new socket, the same address), then Zap is sent straight
        Then: before the reconnect Zap is not known to be guarded; the reconnect learns the page; Zap sent straight
              runs nothing
        """
        app = self._start(self._app())
        app.add_page(plain_page, route="/t1hk/plain")
        self.assertEqual(review.guarded(KitDesk.zap.fn.__ui_fn__), "", "added after the start: not learned yet")

        def at(sid):
            return {"pathname": "/t1hk/plain", "asPath": "/t1hk/plain", "query": {}, "sid": sid}

        async def steps_of(h):
            for sid in ("socket-1", "socket-2"):
                await (await h.send(rx.State, "hydrate", _router_data=at(sid)))
                await (await h.send(ui.State, "ui_open", page="/t1hk/plain", _router_data=at(sid)))
            await (await h.send(KitDesk, "zap", key=4)).wait_all()

        self._session(steps_of, route="/t1hk/plain")
        self.assertEqual(review.guarded(KitDesk.zap.fn.__ui_fn__), "confirm", "the reconnect learned the page")
        self.assertEqual(DONE, [], "and the embedded confirmation's handler sent straight runs nothing")

    # -- 1.1445 -----------------------------------------------------------------------------------------------------
    def test_05_1445_a_backend_started_as_production_starts_it_has_learned(self):
        """
        Scenario 1.1445: a backend worker, in its own process
        Given: a project whose main() asks with ui.confirm(acknowledge=), and which adds a plain page embedding another
               after create_app
        When: a fresh process imports the app and Reflex makes it with its compile skipped (`__REFLEX_SKIP_COMPILE`)
              and no stateful page -- no compile, no server
        Then: Reflex evaluated no page; main()'s handler is guarded from the import on; the plain page's is guarded
              once the app is made
        """
        root = os.environ.get("PROJECT_ROOT") or os.getcwd()
        env = {**os.environ, "PYTHONPATH": os.pathsep.join([root, *[p for p in sys.path if p]]), "CI": "true",
               "__REFLEX_SKIP_COMPILE": "true", "LEX_FORMAT_LOCALE": "", "LEX_UI_LANGUAGE": "", "LEX_ENVIRONMENT": ""}
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "t1hk_start.py"
            script.write_text(START)
            done = subprocess.run([sys.executable, str(script)], cwd=tmp, env=env, capture_output=True, text=True,
                                  timeout=600)
        line = next((one for one in done.stdout.splitlines() if one.startswith("T1HK ")), None)
        self.assertIsNotNone(line, done.stderr[-3000:])
        learned = json.loads(line[5:])
        self.assertEqual(learned["evaluated by Reflex"], [], "the backend evaluated no page")
        self.assertEqual(learned["wipe at import"], "confirm", "main() is learned as the app is imported")
        self.assertEqual(learned["zap before app()"], "", "a page added after create_app waits for the app")
        self.assertEqual(learned["zap after app()"], "confirm", "and is learned when the server makes the app")

    # -- 1.1446 -----------------------------------------------------------------------------------------------------
    def test_06_1446_a_backend_keeps_no_page_tree_it_will_never_compile(self):
        """
        Scenario 1.1446: what the start's build keeps
        Given: a @ui.page and a main() that count their runs
        When: the app starts in a backend (its compile skipped), and the page is then built
        Then: the start learned both; it kept neither tree (nothing for main(), and the page is built afresh)
        """
        from reflex_base.environment import environment

        runs: list = []

        @ui.page("/t1hk/counted")
        def counted():
            runs.append("page")
            return ui.record(title="Counted", sections=[ui.section("About", ui.text("Counted"))])

        def counted_home():
            runs.append("main")
            return ui.record(title="Home", sections=[ui.section("About", ui.text("Home"))])

        main = ui.dashboard(counted_home)
        pages: list = []
        environment.REFLEX_SKIP_COMPILE.set(True)
        try:
            with patch.object(rx, "page", lambda **kwargs: (lambda fn: pages.append((kwargs, fn)) or fn)):
                self._start(self._app(), SimpleNamespace(main=main, __name__="t1hk_structure"))
        finally:
            environment.REFLEX_SKIP_COMPILE.set(None)
        self.assertEqual(sorted(runs), ["main", "page"], "the start built each once")
        self.assertNotIn(main, dashboards._FIRST, "a backend keeps no main() tree")
        [body] = [fn for kwargs, fn in pages if kwargs.get("route") == "/t1hk/counted"]
        self.assertIn("Counted", str(body()))
        self.assertEqual(runs.count("page"), 2, "the page tree was not kept: building it runs the function again")

    # -- 1.1447 -----------------------------------------------------------------------------------------------------
    def test_07_1447_an_embedded_table_made_outside_the_page_function_is_refused_on_a_guarded_page(self):
        """
        Scenario 1.1447: ui.embed at module level, placed in a @ui.page
        Given: a table embedded at module level (it knows no page's requires=)
        When: it is placed in a custom block of a page with requires=, and of a page without
        Then: the guarded page is refused at the start, saying to call ui.embed inside the page function; the page
              without requires= builds
        """
        @ui.page("/t1hk/guarded", requires=t1hk_nobody)
        def guarded():
            return ui.record(title="Guarded", sections=[ui.section("Rows", ui.custom_block(
                rx.box(LOOSE_TABLE), reason="raw"))])

        with self.assertRaises(PageError) as wrong:
            self._start(self._app())
        self.assertIn("inside the page function", str(wrong.exception))
        declare._DECLARED.clear()

        @ui.page("/t1hk/open")
        def open_page():
            return ui.record(title="Open", sections=[ui.section("Rows", ui.custom_block(
                rx.box(LOOSE_TABLE), reason="raw"))])

        self._start(self._app())
        self.assertIsNotNone(leave._PAGES.get("/t1hk/open"))
        self.assertIn(id(LOOSE_TABLE), raw._LOOSE)

