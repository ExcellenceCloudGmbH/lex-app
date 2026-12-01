"""The final review of lex.ui, long work and bookkeeping: a queue's table asks before it runs and retries only the
failed rows, a row that returns the wrong thing fails alone, what the server keeps in memory stays bounded, a queue
from a mixin works on its own, the main() dashboard built again forgets its last build, and one wording for "it is busy".

Intent: a queue that changes something must be able to ask first, at every button that starts it; "Retry all failed"
must run what it says. One row's mistake must not end the run of the others. Review keys and queue rows live in the
server's memory, so they must stay bounded -- without ever dropping a run that goes -- and a check of a key must not
read every key of every person. A part built again must not be refused for what its previous build held. Every
refusal for a busy job says the same thing. A regression runs a queue unasked, reruns rows that did not fail, ends
a run on one row's mistake, grows the memory without bound or drops a running queue, refuses a rebuilt part, or
words the same refusal three ways.
Cluster 1gy -- scenarios 1.1351-1.1356. Type: U.
Covers: lex/lex_app/reflex/ui/pages/queueparts.py (queue_table confirm=, Retry all failed),
lex/lex_app/reflex/ui/queues.py (targets "failed", _one, put, queue's refusal), lex/lex_app/reflex/ui/review.py (MOST_KEYS, _BY_TAB, spend_bound),
lex/lex_app/reflex/ui/pages/declare.py (forget_built, dashboard), lex/lex_app/reflex/ui/pages/dialogs.py (forget),
lex/lex_app/reflex/ui/handlers.py (_limit_message, _exclusive_refusal), lex/lex_app/reflex/ui/workspace.py
(busy_message), lex/lex_app/reflex/ui/pages/vocab.py (exclusive_why_not), lex/lex_app/reflex/ui/pages/kinds.py
(working_line).
Run: python -m lex pytest lex/test_project/tests/init/test_1gy_ui_final_review_long_work.py -v
"""

from __future__ import annotations

import asyncio
import re
import types
from unittest import mock

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import handlers, private, queues, review, table_actions, testing, workspace
from lex.lex_app.reflex.ui.pages import dialogs
from lex.lex_app.reflex.ui.pages import jobparts as dialogs_review
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

RAN: list = []
LAYOUT = {"held": True}
CHANGED = "Run every row?"


class Letters(ui.State):
    """Three letters, a queue that sends them, one behind a tick, one with a wrong return."""

    @ui.rows
    def rows(self):
        return [{"id": n, "name": f"Letter {n}"} for n in range(3)]

    @ui.queue(rows="rows")
    def send(self, row):
        RAN.append(("send", row["id"]))
        return "sent"

    @ui.queue(rows="rows")
    def send_ticked(self, row):
        RAN.append(("ticked", row["id"]))
        return "sent"

    @ui.queue(rows="rows")
    def odd(self, row):
        RAN.append(("odd", row["id"]))
        return {"not": "a sentence"} if row["id"] == 1 else "sent"

    @ui.action
    def move(self, key):
        RAN.append(("move", key))

    @ui.action
    def readdress(self, key, values):
        RAN.append(("readdress", key))

    @ui.action
    def look(self, key):
        RAN.append(("look", key))


class AloneMixin(rx.State, mixin=True):
    """A queue a state takes from a mixin, with no table built for it."""

    @ui.rows
    def items(self):
        return [{"id": 1, "name": "One"}, {"id": 2, "name": "Two"}]

    @ui.queue(rows="items")
    def handle(self, row):
        return f"handled {row['name']}"


class AloneA(AloneMixin, ui.State):
    pass


class AloneB(AloneMixin, ui.State):
    pass


MOVE = ui.dialog("Readdress the letter", fields=[ui.field("to")], submit=Letters.readdress)


PAID: list = []


class Keys(ui.State):
    """A reviewed job: each review opened holds one key in the process."""

    def _facts(self, plan: str = ""):
        return [ui.fact("Plan", plan)]

    @ui.job(confirm=ui.review("Pay", summary="_facts"))
    def pay(self, plan: str = ""):
        PAID.append(plan)


