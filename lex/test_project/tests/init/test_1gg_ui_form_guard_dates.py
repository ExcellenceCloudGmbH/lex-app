"""ui.form(guard=True), and dates: leaving a form with unsent input asks first; a day and a time arrive typed.

Intent: a long form half filled in is lost by a stray click on the navigation. Written by hand that is a dirty flag
set on every change, a beforeunload listener and a blocker on the router. Declared on the form, RFDS's guard compares
what the form holds with what it held when it opened or was last sent, and asks "Leave without sending?" before a
reload, a closed tab or an in-app navigation (a link, another step of the page). A form without guard= is built as
before. Dates are RFDS's date input and the browser's day-and-time input, arriving as date and datetime.
A regression asks on every leave, never asks, or keeps asking after the form was sent.
Cluster 1gg -- scenarios 1.1269-1.1270. Type: U.
Covers: lex/lex_app/reflex/ui/pages/forms.py (form guard=, _guard; the date and datetime controls),
lex/lex_app/reflex/ui/forms.py (clean of date and datetime).
Run: python -m lex pytest lex/test_project/tests/init/test_1gg_ui_form_guard_dates.py -v
"""

from __future__ import annotations

import datetime

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages.parts import Build

pytestmark = pytest.mark.init


class LeaveState(ui.State):
    """A leave request: from a day, until a day and a time."""

    got: dict = {}

    @ui.action
    def request_leave(self, values):
        self.got = dict(values)

    @ui.action
    def plain(self, values):
        self.got = dict(values)


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def leave_page(guard=True):
    return ui.form(title="Request leave", submit=LeaveState.request_leave, guard=guard, fields=[
        ui.field("first_day", kind="date", required=True), ui.field("back_at", kind="datetime")])


class TestCluster01gg_GuardDates(SimpleTestCase):
    """Cluster 1gg: the unsaved-changes guard and dates."""

    def test_01_1269_guard_true_draws_rfds_guard_on_the_form_and_none_without(self):
        """
        Scenario 1.1269: RFDS's unsaved-changes guard on the form's id, its snapshot taken again when it is sent
        When: the leave form is built with guard=True, and a plain form without it
        Then: the guarded page holds RfdsUnsavedChangesGuard for the form's id, asking "Leave without sending?" with
              "Keep editing" and "Leave", its snapshot keyed by the handler running and the visit; the plain form
              holds no guard; guard= takes only True or False
        """
        text = _text(leave_page().build(Build(page="leave", route="/leave")))
        for needle, why in (("RfdsUnsavedChangesGuard", "RFDS's guard"), ('formId:"leavestate-request-leave"', "on the form"),
                            ('rfdsI18n.t("Leave without sending?", "Leave without sending?"', "the question"),
                            ('rfdsI18n.t("Keep editing", "Keep editing"', "stay"), ('rfdsI18n.t("Leave", "Leave"', "leave"),
                            ('ui_running_rx_state_?.["LeaveState.request_leave"]', "snapshot again when sent"),
                            ("ui_visit_rx_state_", "and on a new visit")):
            with self.subTest(needle=needle):
                self.assertIn(needle, text, why)
        plain = _text(ui.form(title="Plain", submit=LeaveState.plain, fields=[ui.field("note")]).build(
            Build(page="plain", route="/plain")))
        self.assertNotIn("RfdsUnsavedChangesGuard", plain, "a form without guard= is as before")
        with self.assertRaises(TypeError):
            ui.form(title="X", submit=LeaveState.plain, fields=[ui.field("note")], guard="yes")

    def test_02_1270_dates_are_rfds_date_input_and_arrive_typed(self):
        """
        Scenario 1.1270: a day is RFDS's date input, a day and a time the browser's own; both arrive typed
        When: the form is sent with 2026-12-01 and 2026-12-24T17:30; then with a day that is no date
        Then: a datetime.date and a datetime.datetime in the app's time zone; "Enter a date." at the field
        """
        text = _text(leave_page(guard=False).build(Build(page="leave2", route="/leave2")))
        self.assertIn('"data-rfds-component":"date_input"', text)
        self.assertIn('type:"datetime-local"', text)
        got = testing.run(LeaveState, "request_leave", values={"first_day": "2026-12-01", "back_at": "2026-12-24T17:30"})
        self.assertEqual(got.fields["got"]["first_day"], datetime.date(2026, 12, 1))
        back = got.fields["got"]["back_at"]
        self.assertEqual((back.date(), back.hour, back.minute), (datetime.date(2026, 12, 24), 17, 30))
        self.assertIsNotNone(back.tzinfo)
        wrong = testing.run(LeaveState, "request_leave", values={"first_day": "31.12."})
        self.assertEqual(wrong.invalid, {"first_day": "Enter a date."})
