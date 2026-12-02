"""lex.ui batch L: what an app written with lex.ui alone ran into -- a state's value in a date or percent field, another
state read while a choice searches, money in a review, a search narrowed by the form in a test, a foreign key's label.

Intent: an app built with lex.ui only (no raw Reflex, no styling) must work as written. A field whose value comes from the
state renders in the browser in every kind and every place (a page's form, ``ui.fields``, ``ui.repeat(value=)``); a
searched choice's rows handler reads another state as any rows handler does; a review shows money as money; a test
drives a choice narrowed by the form's earlier values as the browser does; a model table's foreign key shows the label
the page chooses. A regression is a page that crashes in the browser ("ReferenceError: ... is not defined": the
compiled page reads a state it never declared), a search that fails with ImmutableStateError, a raw float in a review,
a test that cannot send the form's values, or a foreign key that only ever shows ``str(record)``.
Cluster 1ir -- scenarios 1.1950-1.1954. Type: U (1.1950: a compile through Reflex's own page pipeline, its memoized
components included), I (1.1951-1.1953: ui.testing's Harness), E (1.1954: lex-app's real list view).
Covers: lex/lex_app/reflex/ui/pages/held.py (held_in_browser: every client state lex.ui draws), pages/forms.py,
lex/lex_app/reflex/ui/context.py (Invocation.state_of / _snapshot_of in a background search),
lex/lex_app/reflex/ui/pages/jobparts.py (_shaped, _drawn_value), lex/lex_app/reflex/ui/testing.py (Harness.search
values=, fill, _held_fields), lex/lex_app/reflex/ui/pages/tables.py (ui.column related=, _related_labels),
lex/lex_app/reflex/data.py (LexTableState.related_labels, related_labels, table_state related=).
Run: python -m lex pytest lex/test_project/tests/init/test_1ir_ui_batch_l.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import re
import types
from decimal import Decimal
from unittest.mock import patch

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import data
from lex.lex_app.reflex.ui import private, review, testing, workspace
from lex.lex_app.reflex.ui.pages import jobparts, rows_table
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.test_project.tests._e2e_test_case import E2ETestCase
from lex.test_project.tests.init._ui_calc_aids import ViewsClient
from lex.test_project.tests.init.models import UI_FK_MODELS, UiCustomer, UiCustomerReport

pytestmark = pytest.mark.init

SAVED: list = []
SEEN: list = []


def compiled(route: str, component: rx.Component) -> list[tuple[str, str]]:
    """``component`` compiled as ``reflex run`` compiles a page: Reflex's page plugins, the auto-memoized components
    each in its own module. Returns ``(path, code)`` of the page and of every memoized component."""
    from reflex.compiler.compiler import compile_memo_components
    from reflex.compiler.plugins.builtin import default_page_plugins
    from reflex_base.plugins.compiler import CompileContext, CompilerHooks

    run = CompileContext(pages=[types.SimpleNamespace(route=route, component=lambda: component)],
                         hooks=CompilerHooks(plugins=default_page_plugins()))
    with run:
        pages = run.compile()
    files = [(one.output_path, one.output_code) for one in pages.values()]
    return files + list(compile_memo_components(run.auto_memo_components.values())[0])


_STATE = re.compile(r"\breflex___state____state\w*")
_STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"')
_COMPONENT = re.compile(r"\n(?=(?:export )?(?:const \w+ = memo\(|function \w+\())")


#: A component's mount effect, as Reflex writes it: its body runs after the component rendered, once every hook of
#: the component's body -- a state's ``useContext`` among them -- has run.
_EFFECT = re.compile(r"useEffect\(\(\) => \{.*?\n\s*\}, \[[^\]]*\]\);", re.DOTALL)


def undeclared(files: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Each React component of ``files`` that reads a state it does not declare (``const <state> =
    useContext(StateContexts.<state>)``): ``(the file, the state)``. In the browser such a read is "ReferenceError:
    <state> is not defined". A read while the component renders must come after the declaration (before it, the
    state is read before it was initialised); a read in a mount effect runs after the render, so the declaration
    anywhere in the component holds for it."""
    found = []
    for path, code in files:
        for body in _COMPONENT.split(code):
            plain = _STRING.sub('""', body)            # an event's name ("reflex___state____state.x.save") is text
            declared = {m.group(1): m.start() for m in
                        re.finditer(r"const (reflex___state____state\w*) = useContext", plain)}
            later = [(m.start(), m.end()) for m in _EFFECT.finditer(plain)]
            for used in _STATE.finditer(plain):
                name = used.group(0)
                if plain[max(0, used.start() - len("StateContexts.")):used.start()] == "StateContexts.":
                    continue
                after_render = any(start <= used.start() < end for start, end in later)
                if name not in declared or (not after_render and used.start() < declared[name]):
                    found.append((path, name))
                    break
    return found


