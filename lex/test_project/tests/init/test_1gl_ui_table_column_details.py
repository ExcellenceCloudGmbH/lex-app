"""ui.column(digits=, label=<state value>), ui.table(total_row=, sticky_header=): a table's columns as the data needs.

Intent: a rate is read to four decimals, a header names the year the page shows, a report's total comes from the
same source as its rows (the system that computed it, not lex-app's sum), and a short table on a long page should
not scroll inside its own box. The total row is data: it reaches the browser and is never stored with the state,
like the rows. A table without the new options is drawn as before. A regression rounds a rate to RFDS's default,
freezes a header, sums what the data already totals, stores the total in Redis, or changes an existing table.
Cluster 1gl -- scenarios 1.1288-1.1290. Type: U.
Covers: lex/lex_app/reflex/ui/pages/tables.py (column digits/label, Table total_row/sticky_header),
lex/lex_app/reflex/ui/pages/rows_table.py (_read_total, _kept_total), lex/lex_app/reflex/ui/pages/table_parts.py
(rows_options, model_refusals).
Run: python -m lex pytest lex/test_project/tests/init/test_1gl_ui_table_column_details.py -v
"""

from __future__ import annotations

import asyncio
import pickle

import pytest
from django.contrib.auth.models import Group
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages.parts import Build, PageError

pytestmark = pytest.mark.init

READS: list = []


class RatesState(ui.State):
    """Rates with four decimals, a header from the state, and the source's own total."""

    year_label: str = "Rate 2026"

    @ui.rows
    def rates(self):
        READS.append("rows")
        return [{"id": 1, "name": "North", "rate": 0.12345, "amount": "10.00"},
                {"id": 2, "name": "South", "rate": 0.5, "amount": "20.00"}]

    @ui.rows
    def total(self):
        READS.append("total")
        return [{"name": "Total (as booked)", "rate": 0.31, "amount": "31.00"}]

    @ui.rows
    def two_totals(self):
        return [{"name": "A"}, {"name": "B"}]


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


class TestCluster01gl_ColumnDetails(SimpleTestCase):
    """Cluster 1gl: column details."""

    def setUp(self):
        READS.clear()

    def test_01_1288_digits_and_a_header_from_the_state(self):
        """
        Scenario 1.1288: ui.column(digits=4) and label=RatesState.year_label
        Given: a rows table with a percent column of four decimals labelled by a state value
        When: it is built; and ui.column is given digits on a text column, digits=13, a label that is a number
        Then: RFDS's column spec has digits 4 and the header reads the state value in the browser; the export's
              header falls back to the field in words; each wrong use is refused with what to write
        """
        table = ui.table(RatesState.rates, columns=["name", ui.column("rate", kind="percent", digits=4,
                                                                       label=RatesState.year_label)], export=True)
        built = _text(table.build(Build(page="rates", route="/rates", caption="Rates")))
        state = rows_table._CACHE_BY_TABLE[table]
        spec = next(one for one in state.table_columns if one["field"] == "rate")
        self.assertEqual(spec["digits"], 4)
        self.assertIn("year_label", built, "the header reads the state value")
        self.assertEqual(dict(state.export_columns)["rate"], "Rate", "an exported header is text: the field")
        for kwargs, words in (({"kind": "text", "digits": 2}, "goes with kind"),
                              ({"kind": "number", "digits": 13}, "0 to 12"),
                              ({"kind": "number", "digits": True}, "0 to 12"),
                              ({"label": 7}, "a state value")):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError) as caught:
                ui.column("rate", **kwargs)
            self.assertIn(words, str(caught.exception))

    def test_02_1289_the_datas_own_total_row_read_with_the_rows_and_never_stored(self):
        """
        Scenario 1.1289: ui.table(total_row=RatesState.total)
        Given: a rows table whose total comes from the state's `total` rows handler
        When: the table opens, turns a page (from the kept rows), and its state is pickled as Reflex stores it
        Then: the total row is RFDS's total row (first column's words, the handler's own amounts, not a sum) and is
              read once with the rows; a page turn reads neither again; the pickled state holds no total; a total
              handler returning two rows is the table's error; total_row= with totals=, of another state, or on a
              model table is refused when built
        """
        table = ui.table(RatesState.rates, columns=["name", ui.column("amount", kind="money", currency="EUR")],
                         total_row=RatesState.total, page_size=1)
        built = _text(table.build(Build(page="rates", route="/rates-total", caption="Rates")))
        state = rows_table._CACHE_BY_TABLE[table]
        self.assertIn("totals_rows", built)

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/rates-total")
                await (await h.send(state, "open"))
                live = await h._state(state)
                total = [dict(row) for row in live.totals_rows]
                await (await h.send(state, "set_page", value=1))
                kept = pickle.loads(pickle.dumps(await h._state(state)))
                return total, list(READS), kept.totals_rows

        total, reads, stored = asyncio.run(scenario())
        self.assertEqual(total, [{"name": "Total (as booked)", "amount": "31.00", "id": "__total__",
                                  "_row_kind": "total"}])
        self.assertEqual(reads, ["rows", "total"], "read once, with the rows; a page turn reads neither")
        self.assertEqual(stored, [], "the total is data: never stored")

        broken = ui.table(RatesState.rates, columns=["name"], total_row=RatesState.two_totals)
        broken.build(Build(page="rates", route="/rates-broken", caption="Rates"))
        broken_state = rows_table._CACHE_BY_TABLE[broken]

        async def failing():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/rates-broken")
                await (await h.send(broken_state, "open"))
                return (await h._state(broken_state)).error

        self.assertIn("reference", asyncio.run(failing()).lower())
        for made, words in ((lambda: ui.table(RatesState.rates, columns=["name", ui.column("amount", kind="number")],
                                              total_row=RatesState.total, totals={"amount": "sum"}), "two total rows"),
                            (lambda: ui.table(RatesState.rates, columns=["name"], total_row=RatesState.year_label),
                             "`total_row=`"),
                            (lambda: ui.table(Group, columns=["name"], total_row=RatesState.total),
                             "reads the model Group")):
            with self.subTest(words=words), self.assertRaises(PageError) as caught:
                made().build(Build(page="rates", route="/rates-wrong", caption="Rates"))
            self.assertIn(words, str(caught.exception))

    def test_03_1290_sticky_header_off_lets_the_table_grow_with_the_page(self):
        """
        Scenario 1.1290: ui.table(sticky_header=False)
        Given: the same table twice, as before and with sticky_header=False
        When: both are built
        Then: as before: RFDS's sticky header in its scroll region of 70% of the window; with sticky_header=False
              neither the sticky header nor the region's height; sticky_header="yes" is refused
        """
        before = _text(ui.table(RatesState.rates, columns=["name"]).build(Build(page="r", route="/r1")))
        grown = _text(ui.table(RatesState.rates, columns=["name"], sticky_header=False).build(
            Build(page="r", route="/r2")))
        self.assertIn("rfds-sticky-header", before)
        self.assertIn("70vh", before)
        self.assertNotIn("rfds-sticky-header", grown)
        self.assertNotIn("70vh", grown)
        with self.assertRaises(TypeError):
            ui.table(RatesState.rates, columns=["name"], sticky_header="yes")
