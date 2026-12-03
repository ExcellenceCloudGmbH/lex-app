"""lex.ui batch S: what a real, bare lex.ui app showed the day before a showcase.

Intent: an app written only with lex.ui -- no raw Reflex, no styling -- must look right and behave right as it comes.
A person holding every grant must never read "Access denied" while their grants are on the way, and a person without
the grant must still be refused and see nothing of the page before the server decided. lex-app's overview must draw
the project's dashboard as quickly as a page. A date column must show the day lex-app's API answers as a date-time,
in lex-app's time zone; a table keyed on ``id`` must get its key from ``self.api`` whatever ``fields=`` names; a table
must not say "0 results" or its rounding note while its rows are still on their way; a record opened from a list must
sit under that list in the breadcrumbs, and a calculation's run under its name. And the look must be even: text
columns take the free width, whole numbers show no decimals, a step's main action and a page's danger beside the
primary are drawn as the design says, filters keep the order written, one file is worded as one, figures wrap evenly,
a card keeps its status at its top right, a section's "?" stands after its title, a progress cell says its label
once (in the header), an empty search box offers nothing to clear, a watching job's bar offers no Stop, ``on_end=``
works without ``workspace=``, and a part refused in place is amber while a failure is red.

A regression brings any of these back. Data in these tests is invented (funds, suppliers).
Cluster 1iw -- scenarios 1.2030-1.2050 (1.2048-1.2050: the review's minors). Type: U (Reflex's own event processor through ui.testing; parts built and
compiled; lex-app's stylesheet read; node runs the browser-side date).
Covers: lex/lex_app/reflex/shell.py (lex_page, _decided, deciding_notice, _any_shown, header_actions, header_search),
lex/lex_app/reflex/access.py (LexAccessState.load), lex/lex_app/reflex/ui/state.py (_ui_start, ui_frame_open,
ui_frame_decided, ui_failed_refused), lex/lex_app/reflex/dashboards.py (overview, dashboard_page),
lex/lex_app/reflex/data.py (local_day, time_zone, _fetch_page, ReadAgain.refused_read),
lex/lex_app/reflex/ui/context.py (Api.list, record_keys), lex/lex_app/reflex/ui/pages/rows_table.py (_wire, _all),
lex/lex_app/reflex/ui/pages/tables.py (until_read, _toolbar, _specs, _renderer, _share_bar, read_failed),
lex/lex_app/reflex/ui/pages/declare.py (_route_parent), lex/lex_app/reflex/ui/pages/calculation.py (view_crumb, _new),
lex/lex_app/reflex/ui/pages/vocab.py (day_in_browser, digits_of, shape, Stat, stats_bar, Button.quiet),
lex/lex_app/reflex/ui/pages/kinds.py (_buttons, states, help_after_title), lex/lex_app/reflex/ui/pages/steps.py
(_lead_button), lex/lex_app/reflex/ui/pages/forms.py (one_file, job_progress, Form._page),
lex/lex_app/reflex/ui/pages/cards.py, lex/lex_app/reflex/ui/pages/finds.py, lex/lex_app/reflex/ui/pages/tree.py,
lex/lex_app/reflex/ui/pages/jobparts.py (job_progress stop=), lex/lex_app/reflex/ui/handlers.py (on_end),
lex/lex_app/reflex/ui/runs.py (note_failed), lex/lex_app/reflex/ui/rows.py (failure),
lex/lex_app/reflex/_js/lex_rfds.css, docs_site/content (the pages that say it).
Run: python -m lex pytest lex/test_project/tests/init/test_1iw_ui_batch_s.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import json
import pathlib
import re
import shutil
import subprocess
from types import SimpleNamespace

import pytest
import reflex as rx
from django.test import SimpleTestCase, override_settings
from reflex.compiler.compiler import compile_page

from lex import ui
from lex.lex_app.reflex import shell
from lex.lex_app.reflex.design import lex_head_components
from lex.lex_app.reflex.ui import context, testing
from lex.lex_app.reflex.ui.pages import declare, rows_table, vocab
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State
from lex.test_project.tests.init.test_1eb_ui_frame_nav import FrameCase

pytestmark = pytest.mark.init

ROOT = pathlib.Path(__file__).resolve().parents[4]
REPORT_READ = "lex_app.Report:read"


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _css() -> str:
    """lex-app's stylesheet as every page's head carries it, on one line."""
    text = "\n".join(str(one) for one in lex_head_components()).replace("\\n", " ").replace('\\"', '"')
    return re.sub(r"\s+", " ", text)


def _nodes(component):
    """Every component of ``component``'s tree, the component first."""
    yield component
    for child in getattr(component, "children", None) or []:
        yield from _nodes(child)


def _conds(component, needle: str) -> list:
    """The ``rx.cond`` components whose condition mentions ``needle``."""
    return [node for node in _nodes(component) if type(node).__name__ == "Cond" and needle in str(node.cond)]


def _classes(node) -> list[str]:
    value = getattr(node, "class_name", None)
    return [] if value is None else str(value).strip('"').split()


def _guarded_by(component, part_class: str, needle: str) -> list[bool]:
    """For each node of class ``part_class``: whether it is drawn only inside a condition mentioning ``needle``."""
    found: list[bool] = []

    def walk(node, inside: bool) -> None:
        if part_class in _classes(node):
            found.append(inside)
        here = inside or (type(node).__name__ == "Cond" and needle in str(node.cond))
        for child in getattr(node, "children", None) or []:
            walk(child, here)

    walk(component, False)
    return found


def _clear_slots(component, needle: str) -> list[bool]:
    """For each right-hand slot of a text field (a search box's clear button): whether it is drawn only inside a
    condition mentioning ``needle``."""
    found: list[bool] = []

    def walk(node, inside: bool) -> None:
        if type(node).__name__ == "TextFieldSlot" and "right" in str(getattr(node, "side", "")):
            found.append(inside)
        here = inside or (type(node).__name__ == "Cond" and needle in str(node.cond))
        for child in getattr(node, "children", None) or []:
            walk(child, here)

    walk(component, False)
    return found