def _session(steps, user="anna"):
    async def scenario():
        async with testing.Harness(user=user) as h:
            return await steps(h)

    return asyncio.run(scenario())


def _statuses(tab: str, qid: str) -> list:
    entry = queues.found(tab, "anna", qid)
    return [entry.status[key][0] for key in entry.rows]


class TestCluster01gy_FinalReviewLongWork(SimpleTestCase):
    """Cluster 1gy: the final review, long work and bookkeeping."""

    def setUp(self):
        queues.clear()
        review.clear()
        workspace.clear()
        private.clear()
        RAN.clear()

    def test_01_1351_a_queue_table_asks_first_and_retries_only_failed_rows(self):
        """
        Scenario 1.1351 (M3): ui.queue_table(confirm=) and Retry all failed
        Given: Letters.send's table with confirm="Run every row?"; Letters.send_ticked's with ui.confirm(acknowledge=)
        When: the tables are built; send_ticked is sent straight, then through its confirmation; Letters.send runs
              "failed" with row 0 failed, row 1 stopped, row 2 done; @ui.queue(confirm=) is declared
        Then: Start, Retry all failed, Continue and each row's Retry open the question (no button runs the queue
              straight); straight runs nothing, confirmed runs every row; only row 0 runs again (row 1 stays
              stopped); the queue's refusal points at ui.queue_table(confirm=)
        """
        asked = ui.queue_table(Letters.send, columns=["name"], confirm=CHANGED)
        text = str(ui.embed(ui.section("Letters", asked), name="letters"))
        self.assertTrue(CHANGED in text, "the question is asked")
        self.assertEqual(len(re.findall(r'\["dialog"\] : "letters-ask-', text)), 4, "Start, both bars, row Retry")
        self.assertIn('"failed"', text, "Retry all failed runs the failed rows")
        ticked = ui.queue_table(Letters.send_ticked, columns=["name"],
                                confirm=ui.confirm("Send every letter?", acknowledge=["I checked the addresses"]))
        text = str(ui.embed(ui.section("Letters", ticked), name="ticked"))
        start = re.findall(r'\["dialog"\] : "(ticked-ask-[^"]+)"', text)[0]

        async def steps(h):
            await h.open_tab("/t1gy/ticked")
            await (await h.send(Letters, "send_ticked")).wait_all()
            straight = list(RAN)
            await (await h.send(State, "ui_ask", dialog=start, args=[]))
            await (await h.send(State, "ui_confirm", dialog=start, values={"ack_0": "on"})).wait_all()
            for _ in range(100):
                if not queues.running(h.token, "anna", "Letters.send_ticked") and len(RAN) >= 3:
                    break
                await asyncio.sleep(0.02)
            confirmed = list(RAN)
            RAN.clear()
            entry = queues.put(h.token, "anna", "Letters.send", [{"id": n, "name": f"Letter {n}"} for n in range(3)],
                               "id")
            for key, status in zip(entry.rows, ("failed", "stopped", "done")):
                queues.mark(entry, key, status)
            await (await h.send(Letters, "send", only="failed")).wait_all()
            return straight, confirmed, list(RAN), _statuses(h.token, "Letters.send")

        straight, confirmed, retried, statuses = _session(steps)
        self.assertEqual(straight, [])
        self.assertEqual(confirmed, [("ticked", 0), ("ticked", 1), ("ticked", 2)])
        self.assertEqual(retried, [("send", 0)])
        self.assertEqual(statuses, ["done", "stopped", "done"])
        with self.assertRaises(TypeError) as caught:
            ui.queue(rows="rows", confirm="Send?")
        self.assertIn("ui.queue_table(..., confirm=", str(caught.exception))

    def test_02_1352_review_keys_stay_bounded_and_are_found_by_tab(self):
        """
        Scenario 1.1352 (M10): the keys are capped by count, oldest first; a confirm reads only the tab's own keys
        Given: room for 5 keys in the process
        When: anna opens the review of Keys.pay in 8 tabs, one after the other (P-0 ... P-7); then confirms each,
              while reading every key at once is made to fail
        Then: the 3 oldest reviews are told "This review is no longer current" and their jobs do not run; the 5
              newest run -- found by their tab, without reading anyone else's key
        """
        PAID.clear()
        job = f"{__name__}.Keys.pay"

        class Unread(type(review._KEYS)):
            def values(self):
                raise AssertionError("every key read")

            def items(self):
                raise AssertionError("every key read")

        async def steps(h):
            tabs = [h] + [h.tab() for _ in range(7)]
            for n, tab in enumerate(tabs):
                await tab.open_tab("/")
                await (await tab.send(dialogs_review.ReviewView, "open", dialog="d", job=job,
                                      args=[f"P-{n}"])).wait_all()
            told = []
            with mock.patch.object(review, "_KEYS", Unread(review._KEYS)):
                for tab in tabs:
                    await (await tab.send(dialogs_review.ReviewView, "confirm")).wait_all()
                    told.append([one.message for one in tab.results if type(one).__name__ == "Toast"])
            for _ in range(100):
                if len(PAID) >= 5:
                    break
                await asyncio.sleep(0.02)
            return told

        with mock.patch.object(review, "MOST_KEYS", 5):
            told = _session(steps)
        stale = "This review is no longer current. Open it again."
        self.assertEqual([stale in one for one in told], [True] * 3 + [False] * 5)
        self.assertEqual(sorted(PAID), [f"P-{n}" for n in range(3, 8)])

    def test_03_1353_queue_memory_keeps_running_runs_and_a_wrong_row_fails_alone(self):
        """
        Scenario 1.1353 (M10): the oldest finished entries go first; a row returning a dict fails with a reference
        Given: room for 2 queue entries, the oldest one's run going
        When: two more entries are put; then Letters.odd runs (row 1 returns a dict)
        Then: the running entry is kept and the oldest finished one dropped; row 1 failed with a reference, rows 0
              and 2 done, the run ends with "2 of 3 done, 1 failed." (only the row's failure logged), nothing is
              running
        """
        with mock.patch.object(queues, "TABS", 2):
            going = queues.put("tab-a", "anna", "Q.one", [{"id": 1}], "id")
            going.running = True
            queues.put("tab-b", "anna", "Q.one", [{"id": 1}], "id")
            queues.put("tab-c", "anna", "Q.one", [{"id": 1}], "id")
            kept = [queues.found(tab, "anna", "Q.one") is not None for tab in ("tab-a", "tab-b", "tab-c")]
        self.assertEqual(kept, [True, False, True])

        async def steps(h):
            await h.open_tab("/t1gy/odd")
            await (await h.send(Letters, "odd")).wait_all()
            entry = queues.found(h.token, "anna", "Letters.odd")
            return ([entry.status[key] for key in entry.rows], entry.running, [o.kind for o in h.outcomes],
                    [one.message for one in h.results if hasattr(one, "tone")])

        rows, running, kinds, toasts = _session(steps)
        self.assertEqual([status for status, _ in rows], ["done", "failed", "done"])
        self.assertRegex(rows[1][1], r"[Rr]eference")
        self.assertFalse(running)
        self.assertEqual(kinds.count("error"), 1, "the row's failure, logged with its reference; the run went on")
        self.assertIn("2 of 3 done, 1 failed.", toasts)

    def test_04_1354_a_queue_from_a_mixin_works_on_its_own(self):
        """
        Scenario 1.1354 (review): two states taking one queue from a mixin, no table built for either
        Given: AloneA and AloneB, each using AloneMixin's queue
        When: AloneA's queue runs, then AloneB's
        Then: each has its own rows, kept under its own key, every row done in the mixin's words
        """
        async def steps(h):
            await h.open_tab("/t1gy/alone")
            await (await h.send(AloneA, "handle")).wait_all()
            first = queues.found(h.token, "anna", "AloneA.handle")
            a = [list(one) for one in first.status.values()]
            b_before = queues.found(h.token, "anna", "AloneB.handle")
            await (await h.send(AloneB, "handle")).wait_all()
            b = [list(one) for one in queues.found(h.token, "anna", "AloneB.handle").status.values()]
            return a, b_before, b

        a, b_before, b = _session(steps)
        self.assertEqual(a, [["done", "handled One"], ["done", "handled Two"]])
        self.assertIsNone(b_before, "AloneA's run kept nothing under AloneB")
        self.assertEqual(b, a)

    def test_05_1355_a_dashboard_built_again_forgets_its_last_build(self):
        """
        Scenario 1.1355 (M9): the project's main() dashboard built again records only what it holds now
        Given: main() built with a ticked-rows action holding Letters.move, and a dialog
        When: it is built again with Letters.move on a plain button and without the dialog
        Then: the second build is not refused (the table no longer holds the handler there), and the first build's
              dialog is no longer registered; an embed built twice under one name forgets nothing (two raw pages may
              use one name)
        """
        LAYOUT["held"] = True

        def main():
            if LAYOUT["held"]:
                return ui.record(title="Letters", sections=[ui.section(
                    "Letters", ui.table(Letters.rows, columns=["name"], select="one",
                                        actions=[ui.button("Move", Letters.move, needs="one")]),
                    ui.button("Readdress", 1, opens=MOVE))])
            return ui.record(title="Letters", sections=[ui.section("Letters", ui.button("Move", Letters.move, 1))])

        built = ui.dashboard(main)
        text = str(built())
        opened = re.findall(r'\["dialog"\] : "([^"]+)"', text)[0]
        self.assertIsNotNone(dialogs.registered(opened))
        LAYOUT["held"] = False
        built()
        self.assertFalse(table_actions.holds(Letters.move.fn.__ui_fn__))
        self.assertIsNone(dialogs.registered(opened))
        table_actions.forget("part:main")
        first = re.findall(r'\["dialog"\] : "([^"]+)"', str(ui.embed(ui.section(
            "Letters", ui.button("Readdress", 1, opens=MOVE)), name="letters-m9")))[0]
        ui.embed(ui.section("Other", ui.text("Nothing to open.")), name="letters-m9")
        self.assertIsNotNone(dialogs.registered(first), "another part under the same name keeps its dialog")

    def test_06_1356_one_wording_for_a_busy_job(self):
        """
        Scenario 1.1356 (M4): "{name} is running. Try again when it has finished."
        Given: a job named Send the plan
        When: refused for limit=1, limit=2, a claim held in this tab and in another of the person's tabs, and an
              exclusive run holding the page (the refusal, the greyed button's reason, the working line)
        Then: each says it in the one pattern; the other tab keeps "in another of your tabs"
        """
        named = types.SimpleNamespace(__ui_words__="Send the plan")
        with mock.patch.object(handlers.runs, "words_of", lambda fn: "Send the plan"):
            self.assertEqual(handlers._limit_message(named, 1), "Send the plan is running. Try again when it has "
                                                                "finished.")
            self.assertEqual(handlers._limit_message(named, 2), "Send the plan is running 2 times. Try again when "
                                                                "one has finished.")
        holder = types.SimpleNamespace(tab="t1", label="Send the plan")
        self.assertEqual(workspace.busy_message(holder, tab="t1"),
                         "Send the plan is running. Try again when it has finished.")
        self.assertEqual(workspace.busy_message(holder, tab="t2"),
                         "Send the plan is running in another of your tabs. Try again when it has finished.")
        self.assertEqual(workspace.busy_message(types.SimpleNamespace(tab="t1", label=""), tab="t1"),
                         "Another operation is running. Try again when it has finished.")
        held = types.SimpleNamespace(_ui_exclusive={"/p": {"key": "S.other", "words": "Send the plan"}}, _ui_page="/p")
        self.assertEqual(handlers._exclusive_refusal(held, "S.mine").message,
                         "Send the plan is running. Try again when it has finished.")
        page = str(ui.embed(ui.section("Plan", ui.button("Look", Letters.look, 1)), name="busy"))
        from lex.lex_app.reflex.ui.pages import kinds, vocab

        line = str(kinds.working_line(Build(page="p", exclusive=True)))
        reason = str(vocab.exclusive_why_not(Build(page="p", exclusive=True), Letters.look, {}))
        for text in (line, reason):
            self.assertIn("is running. Try again when it has finished.", text)
            self.assertNotIn("Please wait", text)
        self.assertNotIn("Please wait", page)
