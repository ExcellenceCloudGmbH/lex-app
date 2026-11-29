"""ui.table(select=, select_if=, actions=[ui.button(..., needs=)]): rows ticked and acted on, keys checked on the server.

Intent: "send reminders to these five", "open this one" -- written by hand that is a tick column, a selected-keys
field, a toolbar whose buttons grey out, and a handler that trusts the keys the browser sent. Declared, the table
ticks rows, the toolbar's actions say why they wait ("Choose a row in the table first.", "Choose one row."), and the
handler is given `keys` taken from the table's state and checked against the rows the table holds now: a key the
browser made up, a row that went, a row `select_if` refuses, or a call that does not come from its table is refused
before the handler runs. The ticks belong to the visit. A regression trusts the browser's keys, runs an action with
nothing ticked, keeps ticks across visits, or changes a table without select=.
Cluster 1gm -- scenarios 1.1291-1.1295. Type: U.
Covers: lex/lex_app/reflex/ui/pages/table_parts.py (toolbar_actions, data_table, rows_options),
lex/lex_app/reflex/ui/pages/rows_table.py (SelectRows, chosen_keys, current, _new_visit),
lex/lex_app/reflex/ui/table_actions.py (hold, given), lex/lex_app/reflex/ui/handlers.py (action/job: given),
lex/lex_app/reflex/ui/pages/vocab.py (ui.button needs=).
Run: python -m lex pytest lex/test_project/tests/init/test_1gm_ui_table_select.py -v
"""

from __future__ import annotations

import asyncio

import pytest
from django.contrib.auth.models import Group
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import table_actions, testing
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages.parts import Build, PageError

pytestmark = pytest.mark.init

GOT: list = []
HIDDEN: set = set()
ROWS = [{"id": 1, "name": "Ada", "can_send": True}, {"id": 2, "name": "Grace", "can_send": True},
        {"id": 3, "name": "Alan", "can_send": False}]


class InviteState(ui.State):
    """People to remind; one cannot be reminded."""

    gone: bool = False

    @ui.rows
    def people(self):
        return [row for row in ROWS if not (self.gone and row["id"] == 2) and row["id"] not in HIDDEN]

    @ui.action
    def remind(self, keys):
        GOT.append(("remind", list(keys)))

    @ui.action
    def open_one(self, key):
        GOT.append(("open", key))

    @ui.job
    def export(self, keys):
        GOT.append(("export", list(keys)))

    @ui.action
    def drop(self):
        self.gone = True

    @ui.action
    def wrong(self, rows):
        GOT.append(rows)


def people_table():
    return ui.table(InviteState.people, columns=["name"], select="many", select_if="can_send", actions=[
        ui.button("Remind", InviteState.remind, needs="many"), ui.button("Open", InviteState.open_one, needs="one"),
        ui.button("Export", InviteState.export, needs="many")])


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _built(route: str = "/people"):
    table = people_table()
    text = _text(table.build(Build(page="people", route=route, caption="People")))
    return text, rows_table._CACHE_BY_TABLE[table]


def _session(state, steps, route="/people"):
    async def scenario():
        async with testing.Harness(user="anna") as h:
            await h.open_tab(route)
            await (await h.send(state, "open"))
            return await steps(h)

    return asyncio.run(scenario())


def _token(state) -> str:
    return table_actions.TOKEN + state.get_full_name()


def _refused(h) -> list:
    return [o.message for o in h.outcomes if o.kind == "refused"]


