"""ui.lines: what a run has to say, line by line -- a toast when all is well, in the page otherwise.

Intent: after "Send reminders" the person reads "3 reminders sent." and "2 had no address." where they pressed. Written
by hand that is a list field per handler, a clear on every run and every visit, and a component per section. With
ui.lines a handler returns the lines; lex.ui shows success alone as one toast, and anything else under the button's
section (or the page's actions) until the next run or visit, never storing it. A regression stores the lines with the
state, keeps an old run's lines after a new run, shows them on the next visit, or turns a warning into a toast.
Cluster 1fv -- scenarios 1.1229-1.1232. Type: U.
Covers: lex/lex_app/reflex/ui/results.py (line, lines, to_events), lex/lex_app/reflex/ui/handlers.py (_shown,
_lines_shown), lex/lex_app/reflex/ui/runs.py (mark_started), lex/lex_app/reflex/ui/state.py (ui_lines, __getstate__,
ui_open), lex/lex_app/reflex/ui/pages/vocab.py (LinesOf, lines_of, lines_for), lex/lex_app/reflex/ui/pages/kinds.py
(section and page placement).
Run: python -m lex pytest lex/test_project/tests/init/test_1fv_ui_lines.py -v
"""

from __future__ import annotations

import asyncio

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

KEY = "Reminders.send"


class Reminders(ui.State):
    """Reminders whose runs say how they went."""

    quiet: bool = False

    @ui.action
    def all_sent(self):
        return ui.lines(ui.line("3 reminders sent.", tone="success"), ui.line("All done.", tone="success"))

    @ui.action
    def send(self):
        if self.quiet:
            return None
        return ui.lines(ui.line("3 reminders sent.", tone="success"), ui.line("2 had no address.", tone="warning"),
                        ui.line("1 bounced.", tone="error"))

    @ui.job
    def resend(self):
        yield ui.lines(ui.line("Half way: 1 failed.", tone="warning"))
        yield ui.progress(0.5, "Half")

    @ui.action
    def count(self):
        return ui.toast("Counted.")

    @ui.load
    def open(self):
        return ui.lines(ui.line("Loaded with gaps.", tone="warning"))

    @ui.rows
    def rows(self):
        return []


def _placed() -> None:
    """The page the tests' tab opens, /reminders, has a place for the handlers' lines."""
    ui.section("Reminders", ui.button("Send", Reminders.send), ui.button("Resend", Reminders.resend)).build(
        Build(page="reminders", route="/reminders"))


