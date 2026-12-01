"""lex.ui final review, fix batch B2: everything lex-app builds is learned as the app starts, in every process.

Intent: what a page's build registers -- the handlers a confirmation's ticks or a dialog's check guard, the handlers a
table holds, the dialogs and confirmations its buttons open -- is known in every server process from the moment the app
starts, for every page lex-app builds: a `@ui.page`, a raw `lex_page`, a page handed to `app.add_page` through
`ui.raw_build` (also when that is written after the app was made), the project's `main()`, every model's dashboard hook
and the frame's header. A production backend never compiles the pages and evaluates only the routes the compile marked
as stateful -- never `/` -- so nothing may wait for Reflex to build a page. A part that cannot be built at the start is
logged and fails closed: what it guarded or would have handed to a table runs nowhere; the start itself goes on. A
table embedded in a `@ui.page` (in a custom block, in `overlays=`) reads only for users the page grants, as a section's
table does. A raw part made by lex-app's build of the page (`ui.each`'s function) may use `ui.opens`. A regression lets
a guarded handler or a table's action sent straight run in a fresh process, leaves `main()`'s, a hook's or the header's
dialogs and confirmations dead there, opens a page's embedded table to a refused user, or crashes the start.
Cluster 1hj -- scenarios 1.1432-1.1440. Type: I.
Covers: lex/lex_app/reflex/ui/pages/declare.py (install, learn_all, raw_build, embed, finalize, dashboard),
lex/lex_app/reflex/ui/leave.py (learn_part, learn_all_raw, page), lex/lex_app/reflex/dashboards.py (structure_main,
_hook_component), lex/lex_app/reflex/shell.py (header_actions), lex/lex_app/reflex/ui/table_actions.py (expecting),
lex/lex_app/reflex/ui/pages/tables.py (Table), lex/lex_app/reflex/ui/state.py (ui_open), lex/lex_app/reflex/app.py.
Run: python -m lex pytest lex/test_project/tests/init/test_1hj_ui_learned_at_start.py -v
"""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import reflex as rx
import rfds
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import dashboards, shell
from lex.lex_app.reflex.ui import handlers, leave, private, review, table_actions, testing, workspace
from lex.lex_app.reflex.ui.pages import declare, dialogs, frame, links, rows_table, steps
from lex.lex_app.reflex.ui.pages import forms as page_forms

pytestmark = pytest.mark.init

DONE: list = []
STALE = "This dialog is no longer current. Open it again."
ELSEWHERE = "This action works on the rows of its table: use it from there."
PEOPLE = [{"id": 1, "name": "Ada"}, {"id": 2, "name": "Grace"}]

#: Every registry a page's build fills, emptied for each test and put back after it.
REGISTRIES = (declare._DECLARED, handlers._PAGES, leave._PAGES, leave._RAW, review._GUARDED, review._PLAIN,
              steps._GATED, steps._PLACED, steps._STEPS, table_actions._HELD, table_actions._PLAIN,
              table_actions._TABLES, dialogs._OPENED, dialogs._BUILT_ON, page_forms._ACKNOWLEDGED,
              page_forms._ACKNOWLEDGED_ON, links._REFLEX_PAGES, shell._PLACES)


class HomeDesk(ui.State):
    """The handlers of the project's main(): a guarded wipe, a table's archive, a dialog's rename."""

    name: str = ""

    @ui.action
    def wipe(self, key: int):
        DONE.append(("wipe", key))

    @ui.rows
    def people(self):
        return PEOPLE

    @ui.action
    def archive(self, keys):
        DONE.append(("archive", list(keys)))

    @ui.action
    def start(self, key: int):
        self.name = f"entry {key}"

    @ui.action
    def rename(self, key: int, values):
        DONE.append(("rename", key, dict(values)))


RENAME = ui.dialog("Rename the entry", fields=[ui.field("name")], submit=HomeDesk.rename, check=HomeDesk.start)


def home():
    """The project's main(): a confirmation with a box to tick, a dialog, and a table's action."""
    return ui.list(title="Home", table=ui.table(HomeDesk.people, columns=["name"], select="many", actions=[
        ui.button("Archive", HomeDesk.archive, needs="many")]), actions=[
        ui.button("Wipe", HomeDesk.wipe, 3, confirm=ui.confirm("Wipe this entry?", acknowledge=["I exported it"])),
        ui.button("Rename", 3, opens=RENAME)])


