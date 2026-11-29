"""ui.table(expand=): a detail area under a row -- lex.ui parts over the row, or rows read on the server for its key.

Intent: an order's lines, a person's contact details -- opened under the row without leaving the table. Parts over
the row are drawn in the browser from the fields the row already carries (RFDS's disclosure). Details from a rows
handler are read on the server when the row opens, for a key the server checks against the rows the table holds;
they reach the browser and are never stored with the state, and are read again when the store left them out. A
regression reads details for a key the table does not hold, stores the details in Redis, keeps rows of another page
open, or shows nothing after a reconnect.
Cluster 1go -- scenarios 1.1299-1.1301. Type: U.
Covers: lex/lex_app/reflex/ui/pages/table_parts.py (_parts, _details, builder disclosure and detail row,
rows_options), lex/lex_app/reflex/ui/pages/rows_table.py (OpenRows, _details_shown), lex/lex_app/reflex/ui/rows.py
(a rows handler taking key).
Run: python -m lex pytest lex/test_project/tests/init/test_1go_ui_table_expand.py -v
"""

from __future__ import annotations

import asyncio
import pickle

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages.parts import Build, PageError

pytestmark = pytest.mark.init

ASKED: list = []


class OrderState(ui.State):
    """Orders and their lines."""

    @ui.rows
    def orders(self):
        return [{"id": n, "name": f"Order {n}", "owner": "Ada", "secret": "s"} for n in (1, 2, 3)]

    @ui.rows
    def lines(self, key):
        ASKED.append(key)
        if key == "3":
            raise RuntimeError("the line store is away")
        return [{"item": f"Item {key}.{n}", "amount": f"{n}.50", "cost": "9"} for n in (1, 2)]

    @ui.rows
    def not_keyed(self):
        return []


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def lines_table(**extra):
    return ui.table(OrderState.orders, columns=["name"], expand=OrderState.lines,
                    expand_columns=["item", ui.column("amount", kind="money", currency="EUR")], **extra)


