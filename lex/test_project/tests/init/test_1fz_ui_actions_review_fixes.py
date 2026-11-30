"""Family B as reviewed: guarded dialogs and confirmations, the page hold under load, lines that survive storage.

Intent: a dialog whose check refuses, and a confirmation whose boxes are unticked, must never run their handler --
not from an event sent straight to the server, not after the check stopped holding. The page hold of an exclusive
run must stop two quick presses, keep each page's run apart, and end however the run ends. A handler's lines must
reach the person even when the page has no place for them, and a clear must reach the browser after the state was
stored. A regression runs a guarded write without its key, starts two exclusive runs, frees the wrong page, keeps a
page held after a failure, or loses lines.
Cluster 1fz -- scenarios 1.1241-1.1247. Type: U.
Covers: lex/lex_app/reflex/ui/review.py (guard, guarded, bound_call, arm_for, spend_bound),
lex/lex_app/reflex/ui/state.py (ui_ask, ui_dialog, ui_dialog_submit, ui_confirm, _ui_asking_key, _ui_exclusive per
page, _ui_lines_keys), lex/lex_app/reflex/ui/handlers.py (_spend_guard, _exclusive_*, job latest=/exclusive= checks,
_lines_shown), lex/lex_app/reflex/ui/runs.py (lines_write, lines_clear, lines_clear_all),
lex/lex_app/reflex/ui/pages/vocab.py (slot, has_slot, lines_for), lex/lex_app/reflex/ui/pages/dialogs.py (opened).
Run: python -m lex pytest lex/test_project/tests/init/test_1fz_ui_actions_review_fixes.py -v
"""

from __future__ import annotations

import asyncio
import pickle
import re
import threading

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, review, testing, workspace
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

STALE = "This dialog is no longer current. Open it again."
PURGED: list = []
STARTS: list = []
GATES: dict = {}
AREA = ui.workspace("runner-1fz")


def _gate(name: str) -> threading.Event:
    return GATES.setdefault(name, threading.Event())


class Ledger(ui.State):
    """Entries changed in a guarded dialog and purged behind ticks."""

    closed: bool = False
    saved: list = []
    quiet: bool = False

    @ui.action
    def may_edit(self, key: int):
        if self.closed:
            raise ui.Refuse("The ledger is closed.")

    @ui.action
    def set_amount(self, key: int, values):
        self.saved = [*self.saved, [key, values["amount"]]]

    @ui.action
    def purge(self, key: int):
        PURGED.append(key)

    @ui.action
    def say_one(self):
        if self.quiet:
            return None
        return ui.lines(ui.line("One went.", tone="success"), ui.line("One stayed.", tone="warning"))

    @ui.action
    def say_two(self):
        return ui.lines(ui.line("Two stayed.", tone="warning"))

    @ui.action
    def say_in_a_row(self, key: int):
        return ui.lines(ui.line(f"Row {key} has no date.", tone="warning"), ui.line("Fixed later.", tone="info"))


class Runner(ui.State):
    """Exclusive jobs, held at gates."""

    @ui.job(exclusive=True)
    def first(self, batch: int = 0):
        STARTS.append(("first", batch))
        _gate("first").wait(5)
        yield ui.progress(1.0)

    @ui.job(exclusive=True)
    def second(self):
        STARTS.append(("second", 0))
        _gate("second").wait(5)
        yield ui.progress(1.0)

    @ui.job(workspace=AREA, claim="write")
    def holder(self):
        STARTS.append(("holder", 0))
        _gate("holder").wait(5)
        yield ui.progress(1.0)

    @ui.job(exclusive=True, workspace=AREA, claim="write", wait=3)
    def waiting(self):
        STARTS.append(("waiting", 0))
        yield ui.progress(1.0)

    @ui.job(exclusive=True)
    def breaks(self):
        raise RuntimeError("the other system is away")

    @ui.job(exclusive=True)
    def long(self):
        for _ in range(250):
            _gate("long").wait(0.02)
            yield ui.progress(0.5)


class _Rows(ui.State):
    """Rows for the table whose row action has no place for its lines."""

    @ui.rows
    def rows(self):
        return [{"id": 4, "name": "Four"}]


