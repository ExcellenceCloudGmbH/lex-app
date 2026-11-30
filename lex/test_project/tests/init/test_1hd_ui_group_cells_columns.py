"""ui.table group rows with cells, a second line and a tick; ui.column(hidden=) and visible=.

Intent: the old grouped lists a project moves to ui.table show more on a group row than its name and count -- the
group's total, its count of files, its next date -- a second line naming where the group lives, and a tick that
picks every row of the group; and their columns start hidden ("show the details") or follow a switch. All of it is
worked out on the server: a group's cells from every row the table holds, its tick by the server's own ticks, never
by keys the browser sends. A regression sums the page instead of the group, sums amounts of different currencies,
ticks rows the person may not tick or a group the table does not hold, or shows a hidden column.
Cluster 1hd -- scenarios 1.1372-1.1374. Type: U.
Covers: lex/lex_app/reflex/ui/pages/table_parts.py (checked, rows_options, _group_cells, the group row's builder),
lex/lex_app/reflex/ui/pages/rows_table.py (_grouped, _group_cells, _sum, _ticks_of_groups, TickGroups,
SelectRows), lex/lex_app/reflex/ui/pages/tables.py (column hidden=/visible=, _shown, _paging, table).
Run: python -m lex pytest lex/test_project/tests/init/test_1hd_ui_group_cells_columns.py -v
"""

from __future__ import annotations

import asyncio
import decimal

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages.parts import Build, PageError

pytestmark = pytest.mark.init


def first_due(rows):
    """The group's next date: the earliest of its rows'."""
    return min(row["due"] for row in rows)


class Folders(ui.State):
    """Documents in folders, with amounts in two currencies and rows that may not be ticked."""

    show_details: bool = False

    @ui.rows
    def documents(self):
        return [
            {"id": 1, "name": "Contract 1", "folder": "Contracts", "path": "/legal/contracts", "amount":
             decimal.Decimal("10.50"), "ccy": "EUR", "files": 2, "due": "2026-03-01", "can_send": True},
            {"id": 2, "name": "Contract 2", "folder": "Contracts", "path": "/legal/contracts", "amount":
             decimal.Decimal("19.50"), "ccy": "EUR", "files": 1, "due": "2026-01-15", "can_send": True},
            {"id": 3, "name": "Contract 3", "folder": "Contracts", "path": "/legal/contracts", "amount":
             decimal.Decimal("5.00"), "ccy": "EUR", "files": 0, "due": "2026-02-01", "can_send": False},
            {"id": 10, "name": "Invoice 10", "folder": "Invoices", "path": "/finance/invoices", "amount":
             decimal.Decimal("7.00"), "ccy": "EUR", "files": 4, "due": "2026-04-01", "can_send": True},
            {"id": 11, "name": "Invoice 11", "folder": "Invoices", "path": "/finance/invoices", "amount":
             decimal.Decimal("8.00"), "ccy": "USD", "files": 1, "due": "2026-05-01", "can_send": True},
        ]


def grouped(**extra):
    options = dict(group_by="folder", group_cells={"amount": "sum", "files": "count", "due": first_due},
                   group_label=lambda row: ui.text("{path}", path=row["path"]))
    options.update(extra)
    return ui.table(Folders.documents, columns=["name", ui.column("amount", kind="money", currency="ccy"),
                                                ui.column("files", kind="number"), ui.column("due", kind="date")],
                    **options)


def _groups(state) -> dict:
    return {row["_group"]: row for row in state.page_rows if row.get("_row_kind") == "group"}


