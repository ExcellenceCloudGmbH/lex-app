"""Handing on raw Reflex events: from lex.ui handlers, ui.script, on_end= a raw handler, on_leave= with `to`.

Intent: lex.ui handlers sit next to raw Reflex on a page in transition, and the two must hand work to each other
without shims: a lex.ui action or job may hand on Reflex's own events (a script, a redirect, a clipboard copy) next to
its lex.ui results, in order; `ui.script` is the documented way to run a script and get its value back; a job's
`on_end=` may be a raw handler (a `@ui.custom` one, or a raw state's `@rx.event`); and a page's `on_leave=` may learn
where the tab went, so a tool keeps what a sibling tool goes on using. A regression refuses a raw event or reorders
it, loses a script's callback, refuses a raw follow-up, or runs on_leave without the address.
Cluster 1hc -- scenarios 1.1368-1.1371. Type: U.
Covers: lex/lex_app/reflex/ui/results.py (split, to_events, script, _is_reflex_event), lex/lex_app/reflex/ui/handlers.py
(_on_end_handler, _follows_up, check_on_end), lex/lex_app/reflex/ui/leave.py (on_open, takes_to),
lex/lex_app/reflex/ui/pages/declare.py (_check_on_leave), lex/lex_app/reflex/ui/state.py (ui_open).
Run: python -m lex pytest lex/test_project/tests/init/test_1hc_ui_raw_events.py -v
"""

from __future__ import annotations

import asyncio

import pytest
import reflex as rx
from django.test import SimpleTestCase
from reflex.event import EventSpec

from lex import ui
from lex.lex_app.reflex.ui import private, results, testing, workspace
from lex.lex_app.reflex.ui.pages import declare

pytestmark = pytest.mark.init

ENDED: list = []
LEFT: list = []
JOBS = ui.workspace("t1hc-jobs")


class Layout(rx.State):
    """A raw state: what a script answers, and a job's end."""

    width: int = 0

    @rx.event
    def got_width(self, value: int):
        self.width = int(value or 0)

    @rx.event
    def job_ended(self, outcome: dict):
        ENDED.append(("raw", outcome["status"]))

    @rx.event
    def nothing_taken(self):
        return None


class Hands(ui.State):
    """lex.ui handlers handing on raw events, and jobs whose end a raw handler follows."""

    @ui.rows
    def rows(self):
        return []

    @ui.action
    def copy(self):
        return [ui.toast("Copied."), rx.set_clipboard("P-1"), rx.call_script("window.focus()"), Layout.got_width(3)]

    @ui.job
    def print_it(self):
        yield rx.redirect("/t1hc/printed")
        return ui.script("window.print()")

    @ui.action
    def measure(self):
        return ui.script("window.innerWidth", callback=Layout.got_width)

    @ui.action
    def wrong(self):
        return 42

    @ui.custom
    def after(self, outcome: dict):
        ENDED.append(("custom", outcome["status"]))

    @ui.job(workspace=JOBS, on_end=Layout.job_ended)
    def build(self):
        return ui.toast("Built.")

    @ui.job(workspace=JOBS, on_end="after")
    def rebuild(self):
        return ui.toast("Rebuilt.")


class Desk(ui.State):
    """A tool page that keeps its entry when the tab goes to its sibling tool."""

    entry: str = "held"

    @ui.load
    def open(self):
        self.entry = "held"

    @ui.action
    def leave(self, to: str):
        LEFT.append(to)


def _desk():
    return ui.record(title="Desk", load=Desk.open, sections=[ui.section("Entry", ui.text(Desk.entry))])


def _sibling():
    return ui.record(title="Sibling", sections=[ui.section("Other", ui.text("Another tool."))])


def _events(found) -> list:
    """The Reflex events among a run's results (what a lex.ui handler handed on), by their function's name."""
    out = []
    for item in found:
        if isinstance(item, EventSpec):
            out.append(item.handler.fn.__name__ if not item.handler.state_full_name else item.handler.fn.__qualname__)
        else:
            out.append(type(item).__name__)
    return out


