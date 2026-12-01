"""lex.ui final review, fix batch B5: reviews, one-time keys and the table's hand-over.

Intent: a review is bound to exactly what its job will run with, computed one way on both sides: a table's rows as
the table gives them (keys arrive as text), every value by its parameter's name, so a type hint or a parameter the
browser did not send never makes a confirmed review "no longer current"; the summary is called the way the job is.
A guarded handler's key is bound the same way whatever its first parameter is called. A confirmed review whose job
cannot start -- already running with those values, or another run holds the page -- tells the person and ends the
review (its key and snapshot), and a table's second press with other rows is another run, not a silent repeat. A key
lives 15 minutes from the review opening; an armed key 30 seconds; a key is armed only by its own tab and person;
one person's keys never push out another's. Only an action the table holds is given `view`: a plain toolbar or row
button taking it is refused at build. A form's file handed to a job refused late is not "in use" for good; a
ui.export's file handed over before its run failed is removed; `_drive` forgets its reporter even when cancelled
while the body cleans up. A regression makes a confirmed review never run, confirms silently without running,
lets a held-back event spend a key after its checks may have changed, lets a forged `view` through a plain button,
or leaves files that nobody can delete.
Cluster 1hq -- scenarios 1.1478-1.1492. Type: U (ui.testing.Harness, page builds; 1.1491 drives handlers._drive).
Covers: lex/lex_app/reflex/ui/review.py (call_of, ARMED_SECONDS, MOST_KEYS_PER_PERSON, arm), lex/lex_app/reflex/ui/
pages/jobparts.py (review_call, ReviewView.open), lex/lex_app/reflex/ui/handlers.py (job start: _claimed_as,
_again_refusal, review_pending, _spend_guard, prepared file, _drive), lex/lex_app/reflex/ui/state.py (_guarded_call),
lex/lex_app/reflex/ui/pages/table_parts.py (view_only_when_held), lex/lex_app/reflex/ui/pages/tables.py (_check),
lex/lex_app/reflex/ui/uploads.py (_SENT by run, ended), lex/lex_app/reflex/ui/forms.py (receive/done run=).
Run: python -m lex pytest lex/test_project/tests/init/test_1hq_ui_reviews_keys_handover.py -v
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import pathlib
import tempfile
import threading
import types
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import context, handlers, pools, private, results, review, table_actions, testing, uploads
from lex.lex_app.reflex.ui import workspace
from lex.lex_app.reflex.ui.pages import forms as page_forms
from lex.lex_app.reflex.ui.pages import jobparts, rows_table
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SENT: list = []
SEEN: list = []
STALE = "This review is no longer current. Open it again."
DIALOG_STALE = "This dialog is no longer current. Open it again."
AGAIN = "is running. Open the review again when it has finished."
ROWS = [{"id": 1, "name": "Ada"}, {"id": 2, "name": "Grace"}, {"id": 3, "name": "Alan"}]
CHIPS = ui.chips("scope", {"mine": "For me", "all": "All"})
PLANS = ui.workspace("plans-1hq")
FILES = ui.workspace("files-1hq")
EXPORTS = ui.workspace("exports-1hq")
GATE = threading.Event()
HOLD = threading.Event()
LOCK = threading.Event()
PDF = b"%PDF-1.7\n" + b"x" * 2000


class Pay(ui.State):
    """Reviewed actions on a table's rows: one with a type hint, one with a note and `view` last."""

    @ui.rows
    def people(self, view):
        return [row for row in ROWS if view["scope"] == "all" or row["id"] != 3]

    def _one(self, key: int):
        SEEN.append(("summary_one", key))
        return [ui.fact("Person", key)]

    @ui.job(confirm=ui.review("Pay one", summary="_one"))
    def pay_one(self, key: int):
        SENT.append(("pay_one", key))

    def _sent(self, view, keys):                         # by name: written in another order than the job
        SEEN.append(("summary_send", list(keys), dict(view)))
        return [ui.fact("Scope", view["scope"]), ui.fact("People", len(keys))]

    @ui.job(confirm=ui.review("Send", summary="_sent", note=ui.field("note", label="Note")))
    def send(self, keys, note="", view=None):
        SENT.append(("send", list(keys), note, dict(view)))

    @ui.job
    def export(self, keys):
        SENT.append(("export", list(keys)))
        GATE.wait(5)

    @ui.action
    def export_all(self, view=None):
        SEEN.append(("export_all", view))

    @ui.action
    def peek(self, key, view=None):
        SEEN.append(("peek", key, view))

    @ui.action
    def mark(self, keys, view):
        SEEN.append(("mark", keys, view))

    @ui.action
    def mark_group(self, group, view):
        SEEN.append(("mark_group", group, view))

    @ui.action
    def plain(self):
        SEEN.append(("plain",))


