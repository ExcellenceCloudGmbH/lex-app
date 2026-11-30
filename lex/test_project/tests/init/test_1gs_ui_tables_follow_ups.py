"""Family C follow-ups: RFDS's builder swap may be entered again by its own thread; an exclusive action a table holds
keeps both holds apart; the person kept filters are bound to is digested with the server's secret.

Intent: a table drawn while another table's drawing holds the builder swap (a table inside a table's parts, built in
the same thread) must not wait on itself and stop the compile. An action that is both exclusive on its page and held
by its table gets its rows from the table and frees the page when it ends. A table's filters kept in the browser name
their person by a keyed digest that only the server can make: a bare hash of the user id could be worked out by
anyone who knows the id; entries kept under the old digest simply stop applying. A regression hangs a compile, loses
the page's hold, or lets kept filters be bound by a digest anyone can compute.
Cluster 1gs -- scenarios 1.1317-1.1319. Type: U.
Covers: lex/lex_app/reflex/ui/pages/table_parts.py (_SWAP), lex/lex_app/reflex/ui/handlers.py (action: the table's
rows and the exclusive hold), lex/lex_app/reflex/ui/pages/rows_table.py (RememberRows._who).
Run: python -m lex pytest lex/test_project/tests/init/test_1gs_ui_tables_follow_ups.py -v
"""

from __future__ import annotations

import asyncio
import contextvars
import hashlib
import json
import threading

import pytest
from django.test import SimpleTestCase, override_settings
from django.utils.crypto import salted_hmac

from lex import ui
from lex.lex_app.reflex.ui import table_actions, testing
from lex.lex_app.reflex.ui.pages import rows_table, table_parts
from lex.lex_app.reflex.ui.pages.parts import Build

pytestmark = pytest.mark.init

SENT: list = []


class FollowUpState(ui.State):
    """Rows a table holds an exclusive action over, with a kind to filter by."""

    @ui.rows
    def items(self):
        return [{"id": n, "name": f"Item {n}", "kind": "a" if n == 1 else "b", "ok": True} for n in (1, 2)]

    @ui.action(exclusive=True)
    def send(self, keys):
        SENT.append(list(keys))


def _built(table, route):
    table.build(Build(page="follow", route=route, caption="Items"))
    return rows_table._CACHE_BY_TABLE[table]


def _session(route, steps, user="anna"):
    async def scenario():
        async with testing.Harness(user=user) as h:
            await h.open_tab(route)
            return await steps(h)

    return asyncio.run(scenario())


class TestCluster01gs_TablesFollowUps(SimpleTestCase):
    """Cluster 1gs: family C follow-ups."""

    def setUp(self):
        SENT.clear()

    def test_01_1317_a_nested_swap_in_one_thread_does_not_wait_on_itself(self):
        """
        Scenario 1.1317: table_parts._SWAP may be entered again by the thread holding it
        Given: a table drawn with RFDS's builder swapped in (select_if=)
        When: it is built in a thread that already holds the swap (a table drawn inside another's drawing)
        Then: the build finishes within seconds, and the builder is put back
        """
        made = ui.table(FollowUpState.items, columns=["name"], select="many", select_if="ok")
        finished = threading.Event()
        failed: list = []

        def nested():
            try:
                with table_parts._SWAP:
                    made.build(Build(page="follow", route="/follow-nested", caption="Items"))
            except Exception as exc:  # noqa: BLE001 - reported by the assertion below
                failed.append(repr(exc))
            finished.set()

        made.build(Build(page="follow", route="/follow-nested", caption="Items"))     # Reflex's registry is set up
        worker = threading.Thread(target=contextvars.copy_context().run, args=(nested,), daemon=True)
        worker.start()
        worker.join(30)
        self.assertTrue(finished.is_set(), "the nested build waited on the swap its own thread holds")
        self.assertEqual(failed, [])

    def test_02_1318_an_exclusive_action_held_by_a_table(self):
        """
        Scenario 1.1318: the table's rows and the exclusive hold are separate in @ui.action
        Given: an exclusive action held by a table's toolbar (needs="many"); row 1 ticked
        When: the action is sent with the table's token
        Then: it runs once with ["1"]; afterwards the page is free (no exclusive hold) and nothing runs
        """
        table = ui.table(FollowUpState.items, columns=["name"], select="many",
                         actions=[ui.button("Send", FollowUpState.send, needs="many")])
        state = _built(table, "/follow-exclusive")

        async def steps(h):
            await (await h.send(state, "open"))
            await (await h.send(state, "toggle_row", row_id="1"))
            await (await h.send(FollowUpState, "send", keys=table_actions.TOKEN + state.get_full_name()))
            live = await h._state(ui.State)
            return dict(live.ui_exclusive), dict(live._ui_exclusive), dict(live.ui_running)

        shown, holds, running = _session("/follow-exclusive", steps)
        self.assertEqual(SENT, [["1"]])
        self.assertEqual((shown, holds), ({}, {}), "the page's hold ended with the run")
        self.assertEqual(running, {})

    def test_03_1319_kept_filters_bind_their_person_with_the_servers_secret(self):
        """
        Scenario 1.1319: RememberRows._who is salted_hmac("lex.ui.remember", user id), keyed with SECRET_KEY
        Given: a table whose filters are kept in the browser; anna chose kind "a"
        When: the entry's digest is read; it is worked out again under another secret; and an entry carrying the
              old bare SHA-256 digest comes back for anna
        Then: the digest is Django's salted_hmac("lex.ui.remember", "anna") keyed with SECRET_KEY (shortened), never the bare hash; another secret gives
              another digest; the old entry does not apply (the table opens unfiltered)
        """
        table = ui.table(FollowUpState.items, columns=["name", "kind"], filters=["kind"], remember="browser")
        state = _built(table, "/follow-kept")

        async def keeps(h):
            await (await h.send(state, "open"))
            await (await h.send(state, "set_choice", field="kind", value="a"))
            return (await h._state(state)).remembered

        kept = json.loads(_session("/follow-kept", keeps))
        keyed = salted_hmac("lex.ui.remember", "anna", algorithm="sha256").hexdigest()
        self.assertTrue(keyed.startswith(kept["who"]) and len(kept["who"]) >= 12, kept["who"])
        self.assertNotEqual(kept["who"], hashlib.sha256(b"anna").hexdigest()[:len(kept["who"])])

        with override_settings(SECRET_KEY="another-secret-for-this-test-only-0123456789"):
            other = json.loads(_session("/follow-kept", keeps))["who"]
        self.assertNotEqual(other, kept["who"])

        old = {**kept, "who": hashlib.sha256(b"anna").hexdigest()[:12]}

        async def returns(h):
            live = await h._state(state)
            live.remembered, live.chosen, live.filters = json.dumps(old, sort_keys=True), {}, {}
            await (await h.send(state, "open"))
            return dict((await h._state(state)).chosen)

        self.assertEqual(_session("/follow-kept", returns), {}, "an entry kept under the old digest does not apply")
