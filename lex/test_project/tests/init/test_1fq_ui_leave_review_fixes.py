"""lex.ui's leave reset, as reviewed: what it must never touch, and what it must get right under load.

Intent: dropping what a left page showed must never write over what the browser keeps for the user (local storage,
session storage, cookies), never reset a raw state the project does not own or asked to keep, stay safe when a raw
page cannot be learned in production (no compile there), reset each left page exactly once and after its own
on_leave even when the user navigates twice before the first reset runs, and never let a load that was still running
write its data back after the reset. A regression overwrites a user's stored preference, wipes a library's state,
resets what the next page shows, skips a page's reset, or brings the left page's data back into the stored state.
Cluster 1fq -- scenarios 1.1208-1.1212. Type: U.
Covers: lex/lex_app/reflex/ui/leave.py (client storage kept, project-owned raw states, ui.keep, raw pages learned on
first open, ordered leaves, load runs dropped), lex/lex_app/reflex/ui/state.py (ui_left(seq)), lex/lex_app/reflex/shell.py
(lex_page registers its function).
Run: python -m lex pytest lex/test_project/tests/init/test_1fq_ui_leave_review_fixes.py -v
"""

from __future__ import annotations

import asyncio
import sys
import threading
import time
import types

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import shell
from lex.lex_app.reflex.ui import private, testing, workspace
from lex.lex_app.reflex.ui.pages import declare

pytestmark = pytest.mark.init

SEEN: list = []
GATE = threading.Event()

# A library's raw state: its module lives in site-packages, not in the project.
_LIB = types.ModuleType("thirdlib_1fq.state")
_LIB.__file__ = "/usr/lib/python3.12/site-packages/thirdlib_1fq/state.py"
_PACKAGE = types.ModuleType("thirdlib_1fq")
_PACKAGE.__path__ = []
_PACKAGE.state = _LIB
sys.modules[_PACKAGE.__name__] = _PACKAGE                 # importable as Python would find it: a state pickles
sys.modules[_LIB.__name__] = _LIB
exec("import reflex as rx\n\nclass LibCounter(rx.State):\n    count: int = 0\n", _LIB.__dict__)
LibCounter = _LIB.LibCounter


class Prefs(ui.State):
    """A page state with fields the browser stores."""

    theme: str = rx.LocalStorage("dark")
    panel: str = rx.SessionStorage("wide")
    seen: str = rx.Cookie("no")
    note: str = ""

    @ui.load
    def open(self):
        self.note = "loaded"


class AView(ui.State):
    words: str = ""

    @ui.action
    def record(self):
        SEEN.append(("A", self.words))


class BView(ui.State):
    words: str = ""

    @ui.action
    def record(self):
        SEEN.append(("B", self.words))


class CView(ui.State):
    words: str = ""


@ui.keep
class Pinned(rx.State):
    """A project's raw state kept by the decorator."""

    count: int = 0


class Remembered(ui.State):
    """A ui.State kept by a call."""

    total: int = 0


ui.keep(Remembered)


class ProjectRaw(rx.State):
    """A project's own raw state: reset like the page's."""

    count: int = 0


class Mounted(ui.State):
    """A load started on mount that is still running at the leave."""

    value: str = ""

    @ui.load
    def open(self):
        GATE.wait(5)
        self.value = "late"


class Shown(rx.State):
    """What the raw pages show."""

    note: str = ""


def _block(*states):
    return ui.custom_block(rx.box(*[rx.text(one.count) for one in states]), reason="a raw counter")


def _a():
    return ui.record(title="A", load=Prefs.open, sections=[ui.section("A", ui.text(AView.words), ui.text(Prefs.theme),
                                                     ui.text(Prefs.panel), ui.text(Prefs.seen), ui.text(Prefs.note),
                                                     ui.fact("Total", Remembered.total, kind="number"),
                                                     ui.fact("Mounted", Mounted.value),
                                                     _block(Pinned, LibCounter, ProjectRaw))])


def _b():
    return ui.record(title="B", sections=[ui.section("B", ui.text(BView.words))])


def _c():
    return ui.record(title="C", sections=[ui.section("C", ui.text(CView.words))])