class TestCluster01hd_GroupCellsColumns(SimpleTestCase):
    """Cluster 1hd: group rows' cells, second line and tick; hidden and switched columns."""

    def test_01_1372_a_group_row_shows_its_own_cells_and_a_second_line(self):
        """
        Scenario 1.1372: group_cells= and group_label=
        Given: documents in two folders, with amounts (one folder in two currencies), files and dates; a table grouped
               by folder with group_cells sum (amount), count (files) and a function (the earliest date), and
               group_label= the first row's path
        When: the table is built and opened
        Then: each group row is drawn cell by cell (its name with the second line under the first column, its cells
              under theirs); on the server Contracts sums 35.00 EUR over all three rows, counts 3 rows and gives
              2026-01-15, its second line's path; Invoices' amounts are in two currencies: no sum, no currency;
              group_cells= without group_by=, a sum of a text column, a cell under the first column, an unknown
              column, and a group_label= returning a fact are refused
        """
        table = grouped()
        text = str(table.build(Build(page="docs", route="/t1hd/docs", caption="Documents")))
        for needle in ("data-lex-group-cell", "data-lex-group-label", "_cells", "_first"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        state = rows_table._CACHE_BY_TABLE[table]

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/t1hd/docs")
                await (await h.send(state, "open"))
                return _groups(await h._state(state))

        groups = asyncio.run(scenario())
        self.assertEqual(groups["Contracts"]["_cells"], {"amount": "35.00", "ccy": "EUR", "files": 3,
                                                         "due": "2026-01-15"})
        self.assertEqual(groups["Contracts"]["_first"], {"path": "/legal/contracts"})
        self.assertEqual(groups["Invoices"]["_cells"]["amount"], None, "two currencies: no one sum")
        self.assertEqual(groups["Invoices"]["_cells"]["ccy"], "")
        wrong = {
            "without group_by": lambda: ui.table(Folders.documents, columns=["name"],
                                                 group_cells={"name": "count"}),
            "sum of text": lambda: grouped(group_cells={"files": "sum", "due": "sum"}),
            "first column": lambda: grouped(group_cells={"name": "count"}),
            "not a column": lambda: grouped(group_cells={"owner": "count"}),
            "a fact label": lambda: grouped(group_label=lambda row: ui.fact("Path", row["path"])),
        }
        for what, make in wrong.items():
            with self.subTest(what=what), self.assertRaises((PageError, TypeError, ValueError)):
                make().build(Build(page="docs", route=f"/t1hd/wrong-{len(what)}", caption="Documents"))
        with self.assertRaises(TypeError):
            grouped(group_cells={"amount": "average"})

    def test_02_1373_a_group_tick_ticks_the_groups_rows_on_the_server(self):
        """
        Scenario 1.1373: the group tick under select="many"
        Given: the grouped table with select="many", select_if="can_send" and group_tick=True (Contract 3 may not be
               ticked)
        When: Contracts is ticked; Contract 1 is unticked; Contracts is ticked again, and again; a group the table
              does not hold is ticked; the ticks are cleared
        Then: Contracts' two tickable rows are ticked ("all", Contract 3 never); one unticked: "some"; ticked again:
              both, then none; the made-up group changes nothing; cleared: no group ticked; the group rows carry how
              many rows may be ticked; a select="one" table has no group tick
        """
        table = grouped(select="many", select_if="can_send", group_tick=True)
        text = str(table.build(Build(page="docs", route="/t1hd/ticks", caption="Documents")))
        self.assertIn("data-lex-group-tick", text)
        state = rows_table._CACHE_BY_TABLE[table]

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/t1hd/ticks")
                await (await h.send(state, "open"))
                seen = []

                async def look():
                    live = await h._state(state)
                    seen.append((sorted(live.selected_ids), dict(live.group_ticks)))

                tickable = {k: v["_tickable"] for k, v in _groups(await h._state(state)).items()}
                await (await h.send(state, "tick_group", value="Contracts"))
                await look()
                await (await h.send(state, "toggle_row", row_id="1"))
                await look()
                await (await h.send(state, "tick_group", value="Contracts"))
                await look()
                await (await h.send(state, "tick_group", value="Contracts"))
                await look()
                await (await h.send(state, "tick_group", value="Made up"))
                await look()
                await (await h.send(state, "tick_group", value="Invoices"))
                await (await h.send(state, "clear_selection"))
                await look()
                return tickable, seen

        tickable, seen = asyncio.run(scenario())
        self.assertEqual(tickable, {"Contracts": 2, "Invoices": 2})
        self.assertEqual(seen, [(["1", "2"], {"Contracts": "all"}), (["2"], {"Contracts": "some"}),
                                (["1", "2"], {"Contracts": "all"}), ([], {}), ([], {}), ([], {})])
        one = grouped(select="one")  # no group_tick=: no tick (a tick needs select="many" and group_tick=True)
        self.assertNotIn("data-lex-group-tick", str(one.build(Build(page="docs", route="/t1hd/one",
                                                                     caption="Documents"))))

    def test_03_1374_a_column_starts_hidden_or_follows_a_switch(self):
        """
        Scenario 1.1374: ui.column(hidden=True) and ui.column(visible=State.flag)
        Given: a table with choose_columns=True whose files column starts hidden and whose due column follows
               Folders.show_details; a table with only the switched column
        When: they are built
        Then: the table and its Columns menu start without the hidden column (until the person chooses); the table
              shows the switched column only while the flag holds; a hidden column without choose_columns=, the first
              column hidden or switched, hidden= that is no bool, visible= that is no state value are refused
        """
        table = ui.table(Folders.documents, choose_columns=True, columns=[
            "name", ui.column("files", kind="number", hidden=True),
            ui.column("due", kind="date", visible=Folders.show_details)])
        text = str(table.build(Build(page="docs", route="/t1hd/columns", caption="Documents")))
        self.assertIn('["name", "due"]', text, "shown at first: every column but the hidden one")
        self.assertIn('(x !== "due" || !!(', text, "the switched column follows the flag")
        self.assertIn("show_details", text)
        switched = ui.table(Folders.documents, columns=["name", ui.column("due", kind="date",
                                                                          visible=Folders.show_details)])
        self.assertIn('(x !== "due" || !!(', str(switched.build(Build(page="docs", route="/t1hd/switch",
                                                                       caption="Documents"))))
        plain = ui.table(Folders.documents, columns=["name", "due"])
        self.assertNotIn("x !== ", str(plain.build(Build(page="docs", route="/t1hd/plain", caption="Documents"))),
                         "a table without them is drawn as before")
        for what, make in {"no menu": lambda: ui.table(Folders.documents, columns=[
                               "name", ui.column("files", kind="number", hidden=True)]),
                           "first hidden": lambda: ui.table(Folders.documents, choose_columns=True, columns=[
                               ui.column("name", hidden=True), "files"]),
                           "first switched": lambda: ui.table(Folders.documents, columns=[
                               ui.column("name", visible=Folders.show_details), "files"])}.items():
            with self.subTest(what=what), self.assertRaises(PageError):
                make().build(Build(page="docs", route=f"/t1hd/bad-{len(what)}", caption="Documents"))
        for wrong in (lambda: ui.column("files", hidden="yes"), lambda: ui.column("files", visible=True)):
            with self.subTest(wrong=wrong), self.assertRaises(TypeError):
                wrong()
