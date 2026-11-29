"""ui.cards, ui.toggle: items as RFDS cards in a grid, with a switch per card whose key is checked on the server.

Intent: rules, schedules, subscriptions -- a few dozen items a person scans and switches on or off. Written by hand
that is a foreach over a state list (the rows stored with the state), a card per item and a handler that trusts the
key the switch sent. Declared, the cards read, page and keep their rows on the server exactly as a table does (the
browser gets the page it shows, nothing is stored), each card shows a title, facts formatted by kind, a toned status,
actions and a switch, and the switch's handler is given a key the cards hold now. A regression stores the items with
the state, trusts a key from the browser, or draws a fixed number of card slots.
Cluster 1gq -- scenarios 1.1305-1.1307. Type: U.
Covers: lex/lex_app/reflex/ui/pages/cards.py (Cards, cards), lex/lex_app/reflex/ui/pages/table_parts.py (toggle),
lex/lex_app/reflex/ui/table_actions.py (given: toggle), lex/lex_app/reflex/ui/pages/rows_table.py (row_key).
Run: python -m lex pytest lex/test_project/tests/init/test_1gq_ui_cards.py -v
"""

from __future__ import annotations

import asyncio
import pickle

import pytest
from django.contrib.auth.models import Group
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import table_actions, testing
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages.parts import Build, PageError

pytestmark = pytest.mark.init

SWITCHED: list = []
ENABLED = {1: True, 2: False}


class RuleState(ui.State):
    """Rules switched on and off."""

    @ui.rows
    def rules(self):
        return [{"id": n, "name": f"Rule {n}", "owner": "Ada", "due": "2026-12-01", "state": "Active",
                 "enabled": ENABLED[n], "limit": "12.50"} for n in (1, 2)]

    @ui.action
    def set_enabled(self, key, on):
        SWITCHED.append((key, on))
        ENABLED[int(key)] = on

    @ui.action
    def edit(self, key):
        SWITCHED.append(("edit", key))

    @ui.action
    def wrong(self, rule):
        SWITCHED.append(rule)


def rule_cards(**extra):
    return ui.cards(RuleState.rules, title="name", facts=["owner", ui.column("due", kind="date"),
                                                          ui.column("limit", kind="money", currency="EUR")],
                    status=ui.column("state", kind="status", tones={"Active": "success"}),
                    actions=lambda row: [ui.button("Edit", RuleState.edit, row["id"])],
                    toggle=ui.toggle("enabled", RuleState.set_enabled, label="On"), **extra)


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


class TestCluster01gq_Cards(SimpleTestCase):
    """Cluster 1gq: cards."""

    def setUp(self):
        SWITCHED.clear()
        ENABLED.update({1: True, 2: False})

    def test_01_1305_rfds_cards_over_a_server_paged_state_never_stored(self):
        """
        Scenario 1.1305: the built cards and their rows
        Given: cards with a title, three facts (a date, money), a toned status, an action and a switch, in a section
        When: they are built, opened, and their state pickled as Reflex stores it; also as a list page's table=
        Then: one RFDS card per row from rx.foreach (no fixed slots), the heading, the facts' labels, the status
              tone, the Edit button, RFDS's switch whose change names the cards (the token) and the row; the rows
              reach the browser (only the fields the cards use) and no stored state holds them; a list page takes
              cards as its table
        """
        cards = rule_cards()
        text = _text(ui.section("Rules", cards).build(Build(page="rules", route="/rules", caption="Rules")))
        state = rows_table._CACHE_BY_TABLE[cards]
        for needle in ('"data-lex-card":"true"', '"data-slot":"rfds-card"', "rfds-card-title", "Due", "Limit",
                       '"data-slot":"rfds-switch"', table_actions.TOKEN + state.get_full_name() + "|",
                       "success", "Edit", "page_rows_rx_state_ ?? [],((row_rx_state_"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertEqual(sorted(state.row_fields), ["due", "enabled", "id", "limit", "name", "owner", "state"])
        ui.list(title="Rules", table=rule_cards()).build(Build(page="rules", route="/rules-list"))

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/rules")
                await (await h.send(state, "open"))
                live = await h._state(state)
                return [dict(row) for row in live.page_rows], pickle.dumps(live)

        shown, stored = asyncio.run(scenario())
        self.assertEqual([row["name"] for row in shown], ["Rule 1", "Rule 2"])
        self.assertNotIn(b"Rule 1", stored, "the cards' rows are never stored")

    def test_02_1306_the_switch_gets_a_key_the_cards_hold(self):
        """
        Scenario 1.1306: ui.toggle, checked on the server
        When: Rule 2's switch is turned on as the card sends it (token|2, True); a made-up key; a straight call
        Then: set_enabled gets ("2", True) and the cards read their rows again (Rule 2 shows enabled); the made-up
              key is refused "This row is no longer in the table."; the straight call "This action works on the rows
              of its table..."
        """
        cards = rule_cards()
        cards.build(Build(page="rules", route="/rules-2", caption="Rules"))
        state = rows_table._CACHE_BY_TABLE[cards]
        token = table_actions.TOKEN + state.get_full_name()

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/rules-2")
                await (await h.send(state, "open"))
                await (await h.send(RuleState, "set_enabled", key=f"{token}|2", on=True))
                await asyncio.sleep(0.05)
                enabled = [row["enabled"] for row in (await h._state(state)).page_rows]
                await (await h.send(RuleState, "set_enabled", key=f"{token}|9", on=True))
                await (await h.send(RuleState, "set_enabled", key="1", on=False))
                return enabled, [o.message for o in h.outcomes if o.kind == "refused"]

        enabled, refused = asyncio.run(scenario())
        self.assertEqual(SWITCHED, [("2", True)])
        self.assertEqual(enabled, [True, True], "the cards read their rows again after the handler")
        self.assertEqual(refused, ["This row is no longer in the table.",
                                   "This action works on the rows of its table: use it from there."])

    def test_03_1307_misdeclared_cards_are_refused(self):
        """
        Scenario 1.1307: what does not fit
        Given: RuleState's rules and handlers, one (wrong) taking `rule` instead of `key, on`
        When: no title field; seven facts; a status that is not a status column; a toggle whose handler does not take
              key and on; a toggle that is not ui.toggle; cards over a model
        Then: each is refused with what to write
        """
        cases = (
            (lambda: ui.cards(RuleState.rules, title=""), ValueError, "title="),
            (lambda: ui.cards(RuleState.rules, title="name", facts=["a", "b", "c", "d", "e", "f", "g"]), ValueError,
             "up to 6"),
            (lambda: ui.cards(RuleState.rules, title="name", status=ui.column("state", kind="money")), TypeError,
             "status="),
            (lambda: ui.toggle("enabled", RuleState.wrong), TypeError, "takes key, on"),
            (lambda: ui.cards(RuleState.rules, title="name", toggle="enabled"), TypeError, "ui.toggle"),
        )
        for index, (made, error, words) in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(error) as caught:
                made()
            self.assertIn(words, str(caught.exception))
        with self.assertRaises(PageError) as caught:
            ui.cards(Group, title="name").build(Build(page="rules", route="/rules-model"))
        self.assertIn("@ui.rows", str(caught.exception))
