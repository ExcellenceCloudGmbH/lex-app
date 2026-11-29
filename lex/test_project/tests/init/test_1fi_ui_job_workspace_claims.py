"""@ui.job(workspace=, claim=, one_at_a_time=, wait=): a job pins its area and excludes others by claim.

Intent: a tool's write job must keep its working data while it runs, and must not run beside another operation
over the same data -- in the tab, or (one_at_a_time="user") in any of the person's tabs. A refused start says what
is running. Bad combinations stop start-up. A regression drops the area mid-run, lets a read job run beside the
write, or leaves a claim taken after the job ended.
Cluster 1fi -- scenarios 1.1164-1.1168. Type: U.
Covers: lex/lex_app/reflex/ui/handlers.py (job).
Run: python -m lex pytest lex/test_project/tests/init/test_1fi_ui_job_workspace_claims.py -v
"""

from __future__ import annotations

import asyncio
import threading
import time
import types

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, testing, workspace

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1fi")
GATE = threading.Event()
#: What a body saw after the gate opened.
SEEN: dict = {}


class SyncState(ui.State):
    """A read pass and a write sharing the claim "write"."""

    @ui.job(workspace=TOOL, claim="write")
    def write(self):
        self.workspace(TOOL)["wrote"] = True
        GATE.wait(5)
        area = self.workspace(TOOL)            # after a sign-out mid-run: still the pinned area
        area["after"] = area["wrote"]
        SEEN["area"], SEEN["after"] = area, area.get("after")
        yield

    @ui.job(workspace=TOOL, claim="write")
    def read_pass(self):
        self.workspace(TOOL)["read"] = True

    @ui.job(workspace=TOOL, claim="write", one_at_a_time="user")
    def send(self):
        GATE.wait(5)
        yield

    @ui.job(workspace=TOOL, claim="write", wait=2)
    def patient(self):
        self.workspace(TOOL)["patient"] = True

    @ui.job(workspace=TOOL, claim="write")
    def broken(self):
        raise ValueError("the body failed")


async def _started(h, state, handler):
    future = await h.send(state, handler)
    deadline = time.monotonic() + 5
    while not (await h.fields(state))["ui_running"].get(f"{state.__name__}.{handler}"):
        if time.monotonic() > deadline:
            raise AssertionError(f"{handler} never started")
        await asyncio.sleep(0.01)
    return future


async def _wrote(h):
    """The area, once write's body has written to it (the run is marked before the body starts)."""
    deadline = time.monotonic() + 5
    while True:
        area = workspace.find(TOOL.name, tab=h.token, owner="anna")
        if area is not None and area.get("wrote"):
            return area
        if time.monotonic() > deadline:
            raise AssertionError("write never wrote to its area")
        await asyncio.sleep(0.01)


