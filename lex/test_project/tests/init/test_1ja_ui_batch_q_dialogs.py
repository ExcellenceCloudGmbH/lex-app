"""lex.ui batch Q, dialogs: a once=True job's refusal in place, a submit disabled by the state, Cancel's words, a dismiss.

Intent: a ``once=True`` dialog keeps what happened to its one write; a refusal of its ``@ui.job`` submit is what
happened, so it must stand in the dialog as its refusal -- never a toast followed by "Done.". A dialog's submit must be
able to wait on a condition the server holds (a plan locked by another person), greyed in the page and refused on the
server; its Cancel must be able to say what leaving means ("Keep editing"); and a dialog that holds something for its
opening (a reservation, a lock) must be able to drop it whenever it is dismissed -- Cancel, its X, Escape, the page
left -- never after a successful send.

Data in these tests is invented (rooms, plans). Cluster 1ja -- scenarios 1.2144-1.2148. Type: U (Reflex's own event
processor through ui.testing; parts built).
Covers: lex/lex_app/reflex/ui/handlers.py (a once=True job's refusal), lex/lex_app/reflex/ui/pages/dialogs.py
(``disabled=``, ``cancel_label=``, ``on_dismiss=``), lex/lex_app/reflex/ui/state.py (``ui_dialog_submit``,
``ui_ask_close``, ``ui_open``), docs_site/content/let-people-act/dialogs.md.
Run: python -m lex pytest lex/test_project/tests/init/test_1ja_ui_batch_q_dialogs.py -v
"""

from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import results, testing
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SEEN: list = []


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


def _page(route: str, *parts):
    return ui.record(title="Rooms", sections=[ui.section("Rooms", *parts)]).build(
        Build(page=route.strip("/").replace("/", "_"), route=route))


def _ident(text: str) -> str:
    found = re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', text)
    assert found, "a button opens the dialog through State.ui_dialog"
    return found[0]


def _session(steps, route, token):
    async def scenario():
        async with testing.Harness(user="anna", token=token) as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route)).wait_all()
            return await steps(h)

    return asyncio.run(scenario())


async def _until(h, test, seconds: float = 5.0) -> None:
    deadline = time.monotonic() + seconds
    while not test(await h._state(State)) and time.monotonic() < deadline:
        await asyncio.sleep(0.02)


class JcRooms(ui.State):
    """A room booked for an event: once, by a job; the plan may be locked by someone else."""

    locked: bool = False

    @ui.action
    def may_book(self, key: str):
        SEEN.append(("check", key))

    @ui.job
    def book(self, key: str, values):
        raise ui.Refuse("Room 4 was taken meanwhile.")

    @ui.action
    def move(self, key: str, values):
        SEEN.append(("moved", key))

    @ui.action
    def dropped(self):
        SEEN.append("dropped")

    @ui.job
    def slow_drop(self):
        pass

    @ui.action
    def lock(self):
        self.locked = True

    @ui.action
    def unlock(self):
        self.locked = False


BOOK = ui.dialog("Book the room", fields=[ui.field("note")], submit=JcRooms.book, check=JcRooms.may_book,
                 once=True)
MOVE = ui.dialog("Move the booking", fields=[ui.field("room")], submit=JcRooms.move, check=JcRooms.may_book,
                 disabled=(JcRooms.locked, "The plan is locked by someone else."), cancel_label="Keep editing",
                 on_dismiss=JcRooms.dropped)


class TestCluster01ja_OnceRefusal(SimpleTestCase):
    """1.2144: a once=True dialog's job submit that refuses shows the refusal in the dialog (BUG-O1)."""

    def setUp(self) -> None:
        SEEN.clear()

    def test_1_2144_a_once_jobs_refusal_stands_in_the_dialog(self) -> None:
        """
        Scenario 1.2144: ui.dialog(once=True) whose @ui.job submit raises ui.Refuse
        Given: a booking dialog written once by a job
        When:  it opens and is sent; the job refuses
        Then:  the dialog stays written, with the refusal in its own words as its refusal; no toast says it; nothing
               says "Done."
        """
        ident = _ident(_text(_page("/t1jc/book", ui.button("Book", "r-4", opens=BOOK))))

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=["r-4"])).wait_all()
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"note": "Morning"})).wait_all()
            await _until(h, lambda s: dict(s.ui_refused).get("JcRooms.book"))
            held = await h._state(State)
            return held.ui_dialog_written, dict(held.ui_refused).get("JcRooms.book", {}), _toasts(h)

        written, refused, toasts = _session(steps, "/t1jc/book", "tab-jc-book")
        self.assertEqual(written, ident, "the dialog keeps what happened")
        self.assertEqual(refused.get("message"), "Room 4 was taken meanwhile.")
        self.assertNotIn("Room 4 was taken meanwhile.", toasts)


