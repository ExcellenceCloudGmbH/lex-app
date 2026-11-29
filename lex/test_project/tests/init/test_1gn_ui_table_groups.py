"""ui.table(group_by=, group_actions=, more_after=): rows under a row per group, each group opened, closed and acted on.

Intent: documents by folder, tasks by owner -- a person sees each group with its count, closes the ones they are done
with, sees the first few rows of a long group and asks for the rest, and acts on a whole group ("Approve all"). The
group rows are worked out on the server from the rows the table holds; the browser names a group only by its value,
which the server checks before a group action's handler is given it. A regression loses rows in a closed group from
the count, shows every row of a long group, pages over the groups wrongly, or hands a handler a group the table
does not hold.
Cluster 1gn -- scenarios 1.1296-1.1298. Type: U.
Covers: lex/lex_app/reflex/ui/pages/rows_table.py (GroupRows, _grouped, group_value),
lex/lex_app/reflex/ui/pages/table_parts.py (data_table builder: group and more rows, rows_options),
lex/lex_app/reflex/ui/table_actions.py (given: group).
Run: python -m lex pytest lex/test_project/tests/init/test_1gn_ui_table_groups.py -v
"""

from __future__ import annotations

import asyncio

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import table_actions, testing
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages.parts import Build, PageError

pytestmark = pytest.mark.init

APPROVED: list = []


class FolderState(ui.State):
    """Documents in folders."""

    @ui.rows
    def documents(self):
        return ([{"id": n, "name": f"Contract {n}", "folder": "Contracts"} for n in range(1, 5)]
                + [{"id": 10, "name": "Invoice 10", "folder": "Invoices"}]
                + [{"id": 20, "name": "Loose note", "folder": None}])

    @ui.action
    def approve(self, group):
        APPROVED.append(group)

    @ui.action
    def wrong(self, folder):
        APPROVED.append(folder)


def folder_table(**extra):
    return ui.table(FolderState.documents, columns=["name"], group_by="folder", more_after=2,
                    group_actions=[ui.button("Approve all", FolderState.approve)], **extra)


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _lines(state) -> list:
    """The page's rows as the table lists them: a group as (value, count, open), "more" as ("more", n), else the name."""
    out = []
    for row in state.page_rows:
        if row.get("_row_kind") == "group":
            out.append((row["_group"], row["_count"], row["_open"]))
        elif row.get("_row_kind") == "more":
            out.append(("more", row["_more"]))
        else:
            out.append(row["name"])
    return out


class TestCluster01gn_TableGroups(SimpleTestCase):
    """Cluster 1gn: grouped rows."""

    def setUp(self):
        APPROVED.clear()

    def test_01_1296_group_rows_drawn_by_the_table_with_their_actions(self):
        """
        Scenario 1.1296: the built table
        Given: documents in folders (Contracts, Invoices, none) and an approve handler taking `group`
        When: a table grouped by folder with an "Approve all" group action is built
        Then: a group row (its toggle sends toggle_group with the value, its count, aria-expanded), a "Show N more"
              row sending show_all, the group action's click naming the table and the group value (token|value);
              the toolbar's count is the rows' (matching_rows), not the listed lines'
        """
        table = folder_table(search=True)
        text = _text(table.build(Build(page="docs", route="/docs", caption="Documents")))
        state = rows_table._CACHE_BY_TABLE[table]
        for needle in ("data-lex-group", f"{state.get_full_name()}.toggle_group", f"{state.get_full_name()}.show_all",
                       "aria-expanded", "Show {count, number} more", "{group} ({count, number})",
                       table_actions.TOKEN + state.get_full_name() + "|", "matching_rows"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_02_1297_groups_open_close_and_show_more_on_the_server(self):
        """
        Scenario 1.1297: the listed rows
        Given: four contracts, one invoice and a note without a folder; more_after=2
        When: the table opens; Contracts is shown in full; Invoices is closed; then reopened as a new visit
        Then: each group row with its count, then its first two rows and "Show 2 more"; in full, all four; closed, no
              rows; a group without a value is its own; matching_rows counts the rows (6), total_rows the lines;
              a new visit opens every group again
        """
        table = folder_table()
        table.build(Build(page="docs", route="/docs-2", caption="Documents"))
        state = rows_table._CACHE_BY_TABLE[table]

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/docs-2")
                await (await h.send(state, "open"))
                out = [_lines(await h._state(state))]
                live = await h._state(state)
                out.append((live.matching_rows, live.total_rows))
                await (await h.send(state, "show_all", value="Contracts"))
                await (await h.send(state, "toggle_group", value="Invoices"))
                out.append(_lines(await h._state(state)))
                await (await h.send(state, "reopen"))
                out.append(_lines(await h._state(state)))
                return out

        first, counts, changed, again = asyncio.run(scenario())
        self.assertEqual(first, [("Contracts", 4, True), "Contract 1", "Contract 2", ("more", 2),
                                 ("Invoices", 1, True), "Invoice 10", ("", 1, True), "Loose note"])
        self.assertEqual(counts, (6, 8))
        self.assertEqual(changed, [("Contracts", 4, True), "Contract 1", "Contract 2", "Contract 3", "Contract 4",
                                   ("Invoices", 1, False), ("", 1, True), "Loose note"])
        self.assertEqual(again, first, "a new visit: every group open, cut again")

    def test_03_1298_a_group_action_gets_a_group_the_table_holds(self):
        """
        Scenario 1.1298: group_actions=, checked on the server
        When: approve is sent as the group row sends it (token|Contracts), for a value the table does not hold, and
              straight; group_actions= without group_by=; a handler that does not take `group`
        Then: approve gets "Contracts"; the made-up group is refused "This group is no longer in the table."; the
              straight call "This action works on the rows of its table..."; the declarations are refused
        """
        table = folder_table()
        table.build(Build(page="docs", route="/docs-3", caption="Documents"))
        state = rows_table._CACHE_BY_TABLE[table]
        token = table_actions.TOKEN + state.get_full_name()

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/docs-3")
                await (await h.send(state, "open"))
                for sent in (f"{token}|Contracts", f"{token}|Secret", "Contracts"):
                    await (await h.send(FolderState, "approve", group=sent))
                return [o.message for o in h.outcomes if o.kind == "refused"]

        refused = asyncio.run(scenario())
        self.assertEqual(APPROVED, ["Contracts"])
        self.assertEqual(refused, ["This group is no longer in the table.",
                                   "This action works on the rows of its table: use it from there."])
        with self.assertRaises(PageError) as caught:
            ui.table(FolderState.documents, columns=["name"], group_actions=[
                ui.button("Approve all", FolderState.approve)]).build(Build(page="d", route="/docs-4"))
        self.assertIn("group_by=", str(caught.exception))
        with self.assertRaises(TypeError) as caught:
            ui.table(FolderState.documents, columns=["name"], group_by="folder",
                     group_actions=[ui.button("Wrong", FolderState.wrong)])
        self.assertIn("takes group", str(caught.exception))
