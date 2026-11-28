"""@ui.job outcomes: every end of a workspace job is recorded, shown with ui.outcome, and handed to on_end.

Intent: a person leaving a long write and coming back (or reloading) must see how it ended -- done, failed with its
reference, stopped with the job's own words, or interrupted by a restart -- without the tool keeping its own
outcome memory and hidden trigger. The message is personal: it never goes into the state Reflex stores. A
regression loses the outcome on reload, stores it in Redis, or never runs the follow-up.
Cluster 1fj -- scenarios 1.1169-1.1175. Type: U.
Covers: lex/lex_app/reflex/ui/handlers.py (job outcome, on_end), lex/lex_app/reflex/ui/pages/jobparts.py
(OutcomeView, outcome), lex/lex_app/reflex/ui/runs.py (sweep, interrupted), lex/lex_app/reflex/ui/workspace.py
(record_ending).
Run: python -m lex pytest lex/test_project/tests/init/test_1fj_ui_job_outcome.py -v
"""

from __future__ import annotations

import asyncio
import pickle
import time
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import handlers, private, runs, testing, workspace
from lex.lex_app.reflex.ui.pages import jobparts

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1fj")
ENDS: list = []
FOLLOWED: list = []
INTERRUPTED = "This run was interrupted when the server restarted."


class SendState(ui.State):
    """Jobs ending each way, with on_end recording what it was given."""

    @ui.job(workspace=TOOL, on_end="after")
    def ok(self):
        return ui.toast("All 12 units sent.")

    @ui.job(workspace=TOOL, on_end="after")
    def broken(self):
        raise RuntimeError("the other system is away")

    @ui.job(workspace=TOOL, on_end="after")
    def refused(self):
        raise ui.Refuse("Nothing to send.")

    @ui.job(workspace=TOOL, on_end="after")
    def catching(self):
        try:
            for done in range(1, 51):
                time.sleep(0.02)
                yield ui.progress(done / 50, f"{done} sent")
        except ui.Stopped:
            return "Stopped. The rest was not sent."

    @ui.job(workspace=TOOL, claim="write", on_end="after_claimed")
    def claimed(self):
        return None

    @ui.action
    def after(self, ending: dict):
        ENDS.append(ending)

    @ui.action
    def after_claimed(self, ending: dict):
        area = self.workspace(TOOL)
        holder = object()
        taken, _ = workspace.try_take(area, "write", holder)
        if taken:
            workspace.release(area, "write", holder)
        FOLLOWED.append((bool(self.ui_running.get("SendState.claimed")), taken))

    @ui.job
    def plain(self):
        return None


async def _stop_after_start(h, handler):
    """Start ``handler``, press Stop once it runs, and wait for the run and what it passed on."""
    future = await h.send(SendState, handler)
    deadline = time.monotonic() + 5
    while not (await h.fields(SendState))["ui_running"].get(f"SendState.{handler}"):
        if time.monotonic() > deadline:
            raise AssertionError(f"{handler} never started")
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.05)
    await (await h.send(ui.State, "ui_cancel", key=f"SendState.{handler}"))
    await future.wait_all()


async def _gone(boot: str) -> bool:
    """No process answers for any boot: every run mark is from a process that is gone."""
    return False


