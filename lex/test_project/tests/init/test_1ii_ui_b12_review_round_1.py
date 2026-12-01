"""lex.ui final review, fix batch B12, fix round 1: the B12 review's minor findings (m-1, m-2, m-4, n-1, n-2, n-3).

Intent: a reveal and its hidden section come in pairs on every page, also one whose buttons open dialogs. A person
who comes back to the page a job wrote to keeps what it wrote, also when the process that ran the job has ended
meanwhile: a dead process's marks never reset a page the tab shows again. Stop is offered for every job that can
stop -- one whose body returns a generator method's run, or calls a helper of its state that reports progress --
and not for one that can never stop. A code piece of a sentence is never sent for translation, also when it holds a
`{name}` (which is filled). A left page's reset that waits for a job's `on_end` waits at most HOLDING_SECONDS. The
test harness sends a catch-all route's segments as a browser does: as `splat`, a list, and nothing for an empty
optional one. A regression builds a dead reveal button on a page with a dialog, wipes a returning person's data,
hides Stop from a job that would obey it, translates code, holds a reset forever, or tests a handler with route
values no browser sends.
Cluster 1ii -- scenarios 1.1821-1.1826. Type: U (pages built; ui_open and handlers through ui.testing.Harness).
Covers: lex/lex_app/reflex/ui/pages/kinds.py (Kind.build, pairs), lex/lex_app/reflex/ui/state.py (ui_open),
lex/lex_app/reflex/ui/runs.py (can_stop, sweep, HOLDING_SECONDS), lex/lex_app/reflex/ui/pages/vocab.py (marked),
lex/lex_app/reflex/ui/testing.py (the router's route values).
Run: python -m lex pytest lex/test_project/tests/init/test_1ii_ui_b12_review_round_1.py -v
"""

from __future__ import annotations

import threading
import time
from types import SimpleNamespace
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import handlers, runs, testing
from lex.lex_app.reflex.ui.pages import declare
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.test_project.tests.init.test_1hu_ui_long_work_lifecycle import _finalize_only, _open, _session, _until

pytestmark = pytest.mark.init

GATE = threading.Event()


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


class B12rDesk(ui.State):
    """A tool's state: a form's submit, a dialog's submit, and jobs that stop in different ways."""

    note: str = ""

    @ui.action
    def go(self, values):
        self.note = str(values.get("name") or "")

    @ui.action
    def send_note(self, values):
        self.note = str(values.get("note") or "")

    @ui.job
    def delegated(self):
        return self._steps()

    def _steps(self):
        yield ui.progress(0.5, "Half")

    @ui.job
    def helped(self):
        self._work()

    def _work(self):
        self.progress(0.5, "Half")

    @ui.job
    def deep(self):
        self._outer()

    def _outer(self):
        self._work()

    @ui.job
    def plain(self):
        self._quiet()

    def _quiet(self):
        self.note = "done"


NOTE = ui.dialog("Send a note", fields=[ui.field("note", required=True)], submit=B12rDesk.send_note)


def _tool(result):
    return ui.form(title="Tool", fields=[ui.field("name")], submit=B12rDesk.go, result=result,
                   actions=[ui.button("Note", opens=NOTE)])


class B12rShown(ui.State):
    """What the writer page shows; its job writes it from another state."""

    text: str = ""


class B12rWriter(ui.State):
    @ui.job
    def run(self):
        self.state(B12rShown).text = "first"
        yield ui.progress(0.5, "Half")
        GATE.wait(5)


class B12rCalm(ui.State):
    words: str = "calm"


class B12rRouter(ui.State):
    seen_params: dict = {}

    @ui.action
    def look(self):
        self.seen_params = dict(self.router.page.params)


def _writer_page():
    return ui.record(title="Writer", sections=[ui.section("Writer", ui.text(B12rShown.text),
                                                          ui.button("Run", B12rWriter.run))])


def _calm_page():
    return ui.record(title="Calm", sections=[ui.section("Calm", ui.text(B12rCalm.words))])


ROUTES = {"/b12r/writer": _writer_page, "/b12r/calm": _calm_page}


