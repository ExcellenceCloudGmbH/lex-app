"""ui.testing: a harness event that cannot run fails the test instead of hanging it.

Intent: lex.ui's tests drive handlers through Reflex's own event processor. When a handler passes on an event the
harness's registry does not know, Reflex's queue task dies with a KeyError and the awaiting test used to block
forever, so a broken test froze the whole run. The harness must surface the processor's failure (or time out)
so the test fails with the reason.
Cluster 1fc -- scenarios 1.1131-1.1132. Type: U.
Covers: lex/lex_app/reflex/ui/testing.py (Harness.send, _Watched).
Run: python -m lex pytest lex/test_project/tests/init/test_1fc_ui_harness_fails_fast.py -v
"""

from __future__ import annotations

import asyncio
import contextlib
import time

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing

pytestmark = pytest.mark.init


class TestCluster01fc_HarnessFailsFast(SimpleTestCase):
    """Cluster 1fc: a dead processor or a stuck event fails the test with its reason."""

    def test_01_1131_dead_processor_raises(self):
        """
        Scenario 1.1131: the processor's queue task died -- the test sees its exception
        Given: a harness whose processor queue task has died with KeyError("No registered handler found ...")
        When: the test awaits an event's future
        Then: the await raises that KeyError within the timeout, instead of blocking forever
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/")
                task = h._processor._queue_task
                self.assertIsNotNone(task, "the harness started Reflex's queue task")
                task.cancel()
                dead = asyncio.get_running_loop().create_future()
                dead.set_exception(KeyError("No registered handler found for event: x"))
                h._processor._queue_task = dead       # as Reflex's queue task is after that KeyError
                try:
                    started = time.monotonic()
                    with self.assertRaises(KeyError, msg="the processor's failure reaches the test"):
                        await (await h.send(ui.State, "ui_ask_close", open=False))
                    self.assertLess(time.monotonic() - started, 5, "it fails at once, not after the timeout")
                finally:
                    dead.exception()                  # retrieved: nothing is logged for it
                    with contextlib.suppress(asyncio.CancelledError):
                        await task                    # the cancelled original is awaited, not orphaned
                    quiet = asyncio.get_running_loop().create_future()
                    quiet.set_result(None)
                    h._processor._queue_task = quiet  # teardown finds a finished task with no failure

        asyncio.run(scenario())

    def test_01_1132_stuck_event_times_out(self):
        """
        Scenario 1.1132: an event that never finishes fails after SEND_TIMEOUT_SECONDS
        Given: SEND_TIMEOUT_SECONDS lowered to 0.2 and a future that never resolves
        When: the test awaits it (await, and wait_all)
        Then: both raise AssertionError naming the event and the timeout
        """
        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/")
                previous, testing.SEND_TIMEOUT_SECONDS = testing.SEND_TIMEOUT_SECONDS, 0.2
                try:
                    never = asyncio.get_running_loop().create_future()
                    watched = testing._Watched(never, h._processor, "State.never")
                    with self.assertRaisesRegex(AssertionError, r"State\.never did not finish within 0\.2 s"):
                        await watched

                    class Stuck:
                        async def wait_all(self):
                            await asyncio.Event().wait()

                    with self.assertRaisesRegex(AssertionError, r"State\.never did not finish within 0\.2 s"):
                        await testing._Watched(Stuck(), h._processor, "State.never").wait_all()
                finally:
                    testing.SEND_TIMEOUT_SECONDS = previous

        asyncio.run(scenario())
