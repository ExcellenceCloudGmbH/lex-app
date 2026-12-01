"""lex.ui final review, fix batch B4: what a browser sends for a form is read by one strict rule, at once.

Intent: a form's number, money and percent are read by one grammar -- ASCII digits, an optional sign, at most 30
digits before the point and 12 after it, no exponent, no `_`, no other script's digits -- so no value a browser makes
up can keep the server busy: "1e10000000" is refused at the field as fast as "abc", in a submit and in a searched
choice's `values`. A year is four ASCII digits from 0001, a date `YYYY-MM-DD`, a date and time
`YYYY-MM-DDTHH:MM[:SS]` read in the app's time zone (one with an offset is converted to it). A `ui.repeat` row is
named by 1-3 ASCII digits; any other name is ignored. A choice whose options come from a state field that holds
nothing (not loaded yet, or the load refused) accepts nothing: no options is no option, unless `allow_new=True`. A
`kind="datetime"` field starts with its value as app-zone wall time, fixed or from the state, so a form sent back
unchanged keeps the instant. The other browser numbers lex.ui reads -- the visit of a file drop, a step's index, a
leave's and a search's number, the sign-in hand-off counter, a date filter's days -- take only ASCII digits, and a
made-up value is ignored, never a failure. A regression hangs a worker on one value, accepts a number past its
bounds or a value nobody offered, logs a failure for a made-up row or counter, or shows a date and time empty or
shifted.
Cluster 1ho -- scenarios 1.1465-1.1474. Type: I (1.1465 runs in its own process, under a hard timeout).
Covers: lex/lex_app/reflex/ui/forms.py (_number, whole, clean, _several, _rows), lex/lex_app/reflex/ui/pages/forms.py
(Field._start, wall_time), lex/lex_app/reflex/ui/state.py (ui_left, ui_search_run, ui_upload, ui_step_open),
lex/lex_app/reflex/ui/pages/steps.py (open_step), lex/lex_app/reflex/session.py (_attempts), lex/lex_app/reflex/
data.py (_iso_day), lex/lex_app/reflex/ui/pages/rows_table.py (set_dates).
Run: python -m lex pytest lex/test_project/tests/init/test_1ho_ui_form_values.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import session
from lex.lex_app.reflex.ui import forms as rules
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

GOT: list = []
BERLIN = {"LEX_TIME_ZONE": "Europe/Berlin"}
UTC = datetime.timezone.utc

#: Values a browser can send for a number field, each of which must be refused at once.
HOSTILE = {
    "exponent": "1e10000000",
    "negative exponent": "-1E-999999999",
    "a million digits": "1" * 1_000_000,
    "31 digits": "1" * 31,
    "13 decimals": "0." + "1" * 13,
    "underscores": "1_000",
    "other digits": "١٢٣",
    "infinity": "Infinity",
    "not a number": "NaN",
    "hex": "0x10",
}


class CountDesk(ui.State):
    @ui.rows
    def funds(self, search, values):
        GOT.append(("search", dict(values)))
        return [{"id": "oak", "label": "Oak"}]

    @ui.action
    def take(self, values):
        GOT.append(("take", dict(values)))


class WhenDesk(ui.State):
    @ui.action
    def take(self, values):
        GOT.append(("when", dict(values)))


class HoldersDesk(ui.State):
    @ui.action
    def open_account(self, values):
        GOT.append(("holders", values["holders"]))


class PickDesk(ui.State):
    funds: list[str] | None = None          # filled by the page's load with the funds this person may pick

    @ui.action
    def pick(self, values):
        GOT.append(("pick", values["fund"], values["regions"]))

    @ui.action
    def tag(self, values):
        GOT.append(("tag", values["tag"]))


class DueDesk(ui.State):
    due: datetime.datetime | None = None

    @ui.action
    def save_fixed(self, values):
        GOT.append(("fixed", values["due"]))

    @ui.action
    def save(self, values):
        GOT.append(("state", values["due"]))


class DropDesk(ui.State):
    @ui.action
    def send(self, values):
        GOT.append(("send", values["scan"]))


class DatedDesk(ui.State):
    @ui.rows
    def orders(self):
        return [{"id": 1, "name": "March", "created": datetime.date(2026, 3, 1)},
                {"id": 2, "name": "April", "created": datetime.date(2026, 4, 1)}]


def _forms():
    """The pages of this cluster, built as the compile builds them."""
    ui.form(title="Count", submit=CountDesk.take, fields=[
        ui.field("count", kind="number"), ui.field("size", kind="money"), ui.field("rate", kind="percent"),
        ui.field("fund", options=CountDesk.funds)]).build(Build(page="t1ho-count", route="/t1ho/count"))
    ui.form(title="When", submit=WhenDesk.take, fields=[
        ui.field("year", kind="year"), ui.field("day", kind="date"),
        ui.field("at", kind="datetime")]).build(Build(page="t1ho-when", route="/t1ho/when"))
    ui.form(title="Holders", submit=HoldersDesk.open_account, fields=[
        ui.repeat("holders", [ui.field("name", required=True)], min=1, max=5)]).build(
        Build(page="t1ho-holders", route="/t1ho/holders"))
    ui.form(title="Pick", submit=PickDesk.pick, fields=[
        ui.field("fund", options=PickDesk.funds),
        ui.field("regions", kind="choices", options=PickDesk.funds)]).build(Build(page="t1ho-pick", route="/t1ho/pick"))
    ui.form(title="Tag", submit=PickDesk.tag, fields=[
        ui.field("tag", options=PickDesk.funds, allow_new=True)]).build(Build(page="t1ho-tag", route="/t1ho/tag"))


#: 1.1465 in its own process: a value that once froze the server for 25 minutes must not hang the suite.
HOSTILE_RUN = '''
import asyncio, json, sys, time

from lex.tools.django_bootstrap import setup_django

setup_django()

from lex.lex_app.reflex.ui import forms as rules
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.state import State
from lex.test_project.tests.init import test_1ho_ui_form_values as cluster

cluster._forms()
hostile = json.loads(open(sys.argv[1], encoding="utf-8").read())


async def scenario():
    out = {"submits": {}, "searches": {}}
    async with testing.Harness(user="mallory") as h:
        await h.open_tab("/t1ho/count")
        for name, text in hostile.items():
            for key in ("count", "size", "rate"):
                times = []
                for _ in range(3):
                    started = time.perf_counter()
                    await (await h.send(cluster.CountDesk, "take", values={key: text}))
                    times.append(time.perf_counter() - started)
                invalid = dict((await h._state(State)).ui_invalid)
                out["submits"][f"{name}|{key}"] = [min(times), next((v for k, v in invalid.items()
                                                                     if k.endswith("|" + key)), "")]
            field = f"{rules.ident(cluster.CountDesk.take)}|fund"
            started = time.perf_counter()
            await (await h.send(State, "ui_search", field=field, text="", values={"count": text, "size": "12"})).wait_all()
            await asyncio.sleep(0.4)
            out["searches"][name] = time.perf_counter() - started
        baseline = []
        for _ in range(3):
            started = time.perf_counter()
            await (await h.send(cluster.CountDesk, "take", values={"count": "12"}))
            baseline.append(time.perf_counter() - started)
        out["baseline"] = min(baseline)
    out["got"] = [[kind, {k: [type(v).__name__, str(v)] for k, v in values.items()}] for kind, values in cluster.GOT]
    return out


print("T1HO " + json.dumps(asyncio.run(scenario())), flush=True)
'''


def _wall_time_js(built: str, var_js: str, zone: str) -> str:
    """The browser expression a built page shows a datetime state value with, cut out of the page's code."""
    start = built.index("(function lexWallTime(")
    end = built.index(f"({var_js}, {json.dumps(zone)})", start) + len(f"({var_js}, {json.dumps(zone)})")
    return built[start:end]