class TestCluster01ja_DialogControls(SimpleTestCase):
    """1.2145-1.2147: a submit disabled by the state, Cancel's words, a handler run when the dialog is dismissed."""

    def setUp(self) -> None:
        SEEN.clear()

    def test_1_2145_a_submit_waits_on_a_state_condition_on_the_server_too(self) -> None:
        """
        Scenario 1.2145: ui.dialog(disabled=(State.flag, "reason"))
        Given: a dialog whose submit waits while the plan is locked
        When:  it is built; it is sent while locked, then unlocked; disabled= is declared wrongly
        Then:  the page greys the submit with the reason; the locked send is refused in the reason's words and
               nothing moves; the unlocked send moves once; a wrong disabled= is a TypeError
        """
        text = _text(_page("/t1jc/move", ui.button("Move", "b-7", opens=MOVE)))
        self.assertIn("The plan is locked by someone else.", text)
        self.assertIn("jc_rooms.locked", text)
        ident = _ident(text)

        async def steps(h):
            await (await h.send(JcRooms, "lock")).wait_all()
            await (await h.send(State, "ui_dialog", dialog=ident, args=["b-7"])).wait_all()
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"room": "Room 9"})).wait_all()
            locked = (list(SEEN), _toasts(h))
            await (await h.send(JcRooms, "unlock")).wait_all()
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"room": "Room 9"})).wait_all()
            return locked

        locked = _session(steps, "/t1jc/move", "tab-jc-move")
        self.assertNotIn(("moved", "b-7"), locked[0])
        self.assertIn("The plan is locked by someone else.", locked[1])
        self.assertEqual(SEEN.count(("moved", "b-7")), 1)
        for wrong in (True, (JcRooms.locked,), ("locked", "reason"), (JcRooms.locked, "")):
            with self.assertRaises(TypeError):
                ui.dialog("Move", fields=[ui.field("room")], submit=JcRooms.move, disabled=wrong)

    def test_1_2146_cancel_says_its_own_words(self) -> None:
        """
        Scenario 1.2146: ui.dialog(cancel_label="Keep editing")
        Given: the move dialog with cancel_label=
        When:  it is built; cancel_label= is declared empty
        Then:  its Cancel says "Keep editing"; an empty one is a TypeError
        """
        text = _text(_page("/t1jc/move2", ui.button("Move", "b-8", opens=MOVE)))
        self.assertIn('rfdsI18n.t("Keep editing", "Keep editing"', text)
        self.assertNotIn('rfdsI18n.t("Cancel", "Cancel"', text)
        with self.assertRaises(TypeError):
            ui.dialog("Move", fields=[ui.field("room")], submit=JcRooms.move, cancel_label="")

    def test_1_2147_a_dismissed_dialog_runs_its_handler(self) -> None:
        """
        Scenario 1.2147: ui.dialog(on_dismiss=State.dropped)
        Given: the move dialog, which drops what it held when dismissed
        When:  it opens and is dismissed (Cancel, the X, Escape); it opens and the page is left; it opens and is sent;
               on_dismiss= is declared as a job, or taking values
        Then:  dismissed and left, the handler runs once each; sent with success it does not run; the wrong
               declarations are TypeErrors
        """
        ident = _ident(_text(_page("/t1jc/move3", ui.button("Move", "b-9", opens=MOVE))))

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=["b-9"])).wait_all()
            await (await h.send(State, "ui_ask_close", open=False)).wait_all()
            dismissed = SEEN.count("dropped")
            await (await h.send(State, "ui_dialog", dialog=ident, args=["b-9"])).wait_all()
            await h.open_tab("/t1jc/elsewhere")
            await (await h.send(State, "ui_open", page="/t1jc/elsewhere")).wait_all()
            left = SEEN.count("dropped")
            await h.open_tab("/t1jc/move3")
            await (await h.send(State, "ui_open", page="/t1jc/move3")).wait_all()
            await (await h.send(State, "ui_dialog", dialog=ident, args=["b-9"])).wait_all()
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"room": "Room 2"})).wait_all()
            await (await h.send(State, "ui_ask_close", open=False)).wait_all()
            return dismissed, left, SEEN.count("dropped")

        dismissed, left, after_send = _session(steps, "/t1jc/move3", "tab-jc-dismiss")
        self.assertEqual(dismissed, 1)
        self.assertEqual(left, 2, "leaving the page dismisses it too")
        self.assertEqual(after_send, 2, "a dialog sent with success is not dismissed")
        self.assertIn(("moved", "b-9"), SEEN)
        with self.assertRaises(TypeError):
            ui.dialog("Move", fields=[ui.field("room")], submit=JcRooms.move, on_dismiss=JcRooms.slow_drop)
        with self.assertRaises(TypeError):
            ui.dialog("Move", fields=[ui.field("room")], submit=JcRooms.move, on_dismiss=JcRooms.may_book)


class TestCluster01ja_DialogDocs(SimpleTestCase):
    """1.2148: the dialogs page names disabled=, cancel_label= and on_dismiss=, and a once=True job's refusal."""

    def test_1_2148_the_dialogs_page_names_the_new_arguments(self) -> None:
        """
        Scenario 1.2148: dialogs.md and lex.ui's docstring
        Given: the docs
        When:  they are read
        Then:  dialogs.md names disabled=, cancel_label=, on_dismiss= and where a once=True job's refusal stands;
               lex.ui names them too
        """
        root = Path(__file__).resolve().parents[4]
        page = (root / "docs_site" / "content" / "let-people-act" / "dialogs.md").read_text()
        for words in ("disabled=(", "cancel_label=", "on_dismiss=", "refusal stands in the dialog"):
            self.assertIn(words, page)
        lex_ui = (root / "lex" / "ui.py").read_text()
        for words in ("cancel_label=", "on_dismiss="):
            self.assertIn(words, lex_ui)
