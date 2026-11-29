"""allow_new=True: a choice that keeps what the user typed when it is not an option.

Intent: a company is picked from those known, or typed in when it is new. Written by hand that is a combobox with a
custom item, a flag set when the typed text is used, and a handler that guesses whether a value was chosen or typed.
Declared on the field, the handler receives {"value": ..., "new": bool}: an option as itself (of its own type), a
typed text trimmed; a searched choice says "new" from the browser's own mark, so a typed text that reads like an
offered id is still the user's own. A regression treats a typed name as an option, an option as new, or refuses a
new value.
Cluster 1gf -- scenarios 1.1267-1.1268. Type: U.
Covers: lex/lex_app/reflex/ui/pages/forms.py (allow_new: combobox allow_custom, _searched's mark),
lex/lex_app/reflex/ui/forms.py (clean of a choice with new=, check of a searched one's __new mark).
Run: python -m lex pytest lex/test_project/tests/init/test_1gf_ui_allow_new.py -v
"""

from __future__ import annotations

import asyncio

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init


class SupplierState(ui.State):
    """A supplier picked from those known, or typed in."""

    got: dict = {}

    @ui.rows
    def companies(self, search):
        return [{"id": 7, "label": "Acme"}, {"id": 8, "label": "Beta"}]

    @ui.action
    def add_supplier(self, values):
        self.got = dict(values)

    @ui.action
    def add_known(self, values):
        self.got = dict(values)


def supplier_page():
    return ui.form(title="Supplier", submit=SupplierState.add_supplier, fields=[
        ui.field("kind", options=["goods", "services"], allow_new=True, required=True)])


def known_page():
    return ui.form(title="Known", submit=SupplierState.add_known, fields=[
        ui.field("company", options=SupplierState.companies, allow_new=True, required=True)])


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


class TestCluster01gf_AllowNew(SimpleTestCase):
    """Cluster 1gf: choose or add new."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.fixed = _text(supplier_page().build(Build(page="supplier", route="/supplier")))
        cls.known = _text(known_page().build(Build(page="known", route="/known")))

    def test_01_1267_an_option_or_what_was_typed_with_its_mark(self):
        """
        Scenario 1.1267: the handler gets {"value", "new"}; fixed options and a searched choice alike
        When: the fixed choice sends "goods", then "  Rental   cars "; the searched one, after the server offered
              7 and 8, sends 7, then "Gamma" marked new, then "8" marked new (typed, though it reads like an id)
        Then: {"value": "goods", "new": False}; {"value": "Rental cars", "new": True}; {"value": 7, "new": False}
              (the row's own id, an int); {"value": "Gamma", "new": True}; {"value": "8", "new": True}; both fields
              are RFDS's combobox offering the typed text ("Use ...") -- for the fixed options too, though they are
              fewer than 12 -- and the searched one sends the mark as company__new
        """
        self.assertEqual(testing.run(SupplierState, "add_supplier", values={"kind": "goods"}).fields["got"]["kind"],
                         {"value": "goods", "new": False})
        self.assertEqual(testing.run(SupplierState, "add_supplier", values={"kind": "  Rental   cars "})
                         .fields["got"]["kind"], {"value": "Rental cars", "new": True})

        async def steps():
            async with testing.Harness() as h:
                await h.search(SupplierState.add_known, "company", "")
                got = []
                for values in ({"company": "7"}, {"company": "Gamma", "company__new": "true"},
                               {"company": "8", "company__new": "true"}):
                    await (await h.send(SupplierState, "add_known", values=values))
                    got.append(dict((await h.fields(SupplierState))["got"])["company"])
                return got

        self.assertEqual(asyncio.run(steps()), [{"value": 7, "new": False}, {"value": "Gamma", "new": True},
                                                {"value": "8", "new": True}])
        for text in (self.fixed, self.known):
            self.assertIn('"data-rfds-component":"combobox"', text)
            self.assertIn('rfdsI18n.t("form.combobox.use"', text, "the typed text is offered")
        self.assertIn('name:"company__new"', self.known)

    def test_02_1268_allow_new_where_it_cannot_work_is_refused(self):
        """
        Scenario 1.1268: allow_new= on a text field, on several choices, not True or False
        Then: refused, saying it goes with a choice with options
        """
        for one in (ui.field("name", allow_new=True), ui.field("kinds", kind="choices", options=["a"], allow_new=True)):
            with self.subTest(field=one.key), self.assertRaises(PageError) as caught:
                ui.form(title="Wrong", submit=SupplierState.add_supplier, fields=[one]).build(Build(page="w"))
            self.assertIn("allow_new=True", str(caught.exception))
        with self.assertRaises(TypeError):
            ui.field("kind", options=["a"], allow_new="yes")