def _js(expression: str) -> str:
    """What the browser makes of a JavaScript expression (node)."""
    done = subprocess.run([shutil.which("node"), "-e", f"process.stdout.write(String({expression}))"],
                          capture_output=True, text=True, timeout=30, check=True)
    return done.stdout


def _session(steps, url="/", **harness):
    async def scenario():
        async with testing.Harness(**harness) as h:
            await h.open_tab(url)
            return await steps(h)

    return asyncio.run(scenario())


class IwFunds(ui.State):
    """A neutral fund desk: rows with dates as lex-app's API answers them, figures, a load that may be refused."""

    as_of: str = ""
    nav: float = 0.0
    count: float = 0.0
    opened: list[str] = []

    @ui.load
    def open(self):
        self.opened = [*self.opened, "open"]
        self.as_of = "2024-03-30T23:00:00+00:00"

    @ui.rows
    def funds(self):
        return [
            {"id": 1, "fund": "Fund Alpha", "closed": "2024-03-30T23:00:00+00:00", "vehicles": 4, "paid": "1200.50"},
            {"id": 2, "fund": "Fund Beta", "closed": datetime.datetime(2023, 12, 31, 23, 30,
                                                                       tzinfo=datetime.timezone.utc),
             "vehicles": 1, "paid": "800"},
            {"id": 3, "fund": "Fund Gamma", "closed": "2022-06-30T10:00:00", "vehicles": 23, "paid": "0"},
            {"id": 4, "fund": "Fund Delta", "closed": "2025-01-15", "vehicles": 6, "paid": None},
        ]

    @ui.rows
    def suppliers(self):
        return self.api.all("lex_app.Supplier", fields=["name"])

    @ui.load
    def refused(self):
        raise ui.Refuse("This quarter is closed, so its figures are not shown here.")

    @ui.load
    def broken(self):
        raise RuntimeError("the ledger is away")

    @ui.rows
    def refused_rows(self):
        raise ui.Refuse("Only the fund's team sees its investors.")

    @ui.rows
    def broken_rows(self):
        raise RuntimeError("the ledger is away")

    @ui.action
    def build_pack(self):
        return None

    @ui.action
    def start_over(self):
        return None

    @ui.action
    def upload(self, values):
        return None

    @ui.action
    def save_supplier(self, values):
        return None

    @ui.action
    def upload_one(self, values):
        return None

    @ui.action
    def upload_many(self, values):
        return None

    @ui.rows
    def cards(self):
        return [{"id": 1, "fund": "Fund Alpha Infrastructure Growth Partners", "state": "Investing"}]

    @ui.rows
    def staged(self, view):
        return [{"id": 1, "fund": "Fund Alpha", "stage": "open", "state": "Investing"}]

    @ui.action
    def after(self, outcome):
        self.opened = [*self.opened, f"ended:{outcome['status']}"]

    @ui.job(on_end="after")
    def watch(self):
        yield ui.progress(0.5, "Half way")

    @ui.job
    def watch_runs(self):
        yield ui.progress(0.5, "1 of 2 runs settled")


class _ListApi(context.Api):
    """lex-app's own ``self.api.list``/``all``, answering one page as lex-app's API does: every field of each record."""

    def __init__(self) -> None:
        self.asked: list = []

    def _call(self, method, *args, **kwargs):
        self.asked.append((method, args, kwargs))
        return {"count": 2, "results": [{"id": 7, "name": "Harbor Supplies", "city": "Kiel", "created_by": "x"},
                                        {"id": 9, "name": "Birch Tools", "city": "Ulm", "created_by": "y"}]}


def _reports_page(route: str = "/s1/reports"):
    @ui.page(route, nav="Reports", requires=ui.permission("lex_app.Report", "read"))
    def reports():
        return ui.record(title="Reports", load=IwFunds.open,
                         sections=[ui.section("About", ui.text("Quarterly figures of Fund Alpha."))])

    return reports


class TestCluster01iw_GrantsFirst(FrameCase):
    """1.2030: a guarded page and the navigation wait for the server's decision, made with the person's grants."""

    # -- 1.2030 --------------------------------------------------------
    def test_1_2030_a_guarded_page_waits_for_the_servers_decision_and_still_refuses(self) -> None:
        """
        Scenario 1.2030: a page that requires a permission, opened by a person who holds it and by one who does not.
        Given: /s1/reports requires lex_app.Report:read and loads IwFunds.open; the frame lists it (a guarded entry).
        When:  the page is built in lex-app's frame; anna (with the grant) and carl (without) open it; anna opens
               another page after it.
        Then:  until the opener answered, the page shows a loading state -- neither its content nor the no-access
               notice ("Access denied" for a second to a person holding every grant); the answer is the server's,
               from the person's grants: yes for anna (her load ran), no for carl (no load ran, the notice is his
               page); RFDS's own check stays inside (both must grant); an answer of another page is dropped when a
               page opens, so the page waits again when shown again; and the navigation shows a quiet placeholder
               for its guarded areas until the frame is decided for the person, not "Overview" alone.
        """
        _reports_page()

        @ui.page("/s1/orders", nav="Orders")
        def orders():
            return ui.record(title="Orders", sections=[ui.section("About", ui.text("Weekly orders."))])

        declare.finalize()
        page = self.page_named("/s1/reports")()
        [decision] = [one for one in _conds(page, "ui_access") if '"yes"' in str(one.cond)]
        granted, pending = decision.children
        self.assertIn("Quarterly figures", _text(granted), "the page itself only once the server granted it")
        self.assertIn(REPORT_READ, _text(granted), "and RFDS's own check of the grant stays inside")
        [refusal] = [one for one in _conds(pending, "ui_access") if '"no"' in str(one.cond)]
        refused, deciding = refusal.children
        self.assertIn("rfds-access-denied", _text(refused), "a refusal shows the no-access notice")
        for absent in ("rfds-access-denied", "Quarterly figures"):
            with self.subTest(absent=absent):
                self.assertNotIn(absent, _text(deciding), "before the decision nothing of either")
        self.assertIn("data-lex-deciding", _text(deciding), "but a loading state")
        compile_page("/s1/reports", page)

        async def visit(user, grants):
            async def steps(h):
                await (await h.send(State, "ui_open", page="/s1/reports"))
                await asyncio.sleep(0.05)
                first = dict((await h._state(State)).ui_access)
                opened = list((await h.fields(IwFunds))["opened"])
                await (await h.send(State, "ui_open", page="/s1/orders"))
                return first, opened, dict((await h._state(State)).ui_access)

            async with testing.Harness(user=user, grants=grants) as h:
                await h.open_tab("/s1/reports")
                return await steps(h)

        first, opened, after = asyncio.run(visit("anna", [REPORT_READ]))
        self.assertEqual(first, {"/s1/reports": {"granted": "yes", "message": ""}}, "anna's grants: yes")
        self.assertEqual(opened, ["open"], "her page's load ran")
        self.assertEqual(after, {}, "another page dropped the answer: shown again, the page waits for a new one")
        first, opened, _ = asyncio.run(visit("carl", []))
        self.assertEqual(first, {"/s1/reports": {"granted": "no", "message": ""}}, "carl is still refused")
        self.assertEqual(opened, [], "and nothing of the page was read for him")

        nav = shell.side_nav()
        [deciding_nav] = [one for one in _conds(nav, "ui_frame_decided")]
        self.assertIn("data-lex-nav-deciding", _text(deciding_nav.children[1]), "a placeholder until decided")
        self.assertNotIn("Reports", _text(deciding_nav.children[1]), "never the entries themselves")

        async def frame(h):
            before = (await h._state(State)).ui_frame_decided
            await (await h.send(State, "ui_frame_open"))
            for _ in range(200):
                if (await h._state(State)).ui_frame_decided:
                    break
                await asyncio.sleep(0.01)
            state = await h._state(State)
            return before, state.ui_frame_decided, list(state.ui_frame_shown)

        before, decided, shown = _session(frame, url="/s1/orders", user="anna", grants=[REPORT_READ])
        self.assertEqual((before, decided), (False, True), "the frame's decision for the person marks it decided")
        self.assertIn("/s1/reports", shown)


