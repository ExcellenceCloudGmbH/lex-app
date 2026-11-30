"""Family B as re-reviewed: lines never go to a page that has no place for them; a guarded handler is never shared.

Intent: a handler's lines reach the person on the page they are on -- in place where that page has a place for them,
as toasts anywhere else, also when the same handler has a place on some other page or in a raw page. A handler that
a dialog's check or a confirmation's ticks guard runs only from there: any other use of it is refused when it is
declared, whatever is declared first. A reviewed job refused at its last check, after its review was used up, says
to open the review again. A regression puts lines where nothing shows them, lets a plain button run a guarded write,
or leaves the person with a used review and no word.
Cluster 1ga -- scenarios 1.1248-1.1250. Type: U.
Covers: lex/lex_app/reflex/ui/pages/vocab.py (page_built, slot, has_slot, button guard/plain),
lex/lex_app/reflex/ui/pages/kinds.py (Kind.build), lex/lex_app/reflex/ui/review.py (guard, plain),
lex/lex_app/reflex/ui/pages/dialogs.py (dialog), lex/lex_app/reflex/ui/pages/forms.py (form),
lex/lex_app/reflex/ui/results.py (toast action=), lex/lex_app/reflex/ui/handlers.py (_lines_shown, _late_refusal).
Run: python -m lex pytest lex/test_project/tests/init/test_1ga_ui_actions_second_review.py -v
"""

from __future__ import annotations

import asyncio
import threading

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, review, testing, workspace
from lex.lex_app.reflex.ui.pages import jobparts
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

STARTS: list = []
GATES: dict = {}
AREA = ui.workspace("sender-1ga")


def _gate(name: str) -> threading.Event:
    return GATES.setdefault(name, threading.Event())


class Notes(ui.State):
    """Handlers whose lines are placed, or not."""

    @ui.rows
    def rows(self):
        return [{"id": 4, "name": "Four"}]

    @ui.action
    def check_row(self, key: int):
        return ui.lines(ui.line(f"Row {key} has no date.", tone="warning"), ui.line("Fixed later.", tone="info"))


class Guards(ui.State):
    """One handler per declaration order tried."""

    @ui.action
    def may(self, key: int):
        return None

    @ui.action
    def may_other(self, key: int):
        return None

    @ui.action
    def plain_first(self, key: int, values):
        return None

    @ui.action
    def dialog_first(self, key: int, values):
        return None

    @ui.action
    def form_after(self, values):
        return None

    @ui.action
    def ask_after(self, key: int, values):
        return None

    @ui.action
    def toast_after(self, key: int, values):
        return None

    @ui.action
    def two_checks(self, key: int, values):
        return None

    @ui.action
    def ticks_first(self, key: int):
        return None

    @ui.action
    def button_first(self, key: int):
        return None


class Sender(ui.State):
    """A reviewed send that waits for its claim, and an exclusive rebuild."""

    def _summary(self):
        return [ui.fact("Plan", "P-1")]

    @ui.job(workspace=AREA, claim="write")
    def holder(self):
        STARTS.append("holder")
        _gate("holder").wait(5)
        yield ui.progress(1.0)

    @ui.job(workspace=AREA, claim="write", wait=3, confirm=ui.review("Send the plan", summary="_summary"))
    def send(self):
        STARTS.append("send")

    @ui.job(exclusive=True)
    def rebuild(self):
        STARTS.append("rebuild")
        _gate("rebuild").wait(5)
        yield ui.progress(1.0)


def _field(key: str = "a"):
    return [ui.field(key)]


def _toasts(h) -> list:
    return [(one.message, one.tone) for one in h.results if hasattr(one, "tone")]


