"""lex.ui final review, fix batch B5, fix round 1: a replayed start, a told Confirm's words, a button's own `view`.

Intent: the same reviewed job event sent twice (a replay) while the first start waits for its claim is that start,
not a second one: it is ignored, and the first start spends its key and runs. A Confirm told "... is running" because
the job's own run goes is a toast about that press only: once the run succeeds, the job is not shown as failed with
those words. A plain table button that passes `view` itself (`ui.button("Grid", State.show, "grid")`) builds: only a
button whose handler would need lex.ui to supply `view` is refused. A regression makes a replay end the first start's
key (nothing runs, "no longer current"), leaves "... is running" as a finished job's failure, or refuses a button that
gives its own value.
Cluster 1hr -- scenarios 1.1494-1.1496. Type: U (ui.testing.Harness, page builds).
Covers: lex/lex_app/reflex/ui/handlers.py (job start: _same_start, about_own, the wind-up's ui_failed),
lex/lex_app/reflex/ui/runs.py (Run.review, active), lex/lex_app/reflex/ui/pages/table_parts.py (view_only_when_held).
Run: python -m lex pytest lex/test_project/tests/init/test_1hr_ui_reviews_keys_round_1.py -v
"""

from __future__ import annotations

import asyncio
import threading

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, results, review, testing, workspace
from lex.lex_app.reflex.ui.pages import jobparts
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SENT: list = []
STALE = "This review is no longer current. Open it again."
AGAIN = "is running. Open the review again when it has finished."
ROWS = [{"id": 1, "name": "Ada"}, {"id": 2, "name": "Grace"}]
CHIPS = ui.chips("scope", {"mine": "For me", "all": "All"})
SLOT = ui.workspace("slot-1hr")
HOLD = threading.Event()
GATE = threading.Event()


class Round1(ui.State):
    """A reviewed job waiting for its claim, the claim's holder, and reviewed jobs that run a while."""

    @ui.rows
    def people(self, view):
        return ROWS

    def _facts(self, plan: str = ""):
        return [ui.fact("Plan", plan)]

    @ui.job(workspace=SLOT, claim="write")
    def hold_slot(self):
        SENT.append(("hold_slot",))
        HOLD.wait(5)

    @ui.job(workspace=SLOT, claim="write", wait=5, confirm=ui.review("Book", summary="_facts"))
    def book(self, plan: str = ""):
        SENT.append(("book", plan))

    @ui.job(confirm=ui.review("Pay", summary="_facts"))
    def pay(self, plan: str = ""):
        SENT.append(("pay", plan))
        GATE.wait(5)

    @ui.job(exclusive=True, confirm=ui.review("Send", summary="_facts"))
    def send(self, plan: str = ""):
        SENT.append(("send", plan))
        GATE.wait(5)

    @ui.action
    def show(self, view):
        SENT.append(("show", view))

    @ui.action
    def open_as(self, key, view):
        SENT.append(("open_as", key, view))


JOB = f"{__name__}.Round1"


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


async def _until(check, seconds: float = 5.0) -> bool:
    for _ in range(int(seconds / 0.02)):
        if check():
            return True
        await asyncio.sleep(0.02)
    return check()


def _session(steps, route="/round1"):
    async def scenario():
        async with testing.Harness(user="anna") as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route))
            return await steps(h)

    return asyncio.run(scenario())


async def _confirm(h, job, plan):
    await (await h.send(jobparts.ReviewView, "open", dialog="d", job=f"{JOB}.{job}", args=[plan])).wait_all()
    key = (await h._state(jobparts.ReviewView))._key
    await (await h.send(jobparts.ReviewView, "confirm"))          # the job it hands on runs on: not awaited
    return key