class TestCluster01iw_Overview(SimpleTestCase):
    """1.2031: lex-app's overview draws the project's dashboard with the page."""

    # -- 1.2031 --------------------------------------------------------
    def test_1_2031_the_overview_draws_the_projects_dashboard_without_a_round_trip(self) -> None:
        """
        Scenario 1.2031: ``/`` with the project's ``main()`` (a @ui.dashboard whose record loads on mount).
        Given: a structure whose main() is a record loading IwFunds.open -- the same content a @ui.page renders.
        When:  lex-app's dashboard page is built; its ``overview`` is asked for "/", "/?model=fund&pk=1" and an
               address not known yet (the page's first draw).
        Then:  the project's dashboard is drawn as soon as the address names no model, not after the server's
               resolve answered (a round trip later: under a screenshot's virtual time it never arrived, and the
               page stayed on its skeleton); a model's or a record's view still waits for resolve; before the
               address is known nothing of the overview mounts.
        """
        from lex.lex_app.reflex.dashboards import LexDashboardState, dashboard_page

        @ui.dashboard
        def main():
            return ui.record(title="Desk", load=IwFunds.open,
                             sections=[ui.section("About", ui.text("Quarterly figures of Fund Alpha."))])

        index = dashboard_page(SimpleNamespace(main=main, __name__="iw_structure"), lambda: {})()
        [overview] = _conds(index, "overview")
        self.assertIn("Quarterly figures", _text(overview.children[0]), "drawn when the address names no model")
        self.assertIn("iw_funds.open", _text(overview.children[0]), "and its load starts as it mounts")
        self.assertNotIn("Quarterly figures", _text(overview.children[1]), "the resolved views hold no second copy")
        fget = LexDashboardState.computed_vars["overview"].fget

        def asked(path, query):
            return fget(SimpleNamespace(router=SimpleNamespace(url=SimpleNamespace(path=path, query_parameters=query))))

        self.assertTrue(asked("/", {}))
        self.assertFalse(asked("/", {"model": "fund", "pk": "1"}), "a record's view waits for resolve")
        self.assertFalse(asked("", {}), "nothing before the address is known")


class TestCluster01iw_Dates(SimpleTestCase):
    """1.2032: a date column, a date fact and a date figure show the day of a date-time, in lex-app's time zone."""

    # -- 1.2032 --------------------------------------------------------
    @override_settings(TIME_ZONE="Europe/Berlin")
    def test_1_2032_a_date_time_shows_its_day_in_lex_apps_time_zone(self) -> None:
        """
        Scenario 1.2032: lex-app's API answers a date-time ("2024-03-30T23:00:00+00:00") for a date column.
        Given: rows whose `closed` is ISO date-time text with an offset, an aware datetime, a date-time without an
               offset and a plain date; lex-app's time zone Europe/Berlin (then UTC).
        When:  a table with ui.column("closed", kind="date") reads them; a fact and a stat of kind="date" show a
               state value and a constant holding such a date-time.
        Then:  each cell is the day, never "--": 23:00 UTC on 30 March is 31 March in Berlin, 23:30 UTC on New
               Year's Eve is 1 January; a date-time without an offset is the day it says; a date stays; in UTC the
               first is 30 March. The browser works out a state value's day the same way (node runs it), and a
               fact or a stat given a constant is the day already.
        """
        from lex.lex_app.reflex.data import local_day

        table = ui.table(IwFunds.funds, columns=["fund", ui.column("closed", kind="date")])
        rows = testing.rows(IwFunds.funds, table=table)
        self.assertEqual([row["closed"] for row in rows], ["2024-03-31", "2024-01-01", "2022-06-30", "2025-01-15"])
        with override_settings(TIME_ZONE="UTC"):
            self.assertEqual(local_day("2024-03-30T23:00:00+00:00"), "2024-03-30")
            self.assertEqual(_js(str(vocab.day_in_browser(rx.Var.create("2024-03-30T23:00:00+00:00")))),
                             "2024-03-30")
        self.assertEqual(local_day("2024-03-30T23:00:00Z"), "2024-03-31", "a Z is UTC")
        self.assertEqual(local_day(None), None)
        self.assertEqual(local_day("not a date at all"), "not a date at all")
        for given, day in (("2024-03-30T23:00:00+00:00", "2024-03-31"), ("2023-12-31T23:30:00Z", "2024-01-01"),
                           ("2022-06-30T10:00:00", "2022-06-30"), ("2025-01-15", "2025-01-15"), ("", "")):
            with self.subTest(given=given):
                self.assertEqual(_js(str(vocab.day_in_browser(rx.Var.create(given)))), day)
        fact = _text(ui.fact("Data as of", IwFunds.as_of, kind="date").build(Build(page="p", route="/p")))
        self.assertIn("Intl.DateTimeFormat", fact, "a state value's day is worked out in the browser")
        self.assertIn("Europe/Berlin", fact, "in lex-app's time zone")
        constant = _text(ui.stat("First close", "2024-03-30T23:00:00+00:00", kind="date").build(
            Build(page="p", route="/p")))
        self.assertIn("2024-03-31", constant)
        self.assertNotIn("T23:00", constant)


