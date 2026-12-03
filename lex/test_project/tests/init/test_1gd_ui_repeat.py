"""ui.repeat: rows of the same fields that the user adds and removes; the handler gets a list of dicts.

Intent: an account has holders, each a name and a share. Written by hand that is a list in the state, add and remove
handlers, a setter per cell and a check of every row on submit -- each keystroke a round trip. Declared as rows,
they are added and removed in the browser, sent once with the form, and checked on the server like any field, the
message at the row's own field. A regression drops a row, keeps a removed one, checks an empty row the person never
filled, or accepts more rows than allowed.
Cluster 1gd -- scenarios 1.1260-1.1262. Type: U.
Covers: lex/lex_app/reflex/ui/pages/forms.py (Repeat, repeat, _fieldset), lex/lex_app/reflex/ui/forms.py (check of
a repeat: _rows, the wizard's step of a row's problem).
Run: python -m lex pytest lex/test_project/tests/init/test_1gd_ui_repeat.py -v
"""

from __future__ import annotations

import decimal

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages.parts import Build, PageError

pytestmark = pytest.mark.init


class AccountState(ui.State):
    """An account opened with its holders."""

    holders: list = []

    @ui.action
    def open_account(self, values):
        self.holders = values["holders"]

    @ui.action
    def wizard(self, values):
        self.holders = values["holders"]


def account_page():
    return ui.form(title="Open an account", submit=AccountState.open_account, fields=[
        ui.field("name", required=True),
        ui.repeat("holders", [ui.field("holder", required=True), ui.field("share", kind="percent"),
                              ui.field("role", options=["owner", "proxy"])],
                  min=1, max=3, add_label="Add a holder", grow=True)])


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


class TestCluster01gd_Repeat(SimpleTestCase):
    """Cluster 1gd: repeating rows."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.text = _text(account_page().build(Build(page="account", route="/account")))
        ui.form(title="Wizard", submit=AccountState.wizard, steps=[
            ui.step("Account", fields=[ui.field("name")]),
            ui.step("Holders", fields=[ui.repeat("holders", [ui.field("holder", required=True)])])]).build(
            Build(page="wizard", route="/wizard"))

    def test_01_1260_rows_drawn_shown_by_the_browser_with_add_remove_and_grow(self):
        """
        Scenario 1.1260: the row is drawn once, for each row the browser's list holds (moved by batch Q, 1ja, G80)
        Given: holders with min=1, max=3, "Add a holder", grow=True
        When: the page is built
        Then: one row drawn over the list, its fields named holders.<the row's number>.<field> with their messages; a
              row not in the list is not drawn (nothing of it is sent); Add a holder, disabled at three rows shown;
              Remove only above min; typing into the last row adds one (grow)
        """
        each = 'holders."+String(number_rx_state_)+".'
        for needle, why in (('"data-lex-row":number_rx_state_', "the row, by its number"),
                            (f'name:"{each}holder"', "named by row and field"),
                            (f'name:"{each}share"', "each row's field"),
                            (f'ui_invalid_rx_state_?.["AccountState.open_account|{each}holder"]',
                             "a row's field's message"),
                            ('ui_invalid_rx_state_?.["AccountState.open_account|holders"]', "the rows' message"),
                            ('rfdsI18n.t("Add a holder", "Add a holder"', "Add with its label"),
                            ('"data-lex-remove-row":number_rx_state_', "Remove"),
                            ("Array.prototype.map.call(", "only the rows the list holds are drawn"),
                            (".length > 1", "Remove only above min"), (".length >= 3", "Add stops at max"),
                            ("onInput", "grow: typing into the last row adds one")):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.text, why)
        self.assertEqual(self.text.count('"data-lex-row"'), 1, "the row is drawn once")

    def test_02_1261_the_handler_gets_a_list_of_dicts_checked_per_row(self):
        """
        Scenario 1.1261: rows are checked like fields; an empty row is skipped; min and max are counted
        When: the form is sent with rows 0 and 2 filled and row 1 empty; with a row lacking its holder; with no row
              filled; with four rows
        Then: the handler gets two dicts in row order, typed (a Decimal share, a choice); the missing holder is
              "Enter a value." at holders.2.holder; none filled is "Fill in at least one row." at holders; four is
              "At most 3 rows."; in a wizard, a row's problem keeps the person on the rows' step
        """
        good = testing.run(AccountState, "open_account", values={
            "name": "Joint", "holders.0.holder": "Ann", "holders.0.share": "0.6", "holders.0.role": "owner",
            "holders.1.holder": "", "holders.1.share": "", "holders.2.holder": "Ben", "holders.2.share": "0.4"})
        self.assertEqual(good.fields["holders"], [
            {"holder": "Ann", "share": decimal.Decimal("0.6"), "role": "owner"},
            {"holder": "Ben", "share": decimal.Decimal("0.4"), "role": None}])
        missing = testing.run(AccountState, "open_account", values={
            "name": "Joint", "holders.0.holder": "Ann", "holders.2.share": "40"})
        self.assertEqual(missing.invalid, {"holders.2.holder": "Enter a value."})
        none = testing.run(AccountState, "open_account", values={"name": "Joint", "holders.0.holder": " "})
        self.assertEqual(none.invalid, {"holders": "Fill in at least one row."})
        many = testing.run(AccountState, "open_account", values={
            "name": "Joint", **{f"holders.{n}.holder": f"H{n}" for n in range(4)}})
        self.assertEqual(many.invalid, {"holders": "At most 3 rows."})
        stepped = testing.run(AccountState, "wizard", fields={"ui_step": {"AccountState.wizard": 1}},
                              values={"name": "x", "holders.0.share": "1", "holders.0.holder": ""})
        self.assertEqual(stepped.fields["ui_step"], {"AccountState.wizard": 1})

    def test_03_1262_rows_declared_wrongly_are_refused(self):
        """
        Scenario 1.1262: no fields, a file or a searched choice in a row, two keys alike, min above max, max above 500 (1ix)
        Then: each is refused saying what to write
        """
        def page(rows):
            return ui.form(title="Wrong", submit=AccountState.open_account, fields=[rows]).build(Build(page="wrong"))

        for rows, needle in ((ui.repeat("holders", []), "has no fields"),
                             (ui.repeat("holders", [ui.field("scan", kind="file", accept=[".pdf"])]), "a file"),
                             (ui.repeat("holders", [ui.field("a"), ui.field("a")]), "have the key `a`")):
            with self.subTest(needle=needle), self.assertRaises(PageError) as caught:
                page(rows)
            self.assertIn(needle, str(caught.exception))
        for call in (lambda: ui.repeat("holders", [ui.field("a")], min=3, max=2),
                     lambda: ui.repeat("holders", [ui.field("a")], max=501),
                     lambda: ui.repeat("_holders", [ui.field("a")])):
            with self.subTest(call=call), self.assertRaises(TypeError):
                call()