class TestCluster01hr_ReviewsKeysRound1(SimpleTestCase):
    """Cluster 1hr: review B5, fix round 1."""

    def setUp(self):
        workspace.clear()
        private.clear()
        review.clear()
        SENT.clear()
        HOLD.clear()
        GATE.clear()

    def tearDown(self):
        HOLD.set()
        GATE.set()

    def test_01_1494_a_replayed_start_is_ignored_and_the_first_start_runs(self):
        """
        Scenario 1.1494 (review B5 N1): Round1.book is reviewed and waits up to 5 s for the claim "write"
        Given: Round1.hold_slot holds the claim; book's review for P-1 is confirmed (its start waits for the claim)
        When: the same job event, with the same armed key, is sent again; then the claim is freed
        Then: book ran once for P-1; nobody was told "... is running" or "This review is no longer current"
        """
        async def steps(h):
            await h.send(Round1, "hold_slot")
            await _until(lambda: ("hold_slot",) in SENT)
            key = await _confirm(h, "book", "P-1")
            await asyncio.sleep(0.3)                        # the first start waits for the claim
            await (await h.send(Round1, "book", plan="P-1", ui_review=key))
            await asyncio.sleep(0.3)
            HOLD.set()
            await _until(lambda: ("book", "P-1") in SENT)
            await asyncio.sleep(0.2)
            return _toasts(h)

        told = _session(steps)
        self.assertEqual(SENT.count(("book", "P-1")), 1, SENT)
        self.assertFalse([one for one in told if AGAIN in one or one == STALE], told)

    def test_02_1495_a_told_confirm_is_no_failure_once_the_run_succeeds(self):
        """
        Scenario 1.1495 (review B5 N2): a Confirm told "... is running" while the job's own run goes
        When: Round1.pay runs for P-1 and its review is confirmed again for P-1; Round1.send (exclusive) runs for P-1
              and its review is confirmed for P-2; then both runs end done
        Then: each second Confirm was told "... is running. Open the review again when it has finished."; once the
              runs ended, neither job is in the tab's failures
        """
        async def steps(h):
            told = []
            for job in ("pay", "send"):
                await _confirm(h, job, "P-1")
                await _until(lambda: (job, "P-1") in SENT)
                h.results.clear()
                await _confirm(h, job, "P-2" if job == "send" else "P-1")
                await _until(lambda: _toasts(h), 2.0)
                told.append(_toasts(h))
            GATE.set()
            for _ in range(150):                            # both runs end
                if not dict((await h._state(State)).ui_running):
                    break
                await asyncio.sleep(0.02)
            await asyncio.sleep(0.2)
            return told, dict((await h._state(State)).ui_failed)

        told, failed = _session(steps)
        self.assertEqual(SENT, [("pay", "P-1"), ("send", "P-1")])
        for one in told:
            self.assertTrue(any(text.endswith(AGAIN) for text in one), one)
        self.assertNotIn("Round1.pay", failed)
        self.assertNotIn("Round1.send", failed)

    def test_03_1496_a_plain_button_passing_view_itself_builds(self):
        """
        Scenario 1.1496 (review B5 N5): a table with chips
        When: it is built with a toolbar button ui.button("Grid", Round1.show, "grid") and a row button
              ui.button("Open", Round1.open_as, row["id"], "detail") -- both pass `view` themselves; then with
              ui.button("Show", Round1.show), which would need lex.ui to supply it
        Then: the first builds; the second stops the build naming `view`
        """
        ui.table(Round1.people, columns=["name"], filters=[CHIPS],
                 actions=[ui.button("Grid", Round1.show, "grid")],
                 row_actions=lambda row: [ui.button("Open", Round1.open_as, row["id"], "detail")]).build(
            Build(page="round1", route="/round1", caption="Round 1"))
        with self.assertRaises(PageError) as caught:
            ui.table(Round1.people, columns=["name"], filters=[CHIPS],
                     actions=[ui.button("Show", Round1.show)]).build(
                Build(page="round1b", route="/round1b", caption="Round 1"))
        self.assertIn("Round1.show` takes `view`", str(caught.exception))