class TestCluster01go_TableExpand(SimpleTestCase):
    """Cluster 1go: expandable rows."""

    def setUp(self):
        ASKED.clear()

    def test_01_1299_parts_over_the_row_in_rfds_disclosure(self):
        """
        Scenario 1.1299: expand=lambda row: [ui.fact(...)]
        Given: orders with an owner and a field nothing reads (secret)
        When: the table is built
        Then: RFDS's disclosure (opened in the browser) with the fact under the row; the field the parts read
              (owner) reaches the browser with each row, a field nothing reads (secret) does not; a part that is not
              a section's is refused
        """
        table = ui.table(OrderState.orders, columns=["name"], expand=lambda row: [ui.fact("Owner", row["owner"])])
        text = _text(table.build(Build(page="o", route="/orders-parts", caption="Orders")))
        state = rows_table._CACHE_BY_TABLE[table]
        self.assertIn('"data-rfds-part":"disclosure"', text)
        self.assertIn("rfds-detail-row", text)
        self.assertIn("owner", state.row_fields)
        self.assertNotIn("secret", state.row_fields)
        with self.assertRaises(PageError):
            ui.table(OrderState.orders, columns=["name"], expand=lambda row: [ui.section("x")]).build(
                Build(page="o", route="/orders-bad"))

    def test_02_1300_details_read_on_the_server_for_a_key_the_table_holds_and_never_stored(self):
        """
        Scenario 1.1300: expand=OrderState.lines, expand_columns=[...]
        Given: three orders; the lines of order 3 cannot be read
        When: order 1 opens, a made-up key is sent, order 3 opens; the state is pickled as stored and restored; order 1
              closes; the page turns (page_size=1)
        Then: lines is asked for "1" and "3" only; order 1's details hold item and amount (not cost); order 3 shows
              its failure with a reference; the pickle holds no item; after the store, the next read asks lines
              again for the rows still open; closing drops the row; a row of another page is not open
        """
        table = lines_table(page_size=2)
        text = _text(table.build(Build(page="o", route="/orders-lines", caption="Orders")))
        state = rows_table._CACHE_BY_TABLE[table]
        self.assertIn(f"{state.get_full_name()}.toggle_detail", text, "the disclosure asks the server")
        self.assertIn('"data-lex-details":"rows"', text)

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/orders-lines")
                await (await h.send(state, "open"))
                await (await h.send(state, "toggle_detail", key="1"))
                await (await h.send(state, "toggle_detail", key="99"))
                await (await h.send(state, "toggle_detail", key="2"))
                await (await h.send(state, "toggle_detail", key="2"))
                live = await h._state(state)
                details, errors, opened = dict(live.details), dict(live.detail_errors), list(live.opened)
                stored = pickle.dumps(live)
                kept = pickle.loads(stored)
                live._rows_dropped, live.details = True, {}          # as a state read back from the store
                await (await h.send(state, "restore"))
                restored = dict((await h._state(state)).details)
                await (await h.send(state, "toggle_detail", key="1"))
                closed = list((await h._state(state)).opened)
                await (await h.send(state, "toggle_detail", key="2"))
                await (await h.send(state, "set_page", value=1))
                paged = list((await h._state(state)).opened)
                return details, errors, opened, stored, kept.details, restored, closed, paged

        details, errors, opened, stored, kept, restored, closed, paged = asyncio.run(scenario())
        self.assertEqual(details["1"], [{"item": "Item 1.1", "amount": "1.50", "id": "0"},
                                        {"item": "Item 1.2", "amount": "2.50", "id": "1"}])
        self.assertEqual(opened, ["1"])
        self.assertEqual(errors, {})
        self.assertNotIn(b"Item 1.1", stored, "the details are never stored")
        self.assertEqual(kept, {})
        self.assertEqual(restored["1"][0]["item"], "Item 1.1", "read again when the store left them out")
        self.assertEqual(closed, [])
        self.assertEqual(paged, [], "a row of another page is not open")
        self.assertNotIn("99", ASKED, "a key the table does not hold is never read")

        failing = lines_table()
        failing.build(Build(page="o", route="/orders-fail", caption="Orders"))
        failing_state = rows_table._CACHE_BY_TABLE[failing]

        async def fails():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/orders-fail")
                await (await h.send(failing_state, "open"))
                await (await h.send(failing_state, "toggle_detail", key="3"))
                return dict((await h._state(failing_state)).detail_errors)

        error = asyncio.run(fails())["3"]
        self.assertIn("reference", error.lower())
        self.assertNotIn("line store", error, "never the exception's text")

    def test_03_1301_misdeclared_details_are_refused(self):
        """
        Scenario 1.1301: what does not fit
        Given: OrderState's rows handlers: lines (takes key), not_keyed (takes nothing)
        When: expand= a rows handler not taking key; with no expand_columns=; expand_columns= without expand=; expand=
              a number; a rows handler taking key and search
        Then: each is refused with what to write
        """
        cases = (
            (lambda: ui.table(OrderState.orders, columns=["name"], expand=OrderState.not_keyed,
                              expand_columns=["item"]), PageError, "taking `key`"),
            (lambda: ui.table(OrderState.orders, columns=["name"], expand=OrderState.lines), PageError,
             "`expand_columns=` is empty"),
            (lambda: ui.table(OrderState.orders, columns=["name"], expand_columns=["item"]), PageError,
             "without `expand=`"),
            (lambda: ui.table(OrderState.orders, columns=["name"], expand=3), PageError, "`expand=` got"),
        )
        for index, (made, error, words) in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(error) as caught:
                made().build(Build(page="o", route=f"/orders-wrong-{index}"))
            self.assertIn(words, str(caught.exception))
        with self.assertRaises(TypeError) as caught:
            class Bad(ui.State):
                @ui.rows
                def both(self, key, search):
                    return []
        self.assertIn("`key` alone", str(caught.exception))