def _session(steps, url="/"):
    async def scenario():
        async with testing.Harness(user="anna", token="tab-ir") as h:
            await h.open_tab(url)
            return await steps(h)

    return asyncio.run(scenario())


# -- L1: a state's value in a date, a percent or a number field ---------------------------------------------------

class IrPlan(ui.State):
    """A delivery plan as it stands: its start day, its discount as a share, its factor; and its instalments."""

    start_on: datetime.date | None = datetime.date(2026, 9, 30)
    discount: float = 0.035
    factor: float = 1.8
    instalments: list[dict] = [{"due_on": "2027-06-30", "share": 0.4}]

    @ui.action
    def set_up(self, values):
        SAVED.append(("set_up", values))

    @ui.action
    def release(self, values):
        SAVED.append(("release", values))


PLAN = "/t1ir/plan"


def plan_page():
    return ui.record(title="A delivery plan", sections=[
        ui.section("Set up", ui.fields([
            ui.field("start_on", kind="date", value=IrPlan.start_on, required=True),
            ui.field("discount", kind="percent", value=IrPlan.discount),
            ui.field("factor", kind="number", value=IrPlan.factor)], submit=IrPlan.set_up)),
        ui.section("Instalments", ui.fields([
            ui.repeat("instalments", [ui.field("due_on", kind="date"), ui.field("share", kind="percent")],
                      value=IrPlan.instalments, max=3)], submit=IrPlan.release))])


# -- L2, L4: a searched choice that reads another state, narrowed by the form ----------------------------------------

class IrDesk(ui.State):
    """What the person keeps across the tool: their favourites."""

    favourites: list[str] = ["Birch"]


COMPANIES = [{"id": 1, "label": "Alder", "region": "north"}, {"id": 2, "label": "Birch", "region": "north"},
             {"id": 3, "label": "Cedar", "region": "south"}]


class IrTool(ui.State):
    """A sale: a region, then a company of that region, the person's favourites first."""

    @ui.rows
    def companies(self, search, values):
        listed = self.state(IrDesk).favourites          # another state, read while the choice searches
        SEEN.append(dict(values))
        region = values.get("region") or ""
        rows = [one for one in COMPANIES if not region or one["region"] == region]
        rows.sort(key=lambda one: (one["label"] not in listed, one["label"]))
        return [{"id": one["id"], "label": one["label"]} for one in rows if search.lower() in one["label"].lower()]

    @ui.action
    def sell(self, values):
        SAVED.append(("sell", values))


SALE = "/t1ir/sale"


def sale_form():
    return ui.form(title="A sale", submit=IrTool.sell, missing=True, fields=[
        ui.field("note"),
        ui.field("region", options=["north", "south"], required=True),
        ui.field("company", options=IrTool.companies, required=True),
        ui.field("closing", kind="bool")])


# -- L3: money in a review ---------------------------------------------------------------------------------------

class IrReview(ui.State):
    """A contract reviewed before it runs: its value, its fee, the units, the day."""

    def _summary(self, deal: str):
        return ui.summary(
            ui.fact("Deal", deal), ui.fact("Contract value", 1234567.891234, kind="money", currency="EUR"),
            ui.fact("Paid now", Decimal("1250.5"), kind="money"), ui.fact("Fee", 0.0175, kind="percent"),
            ui.fact("Units", 1200, kind="number"), ui.fact("Multiple", 2.4999, kind="number"),
            ui.fact("Starts on", datetime.date(2026, 9, 30), kind="date"), ui.fact("Closing", True, kind="bool"),
            ui.fact("Price note", "to be agreed", kind="money"), ui.stat("Deposit", 4321.25, kind="money"))

    @ui.job(confirm=ui.review("Sell", summary="_summary"))
    def sell(self, deal: str):
        return None