class TestCluster01fv_Lines(SimpleTestCase):
    """Cluster 1fv: ui.lines."""

    def setUp(self):
        _placed()

    def test_01_1229_lines_that_are_all_success_are_one_toast(self):
        """
        Scenario 1.1229: ui.lines of success lines only
        Given: an action returning two success lines
        When: it runs
        Then: one success toast "3 reminders sent. All done."; nothing waits in the page
        """
        result = testing.run(Reminders, "all_sent")
        self.assertEqual([(t.message, t.tone) for t in result.toasts], [("3 reminders sent. All done.", "success")])
        self.assertEqual(dict(result.fields.get("ui_lines") or {}), {})

    def test_02_1230_other_lines_wait_in_the_page_until_the_next_run_or_visit(self):
        """
        Scenario 1.1230: lines with a warning are shown in the page, never stored, gone after a new run or visit
        Given: an action returning success, warning and error lines
        When: it runs; it runs again saying nothing; it runs once more and the tab opens another page
        Then: ui_lines[Reminders.send] is the three lines (error shown as danger), no toast, and the stored state
              has no lines; after the quiet run there are none; after the new visit there are none
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/reminders")
                await (await h.send(State, "ui_open", page="/reminders"))
                await (await h.send(Reminders, "send"))
                state = await h._state(State)
                first = (dict(state.ui_lines), state.__getstate__().get("ui_lines"), list(h.results))
                await h.set_fields(Reminders, quiet=True)
                await (await h.send(Reminders, "send"))
                quiet = dict((await h._state(State)).ui_lines)
                await h.set_fields(Reminders, quiet=False)
                await (await h.send(Reminders, "send"))
                assert dict((await h._state(State)).ui_lines), "said again before the visit"
                await (await h.send(State, "ui_open", page="/elsewhere-1fv"))
                visit = dict((await h._state(State)).ui_lines)
                return first, quiet, visit

        (lines, stored, shown), quiet, visit = asyncio.run(scenario())
        self.assertEqual(lines, {KEY: [{"tone": "success", "text": "3 reminders sent."},
                                       {"tone": "warning", "text": "2 had no address."},
                                       {"tone": "danger", "text": "1 bounced."}]})
        self.assertEqual(stored, {}, "never stored with the state")
        self.assertEqual([one for one in shown if hasattr(one, "tone")], [], "no toast for mixed lines")
        self.assertEqual(quiet, {}, "a new run of the handler drops its lines")
        self.assertEqual(visit, {}, "a new visit drops them")

    def test_03_1231_a_job_yields_lines_and_a_load_toasts_them(self):
        """
        Scenario 1.1231: a job may yield ui.lines as a step; outside an action or a job they are toasts
        Given: a job that yields a warning line then progress; a load that returns a warning line
        When: each runs
        Then: the job's line waits in the page under its key; the load's line is a warning toast
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/reminders")
                await (await h.send(State, "ui_open", page="/reminders"))
                await (await h.send(Reminders, "resend")).wait_all()
                return dict((await h._state(State)).ui_lines)

        self.assertEqual(asyncio.run(scenario()),
                         {"Reminders.resend": [{"tone": "warning", "text": "Half way: 1 failed."}]})
        load = testing.run(Reminders, "open")
        self.assertEqual([(t.message, t.tone) for t in load.toasts], [("Loaded with gaps.", "warning")])

    def test_04_1232_sections_and_pages_place_the_lines_of_their_buttons(self):
        """
        Scenario 1.1232: the lines show at a section's top for its buttons, under a page's header for its actions
        Given: a section with Send reminders; one that also places ui.lines_of itself; a record page whose actions
               run send and resend
        When: they are built
        Then: the section shows ui_lines[Reminders.send] once (not twice when placed by hand), an inert place for
              every other action button; the record's header
              shows both handlers' lines; a section without buttons shows none; ui.lines_of refuses a rows handler;
              ui.line and ui.lines refuse what they cannot show
        """
        ctx = Build(page="reminders")
        section = str(ui.section("Reminders", ui.button("Send reminders", Reminders.send)).build(ctx))
        needle = 'ui_lines_rx_state_?.["Reminders.send"]'
        once = str(ui.lines_of(Reminders.send).build(ctx)).count(needle)
        self.assertGreater(once, 0)
        self.assertEqual(section.count(needle), once, "the section shows the lines of its button, once")
        self.assertLess(section.index(needle), section.index('"Send reminders"'), "at its top")
        by_hand = str(ui.section("Reminders", ui.lines_of(Reminders.send),
                                 ui.button("Send reminders", Reminders.send)).build(ctx))
        self.assertEqual(by_hand.count(needle), once, "placed by hand: not twice")
        quiet = str(ui.section("Reminders", ui.text("Nothing to press.")).build(ctx))
        self.assertNotIn("ui_lines_rx_state_", quiet)
        silent = str(ui.section("Reminders", ui.button("Count", Reminders.count)).build(ctx))
        self.assertIn('ui_lines_rx_state_?.["Reminders.count"]', silent, "every action or job button has its place, inert")
        page = str(ui.dashboard(lambda: ui.record(
            title="Reminders", sections=[ui.section("Details", ui.text("x"))],
            actions=[ui.button("Send", Reminders.send), ui.button("Resend", Reminders.resend)]))())
        for key in ("Reminders.send", "Reminders.resend"):
            with self.subTest(key=key):
                self.assertIn(f'ui_lines_rx_state_?.["{key}"]', page)
        for call, words in ((lambda: ui.lines_of(Reminders.rows), "ui.lines_of() takes a @ui.action or @ui.job"),
                            (lambda: ui.line("x", tone="loud"), "tone must be one of"),
                            (lambda: ui.lines(), "ui.lines() takes ui.line"),
                            (lambda: ui.lines("x"), "ui.lines() takes ui.line")):
            with self.subTest(words=words):
                with self.assertRaises((TypeError, ValueError)) as caught:
                    call()
                self.assertIn(words, str(caught.exception))
