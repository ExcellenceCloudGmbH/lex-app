"""lex.ui batch Q, review round 2: a held-back submit held back on every path, a dismissal that never follows a write.

Intent: a dialog's ``disabled=`` is a promise the server keeps -- its submit must not run while the state holds the
condition, however the submit is reached, its event sent straight included. A dialog's ``on_dismiss=`` releases what
the opening held, so it must never run after the write: a dismissal ends a send that has not started, and skips the
release while the send runs. A process that cannot judge a view must refuse writes and keep the view's record. A
removed row's number given to a new row starts with no problem and no old digest. A dialog's check runs as a read
while viewing only in that role, never pressed on a page.

Data in these tests is invented (rooms, notes, people). Cluster 1ja -- scenarios 1.2149-1.2154. Type: U.
Covers: lex/lex_app/reflex/ui/handlers.py (``_held_back``, ``_AS_CHECK``), lex/lex_app/reflex/ui/pages/dialogs.py
(``held_back``, ``reads``, on_dismiss= needs a keyed submit), lex/lex_app/reflex/ui/state.py (``_ui_dismissed``,
``ui_row_removed``), lex/lex_app/reflex/ui/viewing.py (no declaration), lex/lex_app/reflex/ui/pages/forms.py.
Run: python -m lex pytest lex/test_project/tests/init/test_1ja_ui_batch_q_review_2.py -v
"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

import pytest
from django.test import SimpleTestCase
from reflex.compiler.compiler import compile_page

from lex import ui
from lex.lex_app.reflex.ui import results, testing
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SEEN: list = []
SUPPORT = {"realm_access": {"roles": ["support"]}}


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


def _ident(component) -> str:
    return re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', str(component))[0]


def _session(steps, route, token, **extra):
    async def scenario():
        async with testing.Harness(user="sam", token=token, **extra) as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route)).wait_all()
            return await steps(h)

    return asyncio.run(scenario())


class JdRooms(ui.State):
    """Bookings moved between rooms; the plan may be locked; a room is held while its dialog is open."""

    locked: bool = False

    @ui.action
    def may_move(self, key: str):
        SEEN.append(("check", key))

    @ui.action
    def move(self, key: str, values):
        SEEN.append(("moved", key))

    @ui.action
    def move_held(self, key: str, values):
        SEEN.append(("moved", key))

    @ui.action
    def move_bare(self, key: str, values):
        SEEN.append(("moved", key))

    @ui.action
    def rename_it(self, key: str, values):
        SEEN.append(("renamed", key))

    @ui.job
    def move_later(self, key: str, values):
        SEEN.append(("moved later", key))

    @ui.action
    def drop_hold(self):
        SEEN.append("dropped")

    @ui.action
    def lock(self):
        self.locked = True

    @ui.action(while_viewing=True)
    def view_as(self, who: str):
        ui.view_as.begin(self, ui.Person(who, "Anna Berg"))

    @ui.action
    def rename(self):
        SEEN.append("rename")


PLAIN = ui.dialog("Move the booking", fields=[ui.field("room")], submit=JdRooms.move,
                  disabled=(JdRooms.locked, "The plan is locked by someone else."))
LATER = ui.dialog("Move it later", fields=[ui.field("room")], submit=JdRooms.move_later,
                  disabled=(JdRooms.locked, "The plan is locked by someone else."))
HELD = ui.dialog("Move the held booking", fields=[ui.field("room")], submit=JdRooms.move_held,
                 check=JdRooms.may_move, on_dismiss=JdRooms.drop_hold)
CHECKED = ui.dialog("Rename the booking", fields=[ui.field("name")], submit=JdRooms.rename_it, check=JdRooms.may_move)


def _page(route, *parts):
    return ui.record(title="Rooms", sections=[ui.section("Rooms", *parts)]).build(
        Build(page=route.strip("/").replace("/", "_"), route=route))


class TestCluster01ja_ReviewRound2(SimpleTestCase):
    """1.2149-1.2153: disabled= on every path; a dismissal never after a write; no declaration; reused rows; checks."""

    def setUp(self) -> None:
        SEEN.clear()

    def test_1_2149_a_held_back_submit_sent_straight_runs_nothing(self) -> None:
        """
        Scenario 1.2149: ui.dialog(disabled=...) without check=, its submit's event sent straight (the reviewer's probe)
        Given: a plain dialog and a job's dialog held back while the plan is locked
        When:  the plan is locked; the submit action and the submit job are sent straight with their values
        Then:  neither runs; each is refused in the reason's words
        """
        _page("/t1jd/plain", ui.button("Move", "b-1", opens=PLAIN), ui.button("Later", "b-2", opens=LATER))

        async def steps(h):
            await (await h.send(JdRooms, "lock")).wait_all()
            await (await h.send(JdRooms, "move", key="b-1", values={"room": "Room 9"})).wait_all()
            await (await h.send(JdRooms, "move_later", key="b-2", values={"room": "Room 9"})).wait_all()
            return _toasts(h)

        toasts = _session(steps, "/t1jd/plain", "tab-jd-plain")
        self.assertEqual(SEEN, [])
        self.assertEqual(toasts.count("The plan is locked by someone else."), 2, toasts)

    def test_1_2150_a_dismissal_never_follows_a_write(self) -> None:
        """
        Scenario 1.2150: ui.dialog(on_dismiss=...) dismissed while its send is on its way (the reviewer's race)
        Given: a dialog that holds a booking while open, keyed by its check
        When:  it is sent and, before the submit has run, dismissed (Escape); an on_dismiss= dialog without check= is
               built
        Then:  never both: the dismissal ended the send (nothing moved, the hold dropped) or the write ran (no drop);
               the dialog without check= is refused at build
        """
        ident = _ident(_page("/t1jd/held", ui.button("Move", "b-5", opens=HELD)))

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=["b-5"])).wait_all()
            sending = await h.send(State, "ui_dialog_submit", dialog=ident, values={"room": "Room 2"})
            closing = await h.send(State, "ui_ask_close", open=False)
            await sending.wait_all()
            await closing.wait_all()
            await asyncio.sleep(0.2)

        _session(steps, "/t1jd/held", "tab-jd-race")
        moved, dropped = ("moved", "b-5") in SEEN, "dropped" in SEEN
        self.assertTrue(moved or dropped, SEEN)
        self.assertFalse(moved and dropped, f"a dismissal followed the write: {SEEN}")
        bare = ui.dialog("Hold", fields=[ui.field("room")], submit=JdRooms.move_bare, on_dismiss=JdRooms.drop_hold)
        with self.assertRaisesRegex(PageError, "on_dismiss="):
            _page("/t1jd/bare", ui.button("Hold", "b-6", opens=bare))

    def test_1_2151_a_process_without_the_declaration_keeps_a_view_and_refuses_writes(self) -> None:
        """
        Scenario 1.2151: a view record met where ui.view_as is not declared
        Given: no declaration in this process; the tab's record says sam views the app as anna
        When:  a write is pressed; the page opens again
        Then:  the write is refused ("cannot be checked") and does not run; the record is kept; the banner still says
               the view
        """
        async def steps(h):
            await h.set_fields(State, _ui_view={"owner": "sam", "binding": "", "id": "anna", "name": "Anna Berg",
                                                "username": "", "email": "", "began": 1.0, "used": 1.0})
            await (await h.send(JdRooms, "rename")).wait_all()
            await (await h.send(State, "ui_open", page="/t1jd/plain")).wait_all()
            state = await h._state(State)
            return _toasts(h), dict(state._ui_view), state.ui_viewing

        toasts, record, shown = _session(steps, "/t1jd/plain", "tab-jd-nodecl")
        self.assertNotIn("rename", SEEN)
        self.assertTrue(any("cannot be checked" in one for one in toasts), toasts)
        self.assertEqual(record.get("id"), "anna", "the record is kept, never cleared")
        self.assertEqual(shown, "Anna Berg")

    def test_1_2152_a_removed_rows_number_starts_clean(self) -> None:
        """
        Scenario 1.2152: State.ui_row_removed, wired to a repeat's Remove
        Given: a form whose row 2 has a problem and a live digest, and row 0 too
        When:  the compiled Remove is read; row 2 is removed
        Then:  Remove tells the server; row 2's problem and digest are gone, row 0's stay
        """
        class JdLines(ui.State):
            @ui.action
            def save(self, values):
                pass

        form = ui.form(title="Lines", submit=JdLines.save, fields=[ui.repeat("items", [ui.field("topic")], max=5)])
        _, code = compile_page("/t1jd/lines", form.build(Build(page="t1jd_lines", route="/t1jd/lines")))
        self.assertIn("ui_row_removed", code)
        from lex.lex_app.reflex.ui import forms

        ident = forms.ident(JdLines.save)

        async def steps(h):
            await h.set_fields(State, ui_invalid={"JdLines.save|items.2.topic": "Enter a value.",
                                                  "JdLines.save|items.0.topic": "Enter a value."},
                               _ui_live_seen={ident: {"items.2.topic": "a", "items.0.topic": "b"}})
            await (await h.send(State, "ui_row_removed", key="JdLines.save", form=ident, rows="items",
                                number=2)).wait_all()
            state = await h._state(State)
            return dict(state.ui_invalid), dict(state._ui_live_seen)

        invalid, seen = _session(steps, "/t1jd/lines", "tab-jd-rows")
        self.assertEqual(list(invalid), ["JdLines.save|items.0.topic"])
        self.assertEqual(seen[ident], {"items.0.topic": "b"})

    def test_1_2153_a_dialogs_check_is_a_read_only_as_the_check(self) -> None:
        """
        Scenario 1.2153: the same action as a dialog's check= and pressed on a page, while viewing
        Given: sam (support) views the app as anna; a dialog whose check is JdRooms.may_move
        When:  the dialog opens (its check runs); the check's action is pressed straight as a page button would
        Then:  as the check it runs; pressed on the page it is refused as any write while viewing
        """
        from lex.lex_app.reflex.ui import viewing

        ui.view_as(may=lambda user, person: "support" in user.roles)
        self.addCleanup(viewing.forget)
        ident = _ident(_page("/t1jd/checked", ui.button("Rename", "b-8", opens=CHECKED)))

        async def steps(h):
            await (await h.send(JdRooms, "view_as", who="anna")).wait_all()
            await (await h.send(State, "ui_dialog", dialog=ident, args=["b-8"])).wait_all()
            as_check = list(SEEN)
            await (await h.send(JdRooms, "may_move", key="b-9")).wait_all()
            return as_check, _toasts(h)

        as_check, toasts = _session(steps, "/t1jd/checked", "tab-jd-check", claims=SUPPORT)
        self.assertIn(("check", "b-8"), as_check)
        self.assertNotIn(("check", "b-9"), SEEN)
        self.assertTrue(any("nothing can be changed" in one for one in toasts), toasts)


class TestCluster01ja_ReviewRound2Docs(SimpleTestCase):
    """1.2154: the docs say exactly when on_dismiss= runs, and that a check is a read only as the check."""

    def test_1_2154_the_docs_say_when_a_dismissal_runs(self) -> None:
        """
        Scenario 1.2154: dialogs.md and navigation.md
        Given: the docs
        When:  they are read
        Then:  dialogs.md says a dismissal ends a send that has not started, skips the handler while the send runs,
               needs check=, and that disabled= is read wherever the submit is reached; navigation.md says a check
               is a read only as the check
        """
        root = Path(__file__).resolve().parents[4]
        dialogs = (root / "docs_site" / "content" / "let-people-act" / "dialogs.md").read_text()
        for words in ("ends a send that has not started", "while the send runs", "needs `check=`",
                      "event sent straight"):
            self.assertIn(words, dialogs)
        navigation = (root / "docs_site" / "content" / "make-it-your-app" / "navigation.md").read_text()
        self.assertIn("only as the check", navigation)