AMOUNT = ui.dialog("Change the amount", fields=[ui.field("amount", kind="number", required=True)],
                   submit=Ledger.set_amount, check=Ledger.may_edit)
PURGE = ui.confirm("Purge this entry?", acknowledge=["I exported it"])


def _ids(text: str, event: str) -> list:
    return re.findall(event + r'", \(\{ \["dialog"\] : "([^"]+)"', text)


def _built() -> tuple[str, str]:
    """The ids of the guarded dialog and of the confirmation, as a page built them."""
    text = str(ui.embed(ui.section("Ledger", ui.button("Change amount", 1, opens=AMOUNT),
                                   ui.button("Purge", Ledger.purge, 3, confirm=PURGE)), name="ledger"))
    return _ids(text, "ui_dialog")[0], _ids(text, "ui_ask")[0]


def _toasts(h) -> list:
    return [one.message for one in h.results if hasattr(one, "tone")]


class TestCluster01fz_ReviewFixes(SimpleTestCase):
    """Cluster 1fz: family B's review fixes."""

    def setUp(self):
        review.clear()
        workspace.clear()
        private.clear()
        PURGED.clear()
        STARTS.clear()
        GATES.clear()

    def tearDown(self):
        for gate in GATES.values():
            gate.set()

    async def _until(self, count: int):
        for _ in range(300):
            if len(STARTS) >= count:
                return
            await asyncio.sleep(0.01)
        raise AssertionError(f"{count} runs never started: {STARTS}")

    def test_01_1241_a_guarded_handler_runs_only_by_its_dialogs_key(self):
        """
        Scenario 1.1241: a dialog with check= and a ui.confirm(acknowledge=) are enforced on the server
        Given: a dialog whose check refuses while the ledger is closed; Purge behind a tick
        When: the submit is sent straight; the dialog is opened and sent; the same submit straight again; the
              dialog is opened, the ledger closed, and the dialog sent; ui_ask names the dialog's id; Purge is sent
              straight, then confirmed with its tick, then sent straight again
        Then: straight: nothing saved, "This dialog is no longer current. Open it again."; through the dialog:
              saved once; the repeat is ignored without a word; after the check refuses: nothing more saved and the
              dialog closed; ui_ask opens nothing; Purge straight runs nothing, confirmed runs once, again nothing
        """
        dialog, confirm = _built()

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab()
                await (await h.send(Ledger, "set_amount", key=1, values={"amount": "5"}))
                straight = ((await h.fields(Ledger))["saved"], _toasts(h))
                await (await h.send(State, "ui_dialog", dialog=dialog, args=[1]))
                await (await h.send(State, "ui_dialog_submit", dialog=dialog, values={"amount": "5"})).wait_all()
                await asyncio.sleep(0.05)
                through = list((await h.fields(Ledger))["saved"])
                h.results.clear()
                await (await h.send(Ledger, "set_amount", key=1, values={"amount": "9"}))
                again = ((await h.fields(Ledger))["saved"], _toasts(h))
                await (await h.send(State, "ui_dialog", dialog=dialog, args=[1]))
                await h.set_fields(Ledger, closed=True)
                await (await h.send(State, "ui_dialog_submit", dialog=dialog, values={"amount": "7"})).wait_all()
                await asyncio.sleep(0.05)
                refused = ((await h.fields(Ledger))["saved"], (await h._state(State)).ui_asking)
                await (await h.send(State, "ui_ask", dialog=dialog, args=[1]))
                asked = (await h._state(State)).ui_asking
                h.results.clear()
                await (await h.send(Ledger, "purge", key=3))
                purge_straight = (list(PURGED), _toasts(h))
                await (await h.send(State, "ui_ask", dialog=confirm, args=[3]))
                await (await h.send(State, "ui_confirm", dialog=confirm, values={"ack_0": "on"})).wait_all()
                await asyncio.sleep(0.05)
                purged = list(PURGED)
                await (await h.send(Ledger, "purge", key=3))
                return straight, through, again, refused, asked, purge_straight, purged

        straight, through, again, refused, asked, purge_straight, purged = asyncio.run(scenario())
        self.assertEqual(straight, ([], [STALE]))
        self.assertEqual(through, [[1, 5]])
        self.assertEqual(again, ([[1, 5]], []), "a second press of what was confirmed once: ignored")
        self.assertEqual(refused, ([[1, 5]], ""), "the check refused when sent: nothing ran, the dialog closed")
        self.assertEqual(asked, "", "a ui.dialog opens through its check only")
        self.assertEqual(purge_straight, ([], [STALE]))
        self.assertEqual(purged, [3])
        self.assertEqual(PURGED, [3], "the confirmed key is spent")

    def test_02_1242_two_quick_presses_start_one_exclusive_run(self):
        """
        Scenario 1.1242: the hold is checked again where it is taken
        Given: a job holding the area's claim "write"; an exclusive job that waits up to 3 s for that claim; a
               second exclusive job
        When: the waiting job is pressed (it passes the first look and waits for the claim), then the second
              exclusive job is pressed and starts, then the claim is freed
        Then: the waiting job, once it has the claim, is refused "Second is running. Try again when it has
              finished." and never starts: one exclusive run at a time
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/runner")
                await (await h.send(State, "ui_open", page="/runner"))
                holder = await h.send(Runner, "holder")
                await self._until(1)
                waiting = await h.send(Runner, "waiting")
                await asyncio.sleep(0.2)                        # it waits for the claim, past its first look
                second = await h.send(Runner, "second")
                await self._until(2)
                _gate("holder").set()
                await holder.wait_all()
                await waiting.wait_all()
                started = list(STARTS)
                _gate("second").set()
                await second.wait_all()
                return started, _toasts(h)

        started, toasts = asyncio.run(scenario())
        self.assertEqual([one[0] for one in started], ["holder", "second"], "the waiting job never started")
        self.assertEqual(toasts, ["Second is running. Try again when it has finished."])

    def test_03_1243_each_page_keeps_its_own_hold(self):
        """
        Scenario 1.1243: page A's run survives a run started and ended on page B
        Given: first() running on /a
        When: the tab opens /b, starts second() there, which ends; then the tab opens /a again
        Then: second() started on /b; after it ended /a is still held by first(), and shown so on /a
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/a")
                await (await h.send(State, "ui_open", page="/a"))
                one = await h.send(Runner, "first")
                await self._until(1)
                await h.navigate("/b")
                await (await h.send(State, "ui_open", page="/b"))
                two = await h.send(Runner, "second")
                await self._until(2)
                _gate("second").set()
                await two.wait_all()
                holds = {page: dict(held) for page, held in dict((await h._state(State))._ui_exclusive).items()}
                await h.navigate("/a")
                await (await h.send(State, "ui_open", page="/a"))
                shown = dict((await h._state(State)).ui_exclusive)
                _gate("first").set()
                await one.wait_all()
                return list(STARTS), holds, shown

        starts, holds, shown = asyncio.run(scenario())
        self.assertEqual([one[0] for one in starts], ["first", "second"])
        self.assertEqual(list(holds), ["/a"])
        self.assertEqual(holds["/a"]["key"], "Runner.first")
        self.assertEqual(shown.get("key"), "Runner.first")

    def test_04_1244_lines_survive_a_stored_round_trip(self):
        """
        Scenario 1.1244: the keys are stored, the text kept in memory: clears reach the browser, others stay
        Given: a section with Say one and Say two; both said lines
        When: the tab's state is stored and read back (the lines' text left out), then Say one runs saying nothing
        Then: the stored state holds the keys, not the text; the browser gets ui_lines without Say one's lines and
              still with Say two's
        """
        ui.section("Ledger", ui.button("Say one", Ledger.say_one), ui.button("Say two", Ledger.say_two)).build(
            Build(page="ledger", route="/ledger"))

        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/ledger")
                await (await h.send(State, "ui_open", page="/ledger"))
                await (await h.send(Ledger, "say_one"))
                await (await h.send(Ledger, "say_two"))
                live = await h._state(State)
                stored = pickle.dumps(live)
                kept = pickle.loads(stored)
                live.ui_lines = {}                              # as the store left it
                h.updates.clear()
                await h.set_fields(Ledger, quiet=True)
                await (await h.send(Ledger, "say_one"))
                sent = [one["ui_lines"] for one in h.updates if "ui_lines" in one]
                return stored, list(kept._ui_lines_keys), dict(kept.ui_lines), sent

        stored, keys, text, sent = asyncio.run(scenario())
        self.assertEqual((keys, text), (["Ledger.say_one", "Ledger.say_two"], {}))
        self.assertNotIn(b"One stayed.", stored)
        self.assertTrue(sent, "the clear reached the browser")
        self.assertEqual(sent[-1], {"Ledger.say_two": [{"tone": "warning", "text": "Two stayed."}]})

    def test_05_1245_lines_without_a_place_are_toasts(self):
        """
        Scenario 1.1245: a handler run where its page has no place for its lines says them as toasts
        Given: a table whose row action says a warning and an info line; a record page with a calm action
        When: the row action runs; the page is built
        Then: two toasts, a warning and an info, and nothing waits in ui_lines; the calm action has its place
              (an inert slot), and the page's menu entries keep their own tones
        """
        ui.embed(ui.table(_Rows.rows, columns=["name"], row_actions=lambda row: [
            ui.button("Check", Ledger.say_in_a_row, row["id"])]), name="rows")
        result = testing.run(Ledger, "say_in_a_row", key=4)
        self.assertEqual([(t.message, t.tone) for t in result.toasts],
                         [("Row 4 has no date.", "warning"), ("Fixed later.", "info")])
        self.assertEqual(dict(result.fields.get("ui_lines") or {}), {})
        page = str(ui.dashboard(lambda: ui.record(title="Ledger", sections=[ui.section("Details", ui.text("x"))],
                                                  actions=[ui.button("Say two", Ledger.say_two)]))())
        self.assertIn('ui_lines_rx_state_?.["Ledger.say_two"]', page)

    def test_06_1246_inert_combinations_are_refused_and_the_holder_is_ignored(self):
        """
        Scenario 1.1246: latest= with exclusive=, limit=1 or claim= is refused; the holder pressed again is ignored
        Given: those declarations; first(1) holding the page
        When: they are declared; first(2) is pressed
        Then: each declaration is refused saying why; first(2) starts nothing and says nothing
        """
        for options, words in (({"latest": True, "exclusive": True}, "Choose one"),
                               ({"latest": True, "limit": 1}, "the one place is held"),
                               ({"latest": True, "claim": "write", "workspace": ui.workspace("inert-1fz")},
                                "the running run holds the claim")):
            with self.subTest(words=words):
                with self.assertRaises(TypeError) as caught:
                    ui.job(**options)
                self.assertIn(words, str(caught.exception))

        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/runner")
                await (await h.send(State, "ui_open", page="/runner"))
                one = await h.send(Runner, "first", batch=1)
                await self._until(1)
                await (await h.send(Runner, "first", batch=2)).wait_all()
                await asyncio.sleep(0.1)
                pressed = (list(STARTS), _toasts(h))
                _gate("first").set()
                await one.wait_all()
                return pressed

        self.assertEqual(asyncio.run(scenario()), ([("first", 1)], []))

    def test_07_1247_the_hold_ends_however_the_run_ends(self):
        """
        Scenario 1.1247: a failing run and a stopped run free the page
        Given: an exclusive job that fails; one that is stopped with Stop
        When: each runs and ends
        Then: after each, no hold is left and the page shows none
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/runner")
                await (await h.send(State, "ui_open", page="/runner"))
                with self.assertLogs("lex.lex_app.reflex.ui.handlers", level="ERROR"):
                    await (await h.send(Runner, "breaks")).wait_all()
                failed = (dict((await h._state(State))._ui_exclusive), dict((await h._state(State)).ui_exclusive))
                stopping = await h.send(Runner, "long")
                for _ in range(200):
                    if dict((await h._state(State)).ui_exclusive):
                        break
                    await asyncio.sleep(0.01)
                await (await h.send(State, "ui_cancel", key="Runner.long"))
                await stopping.wait_all()
                stopped = (dict((await h._state(State))._ui_exclusive), dict((await h._state(State)).ui_exclusive))
                return failed, stopped

        failed, stopped = asyncio.run(scenario())
        self.assertEqual(failed, ({}, {}))
        self.assertEqual(stopped, ({}, {}))