class TestCluster01iw_ApiKeys(SimpleTestCase):
    """1.2033: ``self.api.list/all(fields=...)`` always hands back the record's key."""

    # -- 1.2033 --------------------------------------------------------
    def test_1_2033_fields_keeps_the_records_key_for_a_table_keyed_on_it(self) -> None:
        """
        Scenario 1.2033: a rows handler reads suppliers with fields=["name"] and a table is keyed on id.
        Given: lex-app's own self.api (its list answered as lex-app's API answers: every field of each record).
        When:  list and all are asked with fields=["name"]; a table over the handler reads it.
        Then:  each row has the fields asked for and the record's key (id) -- never the fields not asked for; the
               table gets its key, where it failed with "row 0 has no 'id'"; a model's own primary key name is
               kept too.
        """
        api = _ListApi()
        listed = api.list("lex_app.Supplier", fields=["name"])
        self.assertEqual(list(listed), [{"id": 7, "name": "Harbor Supplies"}, {"id": 9, "name": "Birch Tools"}])
        self.assertEqual(list(api.all("lex_app.Supplier", fields=["name"])), list(listed))
        self.assertEqual(context.record_keys(SimpleNamespace(_meta=SimpleNamespace(pk=SimpleNamespace(name="code")))),
                         ("id", "pk", "code"))
        rows = testing.rows(IwFunds.suppliers, api=_ListApi(),
                            table=ui.table(IwFunds.suppliers, columns=["name"]))
        self.assertEqual([(row["id"], row["name"]) for row in rows], [("7", "Harbor Supplies"), ("9", "Birch Tools")])


class TestCluster01iw_RowsArrive(SimpleTestCase):
    """1.2034: a table says its count and its rounding note once its rows arrived."""

    # -- 1.2034 --------------------------------------------------------
    def test_1_2034_no_count_and_no_rounding_note_while_the_rows_load(self) -> None:
        """
        Scenario 1.2034: a searched table with totals, still reading its rows.
        Given: ui.table(IwFunds.funds, search=True, totals={"paid": "sum"}).
        When:  it is built.
        Then:  its toolbar's row count ("0 results" while nothing arrived) and RFDS's rounding note ("Components may
               not add to totals due to rounding.", under the skeleton) are drawn only once the table has read its
               rows (its loaded_at); a model table's rounding note the same.
        """
        table = ui.table(IwFunds.funds, columns=["fund", ui.column("paid", kind="money", currency="EUR")],
                         search=True, totals={"paid": "sum"})
        built = table.build(Build(page="funds_1iw", route="/s5/funds", caption="Funds"))
        for part in ("rfds-table-toolbar-count", "rfds-data-table-footnote"):
            with self.subTest(part=part):
                self.assertEqual(_guarded_by(built, part, "loaded_at"), [True], f"{part} waits for the rows")


class TestCluster01iw_Crumbs(FrameCase):
    """1.2035: a record opened from a list sits under it; a calculation's run is named, never its bare key."""

    # -- 1.2035 --------------------------------------------------------
    def test_1_2035_a_record_opened_from_cards_has_its_parent_and_a_run_its_name(self) -> None:
        """
        Scenario 1.2035: breadcrumbs of a record opened by the address its row carries, and of a calculation's run.
        Given: /s6/companies (listed under Portfolio) shows ui.cards(open="page") whose rows carry ui.address(...)
               of /s6/companies/[key]; a calculation page whose past runs' first column is `region`.
        When:  lex-app places the pages; the run's crumb is read.
        Then:  the company's trail is Portfolio > Companies (a link) > the company, as a record opened from a table
               of that list is placed; the run's crumb is lex-app's name of the record, else its first past-runs
               column ("north"), else "Run 3" -- never the bare key alone.
        """
        from lex.test_project.tests.init.models import UiRegionReport

        @ui.page("/s6/companies", nav="Portfolio")
        def companies():
            return ui.record(title="Companies", sections=[ui.section("Companies", ui.cards(
                IwFunds.funds, title="fund", open="page"))])

        @ui.page("/s6/companies/[key]")
        def company():
            return ui.record(title="Fund Alpha", sections=[ui.section("About", ui.text("Invented."))])

        @ui.page("/s6/regions", nav="Reports")
        def regions():
            return ui.calculation(UiRegionReport, title="Region report",
                                  fields=[ui.field("region", required=True), ui.field("year", kind="year",
                                                                                     required=True)],
                                  history=ui.table(UiRegionReport, columns=["region", "year"]))

        declare.finalize()
        place = shell.place_of("/s6/companies/[key]")
        self.assertEqual((place.area, place.parent, place.parent_title), ("Portfolio", "/s6/companies", "Companies"))
        trail = str(shell.breadcrumbs("/s6/companies/[key]"))
        self.assertIn('"/s6/companies"', trail, "the list is a link back")
        _, words = shell.place_of("/s6/regions").view
        said = str(words)
        for expected in ("run_name", '"region"', "Run {run}"):
            with self.subTest(expected=expected):
                self.assertIn(expected, said)


