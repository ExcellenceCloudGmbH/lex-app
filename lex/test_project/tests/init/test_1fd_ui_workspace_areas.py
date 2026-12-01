"""ui.workspace: an area per tab and person, reached from handlers, dropped on the private rules and never while pinned.

Intent: a tool's working data stays on the server, for its person and tab only, and leaves on the rules of
spec 4.3 (idle time, maximum age, sign-out, another person on the tab, the shared per-user budget, a finished
tool). A regression shows one person's data to another, keeps data past its time, or drops an area under a
running operation.
Cluster 1fd -- scenarios 1.1133-1.1142. Type: U.
Covers: lex/lex_app/reflex/ui/workspace.py, lex/lex_app/reflex/ui/private.py (shared budget, forget),
lex/lex_app/reflex/ui/state.py (self.workspace).
Run: python -m lex pytest lex/test_project/tests/init/test_1fd_ui_workspace_areas.py -v
"""

from __future__ import annotations

import asyncio
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, rows, testing, workspace

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1fd", idle_minutes=1, max_hours=1, max_mb=5)


class ToolState(ui.State):
    """A tool that keeps its working data in TOOL."""

    seen: str = ""

    @ui.action
    def choose(self, plan: str):
        self.workspace(TOOL)["plan"] = {"name": plan}

    @ui.action
    def show(self):
        self.seen = self.workspace(TOOL)["plan"]["name"]

    @ui.action
    def blank(self):
        self.seen = ""

    @ui.action
    def show_optional(self):
        self.seen = str(self.workspace(TOOL).get("note", "none"))

    @ui.job
    def read_in_job(self):
        self.seen = self.workspace(TOOL)["plan"]["name"]
        yield

    @ui.load
    def read_in_load(self):
        self.seen = self.workspace(TOOL).get("plan", {}).get("name", "")

    @ui.action
    def finish(self):
        self.workspace(TOOL).drop()

    @ui.rows
    def plan_rows(self):
        return [{"plan": self.workspace(TOOL)["plan"]["name"]}]


class NoteState(ui.State):
    """A ui.private note, for the budget it shares with the areas."""

    _note: str = ui.private()
    seen: str = ""

    @ui.action
    def write_note(self, kilobytes: int):
        self._note = "n" * (kilobytes * 1024)

    @ui.action
    def read_note(self):
        self.seen = str(len(self._note))


GONE_SENTENCE = "no longer available"


def _refused(harness) -> str:
    return " ".join(o.message for o in harness.outcomes if o.kind == "refused")