class HookDesk(ui.State):
    """The handler of a model's dashboard hook."""

    @ui.action
    def purge(self, key: int):
        DONE.append(("purge", key))


class Ledger:
    """A project model with a class-level dashboard hook (the model's own page on `/`)."""

    @classmethod
    @ui.dashboard
    def reflex_class_main(cls):
        return ui.record(title="Ledger", sections=[ui.section("Tools", ui.button(
            "Purge", HookDesk.purge, 5, confirm=ui.confirm("Purge the ledger?", acknowledge=["I kept a copy"])))])


class Failing:
    """A project model whose hook fails when it is built (it needs something the start does not have)."""

    @classmethod
    @ui.dashboard
    def reflex_class_main(cls):
        raise RuntimeError("the hook needs a service that is not there")


class HeaderDesk(ui.State):
    """The handlers of the frame's header buttons."""

    label: str = ""

    @ui.action
    def flush(self, key: int):
        DONE.append(("flush", key))

    @ui.action
    def ready(self, key: int):
        self.label = "ready"

    @ui.action
    def relabel(self, key: int, values):
        DONE.append(("relabel", key, dict(values)))


RELABEL = ui.dialog("Relabel the desk", fields=[ui.field("label")], submit=HeaderDesk.relabel, check=HeaderDesk.ready)


class ToolDesk(ui.State):
    """The handlers of a page registered by hand (ui.raw_build)."""

    @ui.action
    def shred(self, key: int):
        DONE.append(("shred", key))

    @ui.rows
    def entries(self):
        return PEOPLE

    @ui.action
    def drop(self, keys):
        DONE.append(("drop", list(keys)))


def tools_page():
    """A raw page written for app.add_page: a raw button asking with ticks, and an embedded table's action."""
    return rfds.card(
        rfds.button("Shred", on_click=ui.asks(ToolDesk.shred, 3, label="Shred", confirm=ui.confirm(
            "Shred this entry?", acknowledge=["I exported it"]))),
        ui.embed(ui.table(ToolDesk.entries, columns=["name"], select="many", actions=[
            ui.button("Drop", ToolDesk.drop, needs="many")]), name="t1hj-tools"),
        title="Tools")


class BrokenDesk(ui.State):
    """The handlers of a main() that fails part-way when it is built."""

    @ui.rows
    def people(self):
        return PEOPLE

    @ui.action
    def erase(self, key: int):
        DONE.append(("erase", key))

    @ui.action
    def expel(self, keys):
        DONE.append(("expel", list(keys)))


def broken_home():
    """A main() that makes its button and its table, then fails (a service it reads is not there at the start)."""
    ui.button("Erase", BrokenDesk.erase, 3, confirm=ui.confirm("Erase it?", acknowledge=["I exported it"]))
    ui.table(BrokenDesk.people, columns=["name"], select="many",
             actions=[ui.button("Expel", BrokenDesk.expel, needs="many")])
    raise RuntimeError("the service main() reads is not there yet")


@ui.rule
def t1hj_nobody(user, params):
    return "Only the desk sees this page."


class SecretDesk(ui.State):
    """Three tables of one page: in a section, in a custom block, in the page's overlays."""

    @ui.rows
    def in_section(self):
        return [{"id": 1, "name": "section row"}]

    @ui.rows
    def in_block(self):
        return [{"id": 1, "name": "custom block row"}]

    @ui.rows
    def in_overlay(self):
        return [{"id": 1, "name": "overlay row"}]


SECTION_TABLE = ui.table(SecretDesk.in_section, columns=["name"])
BLOCK_TABLE = ui.table(SecretDesk.in_block, columns=["name"])
OVERLAY_TABLE = ui.table(SecretDesk.in_overlay, columns=["name"])


class EachDesk(ui.State):
    """Items drawn by ui.each, each with a raw button opening a dialog."""

    items: list[dict[str, int]] = [{"id": 1}, {"id": 2}]

    @ui.action
    def save(self, key: int, values):
        DONE.append(("save", key, dict(values)))


EDIT_ITEM = ui.dialog("Edit the item", fields=[ui.field("name")], submit=EachDesk.save)


