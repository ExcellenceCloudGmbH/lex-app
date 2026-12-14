"""lex.ui batch Q, review round 3: a dismissal never follows a job's write, and the docs say where refusals reach.

Intent: a dialog's ``on_dismiss=`` releases what the opening held, so it must never run while the dialog's send is on
its way to a write. A ``@ui.job`` submit spends its key outside the tab's lock and is marked running only once it has
its place and claim; a dismissal arriving in between must find the send still going, skip the release, and the write
must happen exactly once. The docs must say that ``disabled=`` refuses its submit wherever that handler is used, and
that a view record kept by a process without the ``ui.view_as`` declaration refuses writes until ``end`` runs or the
state expires.

Data in these tests is invented (rooms, bookings, people). Cluster 1ja -- scenarios 1.2155-1.2156. Type: U.
Covers: lex/lex_app/reflex/ui/state.py (``ui_dialog_submit``, ``_ui_arm_run``, ``_ui_dismissed``),
lex/lex_app/reflex/ui/review.py (``mark_sending``, ``sending``, ``end_sending``), lex/lex_app/reflex/ui/handlers.py
(the job's start and end), docs_site/content/let-people-act/dialogs.md, docs_site/content/make-it-your-app/navigation.md.
Run: python -m lex pytest lex/test_project/tests/init/test_1ja_ui_batch_q_review_3.py -v
"""

from __future__ import annotations

import asyncio
import re
import threading
import time
from pathlib import Path

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, review, testing, workspace
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SEEN: list = []
#: Holds the plan's claim while it is set clear: the booking's move waits for it.
GATE = threading.Event()
PLAN = ui.workspace("plan-1ja-r3")


def _ident(component) -> str:
    return re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', str(component))[0]


class JeRooms(ui.State):
    """A booking moved by a job that shares the plan's claim; the room is held while the dialog is open."""

    @ui.action
    def may_move(self, key: str):
        SEEN.append(("check", key))

    @ui.job(workspace=PLAN, claim="plan")
    def tidy(self):
        GATE.wait(10)
        yield

    @ui.job(workspace=PLAN, claim="plan", wait=10)
    def move_later(self, key: str, values):
        SEEN.append(("moved", key))

    @ui.action
    def drop_hold(self):
        SEEN.append("dropped")


HELD_LATER = ui.dialog("Move the held booking later", fields=[ui.field("room")], submit=JeRooms.move_later,
                       check=JeRooms.may_move, on_dismiss=JeRooms.drop_hold)


def _page(route, *parts):
    return ui.record(title="Rooms", sections=[ui.section("Rooms", *parts)]).build(
        Build(page=route.strip("/").replace("/", "_"), route=route))


async def _until(what, test, seconds: float = 5.0):
    deadline = time.monotonic() + seconds
    while not await test():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} never happened")
        await asyncio.sleep(0.01)


class TestCluster01ja_ReviewRound3(SimpleTestCase):
    """1.2155: a dismissal between a job submit's send and its run never runs on_dismiss=."""

    def setUp(self) -> None:
        SEEN.clear()
        GATE.clear()
        workspace.clear()
        private.clear()
        self.addCleanup(GATE.set)

    def test_1_2155_a_dismissal_while_a_job_submit_is_on_its_way_skips_on_dismiss(self) -> None:
        """
        Scenario 1.2155: ui.dialog(submit=<a @ui.job>, check=, on_dismiss=) dismissed between the send and the run
        Given: a dialog whose submit is a job waiting for the plan's claim (another job holds it)
        When:  the dialog is sent, the job has spent its key and waits; then Escape dismisses the dialog; then the
               claim is free
        Then:  on_dismiss= never runs, and the booking is moved exactly once
        """
        ident = _ident(_page("/t1je/later", ui.button("Move later", "b-7", opens=HELD_LATER)))
        job = f"{JeRooms.__module__}.JeRooms.move_later"

        async def scenario():
            async with testing.Harness(user="sam", token="tab-je-race") as h:
                await h.open_tab("/t1je/later")
                await (await h.send(State, "ui_open", page="/t1je/later")).wait_all()
                holding = await h.send(JeRooms, "tidy")

                async def tidy_runs():
                    return bool((await h.fields(JeRooms))["ui_running"].get("JeRooms.tidy"))

                await _until("tidy holding the plan", tidy_runs)
                await (await h.send(State, "ui_dialog", dialog=ident, args=["b-7"])).wait_all()
                sending = await h.send(State, "ui_dialog_submit", dialog=ident, values={"room": "Room 4"})

                async def spent():               # the job has its key and now waits for the claim, not yet running
                    with review._LOCK:
                        return any(held.job == job and held.state == "spent" for held in review._KEYS.values())

                await _until("the move spending its key", spent)
                self.assertFalse((await h.fields(JeRooms))["ui_running"].get("JeRooms.move_later"),
                                 "the move is not marked running yet: this is the window")
                await (await h.send(State, "ui_ask_close", open=False)).wait_all()
                GATE.set()
                await holding
                await sending.wait_all()

                async def moved():
                    return ("moved", "b-7") in SEEN

                await _until("the move", moved)
                await asyncio.sleep(0.2)

        asyncio.run(scenario())
        self.assertEqual(SEEN.count(("moved", "b-7")), 1, SEEN)
        self.assertNotIn("dropped", SEEN, f"a dismissal ran beside the write: {SEEN}")


class TestCluster01ja_ReviewRound3Docs(SimpleTestCase):
    """1.2156: the docs say how far disabled= reaches and how a kept view record ends."""

    def test_1_2156_the_docs_say_where_disabled_reaches_and_how_a_kept_view_ends(self) -> None:
        """
        Scenario 1.2156: dialogs.md, navigation.md and the docstrings
        Given: the docs and lex.ui's docstrings
        When:  they are read
        Then:  dialogs.md and ui.dialog's docstring say disabled= refuses its submit wherever that handler is used,
               a form's submit elsewhere included; navigation.md and ui.view_as's docstring say a record kept by a
               process without the declaration refuses writes until end runs or the state expires
        """
        from lex.lex_app.reflex.ui import viewing
        from lex.lex_app.reflex.ui.pages import dialogs as dialog_pages

        root = Path(__file__).resolve().parents[4]
        dialogs = (root / "docs_site" / "content" / "let-people-act" / "dialogs.md").read_text()
        self.assertIn("wherever that handler is used", dialogs)
        self.assertIn("a form's submit elsewhere", dialogs)
        self.assertIn("wherever that handler is used", " ".join((dialog_pages.dialog.__doc__ or "").split()))
        navigation = (root / "docs_site" / "content" / "make-it-your-app" / "navigation.md").read_text()
        self.assertIn("until `end` runs or the state expires", navigation)
        self.assertIn("until end runs or the state expires", " ".join((viewing.view_as.__doc__ or "").split()))
