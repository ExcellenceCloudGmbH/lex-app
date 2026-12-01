"""Family C as reviewed: a failed read of a table's rows is a classified failure; a handler a table holds lives only
in its table and is forgotten when its page is built again; kept filters are named by what the table declares and
bound to the person; RFDS's builder is swapped only as lex.ui reads it; needs= buttons with confirm= and ask=.

Intent: a table's action reads the table's rows to check its keys; when that read fails, the person is told with a
reference, as for any failure of the action, and nothing runs. A handler a table gives its rows to cannot also be a
plain button or form elsewhere, where it would be refused at run time -- the page is refused when built instead,
in either order -- and a page compiled again forgets what its last build held. The browser's entry for a table's
kept filters is named the same in every process and applies only to the person it was kept for. A regression lets
a read's exception escape, refuses a moved handler, shares kept filters between people, or names them by code.
Cluster 1gr -- scenarios 1.1308-1.1316. Type: U.
Covers: lex/lex_app/reflex/ui/handlers.py (action/job: table_actions failures, the spinner's key),
lex/lex_app/reflex/ui/table_actions.py (hold, placed, forget, given), lex/lex_app/reflex/ui/pages/steps.py (placed),
lex/lex_app/reflex/ui/pages/declare.py (_build_page), lex/lex_app/reflex/ui/pages/rows_table.py (remembered_name,
RememberRows), lex/lex_app/reflex/ui/pages/table_parts.py (data_table guard, unasked), lex/lex_app/reflex/ui/pages/
forms.py (searched options), lex/lex_app/reflex/ui/testing.py (rows view=, key=).
Run: python -m lex pytest lex/test_project/tests/init/test_1gr_ui_tables_review_fixes.py -v
"""

from __future__ import annotations

import asyncio
import importlib
import os
import subprocess
import sys
import threading
import time
from unittest import mock

import pytest

from lex import ui
from lex.lex_app.reflex.ui import table_actions, testing
from lex.lex_app.reflex.ui.pages import declare, rows_table
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.test_project.tests.init.test_1eb_ui_frame_nav import FrameCase

pytestmark = pytest.mark.init

RAN: list = []
BROKEN = {"on": False}
GATE = threading.Event()
LAYOUT = {"table": True}


class ReviewState(ui.State):
    """Rows, actions a table holds, and handlers placed elsewhere."""

    @ui.rows
    def items(self):
        if BROKEN["on"]:
            raise RuntimeError("the item store is away")
        return [{"id": n, "name": f"Item {n}", "kind": "a" if n == 1 else "b"} for n in (1, 2)]

    @ui.rows
    def viewed(self, view):
        return []

    @ui.rows
    def details(self, key):
        return [{"line": f"{key}.1"}]

    @ui.action
    def act(self, keys):
        RAN.append(("act", list(keys)))

    @ui.job
    def act_later(self, keys):
        RAN.append(("act_later", list(keys)))

    @ui.action
    def confirmed(self, keys):
        RAN.append(("confirmed", list(keys)))

    @ui.action
    def asked(self, keys, values):
        RAN.append(("asked", list(keys), values["note"]))

    @ui.job
    def asked_later(self, keys, values):
        GATE.wait(5)
        RAN.append(("asked_later", list(keys)))

    @ui.action
    def moved(self, keys):
        RAN.append(("moved", keys))

    @ui.action
    def shared(self, keys):
        RAN.append("shared")

    @ui.action
    def shared_group(self, group):
        RAN.append("shared_group")

    @ui.action
    def shared_toggle(self, key, on):
        RAN.append("shared_toggle")

    @ui.action
    def save(self, values):
        RAN.append("save")

    @ui.action
    def only_b(self, keys):
        RAN.append("only_b")


def kept_table():
    """A table whose filters are kept in the browser (also built in a second process by 1.1311)."""
    return ui.table(ReviewState.items, columns=["name", "kind"], filters=["kind"], remember="browser")


def _token(state) -> str:
    return table_actions.TOKEN + state.get_full_name()


def _built(table, route):
    table.build(Build(page="review", route=route, caption="Items"))
    return rows_table._CACHE_BY_TABLE[table]


def _session(route, steps, user="anna"):
    async def scenario():
        async with testing.Harness(user=user) as h:
            await h.open_tab(route)
            return await steps(h)

    return asyncio.run(scenario())


def _refused(h) -> list:
    return [o.message for o in h.outcomes if o.kind == "refused"]


def moved_page():
    if LAYOUT["table"]:
        return ui.record(title="Moved", sections=[ui.section("Items", ui.table(
            ReviewState.items, columns=["name"], select="many",
            actions=[ui.button("Move", ReviewState.moved, needs="many")]))])
    return ui.record(title="Moved", sections=[ui.section("Items", ui.button("Move", ReviewState.moved, "x"))])