ROUTES = {"/t1fq/a": dict(fn=_a, on_leave=AView.record), "/t1fq/b": dict(fn=_b, on_leave=BView.record),
          "/t1fq/c": dict(fn=_c)}


def _broken_page():
    raise RuntimeError("this raw page needs its app to be built")


def _finalize_only(routes):
    others = {route: one for route, one in declare._DECLARED.items() if route not in routes and not one.done}
    for route in others:
        declare._DECLARED.pop(route)
    try:
        declare.finalize()
    finally:
        declare._DECLARED.update(others)


async def _open(h, url, *, wait=True):
    data = {**testing._router_data(url), "sid": "s1"}
    if not h._opened:
        await h.open_tab(url)
    if wait:                                    # sent back to back, the openers carry the address themselves
        await (await h.send(rx.State, "set_is_hydrated", _router_data=data, value=True))
    opener = await h.send(ui.State, "ui_open", _router_data=data, page=url)
    if wait:
        await opener.wait_all()
    return opener


class TestCluster01fq_LeaveReviewFixes(SimpleTestCase):
    """Cluster 1fq: the leave reset's limits and order."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for route, given in ROUTES.items():
            fn = given["fn"]
            fn.__name__ = "page_" + route.rsplit("/", 1)[1]
            declare.page(route, **{k: v for k, v in given.items() if k != "fn"})(fn)
        _finalize_only(ROUTES)
        shell.lex_page("/t1fq/broken", title="Broken")(_broken_page)      # never evaluated by hand

    @classmethod
    def tearDownClass(cls):
        for route in ROUTES:
            declare._DECLARED.pop(route, None)
        super().tearDownClass()

    def setUp(self):
        SEEN.clear()
        GATE.clear()
        private.clear()
        workspace.clear()

    def test_01_1208_a_leave_never_touches_what_the_browser_stores(self):
        """
        Scenario 1.1208: local storage, session storage and cookie fields keep their values on a leave
        Given: page A shows Prefs, whose theme (local storage), panel (session storage) and seen (cookie) were changed
               and whose note was written
        When: the tab opens page C; then page A again, whose load Prefs.open resets Prefs before it runs
        Then: theme, panel and seen keep the changed values (Reflex would write defaults into the browser); note is
              back to ""; after the load too, the stored values stay and note is "loaded"
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fq/a")
                await h.set_fields(Prefs, theme="light", panel="narrow", seen="yes", note="mine")
                await _open(h, "/t1fq/c")
                left = await h.fields(Prefs)
                await _open(h, "/t1fq/a")
                return left, await h.fields(Prefs)

        prefs, loaded = asyncio.run(scenario())
        self.assertEqual((prefs["theme"], prefs["panel"], prefs["seen"]), ("light", "narrow", "yes"))
        self.assertEqual(prefs["note"], "")
        self.assertEqual((loaded["theme"], loaded["panel"], loaded["seen"], loaded["note"]),
                         ("light", "narrow", "yes", "loaded"), "a load's reset keeps what the browser stores too")

    def test_02_1209_a_raw_page_that_cannot_be_learned_resets_nothing(self):
        """
        Scenario 1.1209: a raw lex_page is learned on its first open; one whose function fails resets nothing
        Given: a raw lex_page whose function raises (it was never evaluated: no compile ran); page A's states changed
        When: the tab opens the raw page from page A
        Then: nothing of page A is reset (the safe default: what the raw page shows is unknown), A's on_leave still
              ran, and the failure is logged once as a warning with the route and the exception's type; a leave to a
              route lex.ui never learned (a page added with app.add_page) resets nothing either
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fq/a")
                await h.set_fields(AView, words="kept")
                await h.set_fields(ProjectRaw, count=3)
                await _open(h, "/t1fq/broken")
                return (await h.fields(AView))["words"], (await h._state(ProjectRaw)).count

        with self.assertLogs("lex.lex_app.reflex.ui.leave", level="WARNING") as logged:
            words, count = asyncio.run(scenario())
            asyncio.run(scenario())                         # the same page again: no second warning
        self.assertEqual((words, count), ("kept", 3), "an unknown next page: nothing is reset")
        self.assertEqual(SEEN, [("A", "kept"), ("A", "kept")])
        warned = [one for one in logged.output if "/t1fq/broken" in one]
        self.assertEqual(len(warned), 1, "once")
        self.assertTrue(warned[0].startswith("WARNING") and "RuntimeError" in warned[0], warned[0])

        async def elsewhere():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fq/a")
                await h.set_fields(AView, words="kept")
                await _open(h, "/t1fq/added-by-hand")
                return (await h.fields(AView))["words"]

        self.assertEqual(asyncio.run(elsewhere()), "kept", "a page never learned: nothing is reset")

    def test_03_1210_two_navigations_before_the_first_reset(self):
        """
        Scenario 1.1210: A -> B -> C sent before B's leave events ran: each page is reset once, after its own on_leave
        Given: page A open with AView "a-words"; BView holds "b-words"
        When: the browser opens B and then C before the events B's open returned have run
        Then: A's on_leave saw "a-words" and B's saw "b-words" (each before its own reset), each ran once; AView and
              BView are reset; CView, which C shows, is not
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fq/a")
                await h.set_fields(AView, words="a-words")
                await h.set_fields(BView, words="b-words")
                await h.set_fields(CView, words="c-words")
                to_b = await _open(h, "/t1fq/b", wait=False)
                to_c = await _open(h, "/t1fq/c", wait=False)
                await to_b.wait_all()
                await to_c.wait_all()
                return [(await h.fields(one))["words"] for one in (AView, BView, CView)]

        words = asyncio.run(scenario())
        self.assertEqual(SEEN, [("A", "a-words"), ("B", "b-words")])
        self.assertEqual(words, ["", "", "c-words"])

        async def many():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fq/a")
                await h.set_fields(AView, words="a-words")
                openers = [await _open(h, route, wait=False) for route in ["/t1fq/b", "/t1fq/c"] * 5]
                for opener in openers:
                    await opener.wait_all()
                return (await h.fields(AView))["words"], list((await h._state(ui.State))._ui_leaving)

        kept, left_over = asyncio.run(many())
        self.assertEqual(kept, "a-words", "ten leaves queued: the oldest is dropped without its reset (fail safe)")
        self.assertEqual(left_over, [], "every leave kept in the list was reset")

    def test_04_1211_ui_keep_and_states_the_project_does_not_own(self):
        """
        Scenario 1.1211: ui.keep (a decorator or a call) keeps a state; a raw state from outside the project stays
        Given: page A shows Pinned (@ui.keep, raw), Remembered (ui.keep(Remembered)), LibCounter (a raw state from a
               module in site-packages) and ProjectRaw (a raw state of the project), each changed
        When: the tab opens page C
        Then: Pinned, Remembered and LibCounter keep their values; ProjectRaw is reset; ui.keep given something that is
              no state class is refused
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fq/a")
                for state, field in ((Pinned, "count"), (LibCounter, "count"), (ProjectRaw, "count"),
                                     (Remembered, "total")):
                    await h.set_fields(state, **{field: 4})
                await _open(h, "/t1fq/c")
                return [(await h._state(one)).count for one in (Pinned, LibCounter, ProjectRaw)], \
                    (await h.fields(Remembered))["total"]

        counts, total = asyncio.run(scenario())
        self.assertEqual(counts, [4, 4, 0])
        self.assertEqual(total, 4)
        for wrong in ("Pinned", object(), 3):
            with self.subTest(wrong=wrong), self.assertRaises(TypeError) as refused:
                ui.keep(wrong)
            self.assertIn("ui.keep", str(refused.exception))

    def test_05_1212_a_load_still_running_does_not_write_after_the_reset(self):
        """
        Scenario 1.1212: a load started on mount for a state the leave resets is dropped when it ends
        Given: page A open; Mounted.open started on mount and still running
        When: the tab opens page C; then the load finishes ("late")
        Then: Mounted.value stays "" -- the late result is not written back into the stored state
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await _open(h, "/t1fq/a")
                load = await h.send(Mounted, "open")
                deadline = time.monotonic() + 5
                while not (await h.fields(Mounted))["ui_running"].get("Mounted.open"):
                    if time.monotonic() > deadline:
                        raise AssertionError("the load never started")
                    await asyncio.sleep(0.01)
                await _open(h, "/t1fq/c")
                GATE.set()
                await load.wait_all()
                return (await h.fields(Mounted))["value"]

        self.assertEqual(asyncio.run(scenario()), "")
