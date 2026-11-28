"""ui.workspace: claims -- one operation at a time in an area, or for a person across their tabs.

Intent: a tool's write must not run twice at once over the same working data (two tabs, a double press, a read
pass beside the write). A claim excludes the same name, waits up to wait= seconds, never queues, may be taken
again by the operation holding it, and pins the area. A regression lets two writes overlap, blocks a holder on
itself, or drops the area under a running write.
Cluster 1fe -- scenarios 1.1143-1.1147. Type: U.
Covers: lex/lex_app/reflex/ui/workspace.py (Area.claim, try_take, release, busy_message).
Run: python -m lex pytest lex/test_project/tests/init/test_1fe_ui_workspace_claims.py -v
"""

from __future__ import annotations

import threading
import time
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import context, private, workspace

pytestmark = pytest.mark.init

TOOL = ui.workspace("tool-1fe")


def _as(operation):
    """Run the next calls as if inside a handler whose run is ``operation``."""
    inv = mock.Mock(operation=operation)
    return mock.patch.object(context, "active", return_value=inv)


class TestCluster01fe_Claims(SimpleTestCase):
    """Cluster 1fe: claims on an area."""

    def setUp(self):
        workspace.clear()
        private.clear()

    def test_01_1143_same_name_excludes_other_names_do_not(self):
        """
        Scenario 1.1143: a claim excludes the same name in the area, not another name
        Given: operation A holds "write" on anna's tab-1 area
        When: operation B claims "write" (wait=0), then "read"
        Then: "write" is refused with the tab sentence; "read" is granted
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        a, b = workspace.Operation(tab="t1"), workspace.Operation(tab="t1")
        with _as(a), area.claim("write"):
            with _as(b):
                with self.assertRaises(ui.Refuse) as caught, area.claim("write"):
                    pass
                self.assertEqual(caught.exception.message,
                                 "Another operation is running in this tab. Try again when it has finished.")
                with area.claim("read"):
                    pass

    def test_01_1144_wait_then_granted(self):
        """
        Scenario 1.1144: wait= waits for the claim to be released, then grants it
        Given: A holds "write" and releases it after 0.2 s on another thread
        When: B claims "write" with wait=2
        Then: B is granted after about 0.2 s, not refused
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        a, b = workspace.Operation(tab="t1"), workspace.Operation(tab="t1")
        taken = threading.Event()

        def hold():
            # not through _as(): patching context.active from two threads at once leaves the patch behind
            workspace.try_take(area, "write", a)
            taken.set()
            time.sleep(0.2)
            workspace.release(area, "write", a)

        holder = threading.Thread(target=hold)
        holder.start()
        taken.wait(2)
        started = time.monotonic()
        with _as(b), area.claim("write", wait=2):
            waited = time.monotonic() - started
        holder.join(2)
        self.assertGreater(waited, 0.1, "it waited for the holder")
        self.assertLess(waited, 1.5, "and was granted when the holder released")

    def test_01_1145_user_scope_spans_the_persons_tabs(self):
        """
        Scenario 1.1145: scope="user" excludes the same name in the person's other tabs, not another person's
        Given: A holds "write" with scope="user" in anna's tab-1 area
        When: B claims "write" scope="user" in anna's tab-2 area; C in bob's area
        Then: B is refused with the other-tabs sentence; C is granted
        """
        mine1 = workspace.reach_for(TOOL, tab="t1", owner="anna")
        mine2 = workspace.reach_for(TOOL, tab="t2", owner="anna")
        bobs = workspace.reach_for(TOOL, tab="t3", owner="bob")
        a, b, c = workspace.Operation(tab="t1"), workspace.Operation(tab="t2"), workspace.Operation(tab="t3")
        with _as(a), mine1.claim("write", scope="user"):
            with _as(b), self.assertRaises(ui.Refuse) as caught, mine2.claim("write", scope="user"):
                pass
            self.assertEqual(caught.exception.message, "Another operation is running in another of your tabs. "
                                                       "Try again when it has finished.")
            with _as(c), bobs.claim("write", scope="user"):
                pass

    def test_01_1146_reentrant_for_its_holder(self):
        """
        Scenario 1.1146: the operation holding a claim may claim it again without waiting on itself
        Given: A holds "write"
        When: A claims "write" again (a helper it calls), wait=0
        Then: granted; after the inner block A still holds it (B is refused), after the outer one it is free
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        a, b = workspace.Operation(tab="t1"), workspace.Operation(tab="t1")
        with _as(a), area.claim("write"):
            with area.claim("write"):
                pass
            with _as(b), self.assertRaises(ui.Refuse), area.claim("write"):
                pass
        with _as(b), area.claim("write"):
            pass

    def test_01_1147_a_claim_pins_its_area(self):
        """
        Scenario 1.1147: an area is not dropped while a claim holds it
        Given: A holds "write" on anna's area
        When: the area passes its idle time and the sweep runs; then A releases
        Then: the area stays during the claim and is dropped by the next sweep after it
        """
        area = workspace.reach_for(TOOL, tab="t1", owner="anna")
        area["plan"] = 1
        a = workspace.Operation(tab="t1")
        later = workspace._now() + 31 * 60
        with _as(a), area.claim("write"):
            with mock.patch.object(workspace, "_now", return_value=later):
                workspace.sweep()
            self.assertFalse(area.dropped, "pinned by the claim")
        with mock.patch.object(workspace, "_now", return_value=later):
            workspace.sweep()
        self.assertTrue(area.dropped, "dropped once released")
