"""A richer ui.review -- any value parts, a "skipped" fold, a note -- and ui.results, recorded with the outcome.

Intent: before a run that changes another system the person reads more than facts: a warning, the figures, what will
be left out and why, and may write a note for the record. After the run they see what happened to each item, and see
it again later beside the job's outcome. Written by hand that is a dialog per flow with its own state for counts,
folds, notes and a result list. A regression hands the job a note the browser made up instead of the one confirmed,
runs it without a required note, stores the summary's personal lines with the state, loses the result list, or
changes what a facts-only review shows.
Cluster 1ft -- scenarios 1.1221-1.1224. Type: U.
Covers: lex/lex_app/reflex/ui/review.py (summary skipped=, review note=, arm note, note_of),
lex/lex_app/reflex/ui/pages/jobparts.py (ReviewView items/skipped/note, review_dialog, ResultsView,
results_dialog, Outcome items), lex/lex_app/reflex/ui/results.py (results), lex/lex_app/reflex/ui/handlers.py (_shown,
job note=, ending items), lex/lex_app/reflex/ui/workspace.py (Ending.items), lex/lex_app/reflex/shell.py (lex_chrome).
Run: python -m lex pytest lex/test_project/tests/init/test_1ft_ui_review_body_results.py -v
"""

from __future__ import annotations

import asyncio
import pickle

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, review, testing, workspace
from lex.lex_app.reflex.ui.pages import jobparts
from lex.lex_app.reflex.ui.pages.parts import Build

pytestmark = pytest.mark.init

TOOL = ui.workspace("plantool-1ft")
SENT: list = []
ITEMS = [{"label": "Invoice 1", "tone": "success", "text": "Sent."},
         {"label": "Invoice 2", "tone": "warning", "text": "Sent late."}]


class PlanTool(ui.State):
    """A reviewed send with a body, a fold and a note, and an action that reports per item."""

    def _summary(self, plan_id: str):
        return ui.summary(
            ui.fact("Plan", plan_id), ui.message("Two invoices go out today.", tone="warning"),
            ui.stat("Invoices", 2), ui.note("Amounts in euros."), ui.fact("Bank", "North Bank"),
            ui.messages([{"tone": "info", "text": "Ordered by due date."}]),
            skipped=[{"label": "Invoice 3", "reason": "No address."}])

    @ui.job(workspace=TOOL, confirm=ui.review("Send the plan", summary="_summary",
                                              note=ui.field("note", label="Note for the bank", required=True)))
    def send(self, plan_id: str, note: str = ""):
        SENT.append((plan_id, note))
        return ui.results(ITEMS, title="Plan sent")

    @ui.action
    def check(self):
        return ui.results([{"label": "Row 4", "tone": "error", "text": "No date."}], title="Checked")

    @ui.load
    def open(self):
        return ui.results(ITEMS)


DIALOG = "plan-review-1ft"


