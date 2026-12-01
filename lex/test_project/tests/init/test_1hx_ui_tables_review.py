"""lex.ui final review, fix batch B9: tables -- rows read anew, kept once, exported whole, grouped on the server's values.

Intent: a table over a `@ui.rows` handler shows what its data says now and holds what the server holds. When the
rows are read anew -- after an action of the state or `ui.refresh`, `reread`, a reopened page and every `live=`
refresh -- an open row's details are read anew too, and a detail read that failed is tried again; a live refresh that
fails unexpectedly is logged with a reference the person sees. A table whose handler searches for itself keeps one
copy of its rows for the search shown (and the unsearched one its totals read), not one per search typed. An export
holds every column: two money columns export both currencies, and two columns sharing a label are both exported
under headers told apart. A `group_cells=` function gets the group's rows as the server holds them -- amounts as
`Decimal`, dates as dates -- not the browser's text. Ids of any length work: a group named by a long path and a row
with a long key are ticked, ticked with the page, closed, shown in full and acted on. The header tick of a grouped
table, or one with `select_if=`, ticks and counts only the rows that may be ticked. A search with a tags column folds
accents as every other search does. A dropdown takes only a value its column holds, of any length. A job's outcome
view keeps only the jobs it can show. A regression shows stale details, holds a copy of the rows per keystroke,
exports the wrong currency, breaks the table on a Decimal sum, silently ticks nothing, or grows a tab's stored state
with whatever a browser sends.
Cluster 1hx -- scenarios 1.1541-1.1550. Type: U.
Covers: lex/lex_app/reflex/ui/pages/rows_table.py (reread, reopen, LiveRows.live_refresh, _new_rows,
_details_shown, _all, _group_cells, _matching, set_choice, SelectRows, TickGroups, GroupRows, _grouped,
_fetch_page), lex/lex_app/reflex/ui/pages/tables.py (_export_columns), lex/lex_app/reflex/ui/pages/table_parts.py
(the builder's header tick), lex/lex_app/reflex/ui/pages/jobparts.py (OutcomeView.load).
Run: python -m lex pytest lex/test_project/tests/init/test_1hx_ui_tables_review.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import decimal
import json
import logging

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import table_actions, testing
from lex.lex_app.reflex.ui.pages import jobparts, rows_table
from lex.lex_app.reflex.ui.pages.parts import Build

pytestmark = pytest.mark.init

LINES = {"n": 1, "fail": False}
READS = {"found": 0}
GOT: list = []
SEEN: list = []
PATH = "/archive/" + "/".join(["2026-Q3-investor-reporting"] * 5)     # a folder path of 143 characters
LONG = "F" * 250                                                         # a group named past 200 characters
KEY = "k" * 130                                                          # a row key past RFDS's 128 characters
LONG_CHOICE = "Fund " + "x" * 245                                        # a dropdown value of 250 characters
WS = ui.workspace("tool-1hx")


class TablesB9(ui.State):
    """The tables of the batch: orders with lines, a self-searching list, money in two currencies, groups."""

    @ui.rows
    def orders(self):
        return [{"id": n, "name": f"Order {n}"} for n in (1, 2, 3)]

    @ui.rows
    def lines(self, key):
        if LINES["fail"]:
            raise RuntimeError("the lines service is down")
        return [{"item": f"v{LINES['n']}"}]

    @ui.action
    def bump(self):
        LINES["n"] += 1

    @ui.rows
    def found(self, search):
        READS["found"] += 1
        return [{"id": n, "name": f"{search} {n}", "amount": n} for n in range(60)]

    @ui.rows
    def money(self):
        return [{"id": 1, "name": "a", "commit": decimal.Decimal("10"), "fund_ccy": "EUR",
                 "called": decimal.Decimal("5"), "local_ccy": "CHF", "low": 1, "high": 9}]

    @ui.rows
    def docs(self):
        return [
            {"id": 1, "name": "a", "status": "open", "amount": decimal.Decimal("1.50"),
             "signed": datetime.date(2026, 3, 1)},
            {"id": 2, "name": "b", "status": "open", "amount": decimal.Decimal("2.50"),
             "signed": datetime.date(2026, 1, 15)},
            {"id": 3, "name": "c", "status": "closed", "amount": decimal.Decimal("3"),
             "signed": datetime.date(2026, 2, 1)},
        ]

    @ui.rows
    def broken(self):
        return [{"id": 1, "name": "a", "status": "open", "amount": 1},
                {"id": 2, "name": "b", "status": "open", "amount": [1]}]       # not a number: the group sum fails

    @ui.rows
    def files(self):
        return [{"id": n, "name": f"File {n}", "folder": PATH if n < 3 else (LONG if n < 5 else "/inbox"),
                 "can_send": n != 2} for n in range(1, 7)]

    @ui.action
    def approve(self, group):
        GOT.append(("approve", group))

    @ui.rows
    def keyed(self):
        return [{"id": KEY, "name": "long"}, {"id": "2", "name": "short"}]

    @ui.action
    def send(self, keys):
        GOT.append(("send", list(keys)))

    @ui.rows
    def cities(self):
        return [{"id": "1", "name": "Zürich", "tags": ["a"]}, {"id": "2", "name": "Straße", "tags": ["b"]},
                {"id": "3", "name": "Bern", "tags": ["c"]}]

    @ui.rows
    def funds(self):
        return [{"id": "1", "name": "One", "fund": LONG_CHOICE}, {"id": "2", "name": "Two", "fund": "Short"}]


class OutcomeB9(ui.State):
    @ui.job(workspace=WS)
    def prepare(self):
        return None


def _state_of(table, route: str, caption: str = "Rows"):
    table.build(Build(page="p", route=route, caption=caption))
    return rows_table._CACHE_BY_TABLE[table]


def _kept_of(state) -> list:
    return [key for key in rows_table._KEPT if key[2] == state.get_full_name()]


class TestCluster01hx_TablesReview(SimpleTestCase):
    def setUp(self) -> None:
        LINES.update(n=1, fail=False)
        READS["found"] = 0
        GOT.clear()
        SEEN.clear()

    # -- 1.1541 -------------------------------------------------------------------------------------
    def test_1_1541_details_are_read_anew_with_the_rows(self) -> None:
        """
        Scenario 1.1541: an open row's details are read anew whenever the rows are.
        Given: a live table of orders whose rows open with `expand=TablesB9.lines`; order 1 is open (lines v1).
        When:  an action of the state changes the lines (the table reads again), a live refresh and `reread` follow,
               each after the lines changed; the page opens again and the row is opened again; then a detail read
               fails and the next read works.
        Then:  each time the open row shows the lines as they are now, the row stays open, and the failed read's
               sentence goes once the lines can be read again.
        """
        state = _state_of(ui.table(TablesB9.orders, columns=["name"], expand=TablesB9.lines,
                                   expand_columns=["item"], live=5), "/b9-details")

        async def scenario():
            seen = []
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b9-details")
                await (await h.send(state, "open"))
                await (await h.send(state, "toggle_detail", key="1"))
                seen.append(dict((await h._state(state)).details))
                await (await h.send(TablesB9, "bump"))              # lines v2; the state's tables read again
                await asyncio.sleep(0.2)
                seen.append(dict((await h._state(state)).details))
                LINES["n"] = 3
                await (await h.send(state, "live_refresh"))
                seen.append(dict((await h._state(state)).details))
                LINES["n"] = 4
                await (await h.send(state, "reread"))
                seen.append(dict((await h._state(state)).details))
                LINES["n"] = 5
                await (await h.send(state, "reopen"))
                opened = list((await h._state(state)).opened)
                await (await h.send(state, "toggle_detail", key="1"))
                seen.append(dict((await h._state(state)).details))
                LINES["fail"] = True
                LINES["n"] = 6
                await (await h.send(state, "reread"))
                failed = dict((await h._state(state)).detail_errors)
                LINES["fail"] = False
                await (await h.send(state, "live_refresh"))
                live = await h._state(state)
                return seen, opened, failed, dict(live.details), dict(live.detail_errors)

        seen, opened, failed, after, errors = asyncio.run(scenario())
        self.assertEqual([one.get("1", [{}])[0].get("item") for one in seen], ["v1", "v2", "v3", "v4", "v5"],
                         "after the action, the live refresh and reread the open row shows the lines as they are now")
        self.assertEqual(opened, [], "a reopened page starts with every row closed (a new visit)")
        self.assertIn("1", failed, "a failed detail read says so in the row")
        self.assertEqual(after.get("1", [{}])[0].get("item"), "v6", "the next read shows the lines again")
        self.assertEqual(errors, {}, "and the failed read's sentence is gone")

    # -- 1.1542 -------------------------------------------------------------------------------------
    def test_1_1542_a_failed_live_refresh_is_logged_with_a_reference(self) -> None:
        """
        Scenario 1.1542: a live refresh that fails unexpectedly is logged, with a reference the person sees.
        Given: a live grouped table whose group sum meets a value that is not a number (a bug in the data).
        When:  the table's ticker sends `live_refresh`.
        Then:  the log holds the failure with an incident reference, and the table's live error names the same
               reference; the rows shown stay.
        """
        state = _state_of(ui.table(TablesB9.broken, columns=["name", ui.column("amount", kind="number")],
                                   group_by="status", group_cells={"amount": "sum"}, live=5), "/b9-live-log")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b9-live-log")
                await (await h.send(state, "open"))   # on screen; its first read fails the same way
                await (await h.send(state, "live_refresh"))
                return (await h._state(state)).live_error

        with self.assertLogs("lex.lex_app.reflex.ui.handlers", level=logging.ERROR) as logged:
            said = asyncio.run(scenario())
        self.assertIn("Reference", said, "the person is given a reference to quote")
        reference = said.rsplit(" ", 1)[-1].strip(".")
        self.assertTrue(any(reference in line for line in logged.output),
                        f"the log holds the failure under the reference the person sees: {said!r}")

    # -- 1.1543 -------------------------------------------------------------------------------------
    def test_1_1543_a_searching_handler_s_rows_are_kept_once(self) -> None:
        """
        Scenario 1.1543: a table whose handler searches for itself keeps the rows of the search shown, not each search.
        Given: a table over a handler taking `search`, with `totals_of_all=True` (so its unsearched rows are read too).
        When:  forty searches are typed one after the other, then the page is turned.
        Then:  the server keeps at most two copies for the tab and table (the search shown and the unsearched rows),
               and the page turn reads the kept rows, not the handler.
        """
        state = _state_of(ui.table(TablesB9.found, columns=["name", ui.column("amount", kind="number")],
                                   search=True, totals={"amount": "sum"}, totals_of_all=True), "/b9-kept")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b9-kept")
                await (await h.send(state, "open"))
                for n in range(40):
                    await (await h.send(state, "set_query", value=f"q{n}"))
                kept = _kept_of(state)
                reads = READS["found"]
                await (await h.send(state, "set_page", value=1))
                return kept, reads, READS["found"], (await h._state(state)).page

        kept, reads, after, page = asyncio.run(scenario())
        self.assertLessEqual(len(kept), 2, f"one copy per search shown, not per search typed: {len(kept)} kept")
        self.assertEqual(sorted(key[3] for key in kept), ["", "q39"], "the search shown and the unsearched rows")
        self.assertEqual(after, reads, "a page turn reads the kept rows")
        self.assertEqual(page, 1)

    # -- 1.1544 -------------------------------------------------------------------------------------
    def test_1_1544_an_export_holds_every_column(self) -> None:
        """
        Scenario 1.1544: an export holds every column, each under its own header.
        Given: a table with two money columns in different currencies (EUR and CHF) and two columns sharing a label.
        When:  the table is exported as CSV.
        Then:  both currencies are exported, each under a header naming its amount, and both columns of the shared
               label are exported under headers told apart; each value is its own column's.
        """
        from rfds.platform.exports import build_csv

        state = _state_of(ui.table(TablesB9.money, columns=[
            "name", ui.column("commit", kind="money", currency="fund_ccy"),
            ui.column("called", kind="money", currency="local_ccy"),
            ui.column("low", label="Value", kind="number"), ui.column("high", label="Value", kind="number")],
            export=True), "/b9-export")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b9-export")
                await (await h.send(state, "open"))
                return await (await h._state(state))._export_rows("csv")

        labels, rows, _about = asyncio.run(scenario())
        csv = build_csv(labels, rows, kinds=dict(state.export_kinds)).splitlines()
        self.assertEqual(len(labels), len(set(labels)), f"every exported header is its own: {labels}")
        self.assertEqual(len(labels), 7, "name, two amounts, two currencies and both Value columns")
        self.assertEqual(csv[0].lstrip("﻿"),
                         "Name,Commit,Currency (Commit),Called,Currency (Called),Value,Value (2)")
        self.assertEqual(csv[1], "a,10,EUR,5,CHF,1,9", "the EUR commitment is exported in EUR, CHF beside its own amount")

    # -- 1.1545 -------------------------------------------------------------------------------------
    def test_1_1545_a_group_cells_function_gets_the_server_s_values(self) -> None:
        """
        Scenario 1.1545: a `group_cells=` function gets the group's rows as the server holds them.
        Given: a table grouped by status whose rows hold Decimal amounts and dates, with group functions summing the
               amounts and taking the earliest date.
        When:  the table reads its rows.
        Then:  the functions are given `Decimal` amounts and `date` dates, the table shows no error, and each group
               row shows its sum and its earliest date.
        """
        def total(rows):
            SEEN.append(("amount", {type(row["amount"]).__name__ for row in rows}))
            return sum(row["amount"] for row in rows)

        def earliest(rows):
            SEEN.append(("signed", {type(row["signed"]).__name__ for row in rows}))
            return min(row["signed"] for row in rows)

        state = _state_of(ui.table(TablesB9.docs, columns=["name", ui.column("amount", kind="money", currency="EUR"),
                                                           ui.column("signed", kind="date")],
                                   group_by="status", group_cells={"amount": total, "signed": earliest}), "/b9-cells")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b9-cells")
                await (await h.send(state, "open"))
                live = await h._state(state)
                return live.error, {r["_group"]: dict(r["_cells"]) for r in live.page_rows
                                    if r.get("_row_kind") == "group"}

        error, cells = asyncio.run(scenario())
        self.assertEqual(error, "", "a sum over Decimal amounts works")
        self.assertIn(("amount", {"Decimal"}), SEEN, "amounts reach the function as Decimal")
        self.assertIn(("signed", {"date"}), SEEN, "dates reach the function as dates")
        self.assertEqual(cells["open"], {"amount": "4.00", "signed": "2026-01-15"})
        self.assertEqual(cells["closed"], {"amount": "3", "signed": "2026-02-01"})

    # -- 1.1546 -------------------------------------------------------------------------------------
    def test_1_1546_long_group_names_tick_close_and_act(self) -> None:
        """
        Scenario 1.1546: groups named past 128 and 200 characters work as any other.
        Given: files grouped by folder -- a 143-character path, a 250-character name and "/inbox" -- with
               `select="many"`, `group_tick=True` and a group action.
        When:  the page's tick sends every id on the page (group rows included, as RFDS's header tick may); the long
               group is closed, opened, ticked and acted on.
        Then:  the page tick ticks every file the person may tick; no group row's id is longer than 128 characters;
               the long group closes and opens again, its tick ticks its rows, and its action gets its name.
        """
        table = ui.table(TablesB9.files, columns=["name"], group_by="folder", select="many", select_if="can_send",
                         group_tick=True, group_actions=[ui.button("Approve", TablesB9.approve)])
        state = _state_of(table, "/b9-groups")
        token = table_actions.TOKEN + state.get_full_name()

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b9-groups")
                await (await h.send(state, "open"))
                live = await h._state(state)
                page_ids = [str(r["id"]) for r in live.page_rows]
                await (await h.send(state, "select_page", ids=page_ids))
                ticked = sorted((await h._state(state)).selected_ids)
                await (await h.send(state, "clear_selection"))
                await (await h.send(state, "toggle_group", value=LONG))
                closed = [r["_open"] for r in (await h._state(state)).page_rows if r.get("_group") == LONG
                          and r.get("_row_kind") == "group"]
                await (await h.send(state, "toggle_group", value=LONG))
                opened = [r["_open"] for r in (await h._state(state)).page_rows if r.get("_group") == LONG
                          and r.get("_row_kind") == "group"]
                await (await h.send(state, "tick_group", value=LONG))
                by_group = sorted((await h._state(state)).selected_ids)
                await (await h.send(TablesB9, "approve", group=token + "|" + LONG))
                return page_ids, ticked, closed, opened, by_group, list(GOT)

        page_ids, ticked, closed, opened, by_group, got = asyncio.run(scenario())
        self.assertTrue(all(len(one) <= 128 for one in page_ids), f"row ids on the page: {[len(i) for i in page_ids]}")
        self.assertEqual(ticked, ["1", "3", "4", "5", "6"], "the page tick ticks every file that may be ticked")
        self.assertEqual((closed, opened), ([False], [True]), "the long group closes, then opens again")
        self.assertEqual(by_group, ["3", "4"], "the long group's tick ticks its rows")
        self.assertEqual(got, [("approve", LONG)], "its action gets the group's whole name")

    # -- 1.1547 -------------------------------------------------------------------------------------
    def test_1_1547_a_long_row_key_is_ticked_and_acted_on(self) -> None:
        """
        Scenario 1.1547: a row whose key is longer than 128 characters is ticked and acted on.
        Given: a table with `select="many"` and a "Send" action needing ticked rows, one row keyed by 130 characters.
        When:  the row is ticked on its own and "Send" is pressed; it is unticked; then the page tick sends the page.
        Then:  the tick holds, "Send" gets the key, the untick clears it, and the page tick ticks both rows.
        """
        state = _state_of(ui.table(TablesB9.keyed, columns=["name"], select="many",
                                   actions=[ui.button("Send", TablesB9.send, needs="many")]), "/b9-keys")
        token = table_actions.TOKEN + state.get_full_name()

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b9-keys")
                await (await h.send(state, "open"))
                await (await h.send(state, "toggle_row", row_id=KEY))
                one = list((await h._state(state)).selected_ids)
                await (await h.send(TablesB9, "send", keys=token))
                await (await h.send(state, "toggle_row", row_id=KEY))
                none = list((await h._state(state)).selected_ids)
                await (await h.send(state, "select_page", ids=[KEY, "2"]))
                both = sorted((await h._state(state)).selected_ids)
                return one, none, both, list(GOT)

        one, none, both, got = asyncio.run(scenario())
        self.assertEqual(one, [KEY], "the long key is ticked")
        self.assertEqual(got, [("send", [KEY])], "the action gets it")
        self.assertEqual(none, [], "and it is unticked again")
        self.assertEqual(both, sorted([KEY, "2"]), "the page tick ticks both rows")

    # -- 1.1548 -------------------------------------------------------------------------------------
    def test_1_1548_the_header_tick_counts_the_rows_that_may_be_ticked(self) -> None:
        """
        Scenario 1.1548: a grouped table's header tick ticks and counts only the rows that may be ticked.
        Given: the grouped files of 1.1546 (group rows on the page, file 2 may not be ticked).
        When:  the table reads its page, and the header tick's ids are sent.
        Then:  the ids the header tick reads are the page's files that may be ticked (no group row, not file 2);
               sent, they are all ticked, so the header shows fully ticked; the header tick is drawn from them.
        """
        table = ui.table(TablesB9.files, columns=["name"], group_by="folder", select="many", select_if="can_send")
        state = _state_of(table, "/b9-header")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b9-header")
                await (await h.send(state, "open"))
                ids = list((await h._state(state)).page_tickable)
                await (await h.send(state, "select_page", ids=ids))
                return ids, list((await h._state(state)).selected_ids)

        ids, ticked = asyncio.run(scenario())
        self.assertEqual(sorted(ids), ["1", "3", "4", "5", "6"], "the header counts the files that may be ticked")
        self.assertTrue(ids and all(one in ticked for one in ids), "every one is ticked: the header is full")
        drawn = table.build(Build(page="p", route="/b9-header", caption="Rows"))
        text = str(drawn)
        self.assertIn("page_tickable", text, "the header tick reads the rows that may be ticked")

    # -- 1.1549 -------------------------------------------------------------------------------------
    def test_1_1549_search_folds_accents_with_a_tags_column(self) -> None:
        """
        Scenario 1.1549: a search finds the same rows whether or not the table has a tags column.
        Given: cities "Zürich", "Straße" and "Bern", with a tags column and `search=True`.
        When:  "zurich", then "strasse" is searched.
        Then:  each finds its city, as on a table without a tags column.
        """
        with_tags = _state_of(ui.table(TablesB9.cities, columns=["name", ui.column("tags", kind="tags")],
                                       search=True), "/b9-fold-tags")
        plain = _state_of(ui.table(TablesB9.cities, columns=["name"], search=True), "/b9-fold-plain")

        async def scenario():
            found = {}
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b9-fold-tags")
                for name, state in (("tags", with_tags), ("plain", plain)):
                    await (await h.send(state, "open"))
                    for word in ("zurich", "strasse"):
                        await (await h.send(state, "set_query", value=word))
                        found[(name, word)] = [r["name"] for r in (await h._state(state)).page_rows]
            return found

        found = asyncio.run(scenario())
        self.assertEqual(found[("tags", "zurich")], ["Zürich"])
        self.assertEqual(found[("tags", "strasse")], ["Straße"])
        self.assertEqual(found[("tags", "zurich")], found[("plain", "zurich")])

    # -- 1.1550 -------------------------------------------------------------------------------------
    def test_1_1550_browser_named_values_are_checked(self) -> None:
        """
        Scenario 1.1550: a dropdown takes only its column's values, of any length; an outcome view only its jobs.
        Given: a table filtered by fund, one fund named by 250 characters; an outcome view on the page.
        When:  the browser sends a 100,000-character value nobody offered, then the long fund; the outcome view is
               told to load a key no job has, then the key of a job with `workspace=`; a table keeping its filters
               in the browser (`remember="browser"`) opens with the long fund kept.
        Then:  the made-up value is not taken (nothing stored), the long fund filters to its row; the outcome view
               keeps the job's key and not the made-up one; the kept long fund comes back whole.
        """
        state = _state_of(ui.table(TablesB9.funds, columns=["name", "fund"], filters=["fund"]), "/b9-choice")
        kept = _state_of(ui.table(TablesB9.funds, columns=["name", "fund"], filters=["fund"], remember="browser"),
                         "/b9-choice-kept")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/b9-choice")
                await (await h.send(state, "open"))
                await (await h.send(state, "set_choice", field="fund", value="x" * 100_000))
                made_up = dict((await h._state(state)).chosen)
                await (await h.send(state, "set_choice", field="fund", value=LONG_CHOICE))
                live = await h._state(state)
                long_rows = [r["name"] for r in live.page_rows]
                await (await h.send(jobparts.OutcomeView, "load", key="Nobody.made_up"))
                await (await h.send(jobparts.OutcomeView, "load", key="OutcomeB9.prepare"))
                keys = list((await h._state(jobparts.OutcomeView))._keys)
                who = (await h._state(kept))._who()
                await h.set_fields(kept, remembered=json.dumps({"chosen": {"fund": LONG_CHOICE}, "dates": {},
                                                                "who": who}, sort_keys=True))
                await (await h.send(kept, "open"))
                back = await h._state(kept)
                return made_up, dict(live.chosen), long_rows, keys, dict(back.chosen), [r["name"] for r in back.page_rows]

        made_up, chosen, long_rows, keys, recalled, recalled_rows = asyncio.run(scenario())
        self.assertEqual(made_up, {}, "a value the column does not hold is not taken")
        self.assertEqual(chosen, {"fund": LONG_CHOICE}, "a long value the column holds is")
        self.assertEqual(long_rows, ["One"], "and filters to its row")
        self.assertEqual(keys, ["OutcomeB9.prepare"], "the outcome view keeps only a job it can show")
        self.assertEqual((recalled, recalled_rows), ({"fund": LONG_CHOICE}, ["One"]),
                         "a long value kept in the browser (remember=\"browser\") comes back whole")