class TestCluster01gm_TableSelect(SimpleTestCase):
    """Cluster 1gm: selection and the actions that need it."""

    def setUp(self):
        GOT.clear()
        HIDDEN.clear()

    def test_01_1291_a_tick_column_and_a_toolbar_whose_actions_say_why_they_wait(self):
        """
        Scenario 1.1291: the built table
        Given: InviteState's people (Alan may not be ticked) and remind/open_one/export actions
        When: a table with select="many", select_if= and three needs= actions is built
        Then: RFDS's tick column and page tick bound to the table's own state; each row's tick greyed where
              can_send is false; the toolbar holds the actions, greyed with "Choose a row in the table first." /
              "Choose one row." from the count of ticks, the count and Clear selection; each click names the
              table (the token), never a key
        """
        text, state = _built()
        name = state.get_full_name()
        for needle, why in (('"data-slot":"rfds-data-table-select-all"', "RFDS's page tick"),
                            (f"{name}.toggle_row", "a row's tick asks the table's state"),
                            ("can_send", "the greyed tick reads the row's field"),
                            ("Choose a row in the table first.", "the many-action's reason"),
                            ("Choose one row.", "the one-action's reason"),
                            ("selection_count", "greyed by the count"),
                            ("Clear selection", "the count and Clear"),
                            (_token(state), "the click names the table")):
            with self.subTest(why=why):
                self.assertIn(needle, text)
        plain = _text(ui.table(InviteState.people, columns=["name"]).build(Build(page="p", route="/plain")))
        self.assertNotIn("toggle_row", plain, "a table without select= is as before")

    def test_02_1292_the_handler_gets_the_ticked_keys_checked_against_the_rows_now(self):
        """
        Scenario 1.1292: remind (needs="many") and export (a job)
        Given: the table open with Ada, Grace and Alan (Alan may not be ticked)
        When: Ada, Alan and a made-up key are ticked, then Grace; the page's tick; remind and export are sent as the
              browser sends them (the token)
        Then: Alan and the made-up key are never ticked; remind and export get ["1", "2"]; the page's tick ticks
              only the rows that may be ticked
        """
        _, state = _built()

        async def steps(h):
            for key in ("1", "3", "99", "2"):
                await (await h.send(state, "toggle_row", row_id=key))
            ticked = list((await h._state(state)).selected_ids)
            await (await h.send(InviteState, "remind", keys=_token(state)))
            await (await h.send(InviteState, "export", keys=_token(state))).wait_all()
            await (await h.send(state, "clear_selection"))
            await (await h.send(state, "select_page", ids=["1", "2", "3"]))
            return ticked, list((await h._state(state)).selected_ids), _refused(h)

        ticked, paged, refused = _session(state, steps)
        self.assertEqual(ticked, ["1", "2"])
        self.assertEqual(GOT, [("remind", ["1", "2"]), ("export", ["1", "2"])])
        self.assertEqual(paged, ["1", "2"])
        self.assertEqual(refused, [])

    def test_03_1293_nothing_ticked_too_many_a_gone_row_or_another_caller_is_refused(self):
        """
        Scenario 1.1293: the refusals, before the handler runs
        When: remind is sent with nothing ticked; open_one with two ticked; remind straight (a made-up list, no
              token); `drop` (a handler of the state) removes Grace while ticked, and the table reads again; then
              Ada leaves the rows the table holds while ticked (read again when next used) and remind is sent
        Then: "Choose a row in the table first.", "Choose one row.", "This action works on the rows of its table: use
              it from there."; Grace's tick is dropped when the table reads again, so remind gets ["1"]; Ada's tick,
              no longer among the rows, is refused with "A row you chose is no longer in the table..." and dropped
        """
        _, state = _built()

        async def steps(h):
            await (await h.send(InviteState, "remind", keys=_token(state)))
            for key in ("1", "2"):
                await (await h.send(state, "toggle_row", row_id=key))
            await (await h.send(InviteState, "open_one", key=_token(state)))
            await (await h.send(InviteState, "remind", keys=["1", "3"]))
            await (await h.send(InviteState, "drop"))        # Grace goes; the table reads its rows again
            await asyncio.sleep(0.05)
            after_drop = list((await h._state(state)).selected_ids)
            await (await h.send(InviteState, "remind", keys=_token(state)))
            await asyncio.sleep(0.05)                       # the table reads again after the handler
            HIDDEN.add(1)                                   # Ada goes from the source
            rows_table._KEPT.clear()                        # the rows are read again when next used
            await (await h.send(InviteState, "remind", keys=_token(state)))
            return after_drop, list((await h._state(state)).selected_ids), _refused(h)

        after_drop, left, refused = _session(state, steps)
        self.assertEqual(refused[:3], ["Choose a row in the table first.", "Choose one row.",
                                       "This action works on the rows of its table: use it from there."])
        self.assertEqual(after_drop, ["1"], "a tick on a row that went is dropped when the table reads again")
        self.assertTrue(refused[3].startswith("A row you chose is no longer in the table."), refused)
        self.assertEqual(left, [], "the gone row's tick is dropped")
        self.assertEqual(GOT, [("remind", ["1"])])

    def test_04_1294_the_ticks_belong_to_the_visit_and_one_means_one(self):
        """
        Scenario 1.1294: select="one", and a new visit
        Given: the same rows in a table with select="one"
        When: Ada is ticked, then Grace; set_selection with two keys; then the page opens again (reopen) and the table
              leaves the screen (close) after a tick
        Then: one tick at a time (Grace replaces Ada; three keys keep the first the table holds); a reopen and a
              close leave nothing ticked
        """
        table = ui.table(InviteState.people, columns=["name"], select="one",
                         actions=[ui.button("Open", InviteState.open_one, needs="one")])
        text = _text(table.build(Build(page="people", route="/people-one", caption="People")))
        state = rows_table._CACHE_BY_TABLE[table]
        self.assertNotIn('"data-slot":"rfds-data-table-select-all"', text, "one row: no page tick")

        async def steps(h):
            out = []
            for key in ("1", "2"):
                await (await h.send(state, "toggle_row", row_id=key))
            out.append(list((await h._state(state)).selected_ids))
            await (await h.send(state, "set_selection", ids=["3", "1", "2"]))
            out.append(list((await h._state(state)).selected_ids))
            await (await h.send(state, "reopen"))
            out.append(list((await h._state(state)).selected_ids))
            await (await h.send(state, "toggle_row", row_id="2"))
            await (await h.send(state, "close"))
            out.append(list((await h._state(state)).selected_ids))
            return out

        self.assertEqual(_session(state, steps, "/people-one"), [["2"], ["3"], [], []])

    def test_05_1295_misdeclarations_are_refused_when_built(self):
        """
        Scenario 1.1295: what does not fit
        Given: InviteState's handlers, one (wrong) taking `rows` instead of `keys`
        When: needs= with no select=; select_if= with no select=; a handler not taking keys; needs= outside a
              table's toolbar; select= on a model table; needs="all"; needs= with values after the handler
        Then: each is refused with what to write
        """
        cases = (
            (lambda: ui.table(InviteState.people, columns=["name"],
                              actions=[ui.button("Remind", InviteState.remind, needs="many")]), PageError, "select="),
            (lambda: ui.table(InviteState.people, columns=["name"], select_if="can_send"), PageError, "select="),
            (lambda: ui.table(InviteState.people, columns=["name"], select="many",
                              actions=[ui.button("Wrong", InviteState.wrong, needs="many")]), TypeError, "takes keys"),
            (lambda: ui.section("People", ui.button("Remind", InviteState.remind, needs="many")), PageError,
             "outside a table's toolbar"),
            (lambda: ui.table(Group, columns=["name"], select="many"), PageError, "reads the model Group"),
            (lambda: ui.button("Remind", InviteState.remind, needs="all"), ValueError, "\"one\" or \"many\""),
            (lambda: ui.button("Remind", InviteState.remind, 1, needs="many"), ValueError, "values after"),
        )
        for index, (made, error, words) in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(error) as caught:
                made().build(Build(page="people", route=f"/people-wrong-{index}", caption="People"))
            self.assertIn(words, str(caught.exception))