class TestCluster01ft_ReviewBodyResults(SimpleTestCase):
    """Cluster 1ft: a richer review and ui.results."""

    def setUp(self):
        workspace.clear()
        private.clear()
        review.clear()
        SENT.clear()

    async def _open(self, h, plan_id="P-1"):
        await (await h.send(jobparts.ReviewView, "open", dialog=DIALOG, job=f"{__name__}.PlanTool.send",
                            args=[plan_id])).wait_all()
        return await h._state(jobparts.ReviewView)

    def test_01_1221_the_summary_shows_any_value_parts_and_a_skipped_fold(self):
        """
        Scenario 1.1221: ui.summary(*parts, skipped=) -- facts first, the other parts in order, the skipped behind a fold
        Given: a summary of two facts, a warning, a stat, a note, a list of messages and one skipped invoice
        When: the review opens, and the button's dialog is built
        Then: facts [Plan P-1, Bank North Bank]; items in order: message warning, stat 2, note, message info; skipped
              [Invoice 3: No address.]; none of them in the stored state; the dialog draws each kind, "Show the
              {count} skipped" closed, and the note's field with its label
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                return await self._open(h)

        view = asyncio.run(scenario())
        self.assertEqual([(f["label"], f["value"]) for f in view.facts], [("Plan", "P-1"), ("Bank", "North Bank")])
        self.assertEqual([dict(one) for one in view.items], [
            {"kind": "message", "tone": "warning", "text": "Two invoices go out today."},
            # batch L (L3): a figure carries its kind, which the browser formats ("whole": a count, no decimals)
            {"kind": "stat", "label": "Invoices", "value": "2", "shape": "whole", "currency": ""},
            {"kind": "note", "text": "Amounts in euros."},
            {"kind": "message", "tone": "info", "text": "Ordered by due date."}])
        self.assertEqual([dict(one) for one in view.skipped], [{"label": "Invoice 3", "reason": "No address."}])
        stored = view.__getstate__()
        self.assertEqual((stored["facts"], stored["items"], stored["skipped"]), ([], [], []))
        self.assertNotIn(b"North Bank", pickle.dumps(stored))

        built = str(ui.embed(ui.section("Plan", ui.button("Send plan", PlanTool.send, "P-1")), name="plan"))
        for needle in ('rfdsI18n.t("Show the {count} skipped", "Show the {count} skipped"', '"rfds-section"',
                       'rfdsI18n.t("Note for the bank", "Note for the bank"', 'name:"lex_review_note"',
                       "rfds-field-hint", "rfds-inline-message"):
            with self.subTest(needle=needle):
                self.assertIn(needle, built)

    def test_02_1222_the_note_is_required_and_handed_on_from_the_key(self):
        """
        Scenario 1.1222: ui.review(note=) -- checked on the server, kept with the key, handed to the job as note=
        Given: the review of send("P-1") is open
        When: Confirm with an empty note; then with "Pay by Friday"; then the job's event sent straight with a
              made-up note and the spent key
        Then: empty: nothing sent, note_error "Enter a value.", still open; with the note: SENT [("P-1", "Pay by
              Friday")] once; the straight event runs nothing more; a job whose body takes no note, and a note that
              is no text field, are refused when declared
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                key = (await self._open(h))._key
                await (await h.send(jobparts.ReviewView, "confirm", values={"lex_review_note": "  "})).wait_all()
                empty = await h._state(jobparts.ReviewView)
                empty = (empty.asking, empty.note_error, list(SENT))
                await (await h.send(jobparts.ReviewView, "confirm",
                                    values={"lex_review_note": "Pay by Friday"})).wait_all()
                await asyncio.sleep(0.1)
                await (await h.send(PlanTool, "send", plan_id="P-1", note="made up", ui_review=key)).wait_all()
                return empty

        empty = asyncio.run(scenario())
        self.assertEqual(empty, (DIALOG, "Enter a value.", []))
        self.assertEqual(SENT, [("P-1", "Pay by Friday")], "the confirmed note, once; never the browser's")

        with self.assertRaises(TypeError) as no_param:
            class NoNote(ui.State):
                @ui.job(confirm=ui.review("Send", summary="_s", note=ui.field("note")))
                def send(self, key: str):
                    return None
        self.assertIn("give it the parameter: def send(self, ..., note=\"\")", str(no_param.exception))
        with self.assertRaises(TypeError) as not_text:
            ui.review("Send", summary="_s", note=ui.field("note", kind="number"))
        self.assertIn("ui.review(note=) is a text field", str(not_text.exception))

    def test_03_1223_results_open_a_dialog_and_are_recorded_with_the_outcome(self):
        """
        Scenario 1.1223: return ui.results(items) -- a dialog after the run, and the items with the job's outcome
        Given: the confirmed review of send("P-1") (workspace=TOOL); an action that returns one error item; a load
               that returns ui.results
        When: each runs
        Then: after the job: ResultsView open, titled "Plan sent", with both items, never stored; the area's ending
              is done with the items; OutcomeView shows them; after the action: "Checked" with its item; the load
              fails saying ui.results is an action's or a job's; ui.outcome draws the items; bad items are refused
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await self._open(h)
                await (await h.send(jobparts.ReviewView, "confirm", values={"lex_review_note": "ok"})).wait_all()
                await asyncio.sleep(0.1)
                view = await h._state(jobparts.ResultsView)
                after_job = (view.asking, view.title, [dict(one) for one in view.items], view.__getstate__()["items"])
                ending = workspace.ending_of(workspace.find(TOOL.name, tab=h.token, owner="anna"), "PlanTool.send")
                await (await h.send(jobparts.OutcomeView, "load", key="PlanTool.send")).wait_all()
                shown = dict((await h._state(jobparts.OutcomeView)).endings["PlanTool.send"])
                await (await h.send(jobparts.ResultsView, "close", open=False))
                await (await h.send(PlanTool, "check"))
                view = await h._state(jobparts.ResultsView)
                after_action = (view.asking, view.title, [dict(one) for one in view.items])
                return after_job, ending, shown, after_action

        after_job, ending, shown, after_action = asyncio.run(scenario())
        self.assertEqual(after_job, (True, "Plan sent", ITEMS, []))
        self.assertEqual((ending.status, list(ending.items)), ("done", ITEMS))
        self.assertEqual(shown["items"], ITEMS)
        self.assertEqual(after_action, (True, "Checked", [{"label": "Row 4", "tone": "error", "text": "No date."}]))
        load = testing.run(PlanTool, "open")
        self.assertIn("Something went wrong", load.error, "a load's ui.results is a mistake, reported")

        outcome = str(ui.outcome(PlanTool.send).build(Build(page="plan")))
        self.assertIn('?.["items"]', outcome, "ui.outcome lists the recorded items")
        for bad, words in (("x", "takes a list of"), ([{"label": "a", "tone": "loud", "text": "b"}], "with a tone of"),
                           ([{"tone": "info", "text": "b"}], "with a tone of")):
            with self.subTest(words=words):
                with self.assertRaises((TypeError, ValueError)) as caught:
                    ui.results(bad)
                self.assertIn(words, str(caught.exception))

    def test_04_1224_lex_apps_frame_holds_the_results_dialog_once(self):
        """
        Scenario 1.1224: the result dialog sits in lex-app's chrome, once per page, with its restorer
        Given: a page body in lex-app's chrome
        When: it is built
        Then: one dialog bound to ResultsView (open, title, Close) and its restore on hydration
        """
        from lex.lex_app.reflex.shell import lex_chrome

        page = str(lex_chrome(rx.text("Body")))
        import re

        roots = [one.split("RadixThemesDialog.Content")[0] for one in page.split("RadixThemesDialog.Root,")[1:]]
        opened = [one for one in roots if re.search(r"open:[\w.]*results_view\.asking_rx_state_", one)]
        self.assertEqual(len(opened), 1, "one dialog opened by ResultsView.asking")
        self.assertGreater(page.count("results_view.asking"), 1, "its restorer is drawn only while a result shows")
        self.assertIn("results_view.title", page)
        self.assertIn('rfdsI18n.t("Close", "Close"', page)
