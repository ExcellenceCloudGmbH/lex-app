"""visible_when= and a choice narrowed by the form's values: fields that depend on another field.

Intent: "Other reason" shows only when the reason is "other"; the city offered depends on the region chosen. Written
by hand that is an rx.cond per field over a state value set on every change, and a search handler reading another
field. Declared on the field, the browser shows and hides it from the value it already holds, the server drops what
a hidden field sent (and does not ask it as required), and a searched choice's rows handler receives the form's
current values. A regression asks a hidden field as required, lets a hidden field's value through, or offers cities
of another region.
Cluster 1ge -- scenarios 1.1263-1.1265. Type: U.
Covers: lex/lex_app/reflex/ui/pages/forms.py (visible_when, _when, _check_when, _controls, _searched with values),
lex/lex_app/reflex/ui/forms.py (check: _shows; ask, _given, search with values), lex/lex_app/reflex/ui/rows.py
(rows taking values, takes_values, read(values=)).
Run: python -m lex pytest lex/test_project/tests/init/test_1ge_ui_field_depends.py -v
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

CITIES = {"north": ["Aberdeen", "Bergen"], "south": ["Cadiz", "Dakar"]}
SEEN: list = []


class ClaimState(ui.State):
    """A claim with a reason, and a delivery whose city depends on the region."""

    got: dict = {}

    @ui.action
    def file_claim(self, values):
        self.got = dict(values)

    @ui.rows
    def cities(self, search, values):
        SEEN.append(dict(values))
        region = values.get("region")
        return [{"id": name, "label": name} for name in CITIES.get(region, []) if search.lower() in name.lower()]

    @ui.action
    def deliver(self, values):
        self.got = dict(values)


def claim_page():
    return ui.form(title="File a claim", submit=ClaimState.file_claim, fields=[
        ui.field("reason", options=["damaged", "late", "other"], required=True),
        ui.field("other_reason", required=True, visible_when=("reason", "other")),
        ui.field("insured", kind="bool"),
        ui.field("policy", required=True, visible_when=("insured", True)),
        ui.field("note", visible_when=("reason", ["late", "other"]))])


def delivery_page():
    return ui.form(title="Delivery", submit=ClaimState.deliver, fields=[
        ui.field("region", options=["north", "south"], required=True),
        ui.field("city", options=ClaimState.cities, required=True)])


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


class TestCluster01ge_Depends(SimpleTestCase):
    """Cluster 1ge: fields that depend on another."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.claim = _text(claim_page().build(Build(page="claim", route="/claim")))
        cls.delivery = _text(delivery_page().build(Build(page="delivery", route="/delivery")))

    def setUp(self):
        SEEN.clear()

    def test_01_1263_a_dependent_field_is_shown_by_the_value_the_browser_holds(self):
        """
        Scenario 1.1263: visible_when= wraps the field in a fieldset shown and enabled only for the values named
        When: the claim page is built
        Then: "other_reason" is shown for ["other"], "policy" for ["true"] (a box), "note" for ["late", "other"],
              each read from the other field's held value; hidden, the fieldset is disabled, so nothing is sent;
              a field without visible_when= is drawn as before
        """
        for needle, why in (('["other"]', "shown for other"), ('["true"]', "shown while the box is ticked"),
                            ('["late", "other"]', "shown for either value"),
                            ("allowed.includes(String(value ?? ''))", "compared with the held value"),
                            ('jsx("fieldset",{css:({ ["display"] :', "hidden by display"), ('disabled:!(', "disabled while hidden")):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.claim, why)
        self.assertEqual(self.claim.count('jsx("fieldset",{css:({ ["display"]'), 3, "three dependent fields")

    def test_02_1264_the_server_drops_a_hidden_fields_value_and_does_not_require_it(self):
        """
        Scenario 1.1264: hidden on the server too
        When: the claim is sent with reason "damaged" and other_reason "sneaky", the box unticked and no policy;
              then with reason "other" and other_reason empty; then ticked without a policy
        Then: the first runs with other_reason "" and policy "" (dropped, not asked); the second says "Enter a value."
              at other_reason; the third at policy
        """
        first = testing.run(ClaimState, "file_claim", values={"reason": "damaged", "other_reason": "sneaky",
                                                              "note": "dropped too"})
        self.assertEqual(first.invalid, {})
        self.assertEqual((first.fields["got"]["other_reason"], first.fields["got"]["policy"],
                          first.fields["got"]["note"]), ("", "", ""))
        second = testing.run(ClaimState, "file_claim", values={"reason": "other", "other_reason": ""})
        self.assertEqual(second.invalid, {"other_reason": "Enter a value."})
        third = testing.run(ClaimState, "file_claim", values={"reason": "late", "insured": "true", "note": "x"})
        self.assertEqual(third.invalid, {"policy": "Enter a value."})

    def test_03_1265_a_searched_choice_is_narrowed_by_the_forms_values(self):
        """
        Scenario 1.1265: a @ui.rows taking values gets the form's held values, checked as the form checks them
        Given: the delivery form: region (north/south), city searched by ClaimState.cities(search, values)
        When: the city field searches with region "south", then with region "west" (not an option)
        Then: the rows handler sees {"region": "south"} and offers Cadiz and Dakar; with "west" it sees {} (a value
              the form refuses is left out) and offers nothing; the page sends the region with each search and
              empties and searches the city again when the region changes
        """
        ident = f"{ClaimState.deliver.fn.__ui_fn__.__module__}.ClaimState.deliver|city"

        async def steps():
            async with testing.Harness() as h:
                await h.open_tab("/delivery")
                await (await h.send(State, "ui_search", field=ident, text="", values={"region": "south"})).wait_all()
                south = dict((await h._state(State)).ui_matches)[ident]
                await (await h.send(State, "ui_search", field=ident, text="", values={"region": "west"})).wait_all()
                west = dict((await h._state(State)).ui_matches)[ident]
                return south, west

        south, west = asyncio.run(steps())
        self.assertEqual([one["label"] for one in south], ["Cadiz", "Dakar"])
        self.assertEqual(west, [])
        self.assertEqual(SEEN, [{"region": "south"}, {}])
        self.assertIn('["values"] : ({ ["region"] :', self.delivery, "each search sends the region the browser holds")
        self.assertIn("JSON.stringify(({ [\"region\"] :", self.delivery, "a change of region searches again")

    def test_04_1266_a_dependency_declared_wrongly_is_refused(self):
        """
        Scenario 1.1266: visible_when= naming a later field, a text field, itself; a rows handler with other args
        Then: each is refused saying what to write
        """
        def page(*fields):
            return ui.form(title="Wrong", submit=ClaimState.file_claim, fields=list(fields)).build(Build(page="w"))

        with self.assertRaises(PageError) as caught:
            page(ui.field("other_reason", visible_when=("reason", "other")), ui.field("reason", options=["other"]))
        self.assertIn("not a field before it", str(caught.exception))
        with self.assertRaises(PageError) as caught:
            page(ui.field("reason"), ui.field("other_reason", visible_when=("reason", "other")))
        self.assertIn("of the kind `text`", str(caught.exception))
        with self.assertRaises(TypeError):
            ui.field("reason", visible_when=("reason", "x"))
        with self.assertRaises(TypeError):
            ui.field("reason", visible_when="reason")
        with self.assertRaises(TypeError):
            class Wrong(ui.State):
                @ui.rows
                def cities(self, region):
                    return []
