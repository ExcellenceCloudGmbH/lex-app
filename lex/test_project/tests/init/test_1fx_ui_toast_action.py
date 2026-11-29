"""ui.toast(action=ui.button(...)): a toast whose button runs a handler -- an Undo.

Intent: "Moved to the archive." with Undo beside it is the everyday way to make a quick action safe. Written by hand
that is a raw Reflex toast with an event built in the handler, outside lex.ui's checks. With action= it is the button
a project already writes, and the handler runs as that button would: its requirements, its refusals, the row's value.
A regression sends the toast without the handler's event or the row's value, lets an Undo ask first (a toast cannot
hold a dialog), or runs the handler without its requires=.
Cluster 1fx -- scenarios 1.1236-1.1237. Type: U.
Covers: lex/lex_app/reflex/ui/results.py (toast action=, _toast_action, to_events).
Run: python -m lex pytest lex/test_project/tests/init/test_1fx_ui_toast_action.py -v
"""

from __future__ import annotations

import asyncio

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import results, testing
from lex.lex_app.reflex.ui.pages import links

pytestmark = pytest.mark.init

RESTORED: list = []


class ArchiveState(ui.State):
    """Rows moved to the archive, and back."""

    @ui.action
    def archive(self, key: int):
        return ui.toast("Moved to the archive.", tone="success",
                        action=ui.button("Undo", ArchiveState.restore, key))

    @ui.action(requires=ui.permission("lex_app.Order", "restore"))
    def restore(self, key: int):
        RESTORED.append(key)
        return ui.toast("Restored.")


def history_page():
    """Stands for a page declared with @ui.page("/history-1fx")."""


history_page.__ui_page__ = links.info_of("/history-1fx", "history_page")


class TestCluster01fx_ToastAction(SimpleTestCase):
    """Cluster 1fx: a toast's action."""

    def setUp(self):
        RESTORED.clear()

    def test_01_1236_the_toast_carries_the_handler_with_the_rows_value(self):
        """
        Scenario 1.1236: an action returns a toast whose Undo runs another handler with the row's key
        Given: archive(7) returns ui.toast(..., action=ui.button("Undo", ArchiveState.restore, 7))
        When: it runs, and the toast becomes RFDS's event; then the Undo's event is sent, with and without the
              permission restore requires
        Then: the toast holds ("Undo", restore, (7,)); RFDS's toast has the action "Undo" sending restore with key 7
              and stays 10 s; with the permission 7 is restored, without it the press is denied and nothing restored
        """
        result = testing.run(ArchiveState, "archive", key=7)
        (toast,) = result.toasts
        self.assertEqual((toast.message, toast.action[0], toast.action[2]), ("Moved to the archive.", "Undo", (7,)))
        self.assertIs(toast.action[1], ArchiveState.restore)
        (event,) = results.to_events([toast])
        shown = str(event)
        self.assertIn("Undo", shown)
        self.assertIn("archive_state.restore", shown)
        self.assertIn("10000", shown, "RFDS keeps a toast with an action 10 seconds")

        async def press(grants):
            async with testing.Harness(grants=grants) as h:
                await h.open_tab()
                await (await h.send(ArchiveState, "restore", key=7))
                return [o.kind for o in h.outcomes]

        self.assertEqual(asyncio.run(press(["lex_app.Order:restore"])), [])
        self.assertEqual(RESTORED, [7])
        self.assertEqual(asyncio.run(press([])), ["denied"], "the handler's requires= holds for the toast's press")
        self.assertEqual(RESTORED, [7])

    def test_02_1237_a_toast_button_that_cannot_work_is_refused(self):
        """
        Scenario 1.1237: ui.toast(action=) refuses what a toast cannot do
        Given: a link instead of a button, a button that opens a page, asks first, opens a dialog, or is hidden; a
               toast with both link= and action=
        When: each toast is made
        Then: each is refused, saying what to write
        """
        for action, words in ((ui.link("Open", href="https://example.com"), "takes a ui.button"),
                              (ui.button("Open", to=history_page), "to open a page write link="),
                              (ui.button("Undo", ArchiveState.restore, 7, confirm="Restore it?"), "asks nothing first"),
                              (ui.button("Edit", opens=ui.dialog("About", ui.text("x"))), "to open a page write link="),
                              (ui.button("Undo", ArchiveState.restore, 7, visible=False), "always shown")):
            with self.subTest(words=words):
                with self.assertRaises((TypeError, ValueError)) as caught:
                    ui.toast("Moved.", action=action)
                self.assertIn(words, str(caught.exception))
        with self.assertRaises(ValueError) as both:
            ui.toast("Moved.", link=ui.link("Open", href="https://example.com"),
                     action=ui.button("Undo", ArchiveState.restore, 7))
        self.assertIn("link= or action=", str(both.exception))
