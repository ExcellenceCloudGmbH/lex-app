"""lex.ui batch L, review round 1: a state's value in every field of every form, and a foreign key's label the person
may not read or see.

Intent: a field that starts from the state renders in the browser whatever form holds it -- a page's form, a wizard's
step, `ui.fields` in a section or a page's step, `ui.repeat(value=)`, `ui.field_rows`, a dialog -- and whatever its kind.
Batch L fixed the client state's start ("ReferenceError: <state> is not defined"); this pins it for every kind in every
form, and every client state lex.ui draws is now made by `pages.held.held_in_browser`, whose start carries its state
value's whole var data. A row slot's start and a dialog's reset read the state in a mount effect, which runs after the
render: the component declares the state, so they never crashed (the compile check now tells the two reads apart).
A model table's foreign key shown through
`related=` keeps the record's name when the person may not read the related record, may not see the field named, or
the function fails on it -- never a blank cell or a failed read; its sort and search stay the key's and the model's own
text columns, as the docs say. A regression is a page that crashes in the browser, a blank or failed table, or docs
that promise a search the table does not do.
Cluster 1it -- scenarios 1.1962-1.1965. Type: U (1.1962: compiled through Reflex's page pipeline, memoized components
included), E (1.1963-1.1965: lex-app's real list view).
Covers: lex/lex_app/reflex/ui/pages/held.py (held_in_browser), lex/lex_app/reflex/ui/pages/forms.py,
dialogs.py, kinds.py, lex/lex_app/reflex/shell.py (every client state through it), lex/lex_app/reflex/data.py
(related_labels: masked fields, failing functions), docs_site/content/show-your-data/tables.md.
Run: python -m lex pytest lex/test_project/tests/init/test_1it_ui_batch_l_review.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import logging
import pathlib
import re
from unittest.mock import patch

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import data
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages.held import held_in_browser
from lex.lex_app.reflex.ui.pages import steps as page_steps
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.test_project.tests._e2e_test_case import E2ETestCase
from lex.test_project.tests.init._ui_calc_aids import ViewsClient
from lex.test_project.tests.init.models import UI_VENDOR_MODELS, UiVendor, UiVendorOrder
from lex.test_project.tests.init.test_1ir_ui_batch_l import compiled, undeclared

pytestmark = pytest.mark.init

ROOT = pathlib.Path(__file__).resolve().parents[4]


class ItAll(ui.State):
    """Every kind of value a field starts from, and the rows a repeat and field_rows draw."""

    t: str = "Draft"
    n: float = 12.5
    m: float = 900.25
    p: float = 0.15
    d: datetime.date | None = datetime.date(2026, 10, 1)
    dt: datetime.datetime | None = datetime.datetime(2026, 10, 1, 9, 30)
    y: int = 2026
    b: bool = True
    c: str = "north"
    cs: list[str] = ["north"]
    rows: list[dict] = [{"t": "a", "n": 1, "m": 2.5, "p": 0.1, "d": "2026-10-01", "dt": "2026-10-01T09:30", "y": 2026,
                         "b": True, "c": "north", "cs": ["south"]}]
    steps: list[dict] = [{"key": "due", "label": "Due", "kind": "date", "value": "2026-10-01"},
                         {"key": "share", "label": "Share", "kind": "number", "value": 0.2},
                         {"key": "final", "label": "Final", "kind": "bool", "value": True},
                         {"key": "basis", "label": "Basis", "kind": "choice", "value": "cost",
                          "options": ["cost", "fair"]},
                         {"key": "note", "label": "Note", "kind": "text", "value": "x"}]

    @ui.action
    def f_form(self, values):
        return None

    @ui.action
    def f_wizard(self, values):
        return None

    @ui.action
    def f_fields(self, values):
        return None

    @ui.action
    def f_repeat(self, values):
        return None

    @ui.action
    def f_rows(self, values):
        return None

    @ui.action
    def f_step(self, values):
        return None

    @ui.action
    def f_dialog(self, values):
        return None

    @ui.action
    def go_on(self):
        return None


def every_kind(state=ItAll, *, values: bool = True):
    """A field of every kind, each starting from the state."""
    v = (lambda name: getattr(state, name)) if values else (lambda name: None)
    return [ui.field("t", value=v("t")), ui.field("n", kind="number", value=v("n")),
            ui.field("m", kind="money", value=v("m")), ui.field("p", kind="percent", value=v("p")),
            ui.field("d", kind="date", value=v("d")), ui.field("dt", kind="datetime", value=v("dt")),
            ui.field("y", kind="year", value=v("y")), ui.field("b", kind="bool", value=v("b")),
            ui.field("c", options=["north", "south"], value=v("c")),
            ui.field("cs", kind="choices", options=["north", "south"], value=v("cs"))]


DIALOG = ui.dialog("Edit everything", fields=every_kind(), submit=ItAll.f_dialog)


class TestCluster01it_EveryFieldEveryForm(SimpleTestCase):
    """1.1962: a state's value in every field kind, in every form lex.ui draws."""

    def test_1_1962_every_field_kind_in_every_form_declares_the_states_it_reads(self) -> None:
        """
        Scenario 1.1962: value=State.x in every kind (text, number, money, percent, date, datetime, year, bool, choice,
        choices) in every container.
        Given: a ui.form page; a wizard (ui.form(steps=)); a record whose sections hold ui.fields, a ui.repeat(value=),
               a ui.field_rows over the state's rows, a ui.steps step holding ui.fields, and a button opening a
               ui.dialog with every kind.
        When:  each page is compiled as `reflex run` compiles it (Reflex's page plugins, its memoized components each
               a module of its own).
        Then:  no component of any page reads a state it does not declare, nor reads it while rendering before the
               declaration ("ReferenceError: <state> is not defined"); a read in a mount effect (a row slot's start, a
               dialog's reset) runs after the render, so a declaration anywhere in the component holds for it. A
               component whose only read of the state is a client state set to a state value as it mounts declares
               the state too.
        """
        page_steps._STEPS.pop("/t1it/record", None)
        pages = {
            "/t1it/form": ui.form(title="Everything", fields=every_kind(), submit=ItAll.f_form),
            "/t1it/wizard": ui.form(title="Everything, in steps", steps=[
                ui.step("First", fields=every_kind()[:5]), ui.step("Then", fields=every_kind()[5:])],
                submit=ItAll.f_wizard),
            "/t1it/record": ui.record(title="Everything", sections=[
                ui.section("Fields", ui.fields(every_kind(), submit=ItAll.f_fields)),
                ui.section("Repeat", ui.fields([ui.repeat("rows", every_kind(values=False), value=ItAll.rows, max=3)],
                                               submit=ItAll.f_repeat)),
                ui.section("Rows", ui.fields([ui.field_rows("steps", ItAll.steps, max=6)], submit=ItAll.f_rows)),
                ui.section("Steps", ui.steps([
                    ui.step("One", body=[ui.fields(every_kind(), submit=ItAll.f_step)]),
                    ui.step("Two", body=[ui.text("Two.")])], bar=ui.next_bar("Go on.", ui.button("Go", ItAll.go_on)))),
                ui.section("Dialog", ui.button("Edit everything", opens=DIALOG))]),
        }
        found: dict = {}
        for route, page in pages.items():
            files = compiled(route, page.build(Build(page=route.strip("/").replace("/", "_"), route=route)))
            self.assertGreater(len(files), 1, f"{route}: the page and its memoized components")
            found[route] = undeclared(files)
        self.assertEqual(found, {route: [] for route in pages},
                         "every component declares the states it reads, before reading them")
        # The setter itself: a component whose only read of the state is a client state set to a state value as it
        # mounts (a row slot's start, a dialog's reset) declares the state.
        held = held_in_browser("lexProbe", "")
        alone = rx.el.div(rx.el.span(held.value), on_mount=held.set_value(ItAll.d.to(str)))
        self.assertEqual(undeclared(compiled("/t1it/setter", alone)), [], "the bound setter declares its state")