class TestCluster01iw_Columns(SimpleTestCase):
    """1.2036-1.2037: columns take the width their content needs; numbers read alike everywhere."""

    # -- 1.2036 --------------------------------------------------------
    def test_1_2036_text_columns_take_the_free_width_and_short_ones_their_content(self) -> None:
        """
        Scenario 1.2036: a name column beside number, money and date columns at 1440 px.
        Given: ui.column("fund", kind="name") and short columns.
        When:  the table is built; lex-app's stylesheet is read.
        Then:  the name column has a least width (RFDS's field width) and no fixed one, so it grows into the free
               width instead of wrapping a long name onto two or three lines; a number, money, share and date column
               (RFDS's rfds-num) is as wide as its content; a code column keeps its narrow width.
        """
        table = ui.table(IwFunds.funds, columns=[ui.column("fund", kind="name"), ui.column("vehicles", kind="number"),
                                                 ui.column("closed", kind="date"), ui.column("paid", kind="code")])
        built = _text(table.build(Build(page="cols_1iw", route="/s7/cols", caption="Funds"))).replace(" ", "")
        self.assertNotIn("var(--rfds-size-field-md)", built, "no fixed width for a name")
        self.assertIn("var(--rfds-size-field-xs)", built, "a code stays narrow")
        css = _css()
        self.assertIn("html .rfds-data-table :is(th, td).rfds-num { inline-size: 1%; }", css)
        self.assertIn('html .rfds-data-table :is(th[data-rfds-sticky="start"], .rfds-cell-identity) { '
                      "min-inline-size: min(12rem, 30vw); }", css, "the row's name keeps room")

    # -- 1.2037 --------------------------------------------------------
    def test_1_2037_whole_numbers_show_no_decimals_and_small_money_figures_read_compact(self) -> None:
        """
        Scenario 1.2037: numbers in a column, a fact and a stat; a money stat of zero beside one of millions.
        Given: a number column without digits=, ui.fact(kind="number") of a float state value, and money stats.
        When:  each is built; a whole and a fractional value are asked for their decimals.
        Then:  a whole number shows none ("4", never "4.00") -- in a column and a fact decided per value, in the
               browser for a state value; a fractional one two; digits= still wins; a money stat under 1,000 reads
               in the compact style of its neighbours ("€0", not "€0.00" beside "€66.8M").
        """
        self.assertEqual((vocab.digits_of(4), vocab.digits_of(4.0), vocab.digits_of(4.5)), (0, 0, 2))
        decided = vocab.digits_of(IwFunds.count)
        self.assertEqual(_js(str(vocab.digits_of(rx.Var.create(4.0)))), "0")
        self.assertEqual(_js(str(vocab.digits_of(rx.Var.create(4.25)))), "2")
        self.assertIn("Number.isInteger", str(decided))
        column = _text(ui.table(IwFunds.funds, columns=["fund", ui.column("vehicles", kind="number")]).build(
            Build(page="num_1iw", route="/s8/num", caption="Funds")))
        self.assertIn("Number.isInteger", column, "a number column decides its decimals per value")
        fixed = _text(ui.table(IwFunds.funds, columns=["fund", ui.column("vehicles", kind="number", digits=3)]).build(
            Build(page="num3_1iw", route="/s8/num3", caption="Funds")))
        self.assertNotIn("Number.isInteger", fixed, "digits= wins")
        fact = _text(ui.fact("Count", IwFunds.count, kind="number").build(Build(page="p", route="/p")))
        self.assertIn("Number.isInteger", fact)
        zero = _text(ui.stat("Distributed", IwFunds.nav, kind="money", currency="EUR").build(
            Build(page="p", route="/p")))
        self.assertIn("Math.abs(Number(", zero, "an amount under 1,000 is drawn whole")
        self.assertIn('"maximumFractionDigits":0', zero.replace(" ", "")) if '"maximumFractionDigits"' in zero \
            else self.assertIn("digits", zero)
        constant = _text(ui.stat("Distributed", 0, kind="money", currency="EUR").build(Build(page="p", route="/p")))
        self.assertNotIn("0.00", constant)


class TestCluster01iw_Actions(SimpleTestCase):
    """1.2038-1.2039: one loud action per step and page; a calculation's form in line with its past runs."""

    # -- 1.2038 --------------------------------------------------------
    def test_1_2038_a_steps_main_action_is_primary_and_a_danger_beside_the_primary_is_quiet(self) -> None:
        """
        Scenario 1.2038: a step whose body holds its main action; a page header with a primary and "Start over".
        Given: ui.steps with a step whose body has ui.button("Build the pack", ...); a step holding a form; a record
               whose actions are a button and a danger button.
        When:  each is built.
        Then:  the step's first button is the primary (blue) one; a step holding a form keeps its submit as its
               only primary; the danger beside the page's primary is RFDS's danger outlined, not a second filled
               button; the author's parts are not changed.
        """
        build = ui.button("Build the pack", IwFunds.build_pack)
        steps = ui.steps([ui.step("Set up", body=[ui.text("Choose the quarter.")]),
                          ui.step("Build", body=[ui.text("Build the pack."), build])])
        drawn = _text(steps.build(Build(page="steps_1iw", route="/s9/steps")))
        self.assertIn('"data-rfds-intent":"primary"', drawn.replace(" ", ""), "the step's main action is primary")
        self.assertFalse(build.primary, "a copy: the author's part is unchanged")
        form = ui.steps([ui.step("Upload", body=[ui.fields([ui.field("note")], submit=IwFunds.upload,
                                                           submit_label="Upload"),
                                                 ui.button("Build the pack", IwFunds.build_pack)]),
                         ui.step("Done", body=[ui.text("Done.")])])
        held = _text(form.build(Build(page="form_1iw", route="/s9/form"))).replace(" ", "")
        self.assertEqual(held.count('"data-rfds-intent":"primary"'), 1, "the form's submit is that step's one primary")
        page = ui.record(title="Close the quarter", actions=[
            ui.button("Close the quarter", IwFunds.build_pack),
            ui.button("Start over", IwFunds.start_over, tone="danger", confirm="Start over?")],
            sections=[ui.section("About", ui.text("Steps."))])
        header = _text(page.build(Build(page="hdr_1iw", route="/s9/hdr"))).replace(" ", "")
        self.assertIn('variant:"outline"', header.replace('"variant":"outline"', 'variant:"outline"'),
                      "the danger beside the primary is outlined")
        self.assertNotIn('"color":"red","variant":"solid"', header)