class TestCluster01ga_SecondReview(SimpleTestCase):
    """Cluster 1ga: family B's second review."""

    def setUp(self):
        review.clear()
        workspace.clear()
        private.clear()
        STARTS.clear()
        GATES.clear()

    def tearDown(self):
        for gate in GATES.values():
            gate.set()

    def test_01_1248_lines_go_only_to_a_page_that_has_a_place_for_them(self):
        """
        Scenario 1.1248: no shared place: a page lex.ui did not place the handler on, or does not know, gets toasts
        Given: /rows-1ga, a list page whose table runs Notes.check_row from its rows; the same handler on a button
               in a ui.embed (a raw page) and in a section of /placed-1ga
        When: the handler runs with the tab on /rows-1ga, on /raw-1ga (a page lex.ui never built), and on /placed-1ga
        Then: on /rows-1ga and /raw-1ga two toasts (warning, info) and nothing in ui_lines; on /placed-1ga the lines
              wait in the page under the handler's key
        """
        ui.list(title="Rows", table=ui.table(Notes.rows, columns=["name"], row_actions=lambda row: [
            ui.button("Check", Notes.check_row, row["id"])])).build(Build(page="rows", route="/rows-1ga"))
        ui.embed(ui.section("Elsewhere", ui.button("Check", Notes.check_row, 4)), name="elsewhere")
        ui.section("Placed", ui.button("Check", Notes.check_row, 4)).build(Build(page="placed", route="/placed-1ga"))

        async def on(page: str):
            async with testing.Harness() as h:
                await h.open_tab(page)
                await (await h.send(State, "ui_open", page=page))
                await (await h.send(Notes, "check_row", key=4))
                return _toasts(h), dict((await h._state(State)).ui_lines)

        said = [("Row 4 has no date.", "warning"), ("Fixed later.", "info")]
        self.assertEqual(asyncio.run(on("/rows-1ga")), (said, {}))
        self.assertEqual(asyncio.run(on("/raw-1ga")), (said, {}))
        toasts, lines = asyncio.run(on("/placed-1ga"))
        self.assertEqual(toasts, [])
        self.assertEqual(lines, {"Notes.check_row": [{"tone": "warning", "text": "Row 4 has no date."},
                                                     {"tone": "info", "text": "Fixed later."}]})

    def test_02_1249_a_guarded_handler_is_never_shared_whatever_comes_first(self):
        """
        Scenario 1.1249: guards are registered where they are declared, and a second, other use is refused
        Given: handlers used plainly then by a checked dialog, by a checked dialog then plainly (a button, a form's
               submit, ask=, a toast's action), by two dialogs with other checks, by ticks then a plain button, and
               by a plain button then ticks
        When: each second use is declared
        Then: each is refused saying what to write (a handler of its own, or the same dialog or confirmation); the
              same check declared twice, and the same confirmation twice, are allowed
        """
        ui.button("Edit", Guards.plain_first, 1, ask=_field())
        with self.assertRaises(TypeError) as plain_then_dialog:
            ui.dialog("Edit", fields=_field(), submit=Guards.plain_first, check=Guards.may)
        self.assertIn("Guards.plain_first already runs from a ui.button with ask=", str(plain_then_dialog.exception))
        self.assertIn("Give this one a handler of its own", str(plain_then_dialog.exception))

        guarded = ui.dialog("Edit", fields=_field(), submit=Guards.dialog_first, check=Guards.may)
        ui.dialog("Edit again", fields=_field(), submit=Guards.dialog_first, check=Guards.may)   # same check: fine
        ui.button("Edit", 1, opens=guarded)                                                       # opening it: fine
        for submit, call, where in (
                (Guards.dialog_first, lambda h: ui.button("Edit", h, 1), "a ui.button"),
                (Guards.form_after, lambda h: ui.form(title="Edit", fields=_field(), submit=h), "a ui.form's submit="),
                (Guards.ask_after, lambda h: ui.button("Edit", h, 1, ask=_field()), "a ui.button with ask="),
                (Guards.toast_after, lambda h: ui.toast("Saved.", action=ui.button("Undo", h, 1)), "a ui.button")):
            with self.subTest(where=where):
                if submit is not Guards.dialog_first:
                    ui.dialog("Edit", fields=_field(), submit=submit, check=Guards.may)
                with self.assertRaises(TypeError) as caught:
                    call(submit)
                self.assertIn(f"runs only from its dialog (ui.dialog(check=...)), and {where}", str(caught.exception))
                self.assertIn("ui.button(..., opens=...)", str(caught.exception))

        ui.dialog("Edit", fields=_field(), submit=Guards.two_checks, check=Guards.may)
        with self.assertRaises(TypeError) as two:
            ui.dialog("Edit", fields=_field(), submit=Guards.two_checks, check=Guards.may_other)
        self.assertIn("already guarded by a dialog with another check=", str(two.exception))

        ticks = ui.confirm("Clear it?", acknowledge=["I exported it"])
        ui.button("Clear", Guards.ticks_first, 1, confirm=ticks)
        ui.button("Clear", Guards.ticks_first, 2, confirm=ui.confirm("Clear it?", acknowledge=["Done"]))   # fine
        with self.assertRaises(TypeError) as ticks_then_plain:
            ui.button("Clear", Guards.ticks_first, 1)
        self.assertIn("runs only from its confirmation (ui.confirm(acknowledge=...))", str(ticks_then_plain.exception))
        ui.button("Clear", Guards.button_first, 1, confirm="Clear it?")
        with self.assertRaises(TypeError) as plain_then_ticks:
            ui.button("Clear", Guards.button_first, 1, confirm=ticks)
        self.assertIn("already runs from a ui.button", str(plain_then_ticks.exception))

    def test_03_1250_a_used_review_refused_at_the_last_check_says_to_open_it_again(self):
        """
        Scenario 1.1250: the late hold check refuses a reviewed job whose review is spent, in words
        Given: a job holding the area's claim; the review of Sender.send confirmed, so send waits for the claim
        When: Rebuild (exclusive) starts meanwhile, then the claim is freed: send spends its review and is checked
              again as it starts
        Then: send never starts; the person is told "Rebuild is running. Open the review again when it has
              finished."
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/send-1ga")
                await (await h.send(State, "ui_open", page="/send-1ga"))
                holder = await h.send(Sender, "holder")
                for _ in range(200):
                    if STARTS:
                        break
                    await asyncio.sleep(0.01)
                await (await h.send(jobparts.ReviewView, "open", dialog="send-review", job=f"{__name__}.Sender.send",
                                    args=[])).wait_all()
                await (await h.send(jobparts.ReviewView, "confirm"))
                await asyncio.sleep(0.3)                        # send waits for the claim
                rebuild = await h.send(Sender, "rebuild")
                for _ in range(200):
                    if "rebuild" in STARTS:
                        break
                    await asyncio.sleep(0.01)
                _gate("holder").set()
                await holder.wait_all()
                await asyncio.sleep(0.5)
                started = list(STARTS)
                _gate("rebuild").set()
                await rebuild.wait_all()
                return started, [message for message, _ in _toasts(h)]

        started, toasts = asyncio.run(scenario())
        self.assertNotIn("send", started)
        self.assertIn("Rebuild is running. Open the review again when it has finished.", toasts)