class TestCluster01hc_RawEvents(SimpleTestCase):
    """Cluster 1hc: raw events handed on."""

    def setUp(self):
        ENDED.clear()
        LEFT.clear()
        workspace.clear()
        private.clear()

    def test_01_1368_a_lex_ui_handler_hands_on_reflex_events_in_order(self):
        """
        Scenario 1.1368: raw events from an action and a job
        Given: an action returning a toast, rx.set_clipboard, rx.call_script and a raw state's handler; a job
               yielding rx.redirect and returning ui.script; an action returning a number
        When: each runs
        Then: the action's results are handed on as written, in order; the job's redirect, then its script; the
              number is refused naming ui.script and Reflex's own events
        """
        copied = testing.run(Hands, "copy")
        self.assertEqual(_events(copied.results), ["Toast", "fn", "fn", "Layout.got_width"])
        self.assertEqual(copied.error, "")
        printed = testing.run(Hands, "print_it")
        self.assertEqual(_events(printed.results), ["fn", "Script"])
        self.assertEqual(results.to_events([printed.results[1]])[0].handler.fn.__name__, "fn")
        self.assertIn("window.print()", str(results.to_events([printed.results[1]])[0]))
        with self.assertRaises(TypeError) as refused:
            results.split(42, handler="Hands.wrong")
        self.assertIn("ui.script()", str(refused.exception))
        self.assertIn("rx.call_script(...)", str(refused.exception))

    def test_02_1369_ui_script_runs_a_script_and_hands_its_value_on(self):
        """
        Scenario 1.1369: ui.script(code, callback=)
        Given: an action measuring the window with a callback to a raw state's handler
        When: it runs; ui.script is given no code, a callback that is no handler, a table's rows handler
        Then: one Reflex call_script event naming the script and the callback; each wrong one is refused
        """
        measured = testing.run(Hands, "measure")
        (script,) = measured.results
        event = results.to_events([script])[0]
        self.assertIn("window.innerWidth", str(event))
        self.assertIs(script.callback, Layout.got_width)
        for wrong in (lambda: ui.script(""), lambda: ui.script("x()", callback="Layout.got_width"),
                      lambda: ui.script("x()", callback=Hands.rows)):
            with self.subTest(wrong=wrong), self.assertRaises(TypeError):
                wrong()

    def test_03_1370_a_jobs_end_is_followed_by_a_raw_handler(self):
        """
        Scenario 1.1370: @ui.job(on_end=) a raw state's handler, or a @ui.custom one by name
        Given: a job with workspace= and on_end=Layout.job_ended (a raw @rx.event), one with on_end="after" (a
               @ui.custom of its state)
        When: each runs to its end
        Then: each follow-up runs with the outcome (done); on_end= a rows handler, a raw handler taking nothing, and
              the name of no action or custom handler are refused when declared
        """

        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/t1hc")
                await (await h.send(Hands, "build")).wait_all()
                await (await h.send(Hands, "rebuild")).wait_all()
                await asyncio.sleep(0.2)

        asyncio.run(scenario())
        self.assertEqual(sorted(ENDED), [("custom", "done"), ("raw", "done")])
        for wrong in (Hands.rows, Layout.nothing_taken):
            with self.subTest(wrong=wrong), self.assertRaises(TypeError) as refused:
                ui.job(workspace=JOBS, on_end=wrong)
            self.assertIn("@ui.custom handler or a raw state's @rx.event handler", str(refused.exception))
        with self.assertRaises(TypeError) as named:
            class Misnamed(ui.State):
                @ui.job(workspace=JOBS, on_end="missing")
                def go(self):
                    return None
        self.assertIn("names no @ui.action or @ui.custom handler", str(named.exception))

    def test_04_1371_on_leave_learns_where_the_tab_went(self):
        """
        Scenario 1.1371: @ui.page(on_leave=) taking `to`
        Given: a desk page whose on_leave action takes `to`, and a sibling page
        When: the tab opens the desk, then the sibling with a query; an on_leave taking another value is declared
        Then: on_leave ran once with the sibling's address and query; the other is refused, naming `to`
        """
        declare.page("/t1hc/desk", on_leave=Desk.leave)(_desk)
        declare.page("/t1hc/sibling")(_sibling)
        try:
            others = {route: one for route, one in declare._DECLARED.items()
                      if route not in ("/t1hc/desk", "/t1hc/sibling") and not one.done}
            for route in others:
                declare._DECLARED.pop(route)
            try:
                declare.finalize()
            finally:
                declare._DECLARED.update(others)

            async def open_(h, url):
                data = {**testing._router_data(url), "sid": "s1"}
                if not h._opened:
                    await h.open_tab(url)
                await (await h.send(rx.State, "set_is_hydrated", _router_data=data, value=True))
                await (await h.send(ui.State, "ui_open", _router_data=data, page=url.split("?")[0])).wait_all()

            async def scenario():
                async with testing.Harness(user="anna") as h:
                    await open_(h, "/t1hc/desk")
                    await open_(h, "/t1hc/sibling?folder=7")
                    await asyncio.sleep(0.05)

            asyncio.run(scenario())
            self.assertEqual(LEFT, ["/t1hc/sibling?folder=7"])

            class Wrong(ui.State):
                @ui.action
                def leave(self, where: str):
                    return None

            with self.assertRaises(TypeError) as refused:
                declare.page("/t1hc/wrong", on_leave=Wrong.leave)
            self.assertIn("gives only `to`", str(refused.exception))
        finally:
            for route in ("/t1hc/desk", "/t1hc/sibling"):
                declare._DECLARED.pop(route, None)