class TestCluster01iw_CalculationForm(FrameCase):
    """1.2039: a calculation's form in line with its past runs."""

    # -- 1.2039 --------------------------------------------------------
    def test_1_2039_a_calculations_form_stands_in_line_with_its_past_runs(self) -> None:
        """
        Scenario 1.2039: a calculation page's form and its "Past runs".
        Given: ui.calculation(UiRegionReport, history=ui.table(...)).
        When:  it is built.
        Then:  the form's page takes the full width as the past runs do -- not RFDS's narrow, centred form column,
               which indented the form beside a full-width table; a plain ui.form stays narrow.
        """
        from lex.test_project.tests.init.models import UiRegionReport

        @ui.page("/s10/calc", nav="Reports", requires=ui.read(UiRegionReport))
        def calc():
            return ui.calculation(UiRegionReport, title="Region report",
                                  fields=[ui.field("region", required=True), ui.field("year", kind="year",
                                                                                     required=True)],
                                  history=ui.table(UiRegionReport, columns=["region", "year"]))

        declare.finalize()
        drawn = _text(self.page_named("/s10/calc")()).replace(" ", "")
        self.assertNotIn('"data-rfds-width":"form"', drawn, "no narrow form column on a calculation page")
        form = _text(ui.form(title="New supplier", fields=[ui.field("name")], submit=IwFunds.save_supplier).build(
            Build(page="form_1iw", route="/s10/form"))).replace(" ", "")
        self.assertIn('"data-rfds-width":"form"', form, "a form page stays narrow")



class TestCluster01iw_Toolbar(SimpleTestCase):
    """1.2040-1.2041: filters in the order written; one file worded as one."""

    # -- 1.2040 --------------------------------------------------------
    def test_1_2040_the_toolbar_keeps_the_order_filters_were_written_in(self) -> None:
        """
        Scenario 1.2040: filters=[chips, a dropdown column, a switch].
        Given: a rows table whose filters are a chip group, then the "fund" column, then a switch.
        When:  it is built.
        Then:  the toolbar shows the chips first, then the dropdown, then the switch -- never the column filters
               first whatever the order written.
        """
        kinds = ui.chips("stage", {"all": "All", "open": "Open"}, label="Stage")
        table = ui.table(IwFunds.staged, columns=["fund", "stage"],
                         filters=[kinds, "fund", ui.switch_filter("closed_too", "Show closed")])
        drawn = _text(table.build(Build(page="order_1iw", route="/s11/order", caption="Funds")))
        chips, dropdown, switch = (drawn.find('"data-lex-chips":"stage"'), drawn.find("filter_fund"),
                                   drawn.find("Show closed"))
        self.assertTrue(-1 < chips < dropdown < switch, (chips, dropdown, switch))

    # -- 1.2041 --------------------------------------------------------
    def test_1_2041_a_field_taking_one_file_is_worded_for_one(self) -> None:
        """
        Scenario 1.2041: ui.field(kind="file", max_files=1, max_mb=5) and one taking several.
        Given: both fields in a ui.fields part.
        When:  they are built.
        Then:  the single file's zone says "Drag a file here or choose one", "Choose a file" and "One file, up to
               5 MB" -- never "choose files ... 5 MB each"; a field taking several keeps RFDS's plural words.
        """
        def zone(max_files):
            part = ui.fields([ui.field("statement", kind="file", accept=[".pdf"], max_files=max_files, max_mb=5)],
                             submit=IwFunds.upload_one if max_files == 1 else IwFunds.upload_many,
                             submit_label="Upload")
            return _text(part.build(Build(page=f"file{max_files}_1iw", route=f"/s12/file{max_files}")))

        one = zone(1)
        for expected in ("Drag a file here or choose one", "Choose a file", "One file, up to {size} MB"):
            with self.subTest(expected=expected):
                self.assertIn(expected, one)
        for absent in ("Drag files here or choose files", "MB each", '"Choose files"'):
            with self.subTest(absent=absent):
                self.assertNotIn(absent, one)
        self.assertIn("Drag files here or choose files", zone(20), "several files keep the plural")


class TestCluster01iw_Phone(SimpleTestCase):
    """1.2042-1.2043: the header's status at 390 px; figures that wrap evenly; cards even in a row."""

    # -- 1.2042 --------------------------------------------------------
    def test_1_2042_the_header_status_gives_way_on_a_phone_and_figures_wrap_evenly(self) -> None:
        """
        Scenario 1.2042: ui.frame(actions=[ui.status(...)]) and ui.stats of four figures, at 390 px.
        Given: lex-app's stylesheet; a header status; four key figures.
        When:  they are built and the stylesheet is read.
        Then:  the header's status is marked and hidden below 520 px (never cut to "Report..."); the figures say
               their count and wrap evenly as their row narrows (four: 4, then 2 and 2, then one column; six: 6, 3+3,
               2+2+2), never three and one.
        """
        ui.frame(actions=[ui.status("Reporting 24 Q1", tone="info")])
        try:
            drawn = _text(rx.fragment(*shell.header_actions()))
        finally:
            ui.frame()
        self.assertIn('"data-lex-header-status":"true"', drawn.replace(" ", ""))
        figures = _text(ui.stats([ui.stat("A", 1), ui.stat("B", 2), ui.stat("C", 3), ui.stat("D", 4)]).build(
            Build(page="p", route="/p")))
        self.assertIn('"data-lex-stats-of":"4"', figures.replace(" ", ""))
        css = _css()
        for rule in ("@media (max-width: 519.98px) { html [data-lex-header-status] { display: none; } }",
                     "html [data-lex-stats-of] { container-type: inline-size; }",
                     'html [data-lex-stats-of="4"] > .rfds-metrics-bar { grid-template-columns: repeat(4, minmax(0, '
                     '1fr)); }',
                     "html :is([data-lex-stats-of=\"2\"], [data-lex-stats-of=\"4\"], [data-lex-stats-of=\"6\"]) > "
                     ".rfds-metrics-bar { grid-template-columns: repeat(2, minmax(0, 1fr)); }"):
            with self.subTest(rule=rule[:40]):
                self.assertIn(rule, css)

    # -- 1.2043 --------------------------------------------------------
    def test_1_2043_a_cards_status_stays_top_right_and_cards_in_a_row_are_even(self) -> None:
        """
        Scenario 1.2043: ui.cards with a long title and a status.
        Given: cards over funds with a status column.
        When:  they are built and the stylesheet is read.
        Then:  the card's title and status share one line that does not wrap (the title wraps inside its own
               space), the status keeps its size at the top right, and each card fills its row's height.
        """
        cards = ui.cards(IwFunds.cards, title="fund", status=ui.column("state", kind="status"))
        drawn = _text(cards.build(Build(page="cards_1iw", route="/s14/cards", caption="Funds")))
        self.assertIn('"data-lex-card-top":"true"', drawn.replace(" ", ""))
        css = _css()
        for rule in ("html .rfds-cluster[data-lex-card-top] { flex-wrap: nowrap; align-items: flex-start; }",
                     "html [data-lex-card-top] > :last-child { flex: none; }",
                     "html [data-lex-card] > .rfds-card { flex: 1 1 auto; }"):
            with self.subTest(rule=rule[:40]):
                self.assertIn(rule, css)


