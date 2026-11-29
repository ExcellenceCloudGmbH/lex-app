"""@ui.job(latest=True): starting the job again stops the run going and discards it; only the newest writes.

Intent: a search or a preview re-run as the person changes their input must show the newest answer, never an older
one that finished later. Written by hand that is a sequence counter on the state, compared in every write. With
latest=True the older run is stopped at its next yield and nothing it would still write -- fields, toast, outcome --
lands. A regression lets an older run's result overwrite the newer one, toasts it, records it as the outcome, or
ignores a restart with the same values.
Cluster 1fw -- scenarios 1.1233-1.1235. Type: U.
Covers: lex/lex_app/reflex/ui/handlers.py (job latest=, superseded runs), lex/lex_app/reflex/ui/runs.py (Run.superseded,
supersede).
Run: python -m lex pytest lex/test_project/tests/init/test_1fw_ui_job_latest.py -v
"""

from __future__ import annotations

import asyncio
import threading
import time

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, testing, workspace

pytestmark = pytest.mark.init

FINDER = ui.workspace("finder-1fw")
GATES: dict = {}
STARTS: list = []


def _gate(text: str) -> threading.Event:
    return GATES.setdefault(text, threading.Event())


class Finder(ui.State):
    """A search re-run as the person types."""

    result: str = ""

    @ui.job(latest=True, workspace=FINDER)
    def search(self, text: str):
        STARTS.append(text)
        while not _gate(text).is_set():
            time.sleep(0.02)
            yield ui.progress(0.5, "Searching")
        self.result = text
        return ui.toast(f"Found {text}")

    @ui.job(latest=True)
    def quiet_search(self, text: str):
        STARTS.append(text)
        _gate(text).wait(5)                 # never yields: it cannot be stopped, only discarded
        self.result = text
        return ui.toast(f"Found {text}")

    @ui.job
    def plain(self, text: str):
        STARTS.append(text)
        _gate(text).wait(5)
        yield ui.progress(1.0)


class TestCluster01fw_Latest(SimpleTestCase):
    """Cluster 1fw: latest=True."""

    def setUp(self):
        GATES.clear()
        STARTS.clear()
        workspace.clear()
        private.clear()

    def tearDown(self):
        for gate in GATES.values():
            gate.set()

    async def _until(self, count: int):
        for _ in range(300):
            if len(STARTS) >= count:
                return
            await asyncio.sleep(0.01)
        raise AssertionError(f"{count} runs never started: {STARTS}")

    def test_01_1233_a_newer_run_stops_the_older_and_only_it_writes(self):
        """
        Scenario 1.1233: start "a", then "b"; "b" ends first, then "a" is released
        Given: Finder.search with latest=True and workspace=
        When: search("a") starts, search("b") starts, b's gate opens, then a's
        Then: result "b"; one toast, "Found b"; the recorded outcome is done with "Found b"; a's run stopped at its
              yield and wrote nothing; nothing is left running
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab()
                first = await h.send(Finder, "search", text="a")
                await self._until(1)
                second = await h.send(Finder, "search", text="b")
                await self._until(2)
                _gate("b").set()
                await second.wait_all()
                _gate("a").set()
                await first.wait_all()
                fields = await h.fields(Finder)
                ending = workspace.ending_of(workspace.find(FINDER.name, tab=h.token, owner="anna"), "Finder.search")
                return fields, [t.message for t in h.results if hasattr(t, "tone")], ending

        fields, toasts, ending = asyncio.run(scenario())
        self.assertEqual(fields["result"], "b")
        self.assertEqual(toasts, ["Found b"], "the older run says nothing")
        self.assertEqual((ending.status, ending.message), ("done", "Found b"))
        self.assertEqual(fields["ui_running"], {})

    def test_02_1234_a_restart_with_the_same_values_is_not_ignored(self):
        """
        Scenario 1.1234: latest=True restarts with the same values; a body that never yields is discarded at its end
        Given: search("a") running
        When: search("a") is pressed again; then quiet_search("x") and quiet_search("y") with y released first
        Then: search ran twice, and the newer wrote; quiet_search's older run finished last and wrote nothing:
              result "y", one toast "Found y"
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab()
                first = await h.send(Finder, "search", text="a")
                await self._until(1)
                again = await h.send(Finder, "search", text="a")
                await self._until(2)
                _gate("a").set()
                await again.wait_all()
                await first.wait_all()
                restarted = list(STARTS)
                h.results.clear()
                older = await h.send(Finder, "quiet_search", text="x")
                await self._until(3)
                newer = await h.send(Finder, "quiet_search", text="y")
                await self._until(4)
                _gate("y").set()
                await newer.wait_all()
                _gate("x").set()
                await older.wait_all()
                return restarted, (await h.fields(Finder))["result"], [t.message for t in h.results
                                                                        if hasattr(t, "tone")]

        restarted, result, toasts = asyncio.run(scenario())
        self.assertEqual(restarted, ["a", "a"], "the same values start again")
        self.assertEqual((result, toasts), ("y", ["Found y"]))

    def test_03_1235_without_latest_a_repeat_is_still_ignored(self):
        """
        Scenario 1.1235: a job without latest= keeps ignoring a repeat with the same values
        Given: plain("p") running
        When: plain("p") is pressed again; latest= is given something that is not a bool
        Then: one run; the wrong latest= is refused
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab()
                first = await h.send(Finder, "plain", text="p")
                await self._until(1)
                await (await h.send(Finder, "plain", text="p")).wait_all()
                _gate("p").set()
                await first.wait_all()
                return list(STARTS)

        self.assertEqual(asyncio.run(scenario()), ["p"])
        with self.assertRaises(TypeError):
            ui.job(latest="yes")