class TestCluster01fj_Outcome(SimpleTestCase):
    """Cluster 1fj: outcomes."""

    def setUp(self):
        workspace.clear()
        private.clear()
        ENDS.clear()
        FOLLOWED.clear()

    async def _ending(self, h, handler):
        await (await h.send(SendState, handler)).wait_all()
        area = workspace.find(TOOL.name, tab=h.token, owner="anna")
        return workspace.ending_of(area, f"SendState.{handler}")

    def test_01_1169_done_recorded_with_its_message(self):
        """
        Scenario 1.1169: a done run is recorded with the job's returned text and when it ended
        Given: anna's tab is open; ok returns ui.toast("All 12 units sent.")
        When: ok runs
        Then: status "done", message "All 12 units sent.", no reference, ended is UTC
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                ending = await self._ending(h, "ok")
                self.assertEqual((ending.status, ending.message, ending.reference), ("done", "All 12 units sent.", ""))
                self.assertEqual(ending.ended.utcoffset().total_seconds(), 0, "UTC")

        asyncio.run(scenario())

    def test_01_1170_failed_recorded_with_its_reference(self):
        """
        Scenario 1.1170: a failed run keeps the incident reference the person was shown; a refusal its own words
        Given: anna's tab is open
        When: broken runs; refused runs
        Then: broken: status "failed", message "Something went wrong. Reference: X", reference X;
              refused: status "failed", message "Nothing to send.", no reference
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                with self.assertLogs("lex.lex_app.reflex.ui.handlers", level="ERROR"):
                    ending = await self._ending(h, "broken")
                self.assertEqual(ending.status, "failed")
                self.assertTrue(ending.reference and ending.reference in ending.message, ending)
                self.assertEqual(ending.message, h.outcomes[-1].message, "the words the person was shown")
                ending = await self._ending(h, "refused")
                self.assertEqual((ending.status, ending.message, ending.reference), ("failed", "Nothing to send.", ""))

        asyncio.run(scenario())

    def test_01_1171_on_end_runs_for_each_end(self):
        """
        Scenario 1.1171: on_end runs after done and failed ends with the ending as a dict
        Given: anna's tab is open; on_end="after" names an action of the job's own state
        When: ok, then broken; then claimed (claim="write"), whose on_end looks at the job and its claim; then a
              state is declared with a job whose on_end names no action of that state
        Then: ENDS holds two dicts, statuses done and failed, each with message, reference and ended; claimed's
              on_end finds the run finished and the claim free; the misnamed on_end is refused when the state
              class is created, with a TypeError naming the job and the name
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await self._ending(h, "ok")
                with self.assertLogs("lex.lex_app.reflex.ui.handlers", level="ERROR"):
                    await self._ending(h, "broken")
                self.assertEqual([e["status"] for e in ENDS], ["done", "failed"])
                self.assertEqual(set(ENDS[0]), {"status", "message", "reference", "ended"})
                self.assertEqual(ENDS[0]["message"], "All 12 units sent.")
                self.assertTrue(ENDS[0]["ended"].endswith("+00:00"), ENDS[0])
                shielded = handlers._shielded

                async def slow_wind_up(work):     # a slow wind-up: a follow-up sent before it would see the run
                    await asyncio.sleep(0.3)
                    return await shielded(work)

                with mock.patch.object(handlers, "_shielded", slow_wind_up):
                    await self._ending(h, "claimed")
                self.assertEqual(FOLLOWED, [(False, True)], "on_end runs once the run is wound up")

        asyncio.run(scenario())
        with self.assertRaisesRegex(TypeError, r"MisnamedState\.misnamed.*on_end='missing'.*@ui\.action"):
            class MisnamedState(ui.State):
                @ui.job(workspace=TOOL, on_end="missing")
                def misnamed(self):
                    return None

    def test_01_1172_outcome_view_reads_it_and_never_stores_it(self):
        """
        Scenario 1.1172: ui.outcome's state reads the ending, and the state Reflex stores leaves it out
        Given: ok has ended for anna
        When: OutcomeView.load("SendState.ok") runs; the state is pickled as Reflex stores it; the page is
              hydrated again (restore)
        Then: endings["SendState.ok"]["message"] is the job's text; the pickle does not contain it;
              restore reads it again
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await self._ending(h, "ok")
                await (await h.send(jobparts.OutcomeView, "load", key="SendState.ok"))
                view = await h._state(jobparts.OutcomeView)
                self.assertEqual(view.endings["SendState.ok"]["message"], "All 12 units sent.")
                self.assertEqual(view.endings["SendState.ok"]["status"], "done")
                self.assertNotIn(b"All 12 units sent.", pickle.dumps(view.__getstate__()), "never stored")
                view.endings = {}                       # as the store left it, once read back
                view._rows_dropped = True
                await (await h.send(jobparts.OutcomeView, "restore"))
                view = await h._state(jobparts.OutcomeView)
                self.assertEqual(view.endings["SendState.ok"]["message"], "All 12 units sent.", "read again")

        asyncio.run(scenario())

    def test_01_1173_stopped_recorded_with_the_bodys_words(self):
        """
        Scenario 1.1173: a stopped run is recorded as stopped with the words the body returned; on_end runs
        Given: a job with workspace= that catches ui.Stopped and returns "Stopped. The rest was not sent."
        When: it is stopped
        Then: status "stopped", that message, no reference; ENDS has one "stopped" entry with that message;
              the job is not failed
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await _stop_after_start(h, "catching")
                area = workspace.find(TOOL.name, tab=h.token, owner="anna")
                ending = workspace.ending_of(area, "SendState.catching")
                self.assertEqual((ending.status, ending.message, ending.reference),
                                 ("stopped", "Stopped. The rest was not sent.", ""))
                self.assertEqual([(e["status"], e["message"]) for e in ENDS],
                                 [("stopped", "Stopped. The rest was not sent.")])
                fields = await h.fields(SendState)
                self.assertNotIn("SendState.catching", fields["ui_failed"])
                self.assertNotIn("SendState.catching", fields["ui_running"])

        asyncio.run(scenario())

    def test_01_1174_restart_notice(self):
        """
        Scenario 1.1174: a run of a workspace job cut short by a restart shows the restart notice; on_end does not run
        Given: SendState.ok and SendState.plain marked running under a boot that is gone (seed _ui_boots and
               ui_running)
        When: runs.sweep runs (as on the next page open); OutcomeView.load("SendState.ok"); then ok runs again
        Then: ui_interrupted holds the notice for ok only (plain has no workspace=); the view shows status
              "interrupted", "This run was interrupted when the server restarted."; ENDS is empty; the next
              start of ok clears the notice
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await h.set_fields(ui.State, ui_running={"SendState.ok": [""], "SendState.plain": [""]},
                                   _ui_boots={"SendState.ok|": "goneboot", "SendState.plain|": "goneboot"})
                state = await h._state(ui.State)
                self.assertEqual(await runs.sweep(state, alive=_gone), 2)
                self.assertEqual(dict(state.ui_interrupted), {"SendState.ok": INTERRUPTED})
                self.assertEqual(dict(state.ui_running), {}, "the marks are cleared")
                await (await h.send(jobparts.OutcomeView, "load", key="SendState.ok"))
                view = await h._state(jobparts.OutcomeView)
                self.assertEqual((view.endings["SendState.ok"]["status"], view.endings["SendState.ok"]["message"]),
                                 ("interrupted", INTERRUPTED))
                self.assertEqual(ENDS, [], "no process saw the end: on_end does not run")
                await self._ending(h, "ok")
                state = await h._state(ui.State)
                self.assertNotIn("SendState.ok", dict(state.ui_interrupted), "a new run clears the notice")
                self.assertEqual([e["status"] for e in ENDS], ["done"])

        asyncio.run(scenario())

    def test_01_1175_outcome_of_a_job_without_workspace_stops_start_up(self):
        """
        Scenario 1.1175: ui.outcome of a job declared without workspace= stops start-up; on_end= must be an action
        Given: SendState.plain has no workspace=; SendState.ok has one
        When: ui.outcome(SendState.plain); ui.outcome(SendState.ok) in a section; @ui.job(on_end=print)
        Then: TypeError saying it needs workspace= and naming ui.failed/ui.running; the section with ok's outcome
              builds; on_end=print raises TypeError saying it takes a @ui.action
        """
        with self.assertRaisesRegex(TypeError, r"workspace=.*ui\.failed"):
            ui.outcome(SendState.plain)
        part = ui.outcome(SendState.ok)
        self.assertEqual(part.key, "SendState.ok")
        self.assertIsNotNone(ui.embed(ui.section("Last send", part)))
        with self.assertRaisesRegex(TypeError, r"on_end=.*@ui\.action"):
            ui.job(workspace=TOOL, on_end=print)