class TestCluster01iw_Quiet(SimpleTestCase):
    """1.2044-1.2045: a section's "?" after its title, a progress cell without its label, a search box clear."""

    # -- 1.2044 --------------------------------------------------------
    def test_1_2044_a_sections_help_stands_after_its_title_and_a_progress_cell_has_no_label(self) -> None:
        """
        Scenario 1.2044: ui.section(help=) on a record and alone; a progress column.
        Given: a record of two sections, one with help=; a titled section with help=; a share column.
        When:  they are built.
        Then:  the "?" stands right after the section's title, on its line (beside the heading, in one row) -- not
               alone on a line under it; a progress cell draws its bar named by the label for screen readers, never
               the label's words again in every cell.
        """
        record = _text(ui.record(title="Desk", sections=[
            ui.section("At a glance", ui.text("Figures."), help="The latest figures, over every fund."),
            ui.section("Funds", ui.text("Funds."))]).build(Build(page="help_1iw", route="/s15/help")))
        self.assertEqual(record.replace(" ", "").count('"data-lex-titled":"true"'), 1, "the one section's help")
        alone = _text(ui.section("At a glance", ui.text("Figures."), help="The latest figures.").build(
            Build(page="p", route="/p")))
        self.assertIn('"data-lex-titled":"true"', alone.replace(" ", ""))
        share = _text(ui.table(IwFunds.funds, columns=["fund", ui.column("vehicles", label="Called",
                                                                         kind="progress")]).build(
            Build(page="share_1iw", route="/s15/share", caption="Funds")))
        self.assertNotIn("rfds-progress-bar-label", share, "no label in the cell")
        self.assertIn('"aria-label"', share.replace(" ", ""), "the bar keeps its name")

    # -- 1.2045 --------------------------------------------------------
    def test_1_2045_an_empty_search_box_offers_nothing_to_clear(self) -> None:
        """
        Scenario 1.2045: the header's search box, a table's and a ui.find box.
        Given: ui.frame(search=a page); a searched table.
        When:  they are built.
        Then:  each box's clear button ("x") is drawn only while the box holds text.
        """
        from lex.lex_app.reflex.ui.pages import tree

        box = tree.search_box(IwFunds.as_of, on_change=IwFunds.upload, label="Search")
        self.assertEqual(_clear_slots(box, "as_of"), [True])
        table = ui.table(IwFunds.funds, columns=["fund"], search=True).build(
            Build(page="search_1iw", route="/s16/search", caption="Funds"))
        self.assertEqual(_clear_slots(table, "query"), [True], "a table's box too")


class TestCluster01iw_Jobs(SimpleTestCase):
    """1.2046: a watching job's bar without Stop; on_end= without workspace=."""

    # -- 1.2046 --------------------------------------------------------
    def test_1_2046_a_watching_jobs_bar_hides_stop_and_on_end_runs_without_a_workspace(self) -> None:
        """
        Scenario 1.2046: ui.job_progress(..., stop=False) and @ui.job(on_end="after") without workspace=.
        Given: a job that only watches other runs, and a job with on_end= and no workspace.
        When:  the bar is built with stop=False and without; the job runs to its end.
        Then:  stop=False draws the bar without Stop (and stop= takes only True or False); by default a job that
               yields keeps its Stop; on_end runs after the run with its outcome ("done"), as with a workspace.
        """
        quiet = _text(ui.job_progress(IwFunds.watch_runs, label="Watching the runs", stop=False).build(
            Build(page="p", route="/p")))
        loud = _text(ui.job_progress(IwFunds.watch_runs, label="Watching the runs").build(Build(page="p", route="/p")))
        self.assertNotIn('"Stop"', quiet)
        self.assertIn('"Stop"', loud)
        with self.assertRaises(TypeError):
            ui.job_progress(IwFunds.watch_runs, stop="no")
        result = testing.run(IwFunds, "watch")
        self.assertEqual(result.fields["opened"], ["ended:done"], "on_end ran after the run, with its outcome")


