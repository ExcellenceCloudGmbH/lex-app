"""lex.ui batch R part 2, review round (review-R2.md): a hidden list acts on nothing, shared lists keep their keys
apart, a bad finding is dropped, a refused job's dismissal leaves what it held, and a stripe that shows.

Intent: a rows list hidden by ``visible=`` must be out of reach of its keyed handlers too -- its dialog opens nothing
and runs nothing for its rows, its ``beside=`` buttons run nothing (R2-1). A dialog or handler shared by several rows
lists takes a key held by exactly one of them: a key two of them hold is refused in words and logged, never guessed
(R2-2). A finding the server cannot draw (not text, or over 300 characters) is dropped and logged; the send goes on,
as the docs promise (R2-3). The docs must say that a job refused or failed before it ran never ran ``on_dismiss=``, so
what the dialog held stays held (R2-4). The light stripe must read at 1.15:1 or more against the canvas and the panel,
its words still at 4.5:1 (R2-5).

Data in these tests is invented (an event's set-up: speakers, guests, rooms). Cluster 1jc -- scenarios 1.2175-1.2179.
Type: U (Reflex's own event processor through ui.testing; parts built).
Covers: lex/lex_app/reflex/ui/picks.py (``Held.shown``, ``key_held``, ``key_refusal``), lex/lex_app/reflex/ui/pages/
vocab.py (``keyed_by``), lex/lex_app/reflex/ui/pages/forms.py (a list's ``visible=`` in its keyed items,
``ROW_PROBLEM_JS``), lex/lex_app/reflex/ui/forms.py (``server_rows``'s finding), lex/lex_app/reflex/ui/state.py
(``ui_dialog``), lex/lex_app/reflex/look.py (``stripe``), docs_site/content/let-people-act/dialogs.md, forms.md.
Run: python -m lex pytest lex/test_project/tests/init/test_1jc_ui_batch_r2_review.py -v
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import results, testing
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SAVED: list = []
ROOT = Path(__file__).resolve().parents[4]


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _toasts(h) -> list:
    return [str(one.message) for one in h.results if isinstance(one, results.Toast)]


def _idents(text: str) -> list:
    return list(dict.fromkeys(re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', text)))


def _session(steps, route, token):
    async def scenario():
        async with testing.Harness(user="anna", token=token) as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route)).wait_all()
            return await steps(h)

    return asyncio.run(scenario())


def _node(script: str) -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    return subprocess.run([node, "-e", script], capture_output=True, text=True, check=True, timeout=30).stdout.strip()


class JdSetup(ui.State):
    """An event's set-up in two sections; the evening is hidden; guests edited in one dialog; rooms reminded."""

    day: list[dict] = [
        {"key": "d-guests", "label": "Guests", "kind": "dialog", "value": ""},
        {"key": "d-room", "label": "Room", "kind": "text", "value": "Hall A"},
    ]
    evening: list[dict] = [
        {"key": "e-guests", "label": "Guests", "kind": "dialog", "value": ""},
        {"key": "e-room", "label": "Room", "kind": "text", "value": "Hall B"},
    ]
    evening_shown: bool = False

    @ui.action
    def save_setup(self, values):
        SAVED.append(("setup", values["day"], values["evening"]))

    @ui.action
    def save_guests(self, key, values):
        SAVED.append(("guests", key, values["names"]))

    @ui.action
    def remind(self, key):
        SAVED.append(("remind", key))


GUESTS = ui.dialog("Guests", fields=[ui.field("names", required=True)], submit=JdSetup.save_guests)
SETUP = "/t1jd/setup"


def setup_form():
    return ui.form(title="Set up", submit=JdSetup.save_setup, fields=[
        ui.field_rows("day", JdSetup.day, opens=GUESTS,
                      beside=lambda row: ui.button("Remind", JdSetup.remind, row["key"])),
        ui.field_rows("evening", JdSetup.evening, opens=GUESTS, visible=JdSetup.evening_shown,
                      beside=lambda row: ui.button("Remind", JdSetup.remind, row["key"]))])


class JdCatering(ui.State):
    """The catering's headcount, with a finding the project got wrong."""

    steps: list[dict] = [{"key": "headcount", "label": "Headcount", "kind": "number", "value": 1, "finding": 5}]

    @ui.action
    def save_catering(self, values):
        SAVED.append(values["steps"])


