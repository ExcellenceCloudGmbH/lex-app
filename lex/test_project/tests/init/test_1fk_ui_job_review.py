"""@ui.job(confirm=ui.review(...)): what the person reviewed is what runs, exactly once, and nothing runs without it.

Intent: a write that changes another system must be reviewed first: the facts it will act on, the boxes the person
must tick, the word they must type. A button's confirm= question is only a dialog in the browser; a review is
enforced on the server with a one-time key bound to the tab, the person, the job and its arguments. A regression
runs the write twice from one review, runs it from a forged or stale key, runs it with no review at all, or runs
something other than what was shown.
Cluster 1fk -- scenarios 1.1176-1.1183. Type: U.
Covers: lex/lex_app/reflex/ui/review.py, lex/lex_app/reflex/ui/pages/jobparts.py (ReviewView, review_dialog),
lex/lex_app/reflex/ui/handlers.py (job confirm=, job_handler), lex/lex_app/reflex/ui/pages/vocab.py (Button.click).
Run: python -m lex pytest lex/test_project/tests/init/test_1fk_ui_job_review.py -v
"""

from __future__ import annotations

import asyncio
import pickle
import time
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, results, review, runs, testing, workspace
from lex.lex_app.reflex.ui.pages import jobparts, kinds
from lex.lex_app.reflex.ui.pages.parts import Build, PageError

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1fk")
SENT: list = []
STALE = "This review is no longer current. Open it again."


class PlanState(ui.State):
    """A reviewed write, and one whose review cannot be read."""

    def _plan_summary(self, plan_id: str):
        self.workspace(TOOL)["read"] = plan_id              # a summary may use the job's area
        return ui.summary(ui.fact("Plan", plan_id), ui.fact("Units", 3), value={"plan": plan_id, "units": [1, 2, 3]})

    def _broken_summary(self, plan_id: str):
        raise RuntimeError("the other system is away")

    @ui.job(workspace=TOOL, claim="write",
            confirm=ui.review("Send the plan", summary="_plan_summary", acknowledge=["I checked the amounts"],
                              type_word="SEND", snapshot=True))
    def send(self, plan_id: str, reviewed=None):
        SENT.append((plan_id, reviewed))

    @ui.job(confirm=ui.review("Send the other plan", summary="_broken_summary"))
    def send_other(self, plan_id: str):
        SENT.append(("other", plan_id))

    def _unit_summary(self, unit: int):
        return [ui.fact("Unit", unit, kind="number")]

    @ui.job(confirm=ui.review("Send the unit", summary="_unit_summary"))
    def send_unit(self, unit: int):
        SENT.append(("unit", unit))

    def _slow_summary(self, plan_id: str):
        time.sleep(0.4)
        return ui.summary(ui.fact("Plan", plan_id), value={"plan": plan_id})

    @ui.job(workspace=TOOL, confirm=ui.review("Send slowly", summary="_slow_summary", snapshot=True))
    def send_slow(self, plan_id: str, reviewed=None):
        SENT.append(("slow", plan_id))


DIALOG = "plan-review"


def _toasts(h) -> list:
    """The toasts the person was shown."""
    return [one for one in h.results if isinstance(one, results.Toast)]


def area_names(h) -> list:
    """What anna's area of the tool holds, by name."""
    area = workspace.find(TOOL.name, tab=h.token, owner="anna")
    return [] if area is None else list(area._values)


def _refused(h) -> str:
    """The latest refusal the person was told."""
    return next((o.message for o in reversed(h.outcomes) if o.kind == "refused"), "")
JOB = "PlanState.send"
#: What a review names its job by: the module-qualified id (two modules may both have a PlanState).
JOB_ID = f"{__name__}.{JOB}"


