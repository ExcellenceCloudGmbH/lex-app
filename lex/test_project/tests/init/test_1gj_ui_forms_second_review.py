"""Family D as re-reviewed: a step's handler runs while any step holding it is open, a locked step's handler is
nowhere else; PDFs inline unsandboxed, images sandboxed; a handed-over file not held any more goes when its run ends;
a guarded job form is sent once its job is accepted.

Intent: a handler a page step holds is refused only while every step holding it is locked, and a handler a lockable
step holds cannot also sit on another page or outside the steps, where the gate would surprise. A PDF must still
open in the browser's viewer (a sandbox blocks it); an image is sandboxed. A file a run was handed and the field no
longer holds (the person left meanwhile) is deleted when the run ends, however it ends. A job that leaving does not
stop has taken the form's input: the guard no longer asks. A regression refuses an open step's handler, lets a
locked step's handler be reached from elsewhere, breaks the PDF preview, leaks a handed-over file, or asks before
leaving a form whose job already runs.
Cluster 1gj -- scenarios 1.1282-1.1285. Type: U (and E for the preview route).
Covers: lex/lex_app/reflex/ui/pages/steps.py (placed, gate), lex/lex_app/reflex/ui/pages/vocab.py (Button.click),
lex/lex_app/reflex/ui/pages/forms.py (form submit placement), lex/lex_app/reflex/ui/workspace.py (serve_preview),
lex/lex_app/reflex/ui/uploads.py (ended), lex/lex_app/reflex/ui/handlers.py (job acceptance), lex/lex_app/reflex/ui/
forms.py (accepted).
Run: python -m lex pytest lex/test_project/tests/init/test_1gj_ui_forms_second_review.py -v
"""

from __future__ import annotations

import asyncio
import os
import pathlib
import tempfile
import threading
from unittest import mock

import pytest
from django.test import SimpleTestCase
from starlette.applications import Starlette
from starlette.testclient import TestClient

from lex import ui
from lex.lex_app.reflex import session
from lex.lex_app.reflex.ui import private, testing, uploads, workspace
from lex.lex_app.reflex.ui.pages import steps as page_steps
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

PDF = b"%PDF-1.7\n" + b"x" * 20_000
GATE = threading.Event()
RAN: list = []


class GateState(ui.State):
    """Handlers held by page steps, and job forms with a file."""

    why_second_waits: str = "Not yet."

    @ui.action
    def note_it(self):
        RAN.append("note")

    @ui.action
    def locked_only(self):
        RAN.append("locked")

    @ui.action
    def shared_later(self):
        RAN.append("shared")

    @ui.action
    def in_the_bar(self):
        RAN.append("bar")

    @ui.job
    def keep_going(self, values):
        GATE.wait(5)
        raise ui.Refuse("Not this file.")

    @ui.job
    def go_on_job(self, values):
        GATE.wait(5)

    @ui.job(stop_on_leave=True)
    def stops_on_leave(self, values):
        GATE.wait(5)


def _steps(route: str, first: list, second: list, bar=None):
    page_steps._STEPS.pop(route, None)
    return ui.record(title="Gate", sections=[ui.section("Gate", ui.steps([
        ui.step("First", body=first), ui.step("Second", body=second, locked=GateState.why_second_waits)],
        bar=bar))]).build(Build(page=route.strip("/").replace("-", "_"), route=route))


def _session(steps, page):
    async def scenario():
        async with testing.Harness(user="anna", token="tab1") as harness:
            await harness.navigate(page)
            await (await harness.send(State, "ui_open", page=page))
            return await steps(harness)

    return asyncio.run(scenario())


def _disk() -> list:
    area = workspace.find(uploads.FORMS, tab="tab1", owner="anna")
    if area is None or area._folder is None:
        return []
    return sorted(one.name for one in area._folder.iterdir() if not one.name.startswith("."))