class TestCluster01jc_ReviewR2(SimpleTestCase):
    """1.2175-1.2177: a hidden list acts on nothing; shared lists keep keys apart; a bad finding is dropped."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2175_a_hidden_lists_rows_open_nothing_and_run_nothing(self) -> None:
        """
        Scenario 1.2175: ui.field_rows("evening", ..., visible=JdSetup.evening_shown, opens=GUESTS, beside=...)
        Given: two sections sharing the guests dialog and the Remind handler; the evening hidden by the state
        When:  the dialog is opened for the evening's row, its submit sent, its Remind sent; then the state shows
               the evening and the same is done
        Then:  hidden, nothing opens, nothing is saved, nothing is reminded ("This item is no longer here.");
               shown, the dialog opens and saves, and Remind runs
        """
        idents = _idents(_text(setup_form().build(Build(page="t1jd_setup", route=SETUP))))

        async def attempt(h):
            opened = ""
            for ident in idents:
                await (await h.send(State, "ui_dialog", dialog=ident, args=["e-guests"])).wait_all()
                opened = opened or (await h.fields(State))["ui_asking"]
                if opened:
                    await (await h.send(State, "ui_dialog_submit", dialog=opened,
                                        values={"names": "Ada"})).wait_all()
                    break
            await (await h.send(JdSetup, "remind", key="e-room")).wait_all()
            return opened

        async def steps(h):
            hidden = await attempt(h)
            saved_hidden, toasts = list(SAVED), list(_toasts(h))
            await h.set_fields(JdSetup, evening_shown=True)
            shown = await attempt(h)
            return hidden, saved_hidden, toasts, shown

        hidden, saved_hidden, toasts, shown = _session(steps, SETUP, "tab-jd-hidden")
        self.assertEqual(hidden, "", "a hidden list's row opens nothing")
        self.assertEqual(saved_hidden, [], "a hidden list's row runs nothing")
        self.assertTrue(any("no longer here" in one for one in toasts), toasts)
        self.assertTrue(shown, "shown, the dialog opens")
        self.assertIn(("guests", "e-guests", "Ada"), SAVED)
        self.assertIn(("remind", "e-room"), SAVED)

    def test_1_2176_a_key_two_shared_lists_hold_is_refused_and_logged(self) -> None:
        """
        Scenario 1.2176: one dialog and one Remind handler shared by two rows lists whose keys clash
        Given: both sections shown, the evening's guests row given the day's key ("d-guests")
        When:  the dialog is opened for "d-guests"; Remind is sent for "d-guests"; then for "d-room" (one list)
        Then:  the clashing key opens nothing and runs nothing, a toast says the key is in two lists and the log
               names it; a key one list holds runs as before
        """
        idents = _idents(_text(setup_form().build(Build(page="t1jd_setup", route=SETUP))))

        async def steps(h):
            await h.set_fields(JdSetup, evening_shown=True, evening=[
                {"key": "d-guests", "label": "Guests", "kind": "dialog", "value": ""},
                {"key": "e-room", "label": "Room", "kind": "text", "value": "Hall B"}])
            opened = ""
            for ident in idents:
                await (await h.send(State, "ui_dialog", dialog=ident, args=["d-guests"])).wait_all()
                opened = opened or (await h.fields(State))["ui_asking"]
            await (await h.send(JdSetup, "remind", key="d-guests")).wait_all()
            await (await h.send(JdSetup, "remind", key="d-room")).wait_all()
            return opened, list(_toasts(h))

        with self.assertLogs("lex.ui.picks", level="ERROR") as logged:
            opened, toasts = _session(steps, SETUP, "tab-jd-twice")
        self.assertEqual(opened, "", "a key two lists hold opens nothing")
        self.assertNotIn(("remind", "d-guests"), SAVED)
        self.assertIn(("remind", "d-room"), SAVED)
        self.assertTrue(any("two lists" in one for one in toasts), toasts)
        self.assertTrue(any("d-guests" in one for one in logged.output), logged.output)

    def test_1_2177_a_finding_the_server_cannot_draw_is_dropped_and_the_send_goes_on(self) -> None:
        """
        Scenario 1.2177: a row's "finding" that is not text, then one over 300 characters
        Given: catering rows whose finding is a number
        When:  the form is sent; the finding becomes 301 characters and it is sent again; the browser's choice is
               run by node for a finding over 300 characters
        Then:  both sends are saved, each finding dropped and logged; the browser draws no finding over 300 characters
        """
        from lex.lex_app.reflex.ui.pages import forms as page_forms

        ui.form(title="Catering", submit=JdCatering.save_catering,
                fields=[ui.field_rows("steps", JdCatering.steps)]).build(Build(page="t1jd_catering",
                                                                               route="/t1jd/catering"))
        sent = {"steps.0.__key": "headcount", "steps.0": "1"}

        async def steps(h):
            await (await h.send(JdCatering, "save_catering", values=sent)).wait_all()
            await h.set_fields(JdCatering, steps=[{"key": "headcount", "kind": "number", "value": 1,
                                                   "finding": "x" * 301}])
            await (await h.send(JdCatering, "save_catering", values=sent)).wait_all()

        with self.assertLogs("lex.ui", level="ERROR") as logged:
            _session(steps, "/t1jd/catering", "tab-jd-finding")
        self.assertEqual(SAVED, [{"headcount": 1}, {"headcount": 1}])
        self.assertTrue(any("finding" in one for one in logged.output), logged.output)
        drawn = _node(f"const pick = {page_forms.ROW_PROBLEM_JS};"
                      "console.log(JSON.stringify([pick('', 'x'.repeat(301)), pick('', 'x'.repeat(300)).length]));")
        self.assertEqual(json.loads(drawn), ["", 300])


class TestCluster01jc_ReviewR2DocsAndLook(SimpleTestCase):
    """1.2178-1.2179: the docs say a refused job's dismissal left its hold; the light stripe shows."""

    def test_1_2178_the_docs_say_a_job_refused_before_it_ran_leaves_what_it_held(self) -> None:
        """
        Scenario 1.2178: dialogs.md on on_dismiss=
        Given: the dialogs page
        When:  it is read
        Then:  it says that a job refused or failed before it ran never ran on_dismiss=, so what it held stays held
        """
        page = " ".join((ROOT / "docs_site/content/let-people-act/dialogs.md").read_text(encoding="utf-8").split())
        self.assertIn("refused or failed before it ran", page)
        self.assertIn("stays held", page)

    def test_1_2179_the_light_stripe_reads_against_the_canvas_and_the_panel(self) -> None:
        """
        Scenario 1.2179: look.LIGHT["stripe"]
        Given: the look's light mode
        When:  the stripe's contrast is computed
        Then:  it reads at 1.15:1 or more against the canvas and the panel; ink, muted and the error's red read at
               4.5:1 or more on it
        """
        from lex.lex_app.reflex import look

        c = look.colours("light")
        for under in ("bg", "panel"):
            self.assertGreaterEqual(look.contrast(c["stripe"], c[under]), 1.15, under)
        for words in ("ink", "muted", "bad"):
            self.assertGreaterEqual(look.contrast(c[words], c["stripe"]), 4.5, words)
