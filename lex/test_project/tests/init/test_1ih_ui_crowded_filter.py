"""lex.ui final review, fix batch B13 (R60): a filtered column with too many values loses its dropdown, not the table.

Intent: a dropdown offers at most 50 values. A `@ui.rows` table whose filtered column comes to hold more -- the data
grew in production -- still shows its rows: that one column shows no dropdown, a warning names the column once in
the log, and a choice made on the column before it grew is let go, so no row stays hidden by a filter the user can
no longer see or clear. The table's other dropdowns keep working, and the dropdown comes back once the column holds
50 values or fewer again. A regression shows "Something went wrong" instead of the rows (the behaviour before), keeps
hiding rows behind an invisible choice, or logs on every read.
Cluster 1ih -- scenarios 1.1750-1.1752. Type: U.
Covers: lex/lex_app/reflex/ui/pages/rows_table.py (_choices, _fetch_page, crowded),
lex/lex_app/reflex/ui/pages/tables.py (_toolbar: the dropdown drawn only while its column offers it).
Run: python -m lex pytest lex/test_project/tests/init/test_1ih_ui_crowded_filter.py -v
"""

from __future__ import annotations

import asyncio
import logging

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages.parts import Build

pytestmark = pytest.mark.init

FUNDS = {"n": 60}
LOGGER = "lex.lex_app.reflex.ui.pages.rows_table"


class CrowdedB13(ui.State):
    """Funds: one per row (as many as FUNDS["n"]), each open or closed."""

    @ui.rows
    def funds(self):
        return [{"id": str(n), "name": f"Row {n}", "fund": f"Fund {n:03d}", "status": "open" if n % 2 else "closed"}
                for n in range(FUNDS["n"])]


def _table():
    return ui.table(CrowdedB13.funds, columns=["name", "fund", "status"], filters=["fund", "status"])


def _state_of(table, route: str):
    table.build(Build(page="p", route=route, caption="Funds"))
    return rows_table._CACHE_BY_TABLE[table]


def _crowded_logs(records) -> list[str]:
    return [r.getMessage() for r in records if "more than a filter offers" in r.getMessage()]


class TestCluster01ih_CrowdedFilter(SimpleTestCase):
    def setUp(self) -> None:
        FUNDS["n"] = 60
        getattr(rows_table, "_CROWDED_LOGGED", set()).clear()      # logged once per process: start afresh

    # -- 1.1750 -------------------------------------------------------------------------------------
    def test_1_1750_too_many_values_drop_the_dropdown_not_the_table(self) -> None:
        """
        Scenario 1.1750: a filtered column holding more than 50 values shows the rows, not an error.
        Given: a rows table filtered by `fund` (60 different funds) and by `status` (open, closed).
        When:  the table opens, and reads again twice.
        Then:  it shows all 60 rows with no error; `status` offers its values and `fund` offers none (the column is
               named as crowded); the log warns once, naming the column, not on every read.
        """
        state = _state_of(_table(), "/b13-crowded")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b13-crowded")
                await (await h.send(state, "open"))
                await (await h.send(state, "reread"))
                await (await h.send(state, "reread"))
                live = await h._state(state)
                return (live.total_rows, len(live.page_rows), dict(live.choices), list(live.crowded),
                        list(h.outcomes))

        with self.assertLogs(LOGGER, level=logging.WARNING) as logs:
            total, shown, choices, crowded, outcomes = asyncio.run(scenario())
        self.assertEqual(total, 60, "every row is there")
        self.assertEqual(shown, 25, "the first page shows")
        self.assertEqual([o for o in outcomes if getattr(o, "kind", "ok") != "ok"], [], "nothing failed")
        self.assertNotIn("fund", choices, "the crowded column offers no dropdown values")
        self.assertEqual([c["value"] for c in choices["status"]], [rows_table.ALL, "closed", "open"],
                         "the other dropdown works as before")
        self.assertEqual(crowded, ["fund"])
        warned = _crowded_logs(logs.records)
        self.assertEqual(len(warned), 1, f"logged once, not on every read: {warned}")
        self.assertIn("'fund' has 60 different values", warned[0])
        self.assertIn("CrowdedB13.funds", warned[0], "the log names the rows handler")

    # -- 1.1751 -------------------------------------------------------------------------------------
    def test_1_1751_a_choice_on_the_grown_column_is_let_go(self) -> None:
        """
        Scenario 1.1751: a choice made while the column offered it stops filtering once the column has too many.
        Given: the table with 10 funds; the user chooses "Fund 003" and status "open".
        When:  the data grows to 60 funds and the table reads again; then shrinks to 10 and reads again.
        Then:  while small the choice filters to its one row; once grown the fund choice is let go (every open row
               shows: 30) while the status choice stays; once small again the fund dropdown is offered again.
        """
        FUNDS["n"] = 10
        state = _state_of(_table(), "/b13-grown")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b13-grown")
                await (await h.send(state, "open"))
                await (await h.send(state, "set_choice", field="status", value="open"))
                await (await h.send(state, "set_choice", field="fund", value="Fund 003"))
                small = await h._state(state)
                before = ([r["name"] for r in small.page_rows], dict(small.chosen))
                FUNDS["n"] = 60
                await (await h.send(state, "reread"))
                grown = await h._state(state)
                after = (grown.total_rows, dict(grown.chosen), sorted(grown.filters), list(grown.crowded))
                FUNDS["n"] = 10
                await (await h.send(state, "reread"))
                again = await h._state(state)
                return before, after, (list(again.crowded), len(again.choices.get("fund", [])), again.total_rows)

        with self.assertLogs(LOGGER, level=logging.WARNING):
            before, after, again = asyncio.run(scenario())
        self.assertEqual(before, (["Row 3"], {"status": "open", "fund": "Fund 003"}), "the choice filters while small")
        self.assertEqual(after, (30, {"status": "open"}, ["status"], ["fund"]),
                         "the fund choice is let go, the status choice still filters")
        self.assertEqual(again, ([], 11, 5), "back under 50 values: the dropdown is offered again (All + 10 funds)")

    # -- 1.1752 -------------------------------------------------------------------------------------
    def test_1_1752_the_dropdown_is_drawn_only_while_its_column_offers_it(self) -> None:
        """
        Scenario 1.1752: the page draws a rows table's dropdown under the condition that its column is not crowded.
        Given: the rows table filtered by `fund` and `status`.
        When:  the page part is built.
        Then:  each dropdown (`filter_fund`, `filter_status`) is drawn inside a condition on the state's `crowded`
               list, so a crowded column draws nothing and the toolbar keeps the other dropdown.
        """
        table = _table()
        built = table.build(Build(page="p", route="/b13-drawn", caption="Funds"))
        state = rows_table._CACHE_BY_TABLE[table]
        conds = []

        def walk(component):
            if type(component).__name__ == "Cond":
                conds.append(str(component))
            for child in getattr(component, "children", []) or []:
                walk(child)

        walk(built)
        crowded = state.crowded._js_expr
        for name in ("filter_fund", "filter_status"):
            wrapped = [c for c in conds if name in c and crowded in c]
            self.assertTrue(wrapped, f"{name} is drawn under a condition on {crowded}")