class TestCluster01ir_BatchL(SimpleTestCase):
    """1.1950-1.1953: a state's value in date and percent fields, another state in a search, money in a review, a
    search's values in a test."""

    def setUp(self):
        SAVED.clear()
        SEEN.clear()
        workspace.clear()
        private.clear()
        review.clear()

    # -- 1.1950 --------------------------------------------------------
    def test_1_1950_a_state_value_in_date_percent_and_number_fields_renders_and_round_trips(self) -> None:
        """
        Scenario 1.1950: ui.fields([...]) and ui.repeat(value=State.x) whose date, percent and number fields start
        from the state.
        Given: a record whose "Set up" section is ui.fields with a date, a percent and a number field, each value=
               a state field, and whose "Instalments" section is a ui.repeat(value=State.instalments) of a date and a
               percent field.
        When:  the page is compiled as `reflex run` compiles it (Reflex's page plugins, its memoized components each
               a module of its own); then the two forms are sent as the browser sends them.
        Then:  no component of the page reads a state it has not declared first (the browser's "ReferenceError:
               <state> is not defined"); the day, the share and the number reach the handlers as a date and
               numbers, the repeat's rows by row.
        """
        files = compiled(PLAN, plan_page().build(Build(page="t1ir_plan", route=PLAN)))
        self.assertGreater(len(files), 1, "the page and its memoized components")
        self.assertIn("start_on_rx_state_", "".join(code for _, code in files), "the fields read the state")
        self.assertEqual(undeclared(files), [], "every component declares the states it reads, before reading them")

        async def steps(h):
            await (await h.send(IrPlan, "set_up", values={"start_on": "2026-09-30", "discount": "0.035",
                                                          "factor": "1.8"})).wait_all()
            await (await h.send(IrPlan, "release", values={"instalments.0.due_on": "2027-06-30",
                                                           "instalments.0.share": "0.4"})).wait_all()
            return list(SAVED)

        saved = _session(steps, PLAN)
        set_up = dict(saved[0][1])
        self.assertEqual((set_up["start_on"], float(set_up["discount"]), float(set_up["factor"])),
                         (datetime.date(2026, 9, 30), 0.035, 1.8))
        released = saved[1][1]["instalments"]
        self.assertEqual([(one["due_on"], float(one["share"])) for one in released],
                         [(datetime.date(2027, 6, 30), 0.4)])

    # -- 1.1951 --------------------------------------------------------
    def test_1_1951_a_searched_choices_rows_handler_reads_another_state(self) -> None:
        """
        Scenario 1.1951: self.state(Other) in the @ui.rows handler of a searched choice.
        Given: a sale form whose company is searched by IrTool.companies, which reads IrDesk's favourites (another
               state of the person) to put the favourite company first.
        When:  the person types into the company box (the search runs in the background, off the tab's lock).
        Then:  the matches come, the favourite one first, and the field shows no failure (it raised
               ImmutableStateError); the other state is read, never written.
        """
        sale_form().build(Build(page="t1ir_sale", route=SALE))

        async def steps(h):
            await h.set_fields(IrDesk, favourites=["Cedar"])
            offered = await h.search(IrTool.sell, "company", "")
            invalid = dict((await h.fields(IrTool))["ui_invalid"])
            return offered, invalid, list((await h._state(IrDesk)).favourites)

        offered, invalid, kept = _session(steps, SALE)
        self.assertEqual([one["label"] for one in offered], ["Cedar", "Alder", "Birch"], "the favourites first")
        self.assertEqual({key: why for key, why in invalid.items() if why}, {}, "no failure at the field")
        self.assertEqual(kept, ["Cedar"])

    # -- 1.1952 --------------------------------------------------------
    def test_1_1952_a_reviews_money_and_numbers_are_formatted_as_everywhere_else(self) -> None:
        """
        Scenario 1.1952: ui.fact(kind="money") and the other kinds in a review's summary.
        Given: a reviewed job whose summary returns a contract value of 1234567.891234 in EUR, money in the home currency,
               a share, a whole number, a fraction, a day, a yes, text in a money fact, and a money figure (ui.stat).
        When:  the review opens, and its dialog is built.
        Then:  each fact carries its value with the kind the browser formats it as (money with its currency, "" for
               the home currency; a whole number apart from one with decimals; percent; date; bool); text stays
               text; the dialog draws the value through lex.ui's formatters (RFDS's money, number, percent and date),
               never the raw value.
        """
        async def steps(h):
            await (await h.send(jobparts.ReviewView, "open", dialog="ir-review", job=f"{__name__}.IrReview.sell",
                                args=["Alder"])).wait_all()
            view = await h._state(jobparts.ReviewView)
            return [dict(one) for one in view.facts], [dict(one) for one in view.items]

        facts, items = _session(steps)
        shown = {one["label"]: (one["value"], one["shape"], one["currency"]) for one in facts}
        self.assertEqual(shown, {
            "Deal": ("Alder", "text", ""),
            "Contract value": ("1234567.891234", "money", "EUR"),
            "Paid now": ("1250.5", "money", ""),
            "Fee": ("0.0175", "percent", ""),
            "Units": ("1200", "whole", ""),
            "Multiple": ("2.4999", "number", ""),
            "Starts on": ("2026-09-30", "date", ""),
            "Closing": ("true", "bool", ""),
            "Price note": ("to be agreed", "text", ""),
        })
        self.assertEqual(items, [{"kind": "stat", "label": "Deposit", "value": "4321.25", "shape": "money",
                                  "currency": ""}])
        page = ui.record(title="Sale", sections=[ui.section("Sell", ui.button("Sell", IrReview.sell, "Alder"))])
        dialog = str(page.build(Build(page="t1ir_review", route="/t1ir/review")))
        for formatter in ("rfds-money", "rfds-number", "rfds-percent"):
            self.assertIn(formatter, dialog, f"the review's values are drawn by {formatter}")

    # -- 1.1953 --------------------------------------------------------
    def test_1_1953_harness_search_sends_the_forms_values_as_the_browser_does(self) -> None:
        """
        Scenario 1.1953: Harness.search(..., values=) and a search after Harness.fill.
        Given: the sale form: a note (text), a region (a choice), the company searched by a rows handler that takes
               `values` and narrows to the region, then a box after it.
        When:  a test searches the company with values={"region": "south"}; then fills the form (region north) and
               searches without values=; then names the note, then a box after the company, in values=; and
               searches a choice whose rows handler takes no values with values=.
        Then:  the first search offers the south's company only and the handler got {"region": "south"} (the empty
               company sent beside it fails the form's check: left out); the second the north's, from what fill gave
               the form (its note left out: the browser keeps a text box until the form is sent); naming the note or the box is a ValueError (no browser sends them
               with the search), as is values= for a handler that takes none.
        """
        sale_form().build(Build(page="t1ir_sale", route=SALE))

        async def steps(h):
            south = await h.search(IrTool.sell, "company", "", values={"region": "south"})
            first = list(SEEN)
            await h.fill(IrTool.sell, {"note": "Q1", "region": "north", "company": "", "closing": False}, start=True)
            north = await h.search(IrTool.sell, "company", "")
            errors = []
            for wrong in ({"note": "Q1"}, {"closing": True}):
                try:
                    await h.search(IrTool.sell, "company", "", values=wrong)
                except ValueError as exc:
                    errors.append(str(exc))
            return south, first, north, list(SEEN), errors

        south, first, north, seen, errors = _session(steps, SALE)
        self.assertEqual([one["label"] for one in south], ["Cedar"])
        self.assertEqual(first, [{"region": "south"}], "the choices up to the field, as the form checks them")
        self.assertEqual([one["label"] for one in north], ["Birch", "Alder"], "the north's, the favourite first")
        self.assertEqual(seen[-1], {"region": "north"}, "what fill gave the form; no text box, no later box")
        self.assertEqual(len(errors), 2)
        self.assertIn("'note'", errors[0])
        self.assertIn("'closing'", errors[1])

        class Plain(ui.State):
            @ui.rows
            def names(self, search):
                return [{"id": 1, "label": "One"}]

            @ui.action
            def pick(self, values):
                return None

        ui.form(title="P", submit=Plain.pick, fields=[ui.field("name", options=Plain.names)]).build(
            Build(page="t1ir_plain", route="/t1ir/plain"))
        with self.assertRaisesRegex(ValueError, "takes no `values`"):
            testing.search(Plain.pick, "name", "", values={"name": "1"})


