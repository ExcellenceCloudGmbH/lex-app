"""lex.ui batch R, review of part 1 (review-R.md): a shared job's ignored send says why, a kept-open job's dismissal
never runs beside its write, and the docs say where a dialog's name reaches and what an empty table reads.

Intent: a send of a ``stays_open=True`` dialog that runs nothing because the same job is still running (for another
dialog sharing it) must say so, not be silently dropped (R-2). A ``stays_open=True`` dialog's ``@ui.job`` submit
must be covered by batch Q's sending mark: a dismissal between its send and its run never runs ``on_dismiss=`` while
the job goes on to write (R-3). The docs must say that a dialog without ``check=`` names itself to its submit's event
sent on its own -- never another dialog (R-1) -- and that an empty table with a ``hidden=`` switch reads its rows
handler a second time (R-4).

Data in these tests is invented (rooms, bookings). Cluster 1jc -- scenarios 1.2171-1.2174. Type: U.
Covers: lex/lex_app/reflex/ui/state.py (``ui_dialog_submit``, ``_ui_arm_run``), lex/lex_app/reflex/ui/review.py
(``mark_sending``, ``end_sending``), lex/lex_app/reflex/ui/pages/dialogs.py (``dialog`` docstring),
docs_site/content/let-people-act/dialogs.md, docs_site/content/show-your-data/tables.md.
Run: python -m lex pytest lex/test_project/tests/init/test_1jc_ui_batch_r_review.py -v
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
from lex.lex_app.reflex.ui import private, results, review, testing, workspace
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SEEN: list = []
GATE = threading.Event()
PLAN = ui.workspace("plan-1jc-r")
ROOT = Path(__file__).resolve().parents[4]


def _idents(component) -> list:
    return list(dict.fromkeys(re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', str(component))))


def _page(route, *parts):
    return ui.record(title="Rooms", sections=[ui.section("Rooms", *parts)]).build(
        Build(page=route.strip("/").replace("/", "_"), route=route))


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


async def _until(what, test, seconds: float = 5.0):
    deadline = time.monotonic() + seconds
    while not await test():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} never happened")
        await asyncio.sleep(0.01)


class JcRooms(ui.State):
    """Bookings moved by one slow job, from two dialogs of one shape; a room held while a dialog is open."""

    @ui.action
    def may_move(self, key: str):
        pass

    @ui.job(words="Moving the booking")
    def move(self, key: str, values):
        GATE.wait(10)
        SEEN.append(("moved", key, self.dialog_name))

    @ui.job(workspace=PLAN, claim="plan")
    def tidy(self):
        GATE.wait(10)
        yield

    @ui.job(workspace=PLAN, claim="plan", wait=10)
    def move_held(self, key: str, values):
        SEEN.append(("held moved", key))

    @ui.action
    def drop_hold(self):
        SEEN.append("dropped")


EARLIER = ui.dialog("Move earlier", fields=[ui.field("room")], submit=JcRooms.move, check=JcRooms.may_move,
                    stays_open=True, name="earlier")
LATER = ui.dialog("Move later", fields=[ui.field("room")], submit=JcRooms.move, check=JcRooms.may_move,
                  stays_open=True, name="later")
HELD = ui.dialog("Move the held booking", fields=[ui.field("room")], submit=JcRooms.move_held,
                 check=JcRooms.may_move, on_dismiss=JcRooms.drop_hold, stays_open=True)


class TestCluster01jc_ReviewR(SimpleTestCase):
    """1.2171-1.2172: a shared job's ignored send says why; a kept-open job's dismissal never runs beside its write."""

    def setUp(self) -> None:
        SEEN.clear()
        GATE.clear()
        workspace.clear()
        private.clear()
        self.addCleanup(GATE.set)

    def test_1_2171_a_send_ignored_while_the_shared_job_runs_says_why(self) -> None:
        """
        Scenario 1.2171: two stays_open=True dialogs sharing one @ui.job submit
        Given: "Move earlier" and "Move later", both submitting JcRooms.move, held at a gate
        When:  "Move earlier" is sent; while its job runs, it is closed, "Move later" is opened and sent
        Then:  the second send runs nothing and a toast says the job is running; the first ends once
        """
        route = "/t1jc/rooms"
        idents = _idents(_page(route, ui.button("Earlier", "b-1", opens=EARLIER),
                               ui.button("Later", "b-2", opens=LATER)))
        self.assertEqual(len(idents), 2)

        async def scenario():
            async with testing.Harness(user="sam", token="tab-jc-shared") as h:
                await h.open_tab(route)
                await (await h.send(State, "ui_open", page=route)).wait_all()
                await (await h.send(State, "ui_dialog", dialog=idents[0], args=["b-1"])).wait_all()
                first = await h.send(State, "ui_dialog_submit", dialog=idents[0], values={"room": "Room 2"})

                async def runs():
                    return bool((await h.fields(JcRooms))["ui_running"].get("JcRooms.move"))

                await _until("the first move running", runs)
                await (await h.send(State, "ui_ask_close", open=False)).wait_all()
                await (await h.send(State, "ui_dialog", dialog=idents[1], args=["b-2"])).wait_all()
                await (await h.send(State, "ui_dialog_submit", dialog=idents[1], values={"room": "Room 3"})).wait_all()
                toasts = list(_toasts(h))
                GATE.set()
                await first.wait_all()

                async def ended():
                    return not await runs()

                await _until("the first move's end", ended)
                await asyncio.sleep(0.2)
                return toasts

        toasts = asyncio.run(scenario())
        self.assertTrue(any("Moving the booking is running" in str(one) for one in toasts), toasts)
        self.assertEqual(SEEN, [("moved", "b-1", "earlier")])

    def test_1_2172_a_kept_open_jobs_dismissal_on_its_way_skips_on_dismiss(self) -> None:
        """
        Scenario 1.2172: ui.dialog(submit=<a @ui.job>, check=, on_dismiss=, stays_open=True) dismissed between the
        send and the run
        Given: a kept-open dialog whose job waits for the plan's claim (another job holds it)
        When:  the dialog is sent, the job has spent its key and waits; Escape dismisses the dialog; the claim is free
        Then:  on_dismiss= never runs, and the booking is moved exactly once
        """
        route = "/t1jc/held"
        ident = _idents(_page(route, ui.button("Move", "b-7", opens=HELD)))[0]
        job = f"{JcRooms.__module__}.JcRooms.move_held"

        async def scenario():
            async with testing.Harness(user="sam", token="tab-jc-held") as h:
                await h.open_tab(route)
                await (await h.send(State, "ui_open", page=route)).wait_all()
                holding = await h.send(JcRooms, "tidy")

                async def tidy_runs():
                    return bool((await h.fields(JcRooms))["ui_running"].get("JcRooms.tidy"))

                await _until("tidy holding the plan", tidy_runs)
                await (await h.send(State, "ui_dialog", dialog=ident, args=["b-7"])).wait_all()
                sending = await h.send(State, "ui_dialog_submit", dialog=ident, values={"room": "Room 4"})

                async def spent():
                    with review._LOCK:
                        return any(held.job == job and held.state == "spent" for held in review._KEYS.values())

                await _until("the move spending its key", spent)
                self.assertFalse((await h.fields(JcRooms))["ui_running"].get("JcRooms.move_held"),
                                 "the move is not marked running yet: this is the window")
                await (await h.send(State, "ui_ask_close", open=False)).wait_all()
                GATE.set()
                await holding
                await sending.wait_all()

                async def moved():
                    return ("held moved", "b-7") in SEEN

                await _until("the move", moved)
                await asyncio.sleep(0.2)

        asyncio.run(scenario())
        self.assertEqual(SEEN.count(("held moved", "b-7")), 1, SEEN)
        self.assertNotIn("dropped", SEEN, f"a dismissal ran beside the write: {SEEN}")


class TestCluster01jc_ReviewRDocs(SimpleTestCase):
    """1.2173-1.2174: the docs say where a dialog's name reaches and that an empty table reads twice."""

    def test_1_2173_the_docs_say_a_checkless_dialog_names_itself_to_its_submit_sent_on_its_own(self) -> None:
        """
        Scenario 1.2173: dialogs.md and ui.dialog's docstring on self.dialog_name
        Given: the docs
        When:  they are read
        Then:  they say that for a dialog without check= the name reaches its submit's event sent on its own while
               that dialog is open, and never another dialog's name
        """
        from lex.lex_app.reflex.ui.pages import dialogs as dialog_pages

        page = " ".join((ROOT / "docs_site/content/let-people-act/dialogs.md").read_text(encoding="utf-8").split())
        doc = " ".join((dialog_pages.dialog.__doc__ or "").split())
        for text in (page, doc):
            self.assertIn("sent on its own", text)
            self.assertIn("never another dialog's", text)

    def test_1_2174_the_tables_page_says_an_empty_table_reads_twice(self) -> None:
        """
        Scenario 1.2174: tables.md on hidden=
        Given: the tables page
        When:  it is read
        Then:  it says that an empty table with a hidden= switch reads its rows handler a second time
        """
        page = " ".join((ROOT / "docs_site/content/show-your-data/tables.md").read_text(encoding="utf-8").split())
        self.assertIn("reads its rows handler a second time", page)
