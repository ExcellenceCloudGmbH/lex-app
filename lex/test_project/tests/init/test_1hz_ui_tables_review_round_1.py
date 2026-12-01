"""lex.ui final review, fix batch B9, fix round 1: the browser's row ids and a model table's dropdown are bounded.

Intent: a table checks every row id a browser sends against the rows it holds, so ids of any length are ticked as the
data has them -- but the work one event may cost is bounded. A list of more ids than the table may tick is refused as
soon as that is known, a list longer than twice that before any id is looked at, and ids are told apart in time that
grows with the list's length, never with its square: a signed-in user cannot hold the server's event loop with one
message. A model table's dropdown takes a value of at most 1,000 characters (`data.CHOICE_MOST`); a longer one is
ignored (nothing stored, nothing sent to the API). A regression stalls every tab of the process for seconds per event,
or stores and sends a megabyte-long filter.
Cluster 1hz -- scenarios 1.1561-1.1563. Type: U.
Covers: lex/lex_app/reflex/ui/pages/rows_table.py (_ids, SelectRows.select_page, set_selection),
lex/lex_app/reflex/data.py (LexTableState.set_choice).
Run: python -m lex pytest lex/test_project/tests/init/test_1hz_ui_tables_review_round_1.py -v
"""

from __future__ import annotations

import asyncio
import time

import pytest
from django.contrib.auth.models import Group
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import data
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages.parts import Build

pytestmark = pytest.mark.init

#: The longest any of these events may take: far above the bounded cost, far below the quadratic one (~60 s).
WITHIN_SECONDS = 2.0


class TicksB9r(ui.State):
    @ui.rows
    def files(self):
        return [{"id": str(n), "name": f"File {n}"} for n in range(1, 6)]

    @ui.action
    def send(self, keys):
        return None


def _ticking_state():
    table = ui.table(TicksB9r.files, columns=["name"], select="many",
                     actions=[ui.button("Send", TicksB9r.send, needs="many")])
    table.build(Build(page="b9r", route="/b9r/files", caption="Files"))
    return rows_table._CACHE_BY_TABLE[table]


class TestCluster01hz_TablesReviewRound1(SimpleTestCase):

    # -- 1.1561 -------------------------------------------------------------------------------------
    def test_1_1561_too_many_ids_are_refused_at_once(self) -> None:
        """
        Scenario 1.1561: a list of more ids than the table may tick.
        Given: a ticking table of five rows.
        When:  the browser sends 100,000 distinct ids to `select_page` and to `set_selection`.
        Then:  each event ends within two seconds (under a hard timeout), nothing is ticked, and the table still
               ticks a real row afterwards.
        """
        state = _ticking_state()
        many = [f"id-{n}" for n in range(100_000)]

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b9r/files")
                await (await h.send(state, "open"))
                took = []
                for name in ("select_page", "set_selection"):
                    started = time.monotonic()
                    await asyncio.wait_for((await h.send(state, name, ids=many)).wait_all(), timeout=30)
                    took.append(time.monotonic() - started)
                ticked = list((await h._state(state)).selected_ids)
                await (await h.send(state, "set_selection", ids=["2"]))
                return took, ticked, list((await h._state(state)).selected_ids)

        took, ticked, after = asyncio.run(scenario())
        self.assertTrue(all(one < WITHIN_SECONDS for one in took), f"refused at once: {took}")
        self.assertEqual(ticked, [], "nothing ticked")
        self.assertEqual(after, ["2"], "a real row still ticks")

    # -- 1.1562 -------------------------------------------------------------------------------------
    def test_1_1562_a_list_naming_ids_over_and_over_is_bounded(self) -> None:
        """
        Scenario 1.1562: the same ids named over and over.
        Given: the ticking table (at most 2,000 ticked rows).
        When:  the browser sends rows 1, 2 and 3 named again and again -- 150,000 entries; then 4,000 entries naming
               rows 1, 2 and 3 and 1,997 ids no row has, each twice.
        Then:  the long list is refused at once (nothing ticked, within two seconds); the list of twice the limit is
               taken, rows 1, 2 and 3 ticked, each once.
        """
        state = _ticking_state()
        repeated = ["1", "2", "3"] * 50_000
        twice = (["1", "2", "3"] + [f"gone-{n}" for n in range(1_997)]) * 2

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b9r/files")
                await (await h.send(state, "open"))
                started = time.monotonic()
                await asyncio.wait_for((await h.send(state, "set_selection", ids=repeated)).wait_all(), timeout=30)
                took = time.monotonic() - started
                refused = list((await h._state(state)).selected_ids)
                await asyncio.wait_for((await h.send(state, "set_selection", ids=twice)).wait_all(), timeout=30)
                return took, refused, list((await h._state(state)).selected_ids)

        took, refused, ticked = asyncio.run(scenario())
        self.assertLess(took, WITHIN_SECONDS)
        self.assertEqual(refused, [], "a list longer than twice the limit is refused")
        self.assertEqual(ticked, ["1", "2", "3"], "within it, each id once")

    # -- 1.1563 -------------------------------------------------------------------------------------
    def test_1_1563_a_model_tables_dropdown_value_is_bounded(self) -> None:
        """
        Scenario 1.1563: a model table's dropdown, sent a value of any length.
        Given: a model table filtered by `name`.
        When:  the browser sends a 100,000-character value, then a value of 1,000 characters (`data.CHOICE_MOST`),
               then "Admins".
        Then:  the long value is ignored (nothing chosen, no filter); one of 1,000 characters and "Admins" are
               taken.
        """
        state = data.table_state(Group, columns=data.lex_columns(Group, ["name"]), search_field="name",
                                 choice_fields=("name",), page_size=25)
        longest = "x" * 1_000                     # data.CHOICE_MOST

        async def scenario():
            seen = []
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b9r/groups")
                for value in ("y" * 100_000, longest, "Admins"):
                    try:
                        await (await h.send(state, "set_choice", field="name", value=value))
                    except Exception:  # noqa: BLE001 - reading the rows has no API here; the choice is what counts
                        pass
                    shown = await h._state(state)
                    seen.append((dict(shown.chosen), dict(shown.filters)))
            return seen

        seen = asyncio.run(scenario())
        self.assertEqual(seen[0], ({}, {}), "a value past the bound is ignored")
        self.assertEqual(seen[1][0], {"name": longest}, "one at the bound is taken")
        self.assertEqual(seen[2][0], {"name": "Admins"})