class TestCluster01fk_Review(SimpleTestCase):
    """Cluster 1fk: reviews."""

    def setUp(self):
        workspace.clear()
        private.clear()
        review.clear()
        SENT.clear()

    async def _open(self, h, plan_id="P-7", job=JOB_ID):
        await (await h.send(jobparts.ReviewView, "open", dialog=DIALOG, job=job, args=[plan_id])).wait_all()
        return await h._state(jobparts.ReviewView)

    async def _confirm(self, h, *, tick=True, word="SEND"):
        if tick:
            await (await h.send(jobparts.ReviewView, "tick", index=0, value=True))
        await (await h.send(jobparts.ReviewView, "set_typed", value=word))
        await (await h.send(jobparts.ReviewView, "confirm")).wait_all()

    async def _straight(self, h, key=None, plan_id="P-7"):
        """The job's event sent straight to the server, as a script could, with or without a key."""
        arguments = {"plan_id": plan_id} if key is None else {"plan_id": plan_id, "ui_review": key}
        await (await h.send(PlanState, "send", **arguments)).wait_all()

    def test_01_1176_facts_shown_from_the_server(self):
        """
        Scenario 1.1176: opening the review runs the summary on the server and shows its facts and checks
        Given: anna's tab is open
        When: the review of send("P-7") opens; then the review of a job whose summary fails opens
        Then: facts [("Plan","P-7"),("Units","3")], one box to tick, the word asked; Confirm not ready; the facts
              are never in the stored state; a failing summary is a toast and its dialog stays closed
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                view = await self._open(h)
                self.assertEqual(view.asking, DIALOG)
                self.assertEqual(view.title, "Send the plan")
                self.assertEqual([(f["label"], f["value"]) for f in view.facts], [("Plan", "P-7"), ("Units", "3")])
                self.assertEqual(list(view.acknowledge), ["I checked the amounts"])
                self.assertEqual(list(view.ticked), [False])
                self.assertEqual(view.type_word, "SEND")
                self.assertFalse(view.ready, "not ready before the box and the word")
                self.assertNotIn(b"P-7", pickle.dumps(view.__getstate__()["facts"]), "facts are never stored")
                self.assertEqual(view.__getstate__()["facts"], [])
                self.assertEqual(workspace.find(TOOL.name, tab=h.token, owner="anna")["read"], "P-7",
                                 "the summary ran as anna, in her area")
                await (await h.send(jobparts.ReviewView, "tick", index=0, value=True))
                await (await h.send(jobparts.ReviewView, "set_typed", value="SEND"))
                self.assertTrue((await h._state(jobparts.ReviewView)).ready)

                with self.assertLogs("lex.lex_app.reflex.ui.handlers", level="ERROR"):
                    view = await self._open(h, job=f"{__name__}.PlanState.send_other")
                self.assertEqual(view.asking, "", "a failing summary leaves the dialog closed")
                self.assertEqual(view.facts, [])
                self.assertTrue(_toasts(h) and _toasts(h)[-1].message.startswith("Something went wrong. Reference:"),
                                _toasts(h))
                self.assertEqual(SENT, [])

        asyncio.run(scenario())

    def test_01_1177_confirm_runs_once_with_the_snapshot(self):
        """
        Scenario 1.1177: a confirmed review runs the job once, with what was reviewed as reviewed=
        Given: the review of send("P-7") is open
        When: the box is ticked, SEND typed, Confirm pressed
        Then: SENT == [("P-7", {"plan": "P-7", "units": [1, 2, 3]})]; the dialog closed; the snapshot left the area;
              a job whose argument is an int, reviewed with it given as the text "7", runs once with 7
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                key = (await self._open(h))._key
                area = workspace.find(TOOL.name, tab=h.token, owner="anna")
                self.assertEqual(area.get(("review", key)), {"plan": "P-7", "units": [1, 2, 3]},
                                 "the reviewed value waits in the job's area")
                await self._confirm(h)
                self.assertEqual(SENT, [("P-7", {"plan": "P-7", "units": [1, 2, 3]})])
                view = await h._state(jobparts.ReviewView)
                self.assertEqual((view.asking, view.facts, view._key), ("", [], ""))
                self.assertNotIn(("review", key), area, "spent: the snapshot is gone")
                self.assertNotIn(JOB, (await h.fields(PlanState))["ui_failed"])

                view = await self._open(h, plan_id="7", job=f"{__name__}.PlanState.send_unit")   # the browser sent text
                self.assertEqual([(f["label"], f["value"]) for f in view.facts], [("Unit", "7")])
                await (await h.send(jobparts.ReviewView, "confirm")).wait_all()
                self.assertEqual(SENT[1:], [("unit", 7)], "the key was bound to the call as the job receives it")
                self.assertEqual(_refused(h), "")

        asyncio.run(scenario())

    def test_01_1178_server_checks_ticks_and_word(self):
        """
        Scenario 1.1178: Confirm without the box ticked, or with the wrong word, does not start the job
        Given: the review of send("P-7") is open
        When: Confirm with no tick; Confirm with "send"; then the box and SEND
        Then: SENT stays empty both times and the review stays open; the right box and word then run it
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await self._open(h)
                await self._confirm(h, tick=False)
                self.assertEqual((await h._state(jobparts.ReviewView)).asking, DIALOG)
                await self._confirm(h, tick=True, word="send")
                self.assertEqual(SENT, [], "the server checked the box and the word")
                self.assertEqual((await h._state(jobparts.ReviewView)).asking, DIALOG, "still open: fix and confirm")
                await self._confirm(h, tick=True, word="SEND")
                self.assertEqual(len(SENT), 1)

        asyncio.run(scenario())

    def test_01_1179_second_press_with_the_same_key_ignored(self):
        """
        Scenario 1.1179: sending the job again with the spent key is ignored, without a message; a start refused
        after Confirm (busy) ends the review
        Given: the review is confirmed while another operation holds the job's claim "write"
        When: Confirm; the claim is released; the job's event is sent with that key; then the review is opened and
              confirmed again, Confirm is pressed once more, and the job's event is sent twice with the spent key
        Then: Confirm is refused as busy and nothing runs; the refused review's snapshot left the area and its key
              is refused as no longer current; the new review runs send once; the later Confirm and presses are
              ignored: SENT has one entry, no further message, nothing is left running, the claim is free
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                key = (await self._open(h))._key
                area = workspace.find(TOOL.name, tab=h.token, owner="anna")
                other = workspace.Operation(label="Reading the plan", tab=h.token)
                self.assertTrue(workspace.try_take(area, "write", other)[0])
                await self._confirm(h)
                self.assertEqual(SENT, [])
                self.assertEqual(_refused(h), "Reading the plan is running in this tab. Try again when it has finished.")
                self.assertNotIn(("review", key), area, "the refused review's snapshot is gone")
                workspace.release(area, "write", other)
                await self._straight(h, key)
                self.assertEqual(SENT, [], "the refused review's key ended with it")
                self.assertEqual((await h.fields(PlanState))["ui_failed"].get(JOB), STALE)

                key = (await self._open(h))._key
                await self._confirm(h)
                self.assertEqual(SENT, [("P-7", {"plan": "P-7", "units": [1, 2, 3]})], "a new review, once")
                h.outcomes.clear()
                h.results.clear()
                await (await h.send(jobparts.ReviewView, "confirm")).wait_all()   # a second Confirm, queued
                await self._straight(h, key)
                await self._straight(h, key)
                self.assertEqual(len(SENT), 1, "a spent key runs nothing")
                fields = await h.fields(PlanState)
                self.assertFalse(fields["ui_running"].get(JOB))
                self.assertEqual(h.outcomes, [], "ignored without a message")
                self.assertEqual(_toasts(h), [], "no stale toast for the second Confirm")
                area = workspace.find(TOOL.name, tab=h.token, owner="anna")
                taken, _ = workspace.try_take(area, "write", object())
                self.assertTrue(taken, "the ignored presses released the claim")

        asyncio.run(scenario())

    def test_01_1180_stale_foreign_or_forged_keys_refused(self):
        """
        Scenario 1.1180: a key past 15 minutes, another person's key, and a made-up key are refused in words
        Given: anna's review of send("P-7") is open and its box ticked and word typed
        When: send("P-7", ui_review=<each>) is sent straight to the server: anna's key 15 minutes and a second
              later; a key issued and armed for bob on anna's tab; "made-up"; and Confirm pressed on the late key
        Then: SENT stays empty; ui_failed["PlanState.send"] is "This review is no longer current. Open it again."
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                key = (await self._open(h))._key
                late = review._now() + review.KEY_SECONDS + 1
                with mock.patch.object(review, "_now", return_value=late):
                    await self._straight(h, key)
                self.assertEqual((await h.fields(PlanState))["ui_failed"].get(JOB), STALE, "stale")

                call = runs.call_key(PlanState.send.fn.__ui_fn__, ("P-7",), {})
                bobs = review.issue(tab=h.token, owner="bob", job=JOB_ID, call=call)
                self.assertTrue(review.arm(bobs, tab=h.token, owner="bob", ticked=0, typed=""))
                await self._straight(h, bobs)
                self.assertEqual(_refused(h), STALE)
                self.assertEqual((await h.fields(PlanState))["ui_failed"].get(JOB), STALE, "another person's")

                h.outcomes.clear()
                await self._straight(h, "made-up")
                self.assertEqual(_refused(h), STALE, "forged")

                h.outcomes.clear()
                with mock.patch.object(review, "_now", return_value=late):
                    await self._confirm(h)
                self.assertEqual(_toasts(h)[-1].message, STALE, "Confirm on a late review says so")
                self.assertEqual((await h._state(jobparts.ReviewView)).asking, "", "and closes it")
                self.assertEqual(SENT, [])

        asyncio.run(scenario())

    def test_01_1181_no_key_no_run(self):
        """
        Scenario 1.1181: the job cannot start without a review, even by an event sent straight to the server
        Given: anna's tab is open
        When: send("P-7") is sent with no ui_review; then with reviewed= forged; then with a key armed for
              send("P-8") but sent for send("P-7")
        Then: SENT stays empty; the stale-review refusal is shown each time; the claim is free again
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await self._straight(h)
                self.assertEqual(_refused(h), STALE)
                self.assertEqual((await h.fields(PlanState))["ui_failed"].get(JOB), STALE)

                h.outcomes.clear()
                await (await h.send(PlanState, "send", plan_id="P-7", reviewed={"plan": "forged"})).wait_all()
                self.assertEqual(_refused(h), STALE, "a value of its own is no review")

                h.outcomes.clear()
                call = runs.call_key(PlanState.send.fn.__ui_fn__, ("P-8",), {})
                other = review.issue(tab=h.token, owner="anna", job=JOB_ID, call=call)
                self.assertTrue(review.arm(other, tab=h.token, owner="anna", ticked=0, typed=""))
                await self._straight(h, other, plan_id="P-7")
                self.assertEqual(_refused(h), STALE, "a key binds its arguments")
                self.assertEqual(SENT, [])
                area = workspace.reach_for(TOOL, tab=h.token, owner="anna")
                taken, _ = workspace.try_take(area, "write", object())
                self.assertTrue(taken, "no refusal left the claim taken")

        asyncio.run(scenario())

    def test_01_1182_cancel_ends_the_key(self):
        """
        Scenario 1.1182: cancelling the dialog makes its key unusable
        Given: the review of send("P-7") is open, its box ticked and word typed
        When: the review is cancelled, and the job is then sent with that key; Confirm is then pressed; then a
              review whose summary is slow is cancelled while its summary runs
        Then: refused as no longer current; nothing runs; the snapshot left the area; the dialog is closed; the slow
              review never opens, and its key and snapshot are gone
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                key = (await self._open(h))._key
                await (await h.send(jobparts.ReviewView, "tick", index=0, value=True))
                await (await h.send(jobparts.ReviewView, "set_typed", value="SEND"))
                await (await h.send(jobparts.ReviewView, "cancel", open=False)).wait_all()
                view = await h._state(jobparts.ReviewView)
                self.assertEqual((view.asking, view._key), ("", ""))
                self.assertNotIn(("review", key), workspace.find(TOOL.name, tab=h.token, owner="anna"))
                self.assertFalse(review.arm(key, tab=h.token, owner="anna", ticked=1, typed="SEND"))
                await self._straight(h, key)
                self.assertEqual(_refused(h), STALE)
                await (await h.send(jobparts.ReviewView, "confirm")).wait_all()
                self.assertEqual(SENT, [])

                opening = await h.send(jobparts.ReviewView, "open", dialog=DIALOG, job=f"{__name__}.PlanState.send_slow",
                                       args=["P-9"])
                await asyncio.sleep(0.1)                       # its summary is running
                await (await h.send(jobparts.ReviewView, "cancel", open=False)).wait_all()
                await opening.wait_all()
                view = await h._state(jobparts.ReviewView)
                self.assertEqual((view.asking, view._key, view.facts), ("", "", []), "a cancelled review stays shut")
                self.assertEqual(review._KEYS, {}, "its key was dropped")
                self.assertFalse([name for name in area_names(h) if isinstance(name, tuple)], "and its snapshot")

        asyncio.run(scenario())

    def test_01_1183_bad_combinations_stop_start_up(self):
        """
        Scenario 1.1183: snapshot=True without workspace= or without a reviewed parameter, a question as the job's
        confirm=, a handler as summary=, and a button confirm= on a reviewed job stop start-up; a reviewed job's
        button opens its review
        Given: PlanState.send is reviewed
        When: @ui.job(confirm=ui.review(..., snapshot=True)) without workspace=; the same with workspace= on a body
              without reviewed; ui.review(summary=PlanState.send_other); @ui.job(confirm="Send it?");
              a page with ui.button("Send", PlanState.send, "P-7", confirm="Send it?"); the same page without
              the button's confirm=
        Then: TypeError naming workspace=; TypeError naming reviewed=; TypeError asking for the method's name;
              TypeError naming ui.review; PageError naming the button and ui.review;
              the page builds, the button opens the review (ReviewView.open) and the review dialog is on the page
        """
        with self.assertRaises(TypeError) as raised:
            ui.job(confirm=ui.review("Send the plan", summary="_plan_summary", snapshot=True))
        self.assertIn("workspace=", str(raised.exception))

        def body(self, plan_id: str):
            return None

        body.__qualname__ = "PlanState.body"
        with self.assertRaises(TypeError) as raised:
            ui.job(workspace=TOOL, confirm=ui.review("Send the plan", summary="_plan_summary", snapshot=True))(body)
        self.assertIn("reviewed=", str(raised.exception))
        for handler in (PlanState.send_other, PlanState.send_other.fn):
            with self.subTest(summary=handler), self.assertRaises(TypeError) as raised:
                ui.review("Send the plan", summary=handler)
            self.assertIn("summary=\"_plan_summary\"", str(raised.exception))
        self.assertEqual(ui.review("Send", summary=lambda self, plan_id: []).title, "Send", "a plain function")
        with self.assertRaises(TypeError) as raised:
            ui.job(confirm="Send it?")
        self.assertIn("ui.review", str(raised.exception))
        with self.assertRaises(ValueError):
            ui.review("", summary="_plan_summary")

        ctx = Build(page="plan", route="/plan")

        def page(**button):
            return kinds.record(title="Plan", sections=[kinds.section("Send", ui.text("Ready."))],
                                actions=[ui.button("Send", PlanState.send, "P-7", **button)])

        with self.assertRaises(PageError) as wrong:
            page(confirm="Send it?").build(ctx)
        self.assertIn("`Send`", str(wrong.exception))
        self.assertIn("ui.review", str(wrong.exception))

        built = page(tone="danger").build(Build(page="plan", route="/plan"))
        shown = str(built)
        view = jobparts.ReviewView.get_full_name()
        self.assertIn(f'{view}.open", ({{ ["dialog"] : "plan-review-', shown, "the button opens the review")
        self.assertIn('id:"plan-review-', shown, "the review dialog is on the page")
        self.assertIn(f"{view.replace('.', '__')}.ready_rx_state_", shown, "Confirm waits for the boxes and the word")
        self.assertNotIn(f"{PlanState.get_full_name()}.send", shown, "the page never runs the job itself")
