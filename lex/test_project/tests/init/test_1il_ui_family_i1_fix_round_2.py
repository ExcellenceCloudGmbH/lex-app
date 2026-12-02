"""lex.ui family I1, fix round 2: a follow-up dialog's values are the server's through every door.

Intent: a dialog a handler opens with ``ui.open_dialog`` acts on values only the server holds. A button of another
page that opens the same dialog must not let a browser pick them; a live handler in a dialog runs only for the dialog
open in the tab, with the values the server holds for it; the values never show in the page while the submit runs;
and a follow-up left for one person never opens for another. A regression builds a check-less follow-up dialog behind
a button whose values come from the page, opens it with values a browser picked, runs a dialog's live handler with a
key the browser sent or after the dialog closed, shows the follow-up's value in ``ui_running``, or opens a follow-up
left for someone else.
Cluster 1il -- scenarios 1.1844-1.1848. Type: I (U for the build refusals).
Covers: lex/lex_app/reflex/ui/pages/dialogs.py (opened, follow_up, pinned, _BUTTONS, _PINNED),
lex/lex_app/reflex/ui/state.py (ui_dialog, _ui_opening, _ui_dialog_for, ui_dialog_next), lex/lex_app/reflex/ui/forms.py
(receive: live_dialog, dialog_values; the argument key of a guarded submit), lex/lex_app/reflex/ui/pages/forms.py
(live_of), lex/lex_app/reflex/ui/handlers.py (_shown).
Run: python -m lex pytest lex/test_project/tests/init/test_1il_ui_family_i1_fix_round_2.py -v
"""

from __future__ import annotations

import asyncio
import json
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import context as real_context
from lex.lex_app.reflex.ui import handlers, private, review, testing, workspace
from lex.lex_app.reflex.ui.pages import dialogs
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

DONE: list = []
SEEN: list = []


def _session(steps_of, route, user="anna"):
    async def scenario():
        async with testing.Harness(user=user, token="tab1") as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route)).wait_all()
            return await steps_of(h)

    return asyncio.run(scenario())


def _ids(declared, follow: bool) -> list:
    return [ident for ident, one in dialogs._OPENED.items() if one is declared and dialogs.follow_only(ident) == follow]


class IlDesk(ui.State):
    picked: str = "k-1"

    @ui.action
    def open_first(self):
        return ui.open_dialog(FIRST, "k-1")

    @ui.action
    def open_second(self):
        return ui.open_dialog(SECOND, "k-1")

    @ui.action
    def open_pinned(self):
        return ui.open_dialog(PINNED, "k-1")

    @ui.action
    def open_checked(self):
        return ui.open_dialog(CHECKED, "k-1")

    @ui.action
    def open_secret(self):
        return ui.open_dialog(SECRET, "secret-run-7")

    @ui.action
    def open_owned(self):
        return ui.open_dialog(OWNED, "k-owned")

    @ui.action
    def first(self, key, values):
        DONE.append(("first", key))

    @ui.action
    def second(self, key, values):
        DONE.append(("second", key))

    @ui.action
    def pin(self, key, values):
        DONE.append(("pin", key, dict(values)))

    @ui.action
    def may(self, key):
        return None

    @ui.action
    def checked(self, key, values):
        DONE.append(("checked", key))

    @ui.action
    def secret(self, key, values):
        DONE.append(("secret", key))

    @ui.action
    def owned(self, key, values):
        DONE.append(("owned", key))


FIRST = ui.dialog("First note", fields=[ui.field("note")], submit=IlDesk.first)
SECOND = ui.dialog("Second note", fields=[ui.field("note")], submit=IlDesk.second)
PINNED = ui.dialog("Pinned note", fields=[ui.field("note")], submit=IlDesk.pin)
CHECKED = ui.dialog("Checked note", fields=[ui.field("note")], submit=IlDesk.checked, check=IlDesk.may)
SECRET = ui.dialog("Secret note", fields=[ui.field("note")], submit=IlDesk.secret)
OWNED = ui.dialog("Owned note", fields=[ui.field("note")], submit=IlDesk.owned)


def _overlay_page(route: str, *declared) -> None:
    ui.record(title="Overlays", sections=[ui.section("S", ui.text("A page holding follow-ups"))],
              overlays=list(declared)).build(Build(page=route.strip("/").replace("/", "_"), route=route))


def _button_page(route: str, button) -> None:
    ui.record(title="Buttons", sections=[ui.section("S", button)]).build(
        Build(page=route.strip("/").replace("/", "_"), route=route))


class IlLive(ui.State):
    classes: list[str] = []

    @ui.action
    def fund_changed(self, key, values):
        SEEN.append(("fund", key, values["fund"]))

    @ui.action
    def pick(self, key, values):
        DONE.append(("pick", key))


PICK = ui.dialog("Pick", fields=[ui.field("fund", options=["A", "B"], on_change=IlLive.fund_changed)],
                 submit=IlLive.pick)


class _Elsewhere:
    """lex-app's context as the handler's run sees it, with the run's person another than the tab's now."""

    def __getattr__(self, name):
        return getattr(real_context, name)

    @staticmethod
    def user_id_of(state):
        return "someone-else"


