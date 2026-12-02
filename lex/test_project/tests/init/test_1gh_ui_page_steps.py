"""ui.steps, ui.step(body=), ui.next_bar: a process walked through on one page, the open step in the address.

Intent: a tool's work comes in stages -- choose the plan, review it, send it. Written by hand that is a step counter,
a stepper fed from it, a guard on every step's handler, reading ?step= on load and writing it back, and a sticky bar.
Declared as steps, each step says when it is done and why it is locked; the open step is the server's and the
address's; a locked step is refused on the server whichever way it is asked for; changing the step is not a new
visit (the page's loads do not run again, nothing it shows is dropped). A regression opens a locked step from a link
or a click, loses the step on a reload, starts the page over on every step, or mixes a wizard's steps with a page's.
Cluster 1gh -- scenarios 1.1271-1.1274. Type: U.
Covers: lex/lex_app/reflex/ui/pages/steps.py (Steps, steps, NextBar, next_bar, follow, open_step, only_moved),
lex/lex_app/reflex/ui/pages/forms.py (step body=/done=/locked=), lex/lex_app/reflex/ui/state.py (ui_steps,
ui_step_open, ui_open).
Run: python -m lex pytest lex/test_project/tests/init/test_1gh_ui_page_steps.py -v
"""

from __future__ import annotations

import asyncio

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import handlers, testing
from lex.lex_app.reflex.ui.pages import steps as page_steps
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init


class PlanState(ui.State):
    """A plan chosen, then reviewed, then sent."""

    plan: str = ""
    next_words: str = "Choose a plan to go on."
    opened: int = 0

    @ui.load(keep=("plan", "opened"))
    def open_plan(self):
        self.opened += 1

    @rx.var
    def why_review_waits(self) -> str:
        return "" if self.plan else "Choose a plan first."

    @rx.var
    def chosen(self) -> bool:
        return bool(self.plan)

    @ui.action
    def choose(self, plan: str):
        self.plan = plan
        return ui.goto("?step=review")

    @ui.action
    def go_on(self):
        return ui.goto("?step=review")

    @ui.action
    def save(self, values):
        self.plan = values["a"]


def plan_page():
    return ui.record(title="Plan", load=PlanState.open_plan, sections=[ui.section("Plan", ui.steps([
        ui.step("Choose the plan", body=[ui.button("Take the north plan", PlanState.choose, "north")],
                done=PlanState.chosen),
        ui.step("Review", body=[ui.text("The plan reads well.")], locked=PlanState.why_review_waits),
        ui.step("Send", body=[ui.text("Send it.")]),
    ], bar=ui.next_bar(PlanState.next_words, ui.button("Continue", PlanState.go_on))))])


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _session(steps):
    async def scenario():
        async with testing.Harness() as harness:
            await harness.open_tab("/plan")
            return await steps(harness)

    return asyncio.run(scenario())


async def _open(harness, url: str, *, connection: str = "c1") -> list:
    """The browser is on ``url`` over the socket ``connection`` (another one: the page was reloaded) and opens it."""
    data = {"pathname": "/plan", "asPath": url, "query": {}, "sid": connection}
    await (await harness.send(rx.State, "hydrate", _router_data=data))
    before = len(harness.results)
    await (await harness.send(State, "ui_open", page="/plan", _router_data=data))
    await asyncio.sleep(0.1)                    # the loads the opener started
    return harness.results[before:]


