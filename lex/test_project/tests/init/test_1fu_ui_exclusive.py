"""@ui.job(exclusive=True) / @ui.action(exclusive=True): one operation at a time on a page, with the reason shown.

Intent: while "Send the plan" runs, nothing else on that page may start: every other button is greyed with "Please
wait: Send the plan is running.", a press sent anyway is refused in the same words, and after a second a line under
the header says so. Written by hand that is a busy flag, a disabled condition and a reason on every button, a check
in every handler, and a delayed working line, per page. A regression lets a second write start beside the first,
holds another page of the tab, keeps the page held after the run, shows the working line at once, or adds the
waiting logic to pages that hold no exclusive handler.
Cluster 1fu -- scenarios 1.1225-1.1228. Type: U.
Covers: lex/lex_app/reflex/ui/handlers.py (action/job exclusive=, _exclusive_refusal/_take/_working/_release,
WORKING_AFTER_SECONDS), lex/lex_app/reflex/ui/state.py (ui_exclusive, _ui_exclusive, ui_open),
lex/lex_app/reflex/ui/runs.py (sweep), lex/lex_app/reflex/ui/pages/vocab.py (exclusive_why_not, holds_exclusive,
Button._why_not), lex/lex_app/reflex/ui/pages/kinds.py (working_line, Kind.build).
Run: python -m lex pytest lex/test_project/tests/init/test_1fu_ui_exclusive.py -v
"""

from __future__ import annotations

import asyncio
import threading

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

GATE = threading.Event()
DONE: list = []
WAIT = "Send the plan is running. Try again when it has finished."


class PlanTool(ui.State):
    """A page whose send runs alone."""

    @ui.job(exclusive=True)
    def send_plan(self):
        GATE.wait(5)
        DONE.append("sent")
        yield ui.progress(1.0, "Sent")

    @ui.action
    def rename(self):
        DONE.append("renamed")

    @ui.job
    def export(self):
        DONE.append("exported")

    @ui.action
    def note(self, values):
        DONE.append(("noted", values["text"]))

    @ui.action(exclusive=True)
    def quick(self):
        DONE.append("quick")


SEND = ui.button("Send the plan", PlanTool.send_plan)


def _toasts(h) -> list:
    return [one.message for one in h.results if hasattr(one, "tone")]


