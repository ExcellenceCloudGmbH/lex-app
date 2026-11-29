"""ui.chips, ui.switch_filter, ui.table(remember="browser"): what a person chose to see, asked of the rows handler,
and kept in the browser per table.

Intent: "For me / My team / All" with a count on each, "Show closed" -- choices the rows handler answers (it knows
who "me" is), switched often. The handler takes `view` and is asked again when a choice changes; a choice the table
does not offer is ignored. With remember="browser" a return to the page shows the same dropdowns, ranges, chips and
switches: they are kept in the browser's storage under a name of their own per table, and checked when they come
back like anything from the browser. A regression asks the handler without the choice, accepts a made-up choice,
forgets the view on return, or trusts a stored filter on a field the table does not filter.
Cluster 1gp -- scenarios 1.1302-1.1304. Type: U.
Covers: lex/lex_app/reflex/ui/pages/table_parts.py (chips, switch_filter, views_bar, rows_options),
lex/lex_app/reflex/ui/pages/rows_table.py (ViewRows, RememberRows, _view, state_for remembered),
lex/lex_app/reflex/ui/rows.py (a rows handler taking view).
Run: python -m lex pytest lex/test_project/tests/init/test_1gp_ui_table_chips_remember.py -v
"""

from __future__ import annotations

import asyncio
import json

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages.parts import Build, PageError

pytestmark = pytest.mark.init

VIEWS: list = []


class TaskState(ui.State):
    """Tasks for me or for all, closed ones on request."""

    counts: dict[str, int] = {"mine": 1, "all": 3}

    @ui.rows
    def tasks(self, view):
        VIEWS.append(dict(view))
        rows = [{"id": 1, "name": "Mine", "owner": "anna", "kind": "call", "closed": False},
                {"id": 2, "name": "Theirs", "owner": "bob", "kind": "mail", "closed": False},
                {"id": 3, "name": "Done", "owner": "bob", "kind": "mail", "closed": True}]
        if view["scope"] == "mine":
            rows = [row for row in rows if row["owner"] == "anna"]
        return [row for row in rows if view["closed"] or not row["closed"]]

    @ui.rows
    def plain(self):
        return []


def tasks_table(**extra):
    return ui.table(TaskState.tasks, columns=["name", "kind"], filters=[
        "kind", ui.chips("scope", {"all": "All", "mine": "For me"}, counts=TaskState.counts),
        ui.switch_filter("closed", "Show closed")], **extra)


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _names(state) -> list:
    return [row["name"] for row in state.page_rows]


