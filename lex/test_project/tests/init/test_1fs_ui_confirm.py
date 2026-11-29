"""ui.confirm: a richer question before a button acts -- what will happen, "This cannot be undone.", ticks.

Intent: deleting a draft or sending a plan needs the consequence spelled out and, sometimes, boxes the person ticks
("I told the customer"). Written by hand that is a dialog with an open flag, consequence text, checkboxes and their
state, and a handler that checks the ticks again. With ui.confirm it is one argument; the boxes are counted on the
server before the button's handler is handed on, with the values held for the open dialog. A plain question keeps
working. A regression runs the handler with a box unticked, runs it for a dialog that is not open, loses the "cannot
be undone" line or the danger tone, or changes what a plain question draws.
Cluster 1fs -- scenarios 1.1218-1.1220. Type: U.
Covers: lex/lex_app/reflex/ui/pages/vocab.py (Confirm, confirm, button confirm=), lex/lex_app/reflex/ui/pages/forms.py
(dialog: body, irreversible, acknowledge; confirmed), lex/lex_app/reflex/ui/state.py (ui_confirm).
Run: python -m lex pytest lex/test_project/tests/init/test_1fs_ui_confirm.py -v
"""

from __future__ import annotations

import asyncio
import re

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages.parts import PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

DELETED: list = []


class DraftsState(ui.State):
    """Drafts that can be deleted."""

    @ui.action
    def delete(self, key: int):
        DELETED.append(key)

    @ui.action
    def delete_for_good(self, key: int):
        DELETED.append(key)

    @ui.action
    def note(self, key: int, values):
        return None

    @ui.rows
    def drafts(self):
        return [{"id": 1, "name": "First"}, {"id": 2, "name": "Second"}]


def _text(component: rx.Component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _row_page(confirm, handler=None) -> str:
    return _text(ui.embed(ui.table(DraftsState.drafts, columns=["name"], row_actions=lambda row: [
        ui.button("Delete draft", handler or DraftsState.delete, row["id"], tone="danger", confirm=confirm)]),
        name="drafts"))


class TestCluster01fs_Confirm(SimpleTestCase):
    """Cluster 1fs: ui.confirm."""

    def setUp(self):
        DELETED.clear()

    def test_01_1218_the_question_shows_what_will_happen_and_that_it_cannot_be_undone(self):
        """
        Scenario 1.1218: ui.confirm(question, body=, irreversible=True) draws RFDS's confirmation with them
        Given: a row's Delete draft with confirm="Delete this draft?"; then with ui.confirm(...) holding a note and
               irreversible=True on a neutral button
        When: both tables are built
        Then: the plain question draws as before (RFDS's confirmation, the question, the handler on agreeing, no
              "cannot be undone"); the richer one adds the note's sentence and "This cannot be undone." and takes
              the danger tone although the button is neutral
        """
        plain = _row_page("Delete this draft?")
        self.assertIn('"data-slot":"rfds-confirm-dialog"', plain)
        self.assertIn('rfdsI18n.t("Delete this draft?", "Delete this draft?"', plain)
        self.assertNotIn("This cannot be undone.", plain)

        rich = _text(ui.embed(ui.table(DraftsState.drafts, columns=["name"], row_actions=lambda row: [
            ui.button("Delete draft", DraftsState.delete, row["id"], confirm=ui.confirm(
                "Delete this draft?", body=[ui.note("Its attachments go too.")], irreversible=True))]), name="drafts"))
        for needle in ('"data-slot":"rfds-confirm-dialog"', 'rfdsI18n.t("Its attachments go too."',
                       'rfdsI18n.t("This cannot be undone.", "This cannot be undone."', '"data-rfds-intent":"danger"',
                       "drafts_state.delete"):
            with self.subTest(needle=needle):
                self.assertIn(needle, rich)

    def test_02_1219_the_ticks_are_counted_on_the_server_before_the_handler_runs(self):
        """
        Scenario 1.1219: acknowledge= boxes are a form the server counts; the handler runs with the held values
        Given: Delete draft on every row, asking two acknowledgements; the dialog opened for row 2
        When: Confirm is sent with one box, then with both; then a Confirm for a dialog that is not open
        Then: one box: nothing deleted, the dialog stays open, the missing box has its message; both: row 2 deleted
              once and the dialog closed; a Confirm of a dialog not open runs nothing
        """
        text = _row_page(ui.confirm("Delete this draft?", acknowledge=["I told the customer", "I kept a copy"]),
                         DraftsState.delete_for_good)
        for needle in ('rfdsI18n.t("I told the customer", "I told the customer"', '"data-slot":"rfds-checkbox"',
                       "ui_confirm"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        ident = re.findall(r'ui_ask", \(\{ \["dialog"\] : "([^"]+)"', text)[0]

        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab()
                await (await h.send(State, "ui_ask", dialog=ident, args=[2]))
                await (await h.send(State, "ui_confirm", dialog=ident, values={"ack_0": "on"}))
                one = await h.fields(DraftsState)
                deleted_after_one = list(DELETED)
                await (await h.send(State, "ui_confirm", dialog=ident, values={"ack_0": "on", "ack_1": "on"}))
                await asyncio.sleep(0.05)
                both = await h.fields(DraftsState)
                await (await h.send(State, "ui_confirm", dialog=ident, values={"ack_0": "on", "ack_1": "on"}))
                await asyncio.sleep(0.05)
                return one, deleted_after_one, both

        one, deleted_after_one, both = asyncio.run(scenario())
        self.assertEqual(deleted_after_one, [], "a box missing: the handler did not run")
        self.assertEqual(one["ui_asking"], ident, "the dialog stays open")
        self.assertEqual(one["ui_invalid"], {"DraftsState.delete_for_good|ack_1": "Tick this box to continue."})
        self.assertEqual(DELETED, [2], "both ticked: run once, with the row held for the dialog")
        self.assertEqual((both["ui_asking"], both["ui_invalid"]), ("", {}), "closed")

    def test_03_1220_a_confirm_declared_wrongly_is_refused(self):
        """
        Scenario 1.1220: ui.confirm refuses what cannot work
        Given: a question that is no question, "Are you sure?", acknowledgements that are not sentences,
               irreversible that is not a bool, a button in the body, acknowledgements together with ask=
        When: each is declared or built
        Then: each is refused with what to write
        """
        for call, words in ((lambda: ui.confirm("Delete it"), "ends with a question mark"),
                            (lambda: ui.confirm("Are you sure?"), "naming the action and its object"),
                            (lambda: ui.confirm("Delete it?", acknowledge=[""]), "(acknowledge=) is a list of sentences"),
                            (lambda: ui.confirm("Delete it?", irreversible="yes"), "(irreversible=) is True or False")):
            with self.subTest(words=words):
                with self.assertRaises((TypeError, ValueError)) as caught:
                    call()
                self.assertIn(words, str(caught.exception))
        with self.assertRaises(PageError) as nested:
            _row_page(ui.confirm("Delete it?", body=[ui.button("Other", DraftsState.delete, 1)]))
        self.assertIn("never a button", str(nested.exception))
        with self.assertRaises(PageError) as both:
            _text(ui.embed(ui.section("Drafts", ui.button("Note", DraftsState.note, 1, ask=[ui.field("text")],
                                                          confirm=ui.confirm("Note it?", acknowledge=["Read"])))))
        self.assertIn("acknowledge= and ask=", str(both.exception))