class TestCluster01iw_InPlace(SimpleTestCase):
    """1.2047: a refusal in place is amber, a failure red."""

    # -- 1.2047 --------------------------------------------------------
    def test_1_2047_a_refusal_in_place_is_amber_and_a_failure_red(self) -> None:
        """
        Scenario 1.2047: a section's load refused and one failing; a table's read refused and one failing.
        Given: IwFunds.refused raises ui.Refuse; IwFunds.broken raises; the same for two rows handlers.
        When:  the loads run and the tables read; the parts are built.
        Then:  the refusal is noted as one (ui_failed_refused, the table's refused_read) and its part draws it in
               the warning (amber) tone; the failure keeps the danger (red) tone with its reference -- as look.md says;
               a press's refusal stays an amber toast.
        """
        async def steps(h):
            await (await h.send(IwFunds, "refused"))
            await (await h.send(IwFunds, "broken"))
            state = await h._state(State)
            return dict(state.ui_failed), list(state.ui_failed_refused)

        failed, refused = _session(steps)
        self.assertEqual(refused, ["IwFunds.refused"])
        self.assertIn("Reference", failed["IwFunds.broken"])
        section = _text(ui.section("Figures", ui.text("Figures."), load=IwFunds.refused).build(
            Build(page="p", route="/p", mounts=True)))
        self.assertIn("ui_failed_refused", section)
        self.assertIn('"warning"', section)
        self.assertIn('"danger"', section)

        for handler, expected in ((IwFunds.refused_rows, True), (IwFunds.broken_rows, False)):
            table = ui.table(handler, columns=["name"])
            table.build(Build(page="t_1iw", route="/s18/t", caption="Rows"))
            state = rows_table._CACHE_BY_TABLE[table]

            async def read(h, state=state):
                await (await h.send(state, "open"))
                shown = await h._state(state)
                return shown.error, shown.refused_read

            error, flagged = _session(read, url="/s18/t")
            with self.subTest(handler=handler):
                self.assertTrue(error)
                self.assertEqual(flagged, expected)
        drawn = _text(ui.table(IwFunds.refused_rows, columns=["name"]).build(
            Build(page="t2_1iw", route="/s18/t2", caption="Rows")))
        self.assertIn("refused_read", drawn)
        pressed = testing.run(IwFunds, "refused")
        self.assertTrue(pressed.refused or pressed.toasts, "a load's refusal is no error")


class TestCluster01iw_ReviewMinors(FrameCase):
    """1.2048-1.2049: batch S review -- an answer per connection, always an answer."""

    # -- 1.2048 --------------------------------------------------------
    def test_1_2048_a_reload_waits_for_a_fresh_answer(self) -> None:
        """
        Scenario 1.2048: a guarded page reloaded (a new connection) while the tab holds its last "yes".
        Given: /s1/reports requires lex_app.Report:read; anna holds it.
        When:  the page opens on connection c1, then again on connection c2 (a reload: the stored state is hydrated).
        Then:  the browser takes the stored answer only when it was given on its own connection (`ui_access_for`
               against the router's session id) -- c2 never shows the page on c1's "yes"; the opener answers again
               on c2, for c2.
        """
        _reports_page()
        declare.finalize()
        decided = str(shell._granted("/s1/reports"))
        for needle in ("ui_access_for", "session_id", "ui_access"):
            with self.subTest(needle=needle):
                self.assertIn(needle, decided, "the answer counts only on its own connection")

        async def steps(h):
            seen = []
            for sid in ("c1", "c2"):
                data = {**testing._router_data("/s1/reports", token=h.token), "sid": sid}
                await (await h.send(State, "ui_open", _router_data=data, page="/s1/reports"))
                state = await h._state(State)
                seen.append((state.ui_access_for, dict(state.ui_access)))
            return seen

        seen = _session(steps, url="/s1/reports", user="anna", grants=[REPORT_READ])
        yes = {"/s1/reports": {"granted": "yes", "message": ""}}
        self.assertEqual(seen, [("c1", yes), ("c2", yes)], "answered again for the new connection")

    # -- 1.2049 --------------------------------------------------------
    def test_1_2049_a_guarded_page_always_gets_an_answer(self) -> None:
        """
        Scenario 1.2049: the two lists of a page's requirements (the browser's strings, the server's registry).
        Given: lex_page with a requirement that is no permission string; a page with a permission string.
        When:  each is declared; the second is opened by a person without the grant.
        Then:  a requirement that is no permission string is refused when the page is declared (never a page that
               waits forever on an answer); the guarded page is answered by the opener -- here "no".
        """
        with self.assertRaises(TypeError) as wrong:
            shell.lex_page("/s2/odd", title="Odd", requires=[object()])
        self.assertIn("permission strings", str(wrong.exception))
        _reports_page("/s2/reports")
        declare.finalize()

        async def steps(h):
            await (await h.send(State, "ui_open", page="/s2/reports"))
            return dict((await h._state(State)).ui_access)

        self.assertEqual(_session(steps, url="/s2/reports", user="carl"),
                         {"/s2/reports": {"granted": "no", "message": ""}})


class TestCluster01iw_GrantsOnce(SimpleTestCase):
    """1.2050: a page load reads the person's grants once."""

    # -- 1.2050 --------------------------------------------------------
    def test_1_2050_a_page_load_reads_the_grants_once(self) -> None:
        """
        Scenario 1.2050: LexAccessState.load at the start of a page.
        Given: a signed-in identity whose grants are counted as they are read.
        When:  the load runs with a state that reaches RFDS's AccessState.
        Then:  the grants are read once, RFDS's copy (ui_permissions) is filled in the same event, and nothing is
               handed on to load them a second time.
        """
        from unittest.mock import patch

        from lex.lex_app.reflex import access

        from rfds.auth import Identity

        user = Identity(sub="anna", issuer="https://kc.example.test/realms/lex", email="anna@example.test",
                        name="Anna", roles=frozenset(), groups=frozenset(), auth_time=None)
        reads: list = []

        async def grants(_state):
            reads.append(1)
            return [{"rsname": "lex_app.Fund", "scopes": ["read"]}]

        copy = SimpleNamespace()

        async def get_state(_cls):
            return copy

        async def nothing(_identity):
            return frozenset()

        try:
            with patch("rfds.auth.current_identity", return_value=user), \
                    patch("rfds.auth.access.current_identity", return_value=user), \
                    patch("rfds.auth.access.load_entitlements", nothing), \
                    patch("rfds.auth.access.permissions_of", access.lex_permission_resolver), \
                    patch("lex.lex_app.reflex.auth.current_permissions", grants):
                handed = asyncio.run(access.LexAccessState.load.fn(SimpleNamespace(get_state=get_state)))
        finally:
            access.forget_grants()
        self.assertIsNone(handed, "no second hand-off to AccessState.load")
        self.assertEqual(len(reads), 1, "the grants read once")
        self.assertEqual(copy.ui_permissions, ["lex_app.Fund:read"], "RFDS's copy filled in this event")