class TestCluster01gp_ChipsRemember(SimpleTestCase):
    """Cluster 1gp: chips, switches and remembered filters."""

    def setUp(self):
        VIEWS.clear()

    def test_01_1302_chips_with_counts_and_a_switch_above_the_table(self):
        """
        Scenario 1.1302: the built toolbar
        Given: TaskState.tasks taking `view`, TaskState.counts, and TaskState.plain taking nothing
        When: a table with a column filter, chips with counts and a switch is built
        Then: RFDS's chips (each pressed from the state's choice, its count from TaskState.counts, a click sending
              set_chip with the value), RFDS's switch sending set_switch, the column's dropdown as before; chips on a
              handler without `view`, two chips of one name, too few choices are refused
        """
        table = tasks_table()
        text = _text(table.build(Build(page="t", route="/tasks", caption="Tasks")))
        state = rows_table._CACHE_BY_TABLE[table]
        name = state.get_full_name()
        for needle in ('"data-slot":"rfds-chip"', f"{name}.set_chip", f"{name}.set_switch", "view_chips",
                       "counts", '"data-lex-chip":"scope:mine"', '"data-slot":"rfds-switch"', "filter_kind"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        with self.assertRaises(PageError) as caught:
            ui.table(TaskState.plain, columns=["name"], filters=[ui.switch_filter("closed", "Show closed")]).build(
                Build(page="t", route="/tasks-plain"))
        self.assertIn("take `view`", str(caught.exception))
        with self.assertRaises(ValueError):
            ui.table(TaskState.tasks, columns=["name"], filters=[ui.switch_filter("closed", "A"),
                                                                 ui.switch_filter("closed", "B")])
        with self.assertRaises(TypeError):
            ui.chips("scope", {"all": "All"})

    def test_02_1303_the_rows_handler_is_asked_for_what_the_person_chose(self):
        """
        Scenario 1.1303: view, from the table's state
        When: the table opens; "mine" is chosen; a made-up chip value and an unknown switch are sent; "Show closed"
              is turned on
        Then: the handler is asked with {"scope": "all", "closed": False} first (the first chip, off), then with
              "mine", then with closed on; the made-up values change nothing and ask nothing; the rows follow
        """
        table = tasks_table()
        table.build(Build(page="t", route="/tasks-2", caption="Tasks"))
        state = rows_table._CACHE_BY_TABLE[table]

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/tasks-2")
                await (await h.send(state, "open"))
                out = [_names(await h._state(state))]
                await (await h.send(state, "set_chip", name="scope", value="mine"))
                out.append(_names(await h._state(state)))
                await (await h.send(state, "set_chip", name="scope", value="everyone"))
                await (await h.send(state, "set_switch", name="hidden", on=True))
                await (await h.send(state, "set_chip", name="scope", value="all"))
                await (await h.send(state, "set_switch", name="closed", on=True))
                out.append(_names(await h._state(state)))
                return out

        shown = asyncio.run(scenario())
        self.assertEqual(VIEWS, [{"scope": "all", "closed": False}, {"scope": "mine", "closed": False},
                                 {"scope": "all", "closed": False}, {"scope": "all", "closed": True}])
        self.assertEqual(shown, [["Mine", "Theirs"], ["Mine"], ["Mine", "Theirs", "Done"]])

    def test_03_1304_remembered_in_the_browser_per_table_and_checked_on_return(self):
        """
        Scenario 1.1304: remember="browser"
        Given: a table that keeps its filters; its browser storage name is the same in every build (no counter)
        When: the dropdown is set to "mail" and "mine" chosen; then a new visit opens with what the browser kept,
              tampered with: a filter on a field the table does not filter, a chip value it does not offer, a switch
              that is not a bool, a range on a field that is not a date column
        Then: the kept text names the dropdown, the chip and the switch; on return the dropdown and the chip come back
              and the handler is asked with "mine"; the tampered entries are dropped; remember= without filters, and
              remember="server", are refused
        """
        table = tasks_table(remember="browser")
        table.build(Build(page="t", route="/tasks-3", caption="Tasks"))
        state = rows_table._CACHE_BY_TABLE[table]
        stored_as = state.get_fields()["remembered"].default.name
        self.assertTrue(state._is_client_storage("remembered"), "kept in the browser's storage")
        self.assertTrue(stored_as.startswith("lex.ui.table."), stored_as)
        self.assertNotIn(state.__name__, stored_as, "named by the table, not by this process's class counter")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/tasks-3")
                await (await h.send(state, "open"))
                await (await h.send(state, "set_choice", field="kind", value="mail"))
                await (await h.send(state, "set_chip", name="scope", value="mine"))
                kept = (await h._state(state)).remembered
                tampered = json.loads(kept)
                tampered["chosen"]["owner"] = "bob"
                tampered["dates"] = {"name": {"start": "2026-01-01", "end": ""}}
                tampered["switches"] = {"closed": "yes"}
                live = await h._state(state)
                live.remembered = json.dumps(tampered)
                live.chosen, live.filters, live.view_chips = {}, {}, {}
                VIEWS.clear()
                await (await h.send(state, "open"))
                back = await h._state(state)
                return kept, dict(back.chosen), dict(back.filters), dict(back.view_chips), dict(back.view_switches)

        kept, chosen, filters, chips, switches = asyncio.run(scenario())
        kept = json.loads(kept)
        self.assertEqual(len(kept.pop("who")), 12, "bound to the person, by a short digest")
        self.assertEqual(kept, {"chosen": {"kind": "mail"}, "dates": {}, "chips": {"scope": "mine"}, "switches": {}})
        self.assertEqual(chosen, {"kind": "mail"})
        self.assertEqual(filters, {"kind": {"op": "eq", "value": "mail"}})
        self.assertEqual((chips, switches), ({"scope": "mine"}, {}))
        self.assertEqual(VIEWS[0], {"scope": "mine", "closed": False})
        for made, error in ((lambda: ui.table(TaskState.plain, columns=["name"], remember="browser"), PageError),
                            (lambda: tasks_table(remember="server"), ValueError)):
            with self.subTest(error=error), self.assertRaises(error):
                made().build(Build(page="t", route="/tasks-wrong"))
