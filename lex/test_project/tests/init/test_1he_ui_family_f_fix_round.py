"""Family F fix round: raw pages learned in every process, the opt-in group tick, group sums and caps, small rulings.

Intent: a raw page's guards, step gates and table holds must hold in a process the moment the app starts -- not only
after a tab has opened that raw page there (a production process never compiles the pages, and the next tab may be
on another page). A page that cannot be built is logged once and what it guarded runs nowhere. The group tick is
something a table asks for (`group_tick=True`), so a grouped `select="many"` table written before it looks as it did;
a group's cells and tick are worked out from every row the table holds, not the page's, and the tick never goes
beyond the selection cap. `on_leave` is handed `to` by name (empty without an address), `on_end=` a `@ui.custom`
handler must take the outcome, and `data.stable` names a function by module and name, never by a path. A regression
leaves a guarded handler runnable from an event sent straight, ticks groups nobody asked for, sums the page instead
of the group, ticks past the cap, or makes dialog ids and table state names differ with the checkout's path.
Cluster 1he -- scenarios 1.1375-1.1381. Type: U.
Covers: lex/lex_app/reflex/ui/leave.py (learn_all_raw, page, unlearned, on_open, takes_to),
lex/lex_app/reflex/ui/pages/declare.py (install), lex/lex_app/reflex/ui/handlers.py (_spend_guard,
check_on_end), lex/lex_app/reflex/ui/table_actions.py (given), lex/lex_app/reflex/ui/pages/table_parts.py (checked,
rows_options), lex/lex_app/reflex/ui/pages/rows_table.py (TickGroups, tick_group, _grouped), lex/lex_app/reflex/data.py
(stable).
Run: python -m lex pytest lex/test_project/tests/init/test_1he_ui_family_f_fix_round.py -v
"""

from __future__ import annotations

import asyncio
import decimal
import logging
import types
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import reflex as rx
import rfds
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import data, shell
from lex.lex_app.reflex.ui import handlers, leave, review, table_actions, testing, workspace
from lex.lex_app.reflex.ui.pages import declare, dialogs, rows_table, steps
from lex.lex_app.reflex.ui.pages.parts import Build, PageError

pytestmark = pytest.mark.init

DONE: list = []
SPACE = ui.workspace("t1he-space")


class Desk(ui.State):
    """Handlers a raw page guards, gates by a step and hands to a table."""

    why: str = "Choose a file first."

    @ui.action
    def purge(self, key: int):
        DONE.append(("purge", key))

    @ui.action
    def go(self):
        DONE.append("go")

    @ui.action
    def stuck(self):
        DONE.append("stuck")

    @ui.action
    def purge_late(self, key: int):
        DONE.append(("purge_late", key))

    @ui.rows
    def people(self):
        return [{"id": 1, "name": "Ada"}, {"id": 2, "name": "Grace"}]

    @ui.action
    def archive(self, keys):
        DONE.append(("archive", list(keys)))


def guard_page():
    return rfds.card(rfds.button("Purge", on_click=ui.asks(Desk.purge, 3, label="Purge", confirm=ui.confirm(
        "Purge this entry?", acknowledge=["I exported it"]))), title="Guard")


def steps_page():
    return rfds.card(ui.embed(ui.steps([
        ui.step("Choose", body=[ui.text("Pick a file.")]),
        ui.step("Run", body=[ui.button("Go", Desk.go)], locked=Desk.why)]), name="t1he-steps"), title="Steps")


def table_page():
    return rfds.card(ui.embed(ui.table(Desk.people, columns=["name"], select="many", actions=[
        ui.button("Archive", Desk.archive, needs="many")]), name="t1he-table"), title="Table")


def broken_page():
    """Guards a handler and gates one by an open step, then fails: the page cannot be built."""
    rfds.button("Purge", on_click=ui.asks(Desk.purge_late, 3, label="Purge", confirm=ui.confirm(
        "Purge it?", acknowledge=["I exported it"])))
    ui.embed(ui.steps([ui.step("Choose", body=[ui.text("Pick a file.")]),
                       ui.step("Run", body=[ui.button("Stuck", Desk.stuck)])]), name="t1he-broken")
    raise RuntimeError("the page needs a thing that is not there")