def raw_row(item):
    return ui.custom_block(rfds.button("Edit", on_click=ui.opens(EDIT_ITEM, item["id"])), reason="a raw row tool")


def _refused(h) -> list:
    return [o.message for o in h.outcomes if o.kind == "refused"]


def _toasts(h) -> list:
    return [one.message for one in h.results if hasattr(one, "tone")]


class TestCluster01hj_LearnedAtStart(SimpleTestCase):
    """Cluster 1hj: what every build registers is learned as the app starts, fail-closed."""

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
                       patch.object(dashboards, "_FIRST", {}, create=True),
                       patch.object(declare, "_APP", None, create=True),
                       patch.object(rx, "page", lambda **kwargs: (lambda fn: fn)),
                       patch.object(dashboards, "load_structure", lambda *a, **k: None),
                       patch.object(dashboards, "dashboard_models", lambda *a, **k: {})):
            target.start()
            self.addCleanup(target.stop)
        # The dialogs' guards are registered where they are declared (module level, every process): put them back.
        review.guard(HomeDesk.rename, "dialog", HomeDesk.start)
        review.guard(HeaderDesk.relabel, "dialog", HeaderDesk.ready)

    # -- the processes ----------------------------------------------------------------------------------------------

    def _compiled(self, build, dialog=None, handler=None):
        """The ids the browser holds: what the compile (another process) built -- then this process forgets it all,
        as a production backend that never compiled the page starts with nothing."""
        snapshot = [dict(registry) for registry in REGISTRIES]
        build()
        opened = next((ident for ident, one in dialogs._OPENED.items() if one is dialog), None) if dialog else None
        body = handler.fn.__ui_fn__ if handler is not None else None
        ticked = next((ident for ident, (fn, _) in page_forms._ACKNOWLEDGED.items()
                       if getattr(getattr(fn, "fn", None), "__ui_fn__", fn) is body), None) if body else None
        for registry, before in zip(REGISTRIES, snapshot):
            registry.clear()
            registry.update(before)
        return opened, ticked

    def _start(self, structure=None, models=None, app=None):
        """The app starts in a production backend: create_app's lex.ui step, no compile, `/` never evaluated."""
        app = app or SimpleNamespace(add_page=lambda page, **kwargs: None, register_lifespan_task=lambda task: None)
        with patch.object(dashboards, "load_structure", lambda *a, **k: structure), \
                patch.object(dashboards, "dashboard_models", lambda *a, **k: dict(models or {})), \
                patch("lex.lex_app.reflex.ui.state.check_app_routes", lambda app: None):
            declare.install(app)
        return app

    def _session(self, steps_of, route="/"):
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab(route)
                result = await steps_of(h)
                await asyncio.sleep(0.05)
                return h, result

        return asyncio.run(scenario())

    @staticmethod
    async def _straight(h, state, handler, **kwargs):
        await (await h.send(state, handler, **kwargs)).wait_all()

    @staticmethod
    async def _confirm(h, ticked, *args):
        await (await h.send(ui.State, "ui_ask", dialog=ticked, args=list(args))).wait_all()
        await (await h.send(ui.State, "ui_confirm", dialog=ticked, values={"ack_0": "on"})).wait_all()

    @staticmethod
    async def _open(h, opened, *args):
        await (await h.send(ui.State, "ui_dialog", dialog=opened, args=list(args))).wait_all()
        return (await h._state(ui.State)).ui_asking

    # -- 1.1432 -----------------------------------------------------------------------------------------------------
    def test_01_1432_main_is_learned_at_start_in_a_backend_that_never_builds_it(self):
        """
        Scenario 1.1432: the project's main() in a production backend
        Given: a main() whose Wipe button asks with ui.confirm(acknowledge=), whose Rename opens a dialog with a check,
               and whose table holds Archive; the compile (another process) built it, this backend never evaluates `/`
        When: the app starts (no database at hand), then Wipe and Archive are sent straight, then Wipe is pressed as
              built (ticked and confirmed) and Rename is pressed
        Then: the start logs nothing and learns main(); Wipe and Archive sent straight run nothing (refused as no
              longer current, as working on their table's rows); the ticked Wipe runs once, with the value the page
              holds; Rename's dialog opens
        """
        opened, ticked = self._compiled(ui.dashboard(home), RENAME, HomeDesk.wipe)
        self.assertTrue(opened and ticked, "the compile registered the dialog and the confirmation")
        with self.assertNoLogs("lex.lex_app.reflex.ui.leave", level=logging.WARNING):
            self._start(structure=SimpleNamespace(main=ui.dashboard(home), __name__="t1hj_structure"))

        async def steps_of(h):
            await self._straight(h, HomeDesk, "wipe", key=4)
            await self._straight(h, HomeDesk, "archive", keys=[999, 1000])
            straight = list(DONE)
            await self._confirm(h, ticked, 3)
            asking = await self._open(h, opened, 3)
            return straight, asking

        h, (straight, asking) = self._session(steps_of)
        self.assertEqual(straight, [], "a guarded handler and a table's action sent straight run nothing")
        self.assertIn(ELSEWHERE, _refused(h))
        self.assertTrue(any(STALE in one for one in _toasts(h) + _refused(h)), (_toasts(h), _refused(h)))
        self.assertEqual(DONE, [("wipe", 3)], "the ticked confirmation runs the handler once, with the page's value")
        self.assertEqual(asking, opened, "main()'s dialog opens")

    # -- 1.1433 -----------------------------------------------------------------------------------------------------
    def test_02_1433_a_models_dashboard_hook_is_learned_at_start(self):
        """
        Scenario 1.1433: a model's dashboard hook in a production backend
        Given: a model whose class-level hook has a Purge button asking with ui.confirm(acknowledge=); the compile
               built it, this backend never evaluates `/`
        When: the app starts, Purge is sent straight, then pressed as built, ticked and confirmed
        Then: sent straight it runs nothing; the ticked confirmation runs it once with the page's value
        """
        _opened, ticked = self._compiled(lambda: Ledger.reflex_class_main(), handler=HookDesk.purge)
        self.assertTrue(ticked)
        self._start(models={"ledger": Ledger})

        async def steps_of(h):
            await self._straight(h, HookDesk, "purge", key=9)
            straight = list(DONE)
            await self._confirm(h, ticked, 5)
            return straight

        h, straight = self._session(steps_of)
        self.assertEqual(straight, [], "a hook's guarded handler sent straight runs nothing")
        self.assertEqual(DONE, [("purge", 5)], "the hook's confirmation works in a backend that never built it")

    # -- 1.1434 -----------------------------------------------------------------------------------------------------
    def test_03_1434_the_frames_header_buttons_are_learned_at_start(self):
        """
        Scenario 1.1434: the header's buttons (ui.frame(actions=)) in a production backend
        Given: a frame whose header has Flush, asking with ui.confirm(acknowledge=), and Relabel, opening a dialog
               with a check; the compile built the header, this backend compiles nothing
        When: the app starts, Flush is pressed as built (ticked, confirmed), and Relabel is pressed
        Then: Flush runs once; Relabel's dialog opens
        """
        ui.frame(actions=[
            ui.button("Flush", HeaderDesk.flush, 2, confirm=ui.confirm("Flush the desk?", acknowledge=["I am sure"])),
            ui.button("Relabel", 2, opens=RELABEL)])
        opened, ticked = self._compiled(shell.header_actions, RELABEL, HeaderDesk.flush)
        self.assertTrue(opened and ticked)
        self._start()

        async def steps_of(h):
            await self._confirm(h, ticked, 2)
            return await self._open(h, opened, 2)

        _h, asking = self._session(steps_of)
        self.assertEqual(DONE, [("flush", 2)], "the header's confirmation runs its handler")
        self.assertEqual(asking, opened, "the header's dialog opens")

    # -- 1.1435 -----------------------------------------------------------------------------------------------------
    def test_04_1435_a_page_handed_to_add_page_after_the_start_is_learned_at_once(self):
        """
        Scenario 1.1435: ui.raw_build written after create_app, as the docs show it
        Given: a raw tools page whose button asks with ui.confirm(acknowledge=) and whose embedded table holds Drop
        When: the app starts, then the project adds the page (`app.add_page(ui.raw_build(...), route=...)`) and
              nothing builds it; Shred and Drop are then sent straight, Drop with keys the table never showed
        Then: the page is learned at once; both run nothing -- refused as no longer current, as working on their
              table's rows
        """
        app = self._start()
        page = ui.raw_build(tools_page, route="/t1hj/tools")
        app.add_page(page, route="/t1hj/tools")
        self.assertIsNotNone(leave._PAGES.get("/t1hj/tools"), "the page is learned when raw_build is called")

        async def steps_of(h):
            await self._straight(h, ToolDesk, "shred", key=4)
            await self._straight(h, ToolDesk, "drop", keys=["2", "999"])

        h, _ = self._session(steps_of)
        self.assertEqual(DONE, [], "a hand-registered page's guarded handler and table action sent straight run nothing")
        self.assertIn(ELSEWHERE, _refused(h))
        self.assertTrue(any(STALE in one for one in _toasts(h) + _refused(h)), (_toasts(h), _refused(h)))

    # -- 1.1436 -----------------------------------------------------------------------------------------------------
    def test_05_1436_a_part_that_fails_at_the_start_is_logged_and_what_it_held_runs_nowhere(self):
        """
        Scenario 1.1436: main() and a model hook that fail when built at the start
        Given: a main() that makes a button asking with ui.confirm(acknowledge=) and a table holding Expel, then
               fails; a model hook that fails; and a working model hook
        When: the app starts (twice, a reload) and a tab reconnects; Erase and Expel are sent straight; the working
              hook's Purge is pressed as built
        Then: the start does not fail; one error names main() and one the failing hook, with the exception's type;
              Erase and Expel run nothing, both refused as no longer current; the working hook still runs its
              ticked Purge
        """
        _opened, ticked = self._compiled(lambda: Ledger.reflex_class_main(), handler=HookDesk.purge)
        structure = SimpleNamespace(main=ui.dashboard(broken_home), __name__="t1hj_structure")
        with self.assertLogs("lex.lex_app.reflex.ui.leave", level=logging.WARNING) as logged:
            self._start(structure=structure, models={"failing": Failing, "ledger": Ledger})
            self._start(structure=structure, models={"failing": Failing, "ledger": Ledger})
            declare.learn_all()
        parts = [line for line in logged.output if "the handlers it guards" in line]     # one per failed part
        self.assertEqual(sum("broken_home" in line for line in parts), 1, logged.output)
        self.assertEqual(sum("Failing" in line for line in parts), 1, logged.output)
        self.assertTrue(all("RuntimeError" in line for line in parts), logged.output)
        self.assertEqual(sum("refused in this process" in line for line in logged.output), 1,
                         "the start's failure is said once (fix round 1: what no page shows is refused)")

        async def steps_of(h):
            await self._straight(h, BrokenDesk, "erase", key=4)
            await self._straight(h, BrokenDesk, "expel", keys=["1", "2"])
            straight = list(DONE)
            await self._confirm(h, ticked, 5)
            return straight

        h, straight = self._session(steps_of)
        self.assertEqual(straight, [], "what a part that failed at the start held runs nowhere")
        self.assertEqual(_refused(h), [STALE, STALE], "both are refused, as a page's that could not be built")
        self.assertEqual(DONE, [("purge", 5)], "a part that was built is learned though another failed")

    # -- 1.1437 -----------------------------------------------------------------------------------------------------
    def test_06_1437_an_embedded_table_reads_only_for_users_the_page_grants(self):
        """
        Scenario 1.1437: a @ui.page's tables in a section, in a custom block (ui.embed) and in overlays=
        Given: a page whose rule refuses everyone, with a table in a section, one embedded in a custom block and one
               embedded in a raw dialog of the page's overlays=
        When: the app starts, and a refused user sends each table's read by name
        Then: no table gives a row; each says the rule's sentence
        """
        @ui.page("/t1hj/desk", requires=t1hj_nobody)
        def desk():
            viewer = rx.box(rfds.card(ui.embed(OVERLAY_TABLE, name="t1hj-viewer"), title="Viewer"))
            return ui.record(title="Desk", sections=[
                ui.section("Rows", SECTION_TABLE),
                ui.section("Block", ui.custom_block(rx.box(ui.embed(BLOCK_TABLE, name="t1hj-block")), reason="raw"))],
                overlays=[viewer])

        self._start()
        states = {name: rows_table._CACHE_BY_TABLE[table] for name, table in (
            ("section", SECTION_TABLE), ("block", BLOCK_TABLE), ("overlay", OVERLAY_TABLE))}

        async def steps_of(h):
            read = {}
            for name, state in states.items():
                await h.send(state, "open")
                await asyncio.sleep(0.05)
                live = await h._state(state)
                read[name] = ([dict(row) for row in live.page_rows], live.error)
            return read

        _h, read = self._session(steps_of, route="/t1hj/desk")
        for name, (rows, error) in read.items():
            with self.subTest(table=name):
                self.assertEqual(rows, [], f"the {name} table reads nothing for a user the page refuses")
                self.assertIn("Only the desk sees this page.", str(error))

    # -- 1.1438 -----------------------------------------------------------------------------------------------------
    def test_07_1438_a_raw_part_made_by_the_pages_build_may_open_a_dialog(self):
        """
        Scenario 1.1438: ui.opens in ui.each's function, on a @ui.page and on a @ui.dashboard
        Given: a page and a dashboard whose section repeats a raw Edit button with ui.each
        When: the app starts (the page is built) and the dashboard is built
        Then: neither is refused; the Edit dialog is registered for both
        """
        @ui.page("/t1hj/items")
        def items():
            return ui.record(title="Items", sections=[ui.section("Items", ui.each(EachDesk.items, raw_row))])

        self._start()
        self.assertIn(EDIT_ITEM, list(dialogs._OPENED.values()), "the page's raw rows opened their dialog")
        dialogs._OPENED.clear()
        ui.dashboard(lambda: ui.record(title="Home", sections=[ui.section("Items", ui.each(EachDesk.items, raw_row))]))()
        self.assertIn(EDIT_ITEM, list(dialogs._OPENED.values()), "and so did the dashboard's")

    # -- 1.1439 -----------------------------------------------------------------------------------------------------
    def test_08_1439_raw_build_checks_its_route(self):
        """
        Scenario 1.1439: ui.raw_build's route
        Given: lex-app's app, made by create_app
        When: a page is handed over with a route whose argument is named like a ui.State helper; and one is handed
              over for "/t1hj/tools" but added at "/t1hj/tool", then the app compiles it
        Then: the first is refused at once; the second is refused when it is built, naming both routes
        """
        with self.assertRaises(ValueError):
            ui.raw_build(tools_page, route="/t1hj/[state]")
        pages: dict = {}
        app = SimpleNamespace(add_page=lambda page, route, **kwargs: pages.setdefault(route, SimpleNamespace(
            component=page, route=route)), register_lifespan_task=lambda task: None, _unevaluated_pages=pages)
        self._start(app=app)
        page = ui.raw_build(tools_page, route="/t1hj/tools")
        app.add_page(page, route="/t1hj/tool")
        with self.assertRaises(ValueError) as wrong:
            page()
        self.assertIn("/t1hj/tools", str(wrong.exception))
        self.assertIn("/t1hj/tool'", str(wrong.exception))
        right = ui.raw_build(tools_page, route="/t1hj/kit")
        app.add_page(right, route="/t1hj/kit")
        self.assertIn("Shred this entry?", str(right()), "a page added at its own route builds")

    # -- 1.1440 -----------------------------------------------------------------------------------------------------
    def test_09_1440_a_compiling_process_builds_main_and_the_hooks_once_per_start(self):
        """
        Scenario 1.1440: one build of main() and of each hook per start
        Given: a main() and a model hook that count their runs
        When: the app starts, then the app compiles `/`, then compiles it again (a later compile)
        Then: each has run once when `/` is compiled -- the build learned at the start is the one compiled; the later
              compile runs each again
        """
        runs: list = []

        def counted_home():
            runs.append("main")
            return home()

        class Counted:
            @classmethod
            @ui.dashboard
            def reflex_class_main(cls):
                runs.append("hook")
                return Ledger.reflex_class_main.__func__.__ui_dashboard__(cls)

        structure = SimpleNamespace(main=ui.dashboard(counted_home), __name__="t1hj_structure")
        self._start(structure=structure, models={"counted": Counted})
        self.assertEqual(sorted(runs), ["hook", "main"], "the start built each once")
        index = dashboards.dashboard_page(structure, models=lambda: {"counted": Counted})
        self.assertIn("Wipe this entry?", str(index()))
        self.assertEqual(sorted(runs), ["hook", "main"], "the compile used what the start built")
        index()
        self.assertEqual(sorted(runs), ["hook", "hook", "main", "main"], "a later compile builds them again")
