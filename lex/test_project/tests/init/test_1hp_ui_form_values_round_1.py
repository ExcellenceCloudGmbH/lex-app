"""lex.ui final review, fix batch B4, fix round 1: a date and time comes back as it was; kept filters never crash.

Intent: a date and time sent with an offset whose instant has no wall time in the app's zone (the edge of year 1 or
9999) is refused at its field, in a submit and in a searched choice's `values`, never a logged failure. A datetime
field sent back unchanged arrives as exactly the value it started with -- its seconds and fraction, and in the hour a
clock change repeats, the right one of the two -- because the field carries its start beside the wall time it shows;
the carried text is taken only when its wall time is what was sent, so it never makes the value another one. A table
that keeps its filters in the browser (`remember="browser"`) reads back only a bounded, plain value: a stored value
nested past Python's depth or too long is ignored and the table opens. A regression logs a failure for an edge
date, moves an unchanged date by its seconds or by an hour, takes a carried value that differs from what was sent,
or fails a table on what a browser stored.
Cluster 1hp -- scenarios 1.1475-1.1477. Type: I.
Covers: lex/lex_app/reflex/ui/forms.py (_in_zone, _unchanged, check, _rows), lex/lex_app/reflex/ui/pages/forms.py
(Field._carried, control), lex/lex_app/reflex/ui/pages/rows_table.py (_recall).
Run: python -m lex pytest lex/test_project/tests/init/test_1hp_ui_form_values_round_1.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import os
import re
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import forms as rules
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

GOT: list = []
BERLIN = ZoneInfo("Europe/Berlin")
UTC = datetime.timezone.utc
EDGES = ("9999-12-31T23:30Z", "0001-01-01T00:30+01:00", "0001-01-01T00:00+23:59")


class EdgeDesk(ui.State):
    due: datetime.datetime | None = None

    @ui.rows
    def slots(self, search, values):
        GOT.append(("search", dict(values)))
        return [{"id": "a", "label": "A"}]

    @ui.action
    def book(self, values):
        GOT.append(("book", values["at"]))

    @ui.action
    def save(self, values):
        GOT.append(("save", values["due"]))

    @ui.action
    def save_rows(self, values):
        GOT.append(("rows", [row["at"] for row in values["visits"]]))


class KeptDesk(ui.State):
    @ui.rows
    def items(self):
        return [{"id": 1, "name": "One", "kind": "a"}, {"id": 2, "name": "Two", "kind": "b"}]


def _forms():
    ui.form(title="Book", submit=EdgeDesk.book, fields=[
        ui.field("at", kind="datetime"), ui.field("slot", options=EdgeDesk.slots)]).build(
        Build(page="t1hp-book", route="/t1hp/book"))
    ui.form(title="Visits", submit=EdgeDesk.save_rows, fields=[
        ui.repeat("visits", [ui.field("at", kind="datetime")], min=1, max=3)]).build(
        Build(page="t1hp-rows", route="/t1hp/rows"))


class TestCluster01hp_FormValuesRound1(SimpleTestCase):
    """Cluster 1hp: edge dates refused, unchanged dates kept exactly, kept filters read safely."""

    def setUp(self):
        GOT.clear()

    # -- 1.1475 -----------------------------------------------------------------------------------------------------
    def test_01_1475_an_offset_at_the_year_edges_is_refused_at_the_field(self):
        """
        Scenario 1.1475: a date and time whose instant has no wall time in the app's zone
        Given: an app in Europe/Berlin; a form with a datetime field and a searched choice
        When: a person sends "9999-12-31T23:30Z", "0001-01-01T00:30+01:00" or "0001-01-01T00:00+23:59" -- in the
              submit, and in the search's `values`
        Then: the submit says "Enter a date and a time." at the field and runs nothing; the search runs with the value
              left out; no failure is logged either way
        """
        _forms()
        field = f"{rules.ident(EdgeDesk.book)}|slot"

        async def scenario():
            async with testing.Harness(user="ada") as h:
                await h.open_tab("/t1hp/book")
                invalid = []
                for edge in EDGES:
                    await (await h.send(EdgeDesk, "book", values={"at": edge}))
                    invalid.append({k.rpartition("|")[2]: v for k, v in dict((await h._state(State)).ui_invalid).items()})
                    await (await h.send(State, "ui_search", field=field, text="", values={"at": edge})).wait_all()
                    await asyncio.sleep(0.4)
                return invalid, list(h.outcomes)

        with patch.dict(os.environ, {"LEX_TIME_ZONE": "Europe/Berlin"}), \
                self.assertNoLogs("reflex_base.event.processor.event_processor", level="ERROR"):
            invalid, outcomes = asyncio.run(scenario())
        self.assertEqual(invalid, [{"at": "Enter a date and a time."}] * 3)
        self.assertEqual([o for o in outcomes if o.kind == "error"], [])
        self.assertEqual(GOT, [("search", {})] * 3, "each search ran, the edge value left out; no booking ran")

    # -- 1.1476 -----------------------------------------------------------------------------------------------------
    def test_02_1476_an_unchanged_date_and_time_comes_back_exactly(self):
        """
        Scenario 1.1476: a datetime field sent back as it was shown
        Given: an app in Europe/Berlin; a datetime field starting from the state, with seconds and a fraction
               (10:00:15.123456Z); one in the hour the October clock change repeats (01:30Z, the second 02:30); one in
               a ui.repeat row
        When: the page is built, and the form is sent back with what the field shows and the start it carries; then
              with a carried start whose wall time is not what was sent; then with the shown text alone
        Then: the field carries its start (Reflex's text of the state value); unchanged, each arrives as exactly its
              start -- seconds, fraction, the second 02:30 (fold 1) -- also in a row; a carried start that disagrees
              with what was sent is ignored (10:01 stays 10:01); the shown text alone is read to the minute
        """
        _forms()
        with patch.dict(os.environ, {"LEX_TIME_ZONE": "Europe/Berlin"}):
            built = str(ui.form(title="Due", submit=EdgeDesk.save, fields=[
                ui.field("due", kind="datetime", value=EdgeDesk.due)]).build(Build(page="t1hp-due", route="/t1hp/due")))
            self.assertRegex(built, r'name:"due__was"', "the field carries its start")
            self.assertIn(str(EdgeDesk.due), built[built.index('name:"due__was"') - 400:])
            seconds = datetime.datetime(2026, 11, 30, 10, 0, 15, 123456, tzinfo=UTC)
            repeated = datetime.datetime(2026, 10, 25, 1, 30, tzinfo=UTC)
            for start, shown in ((seconds, "2026-11-30T11:00"), (repeated, "2026-10-25T02:30")):
                testing.run(EdgeDesk, "save", values={"due": shown, "due__was": str(start)})
            testing.run(EdgeDesk, "save", values={"due": "2026-11-30T11:01", "due__was": str(seconds)})
            testing.run(EdgeDesk, "save", values={"due": "2026-10-25T02:30"})
            testing.run(EdgeDesk, "save_rows", values={"visits.0.at": "2026-11-30T11:00",
                                                        "visits.0.at__was": str(seconds)})
        got = [one for _, one in GOT]
        self.assertEqual(got[0], seconds)
        self.assertEqual((got[0].second, got[0].microsecond, got[0].tzinfo), (15, 123456, BERLIN))
        # The instant, read in UTC: Python never calls a time in a repeated hour equal to one in another zone (PEP 495).
        self.assertEqual(got[1].astimezone(UTC), repeated, "the second 02:30 of the night the clocks go back")
        self.assertEqual((got[1].fold, got[1].utcoffset()), (1, datetime.timedelta(hours=1)))
        self.assertEqual(got[2], datetime.datetime(2026, 11, 30, 11, 1, tzinfo=BERLIN), "what was sent counts")
        self.assertEqual(got[3].astimezone(UTC), datetime.datetime(2026, 10, 25, 0, 30, tzinfo=UTC),
                         "the wall time alone is its first occurrence")
        self.assertEqual(got[4], [seconds], "a row carries its start too")

    # -- 1.1477 -----------------------------------------------------------------------------------------------------
    def test_03_1477_a_hostile_kept_value_is_ignored_and_the_table_opens(self):
        """
        Scenario 1.1477: what a browser stored for a table that keeps its filters there
        Given: a ui.table(remember="browser") over two rows, filtered by kind
        When: the browser's stored value is 30,000 nested brackets, 200,000 of them, or a 100,000-character string;
              then a value kept for this person choosing kind "a"
        Then: each hostile value is ignored -- the table opens with both rows and no failure; the real kept value
              still applies
        """
        table = ui.table(KeptDesk.items, columns=["name", "kind"], filters=["kind"], remember="browser")
        table.build(Build(page="t1hp-kept", route="/t1hp/kept", caption="Items"))
        state = rows_table._CACHE_BY_TABLE[table]

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/t1hp/kept")
                await (await h.send(state, "open"))
                await (await h.send(state, "set_choice", field="kind", value="a"))
                kept = (await h._state(state)).remembered
                seen = []
                for stored in ("[" * 30_000, "[" * 200_000, '"' + "x" * 100_000 + '"', kept):
                    live = await h._state(state)
                    live.remembered, live.chosen, live.filters = stored, {}, {}
                    await (await h.send(state, "open"))
                    seen.append([row["name"] for row in (await h._state(state)).page_rows])
                return seen, list(h.outcomes)

        seen, outcomes = asyncio.run(scenario())
        self.assertEqual(seen, [["One", "Two"]] * 3 + [["One"]])
        self.assertEqual([o for o in outcomes if o.kind == "error"], [])