class TestCluster01ho_FormValues(SimpleTestCase):
    """Cluster 1ho: form values and other browser numbers read by one strict rule."""

    def setUp(self):
        GOT.clear()

    # -- 1.1465 -----------------------------------------------------------------------------------------------------
    def test_01_1465_a_hostile_number_is_refused_at_once_in_a_submit_and_in_a_search(self):
        """
        Scenario 1.1465: a number that once froze a worker
        Given: a form with a number, a money and a percent field and a searched choice, in a process of its own that a
               hard timeout ends
        When: a person sends each field "1e10000000", a million digits, 31 digits, 13 decimals, "1_000", Arabic-Indic
              digits, "Infinity", "NaN" or "0x10" -- in the submit, and in a search's `values`
        Then: every one is refused at the field ("Enter a number, such as 1250.50.") within 50 ms, the handler never
              runs, and the search runs with the refused value left out of its `values` (the good one kept)
        """
        root = os.environ.get("PROJECT_ROOT") or os.getcwd()
        env = {**os.environ, "PYTHONPATH": os.pathsep.join([root, *[p for p in sys.path if p]])}
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "t1ho_hostile.py"
            script.write_text(HOSTILE_RUN)
            values = Path(tmp) / "t1ho_hostile.json"
            values.write_text(json.dumps(HOSTILE), encoding="utf-8")
            try:
                done = subprocess.run([sys.executable, str(script), str(values)], cwd=root, env=env,
                                      capture_output=True, text=True, timeout=180)
            except subprocess.TimeoutExpired:
                self.fail("a hostile number kept the server busy: the run did not end within 180 s")
        line = next((one for one in done.stdout.splitlines() if one.startswith("T1HO ")), None)
        self.assertIsNotNone(line, done.stderr[-3000:])
        out = json.loads(line[5:])
        for name in HOSTILE:
            for key in ("count", "size", "rate"):
                with self.subTest(value=name, field=key):
                    took, said = out["submits"][f"{name}|{key}"]
                    self.assertEqual(said, "Enter a number, such as 1250.50.")
                    self.assertLess(took, 0.05, f"refusing {name} took {took:.3f} s (a plain submit: "
                                                f"{out['baseline']:.3f} s)")
            with self.subTest(search=name):
                self.assertLess(out["searches"][name], 2.0, f"the search with {name} took {out['searches'][name]:.3f} s")
        takes = [values for kind, values in out["got"] if kind == "take"]
        self.assertEqual(takes, [{"count": ["int", "12"], "size": ["NoneType", "None"], "rate": ["NoneType", "None"],
                                  "fund": ["NoneType", "None"]}] * 3, "only the plain submits ran the handler")
        searches = [values for kind, values in out["got"] if kind == "search"]
        self.assertEqual(len(searches), len(HOSTILE), "every search ran")
        self.assertTrue(all(values == {"size": ["Decimal", "12"]} for values in searches), searches)

    # -- 1.1466 -----------------------------------------------------------------------------------------------------
    def test_02_1466_numbers_within_the_bounds_arrive_exactly(self):
        """
        Scenario 1.1466: the numbers a person types
        Given: the same form, in this process
        When: a person sends "-42", " 1250.50 ", "+.5", "12.", 30 nines, twelve decimals, a percent's ratio "0.0525";
              a test passes a float and a Decimal; and "1e3", which an exponent wrote
        Then: each arrives exactly (an int for a whole number, else the Decimal as written); 30 digits and 12 decimals
              are the bounds; "1e3" is refused like any exponent
        """
        _forms()
        cases = {
            ("count", "-42"): -42, ("size", " 1250.50 "): Decimal("1250.50"), ("count", "+.5"): Decimal("0.5"),
            ("count", "12."): 12, ("count", "9" * 30): int("9" * 30),
            ("size", "0." + "1" * 12): Decimal("0." + "1" * 12), ("rate", "0.0525"): Decimal("0.0525"),
            ("size", 1250.5): Decimal("1250.5"), ("rate", Decimal("0.25")): Decimal("0.25"),
        }
        for (key, sent), wanted in cases.items():
            with self.subTest(field=key, sent=sent if len(str(sent)) < 20 else f"{len(str(sent))} chars"):
                GOT.clear()
                result = testing.run(CountDesk, "take", values={key: sent})
                self.assertEqual(result.invalid, {})
                got = GOT[-1][1][key]
                self.assertEqual((type(got), got), (type(wanted), wanted))
        GOT.clear()
        refused = testing.run(CountDesk, "take", values={"count": "1e3"})
        self.assertEqual(refused.invalid, {"count": "Enter a number, such as 1250.50."})
        self.assertEqual(GOT, [], "an exponent is refused, the handler does not run")

    # -- 1.1467 -----------------------------------------------------------------------------------------------------
    def test_03_1467_years_days_and_times_take_one_form_each(self):
        """
        Scenario 1.1467: a year, a day and a date and time
        Given: a form with kind="year", "date" and "datetime", in an app whose time zone is Europe/Berlin
        When: a person sends "2026", "2026-11-30" and "2026-11-30T10:00"; then "0000", "20261130" or "2026-W48-1", and
              "2026-11-30T1000" or "2026-11-30T10"; then a time with an offset, "2026-11-30T10:00:00+00:00"
        Then: the first arrive as 2026, the day, and 10:00 in Berlin; year 0, the compact and week days and the short
              times are refused at their fields; the time with an offset arrives as the same instant in Berlin's zone
              (11:00 +01:00)
        """
        _forms()
        berlin = __import__("zoneinfo").ZoneInfo("Europe/Berlin")
        with patch.dict(os.environ, BERLIN):
            testing.run(WhenDesk, "take", values={"year": "2026", "day": "2026-11-30", "at": "2026-11-30T10:00"})
            got = GOT[-1][1]
            self.assertEqual((got["year"], got["day"]), (2026, datetime.date(2026, 11, 30)))
            self.assertEqual((got["at"], got["at"].tzinfo), (datetime.datetime(2026, 11, 30, 10, 0, tzinfo=berlin),
                                                             berlin))
            for year, day, at in (("0000", "20261130", "2026-11-30T1000"), ("2026", "2026-W48-1", "2026-11-30T10")):
                with self.subTest(year=year, day=day, at=at):
                    result = testing.run(WhenDesk, "take", values={"year": year, "day": day, "at": at})
                    wanted = {"day": "Enter a date.", "at": "Enter a date and a time."}
                    if year == "0000":
                        wanted["year"] = "Enter a year with four digits, such as 2026."
                    self.assertEqual(result.invalid, wanted)
            GOT.clear()
            testing.run(WhenDesk, "take", values={"at": "2026-11-30T10:00:00+00:00"})
            moment = GOT[-1][1]["at"]
        self.assertEqual(moment, datetime.datetime(2026, 11, 30, 10, 0, tzinfo=UTC), "the same instant")
        self.assertEqual((moment.tzinfo, moment.hour), (berlin, 11), "in the app's time zone")

    # -- 1.1468 -----------------------------------------------------------------------------------------------------
    def test_04_1468_a_repeat_row_is_named_by_ascii_digits_only(self):
        """
        Scenario 1.1468: rows a browser made up
        Given: a ui.repeat of holders
        When: a person sends row 0 and rows named "²", "٣" (Arabic-Indic three), "1000" and "x"
        Then: only row 0 arrives; the others are ignored: no failure is logged, no field is refused
        """
        _forms()
        result = testing.run(HoldersDesk, "open_account", values={
            "holders.0.name": "Ann", "holders.².name": "Bob", "holders.٣.name": "Cy",
            "holders.1000.name": "Dee", "holders.x.name": "Eve"})
        self.assertEqual((result.error, result.invalid), ("", {}))
        self.assertEqual(GOT, [("holders", [{"name": "Ann"}])])

    # -- 1.1469 -----------------------------------------------------------------------------------------------------
    def test_05_1469_options_a_state_field_does_not_hold_yet_accept_nothing(self):
        """
        Scenario 1.1469: a choice whose options the load has not filled
        Given: a choice and a several-choice whose options= is a state field holding None (not loaded, or refused), and
               a choice with allow_new=True on the same field
        When: a person sends a fund nobody offered; then the field holds ["Oak"] and "Oak" is sent
        Then: the choice says "Choose one of the options." and the several "Choose from the options."; the handler
              does not run; with allow_new=True the text is the person's own (new); once loaded, "Oak" is taken
        """
        _forms()
        forged = testing.run(PickDesk, "pick", values={"fund": "Someone else's fund", "regions": ["Mars"]})
        self.assertEqual(forged.invalid, {"fund": "Choose one of the options.", "regions": "Choose from the options."})
        self.assertEqual(GOT, [], "a value nobody offered never reaches the handler")
        testing.run(PickDesk, "tag", values={"tag": "Core"})
        self.assertEqual(GOT, [("tag", {"value": "Core", "new": True})], "allow_new keeps what was typed, as new")
        GOT.clear()
        loaded = testing.run(PickDesk, "pick", fields={"funds": ["Oak"]}, values={"fund": "Oak", "regions": ["Oak"]})
        self.assertEqual(loaded.invalid, {})
        self.assertEqual(GOT, [("pick", "Oak", ["Oak"])])

    # -- 1.1470 -----------------------------------------------------------------------------------------------------
    def test_06_1470_a_fixed_date_and_time_starts_as_app_zone_wall_time(self):
        """
        Scenario 1.1470: a datetime field written with a fixed start
        Given: an app in Europe/Berlin; a datetime field starting at 10:00 UTC (aware), and one starting at a naive 09:30
        When: the page is built, and the form is sent back with what the fields show
        Then: the aware start shows 11:00 (Berlin's wall time) and the naive one 09:30, to the minute; sent back
              unchanged with the start the field carries, each arrives as exactly its start (the naive one read in
              Berlin, its seconds kept: fix round 1, N2); the shown text alone is read to the minute
        """
        aware = datetime.datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
        naive = datetime.datetime(2026, 11, 30, 9, 30, 15)
        with patch.dict(os.environ, BERLIN):
            shown = []
            for name, start in (("aware", aware), ("naive", naive)):
                built = str(ui.form(title="Due", submit=DueDesk.save_fixed, fields=[
                    ui.field("due", kind="datetime", value=start)]).build(Build(page=f"t1ho-{name}",
                                                                                  route=f"/t1ho/{name}")))
                at = built.index('type:"datetime-local"')
                found = __import__("re").findall(r'defaultValue:"([^"]*)"', built[at - 300: at + 300])
                self.assertEqual(len(found), 1, built[at - 300: at + 300])
                shown.append(found[0])
                carried = __import__("re").findall(r'name:"due__was",type:"hidden",value:[^"]*"([^"]*)"', built)
                self.assertEqual(carried, [start.isoformat()], "the field carries its start")
                testing.run(DueDesk, "save_fixed", values={"due": found[0], "due__was": carried[0]})
                testing.run(DueDesk, "save_fixed", values={"due": found[0]})
        self.assertEqual(shown, ["2026-11-30T11:00", "2026-11-30T09:30"])
        berlin = __import__("zoneinfo").ZoneInfo("Europe/Berlin")
        self.assertEqual([one for _, one in GOT], [aware, aware, naive.replace(tzinfo=berlin),
                                                   naive.replace(second=0, tzinfo=berlin)])

    # -- 1.1471 -----------------------------------------------------------------------------------------------------
    @pytest.mark.skipif(shutil.which("node") is None, reason="node runs the browser expression")
    def test_07_1471_a_date_and_time_from_the_state_shows_as_app_zone_wall_time(self):
        """
        Scenario 1.1471: a datetime field starting with a state value
        Given: an app in Europe/Berlin; ui.field("due", kind="datetime", value=DueDesk.due)
        When: the page is built, and the browser's expression runs (under node) on what Reflex sends for the field: an
              aware value ("2026-11-30 10:00:00+00:00"), a naive one with microseconds, one in summer, nothing, and text
              that is no date
        Then: the field shows "2026-11-30T11:00", "2026-11-30T09:30", "2026-07-01T12:00", "" and "" -- never the raw
              text, which a datetime-local input would drop; and "2026-11-30T11:00" sent back is 10:00 UTC
        """
        with patch.dict(os.environ, BERLIN):
            built = str(ui.form(title="Due", submit=DueDesk.save, fields=[
                ui.field("due", kind="datetime", value=DueDesk.due)]).build(Build(page="t1ho-due", route="/t1ho/due")))
            expression = _wall_time_js(built, str(DueDesk.due), "Europe/Berlin")
            samples = ["2026-11-30 10:00:00+00:00", "2026-11-30 09:30:00.123456", "2026-07-01T10:00:00Z", None,
                       "soon"]
            program = "".join(f"console.log(JSON.stringify({expression.replace(str(DueDesk.due), json.dumps(one))}));"
                              for one in samples)
            done = subprocess.run(["node", "-e", program], capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual([json.loads(one) for one in done.stdout.split()],
                             ["2026-11-30T11:00", "2026-11-30T09:30", "2026-07-01T12:00", "", ""])
            testing.run(DueDesk, "save", values={"due": "2026-11-30T11:00"})
        self.assertEqual(GOT, [("state", datetime.datetime(2026, 11, 30, 10, 0, tzinfo=UTC))])

    # -- 1.1472 -----------------------------------------------------------------------------------------------------
    def test_08_1472_made_up_numbers_in_lex_ui_events_are_ignored(self):
        """
        Scenario 1.1472: the numbers lex.ui's own events carry
        Given: a tab on a page with a file field
        When: the browser sends ui_step_open with a dict or an infinite step, ui_left and ui_search_run with a list, a
              dict or text for their number, and a file drop whose visit is a dict
        Then: every event ends without a failure; nothing opens, nothing is reset, nothing is staged -- while the same
              drop for the tab's visit is staged and listed (fix round 1, N3: the check can fail)
        """
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        ui.form(title="Drop", submit=DropDesk.send, fields=[
            ui.field("scan", kind="file", accept=[".pdf"])]).build(Build(page="t1ho-drop", route="/t1ho/drop"))
        ident = f"{rules.ident(DropDesk.send)}|scan"

        async def scenario():
            async with testing.Harness(user="ada") as h:
                await h.open_tab("/t1ho/drop")
                await (await h.send(State, "ui_open", page="/t1ho/drop"))
                for step in ({"x": 1}, float("inf"), "-1"):
                    await (await h.send(State, "ui_step_open", step=step))
                for number in ([1], {"n": 1}, "seven"):
                    await (await h.send(State, "ui_left", number=number))
                    await (await h.send(State, "ui_search_run", field=f"{rules.ident(CountDesk.take)}|fund",
                                        number=number))
                status = await h.upload(DropDesk.send, "scan", {"a.pdf": b"%PDF-1.7\n" + b"x" * 100}, visit={"v": 1})
                forged = [one["name"] for one in dict((await h._state(State)).ui_uploads).get(ident, [])]
                good = await h.upload(DropDesk.send, "scan", {"b.pdf": b"%PDF-1.7\n" + b"y" * 100})
                listed = [one["name"] for one in dict((await h._state(State)).ui_uploads).get(ident, [])]
                return status, forged, good, listed, list(h.outcomes)

        with patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(Path(folder.name) / "ws")}):
            status, forged, good, listed, outcomes = asyncio.run(scenario())
        self.assertEqual((good, listed), (202, ["b.pdf"]), "the drop for the tab's visit is staged and listed")
        self.assertEqual(forged, [], "a drop for a visit that is no number stages nothing")
        self.assertLess(status, 500, "the drop is answered, not failed")
        self.assertEqual([o for o in outcomes if o.kind == "error"], [])

    # -- 1.1473 -----------------------------------------------------------------------------------------------------
    def test_09_1473_the_hand_off_counter_takes_ascii_digits_only(self):
        """
        Scenario 1.1473: the sign-in hand-off counter (lex_hs) in an address a link carried
        Given: a dashboard page whose address carries lex_hs=² or lex_hs= followed by 5,000 digits
        When: an anonymous tab on it sends an event, and the browser goes to /auth/start?next= that address
        Then: the event is turned into the sign-in hand-off (the counter read as 0), and /auth/start answers with the
              hand-off (303), counting the address's hand-off as the first -- never a failure
        """
        def state(url):
            from reflex.istate.data import HeaderData, ReflexURL, RouterData
            from reflex.state import State as Root

            root = Root()
            root.router = RouterData(url=ReflexURL(url), headers=HeaderData.from_router_data(
                {"headers": {"host": "localhost:8503", "origin": "http://localhost:8502"}}))
            return root

        event = SimpleNamespace(state_cls=type("S", (), {"__module__": "lex.lex_app.reflex.access"}), name="x.y",
                                payload={})
        config = SimpleNamespace(frontend_port=8502, prepend_backend_path=lambda path: path)
        env = {k: v for k, v in os.environ.items() if k not in ("DEPLOYMENT_ENVIRONMENT", "LEX_INSTANCE_HOSTS",
                                                               "REFLEX_USE_SINGLE_PORT", "DOMAIN_HOSTED")}
        from django.test import override_settings
        from starlette.testclient import TestClient

        with patch.dict(os.environ, env, clear=True), override_settings(ALLOWED_HOSTS=["localhost", "testserver"]), \
                patch("reflex.config.get_config", return_value=config):
            session.forget()
            for counter in ("²", "9" * 5000):
                with self.subTest(counter=counter[:3]):
                    update = asyncio.run(session.LexSessionMiddleware().preprocess(
                        None, state(f"http://localhost:8502/cashflows?lex_hs={counter}"), event))
                    self.assertIn("/auth/start", json.dumps(update.events[0].payload))
                    client = TestClient(session.transformer(lambda *a: None), base_url="http://localhost:8503",
                                        follow_redirects=False)
                    start = client.get("/auth/start", params={"next": f"/cashflows?lex_hs={counter}"})
                    self.assertEqual(start.status_code, 303, start.text[:300])
                    self.assertIn("lex_hs%3D1", start.headers["location"])
            session.forget()

    # -- 1.1474 -----------------------------------------------------------------------------------------------------
    def test_10_1474_a_date_filter_takes_ascii_days_only(self):
        """
        Scenario 1.1474: a table's date filter sent with another script's digits
        Given: a ui.table over rows dated March and April, filtered by its date column
        When: the browser sends the range from "٢٠٢٦-٠٤-٠١" (Arabic-Indic
              digits); then from "2026-04-01"
        Then: the first is no day: the filter stays empty and both rows show; the second keeps April
        """
        table = ui.table(DatedDesk.orders, columns=["name", ui.column("created", kind="date")], filters=["created"])
        table.build(Build(page="t1ho-dated", route="/t1ho/dated", caption="Orders"))
        state = rows_table._CACHE_BY_TABLE[table]

        async def scenario():
            async with testing.Harness(user="ada") as h:
                await h.open_tab("/t1ho/dated")

                async def names(event, **kwargs):
                    await (await h.send(state, event, **kwargs))
                    current = await h._state(state)
                    return [row["name"] for row in current.page_rows], dict(current.dates)

                await names("open")
                other = await names("set_dates", field="created",
                                    value={"start": "٢٠٢٦-٠٤-٠١", "end": ""})
                april = await names("set_dates", field="created", value={"start": "2026-04-01", "end": ""})
                return other, april

        other, april = asyncio.run(scenario())
        self.assertEqual(other, (["March", "April"], {}))
        self.assertEqual(april, (["April"], {"created": {"start": "2026-04-01", "end": ""}}))