class TestCluster01gh_PageSteps(SimpleTestCase):
    """Cluster 1gh: steps on a page."""

    def setUp(self):
        page_steps._STEPS.pop("/plan", None)
        self.text = _text(plan_page().build(Build(page="plan", route="/plan")))
        handlers.register_page("/plan", [PlanState.open_plan], [], "")

    def test_01_1271_the_steps_list_marks_and_one_body_and_the_bar(self):
        """
        Scenario 1.1271: RFDS's stepper with each step's mark, the open step's body only, a locked reason, the bar
        Given: three steps; the first done by PlanState.chosen, the second locked by PlanState.why_review_waits
        When: the page is built
        Then: a stepper of three steps whose clicks send State.ui_step_open; statuses from the open step (the
              server's ui_steps for /plan, else the first), the locked reason and the done mark; each body shown
              only while its step is open; the locked reason under the list; RFDS's sticky bar with the sentence and
              Continue as the primary button
        """
        for needle, why in (('"data-slot":"rfds-stepper"', "RFDS's stepper"),
                            ('rfdsI18n.t("Choose the plan", "Choose the plan"', "the first step's title"),
                            ("ui_step_open", "a click asks the server"),
                            ('ui_steps_rx_state_?.["/plan"]', "the open step is the server's"),
                            ("'locked'", "a locked mark"), ("'complete'", "a done mark"),
                            ("why_review_waits", "the locked reason"), ("chosen_rx_state_", "the done value"),
                            ('"data-lex-step":"review"', "each body by its step's id"),
                            # batch L (V5): one quiet line, the next locked step's reason, not one line per step
                            ('"data-lex-step-locked":"next"', "the locked reason under the list"),
                            ('"data-rfds-sticky":"true"', "RFDS's sticky bar"),
                            ("next_words_rx_state_", "the bar's sentence from the state"),
                            ('rfdsI18n.t("Continue", "Continue"', "its button")):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.text, why)
        spec = page_steps.of("/plan")
        self.assertEqual((spec.query, spec.ids), ("step", ("choose-the-plan", "review", "send")))

    def test_02_1272_the_address_opens_a_step_a_locked_one_is_refused_and_no_new_visit(self):
        """
        Scenario 1.1272: ?step= opens a step on the server; a locked one is refused; a step change is not a visit
        Given: the plan page opened on /plan (no plan yet: Review is locked)
        When: the address becomes ?step=review; a click asks for Review; the plan is chosen (its handler goes to
              ?step=review); the address becomes ?step=nonsense; a reload on ?step=send
        Then: the first step stays open, the address is put back to it and the reason is a toast; the click is
              refused the same way; once chosen Review opens and the visit number does not change; an unknown step
              keeps Review; the reload keeps the step the address names
        """
        async def steps(h):
            out = {}
            await _open(h, "/plan")
            visit = int((await h._state(State)).ui_visit)
            said = await _open(h, "/plan?step=review")
            state = await h._state(State)
            out["locked link"] = (dict(state.ui_steps)["/plan"], [str(r) for r in said], int(state.ui_visit))
            before = len(h.results)
            await (await h.send(State, "ui_step_open", step=1))
            out["locked click"] = (dict((await h._state(State)).ui_steps)["/plan"], h.results[before:])
            await (await h.send(PlanState, "choose", plan="north"))
            out["goto"] = [r.path for r in h.results if isinstance(r, ui_goto_type())]
            await _open(h, "/plan?step=review")
            state = await h._state(State)
            out["open"] = (dict(state.ui_steps)["/plan"], int(state.ui_visit))
            await _open(h, "/plan?step=nonsense")
            out["unknown"] = dict((await h._state(State)).ui_steps)["/plan"]
            await (await h.send(State, "ui_step_open", step=2))
            out["clicked"] = dict((await h._state(State)).ui_steps)["/plan"]
            await _open(h, "/plan?step=send")
            out["click"] = dict((await h._state(State)).ui_steps)["/plan"]
            loads = (await h.fields(PlanState))["opened"]
            await _open(h, "/plan?step=send", connection="c2")      # reloaded: a new socket, the same address
            state = await h._state(State)
            out["reload"] = (dict(state.ui_steps)["/plan"], int(state.ui_visit), loads,
                             (await h.fields(PlanState))["opened"])
            out["visit"] = visit
            return out

        out = _session(steps)
        step, toasts, visit = out["locked link"]
        self.assertEqual(step, "choose-the-plan", "a locked step is not opened from the address")
        self.assertEqual(visit, out["visit"], "a step change is not a new visit")
        self.assertTrue(any("Choose a plan first." in one for one in toasts), toasts)
        self.assertEqual(out["locked click"][0], "choose-the-plan")
        self.assertTrue(any(getattr(r, "message", "") == "Choose a plan first." for r in out["locked click"][1]))
        self.assertIn("?step=review", out["goto"])
        self.assertEqual(out["open"], ("review", out["visit"]), "opened once chosen, still the same visit")
        self.assertEqual(out["unknown"], "review")
        self.assertEqual(out["clicked"], "review", "a click only asks for the address")
        self.assertEqual(out["click"], "send", "the address opens it")
        self.assertEqual(out["reload"], ("send", out["visit"], 1, 2),
                         "the reload keeps the step the address names; its loads run again, once; the same visit")

    def test_03_1273_the_address_helpers_keep_everything_else(self):
        """
        Scenario 1.1273: only the step parameter moves; everything else in the address stays
        When: the address goes from /plan?fund=3 to /plan?fund=3&step=review, and to /plan?fund=4&step=review
        Then: the first is a step change only, the second is not; setting the step keeps fund=3
        """
        self.assertTrue(page_steps.only_moved("/plan", "/plan?fund=3", "/plan?fund=3&step=review"))
        self.assertFalse(page_steps.only_moved("/plan", "/plan?fund=3", "/plan?fund=4&step=review"))
        self.assertFalse(page_steps.only_moved("/other", "/other", "/other?step=review"), "a page without steps")
        self.assertEqual(page_steps.address("/plan?fund=3&step=a", "step", "send"), "/plan?fund=3&step=send")

    def test_04_1274_steps_declared_wrongly_are_refused(self):
        """
        Scenario 1.1274: a step with fields and a body, a page step in a form, a wizard step in ui.steps, one step,
        two titles alike, steps without an address, done= not a state value, a second ui.steps on a page
        Then: each is refused saying what to write; a wizard (ui.step(fields=)) is built as before
        """
        with self.assertRaises(TypeError):
            ui.step("Both", fields=[ui.field("a")], body=[ui.text("b")])
        with self.assertRaises(TypeError):
            ui.step("Neither")
        with self.assertRaises(TypeError):
            ui.step("Wizard", fields=[ui.field("a")], done=PlanState.chosen)

        def build(part, route="/wrong"):
            page_steps._STEPS.pop(route, None)
            return ui.record(title="Wrong", sections=[ui.section("Steps", part)]).build(Build(page="wrong",
                                                                                             route=route))

        two = [ui.step("A", body=[ui.text("a")]), ui.step("B", body=[ui.text("b")])]
        cases = [(ui.steps([ui.step("A", body=[ui.text("a")])]), "has 1 step"),
                 (ui.steps([ui.step("A", body=[ui.text("a")]), ui.step("a", body=[ui.text("b")])]), "both called"),
                 (ui.steps([ui.step("A", body=[ui.text("a")]), ui.step("B", fields=[ui.field("x")])]),
                  "a wizard's step"),
                 (ui.steps([ui.step("A", body=[ui.text("a")], done=True), ui.step("B", body=[])]), "`done=`")]
        for part, needle in cases:
            with self.subTest(needle=needle), self.assertRaises(PageError) as caught:
                build(part)
            self.assertIn(needle, str(caught.exception))
        with self.assertRaises(PageError) as caught:
            ui.embed(ui.section("Steps", ui.steps(two)), name="no-address")
        self.assertIn("no address", str(caught.exception))
        build(ui.steps(two), route="/twice")
        with self.assertRaises(PageError) as caught:
            ui.record(title="Twice", sections=[ui.section("Other", ui.steps(
                [ui.step("C", body=[ui.text("c")]), ui.step("D", body=[ui.text("d")])]))]).build(
                Build(page="twice", route="/twice"))
        self.assertIn("second `ui.steps`", str(caught.exception))
        with self.assertRaises(PageError) as caught:
            ui.form(title="Wizard", submit=PlanState.save, steps=two).build(Build(page="wizard", route="/wizard"))
        self.assertIn("page's step, in a form", str(caught.exception))


def ui_goto_type():
    from lex.lex_app.reflex.ui.results import Goto

    return Goto