class TestCluster01ir_RelatedLabel(E2ETestCase):
    """1.1954: a model table's foreign key shows the label the page chooses."""

    e2e_models = UI_FK_MODELS

    def _read(self, state, sort=()):
        api = data.LexApi("test-token", base_url="http://testserver", client=ViewsClient(self.client))

        class Reading:
            scope: dict = {}

        Reading.resource, Reading.search_field = state.resource, state.search_field
        Reading.default_ordering = state.default_ordering
        Reading.related_labels = state.related_labels

        async def page():
            async def as_user(_state):
                return api

            with patch.object(data, "lex_api", as_user):
                return await state._fetch_page(Reading(), offset=0, limit=25, sort=list(sort), filters={}, query="")

        return asyncio.run(page())

    # -- 1.1954 --------------------------------------------------------
    def test_1_1954_a_foreign_key_column_shows_a_field_or_a_function_of_the_related_record(self) -> None:
        """
        Scenario 1.1954: ui.column("customer", related="code") and related=<function of the record>.
        Given: two customers (name and code) and a report on each, read through lex-app's list view as the user.
        When:  a model table shows the customer by its code, another by a function of the record, a third as
               before; each is read, one sorted by the customer.
        Then:  the code, the function's words, and str(record) (no related=) show in the customer column; the rows
               still carry the key; sorting still sends the key; related= on a field that is no foreign key, a
               field the related model lacks, a @ui.rows table's column, or with kind= is refused.
        """
        acme = UiCustomer.objects.create(name="Acme Ltd", code="ACM")
        beta = UiCustomer.objects.create(name="Beta plc", code="BET")
        UiCustomerReport.objects.create(customer=acme, year=2025)
        UiCustomerReport.objects.create(customer=beta, year=2026)

        def built(column, route):
            table = ui.table(UiCustomerReport, columns=["year", column], visible=True)
            table.build(Build(page=route.strip("/").replace("/", "_"), route=route, caption="Reports"))
            return rows_table._CACHE_BY_TABLE[table]

        by_code = built(ui.column("customer", label="Customer", related="code"), "/t1ir/by-code")
        by_words = built(ui.column("customer", related=lambda one: f"{one['code']}: {one['name']}"), "/t1ir/words")
        plain = built("customer", "/t1ir/plain-fk")
        self.assertEqual([c["field"] for c in by_code.table_columns], ["year", "customer__short_description"])
        rows, count = self._read(by_code)
        self.assertEqual(count, 2)
        self.assertEqual(sorted((row["customer__short_description"], row["customer"]) for row in rows),
                         [("ACM", acme.pk), ("BET", beta.pk)], "the code, and the key beside it")
        newest, _ = self._read(by_code, [{"col_id": "customer__short_description", "sort": "desc"}])
        self.assertEqual([row["customer"] for row in newest], [beta.pk, acme.pk], "still sorted by the key")
        words, _ = self._read(by_words)
        self.assertEqual(sorted(row["customer__short_description"] for row in words),
                         ["ACM: Acme Ltd", "BET: Beta plc"])
        names, _ = self._read(plain)
        self.assertEqual(sorted(row["customer__short_description"] for row in names), ["Acme Ltd", "Beta plc"])

        wrong = {"not a foreign key": ui.table(UiCustomerReport, columns=[ui.column("year", related="code")]),
                 "no such field": ui.table(UiCustomerReport, columns=[ui.column("customer", related="vat")])}
        for why, table in wrong.items():
            with self.subTest(why=why), self.assertRaises(PageError):
                table.build(Build(page="t1ir_wrong", route="/t1ir/wrong"))

        class Listed(ui.State):
            @ui.rows
            def reports(self):
                return [{"id": 1, "customer": "Acme Ltd"}]

        with self.assertRaisesRegex(PageError, "related="):
            ui.table(Listed.reports, columns=[ui.column("customer", related="code")]).build(
                Build(page="t1ir_rows", route="/t1ir/rows"))
        with self.assertRaisesRegex(ValueError, "related= alone"):
            ui.column("customer", related="code", kind="text")
        with self.assertRaisesRegex(TypeError, "related="):
            ui.column("customer", related=3)