class TestCluster01il_FamilyI1FixRound2(SimpleTestCase):
    """Cluster 1il: lex.ui family I1, fix round 2."""

    def setUp(self):
        workspace.clear()
        private.clear()
        review.clear()
        DONE.clear()
        SEEN.clear()

    def test_01_1844_a_follow_up_without_check_behind_a_button_with_page_values_is_refused(self):
        """
        Scenario 1.1844: a check-less follow-up dialog may not be opened by a button whose values a browser picks
        Given: FIRST and SECOND, dialogs without check=, each listed in one page's overlays= and opened by another
               page's button that passes IlDesk.picked (a state value)
        When: FIRST's overlay page is built before its button's page; SECOND's button page before its overlay page
        Then: the second build of each is refused (PageError), naming check= and ui.open_dialog
        """
        _overlay_page("/t1il/first-overlay", FIRST)
        with self.assertRaisesRegex(PageError, r"check=[\s\S]*ui\.open_dialog"):
            _button_page("/t1il/first-button", ui.button("Note", IlDesk.picked, opens=FIRST))
        _button_page("/t1il/second-button", ui.button("Note", IlDesk.picked, opens=SECOND))
        with self.assertRaisesRegex(PageError, r"check=[\s\S]*ui\.open_dialog"):
            _overlay_page("/t1il/second-overlay", SECOND)

    def test_02_1845_a_button_may_open_a_follow_up_only_with_its_own_values(self):
        """
        Scenario 1.1845: a check-less follow-up opened by a button takes only the values written in the page; one with
        check= may take any, its check deciding
        Given: PINNED (no check) in overlays= and behind a button passing "k-3"; CHECKED (check=) in overlays= and
               behind a button passing a state value
        When: a browser opens PINNED's button dialog with "k-999", then with "k-3", and sends it
        Then: "k-999" opens nothing; "k-3" opens it and its submit receives "k-3"; CHECKED's pages both build
        """
        _overlay_page("/t1il/pinned-overlay", PINNED, CHECKED)
        _button_page("/t1il/pinned-button", ui.button("Note", "k-3", opens=PINNED))
        _button_page("/t1il/checked-button", ui.button("Note", IlDesk.picked, opens=CHECKED))
        [ident] = _ids(PINNED, follow=False)

        async def steps_of(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=["k-999"])).wait_all()
            forged = (await h.fields(State))["ui_asking"]
            await (await h.send(State, "ui_dialog", dialog=ident, args=["k-3"])).wait_all()
            opened = (await h.fields(State))["ui_asking"]
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"note": "x"})).wait_all()
            return forged, opened

        forged, opened = _session(steps_of, route="/t1il/pinned-button")
        self.assertEqual(forged, "", "values the browser picked open nothing")
        self.assertEqual(opened, ident)
        self.assertEqual(DONE, [("pin", "k-3", {"note": "x"})])

    def test_03_1846_a_dialogs_live_handler_runs_only_for_the_open_dialog_with_its_values(self):
        """
        Scenario 1.1846: a dialog's live handler sent straight is bound to the dialog open in the tab
        Given: PICK opened by a button passing 5; its fund field runs fund_changed(key, values)
        When: fund_changed is sent straight with key 999 while PICK is open for 5; then with 777 after it closed; then
              PICK opens again and another person signs in on the tab and sends it
        Then: the first runs with 5 (the server's value, never 999); the others run nothing
        """
        _button_page("/t1il/funds", ui.button("Pick", 5, opens=PICK))
        [ident] = _ids(PICK, follow=False)

        async def steps_of(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=[5])).wait_all()
            await (await h.send(IlLive, "fund_changed", key=999, values={"fund": "A"})).wait_all()
            await (await h.send(State, "ui_ask_close", open=False)).wait_all()
            await (await h.send(IlLive, "fund_changed", key=777, values={"fund": "A"})).wait_all()
            await (await h.send(State, "ui_dialog", dialog=ident, args=[5])).wait_all()
            h.sign_in("bob")
            await (await h.send(IlLive, "fund_changed", key=5, values={"fund": "B"})).wait_all()

        _session(steps_of, route="/t1il/funds")
        self.assertEqual(SEEN, [("fund", 5, "A")])

    def test_04_1847_a_follow_ups_value_never_shows_while_its_submit_runs(self):
        """
        Scenario 1.1847: the run of a follow-up's submit is shown without its values
        Given: SECRET (no check) in overlays=; open_secret returns ui.open_dialog(SECRET, "secret-run-7")
        When: the dialog opens and is sent
        Then: the submit ran with "secret-run-7"; no update the browser was sent holds it (ui_running included)
        """
        _overlay_page("/t1il/secret", SECRET)

        async def steps_of(h):
            h.updates.clear()
            await (await h.send(IlDesk, "open_secret")).wait_all()
            ident = (await h.fields(State))["ui_asking"]
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"note": "x"})).wait_all()
            return [dict(one) for one in h.updates]

        updates = _session(steps_of, route="/t1il/secret")
        self.assertEqual(DONE, [("secret", "secret-run-7")])
        self.assertTrue(any("ui_running" in one for one in updates), "the run was shown")
        self.assertNotIn("secret-run-7", json.dumps(updates, default=str))

    def test_05_1848_a_follow_up_left_for_one_person_never_opens_for_another(self):
        """
        Scenario 1.1848: the pending follow-up is bound to the person its handler ran for
        Given: OWNED in overlays=; open_owned returns ui.open_dialog(OWNED, "k-owned")
        When: the handler's run is another person's than the tab's when the follow-up is taken back (the tab changed
              hands in between); then the tab's own person presses it
        Then: the first opens nothing; the second opens OWNED
        """
        _overlay_page("/t1il/owned", OWNED)

        async def steps_of(h):
            with mock.patch.object(handlers, "context", _Elsewhere()):
                await (await h.send(IlDesk, "open_owned")).wait_all()
            other = (await h.fields(State))["ui_asking"]
            await (await h.send(IlDesk, "open_owned")).wait_all()
            return other, (await h.fields(State))["ui_asking"]

        other, own = _session(steps_of, route="/t1il/owned")
        self.assertEqual(other, "", "left for someone else: nothing opens")
        self.assertEqual(own, _ids(OWNED, follow=True)[0])