class TestCluster01fd_WorkspaceAreas(SimpleTestCase):
    """Cluster 1fd: a workspace's areas: declared once, reached from handlers, kept for one person and tab."""

    def setUp(self):
        workspace.clear()
        private.clear()

    def test_01_1133_duplicate_name_stops_start_up(self):
        """
        Scenario 1.1133: two modules declaring one workspace name stop start-up, naming both modules
        Given: TOOL declared as "tool-1fd" in this module
        When: another module declares ui.workspace("tool-1fd")
        Then: ValueError naming this module and the other one
        """
        with mock.patch("lex.lex_app.reflex.ui.workspace._caller_module", return_value="other.module"):
            with self.assertRaises(ValueError) as caught:
                ui.workspace("tool-1fd")
        self.assertIn(__name__, str(caught.exception), "the first declaration's module is named")
        self.assertIn("other.module", str(caught.exception), "the second declaration's module is named")

    def test_01_1134_bad_limits_refused(self):
        """
        Scenario 1.1134: idle_minutes, max_hours and max_mb are numbers above 0
        Given: nothing
        When: ui.workspace("x", max_mb=0), ui.workspace("y", idle_minutes=True)
        Then: ValueError for each, naming the option
        """
        for kwargs in ({"max_mb": 0}, {"idle_minutes": True}, {"max_hours": -1}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError, next(iter(kwargs))):
                ui.workspace("bad-1fd", **kwargs)

    def test_01_1135_reached_from_action_job_and_load(self):
        """
        Scenario 1.1135: an action writes the area; a later action, a job, a load and a @ui.rows handler of the
        same tab read it
        Given: one harness tab, user anna
        When: choose("Q4") then show, read_in_job, read_in_load; then the table's plan_rows reads
        Then: each sees "Q4"; the rows are [{"plan": "Q4"}]
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await (await h.send(ToolState, "choose", plan="Q4"))
                for handler in ("show", "read_in_job", "read_in_load"):
                    await (await h.send(ToolState, "blank")).wait_all()
                    self.assertEqual((await h.fields(ToolState))["seen"], "", "blank before each read")
                    await (await h.send(ToolState, handler)).wait_all()
                    self.assertEqual((await h.fields(ToolState))["seen"], "Q4", f"{handler} reads the area")
                got = await rows.read(ToolState.plan_rows, await h._state(ToolState))
                self.assertEqual(got, [{"plan": "Q4"}], "a @ui.rows handler reads the area (spec 4.1)")

        asyncio.run(scenario())

    def test_01_1136_outside_a_handler_says_where_it_belongs(self):
        """
        Scenario 1.1136: workspace.reach outside a lex.ui handler raises an error saying where it belongs
        When: workspace.reach(TOOL) is called with no handler running
        Then: RuntimeError mentioning "self.workspace" and "@ui.action"
        """
        with self.assertRaisesRegex(RuntimeError, r"self\.workspace\(.*\).*@ui\.action"):
            workspace.reach(TOOL)

    def test_01_1137_another_person_on_the_tab_gets_a_fresh_area(self):
        """
        Scenario 1.1137: another person signing in on the same tab gets a fresh area; the first one's is dropped
        Given: anna wrote "Q4" on tab1
        When: bob, on tab1, reads the plan; then anna's area is looked for
        Then: bob is refused with the gone sentence; anna's area is gone from the store
        """
        async def scenario():
            async with testing.Harness(user="anna", token="tab1") as h:
                await h.open_tab("/")
                await (await h.send(ToolState, "choose", plan="Q4"))
                self.assertIsNotNone(workspace.find(TOOL.name, tab="tab1", owner="anna"), "anna's area holds Q4")
                h.sign_in("bob")                            # bob signs in on the same tab
                await (await h.send(ToolState, "show"))
                self.assertIn(GONE_SENTENCE, _refused(h), "bob is refused")
                self.assertIsNone(workspace.find(TOOL.name, tab="tab1", owner="anna"), "anna's area was dropped")

        asyncio.run(scenario())

    def test_01_1138_missing_key_is_gone_and_get_is_optional(self):
        """
        Scenario 1.1138: a key never written reads as gone; get() gives the default
        When: show (reads "plan") on a fresh tab; show_optional
        Then: the gone refusal; "none"
        """
        result = testing.run(ToolState, "show", user="anna")
        self.assertIn(GONE_SENTENCE, result.refused, "a missing key is the plain refusal")
        result = testing.run(ToolState, "show_optional", user="anna")
        self.assertEqual(result.fields["seen"], "none", "get() reads an optional value")

    def test_01_1139_idle_and_max_age_drop_but_never_while_pinned(self):
        """
        Scenario 1.1139: the sweep drops an area past its idle time or age, and never a pinned one
        Given: two areas of anna; one pinned; the clock moved 2 minutes on (idle_minutes=1)
        When: workspace.sweep()
        Then: the unpinned area is gone, the pinned one stays; after unpin and another sweep it is gone too
        """
        idle = workspace.reach_for(TOOL, tab="t1", owner="anna")
        busy = workspace.reach_for(TOOL, tab="t2", owner="anna")
        idle["x"], busy["x"] = 1, 2
        busy.pin()
        with mock.patch.object(workspace, "_now", return_value=workspace._now() + 121):
            self.assertEqual(workspace.sweep(), 1, "one area left")
            self.assertTrue(idle.dropped, "the idle area is dropped")
            self.assertFalse(busy.dropped, "a pinned area stays")
            busy.unpin()
            workspace.sweep()
        self.assertTrue(busy.dropped, "dropped once nothing pins it")
        with self.assertRaises(private.Gone):
            busy["x"]

    def test_01_1140_sign_out_drops_the_persons_areas(self):
        """
        Scenario 1.1140: sign-out (private.forget) drops the person's areas; a pinned one when it is released
        Given: anna has two areas, one pinned; bob has one
        When: private.forget("anna")
        Then: anna's unpinned area is gone at once, the pinned one on unpin; bob's stays
        """
        free = workspace.reach_for(TOOL, tab="t1", owner="anna")
        held = workspace.reach_for(TOOL, tab="t2", owner="anna")
        other = workspace.reach_for(TOOL, tab="t3", owner="bob")
        free["a"] = held["a"] = other["a"] = 1
        held.pin()
        private.forget("anna")
        self.assertTrue(free.dropped, "dropped at sign-out")
        self.assertFalse(held.dropped, "a pinned area waits")
        again = workspace.reach_for(TOOL, tab="t2", owner="anna")
        self.assertIsNot(again, held, "a dropping area is not handed out again")
        self.assertNotIn("a", again, "the fresh area is empty")
        again["b"] = 2
        held.unpin()
        self.assertTrue(held.dropped, "dropped as soon as the claim ends")
        self.assertFalse(again.dropped, "the fresh area is not touched by the old one's drop")
        self.assertIs(workspace.find(TOOL.name, tab="t2", owner="anna"), again, "the fresh area keeps its key")
        self.assertFalse(other.dropped, "another person's area stays")

    def test_01_1141_drop_and_the_page_finishing(self):
        """
        Scenario 1.1141: area.drop() drops it now; opening another page in the tab does not
        Given: anna chose "Q4"
        When: ui_open of another page; then finish (area.drop())
        Then: the plan survives the page open; after finish, show is refused as gone
        """
        async def scenario():
            async with testing.Harness(user="anna") as h:
                await h.open_tab("/")
                await (await h.send(ToolState, "choose", plan="Q4"))
                await (await h.send(ui.State, "ui_open", page="/elsewhere"))
                await (await h.send(ToolState, "show"))
                self.assertEqual((await h.fields(ToolState))["seen"], "Q4", "another page keeps the area")
                await (await h.send(ToolState, "finish"))
                await (await h.send(ToolState, "show"))
                self.assertIn(GONE_SENTENCE, _refused(h), "dropped by finish")

        asyncio.run(scenario())

    def test_01_1142_area_values_share_the_persons_budget(self):
        """
        Scenario 1.1142: area values and ui.private values share LEX_UI_PRIVATE_MB_PER_USER, oldest first
        Given: LEX_UI_PRIVATE_MB_PER_USER=1; anna's older area holds ~0.6 MB, then a newer one ~0.6 MB
        When: the newer value is written
        Then: the older (least recently used, unpinned) area is dropped; a value over 1 MB alone is refused
        """
        with mock.patch.dict("os.environ", {"LEX_UI_PRIVATE_MB_PER_USER": "1"}):
            old = workspace.reach_for(TOOL, tab="t1", owner="anna")
            old["blob"] = b"x" * 600_000
            new = workspace.reach_for(TOOL, tab="t2", owner="anna")
            new["blob"] = b"y" * 600_000
            self.assertTrue(old.dropped, "the least recently used area goes first")
            with self.assertRaisesRegex(ValueError, "LEX_UI_PRIVATE_MB_PER_USER"):
                new["huge"] = b"z" * 1_200_000

    def test_01_1142_budget_is_a_bound_not_a_hint(self):
        """
        Scenario 1.1142 (continued): the budget holds for replacements, a second key and pinned areas
        Given: LEX_UI_PRIVATE_MB_PER_USER=1
        When: a 0.9 MB value is replaced by 1.2 MB; a second 0.9 MB key is written; the only other area is pinned
        Then: each is refused naming the setting, and nothing is written or evicted
        """
        with mock.patch.dict("os.environ", {"LEX_UI_PRIVATE_MB_PER_USER": "1"}):
            with self.subTest("a replacement larger than the budget"):
                area = workspace.reach_for(TOOL, tab="t1", owner="anna")
                area["a"] = b"x" * 900_000
                with self.assertRaisesRegex(ValueError, "LEX_UI_PRIVATE_MB_PER_USER"):
                    area["a"] = b"y" * 1_200_000
                self.assertEqual(area["a"], b"x" * 900_000, "the old value stays")
            with self.subTest("a second key that cannot fit beside the first"):
                with self.assertRaisesRegex(ValueError, "LEX_UI_PRIVATE_MB_PER_USER"):
                    area["b"] = b"z" * 900_000
                self.assertNotIn("b", area, "nothing was written")
                self.assertFalse(area.dropped)
            with self.subTest("the only other area is pinned"):
                held = workspace.reach_for(TOOL, tab="t2", owner="anna")
                held["a"] = b"h" * 600_000
                held.pin()
                other = workspace.reach_for(TOOL, tab="t3", owner="anna")
                with self.assertRaisesRegex(ValueError, "LEX_UI_PRIVATE_MB_PER_USER"):
                    other["a"] = b"o" * 600_000
                self.assertNotIn("a", other, "nothing was written")
                self.assertFalse(held.dropped, "a pinned area is never evicted")
                held.unpin()

    def test_01_1142_budget_is_shared_with_ui_private(self):
        """
        Scenario 1.1142 (continued): ui.private values and areas evict each other, never a pinned area
        Given: LEX_UI_PRIVATE_MB_PER_USER=1; anna's ui.private note of 600 KB, written by a handler
        When: an area write takes the budget over; then, reversed, a private write takes it over with a pinned
              area and an older unpinned one present
        Then: the older private note reads as gone; the older unpinned area is dropped, the pinned one stays
        """
        async def scenario():
            async with testing.Harness(user="anna", token="tab1") as h:
                await h.open_tab("/")
                await (await h.send(NoteState, "write_note", kilobytes=600))
                area = workspace.reach_for(TOOL, tab="tab1", owner="anna")
                area["blob"] = b"x" * 600_000
                await (await h.send(NoteState, "read_note"))
                self.assertIn(GONE_SENTENCE, _refused(h), "the older private note was evicted")
                workspace.clear()
                private.clear()
                h.outcomes.clear()
                pinned = workspace.reach_for(TOOL, tab="t1", owner="anna")
                pinned["a"] = b"p" * 400_000
                pinned.pin()
                older = workspace.reach_for(TOOL, tab="t2", owner="anna")
                older["a"] = b"o" * 400_000
                await (await h.send(NoteState, "write_note", kilobytes=400))
                self.assertTrue(older.dropped, "the older unpinned area went for the private write")
                self.assertFalse(pinned.dropped, "the pinned area did not")
                await (await h.send(NoteState, "read_note"))
                self.assertEqual(_refused(h), "", "the new private note is kept")
                pinned.unpin()

        with mock.patch.dict("os.environ", {"LEX_UI_PRIVATE_MB_PER_USER": "1"}):
            asyncio.run(scenario())