class Folders(ui.State):
    """Documents in folders: three in one folder, so a page of two cuts a group."""

    @ui.rows
    def documents(self):
        return [
            {"id": 1, "name": "Contract 1", "folder": "Contracts", "amount": decimal.Decimal("10.50"), "ccy": "EUR",
             "can_send": True},
            {"id": 2, "name": "Contract 2", "folder": "Contracts", "amount": decimal.Decimal("19.50"), "ccy": "EUR",
             "can_send": True},
            {"id": 3, "name": "Contract 3", "folder": "Contracts", "amount": decimal.Decimal("5.00"), "ccy": "EUR",
             "can_send": True},
            {"id": 10, "name": "Invoice 10", "folder": "Invoices", "amount": decimal.Decimal("7.00"), "ccy": "EUR",
             "can_send": True},
        ]


def grouped(**extra):
    options = dict(group_by="folder", group_cells={"amount": "sum"})
    options.update(extra)
    return ui.table(Folders.documents, columns=["name", ui.column("amount", kind="money", currency="ccy")], **options)


def _groups(state) -> dict:
    return {row["_group"]: row for row in state.page_rows if row.get("_row_kind") == "group"}


def _refused(h) -> list:
    return [o.message for o in h.outcomes if o.kind == "refused"]


class TestCluster01he_FamilyFFixRound(SimpleTestCase):
    """Cluster 1he: family F's fix round."""

    def setUp(self):
        review.clear()
        workspace.clear()
        DONE.clear()
        for registry in (declare._DECLARED, handlers._PAGES, leave._PAGES, leave._RAW, review._GUARDED, review._PLAIN,
                         steps._GATED, steps._PLACED, steps._STEPS, table_actions._HELD, table_actions._PLAIN,
                         dialogs._OPENED):
            target = patch.dict(registry, clear=True)
            target.start()
            self.addCleanup(target.stop)
        for target in (patch.object(shell, "_NAV", []), patch.object(leave, "_UNKNOWN", set()),
                       patch.object(leave, "_UNKNOWN_USES", set())):
            target.start()
            self.addCleanup(target.stop)
        added = patch.object(rx, "page", lambda **kwargs: (lambda fn: fn))
        added.start()
        self.addCleanup(added.stop)

    def _start(self):
        """The app starts, in a process that never compiled the raw pages: lex-app's install step."""
        app = SimpleNamespace(add_page=lambda page, **kwargs: None, register_lifespan_task=lambda task: None)
        with patch("lex.lex_app.reflex.ui.state.check_app_routes", lambda app: None):
            declare.install(app)

    def _send(self, route, state, handler, **kwargs):
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab(route)
                await (await h.send(state, handler, **kwargs)).wait_all()
                await asyncio.sleep(0.05)
                return [one.message for one in h.results if hasattr(one, "tone")], _refused(h)

        return asyncio.run(scenario())

    def test_01_1375_a_raw_pages_guard_holds_before_any_tab_opens_the_page(self):
        """
        Scenario 1.1375: a guarded handler of a raw lex_page, in a process that never built the page
        Given: a raw lex_page whose button asks with ui.confirm(acknowledge=); it was never compiled and no tab has
               opened it in this process
        When: the app starts (declare.install), and the guarded handler is then sent straight, as a hand-written
              raw event would send it
        Then: the start learned the page (it is known, and the handler is guarded); the straight event runs nothing
              and is refused as no longer current
        """
        shell.lex_page("/t1he/guard", title="Guard")(guard_page)
        self.assertEqual(review.guarded(Desk.purge.fn.__ui_fn__), "", "nothing built: nothing guarded yet")
        self._start()
        self.assertIsNotNone(leave._PAGES.get("/t1he/guard"), "the raw page is learned at start")
        self.assertEqual(review.guarded(Desk.purge.fn.__ui_fn__), "confirm")
        toasts, _ = self._send("/t1he/guard", Desk, "purge", key=4)
        self.assertEqual(DONE, [], "a guarded handler sent straight runs nothing")
        self.assertTrue(any("no longer current" in one for one in toasts), toasts)

    def test_02_1376_a_raw_pages_step_gate_and_table_hold_hold_before_any_tab_opens_the_page(self):
        """
        Scenario 1.1376: a step gate and a table hold of raw pages, in a process that never built them
        Given: a raw lex_page whose embedded steps lock the step holding Go (Desk.why is set), and another whose
               embedded table holds the Archive action
        When: the app starts, then Go is sent straight, and Archive straight with a made-up list of keys
        Then: Go is refused with the step's reason and runs nothing; Archive is refused as working on its table's rows
              and runs nothing
        """
        shell.lex_page("/t1he/steps", title="Steps")(steps_page)
        shell.lex_page("/t1he/table", title="Table")(table_page)
        self.assertEqual(dict(steps._GATED), {}, "nothing built: nothing gated yet")
        self._start()
        _, refused = self._send("/t1he/steps", Desk, "go")
        self.assertEqual(DONE, [], "a handler of a locked step sent straight runs nothing")
        self.assertIn("Choose a file first.", refused)
        _, refused = self._send("/t1he/table", Desk, "archive", keys=["1", "2"])
        self.assertEqual(DONE, [], "a table's action sent straight runs nothing")
        self.assertTrue(any("rows of its table" in one for one in refused), refused)

    def test_03_1377_a_raw_page_that_cannot_be_built_is_logged_once_and_what_it_held_runs_nowhere(self):
        """
        Scenario 1.1377: a raw lex_page that fails to build
        Given: a raw lex_page that asks with ui.confirm(acknowledge=) and holds a button in an open step, then fails
        When: the app starts, twice (a reload), and a tab reconnects; then both handlers are sent straight
        Then: one warning names the page; the start does not fail; the page is unknown (a leave for it resets
              nothing); the guarded handler and the one in the step are refused and run nothing, though the step is
              open
        """
        shell.lex_page("/t1he/broken", title="Broken")(broken_page)
        with self.assertLogs("lex.lex_app.reflex.ui.leave", level=logging.WARNING) as logged:
            self._start()
            self._start()
            leave.learn_all_raw()
        self.assertEqual(sum("/t1he/broken" in line for line in logged.output), 1, logged.output)
        self.assertIn("RuntimeError", logged.output[0])
        self.assertIsNone(leave.page("/t1he/broken"), "a page that cannot be built is unknown")
        self._send("/t1he/broken", Desk, "purge_late", key=1)
        toasts, refused = self._send("/t1he/broken", Desk, "stuck")
        self.assertEqual(DONE, [], "what a page that could not be built held runs nowhere")
        self.assertTrue(refused and all("no longer current" in one for one in refused), refused)

    def test_04_1378_a_group_tick_is_something_a_table_asks_for(self):
        """
        Scenario 1.1378: ui.table(group_tick=True)
        Given: a table grouped by folder with select="many"
        When: it is built without group_tick=, and with it; group_tick= is given without select="many", without
              group_by=, and as something that is no bool
        Then: without it the group rows carry no tick and no count of tickable rows, and the state has no group tick
              handler; with it each group row has the tick; the three wrong ones are refused naming what is missing
        """
        plain = grouped(select="many")
        text = str(plain.build(Build(page="docs", route="/t1he/plain", caption="Documents")))
        self.assertNotIn("data-lex-group-tick", text)
        plain_state = rows_table._CACHE_BY_TABLE[plain]
        self.assertFalse(hasattr(plain_state, "tick_group"), "no group tick without asking")
        opted = grouped(select="many", group_tick=True)
        self.assertIn("data-lex-group-tick", str(opted.build(Build(page="docs", route="/t1he/opted",
                                                                   caption="Documents"))))
        state = rows_table._CACHE_BY_TABLE[opted]

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/t1he/plain")
                await (await h.send(plain_state, "open"))
                a = _groups(await h._state(plain_state))
                await h.open_tab("/t1he/opted")
                await (await h.send(state, "open"))
                return a, _groups(await h._state(state))

        without, with_tick = asyncio.run(scenario())
        self.assertNotIn("_tickable", without["Contracts"])
        self.assertEqual(with_tick["Contracts"]["_tickable"], 3)
        for what, make in {"one": lambda: grouped(select="one", group_tick=True),
                           "none": lambda: grouped(group_tick=True),
                           "no group_by": lambda: ui.table(Folders.documents, columns=["name"], select="many",
                                                           group_tick=True)}.items():
            with self.subTest(what=what), self.assertRaises(PageError) as refused:
                make().build(Build(page="docs", route=f"/t1he/wrong-{what}", caption="Documents"))
            self.assertTrue("group_tick" in str(refused.exception), str(refused.exception))
        with self.assertRaises(TypeError):
            grouped(select="many", group_tick="yes")

    def test_05_1379_a_groups_cells_and_tick_follow_every_row_not_the_page_and_the_cap(self):
        """
        Scenario 1.1379: group cells beyond the page; the tick and the selection cap
        Given: a table of two rows a page whose Contracts group has three rows, with group_cells sum and
               group_tick=True; the selection cap set to one row
        When: the table opens on its first page; Contracts is ticked
        Then: Contracts' sum is over its three rows (35.00), not the page's two; the tick takes one row only (the
              cap), and the group shows "some"
        """
        table = grouped(select="many", group_tick=True, page_size=2)
        table.build(Build(page="docs", route="/t1he/paged", caption="Documents"))
        state = rows_table._CACHE_BY_TABLE[table]

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/t1he/paged")
                await (await h.send(state, "open"))
                live = await h._state(state)
                cells = _groups(live)["Contracts"]["_cells"]
                with patch.object(state, "max_selected", 1):
                    await (await h.send(state, "tick_group", value="Contracts"))
                    live = await h._state(state)
                    return cells, sorted(live.selected_ids), dict(live.group_ticks)

        cells, selected, ticks = asyncio.run(scenario())
        self.assertEqual(cells["amount"], "35.00", "all three rows of the group, not the two of the page")
        self.assertEqual(selected, ["1"], "the cap is one row")
        self.assertEqual(ticks, {"Contracts": "some"})

    def test_06_1380_a_leave_passes_to_by_name_and_a_custom_follow_up_takes_the_outcome(self):
        """
        Scenario 1.1380: on_leave(to=) and on_end= a @ui.custom handler
        Given: a page whose on_leave takes `to`; jobs whose on_end= names a
               @ui.custom handler taking the outcome, and one taking nothing
        When: the tab leaves for an address, and for no address; the classes are declared
        Then: on_leave is called with `to=` the address, and with "" when there is none (never the page's route);
              the handler taking nothing is refused for on_end=, the one taking the outcome is kept
        """

        class Wherever(ui.State):
            @ui.action
            def left(self, to: str = "x"):
                return None

            @ui.action
            def left_any(self, **kwargs):
                return None

        self.assertTrue(leave.takes_to(Wherever.left))
        self.assertFalse(leave.takes_to(Wherever.left_any), "Reflex cannot give `to` to a **kwargs handler")
        for handler, want in ((Wherever.left, "/t1he/b?x=1"), (Wherever.left, "")):
            with self.subTest(handler=handler.fn.__name__, to=want):
                leave._PAGES["/t1he/a"] = leave.PageStates(frozenset(), drops=True, on_leave=handler)
                leave._PAGES["/t1he/b"] = leave.PageStates(frozenset(), drops=False)
                state = SimpleNamespace(_ui_leave_pending=[], _ui_leave_seq=0, _ui_leaving=[])
                events = leave.on_open(state, "/t1he/a", "/t1he/b", want)
                self.assertIn("to", str(events[0]))
                self.assertIn(f'"{want}"' if want else '""', str(events[0]))
                self.assertNotIn("/t1he/b\"", str(events[0]) if not want else "")

        with self.assertRaises(TypeError) as refused:
            class Quiet(ui.State):
                @ui.custom
                def after(self):
                    return None

                @ui.job(workspace=SPACE, on_end="after")
                def run(self):
                    return None
        self.assertIn("taking the outcome", str(refused.exception))

        class Loud(ui.State):
            @ui.custom
            def after(self, outcome: dict):
                return None

            @ui.job(workspace=SPACE, on_end="after")
            def run(self):
                return None

        self.assertTrue(hasattr(Loud, "run"))

    def test_07_1381_a_functions_key_is_its_module_and_name_not_its_files_path(self):
        """
        Scenario 1.1381: data.stable of a function
        Given: the same function compiled from two different files (as two checkouts of a project hold it)
        When: each is keyed with data.stable
        Then: the keys are equal; a function with other code, or a same-named one in another module, differs
        """
        source = "def pick(row):\n    return row['x'] + 1\n"
        keys = []
        for path in ("/checkout-a/app/rules.py", "/other/place/rules.py"):
            namespace: dict = {"__name__": "t1he_rules"}
            exec(compile(source, path, "exec"), namespace)  # noqa: S102 - the same code, two paths
            keys.append(data.stable(namespace["pick"]))
        self.assertEqual(keys[0], keys[1])
        self.assertNotIn("/checkout-a", repr(keys[0]))
        namespace = {"__name__": "t1he_rules"}
        exec(compile("def pick(row):\n    return row['x'] + 2\n", "/checkout-a/app/rules.py", "exec"), namespace)
        self.assertNotEqual(data.stable(namespace["pick"]), keys[0])
        namespace = {"__name__": "t1he_elsewhere"}
        exec(compile(source, "/checkout-a/app/rules.py", "exec"), namespace)
        self.assertNotEqual(data.stable(namespace["pick"]), keys[0])
        self.assertIsInstance(data.stable(types.SimpleNamespace), (str, tuple))