class TestCluster01gj_SecondReview(SimpleTestCase):
    """Cluster 1gj: family D as re-reviewed."""

    def setUp(self):
        workspace.clear()
        private.clear()
        RAN.clear()
        GATE.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(pathlib.Path(self.dir.name) / "ws")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)

    def test_01_1282_a_handler_runs_while_a_step_holding_it_is_open_and_lives_nowhere_else(self):
        """
        Scenario 1.1282 (N-1): every holding step counts; a lockable step's handler is not placed elsewhere
        Given: note_it in an open step and in a locked one; locked_only in the locked step only
        When: each is sent straight; then shared_later, held by the locked step, is placed on another page, in
              the steps' bar, and (the other order) first on a page and then in a locked step
        Then: note_it runs, locked_only is refused with the step's reason; each shared placement is refused when
              built, saying to give the step its own handler
        """
        _steps("/gate-one", [ui.button("Note", GateState.note_it)],
               [ui.button("Note", GateState.note_it), ui.button("Locked", GateState.locked_only)])

        async def steps(h):
            await (await h.send(GateState, "note_it"))
            await (await h.send(GateState, "locked_only"))
            return list(RAN), [o.message for o in h.outcomes if o.kind == "refused"]

        ran, refused = _session(steps, "/gate-one")
        self.assertEqual(ran, ["note"], "held by an open step: it runs")
        self.assertEqual(refused, ["Not yet."])

        _steps("/gate-two", [ui.text("First")], [ui.button("Shared", GateState.shared_later)])
        with self.assertRaises(PageError) as caught:
            ui.embed(ui.section("Elsewhere", ui.button("Shared", GateState.shared_later)), name="gate-elsewhere")
        self.assertIn("give the step its own handler", str(caught.exception))
        with self.assertRaises(PageError) as caught:
            _steps("/gate-three", [ui.text("First")], [ui.button("Locked", GateState.locked_only)],
                   bar=ui.next_bar("Go on.", ui.button("Go", GateState.locked_only)))
        self.assertIn("give the step its own handler", str(caught.exception))
        ui.embed(ui.section("Bar", ui.button("Bar", GateState.in_the_bar)), name="gate-bar-first")
        with self.assertRaises(PageError) as caught:
            _steps("/gate-four", [ui.text("First")], [ui.button("Bar", GateState.in_the_bar)])
        self.assertIn("give the step its own handler", str(caught.exception))

    def test_02_1283_a_pdf_inline_unsandboxed_an_image_sandboxed(self):
        """
        Scenario 1.1283 (N-2): the preview's headers per kind
        When: the owner asks for a staged PDF and a staged PNG
        Then: both inline, of the server's type, nosniff, no-store; the PNG with Content-Security-Policy: sandbox,
              the PDF without one (the browser's viewer does not run in a sandbox)
        """
        area = workspace.reach_for(uploads.forms_space(1), tab="t1", owner="anna")
        pdf, png = area.stage_file("plan.pdf", b"%PDF-1.7"), area.stage_file("photo.png", b"\x89PNG")

        async def anna(request):
            return "anna"

        with mock.patch.object(session, "_request_principal", anna):
            client = TestClient(session.transformer(Starlette()))
            replies = {one.name: client.get(f"{workspace.PREVIEW_PREFIX}{one.area}/{one.key}") for one in (pdf, png)}
        for name, kind in (("plan.pdf", "application/pdf"), ("photo.png", "image/png")):
            headers = replies[name].headers
            with self.subTest(name=name):
                self.assertEqual((replies[name].status_code, headers["content-type"], headers["cache-control"],
                                  headers["x-content-type-options"]), (200, kind, "no-store", "nosniff"))
                self.assertTrue(headers["content-disposition"].startswith("inline"))
        self.assertEqual(replies["photo.png"].headers["content-security-policy"], "sandbox")
        self.assertNotIn("content-security-policy", replies["plan.pdf"].headers)

    def test_03_1284_a_handed_over_file_not_held_any_more_goes_when_its_run_ends(self):
        """
        Scenario 1.1284 (N-3): ended() deletes, in lex.ui's own area, what a run was handed and no field holds
        Given: a job form whose job refuses at its end
        When: a file is sent and the job refuses (the field still holds it); then a file is sent, the page is opened
              again while the job runs, and the job refuses
        Then: the first stays (listed and on disk); the second, no longer held, is deleted when the run ends
        """
        ui.form(title="Keep", submit=GateState.keep_going, fields=[
            ui.field("scan", kind="file", accept=[".pdf"], required=True)]).build(
            Build(page="keep", route="/gate-keep"))

        async def steps(h):
            out = {}
            await h.upload(GateState.keep_going, "scan", {"a.pdf": PDF})
            GATE.set()
            await (await h.send(GateState, "keep_going", values={})).wait_all()
            out["refused"] = (len(dict((await h._state(State)).ui_uploads)), _disk())
            await (await h.send(State, "ui_open", page="/gate-keep"))        # a new visit: the field empties
            GATE.clear()
            await h.upload(GateState.keep_going, "scan", {"b.pdf": PDF})
            job = await h.send(GateState, "keep_going", values={})
            await asyncio.sleep(0.2)
            await (await h.send(State, "ui_open", page="/gate-keep"))
            out["during"] = _disk()
            GATE.set()
            await job.wait_all()
            await asyncio.sleep(0.05)
            out["after"] = _disk()
            return out

        out = _session(steps, "/gate-keep")
        self.assertEqual((out["refused"][0], len(out["refused"][1])), (1, 1), "a refusal leaves the file in the field")
        self.assertEqual(len(out["during"]), 1, "the running job's file stays")
        self.assertEqual(out["after"], [], "not held any more: gone when the run ended")

    def test_04_1285_a_guarded_job_form_is_sent_once_its_job_is_accepted(self):
        """
        Scenario 1.1285 (c): ui_sent counts a job's acceptance when leaving does not stop it
        When: a guarded job form (go_on_job) and a guarded stop_on_leave one are sent; their jobs wait
        Then: go_on_job's ui_sent is 1 while it runs (the guard's snapshot is taken again); stops_on_leave's is 0
              (leaving stops it, so the guard still asks)
        """
        for handler, route in ((GateState.go_on_job, "/gate-go"), (GateState.stops_on_leave, "/gate-stop")):
            ui.form(title="Go", submit=handler, guard=True, fields=[ui.field("note")]).build(
                Build(page=route.strip("/").replace("-", "_"), route=route))

        async def steps(h):
            first = await h.send(GateState, "go_on_job", values={"note": "x"})
            second = await h.send(GateState, "stops_on_leave", values={"note": "x"})
            await asyncio.sleep(0.2)
            counted = dict((await h._state(State)).ui_sent)
            GATE.set()
            await first.wait_all()
            await second.wait_all()
            return counted

        counted = _session(steps, "/gate-go")
        self.assertEqual(counted.get("GateState.go_on_job"), 1)
        self.assertEqual(counted.get("GateState.stops_on_leave", 0), 0)
