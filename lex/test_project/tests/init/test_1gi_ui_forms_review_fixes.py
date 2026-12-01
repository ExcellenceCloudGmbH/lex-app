"""Family D as reviewed: uploads bound to their page and person and never half kept, steps opened and gated on the
server, reviewed jobs told apart by module, and the minors.

Intent: a drop the browser abandons leaves nothing; a drop is taken only for a field on the page the tab shows and
only for a person the receiving handler would let in; a click on a step only asks for the address, which the server
decides on; the handlers of a locked step are refused on the server, whatever sends them; two modules' reviewed jobs
of one name each start only by their own review. A regression keeps a half upload, takes a file for a page the
person is not on or a handler they may not run, opens a locked step, runs a locked step's handler, or starts one
module's job with the other's review.
Cluster 1gi -- scenarios 1.1275-1.1281. Type: U.
Covers: lex/lex_app/reflex/ui/uploads.py (receive, FileField, declare, ended, forget_visit, remove),
lex/lex_app/reflex/ui/pages/steps.py (open_step, gate), lex/lex_app/reflex/ui/handlers.py (job_handler, the step
gate in action and job), lex/lex_app/reflex/ui/pages/jobparts.py (review job ids), lex/lex_app/reflex/ui/forms.py
(_rows, clean), lex/lex_app/reflex/ui/pages/forms.py (_file, _guard), lex/lex_app/reflex/ui/workspace.py
(serve_preview), lex/lex_app/reflex/ui/testing.py (Harness.upload cut=).
Run: python -m lex pytest lex/test_project/tests/init/test_1gi_ui_forms_review_fixes.py -v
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
from lex.lex_app.reflex.ui import handlers, private, review, runs, testing, uploads, workspace
from lex.lex_app.reflex.ui.pages import jobparts
from lex.lex_app.reflex.ui.pages import steps as page_steps
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State
from lex.test_project.tests.init import _ui_review_twin as twin

pytestmark = pytest.mark.init

PDF = b"%PDF-1.7\n" + b"x" * 30_000
GATE = threading.Event()
SENT: list = []
RAN: list = []


@ui.rule
def only_anna(user, params):
    return True if user.id == "anna" else "Only anna sends statements."


class FixState(ui.State):
    """Forms with files, a steps page, a job that holds what it was sent."""

    plan: str = ""
    why_review_waits: str = "Choose a plan first."
    opened: int = 0
    regions: list | None = None

    @ui.action
    def send_here(self, values):
        RAN.append(("here", values["scan"].name))

    @ui.action
    def send_many(self, values):
        RAN.append(("many", [one.name for one in values["scan"]]))

    @ui.action
    def send_there(self, values):
        RAN.append(("there", values["scan"].name))

    @ui.action(requires=only_anna)
    def send_guarded(self, values):
        RAN.append(("guarded", values["scan"].name))

    @ui.job
    def send_slowly(self, values):
        GATE.wait(5)
        RAN.append(("slow", values["scan"].read()[:5]))

    @ui.load
    def open_plan(self):
        self.opened += 1

    @ui.action
    def choose(self, plan: str):
        self.plan, self.why_review_waits = plan, ""

    @ui.action
    def approve(self):
        RAN.append(("approve", self.plan))

    @ui.action
    def holders(self, values):
        RAN.append(("holders", len(values["rows"])))

    @ui.action
    def tag(self, values):
        RAN.append(("tag", values["region"]))


class Sender(ui.State):
    """This module's reviewed send, named like the twin's."""

    def _summary(self, plan: str):
        return [ui.fact("Plan", plan)]

    @ui.job(confirm=ui.review("Send this module's plan", summary="_summary"))
    def send(self, plan: str):
        SENT.append(("here", plan))


def _file(key="scan", **more):
    return ui.field(key, kind="file", accept=[".pdf"], required=True, **more)


def _pages() -> str:
    for route in ("/fix-steps",):
        page_steps._STEPS.pop(route, None)
    here = ui.form(title="Here", submit=FixState.send_here, fields=[_file()], guard=True).build(
        Build(page="here", route="/fix-here"))
    ui.form(title="There", submit=FixState.send_there, fields=[_file()]).build(Build(page="there", route="/fix-there"))
    ui.form(title="Many", submit=FixState.send_many, fields=[_file(max_files=2)]).build(
        Build(page="many", route="/fix-many"))
    ui.form(title="Guarded", submit=FixState.send_guarded, fields=[_file()]).build(
        Build(page="guarded", route="/fix-guarded"))
    ui.form(title="Slow", submit=FixState.send_slowly, fields=[_file()]).build(Build(page="slow", route="/fix-slow"))
    ui.form(title="Rows", submit=FixState.holders, fields=[ui.repeat("rows", [ui.field("share", kind="number")],
                                                                      max=3)]).build(Build(page="rows"))
    ui.form(title="Tag", submit=FixState.tag, fields=[ui.field("region", options=FixState.regions,
                                                                allow_new=True)]).build(Build(page="tag"))
    ui.record(title="Plan", load=FixState.open_plan, sections=[ui.section("Plan", ui.steps([
        ui.step("Choose", body=[ui.button("North", FixState.choose, "north")]),
        ui.step("Review", body=[ui.button("Approve", FixState.approve)], locked=FixState.why_review_waits)]))]).build(
        Build(page="plan", route="/fix-steps"))
    handlers.register_page("/fix-steps", [FixState.open_plan], [], "")
    for review_button in (ui.button("Send", Sender.send, "P-1"), ui.button("Send twin", twin.Sender.send, "P-1")):
        ui.embed(ui.section("Send", review_button), name=f"fix-review-{review_button.label}")
    return str(here) + "\n".join(here._get_all_hooks())


def _ident(handler, key="scan") -> str:
    return f"{handlers.load_id(handler)}|{key}"


def _session(steps, user="anna", page="/fix-here"):
    async def scenario():
        async with testing.Harness(user=user, token="tab1") as harness:
            await harness.navigate(page)
            await (await harness.send(State, "ui_open", page=page))
            return await steps(harness)

    return asyncio.run(scenario())


def _disk(owner="anna") -> list:
    area = workspace.find(uploads.FORMS, tab="tab1", owner=owner)
    if area is None or area._folder is None:
        return []
    return sorted(one.name for one in area._folder.iterdir() if not one.name.startswith("."))


class TestCluster01gi_FormsReviewFixes(SimpleTestCase):
    """Cluster 1gi: family D as reviewed."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.text = _pages()

    def setUp(self):
        workspace.clear()
        private.clear()
        review.clear()
        RAN.clear()
        SENT.clear()
        twin.SENT.clear()
        GATE.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(pathlib.Path(self.dir.name) / "ws")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)

    def test_01_1275_a_drop_the_browser_abandons_leaves_nothing(self):
        """
        Scenario 1.1275 (I-1): a drop cut off part way keeps none of its files
        Given: anna's tab on the "many" form (two files)
        When: a.pdf and b.pdf are dropped together and the browser goes away while b.pdf arrives
        Then: the field lists nothing, the area holds no file and nothing of it is on disk
        """
        async def steps(h):
            await h.upload(FixState.send_many, "scan", [("a.pdf", PDF), ("b.pdf", PDF)], chunk=4096, cut=14)
            await asyncio.sleep(0.05)
            area = workspace.find(uploads.FORMS, tab="tab1", owner="anna")
            return dict((await h._state(State)).ui_uploads), [] if area is None else area.files, _disk()

        listed, files, disk = _session(steps, page="/fix-many")
        self.assertEqual((listed, files, disk), ({}, [], []))

    def test_02_1276_a_drop_is_taken_only_on_its_page_and_for_whom_its_handler_lets_in(self):
        """
        Scenario 1.1276 (I-2): the page the tab shows must hold the field; the receiving handler's requires= is met
        When: on the "here" page, a file is dropped on the "there" form's field; on the guarded page, bob drops a
              file (the handler requires only_anna), then anna does
        Then: the drop for the other page stages nothing; bob's is refused at the field with the rule's sentence and
              stages nothing; anna's is taken
        """
        def other_page(h):
            async def go():
                await h.upload(FixState.send_there, "scan", {"a.pdf": PDF})
                return dict((await h._state(State)).ui_uploads), _disk()
            return go()

        listed, disk = _session(other_page)
        self.assertEqual((listed, disk), ({}, []), "a field of a page the tab does not show takes nothing")

        def guarded(owner):
            async def go(h):
                await h.upload(FixState.send_guarded, "scan", {"a.pdf": PDF})
                state = await h._state(State)
                return dict(state.ui_uploads), dict(state.ui_invalid).get("FixState.send_guarded|scan"), _disk(owner)
            return go

        bob = _session(guarded("bob"), user="bob", page="/fix-guarded")
        self.assertEqual((bob[0], bob[2]), ({}, []))
        self.assertEqual(bob[1], "Only anna sends statements.")
        anna = _session(guarded("anna"), page="/fix-guarded")
        self.assertEqual([one["name"] for one in anna[0][_ident(FixState.send_guarded)]], ["a.pdf"])

    def test_03_1277_a_click_on_a_step_asks_for_the_address_only(self):
        """
        Scenario 1.1277 (I-3): ui_step_open returns the address; the server opens the step when the address arrives
        Given: the plan page; the plan chosen (Review open to be opened)
        When: Review is clicked; then the address arrives
        Then: the click returns a redirect to ?step=review and the open step is still Choose; once the address
              arrives it is Review
        """
        async def steps(h):
            await (await h.send(FixState, "choose", plan="north"))
            await (await h.send(State, "ui_step_open", step=1))
            after_click = dict((await h._state(State)).ui_steps)["/fix-steps"]
            await h.navigate("/fix-steps?step=review")
            await (await h.send(State, "ui_open", page="/fix-steps"))
            return after_click, dict((await h._state(State)).ui_steps)["/fix-steps"]

        clicked, followed = _session(steps, page="/fix-steps")
        self.assertEqual((clicked, followed), ("choose", "review"))

    def test_04_1278_a_locked_steps_handler_is_refused_on_the_server(self):
        """
        Scenario 1.1278 (I-4): a handler built in a locked step's body is refused, however it is sent
        When: approve (in Review, locked until a plan is chosen) is sent straight; the plan is chosen; approve again
        Then: the first is refused with the step's reason and does not run; the second runs
        """
        async def steps(h):
            await (await h.send(FixState, "approve"))
            refused = next((o.message for o in h.outcomes if o.kind == "refused"), "")
            ran_before = list(RAN)
            await (await h.send(FixState, "choose", plan="north"))
            await (await h.send(FixState, "approve"))
            return refused, ran_before, list(RAN)

        refused, before, after = _session(steps, page="/fix-steps")
        self.assertEqual(refused, "Choose a plan first.")
        self.assertEqual(before, [])
        self.assertEqual(after, [("approve", "north")])

    def test_05_1279_two_modules_same_named_reviewed_jobs_each_start_only_by_their_own_review(self):
        """
        Scenario 1.1279 (I-5): a review names its job by its module-qualified id
        Given: Sender.send here and Sender.send in the twin module, both reviewed
        When: each review is opened and confirmed; then a key armed for the twin's send is spent on this send
        Then: each confirm starts its own job; the twin's key never starts this module's send
        """
        here, there = handlers.load_id(Sender.send), handlers.load_id(twin.Sender.send)

        async def steps(h):
            for ident in (here, there):
                await (await h.send(jobparts.ReviewView, "open", dialog="fix-review", job=ident,
                                    args=["P-1"])).wait_all()
                await (await h.send(jobparts.ReviewView, "confirm")).wait_all()
            call = runs.call_key(twin.Sender.send.fn.__ui_fn__, ("P-2",), {})
            key = review.issue(tab=h.token, owner="anna", job=there, call=call)
            review.arm(key, tab=h.token, owner="anna", ticked=0, typed="")
            await (await h.send(Sender, "send", plan="P-2", ui_review=key)).wait_all()
            return list(SENT), list(twin.SENT)

        mine, theirs = _session(steps)
        self.assertNotEqual(here, there)
        self.assertEqual(mine, [("here", "P-1")], "this module's review ran this module's job, once")
        self.assertEqual(theirs, [("twin", "P-1")], "and the twin's ran the twin's")

    def test_06_1280_the_guard_sees_a_drop_and_a_running_job_keeps_its_file(self):
        """
        Scenario 1.1280 (M-2, M-3): held file ids are in the form; the zone waits while the handler runs; a file
        handed to a running job is never deleted
        When: the "here" form is built; a file is sent to the slow job and the page opened again while it runs
        Then: a hidden input carries the field's file ids; the drop zone and Remove are disabled while the handler
              runs; the guard's snapshot is taken again only after a success; the running job's file stays on disk
              through the new visit and the job reads it; it goes once the job has finished
        """
        ident = _ident(FixState.send_here)
        zone_waits = ('"data-rfds-component":"file_upload","data-rfds-label-position":"top","data-rfds-mode":'
                      '(((isTrue(reflex___state____state__lex___lex_app___reflex___ui___state____state.'
                      'ui_running_rx_state_')
        for needle, why in (('name:"scan__files"', "held file ids are part of the form"),
                            ('ui_sent_rx_state_?.["FixState.send_here"]', "clean again after a success only"),
                            (zone_waits, "the zone waits while the handler runs")):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.text, why)
        self.assertIn(f'ui_uploads_rx_state_?.["{ident}"]', self.text)

        async def steps(h):
            await h.upload(FixState.send_slowly, "scan", {"a.pdf": PDF})
            job = await h.send(FixState, "send_slowly", values={})
            await asyncio.sleep(0.2)
            await (await h.send(State, "ui_open", page="/fix-slow"))
            during = _disk()
            GATE.set()
            await job.wait_all()
            await asyncio.sleep(0.05)
            return during, _disk(), list(RAN)

        during, after, ran = _session(steps, page="/fix-slow")
        self.assertEqual(len(during), 1, "the running job's file stays through a new visit")
        self.assertEqual(ran, [("slow", b"%PDF-")])
        self.assertEqual(after, [], "gone once the job has finished")

    def test_07_1281_the_minors(self):
        """
        Scenario 1.1281 (M-1, M-4, M-5, M-6, M-7): RFDS's guard props; a check compared by name; rows past max not
        read; a choice whose options are None keeps a typed value as new; an image preview
        is sandboxed (a PDF is not: 1.1283)
        Then: RFDS's guard takes the props lex.ui sets; a file field declared again with another function object of
              the same name is the same field; 60 rows say "At most 3 rows." and nothing past the fourth is checked;
              tag "Nordic" with no options is {"value": "Nordic", "new": True}; the preview answers with
              Content-Security-Policy: sandbox
        """
        from rfds.patterns.forms.guard import _guard_class

        props = set(_guard_class().get_props())
        self.assertTrue({"when", "form_id", "snapshot_key", "title", "description", "stay_label",
                         "leave_label"} <= props, props)

        made = []
        for _ in range(2):
            def same(name, head):
                return None
            made.append(same)
        import dataclasses
        first = dataclasses.replace(uploads._FIELDS[_ident(FixState.send_here)], ident="fix|same", check=made[0])
        self.addCleanup(uploads._FIELDS.pop, "fix|same", None)
        self.assertEqual(uploads.declare(first), "")
        self.assertEqual(uploads.declare(dataclasses.replace(first, check=made[1])), "",
                         "the same check written again (a reload) is the same field")

        rows = testing.run(FixState, "holders", values={
            **{f"rows.{n}.share": str(n + 1) for n in range(4)}, **{f"rows.{n}.share": "x" for n in range(4, 60)}})
        self.assertEqual(rows.invalid, {"rows": "At most 3 rows."})

        tag = testing.run(FixState, "tag", values={"region": "Nordic"})
        self.assertEqual(tag.invalid, {})
        self.assertEqual(RAN[-1], ("tag", {"value": "Nordic", "new": True}))

        area = workspace.reach_for(uploads.forms_space(1), tab="t1", owner="anna")
        handle = area.stage_file("photo.png", b"\x89PNG")

        async def anna(request):
            return "anna"

        with mock.patch.object(session, "_request_principal", anna):
            reply = TestClient(session.transformer(Starlette())).get(
                f"{workspace.PREVIEW_PREFIX}{handle.area}/{handle.key}")
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.headers["content-security-policy"], "sandbox")
