"""ui.dialog and ui.button(opens=): a dialog declared once, opened by a button, with no open flag or setter.

Intent: a page's "Change the deadline" is a dialog with fields that start from what the page shows, a check on the
server before it opens, and a submit that is checked as a form's. Written by hand that is an open flag, open, close
and setter handlers, a remount key and a save handler that checks again, on every dialog. Declared with ui.dialog it
is one value a button opens. A regression opens a dialog the check refused, opens it on other values than the row's,
lets a value reach the submit unchecked, closes the dialog on a refusal, or leaves it open after a success.
Cluster 1fr -- scenarios 1.1213-1.1217. Type: U.
Covers: lex/lex_app/reflex/ui/pages/dialogs.py (Dialog, dialog, opened, registered), lex/lex_app/reflex/ui/state.py
(ui_dialog), lex/lex_app/reflex/ui/pages/vocab.py (button opens=, Button.click, menu entry).
Run: python -m lex pytest lex/test_project/tests/init/test_1fr_ui_dialog.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import re

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

CHECKED: list = []


class DeadlineState(ui.State):
    """A deadline a dialog changes, per order."""

    deadline: str = "2026-12-01"
    saved: dict = {}

    @ui.action
    def can_edit(self, key: int):
        CHECKED.append(key)
        if key == 9:
            raise ui.Refuse("Order 9 is closed.")
        self.deadline = f"2026-12-{key:02d}"

    @ui.action
    def set_deadline(self, key: int, values):
        if values["deadline"] == datetime.date(2027, 1, 1):
            raise ui.Refuse("The first of January is a holiday.")
        self.saved = {"key": key, **values}

    @ui.job
    def rebuild(self, values):
        self.saved = dict(values)
        yield ui.progress(1.0, "Rebuilt")

    @ui.action
    def no_values(self, key: int):
        return None

    @ui.action
    def close_all(self, key: int, values):     # a confirmation's submit without check= (batch O, 1.1216 moved)
        return None

    @ui.job
    def checked_job(self, key: int):
        return None

    @ui.rows
    def orders(self):
        return [{"id": 1, "name": "First"}, {"id": 2, "name": "Second"}]


EDIT = ui.dialog("Change the deadline", ui.note("The customer is told by mail."),
                 fields=[ui.field("deadline", kind="date", required=True, value=DeadlineState.deadline)],
                 submit=DeadlineState.set_deadline, submit_label="Save", check=DeadlineState.can_edit)
ABOUT = ui.dialog("About deadlines", ui.text("A deadline is the last day an order may ship."))
REBUILD = ui.dialog("Rebuild the plan", fields=[ui.field("year", kind="year", required=True)],
                    submit=DeadlineState.rebuild)

CTX = Build(page="orders", route="/orders")


def _text(component: rx.Component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _ident(text: str) -> str:
    """The id of the dialog the built page opens (the browser names only it)."""
    found = re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', text)
    assert found, "the button opens its dialog through State.ui_dialog"
    return found[0]


def _embedded(*parts) -> str:
    return _text(ui.embed(ui.section("Orders", *parts), name="orders"))


class TestCluster01fr_Dialog(SimpleTestCase):
    """Cluster 1fr: ui.dialog and ui.button(opens=)."""

    def setUp(self):
        CHECKED.clear()

    def test_01_1213_a_declared_dialog_is_drawn_once_and_opened_by_its_button(self):
        """
        Scenario 1.1213: ui.button(opens=EDIT) opens RFDS's dialog with the body, the fields and the submit
        Given: EDIT, a dialog with a note, a date field starting from DeadlineState.deadline, submit_label "Save";
               ABOUT, a dialog with only a text
        When: a section holding a button that opens each is built
        Then: one RFDS dialog each, titled; EDIT holds the note, the field, Save and Cancel, its form sends the
              row's values then the form; its fields are put back to their start when it mounts; ABOUT has one
              Close and no form; pressing a button sends State.ui_dialog with the dialog's id and the values
        """
        text = _embedded(ui.button("Change deadline", 2, opens=EDIT), ui.button("About", opens=ABOUT))
        for needle, why in (('rfdsI18n.t("Change the deadline", "Change the deadline"', "titled"),
                            ('rfdsI18n.t("The customer is told by mail.", "The customer is told by mail."', "the body"),
                            ('rfdsI18n.t("Deadline", "Deadline"', "the field"),
                            ('rfdsI18n.t("Save", "Save"', "the submit label"),
                            ('rfdsI18n.t("Cancel", "Cancel"', "Cancel"),
                            ('rfdsI18n.t("About deadlines", "About deadlines"', "the other dialog"),
                            ('rfdsI18n.t("Close", "Close"', "an information dialog closes"),
                            ('ui_invalid_rx_state_?.["DeadlineState.set_deadline|deadline"]', "the field's message"),
                            ('ui_refused_rx_state_?.["DeadlineState.set_deadline"]', "a refusal in the dialog"),
                            ('ui_dialog_submit", ({ ["dialog"] : "', "the form is sent to the server, which runs the submit")):
            with self.subTest(needle=needle):
                self.assertIn(needle, text, why)
        self.assertEqual(text.count('"data-slot":"rfds-dialog"'), 2, "one dialog per declared dialog")
        self.assertEqual(text.count('"data-slot":"rfds-form"'), 1, "only the dialog with fields is a form")
        self.assertRegex(text, r"useEffect\(\(\) => \{\s*\(\(\.\.\.args\) => \(\(\(\) => \(refs\['_client_state_setRfdslexfield"
                               r"\d+'\]\([^)]*deadline_state\.deadline_rx_state_\)",
                         "when it mounts (it opened), the field is put back to the deadline the state holds now")
        ident = _ident(text)
        self.assertTrue(ident.startswith("orders-dialog-"), ident)

        twice = _embedded(ui.button("Change deadline", 2, opens=EDIT), ui.button("Change deadline", 2, opens=EDIT))
        self.assertEqual(twice.count('"Change the deadline"'), _embedded(
            ui.button("Change deadline", 2, opens=EDIT)).count('"Change the deadline"'),
            "a button written twice opens one dialog")

    def test_02_1214_the_check_runs_on_the_server_before_the_dialog_opens(self):
        """
        Scenario 1.1214: check= is an action run on the server first; a refusal keeps the dialog closed
        Given: EDIT on every row of a table; its check refuses order 9 and sets the deadline for the others
        When: the dialog is opened for row 2, then for row 9, then for an id no page built
        Then: for 2 the check ran with 2, the deadline is 2026-12-02 and the dialog is open holding [2]; for 9 the
              check's refusal is a toast, the dialog stays closed and ui.failed holds the sentence; an unknown id
              opens nothing and runs nothing
        """
        text = _text(ui.embed(ui.table(DeadlineState.orders, columns=["name"], row_actions=lambda row: [
            ui.button("Change deadline", row["id"], opens=EDIT)]), name="orders"))
        ident = _ident(text)
        self.assertNotIn("ui_asking_args_rx_state_", text, "the values held for the dialog stay on the server")

        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab()
                await (await h.send(State, "ui_dialog", dialog=ident, args=[2]))
                opened = await h.fields(DeadlineState)
                await (await h.send(State, "ui_ask_close", open=False))
                await (await h.send(State, "ui_dialog", dialog=ident, args=[9]))
                refused = await h.fields(DeadlineState)
                await (await h.send(State, "ui_dialog", dialog="orders-dialog-0", args=[2]))
                unknown = await h.fields(DeadlineState)
                return opened, refused, unknown, list(h.results)

        opened, refused, unknown, shown = asyncio.run(scenario())
        self.assertEqual((opened["ui_asking"], opened["deadline"]), (ident, "2026-12-02"))
        self.assertEqual(CHECKED, [2, 9], "the check ran once per opening, with the row's value")
        self.assertEqual(refused["ui_asking"], "", "a refused check opens nothing")
        self.assertEqual(refused["ui_failed"].get("DeadlineState.can_edit"), "Order 9 is closed.")
        self.assertEqual([t.message for t in shown if hasattr(t, "tone")], ["Order 9 is closed."], "told in a toast")
        self.assertEqual(unknown["ui_asking"], "", "an id the server does not know opens nothing")

    def test_03_1215_the_submit_is_checked_as_a_form_and_closes_on_success(self):
        """
        Scenario 1.1215: the dialog's submit receives the row's values and the checked values
        Given: EDIT opened for row 2; REBUILD (a job) opened without values
        When: Save is sent empty, then with the holiday, then with 2026-12-20; REBUILD is sent with 2026
        Then: empty: the field's message, nothing saved, still open; the holiday: the refusal shown in the dialog,
              still open; a good date: saved {key: 2, deadline: date(2026, 12, 20)} and closed; the job's dialog
              closes when the job starts and the job receives {"year": 2026}
        """
        edit = _ident(_embedded(ui.button("Change deadline", 2, opens=EDIT)))
        rebuild = _ident(_embedded(ui.button("Rebuild", opens=REBUILD)))

        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab()
                await (await h.send(State, "ui_dialog", dialog=edit, args=[2]))
                await (await h.send(State, "ui_dialog_submit", dialog=edit, values={"deadline": ""})).wait_all()
                empty = await h.fields(DeadlineState)
                await (await h.send(State, "ui_dialog_submit", dialog=edit, values={"deadline": "2027-01-01"})).wait_all()
                holiday = await h.fields(DeadlineState)
                await (await h.send(State, "ui_dialog_submit", dialog=edit, values={"deadline": "2026-12-20"})).wait_all()
                saved = await h.fields(DeadlineState)
                await (await h.send(State, "ui_dialog", dialog=rebuild, args=[]))
                await (await h.send(State, "ui_dialog_submit", dialog=rebuild, values={"year": "2026"})).wait_all()
                await asyncio.sleep(0.1)
                job = await h.fields(DeadlineState)
                return empty, holiday, saved, job

        empty, holiday, saved, job = asyncio.run(scenario())
        self.assertEqual((empty["saved"], empty["ui_asking"]), ({}, edit))
        self.assertEqual(empty["ui_invalid"], {"DeadlineState.set_deadline|deadline": "Enter a value."})
        self.assertEqual((holiday["saved"], holiday["ui_asking"]), ({}, edit), "a refusal keeps it open")
        self.assertEqual(holiday["ui_refused"]["DeadlineState.set_deadline"]["message"],
                         "The first of January is a holiday.")
        self.assertEqual(saved["saved"], {"key": 2, "deadline": datetime.date(2026, 12, 20)})
        self.assertEqual((saved["ui_asking"], saved["ui_refused"]), ("", {}), "closed after the success")
        self.assertEqual((job["saved"], job["ui_asking"]), ({"year": 2026}, ""), "the job's dialog closed")

    def test_04_1216_a_dialog_declared_wrongly_is_refused_with_what_to_write(self):
        """
        Scenario 1.1216: ui.dialog and opens= refuse what cannot work
        Given: dialogs without a title, with fields but no submit, a submit without fields, a check that is a job,
               a button in the body; buttons with opens= and to=, confirm= or ask=, or opens= of something else
        When: each is declared or built
        Then: each is refused, saying what to write; a submit that does not take values is refused when built
        """
        for call, words in (
                (lambda: ui.dialog("", ui.text("x")), "ui.dialog() takes its title first"),
                (lambda: ui.dialog("Edit", fields=[ui.field("a")]), "has fields and no submit="),
                (lambda: ui.dialog("Edit", fields=[ui.field("a")], submit=DeadlineState.rebuild,
                                   check=DeadlineState.checked_job), "check=) is a @ui.action"),
                (lambda: ui.button("Edit", opens=EDIT, to=CTX), "opens= opens a dialog"),
                (lambda: ui.button("Edit", opens=EDIT, confirm="Edit this?"), "opens= opens a dialog"),
                (lambda: ui.button("Edit", opens=ui.text("x")), "ui.button(opens=) takes a ui.dialog")):
            with self.subTest(words=words):
                with self.assertRaises((TypeError, ValueError)) as caught:
                    call()
                self.assertIn(words, str(caught.exception))
        # Moved by batch O (1iz, 1.2106/1.2114): a dialog's body may hold a button running with the dialog's values,
        # never one with values of its own; a dialog with submit= and no fields is a confirmation that needs check=.
        with self.assertRaises(TypeError) as nested:
            ui.dialog("Nested", ui.button("Again", DeadlineState.no_values, 1))
        self.assertIn("values of its own", str(nested.exception))
        with self.assertRaises(PageError) as unchecked:
            _embedded(ui.button("Close all", 1, opens=ui.dialog("Close all?", submit=DeadlineState.close_all)))
        self.assertIn("check=", str(unchecked.exception))
        with self.assertRaises(PageError) as no_values:
            _embedded(ui.button("Edit", 1, opens=ui.dialog("Edit", fields=[ui.field("a")],
                                                           submit=DeadlineState.no_values)))
        self.assertIn("It receives what was entered as its last argument, called `values`", str(no_values.exception))

    def test_05_1217_in_a_page_header_menu_the_entry_opens_the_same_dialog(self):
        """
        Scenario 1.1217: a button with opens= among a page's further actions is a menu entry that opens the dialog
        Given: a record page whose actions are Export, Change deadline (opens=EDIT) and About (opens=ABOUT)
        When: the page is built
        Then: the menu entries send State.ui_dialog; the dialogs sit beside the page; the button's own refusals
              and loading follow the submit handler
        """
        page = _text(ui.dashboard(lambda: ui.record(
            title="Order", sections=[ui.section("Details", ui.text("x"))],
            actions=[ui.button("Export", DeadlineState.no_values, 1), ui.button("Change deadline", 2, opens=EDIT),
                     ui.button("About", opens=ABOUT)]))())
        self.assertEqual(len(set(re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', page))), 2,
                         "each menu entry opens its dialog")
        self.assertEqual(page.count('"data-slot":"rfds-dialog"'), 2)