class TestCluster01ii_B12ReviewRound1(SimpleTestCase):
    """Cluster 1ii: the B12 review's minor findings."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for route, fn in ROUTES.items():
            page = (lambda made: (lambda: made()))(fn)
            page.__name__ = "b12r_" + route.rsplit("/", 1)[-1]
            declare.page(route)(page)
        _finalize_only(ROUTES)

    def setUp(self):
        GATE.clear()
        self.addCleanup(GATE.set)

    # -- 1.1821 --------------------------------------------------------------------------------------------------------
    def test_01_1821_reveal_pairs_are_checked_on_a_page_with_a_dialog(self):
        """
        Scenario 1.1821: the reveal/hidden pair check on a page whose button opens a dialog (B12 review, m-1)
        Given: a tool with a "Note" button opening a ui.dialog, and a hidden "Corrections" section in its result
        When: it is built with a reveal of "Corrections"; with a reveal of "Correction" (a typo); with no reveal
        Then: the pair builds, with its dialog; the typo is refused naming both titles; the hidden section without a
              reveal is refused naming it -- as on a page without a dialog
        """
        hidden = ui.section("Corrections", ui.text("Fix the rows."), hidden=True)
        good = _tool([ui.section("Summary", ui.text("Done."), actions=[ui.reveal("Corrections")]), hidden])
        built = _text(good.build(Build(page="tool", route="/b12r/tool")))
        self.assertIn("ui_reveal", built)
        self.assertIn("Send a note", built, "the dialog is drawn beside the page")
        typo = _tool([ui.section("Summary", ui.text("Done."), actions=[ui.reveal("Correction")]), hidden])
        with self.assertRaises(PageError) as named:
            typo.build(Build(page="tool", route="/b12r/tool"))
        self.assertIn("Correction", str(named.exception))
        self.assertIn("`Corrections`", str(named.exception))
        alone = _tool([ui.section("Summary", ui.text("Done.")), hidden])
        with self.assertRaises(PageError) as never:
            alone.build(Build(page="tool", route="/b12r/tool"))
        self.assertIn("ui.reveal", str(never.exception))

    # -- 1.1822 --------------------------------------------------------------------------------------------------------
    def test_02_1822_coming_back_after_a_dead_process_keeps_what_the_job_wrote(self):
        """
        Scenario 1.1822: the person returns to the page the job wrote to, and its process has ended (B12 review, m-2)
        Given: the writer page; its job wrote "first" into B12rShown and waits; the person opened the calm page (the
               reset of B12rShown waits on the job)
        When: the backend process is another one now and the person opens the writer page again
        Then: B12rShown still holds "first": the page shown uses it, so the dead process's marks reset nothing
        """
        key = runs.key_of(B12rWriter.run)

        async def steps(h):
            await _open(h, "/b12r/writer")
            job = await h.send(B12rWriter, "run")

            async def wrote():
                return (await h.fields(B12rShown))["text"] == "first" and \
                    bool(dict((await h._state(ui.State)).ui_running).get(key))

            await _until(wrote, "the job's first write")
            await _open(h, "/b12r/calm")
            held = (await h.fields(B12rShown))["text"]
            with mock.patch.object(runs, "BOOT", "a-process-started-after"):
                await _open(h, "/b12r/writer")
                back = (await h.fields(B12rShown))["text"]
            GATE.set()
            await job.wait_all()
            return held, back

        held, back = _session(steps)
        self.assertEqual(held, "first", "the reset waits while the job runs")
        self.assertEqual(back, "first", "the page shown again keeps what the job wrote")

    # -- 1.1823 --------------------------------------------------------------------------------------------------------
    def test_03_1823_stop_is_offered_for_a_job_that_stops_through_its_states_methods(self):
        """
        Scenario 1.1823: jobs that stop through a method of their state (B12 review, m-4)
        Given: a job returning a generator method's run; one calling a helper that calls self.progress; one calling a
               helper that calls that helper; one whose helper does neither
        When: the job's progress is drawn (a form's submit, a table's toolbar)
        Then: the first three can stop and their progress has Stop; the last cannot, and has no Stop
        """
        from lex.lex_app.reflex.ui.pages import forms

        for job, stops in ((B12rDesk.delegated, True), (B12rDesk.helped, True), (B12rDesk.deep, True),
                           (B12rDesk.plain, False)):
            with self.subTest(job=job.fn.__name__):
                self.assertIs(runs.can_stop(job), stops)
                drawn = _text(forms.job_progress(job))
                self.assertEqual("ui_cancel" in drawn, stops, "Stop is drawn exactly when the job can stop")

    # -- 1.1824 --------------------------------------------------------------------------------------------------------
    def test_04_1824_a_code_piece_holding_a_name_is_filled_never_translated(self):
        """
        Scenario 1.1824: `{name}` inside a code piece (B12 review, n-1)
        Given: "Run `lex {cmd}` now." with cmd="check", and with cmd a state value
        When: each is built as ui.text
        Then: the code element holds "lex " and the value; the code piece is never a translation key; the words
              around it are
        """
        ctx = Build(page="t", route="/t")
        plain = _text(ui.text("Run `lex {cmd}` now.", cmd="check").build(ctx))
        self.assertIn("data-lex-code", plain)
        self.assertNotIn('rfdsI18n.t("lex {cmd}"', plain, "code is never sent for translation")
        self.assertIn('"lex "', plain)
        self.assertIn('"check"', plain)
        self.assertIn('rfdsI18n.t("Run "', plain, "the words around it are translated")
        state = _text(ui.text("Run `lex {cmd}` now.", cmd=B12rDesk.note).build(ctx))
        self.assertNotIn('rfdsI18n.t("lex {cmd}"', state)
        self.assertIn("note", state, "the state value is put in")

    # -- 1.1825 --------------------------------------------------------------------------------------------------------
    def test_05_1825_a_held_reset_waits_at_most_holding_seconds(self):
        """
        Scenario 1.1825: a left page's reset held for a job's on_end that never came (B12 review, n-2)
        Given: the tab holds a reset of B12rShown, stamped by this process now
        When: the person opens a page HOLDING_SECONDS - 60 seconds later, and again HOLDING_SECONDS + 1 later
        Then: the first open keeps the hold; the second clears it
        """
        name = B12rShown.get_full_name()
        real = time.time

        def later(seconds):
            return SimpleNamespace(time=lambda: real() + seconds, monotonic=time.monotonic, sleep=time.sleep)

        async def steps(h):
            await _open(h, "/b12r/calm")
            (await h._state(ui.State))._ui_holding = [runs.held(name)]
            with mock.patch.object(runs, "time", later(runs.HOLDING_SECONDS - 60)):
                await _open(h, "/b12r/writer")
            soon = list((await h._state(ui.State))._ui_holding)
            with mock.patch.object(runs, "time", later(runs.HOLDING_SECONDS + 1)):
                await _open(h, "/b12r/calm")
            late = list((await h._state(ui.State))._ui_holding)
            return soon, late

        soon, late = _session(steps)
        self.assertEqual([runs.held_name(one) for one in soon], [name], "kept within HOLDING_SECONDS")
        self.assertEqual(late, [], "cleared once older than HOLDING_SECONDS")

    # -- 1.1826 --------------------------------------------------------------------------------------------------------
    def test_06_1826_a_catch_all_route_reaches_a_handler_as_a_browser_sends_it(self):
        """
        Scenario 1.1826: the harness's catch-all route values (B12 review, n-3)
        Given: a raw lex_page at /b12r/docs/[[...splat]] (Reflex's one catch-all)
        When: a handler reads the page's params on /b12r/docs/a/b, on /b12r/docs/x and on /b12r/docs
        Then: as Reflex's state.js sends them: {"splat": ["a", "b"]}, {"splat": ["x"]}, and no splat at all
        """
        async def look(h, url):
            await h.open_tab(url)
            await (await h.send(B12rRouter, "look")).wait_all()
            return (await h.fields(B12rRouter))["seen_params"]

        async def steps(h):
            return [await look(h, url) for url in ("/b12r/docs/a/b", "/b12r/docs/x", "/b12r/docs")]

        with mock.patch.dict(handlers._PAGES):          # a raw lex_page, registered as lex_page registers it
            handlers.register_page("/b12r/docs/[[...splat]]", (), (), "")
            docs, one, none = _session(steps)
        self.assertEqual(docs, {"splat": ["a", "b"]})
        self.assertEqual(one, {"splat": ["x"]})
        self.assertNotIn("splat", none)