class TestCluster01it_RelatedLabelFallsBack(E2ETestCase):
    """1.1963-1.1965: a foreign key's label the person may not read or see, a function that fails, sort and search."""

    e2e_models = UI_VENDOR_MODELS

    def setUp(self):
        super().setUp()
        self.open = UiVendor.objects.create(name="Open Vendor Ltd", code="OPN")
        self.hidden = UiVendor.objects.create(name="Hidden Vendor Ltd", code="HIDDEN")
        self.masked = UiVendor.objects.create(name="Masked Vendor Ltd", code="MASKED")
        for number, vendor in enumerate((self.open, self.hidden, self.masked), start=1):
            UiVendorOrder.objects.create(vendor=vendor, number=number, note=f"order {number}")

    def _read(self, state, *, query="", sort=()):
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
                return await state._fetch_page(Reading(), offset=0, limit=25, sort=list(sort), filters={},
                                               query=query)

        return asyncio.run(page())

    def _table(self, column, route, **options):
        table = ui.table(UiVendorOrder, columns=["number", column, "note"], visible=True, **options)
        table.build(Build(page=route.strip("/").replace("/", "_"), route=route, caption="Orders"))
        return rows_table._CACHE_BY_TABLE[table]

    def _shown(self, rows):
        return {row["number"]: row["vendor__short_description"] for row in rows}

    # -- 1.1963 --------------------------------------------------------
    def test_1_1963_a_field_the_person_may_not_see_or_a_failing_function_keeps_the_name(self) -> None:
        """
        Scenario 1.1963: related="code" where the person may not see the code; a related= function that raises.
        Given: three vendors -- one readable, one the person may not read, one read without its code -- and an order
               with each.
        When:  a table shows the vendor by its code; another by a function that raises on the readable vendor and
               reads the code otherwise.
        Then:  the readable vendor shows its code; the one read without its code shows its name, never a blank; with
               the function, the vendor it raises on shows its name (logged), as does the one without a code, and
               the read of the table never fails.
        """
        by_code = self._table(ui.column("vendor", related="code"), "/t1it/by-code")
        rows, count = self._read(by_code)
        self.assertEqual(count, 3)
        shown = self._shown(rows)
        self.assertEqual(shown[1], "OPN")
        self.assertEqual(shown[3], "Masked Vendor Ltd", "a field the person may not see: the name, not a blank")

        def code_or_fail(vendor):
            if vendor.get("code") == "OPN":
                raise ValueError("no label for this one")
            return vendor["code"]

        failing = self._table(ui.column("vendor", related=code_or_fail), "/t1it/failing")
        with self.assertLogs("lex.lex_app.reflex.data", level=logging.WARNING) as logged:
            rows, count = self._read(failing)
        self.assertEqual(count, 3, "the read goes on")
        shown = self._shown(rows)
        self.assertEqual((shown[1], shown[3]), ("Open Vendor Ltd", "Masked Vendor Ltd"))
        self.assertIn("ValueError", "\n".join(logged.output))
        self.assertNotIn("no label for this one", "\n".join(logged.output), "the exception's text is not logged")

    # -- 1.1964 --------------------------------------------------------
    def test_1_1964_an_unreadable_related_record_keeps_its_name(self) -> None:
        """
        Scenario 1.1964: related="code" where the person may not read the related record.
        Given: the order with the vendor the person may not read (its code "HIDDEN").
        When:  the table showing the vendor by its code reads its page as that person.
        Then:  that order's vendor shows the name lex-app's list already sent beside the key (never the code the
               person may not read); the readable vendor's order shows its code.
        """
        rows, _ = self._read(self._table(ui.column("vendor", related="code"), "/t1it/hidden"))
        shown = self._shown(rows)
        self.assertEqual(shown[2], "Hidden Vendor Ltd")
        self.assertNotIn("HIDDEN", shown.values())
        self.assertEqual(shown[1], "OPN")

    # -- 1.1965 --------------------------------------------------------
    def test_1_1965_sort_and_search_stay_the_keys_and_the_models_own_text_and_the_docs_say_so(self) -> None:
        """
        Scenario 1.1965: a table with related= and search=True.
        Given: the orders table showing the vendor by its code, with a search box.
        When:  it searches for a code shown in the column, for an order's own note, and sorts by the vendor column.
        Then:  the search runs on the model's own text column (`note`): the code finds nothing, the note finds its
               order; the sort sends the key (`ordering=-vendor`); tables.md says sort and search do not follow the
               words `related=` shows.
        """
        state = self._table(ui.column("vendor", related="code"), "/t1it/search", search=True)
        self.assertEqual(state.search_field, "note")
        self.assertEqual(self._read(state, query="OPN")[1], 0, "the code shown is not searched")
        self.assertEqual(self._read(state, query="order 2")[1], 1, "the model's own text is")
        newest, _ = self._read(state, sort=[{"col_id": "vendor__short_description", "sort": "desc"}])
        self.assertEqual([row["vendor"] for row in newest], [self.masked.pk, self.hidden.pk, self.open.pk],
                         "sorted by the key")
        docs = re.sub(r"\s+", " ", (ROOT / "docs_site" / "content" / "show-your-data" / "tables.md").read_text())
        self.assertIn("The column still sorts by the key, and `search=True` still searches the model's own text "
                      "columns: neither follows the words `related=` shows", docs)