class Plans(ui.State):
    """Reviewed jobs that run a while: an exclusive one with a snapshot, a plain one, and a page holder."""

    def _plan(self, plan: str = ""):
        return ui.summary(ui.fact("Plan", plan), value={"plan": plan})

    def _facts(self, plan: str = ""):
        return [ui.fact("Plan", plan)]

    @ui.job(exclusive=True, workspace=PLANS, confirm=ui.review("Send the plan", summary="_plan", snapshot=True))
    def send_plan(self, plan: str = "", reviewed=None):
        SENT.append(("send_plan", plan))
        GATE.wait(5)

    @ui.job(confirm=ui.review("Pay", summary="_facts"))
    def pay(self, plan: str = ""):
        SENT.append(("pay", plan))
        GATE.wait(5)

    @ui.job(exclusive=True)
    def hold(self):
        SENT.append(("hold",))
        GATE.wait(5)

    def _big(self, plan: str = ""):
        return ui.summary(ui.fact("Plan", plan), value={"plan": plan, "pad": "x" * 5000})

    @ui.job(workspace=PLANS, confirm=ui.review("Store", summary="_big", snapshot=True))
    def store(self, plan: str = "", reviewed=None):
        SENT.append(("store", plan))


class Entries(ui.State):
    """A guarded handler whose first parameter is not called `self`."""

    @ui.action
    def purge(this, key: int):  # noqa: N805 - the point: the first parameter by position, whatever its name
        SENT.append(("purge", key))


class FileJobs(ui.State):
    """A form's job that waits for a claim, the job holding the claim, and an exclusive job taking the page."""

    @ui.job(workspace=FILES, claim="write")
    def hold_claim(self):
        SENT.append(("hold_claim",))
        HOLD.wait(5)

    @ui.job(workspace=FILES, claim="write", wait=5)
    def send_file(self, values):
        SENT.append(("send_file", values["statement"].name))

    @ui.job(exclusive=True)
    def lock_page(self):
        SENT.append(("lock_page",))
        LOCK.wait(5)


class Exports(ui.State):
    """A ui.export's job that hands its file over, then fails; and one that finishes."""

    @ui.job(workspace=EXPORTS)
    def build_broken(self):
        area = self.workspace(EXPORTS)
        yield ui.download(file=area.stage_file("broken.zip", b"PK-broken"))
        raise RuntimeError("the archive broke")

    @ui.job(workspace=EXPORTS)
    def build_fine(self):
        area = self.workspace(EXPORTS)
        return ui.download(file=area.stage_file("fine.zip", b"PK-fine"))


ui.export("Broken export", prepare=Exports.build_broken)
ui.export("Fine export", prepare=Exports.build_fine)

PAY = f"{__name__}.Pay"
PLAN = f"{__name__}.Plans"


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


def _table(**more):
    options = dict(select="many", filters=[CHIPS], actions=[ui.button("Send", Pay.send, needs="many"),
                                                           ui.button("Export", Pay.export, needs="many")])
    options.update(more)
    table = ui.table(Pay.people, columns=["name"], **options)
    table.build(Build(page="pay", route="/pay", caption="Pay"))
    return rows_table._CACHE_BY_TABLE[table]


def _token(state) -> str:
    return table_actions.TOKEN + state.get_full_name()