class TestCluster01gr_TablesReviewFixes(FrameCase):
    """Cluster 1gr: family C as reviewed."""

    def setUp(self):
        super().setUp()
        RAN.clear()
        BROKEN["on"] = False
        GATE.clear()
        LAYOUT["table"] = True
        self.addCleanup(GATE.set)

    def test_01_1308_a_failed_read_of_the_tables_rows_is_a_classified_failure(self):
        """
        Scenario 1.1308 (I-1): table_actions.given failing otherwise than with a refusal
        Given: a table holding act (an action) and act_later (a job); a row ticked
        When: the rows handler fails when the rows are read again (kept rows dropped) and act, then act_later, are sent
        Then: each ends as an error outcome with a reference, after the rows handler's own failure (the exception's
              text never shown); neither body ran
        """
        table = ui.table(ReviewState.items, columns=["name"], select="many", actions=[
            ui.button("Act", ReviewState.act, needs="many"), ui.button("Later", ReviewState.act_later, needs="many")])
        state = _built(table, "/review-broken")

        async def steps(h):
            await (await h.send(state, "open"))
            await (await h.send(state, "toggle_row", row_id="1"))
            BROKEN["on"] = True
            rows_table._KEPT.clear()
            await (await h.send(ReviewState, "act", keys=_token(state)))
            await (await h.send(ReviewState, "act_later", keys=_token(state))).wait_all()
            return [(o.kind, o.reference, o.message) for o in h.outcomes if o.kind != "ok"]

        outcomes = _session("/review-broken", steps)
        # The rows handler's failure, then the action's -- for each of act and act_later.
        self.assertEqual([kind for kind, _, _ in outcomes], ["error"] * 4, outcomes)
        self.assertEqual(len({reference for _, reference, _ in outcomes}), 4, "each with a reference of its own")
        self.assertFalse(any("item store" in message for _, _, message in outcomes))
        self.assertEqual(RAN, [])

    def test_02_1309_a_page_built_again_forgets_what_its_tables_held(self):
        """
        Scenario 1.1309 (I-2a): table_actions keyed by route, forgotten by _build_page
        Given: a @ui.page whose table holds `moved` as a needs= action; the page is compiled once
        When: the page function changes (`moved` becomes a plain button with a value) and it is compiled again
        Then: the second build is not refused; `moved` is no longer held by a table, so a plain call runs it
        """
        ui.page("/review-moved")(moved_page)
        declare.finalize()
        compiled = self.page_named("/review-moved")
        compiled()

        async def steps(h):
            await (await h.send(ReviewState, "moved", keys="x"))
            return _refused(h)

        held = _session("/review-moved", steps)
        self.assertEqual(RAN, [], "held by the table: a call that does not come from its rows does not run")
        self.assertTrue(held, "and is refused")
        LAYOUT["table"] = False
        compiled()
        self.assertEqual(_session("/review-moved", steps), [], "the new build's plain button: not refused")
        self.assertEqual(RAN, [("moved", "x")], "forgotten with the old build: a plain call runs")

    def test_03_1310_a_handler_a_table_holds_is_used_nowhere_else(self):
        """
        Scenario 1.1310 (I-2b): placement outside a table refused at build, in either order
        Given: shared (a toolbar action), shared_group (a group action), shared_toggle (a card's switch)
        When: each table is built and then the handler is placed as a plain button elsewhere; and the other order:
              a plain button first, then the table
        Then: every second build is refused, saying to give the other use a handler of its own
        """
        tables = (
            lambda route: ui.table(ReviewState.items, columns=["name"], select="many",
                                   actions=[ui.button("Shared", ReviewState.shared, needs="many")]),
            lambda route: ui.table(ReviewState.items, columns=["name"], group_by="kind",
                                   group_actions=[ui.button("Shared", ReviewState.shared_group)]),
            lambda route: ui.cards(ReviewState.items, title="name",
                                   toggle=ui.toggle("kind", ReviewState.shared_toggle)),
        )
        handlers = (ReviewState.shared, ReviewState.shared_group, ReviewState.shared_toggle)
        # The values each handler takes, so a plain button of it builds (B10: a missing value is refused at build).
        given = (("1",), ("1",), ("1", True))
        for index, (made, handler) in enumerate(zip(tables, handlers)):
            with self.subTest(index=index, order="table first"):
                made(None).build(Build(page="t", route=f"/held-{index}"))
                with self.assertRaises(PageError) as caught:
                    ui.section("Elsewhere", ui.button("Plain", handler, *given[index])).build(
                        Build(page="p", route=f"/plain-{index}"))
                self.assertIn("a handler of its own", str(caught.exception))
                table_actions.forget(f"/held-{index}")
            with self.subTest(index=index, order="plain first"):
                ui.section("Elsewhere", ui.button("Plain", handler, *given[index])).build(
                    Build(page="p", route=f"/plain-first-{index}"))
                with self.assertRaises(PageError) as caught:
                    made(None).build(Build(page="t", route=f"/held-after-{index}"))
                self.assertIn("a handler of its own", str(caught.exception))
                table_actions.forget(f"/plain-first-{index}")
                table_actions.forget(f"/plain-{index}")

    def test_04_1311_the_kept_filters_name_is_the_same_in_every_process(self):
        """
        Scenario 1.1311 (M3): the browser entry's name digests what the table declares
        Given: kept_table() (a column filter, remember="browser")
        When: it is built here and in a second Python process
        Then: both name the entry alike, "lex.ui.table.<handler>.<digest>", with no path and no class counter
        """
        here = _kept(kept_table()).get_fields()["remembered"].default.name
        script = ("import django; django.setup()\n"
                  "from lex.lex_app.reflex.ui.pages import rows_table\n"
                  "from lex.lex_app.reflex.ui.pages.parts import Build\n"
                  f"m = __import__({__name__!r}, fromlist=['kept_table'])\n"
                  "t = m.kept_table(); t.build(Build(page='kept', route='/kept'))\n"
                  "print(rows_table._CACHE_BY_TABLE[t].get_fields()['remembered'].default.name)\n")
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
        there = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, env=env,
                               cwd=os.getcwd(), timeout=300)
        self.assertEqual(there.returncode, 0, there.stderr[-2000:])
        self.assertEqual(there.stdout.strip().splitlines()[-1], here)
        self.assertTrue(here.startswith("lex.ui.table."), here)
        self.assertNotIn("/", here)
        self.assertNotIn("RowsTable_", here)

    def test_05_1312_kept_filters_apply_only_to_the_person_they_were_kept_for(self):
        """
        Scenario 1.1312 (M4): the entry carries a digest of the signed-in person
        Given: kept_table(); anna chose kind "a", so the browser keeps it
        When: the same browser entry comes back for bob, and then for anna
        Then: bob's table opens unfiltered; anna's opens with kind "a"
        """
        state = _kept(kept_table())

        async def anna_keeps(h):
            await (await h.send(state, "open"))
            await (await h.send(state, "set_choice", field="kind", value="a"))
            return (await h._state(state)).remembered

        kept = _session("/kept", anna_keeps)

        def opens_with(user):
            async def steps(h):
                live = await h._state(state)
                live.remembered, live.chosen, live.filters = kept, {}, {}
                await (await h.send(state, "open"))
                return dict((await h._state(state)).chosen)

            return _session("/kept", steps, user=user)

        self.assertEqual(opens_with("bob"), {}, "another person's kept filters do not apply")
        self.assertEqual(opens_with("anna"), {"kind": "a"})

    def test_06_1313_confirm_and_ask_on_a_needs_button(self):
        """
        Scenario 1.1313 (M6): a needs= button with confirm= and with ask=
        Given: confirmed (confirm=), asked (ask=[note]) and asked_later (a job, ask=) as toolbar actions; rows ticked
        When: the table is built; each is sent as its dialog sends it (the token, then the dialog's values)
        Then: the dialogs are built; confirmed gets the keys; asked gets the keys and the note, checked as a form's
              values (a missing required note refused in place); while asked_later runs, its spinner is keyed by
              the token its button sent
        """
        table = ui.table(ReviewState.items, columns=["name"], select="many", actions=[
            ui.button("Confirm", ReviewState.confirmed, needs="many", confirm="Send these?"),
            ui.button("Ask", ReviewState.asked, needs="many", ask=[ui.field("note", required=True)]),
            ui.button("Later", ReviewState.asked_later, needs="many", ask=[ui.field("note")])])
        state = _built(table, "/review-asked")

        async def steps(h):
            await (await h.send(state, "open"))
            for key in ("1", "2"):
                await (await h.send(state, "toggle_row", row_id=key))
            await (await h.send(ReviewState, "confirmed", keys=_token(state)))
            await (await h.send(ReviewState, "asked", keys=_token(state), values={}))
            invalid = dict((await h._state(ui.State)).ui_invalid)
            await (await h.send(ReviewState, "asked", keys=_token(state), values={"note": "soon"}))
            job = await h.send(ReviewState, "asked_later", keys=_token(state), values={"note": "x"})
            deadline = time.monotonic() + 5
            running = []
            while not running and time.monotonic() < deadline:
                running = list(dict((await h._state(ui.State)).ui_running).get("ReviewState.asked_later", []))
                await asyncio.sleep(0.01)
            GATE.set()
            await job.wait_all()
            return invalid, running

        invalid, running = _session("/review-asked", steps)
        self.assertTrue(any(name.endswith("note") for name in invalid), invalid)
        self.assertEqual(RAN[:2], [("confirmed", ["1", "2"]), ("asked", ["1", "2"], "soon")])
        self.assertEqual(running, [_token(state)], "the button's spinner: keyed by its token")

    def test_07_1314_a_rows_handler_taking_what_nothing_gives_is_refused(self):
        """
        Scenario 1.1314 (M7): view and key only where they are given; ui.testing.rows gives them
        Given: viewed (takes view) and details (takes key)
        When: a table over viewed without chips, a table and cards over details, a searched field over viewed are
              built; ui.testing.rows is asked with view= and key=
        Then: each build is refused saying what to write; ui.testing.rows passes view and key to the handler
        """
        for made in (lambda: ui.table(ReviewState.viewed, columns=["name"]),
                     lambda: ui.table(ReviewState.details, columns=["line"]),
                     lambda: ui.cards(ReviewState.details, title="line"),
                     lambda: ui.form(title="F", submit=ReviewState.save, fields=[
                         ui.field("item", options=ReviewState.viewed)])):
            with self.subTest(made=made), self.assertRaises(PageError) as caught:
                made().build(Build(page="r", route="/review-unasked"))
            self.assertRegex(str(caught.exception), "`view`|`key`")
        self.assertEqual(testing.rows(ReviewState.details, key="7"), [{"line": "7.1"}])
        self.assertEqual(testing.rows(ReviewState.viewed, view={"scope": "mine"}), [])

    def test_08_1315_a_token_of_a_table_that_does_not_hold_the_handler_is_refused(self):
        """
        Scenario 1.1315 (M9): the token names another table
        Given: table A holds act; table B holds only_b
        When: only_b is sent with A's token (A has a row ticked), and act with B's
        Then: both are refused "This action works on the rows of its table: use it from there."; neither ran
        """
        a = _built(ui.table(ReviewState.items, columns=["name"], select="many",
                            actions=[ui.button("Act", ReviewState.act, needs="many")]), "/review-a")
        b = _built(ui.table(ReviewState.items, columns=["name", "kind"], select="many",
                            actions=[ui.button("B", ReviewState.only_b, needs="many")]), "/review-b")

        async def steps(h):
            await (await h.send(a, "open"))
            await (await h.send(a, "toggle_row", row_id="1"))
            await (await h.send(ReviewState, "only_b", keys=_token(a)))
            await (await h.send(ReviewState, "act", keys=_token(b)))
            return _refused(h)

        self.assertEqual(_session("/review-a", steps),
                         ["This action works on the rows of its table: use it from there."] * 2)
        self.assertEqual(RAN, [])

    def test_09_1316_rfds_builder_swapped_only_as_lex_ui_reads_it(self):
        """
        Scenario 1.1316 (M5): the guard and the lock around RFDS's builder
        Given: a table with select_if= (drawn by RFDS's builder, swapped for the call)
        When: RFDS's data_table no longer uses `_Builder`; then as it is
        Then: the build stops with "RFDS's data table is not built as lex.ui reads it"; as it is, it builds and the
              builder is put back; eight builds at once on threads all build, and RFDS's builder is its own after
        """
        module = importlib.import_module("rfds.components.tables.data_table")

        original, base = module.data_table, module._Builder

        def drawn_otherwise(**kwargs):
            return original(**kwargs)

        made = lambda: ui.table(ReviewState.items, columns=["name"], select="many", select_if="kind")  # noqa: E731
        with mock.patch.object(module, "data_table", drawn_otherwise), self.assertRaises(RuntimeError) as caught:
            made().build(Build(page="r", route="/review-guard"))
        self.assertIn("not built as lex.ui reads it", str(caught.exception))
        made().build(Build(page="r", route="/review-guard"))
        self.assertIs(module._Builder, base, "put back after the call")
        failures: list = []

        def build(n):
            try:
                made().build(Build(page=f"r{n}", route=f"/review-guard-{n}"))
            except Exception as wrong:  # noqa: BLE001 - collected: the assertion names it
                failures.append(repr(wrong))

        threads = [threading.Thread(target=build, args=(n,)) for n in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertEqual(failures, [], "builds at once each swap RFDS's builder in turn")
        self.assertIs(module._Builder, base, "and RFDS's own builder is back after them")


def _kept(table):
    table.build(Build(page="kept", route="/kept", caption="Items"))
    return rows_table._CACHE_BY_TABLE[table]

