"""ui.Stopped: Stop reaches the job's body as an exception it can catch, between units.

Intent: a job that writes in units must know where Stop caught it, to record what it did not reach. Stop still
takes effect only at the next yield or self.progress call, so a unit in flight completes. ui.Stopped subclasses
GeneratorExit, so `except Exception` never swallows it and code catching GeneratorExit keeps working. A regression
loses the body's record, swallows the stop, or lets a body keep yielding after it.
Cluster 1fh -- scenarios 1.1160-1.1163. Type: U.
Covers: lex/lex_app/reflex/ui/handlers.py (Stopped, _drive, _Reporter).
Run: python -m lex pytest lex/test_project/tests/init/test_1fh_ui_job_stopped.py -v
"""

from __future__ import annotations

import asyncio
import time

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import results, testing

pytestmark = pytest.mark.init

#: One unit of work: long enough that Stop arrives while the job runs, short enough that a run is quick.
UNIT_SECONDS = 0.02


def _unit() -> None:
    time.sleep(UNIT_SECONDS)


SEEN: dict = {}


class UnitsState(ui.State):
    """Jobs that work in units."""

    @ui.job
    def catching(self):
        done = 0
        try:
            for _ in range(50):
                _unit()
                done += 1
                yield ui.progress(done / 50, f"{done} sent")
        except ui.Stopped:
            SEEN["not_sent"] = 50 - done
            return "Stopped. The rest was not sent."

    @ui.job
    def reraising(self):
        try:
            for _ in range(50):
                _unit()
                yield
        except ui.Stopped:
            SEEN["reraised"] = True
            raise

    @ui.job
    def swallowing(self):
        for _ in range(50):
            try:
                _unit()
                yield
            except Exception:  # noqa: BLE001 - must not catch the stop
                SEEN["swallowed"] = True

    @ui.job
    def going_on(self):
        try:
            while True:
                _unit()
                yield
        except ui.Stopped:
            yield                  # wrong: yields after the stop

    @ui.job
    def by_callback(self):
        try:
            for step in range(100):
                _unit()
                self.progress(step / 100, "working")
        except ui.Stopped:
            SEEN["callback"] = step
            return "Stopped at a step"


async def _stop_after_start(h, handler):
    future = await h.send(UnitsState, handler)
    deadline = time.monotonic() + 5
    while not (await h.fields(UnitsState))["ui_running"].get(f"UnitsState.{handler}"):
        if time.monotonic() > deadline:
            raise AssertionError(f"{handler} never started")
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.05)
    await (await h.send(ui.State, "ui_cancel", key=f"UnitsState.{handler}"))
    await future
    return await h.fields(UnitsState)


class TestCluster01fh_Stopped(SimpleTestCase):
    """Cluster 1fh: ui.Stopped."""

    def setUp(self):
        SEEN.clear()

    def test_01_1160_caught_and_recorded(self):
        """
        Scenario 1.1160: a body catches ui.Stopped, records what it did not reach, and returns; the run ends stopped
        Given: a job that sends 50 units, yielding progress after each, and catches ui.Stopped
        When: catching is started and Stop pressed
        Then: SEEN["not_sent"] is between 1 and 49; the job is not running and not failed; its returned
              sentence is shown as an info toast
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/")
                fields = await _stop_after_start(h, "catching")
                self.assertTrue(0 < SEEN.get("not_sent", 0) < 50, f"recorded: {SEEN}")
                self.assertNotIn("UnitsState.catching", fields["ui_running"], "not running")
                self.assertNotIn("UnitsState.catching", fields["ui_failed"], "a stop is not a failure")
                toasts = [(r.message, r.tone) for r in h.results if isinstance(r, results.Toast)]
                self.assertIn(("Stopped. The rest was not sent.", "info"), toasts, "the returned sentence is shown")

        asyncio.run(scenario())

    def test_01_1161_reraised_and_not_swallowed(self):
        """
        Scenario 1.1161: re-raising ends the run as stopped; `except Exception` does not catch ui.Stopped
        Given: one job that catches ui.Stopped and re-raises it, one that catches only Exception around each unit
        When: reraising and swallowing are each stopped
        Then: SEEN["reraised"] is True; SEEN has no "swallowed"; neither job is failed
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/")
                for handler in ("reraising", "swallowing"):
                    fields = await _stop_after_start(h, handler)
                    self.assertNotIn(f"UnitsState.{handler}", fields["ui_failed"], f"{handler} ended stopped")
                self.assertTrue(SEEN.get("reraised"), "the body saw the stop")
                self.assertNotIn("swallowed", SEEN, "except Exception does not catch ui.Stopped")
                self.assertTrue(issubclass(ui.Stopped, GeneratorExit), "ui.Stopped is a GeneratorExit")

        asyncio.run(scenario())

    def test_01_1162_yield_after_stop_fails(self):
        """
        Scenario 1.1162: a body that yields again after the stop fails with an error saying so
        Given: a job that catches ui.Stopped and yields once more
        When: going_on is stopped
        Then: the job is failed ("Something went wrong" with a reference); the log names "went on after it was stopped"
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/")
                with self.assertLogs("lex.lex_app.reflex.ui.handlers", level="ERROR") as logs:
                    fields = await _stop_after_start(h, "going_on")
                self.assertIn("Something went wrong", fields["ui_failed"].get("UnitsState.going_on", ""))
                self.assertIn("went on after it was stopped", "\n".join(logs.output))

        asyncio.run(scenario())

    def test_01_1163_self_progress_raises_stopped(self):
        """
        Scenario 1.1163: self.progress raises ui.Stopped after Stop, so a library callback stops too
        Given: a plain (non-generator) job that reports through self.progress and catches ui.Stopped
        When: by_callback is stopped
        Then: SEEN["callback"] is recorded; the run is not failed; its returned sentence is an info toast
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/")
                fields = await _stop_after_start(h, "by_callback")
                self.assertIn("callback", SEEN, "the callback raised ui.Stopped into the body")
                self.assertNotIn("UnitsState.by_callback", fields["ui_failed"])
                toasts = [(r.message, r.tone) for r in h.results if isinstance(r, results.Toast)]
                self.assertIn(("Stopped at a step", "info"), toasts, "a stopped plain body's sentence is shown")

        asyncio.run(scenario())
