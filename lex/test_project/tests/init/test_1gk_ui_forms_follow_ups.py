"""Family D follow-ups: a job form counts as sent only once its run is marked running; a page rebuilt in the same
process records its steps and its handlers' places anew.

Intent: a guarded job form (ui.form(guard=True)) stops asking before a leave once its job has taken the input. A job
refused after its values were checked -- another run took the page's exclusive hold meanwhile, a spent review went
stale, the reviewed snapshot's area went -- has taken nothing, so the form is still unsent and the guard must still
ask. A page function runs again when the app is compiled again in the same process (a hot reload): what the first
build recorded about its steps -- which handler sits in which step -- must not refuse or gate the second build. A
regression counts a refused job's form as sent, or keeps an old build's places and refuses or gates a page that no
longer holds the handler in a lockable step.
Cluster 1gk -- scenarios 1.1286-1.1287. Type: U.
Covers: lex/lex_app/reflex/ui/handlers.py (job: forms.accepted placement), lex/lex_app/reflex/ui/pages/steps.py
(forget), lex/lex_app/reflex/ui/pages/declare.py (a page built again).
Run: python -m lex pytest lex/test_project/tests/init/test_1gk_ui_forms_follow_ups.py -v
"""

from __future__ import annotations

import asyncio
import os
import pathlib
import tempfile
import threading
import time
from unittest import mock

import pytest

from lex import ui
from lex.lex_app.reflex.ui import private, testing, workspace
from lex.lex_app.reflex.ui.pages import declare
from lex.lex_app.reflex.ui.pages import steps as page_steps
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State
from lex.test_project.tests.init.test_1eb_ui_frame_nav import FrameCase

pytestmark = pytest.mark.init

SPACE = ui.workspace("follow-1gk")
GATES = {"holder": threading.Event(), "hold": threading.Event()}
RAN: list = []
#: What the page at /rebuilt holds: its handler in a locked step, or in the bar outside the steps.
LAYOUT = {"in_step": True}


class LateState(ui.State):
    """A claim holder, an exclusive job, and a guarded job form refused late."""

    why_locked: str = "Not yet."

    @ui.job(workspace=SPACE, claim="write")
    def holder(self):
        GATES["holder"].wait(5)

    @ui.job(exclusive=True)
    def hold_page(self):
        GATES["hold"].wait(5)

    @ui.job(workspace=SPACE, claim="write", wait=3)
    def send_form(self, values):
        RAN.append("send_form")

    @ui.action
    def moved(self):
        RAN.append("moved")


def rebuilt_page():
    held = ui.button("Moved", LateState.moved)
    if LAYOUT["in_step"]:
        return ui.record(title="Rebuilt", sections=[ui.section("Steps", ui.steps([
            ui.step("First", body=[ui.text("First.")]),
            ui.step("Second", body=[held], locked=LateState.why_locked)]))])
    return ui.record(title="Rebuilt", sections=[ui.section("Steps", ui.steps([
        ui.step("First", body=[ui.text("First.")]), ui.step("Second", body=[ui.text("Second.")]),
        ui.step("Third", body=[ui.text("Third.")])], bar=ui.next_bar("Go on.", held)))])


async def _until(condition, what: str) -> None:
    deadline = time.monotonic() + 5
    while not await condition():
        if time.monotonic() > deadline:
            raise AssertionError(what)
        await asyncio.sleep(0.01)


class TestCluster01gk_FormsFollowUps(FrameCase):
    """Cluster 1gk: family D follow-ups."""

    def setUp(self):
        super().setUp()
        workspace.clear()
        private.clear()
        RAN.clear()
        for gate in GATES.values():
            gate.clear()
        LAYOUT["in_step"] = True
        page_steps._STEPS.pop("/rebuilt", None)
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(pathlib.Path(self.dir.name) / "ws")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(GATES["hold"].set)
        self.addCleanup(GATES["holder"].set)

    def test_01_1286_a_job_form_refused_after_its_values_were_checked_stays_unsent(self):
        """
        Scenario 1.1286: forms.accepted runs where the run is marked running, after the last refusals
        Given: a guarded job form (send_form, workspace claim "write", wait=3) on a page; holder holds the claim
        When: the form is sent (its values pass, it waits for the claim); an exclusive job takes the page's hold;
              holder ends, so send_form gets the claim and reaches the late exclusive check
        Then: send_form is refused ("... is running. Try again when it has finished.") and never runs; its form's
              ui_sent stays 0, so the guard still asks before a leave
        """
        ui.form(title="Send", submit=LateState.send_form, guard=True, fields=[ui.field("note")]).build(
            Build(page="late", route="/late"))

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.navigate("/late")
                await (await h.send(State, "ui_open", page="/late"))
                holder = await h.send(LateState, "holder")
                await _until(lambda: _running(h, "LateState.holder"), "holder never started")
                form = await h.send(LateState, "send_form", values={"note": "x"})
                await asyncio.sleep(0.2)                 # checked its values, waiting for the claim
                hold = await h.send(LateState, "hold_page")
                await _until(lambda: _running(h, "LateState.hold_page"), "hold_page never started")
                GATES["holder"].set()
                await holder.wait_all()
                await form.wait_all()
                sent = dict((await h._state(State)).ui_sent)
                GATES["hold"].set()
                await hold.wait_all()
                return sent, [o.message for o in h.outcomes if o.kind == "refused"]

        sent, refused = asyncio.run(scenario())
        self.assertEqual(RAN, [], "refused late: the body never ran")
        busy = "is running. Try again when it has finished."
        self.assertTrue(any(message.endswith(busy) for message in refused), refused)
        self.assertEqual(sent.get("LateState.send_form", 0), 0, "nothing was taken: the form is still unsent")

    def test_02_1287_a_page_built_again_forgets_its_old_steps_and_places(self):
        """
        Scenario 1.1287: a page rebuilt in the same process records its steps anew
        Given: a @ui.page whose handler `moved` sits in a locked step; the page is compiled once
        When: the page function changes (two steps become three, `moved` goes to the bar outside the steps) and the
              page is compiled again in the same process
        Then: the second build is not refused (neither as a second ui.steps nor as `moved` held by a lockable step and
              the bar); the steps recorded are the new ones; `moved` is no longer gated: it runs while "Second" would
              still be locked
        """
        page = ui.page("/rebuilt")(rebuilt_page)
        declare.finalize()
        compiled = self.page_named("/rebuilt")
        compiled()                                  # the first compile: the build finalize made
        self.assertEqual(page_steps.of("/rebuilt").ids, ("first", "second"))
        self.assertTrue(any("moved" in ident for ident in page_steps._GATED), "in a locked step: gated")
        LAYOUT["in_step"] = False
        compiled()                                  # compiled again in the same process: built anew
        self.assertEqual(page_steps.of("/rebuilt").ids, ("first", "second", "third"))
        self.assertFalse(any("moved" in ident for ident in page_steps._GATED), "the old step's gate is gone")
        self.assertTrue(page is rebuilt_page)

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.navigate("/rebuilt")
                await (await h.send(State, "ui_open", page="/rebuilt"))
                await (await h.send(LateState, "moved"))
                return [o.message for o in h.outcomes if o.kind == "refused"]

        self.assertEqual(asyncio.run(scenario()), [])
        self.assertEqual(RAN, ["moved"])


async def _running(h, key: str) -> bool:
    return bool((await h.fields(LateState))["ui_running"].get(key))
