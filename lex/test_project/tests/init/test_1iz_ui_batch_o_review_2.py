"""lex.ui batch O, review round 2: a dead load ends the reading; a label shared with a disabled option is refused.

Intent: a dialog that reads with ``load=`` must not stay "Still checking." when its load's process is gone -- the
sweep that clears the dead run ends the reading too. Typed text equal to the label of a disabled option is refused
whatever the order of the rows, also when an enabled option has the same label (the safer reading).
Data is invented (rooms).
Cluster 1iz -- scenarios 1.2124-1.2125. Type: U.
Covers: lex/lex_app/reflex/ui/runs.py (sweep), lex/lex_app/reflex/ui/forms.py (read_ended, the disabled digests).
Run: python -m lex pytest lex/test_project/tests/init/test_1iz_ui_batch_o_review_2.py -v
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import runs, testing
from lex.lex_app.reflex.ui.pages import dialogs
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SAVED: list = []
ORDER: list = ["booked-first"]


class IzDead(ui.State):
    reached: list[str] = []

    @ui.action
    def may(self, key: str):
        return None

    @ui.job
    def reach(self, key: str):
        self.reached = [f"{key}/2"]

    @ui.action
    def write(self, key: str, values):
        SAVED.append(key)


DEAD = ui.dialog("Move them?", ui.each(IzDead.reached, lambda one: ui.text(one)), submit=IzDead.write,
                 check=IzDead.may, load=IzDead.reach)


class TestCluster01iz_ReviewDeadLoad(SimpleTestCase):
    """1.2124: the sweep that clears a dead load ends the dialog's reading."""

    def test_1_2124_a_load_whose_process_is_gone_ends_the_reading(self) -> None:
        """
        Scenario 1.2124: runs.sweep clears the run of a dialog's load= whose process is gone
        Given: DEAD open and reading, its load's run marked by a process that is gone; another dialog reading whose
               load's process is alive
        When:  the sweep runs (as a page open runs it)
        Then:  the dead run is cleared and the dialog no longer reads, so its submit is no longer refused; a live
               process's run and its reading stay
        """
        ui.record(title="Rooms", sections=[ui.section("Rooms", ui.button("Move", "e-4", opens=DEAD))]).build(
            Build(page="t1iz_dead", route="/t1iz/dead"))
        ident = next(one for one, declared in dialogs._OPENED.items() if declared is DEAD)
        key = runs.key_of(IzDead.reach)

        def state(boot: str) -> SimpleNamespace:
            return SimpleNamespace(ui_running={key: ["e-4"]}, ui_failed={}, ui_progress={}, ui_progress_message={},
                                   _ui_boots={f"{key}|e-4": boot}, ui_asking=ident, ui_dialog_reading=ident)

        async def nobody(boot):
            return False

        async def everybody(boot):
            return True

        dead, live = state("dead-process"), state("other-worker")
        self.assertEqual(asyncio.run(runs.sweep(dead, alive=nobody)), 1)
        self.assertEqual(asyncio.run(runs.sweep(live, alive=everybody)), 0)
        self.assertEqual((dead.ui_running, dead.ui_dialog_reading), ({}, ""), "the reading ends with the dead run")
        self.assertEqual(live.ui_dialog_reading, ident, "a live load keeps the dialog reading")


class IzSame(ui.State):
    """Two rooms named alike, one of them booked; the order of the rows is set by the test."""


    @ui.rows
    def rooms(self, search):
        booked = {"id": "r2", "label": "Hall", "disabled": "Booked all day."}
        free = {"id": "r5", "label": "Hall"}
        return [booked, free] if ORDER[0] == "booked-first" else [free, booked]

    @ui.action
    def book(self, values):
        SAVED.append(values["room"])


class TestCluster01iz_ReviewSharedLabel(SimpleTestCase):
    """1.2125: a label shared with a disabled option is refused as typed text in either row order."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2125_a_label_shared_with_a_disabled_option_is_refused_whatever_the_order(self) -> None:
        """
        Scenario 1.2125: two options labelled "Hall", r2 disabled, r5 not, given in either order
        Given: a searched choice with allow_new=True
        When:  for each order the field is searched and "Hall" is sent as typed text; then r5 is picked
        Then:  the typed "Hall" is refused in the reason's words in both orders; the enabled r5 picked is booked
        """
        ui.form(title="Book a room", submit=IzSame.book,
                fields=[ui.field("room", options=IzSame.rooms, allow_new=True, required=True)]).build(
            Build(page="t1iz_same", route="/t1iz/same"))
        refused = []
        for order in ("booked-first", "free-first"):
            ORDER[0] = order

            async def steps(h):
                await h.search(IzSame.book, "room", "")
                await (await h.send(IzSame, "book", values={"room": "Hall", "room__new": "true"})).wait_all()
                found = dict((await h._state(State)).ui_invalid).get("IzSame.book|room")
                await (await h.send(IzSame, "book", values={"room": "r5", "room__shown": "Hall"})).wait_all()
                return found

            async def scenario():
                async with testing.Harness(user="anna", token=f"tab-iz-{order}") as h:
                    await h.open_tab("/t1iz/same")
                    await (await h.send(State, "ui_open", page="/t1iz/same")).wait_all()
                    return await steps(h)

            refused.append(asyncio.run(scenario()))
        self.assertEqual(refused, ["Booked all day.", "Booked all day."])
        self.assertEqual(SAVED, [{"value": "r5", "new": False}] * 2, "the enabled option, picked")