class TestCluster01fu_Exclusive(SimpleTestCase):
    """Cluster 1fu: exclusive runs."""

    def setUp(self):
        GATE.clear()
        DONE.clear()
        ui.embed(ui.section("Plan", SEND, ui.button("Note", PlanTool.note, ask=[ui.field("text")])), name="plan")

    def tearDown(self):
        GATE.set()

    async def _started(self, h):
        """Start the exclusive job and wait until it holds the page."""
        future = await h.send(PlanTool, "send_plan")
        for _ in range(200):
            if dict((await h._state(State)).ui_exclusive):
                return future
            await asyncio.sleep(0.01)
        raise AssertionError("the exclusive job never held the page")

    def test_01_1225_other_presses_are_refused_while_it_runs(self):
        """
        Scenario 1.1225: while the exclusive job runs, any other action or job of the page is refused in words
        Given: the tab on /plan; Send the plan (exclusive) running, held at its gate
        When: Rename (an action), Export (a job) and the Note dialog's submit are pressed; then the job ends and
              Rename is pressed again
        Then: ui_exclusive names the job by its button's words; each press is refused with a toast "Send the
              plan is running. Try again when it has finished." and runs nothing (the dialog's refusal is a toast,
              not in the form); after the job: ui_exclusive {} and Rename runs
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/plan")
                await (await h.send(State, "ui_open", page="/plan"))
                job = await self._started(h)
                held = dict((await h._state(State)).ui_exclusive)
                await (await h.send(PlanTool, "rename"))
                await (await h.send(PlanTool, "export")).wait_all()
                await (await h.send(PlanTool, "note", values={"text": "x"}))
                refused = (list(DONE), _toasts(h), dict((await h._state(State)).ui_refused))
                GATE.set()
                await job.wait_all()
                after = dict((await h._state(State)).ui_exclusive)
                await (await h.send(PlanTool, "rename"))
                return held, refused, after

        held, (done, toasts, in_form), after = asyncio.run(scenario())
        self.assertEqual((held["key"], held["words"]), ("PlanTool.send_plan", "Send the plan"))
        self.assertEqual(done, [], "nothing else ran beside it")
        self.assertEqual(toasts, [WAIT, WAIT, WAIT])
        self.assertEqual(in_form, {}, "the dialog's refusal is about the press: a toast")
        self.assertEqual(after, {})
        self.assertEqual(DONE, ["sent", "renamed"])

    def test_02_1226_the_working_line_comes_after_a_second(self):
        """
        Scenario 1.1226: the page's working line appears one second after the exclusive run began
        Given: Send the plan running at its gate; an exclusive action
        When: the mark is read at once and after 1.3 s; then the job ends; then the exclusive action runs
        Then: working "" at first, "yes" after 1.3 s, {} after the end; the action held the page while it ran and
              freed it after
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/plan")
                job = await self._started(h)
                first = dict((await h._state(State)).ui_exclusive).get("working")
                await asyncio.sleep(1.3)
                later = dict((await h._state(State)).ui_exclusive).get("working")
                GATE.set()
                await job.wait_all()
                h.updates.clear()
                await (await h.send(PlanTool, "quick"))
                marks = [one["ui_exclusive"] for one in h.updates if "ui_exclusive" in one]
                return first, later, marks, dict((await h._state(State)).ui_exclusive)

        first, later, marks, after = asyncio.run(scenario())
        self.assertEqual((first, later), ("", "yes"))
        self.assertEqual([dict(one).get("key") for one in marks], ["PlanTool.quick", None], "held, then freed")
        self.assertEqual(after, {})

    def test_03_1227_another_page_of_the_tab_is_not_held(self):
        """
        Scenario 1.1227: the hold is per page: the tab's other pages work while it runs
        Given: Send the plan started on /plan
        When: the tab opens /other and Rename is pressed there; then the tab opens /plan again
        Then: on /other ui_exclusive is {} and Rename runs; back on /plan the hold shows again while the job runs
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/plan")
                await (await h.send(State, "ui_open", page="/plan"))
                job = await self._started(h)
                await h.navigate("/other")
                await (await h.send(State, "ui_open", page="/other"))
                elsewhere = dict((await h._state(State)).ui_exclusive)
                await (await h.send(PlanTool, "rename"))
                renamed = list(DONE)
                await h.navigate("/plan")
                await (await h.send(State, "ui_open", page="/plan"))
                back = dict((await h._state(State)).ui_exclusive)
                GATE.set()
                await job.wait_all()
                return elsewhere, renamed, back

        elsewhere, renamed, back = asyncio.run(scenario())
        self.assertEqual(elsewhere, {})
        self.assertEqual(renamed, ["renamed"])
        self.assertEqual(back.get("key"), "PlanTool.send_plan")

    def test_04_1228_the_page_greys_its_other_buttons_with_the_reason(self):
        """
        Scenario 1.1228: a page holding an exclusive handler disables its other buttons with the reason
        Given: a record page whose actions are Send the plan (exclusive) and Rename, with a section holding Export;
               the same page without the exclusive button
        When: both are built
        Then: the first has the reason "{words} is running. Try again when it has finished." on its buttons,
              compares the running key with each button's own, and the working line under its header; the second
              has none of it;
              exclusive= that is not a bool is refused
        """
        def page(*actions):
            return str(ui.dashboard(lambda: ui.record(
                title="Plan", sections=[ui.section("Files", ui.button("Export", PlanTool.export))],
                actions=list(actions)))())

        held = page(ui.button("Send the plan", PlanTool.send_plan), ui.button("Rename", PlanTool.rename))
        busy = "{words} is running. Try again when it has finished."
        for needle in (f'rfdsI18n.t("{busy}", "{busy}"',
                       'ui_exclusive_rx_state_?.["key"]', '=== "PlanTool.rename"', '=== "PlanTool.export"',
                       'ui_exclusive_rx_state_?.["working"]'):
            with self.subTest(needle=needle):
                self.assertIn(needle, held.replace("?.valueOf?.()", ""))
        free = page(ui.button("Rename", PlanTool.rename))
        self.assertNotIn("ui_exclusive_rx_state_", free, "a page without an exclusive handler is built as before")
        self.assertNotIn("ui_exclusive_rx_state_", str(ui.section("Files", ui.button("Export", PlanTool.export)).build(
            Build(page="plain"))))
        for call in (lambda: ui.job(exclusive="yes"), lambda: ui.action(exclusive=1)):
            with self.subTest(call=call):
                with self.assertRaises(TypeError):
                    call()