async def _until(check, seconds: float = 5.0) -> bool:
    for _ in range(int(seconds / 0.02)):
        if check():
            return True
        await asyncio.sleep(0.02)
    return check()


def _session(steps, route="/pay", user="anna"):
    async def scenario():
        async with testing.Harness(user=user) as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route))
            return await steps(h)

    return asyncio.run(scenario())


def _on_disk(area) -> list:
    folder = area._folder if area is not None else None
    return sorted(one.name for one in folder.iterdir() if not one.name.startswith(".")) if folder else []


class TestCluster01hq_ReviewsKeysHandover(SimpleTestCase):
    """Cluster 1hq: reviews, one-time keys and the table's hand-over."""

    def setUp(self):
        workspace.clear()
        private.clear()
        review.clear()
        SENT.clear()
        SEEN.clear()
        for gate in (GATE, HOLD, LOCK):
            gate.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {
            "LEX_UI_WORKSPACE_DIR": str(pathlib.Path(self.dir.name) / "ws"),
            "REFLEX_UPLOADED_FILES_DIR": str(pathlib.Path(self.dir.name) / "reflex-uploads")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)

    def tearDown(self):
        for gate in (GATE, HOLD, LOCK):
            gate.set()

    # -- R12: one way to compute the call a review's key is bound to ------------------------------------------

    def test_01_1478_a_reviewed_table_job_with_a_type_hint_runs_once_confirmed(self):
        """
        Scenario 1.1478 (S2-4): a reviewed needs="one" job whose parameter is `key: int`
        Given: a table whose toolbar runs Pay.pay_one(self, key: int) behind a review; Grace (row 2) ticked
        When: the review opens and Confirm is pressed
        Then: the summary got the key "2" (as text, as the table gives it); the job ran once with "2" -- the review's
              key was bound to the same values the job started with, never "no longer current"
        """
        state = _table(select="one", filters=[CHIPS], actions=[ui.button("Pay", Pay.pay_one, needs="one")])

        async def steps(h):
            await (await h.send(state, "open"))
            await (await h.send(state, "toggle_row", row_id="2"))
            await (await h.send(jobparts.ReviewView, "open", dialog="d", job=f"{PAY}.pay_one",
                                args=[_token(state)])).wait_all()
            await (await h.send(jobparts.ReviewView, "confirm")).wait_all()
            await _until(lambda: SENT)
            return _toasts(h)

        told = _session(steps)
        self.assertEqual(SEEN, [("summary_one", "2")])
        self.assertEqual(SENT, [("pay_one", "2")])
        self.assertNotIn(STALE, told)

    def test_02_1479_a_reviewed_table_job_with_a_note_and_view_last_runs_and_its_summary_takes_names(self):
        """
        Scenario 1.1479 (S10-2): Pay.send(self, keys, note="", view=None) with ui.review(note=...)
        Given: the chips at "mine", Ada ticked; the summary written `_sent(self, view, keys)` -- another order
        When: the review opens, and Confirm is pressed with the note "hello"
        Then: the summary got keys ["1"] and view {"scope": "mine"} by name (its facts say so); the job ran with
              keys ["1"], the note "hello" and the server's view -- no "no longer current"
        """
        state = _table()

        async def steps(h):
            await (await h.send(state, "open"))
            await (await h.send(state, "toggle_row", row_id="1"))
            await (await h.send(jobparts.ReviewView, "open", dialog="d", job=f"{PAY}.send",
                                args=[_token(state)])).wait_all()
            facts = [(one["label"], one["value"]) for one in (await h._state(jobparts.ReviewView)).facts]
            await (await h.send(jobparts.ReviewView, "confirm", values={jobparts.NOTE_FIELD: "hello"})).wait_all()
            await _until(lambda: SENT)
            return facts, _toasts(h)

        facts, told = _session(steps)
        self.assertEqual(SEEN, [("summary_send", ["1"], {"scope": "mine"})])
        self.assertEqual(facts, [("Scope", "mine"), ("People", "1")])
        self.assertEqual(SENT, [("send", ["1"], "hello", {"scope": "mine"})])
        self.assertNotIn(STALE, told)

    def test_03_1480_a_guarded_handler_whose_first_parameter_is_not_self_runs_once_confirmed(self):
        """
        Scenario 1.1480 (S2-10c): a ui.confirm(acknowledge=) guards Entries.purge(this, key: int)
        Given: a section with ui.button("Purge", Entries.purge, 3, confirm=ui.confirm(..., acknowledge=[...]))
        When: the button's question opens, its box is ticked and it is confirmed
        Then: purge ran once with 3 -- the key armed for the dialog and the one spent by the handler are the same
              call, though its first parameter is called `this`; nothing said the dialog is no longer current
        """
        ui.embed(ui.section("Entries", ui.button("Purge", Entries.purge, 3, confirm=ui.confirm(
            "Purge this entry?", acknowledge=["I exported it"]))), name="entries-1hq")
        dialog = next(ident for ident, (handler, _) in page_forms._ACKNOWLEDGED.items()
                      if handler.fn.__ui_fn__ is Entries.purge.fn.__ui_fn__)

        async def steps(h):
            await (await h.send(State, "ui_ask", dialog=dialog, args=[3]))
            await (await h.send(State, "ui_confirm", dialog=dialog, values={"ack_0": "on"})).wait_all()
            await _until(lambda: SENT, 1.0)
            return _toasts(h)

        told = _session(steps, route="/")
        self.assertEqual(SENT, [("purge", 3)])
        self.assertNotIn(DIALOG_STALE, told)

    # -- R13: a confirmed review that cannot start is told, and ends ------------------------------------------

    async def _confirmed(self, h, job, plan):
        await (await h.send(jobparts.ReviewView, "open", dialog="d", job=job, args=[plan])).wait_all()
        key = (await h._state(jobparts.ReviewView))._key
        await (await h.send(jobparts.ReviewView, "confirm"))    # the job it hands on runs on: not awaited
        return key

    def test_04_1481_an_exclusive_reviewed_job_confirmed_while_it_runs_is_told_and_its_review_ends(self):
        """
        Scenario 1.1481 (S2-2 A): Plans.send_plan is exclusive=True, reviewed with snapshot=True, running for P-1
        Given: its review for P-1 confirmed (the run is going and holds the page)
        When: its review is opened for P-2 and confirmed
        Then: nothing more ran; the person is told "Send plan is running. Open the review again when it has
              finished."; the second review's key is gone and its snapshot left the job's area
        """
        async def steps(h):
            await self._confirmed(h, f"{PLAN}.send_plan", "P-1")
            await _until(lambda: SENT)
            h.results.clear()
            key = await self._confirmed(h, f"{PLAN}.send_plan", "P-2")
            await _until(lambda: _toasts(h), 2.0)
            area = workspace.find(PLANS.name, tab=h.token, owner="anna")
            kept = list(area._values) if area is not None else []
            told = _toasts(h)
            GATE.set()
            return key, told, kept

        key, told, kept = _session(steps, route="/plans")
        self.assertEqual(SENT, [("send_plan", "P-1")])
        self.assertTrue(any(one.endswith(AGAIN) for one in told), told)
        self.assertNotIn(key, review._KEYS, "the review whose job could not start ends")
        self.assertNotIn(("review", key), kept, "its snapshot leaves the area")

    def test_05_1482_a_reviewed_job_confirmed_again_for_the_same_values_is_told_a_spent_key_is_still_ignored(self):
        """
        Scenario 1.1482 (S2-2 B): Plans.pay (reviewed, not exclusive) running for P-1
        When: its review is opened again for P-1 and confirmed; then the job's event is sent again with the first
              review's (spent) key
        Then: the second Confirm is told "Pay is running. Open the review again when it has finished." and its key
              is gone; the spent key's second event is ignored silently; the job ran once
        """
        async def steps(h):
            first = await self._confirmed(h, f"{PLAN}.pay", "P-1")
            await _until(lambda: SENT)
            h.results.clear()
            second = await self._confirmed(h, f"{PLAN}.pay", "P-1")
            await _until(lambda: _toasts(h), 2.0)
            told = _toasts(h)
            h.results.clear()
            await (await h.send(Plans, "pay", plan="P-1", ui_review=first))
            await asyncio.sleep(0.2)
            again = _toasts(h)
            GATE.set()
            return second, told, again

        second, told, again = _session(steps, route="/plans")
        self.assertEqual(SENT, [("pay", "P-1")])
        self.assertTrue(any(one.endswith(AGAIN) for one in told), told)
        self.assertNotIn(second, review._KEYS)
        self.assertEqual(again, [], "a second event with the spent key is a second press: ignored")

    def test_06_1483_a_reviewed_job_confirmed_while_another_holds_the_page_is_told_to_open_the_review_again(self):
        """
        Scenario 1.1483 (S2-2, early hold check): Plans.hold (exclusive) runs and holds the page
        When: Plans.pay's review is opened for P-9 and confirmed
        Then: pay did not run; the person is told "Hold is running. Open the review again when it has finished."
              (the review is used up, so "Try again" would be wrong); the review's key is gone
        """
        async def steps(h):
            await h.send(Plans, "hold")                   # started: the job runs on
            await _until(lambda: SENT)
            key = await self._confirmed(h, f"{PLAN}.pay", "P-9")
            await _until(lambda: _toasts(h), 2.0)
            told = _toasts(h)
            GATE.set()
            return key, told

        key, told = _session(steps, route="/plans")
        self.assertEqual(SENT, [("hold",)])
        self.assertIn(f"Hold {AGAIN}", told)
        self.assertNotIn(key, review._KEYS)

    def test_07_1484_a_second_press_with_other_rows_is_another_run_the_same_rows_a_repeat(self):
        """
        Scenario 1.1484 (S6-13): a needs="many" job Pay.export is running for Ada
        When: Ada is unticked and Grace ticked, Export pressed again; then pressed once more with Grace still ticked
        Then: a second run started for ["2"] (not ignored as a repeat of the token); the third press, the same rows
              as a running run, was ignored
        """
        state = _table()

        async def steps(h):
            await (await h.send(state, "open"))
            await (await h.send(state, "toggle_row", row_id="1"))
            await h.send(Pay, "export", keys=_token(state))
            await _until(lambda: SENT)
            await (await h.send(state, "toggle_row", row_id="1"))
            await (await h.send(state, "toggle_row", row_id="2"))
            await h.send(Pay, "export", keys=_token(state))
            await _until(lambda: len(SENT) > 1, 2.0)
            await h.send(Pay, "export", keys=_token(state))
            await asyncio.sleep(0.3)
            ran = list(SENT)
            GATE.set()
            return ran

        self.assertEqual(_session(steps), [("export", ["1"]), ("export", ["2"])])

    def test_08_1485_a_review_whose_later_step_fails_leaves_no_key(self):
        """
        Scenario 1.1485 (S3-13b): Plans.store's summary value does not fit the person's room
        Given: room for 1,000 bytes per person; a summary whose value is about 5,000
        When: its review opens
        Then: the person is told it failed (a toast), the review stays closed, and no key of the tab is left
        """
        async def steps(h):
            with mock.patch.object(private, "per_user", lambda: 1000):
                await (await h.send(jobparts.ReviewView, "open", dialog="d", job=f"{PLAN}.store",
                                    args=["P-1"])).wait_all()
            return _toasts(h), (await h._state(jobparts.ReviewView)).asking, set(review._BY_TAB.get((h.token, "anna"),
                                                                                                    ()))

        told, asking, keys = _session(steps, route="/plans")
        self.assertTrue(told, "the failure is told")
        self.assertEqual(asking, "")
        self.assertEqual(keys, set(), "the key issued before the failing step ends with it")

    # -- R37: the keys' lives, their owner, their cap -----------------------------------------------------------

    def test_09_1486_a_review_key_lives_15_minutes_from_opening(self):
        """
        Scenario 1.1486 (S9-7): the review's one-time key, with the clock moved
        When: a review is confirmed 14:59 after it opened; another 15:01 after it opened
        Then: the first ran; the second was told "This review is no longer current. Open it again." and did not run
        """
        now = [1000.0]

        async def steps(h):
            told = []
            for plan, after in (("P-1", 899.0), ("P-2", 901.0)):
                now[0] = 1000.0
                await (await h.send(jobparts.ReviewView, "open", dialog="d", job=f"{PLAN}.pay",
                                    args=[plan])).wait_all()
                now[0] = 1000.0 + after
                h.results.clear()
                await (await h.send(jobparts.ReviewView, "confirm"))
                await _until(lambda: (plan == "P-1" and SENT) or (plan == "P-2" and (_toasts(h) or len(SENT) > 1)),
                             2.0)
                told.append(_toasts(h))
                GATE.set()
            return told

        with mock.patch.object(review, "_now", lambda: now[0]):
            told = _session(steps, route="/plans")
        self.assertEqual(SENT, [("pay", "P-1")])
        self.assertEqual(told[1], [STALE])

    def test_10_1487_an_armed_key_lives_30_seconds(self):
        """
        Scenario 1.1487 (S2-6): an armed key held back -- the clock moves between arming and the start
        When: a review's Confirm arms its key and the job's event arrives 31 s later (29 s for the control); a
              ui.confirm(acknowledge=)'s confirmation arms its handler's key and the handler's event arrives 31 s
              later (29 s for the control)
        Then: the late review is "no longer current" and its job did not run; the late confirmation is "This dialog
              is no longer current" and purge did not run; both controls ran
        """
        ui.embed(ui.section("Entries", ui.button("Purge", Entries.purge, 3, confirm=ui.confirm(
            "Purge this entry?", acknowledge=["I exported it"]))), name="entries-1hq-2")
        dialog = next(ident for ident, (handler, _) in page_forms._ACKNOWLEDGED.items()
                      if handler.fn.__ui_fn__ is Entries.purge.fn.__ui_fn__)
        now = [1000.0]
        late = [0.0]
        arm, arm_for = review.arm, review.arm_for

        def arming(*args, **kwargs):            # the event is held back after the key was armed
            armed = arm(*args, **kwargs)
            now[0] += late[0]
            return armed

        def arming_for(*args, **kwargs):
            key = arm_for(*args, **kwargs)
            now[0] += late[0]
            return key

        async def steps(h):
            told = []
            for wait, plan in ((29.0, "P-1"), (31.0, "P-2")):
                late[0] = 0.0
                await (await h.send(jobparts.ReviewView, "open", dialog="d", job=f"{PLAN}.pay",
                                    args=[plan])).wait_all()
                late[0] = wait
                h.results.clear()
                await (await h.send(jobparts.ReviewView, "confirm"))
                await _until(lambda: (plan == "P-1" and SENT) or (plan == "P-2" and (_toasts(h) or len(SENT) > 1)),
                             2.0)
                told.append(_toasts(h))
                GATE.set()
            for wait, key in ((29.0, 3), (31.0, 4)):
                late[0] = 0.0
                await (await h.send(State, "ui_ask", dialog=dialog, args=[key]))
                late[0] = wait
                h.results.clear()
                await (await h.send(State, "ui_confirm", dialog=dialog, values={"ack_0": "on"})).wait_all()
                await _until(lambda: _toasts(h) or ("purge", key) in SENT, 1.0)
                told.append(_toasts(h))
            return told

        with mock.patch.object(review, "_now", lambda: now[0]), mock.patch.object(review, "arm", arming), \
                mock.patch.object(review, "arm_for", arming_for):
            told = _session(steps, route="/")
        self.assertEqual(SENT, [("pay", "P-1"), ("purge", 3)])
        self.assertEqual(told[1], [STALE])
        self.assertEqual(told[3], [DIALOG_STALE])

    def test_11_1488_a_key_is_armed_only_by_its_own_tab_and_person(self):
        """
        Scenario 1.1488 (S2-10d): review.arm with a key issued to anna's tab
        Given: anna opened a review (its key issued to her tab)
        When: the key is armed for bob on her tab, for anna on another tab, then for anna on her tab
        Then: bob and the other tab are refused; anna's own tab arms it
        """
        async def steps(h):
            await (await h.send(jobparts.ReviewView, "open", dialog="d", job=f"{PLAN}.pay", args=["P-1"])).wait_all()
            key = (await h._state(jobparts.ReviewView))._key
            return [review.arm(key, tab=h.token, owner="bob", ticked=0, typed=""),
                    review.arm(key, tab="another-tab", owner="anna", ticked=0, typed=""),
                    review.arm(key, tab=h.token, owner="anna", ticked=0, typed="")]

        self.assertEqual(_session(steps, route="/plans"), [False, False, True])

    def test_12_1489_one_persons_keys_never_push_out_anothers(self):
        """
        Scenario 1.1489 (S2-7): room for 8 keys in the process, 4 per person
        Given: anna holds a key (a review she opened)
        When: mallory has 10 keys issued (dialogs opened in a loop, on tabs she makes up)
        Then: anna's key is still live; mallory holds only her 4 newest
        """
        with mock.patch.object(review, "MOST_KEYS", 8), \
                mock.patch.object(review, "MOST_KEYS_PER_PERSON", 4, create=True):
            annas = review.issue(tab="anna-tab", owner="anna", job="m.S.j", call="c")
            hers = [review.issue(tab=f"forged-{n}", owner="mallory", job="m.S.j", call="c") for n in range(10)]
        self.assertTrue(review.live(annas, tab="anna-tab", owner="anna"))
        self.assertEqual([review.live(key, tab=f"forged-{n}", owner="mallory") for n, key in enumerate(hers)],
                         [False] * 6 + [True] * 4)

    # -- R39: only an action the table holds is given `view` --------------------------------------------------

    def test_13_1490_a_plain_toolbar_or_row_button_taking_view_is_refused_at_build(self):
        """
        Scenario 1.1490 (S10-3): a table with chips
        When: it is built with a toolbar button without needs= whose handler takes `view`; with a row button whose
              handler takes `view`; and with needs= and group actions taking `view` beside a plain button without it
        Then: the first two stop the build, naming the handler, `view` and the way out (needs=, a group action);
              the third builds
        """
        for actions, rows, name in (([ui.button("Export all", Pay.export_all)], None, "export_all"),
                                    ([], lambda row: [ui.button("Peek", Pay.peek, row["id"])], "peek")):
            with self.subTest(name=name), self.assertRaises(PageError) as caught:
                _table(actions=actions, row_actions=rows)
            self.assertIn(f"Pay.{name}` takes `view`", str(caught.exception))
            self.assertIn("needs=", str(caught.exception))
        ui.table(Pay.people, columns=["name", "id"], select="many", filters=[CHIPS], group_by="id",
                 actions=[ui.button("Mark", Pay.mark, needs="many"), ui.button("Plain", Pay.plain)],
                 group_actions=[ui.button("Mark group", Pay.mark_group)]).build(
            Build(page="pay2", route="/pay2", caption="Pay"))

    # -- R41: what a run was handed is released however it ends ------------------------------------------------

    def test_14_1491_a_file_handed_to_a_job_refused_late_can_be_removed(self):
        """
        Scenario 1.1491 (S4-6): a form's job that waits for its claim, refused late
        Given: a form whose job FileJobs.send_file waits up to 5 s for the claim "write"; FileJobs.hold_claim holds
              it; a.pdf dropped on the form's file field
        When: the form is sent (it waits), FileJobs.lock_page (exclusive) takes the page, the claim is freed: the job
              receives the file, then is refused by the page's hold; then the field's Remove is pressed
        Then: send_file never ran; after Remove the field lists nothing and the file is gone from the area
        """
        page = ui.form(title="Send a file", submit=FileJobs.send_file, fields=[
            ui.field("statement", kind="file", accept=[".pdf"], required=True)])
        page.build(Build(page="files", route="/files"))
        ident = f"{FileJobs.send_file.fn.__ui_fn__.__module__}.{FileJobs.send_file.fn.__ui_fn__.__qualname__}" \
                "|statement"

        async def steps(h):
            await h.upload(FileJobs.send_file, "statement", {"a.pdf": PDF})
            await h.send(FileJobs, "hold_claim")
            await _until(lambda: ("hold_claim",) in SENT)
            await h.send(FileJobs, "send_file", values={"statement": "forged"})
            await asyncio.sleep(0.3)                        # it waits for the claim
            await h.send(FileJobs, "lock_page")
            await _until(lambda: ("lock_page",) in SENT)
            HOLD.set()
            await _until(lambda: any("is running" in one for one in _toasts(h)), 5.0)
            told = _toasts(h)
            LOCK.set()
            await asyncio.sleep(0.2)
            kept = dict((await h._state(State)).ui_uploads).get(ident, [])
            await (await h.send(State, "ui_upload_remove", field=ident, file=kept[0]["id"]))
            area = workspace.find(uploads.FORMS, tab=h.token, owner="anna")
            return told, kept, dict((await h._state(State)).ui_uploads), _on_disk(area)

        told, kept, after, left = _session(steps, route="/files")
        self.assertNotIn(("send_file", "a.pdf"), SENT, "refused late: it never ran")
        self.assertTrue(any(one.startswith("Lock page is running") for one in told), told)
        self.assertEqual([one["name"] for one in kept], ["a.pdf"], "a refusal leaves the file in its field")
        self.assertEqual((after.get(ident), left), (None, []), "Remove deletes it: it is no longer in use")

    def test_15_1492_an_exports_file_handed_over_before_its_run_failed_is_removed(self):
        """
        Scenario 1.1492 (S3-13a): ui.export's prepare jobs
        When: Exports.build_broken hands over broken.zip, then fails; Exports.build_fine returns fine.zip
        Then: the broken run's file is gone from the area (it would never be offered); the fine run's is kept
        """
        async def steps(h):
            await (await h.send(Exports, "build_broken")).wait_all()
            await (await h.send(Exports, "build_fine")).wait_all()
            area = workspace.find(EXPORTS.name, tab=h.token, owner="anna")
            await _until(lambda: area is not None and "broken.zip" not in area._files, 1.0)
            return sorted(area._files) if area is not None else None

        self.assertEqual(_session(steps, route="/exports"), ["fine.zip"])

    def test_16_1493_drive_forgets_its_reporter_when_cancelled_while_the_body_cleans_up(self):
        """
        Scenario 1.1493 (S2-8): handlers._drive with reports=True, its consumer cancelled twice
        Given: a job body waiting at its first yield, whose cleanup (finally) takes a moment
        When: the consumer is cancelled; then cancelled again while _drive waits for the body's cleanup
        Then: once the body has finished, the body's target has no reporter left (self.progress says the job ended)
        """
        cleanup = threading.Event()

        def body(self):
            try:
                yield ui.progress(0.1)
            finally:
                cleanup.wait(2)

        async def scenario():
            loop = asyncio.get_running_loop()
            inv = context.Invocation(handler="t.drive", kind="job", session=None, loop=loop, live=None)
            target = types.SimpleNamespace()

            async def consume():
                async with contextlib.aclosing(handlers._drive(inv, "jobs", body, target, (), {},
                                                               reports=True)) as steps:
                    async for _ in steps:
                        await asyncio.sleep(10)

            task = asyncio.ensure_future(consume())
            await asyncio.sleep(0.3)
            known = id(target) in handlers._REPORTERS
            task.cancel()
            await asyncio.sleep(0.1)                        # _drive waits for the body's cleanup now
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            cleanup.set()
            await asyncio.sleep(0.3)
            return known, id(target) in handlers._REPORTERS

        try:
            known, left = asyncio.run(scenario())
        finally:
            pools.shutdown()
        self.assertTrue(known, "the running body had its reporter")
        self.assertFalse(left, "the reporter is gone once the run is over")