class TestCluster01fi_JobClaims(SimpleTestCase):
    """Cluster 1fi: job options for the workspace."""

    def setUp(self):
        workspace.clear()
        private.clear()
        GATE.clear()
        SEEN.clear()

    def test_01_1164_pinned_while_running(self):
        """
        Scenario 1.1164: a job's area is pinned while it runs: sign-out waits for it
        Given: write is running for anna
        When: anna signs out (private.forget) mid-run; the body then reads "wrote" and writes "after"
        Then: the area still holds "wrote" during the run; the body's self.workspace(TOOL) is the pinned area,
              its read and write succeed and the run does not fail; the area is dropped after the end
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                future = await _started(h, SyncState, "write")
                area = await _wrote(h)
                private.forget("anna")
                self.assertIs(workspace.find(TOOL.name, tab=h.token, owner="anna"), area, "pinned: not dropped mid-run")
                self.assertTrue(area.get("wrote"), "its values are still there mid-run")
                GATE.set()
                await future
                self.assertIs(SEEN.get("area"), area, "the body reached the pinned area, not a fresh one")
                self.assertIs(SEEN.get("after"), True, "the body read and wrote the pinned area")
                self.assertNotIn("SyncState.write", (await h.fields(SyncState))["ui_failed"], "the run did not fail")
                self.assertIsNone(workspace.find(TOOL.name, tab=h.token, owner="anna"), "dropped after the end")

        asyncio.run(scenario())

    def test_01_1165_shared_claim_refuses_with_the_jobs_name(self):
        """
        Scenario 1.1165: a read job sharing the write's claim is refused while the write runs, naming it
        Given: write is running; its button says "Send the plan"
        When: read_pass is pressed in the same tab
        Then: read_pass is refused "Send the plan is running in this tab. Try again when it has finished."
              and did not run; the refused start let go of its pin, and the area is unpinned after the end
        """
        from lex.lex_app.reflex.ui import runs

        runs.name_job(SyncState.write, "Send the plan")

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                future = await _started(h, SyncState, "write")
                await (await h.send(SyncState, "read_pass"))
                failed = (await h.fields(SyncState))["ui_failed"].get("SyncState.read_pass", "")
                self.assertEqual(failed, "Send the plan is running in this tab. Try again when it has finished.")
                area = workspace.find(TOOL.name, tab=h.token, owner="anna")
                self.assertEqual(area.pins, 2, "only write's pin and claim hold it: the refused start let go")
                GATE.set()
                await future
                self.assertEqual(area.pins, 0, "nothing pins the area after the end")
                self.assertNotIn("read", workspace.find(TOOL.name, tab=h.token, owner="anna"), "read_pass never ran")

        asyncio.run(scenario())

    def test_01_1166_one_at_a_time_user_spans_tabs(self):
        """
        Scenario 1.1166: one_at_a_time="user" refuses a start in the person's other tab
        Given: send running in anna's tab1
        When: anna presses send in tab2
        Then: tab2's run is refused "... is running in another of your tabs. ..."
        """
        async def scenario():
            async with testing.Harness(user="anna", token="tab1") as one:
                await one.open_tab("/")
                future = await _started(one, SyncState, "send")
                async with testing.Harness(user="anna", token="tab2") as two:
                    await two.open_tab("/")
                    await (await two.send(SyncState, "send"))
                    failed = (await two.fields(SyncState))["ui_failed"].get("SyncState.send", "")
                    self.assertIn("is running in another of your tabs", failed)
                GATE.set()
                await future

        asyncio.run(scenario())

    def test_01_1167_wait_and_release(self):
        """
        Scenario 1.1167: wait= lets a start wait for the claim; the claim is released at every end
        Given: write running; patient pressed (wait=2)
        When: write ends 0.2 s later
        Then: patient runs; afterwards the claim is free (try_take succeeds)
              and a body that fails also releases its pin and its claim
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                future = await _started(h, SyncState, "write")
                waiting = await h.send(SyncState, "patient")
                await asyncio.sleep(0.2)
                GATE.set()
                await future
                await waiting
                area = workspace.find(TOOL.name, tab=h.token, owner="anna")
                self.assertTrue(area.get("patient"), "patient ran after waiting")
                await (await h.send(SyncState, "broken"))
                self.assertTrue((await h.fields(SyncState))["ui_failed"].get("SyncState.broken"), "broken failed")
                self.assertEqual(area.pins, 0, "a failed run let go of its pin and its claim")
                taken, _ = workspace.try_take(area, "write", object())
                self.assertTrue(taken, "the claim was released")

        asyncio.run(scenario())

    def test_01_1168_bad_combinations_stop_start_up(self):
        """
        Scenario 1.1168: claim= without workspace=, a bad one_at_a_time, a bad wait stop start-up
        Given: a job body
        When: each is declared
        Then: TypeError or ValueError naming the option; a job with workspace= whose qualified name a job of
              another module already has is refused with a ValueError naming both modules (the same module
              declaring it again, as a reload does, is allowed); with confirm= only, it is not refused
        """
        cases = [({"claim": "write"}, TypeError, "workspace="),
                 ({"workspace": TOOL, "claim": "w", "one_at_a_time": "all"}, ValueError, "one_at_a_time"),
                 ({"workspace": TOOL, "claim": "w", "wait": -1}, ValueError, "wait"),
                 ({"workspace": "sync"}, TypeError, "ui.workspace")]
        for options, error, words in cases:
            with self.subTest(options=options), self.assertRaisesRegex(error, words):
                ui.job(**options)(lambda self: None)

        def body(self):
            return None

        def twin(module):
            copy = types.FunctionType(body.__code__, body.__globals__, "send")
            copy.__qualname__, copy.__module__ = "Twin1168State.send", module
            return copy

        ui.job(workspace=TOOL)(twin("tools.first"))
        ui.job(workspace=TOOL)(twin("tools.first"))             # the same module again: a reload, allowed
        with self.assertRaisesRegex(ValueError, r"Twin1168State\.send.*tools\.first.*tools\.second"):
            ui.job(workspace=TOOL)(twin("tools.second"))
        # A reviewed job is found by its module-qualified id (family D, R5): another module's is no clash.
        ui.job(confirm=ui.review("Send", summary="_summary"))(twin("tools.third"))
