"""lex.ui final review, fix batch B1, fix round 1: identity on the tab, every path covered.

Intent: once another person signed in on a tab, a run of the last person reaches that tab by no path at all -- not by
its writes, progress, lines, results, toasts, refusal, ending card or `on_end` -- also when it runs in another backend
process, which the hand-over in this one cannot reach; an anonymous session runs no event, Reflex's own included, so
not even an uncached computed var reaches the browser; the sign-out the `GET /auth/logout` page offers works although
the page sends no referrer (a per-session token), and goes on to lex-app's and the identity provider's sign-out; the
record of whom a tab's states were filled for lives as long as those states; the tab's links to shared states end with
the person; a binding without a subject is nobody; and the instance's hosts come from one registry fed by both
`LEX_INSTANCE_HOSTS` and the older `LEX_<ROLE>_HOSTS` lists. A regression lets a failing job of another worker toast
the next person, lets an anonymous framework event carry a computed value, refuses the sign-out page's own button or
blocks its way to Keycloak, resets the same person's tree after a quiet hour, keeps the last person's shared-state
link, or makes the dashboards disagree with lex-app about the instance's hosts.
Cluster 1hi -- scenarios 1.1422-1.1431. Type: I.
Covers: lex/lex_app/reflex/ui/handlers.py (_keeps_tab, _reaches_tab), ui/pages/jobparts.py (ReviewView.open),
lex/lex_app/reflex/session.py (LexSessionMiddleware, sign_out_token, sign_out_hops, /auth/logout), lex/lex_app/reflex/
auth.py (LexUser.sign_out), lex/lex_app/reflex/ui/tabs.py (hand_over, holds_data, _unlink_shared), lex/core/
instance_hosts.py (LIST_VARS), lex/hosts.py (public_hosts), lex/authentication/dashboards/sites.py,
lex/lex_app/reflex/config.py, lex/lex_app/reflex/design.py.
Run: python -m lex pytest lex/test_project/tests/init/test_1hi_ui_identity_fix_round.py -v
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
from unittest import mock
from urllib.parse import urlsplit

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, workspace
from lex.test_project.tests.init.test_1hh_ui_identity_on_the_tab import (
    ADA_D, BOB_D, _call, _dev_env, _ended, _scope, _send, _stand, _tab, _text, _until)

pytestmark = pytest.mark.init

GATE = threading.Event()
TOOL = ui.workspace("hi_tool")
ENDINGS: list = []
BALANCE = ["91,000"]


class HiLive(rx.State):
    """A raw state whose uncached computed var shows Ada's rows, read anew for every delta."""

    _rows: list[str] = []

    @rx.event
    def fill(self):
        self._rows = ["Ada"]

    @rx.var(cache=False)
    def hi_shown(self) -> str:
        return ",".join(f"{one} {BALANCE[0]}" for one in self._rows)


class HiFail(ui.State):
    """Ada's job that fails after Bob signed in on the tab; its ending goes to on_end."""

    hi_seen: str = ""

    @ui.job(workspace=TOOL, on_end="after")
    def build(self):
        yield ui.progress(0.1, "reading")
        GATE.wait(10)
        raise ui.Refuse("Ada's payroll 91,000 could not be booked")

    @ui.action
    def after(self, ending: dict):
        ENDINGS.append((self.user.id, json.dumps(ending, default=str)))
        self.hi_seen = ending.get("message", "")


class HiOk(ui.State):
    """Ada's job that reports, says lines and results, and ends normally after Bob signed in."""

    hi_plain: str = ""

    @ui.job
    def build(self):
        yield ui.progress(0.1, "reading")
        GATE.wait(10)
        yield ui.progress(0.9, "Ada's rows nearly read")
        self.hi_plain = "Ada's total: 1,000,000"
        return [ui.toast("Ada's report is ready"), ui.lines(ui.line("Ada's line", tone="warning"))]


class HiRoom(rx.SharedState):
    """A shared state a project links one person's tabs to."""

    hi_topic: str = ""

    @rx.event
    async def join(self, room: str):
        linked = await self._link_to(room)
        linked.hi_topic = f"{room} topic"


class HiPlain(rx.State):
    """A raw state an event touches without any lex.ui field."""

    hi_note: str = ""

    @rx.event
    def write(self, value: str):
        self.hi_note = value


WHO = ["Ada's rows 91,000"]


class HiCached(rx.State):
    """A cached computed var that reads outside the state's fields (the signed-in person's rows, say)."""

    @rx.var
    def hi_mine(self) -> str:
        return WHO[0]


def _env(**values):
    names = ("LEX_INSTANCE_HOSTS", "LEX_APP_HOSTS", "LEX_STREAMLIT_HOSTS", "LEX_REFLEX_HOSTS", "DOMAIN_HOSTED",
             "REFLEX_URL", "STREAMLIT_URL", "DEPLOYMENT_ENVIRONMENT")
    env = {k: v for k, v in os.environ.items() if k not in names}
    env.update({k: v for k, v in values.items() if v is not None})
    return mock.patch.dict(os.environ, env, clear=True)


class TestCluster01hi_IdentityFixRound(SimpleTestCase):
    def setUp(self):
        from lex.lex_app.reflex import session

        session.forget()
        private.clear()
        workspace.clear()
        GATE.clear()
        ENDINGS.clear()

    def tearDown(self):
        GATE.set()

    def _ada_then_bob(self, state_cls, other_process: bool):
        """Ada starts ``state_cls.build``; Bob signs in on the tab (in another worker: this process's forget_tab never
        reaches her run); then her run ends. Returns what reached the tab."""
        from lex.lex_app.reflex.ui import tabs
        from lex.lex_app.reflex.ui.state import State as UiState

        async def scenario():
            async with _tab() as (h, events):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/run", ADA_D))
                run = await _send(h, state_cls, "build", "/run", ADA_D)

                async def going():
                    return bool(dict((await h._state(UiState)).ui_running).get(f"{state_cls.__name__}.build"))

                await _until(going, "Ada's job")
                _stand(BOB_D, "bob", 2)
                if other_process:
                    with mock.patch.object(tabs, "forget_tab", lambda token: None):
                        await (await _send(h, rx.State, "hydrate", "/run", BOB_D))
                else:
                    await (await _send(h, rx.State, "hydrate", "/run", BOB_D))
                h.results.clear()
                h.deltas.clear()
                events.clear()
                GATE.set()
                await run.wait_all()
                await asyncio.sleep(0.3)
                base = await h._state(UiState)
                return ([getattr(one, "message", None) for one in h.results], _text(h.deltas) + _text(events),
                        dict(base.ui_running), dict(base.ui_lines), await h._state(state_cls))

        return asyncio.run(scenario())

    # -- 1.1422 --------------------------------------------------------------------------------------------------
    def test_14_22_a_failing_run_of_another_worker_reaches_the_next_person_by_no_path(self):
        """
        Scenario 1.1422: a job of the last person, in another backend process, fails after the next person signed in.
        Given: Ada's job with a workspace and on_end, running in a process Bob's hand-over does not reach
        When:  Bob signs in on the tab, then the job raises a refusal
        Then:  no toast, no refusal, no ending card, no on_end and no delta of hers reach Bob's tab.
        """
        toasts, sent, running, lines, state = self._ada_then_bob(HiFail, other_process=True)
        self.assertNotIn("Ada's payroll 91,000 could not be booked", toasts)
        self.assertNotIn("Ada's", sent, "no delta, ending card or hand-on of hers")
        self.assertEqual(ENDINGS, [], "on_end never ran")
        self.assertEqual(state.hi_seen, "")
        self.assertEqual(running, {})

    # -- 1.1423 --------------------------------------------------------------------------------------------------
    def test_14_23_a_succeeding_run_of_another_worker_reaches_the_next_person_by_no_path(self):
        """
        Scenario 1.1423: a job of the last person, in another backend process, reports and ends after the next one
        signed in.
        Given: Ada's job that reports progress, writes a field and returns a toast and a line
        When:  Bob signs in on the tab (in another worker), then the job goes on and ends
        Then:  its progress, field, toast and line never reach Bob's tab, and nothing shows it running.
        """
        toasts, sent, running, lines, state = self._ada_then_bob(HiOk, other_process=True)
        self.assertEqual(state.hi_plain, "")
        self.assertNotIn("Ada's report is ready", toasts)
        self.assertNotIn("Ada's", sent)
        self.assertEqual(lines, {})
        self.assertEqual(running, {})

    # -- 1.1424 --------------------------------------------------------------------------------------------------
    def test_14_24_an_anonymous_session_runs_no_event_and_gets_no_value(self):
        """
        Scenario 1.1424: every event of an anonymous session, Reflex's own included, is sent through sign-in.
        Given: Ada's tab, whose raw state has an uncached computed var over her rows; her sign-in ended and the value
               behind it changed
        When:  the tab sends Reflex's hydrate, set_is_hydrated and client-storage events with no sign-in
        Then:  each is answered with the hand-off and no delta at all reaches the browser.
        """
        from reflex.state import UpdateVarsInternalState

        async def scenario():
            async with _tab() as (h, events):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/desk", ADA_D))
                await (await _send(h, HiLive, "fill", "/desk", ADA_D))
                _ended(ADA_D, 1)
                BALANCE[0] = "92,500"
                h.deltas.clear()
                events.clear()
                await (await _send(h, rx.State, "hydrate", "/desk", ADA_D))
                await (await _send(h, rx.State, "set_is_hydrated", "/desk", ADA_D, value=True))
                await (await _send(h, UpdateVarsInternalState, "update_vars_internal", "/desk", ADA_D,
                                   vars={}))
                return list(h.deltas), _text(events)

        try:
            deltas, navigations = asyncio.run(scenario())
        finally:
            BALANCE[0] = "91,000"
        self.assertEqual(deltas, [], "not even an uncached computed var")
        self.assertEqual(navigations.count("/auth/start"), 3, "each event goes through sign-in")

    # -- 1.1425 --------------------------------------------------------------------------------------------------
    def test_14_25_the_sign_out_pages_button_works_and_goes_on_to_the_identity_provider(self):
        """
        Scenario 1.1425: the GET /auth/logout page's button signs out although it sends Origin null, by its token.
        Given: a browser with a dashboard session, and lex-app signing in through Keycloak
        When:  the page is opened; its form is posted with Origin null and the page's token, with no token, with a
               forged one, and from another site with the right one; and LexUser.sign_out runs
        Then:  the page's token signs out and the answer goes to lex-app's sign-out; the others end nothing (403);
               every /auth answer's form-action allows lex-app, the identity provider and the dashboard's pages;
               LexUser.sign_out's form carries the session's token.
        """
        from lex.authentication.dashboards.handoff import digest as digest_of
        from lex.lex_app.reflex import django_orm, session
        from lex.lex_app.reflex.auth import LexUser

        calls: list = []

        async def run_orm(fn, *args, **kwargs):
            calls.append(fn.__name__)
            return None

        cookie = "lex_rdash=the-handle"

        async def post(token, origin="null"):
            body = (f"token={token}" if token is not None else "").encode()
            scope = _scope(session.LOGOUT_PATH, method="POST", cookie=cookie, origin=origin)
            scope["headers"].append((b"content-type", b"application/x-www-form-urlencoded"))
            return await _call(scope, body)

        async def scenario():
            page = await _call(_scope(session.LOGOUT_PATH, cookie=cookie))
            token = re.search(r'name="token" value="([0-9a-f]+)"', page[2]).group(1)
            missing = await post(None)
            forged = await post("0" * len(token))
            foreign = await post(token, origin="https://attacker.example")
            refused_calls = list(calls)
            done = await post(token)
            return page, token, missing, forged, foreign, refused_calls, done, list(calls)

        env = {**_dev_env(), "KEYCLOAK_URL": "https://sso.example.test", "KEYCLOAK_REALM": "lex"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(django_orm, "run_orm", run_orm), \
                mock.patch("django.conf.settings.OIDC_OP_ISSUER", None, create=True):
            page, token, missing, forged, foreign, refused_calls, done, done_calls = asyncio.run(scenario())
        self.assertEqual(token, session.sign_out_token(digest_of("the-handle")))
        self.assertEqual([missing[0], forged[0], foreign[0]], [403, 403, 403])
        self.assertEqual(refused_calls, [], "nothing was revoked")
        self.assertEqual(done[0], 303)
        self.assertIn("_revoke_handle", done_calls)
        self.assertTrue(done[1]["location"][0].startswith("http://localhost:8000/oidc/total_logout?"))
        for answer in (page, done):
            policy = " ".join(answer[1]["content-security-policy"])
            actions = re.search(r"form-action ([^;]+)", policy).group(1).split()
            for hop in ("'self'", "http://localhost:8000", "https://sso.example.test"):
                self.assertIn(hop, actions)

        async def sign_out():
            async with _tab() as (h, events):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/logout", ADA_D))
                events.clear()
                await (await _send(h, LexUser, "sign_out", "/logout", ADA_D))
                return _text(events)

        script = asyncio.run(sign_out())
        self.assertIn(session.sign_out_token(ADA_D), script, "the dashboard's own sign-out carries the token too")

    # -- 1.1426 --------------------------------------------------------------------------------------------------
    def test_14_26_the_record_of_whose_tab_it_is_lives_as_long_as_the_tab(self):
        """
        Scenario 1.1426: the owner record is written by every event of the owner, and a lost record is decided safely.
        Given: Ada's tab, an event of hers that touches no lex.ui field
        When:  the hand-over runs; then the record alone is lost while her data stays; then a new tab has no record
        Then:  the record is written again (a store that expires each state on its own renews it with the tree); a
               lost record over data starts the tree over; a fresh tree is taken as hers without starting over.
        """
        from lex.lex_app.reflex.ui import tabs
        from lex.lex_app.reflex.ui.state import State as UiState

        async def scenario():
            async with _tab() as (h, _):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/desk", ADA_D))
                await (await _send(h, HiPlain, "write", "/desk", ADA_D, value="Ada's draft"))
                root = (await h._state(UiState))._get_root_state()
                base = await root.get_state(UiState)
                base.dirty_vars.clear()
                changed = await tabs.hand_over(root, "ada", ())
                rewritten = "_ui_for" in base.dirty_vars
                base._ui_for = ""                                       # the record alone is gone
                await (await _send(h, HiPlain, "write", "/desk", ADA_D, value="after"))
                after_loss = (await h._state(HiPlain)).hi_note
            async with _tab(token="a-new-tab") as (h, _):
                _stand(ADA_D, "ada", 1)
                with mock.patch.object(tabs, "start_over", side_effect=AssertionError("a fresh tree starts over")):
                    await (await _send(h, rx.State, "hydrate", "/desk", ADA_D))
                fresh = (await h._state(UiState))._ui_for
            return changed, rewritten, after_loss, fresh

        changed, rewritten, after_loss, fresh = asyncio.run(scenario())
        self.assertFalse(changed)
        self.assertTrue(rewritten, "the record is written with every event of its person")
        self.assertEqual(after_loss, "after", "the tree started over, then the event ran")
        self.assertEqual(fresh, "ada")

    # -- 1.1427 --------------------------------------------------------------------------------------------------
    def test_14_27_the_last_persons_shared_state_links_end_with_the_person(self):
        """
        Scenario 1.1427: a person change ends the tab's links to shared states.
        Given: Ada's tab linked to her shared room
        When:  Bob signs in on the tab
        Then:  the tab is linked to no shared state, the room no longer sends its changes to this tab, and the room's
               own value is left as it is for its other tabs.
        """

        async def scenario():
            async with _tab() as (h, _):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/room", ADA_D))
                await (await _send(h, HiRoom, "join", "/room", ADA_D, room="ada-room"))
                root = (await h._state(rx.State))._get_root_state()
                linked = dict(root._reflex_internal_links or {})
                _stand(BOB_D, "bob", 2)
                await (await _send(h, rx.State, "hydrate", "/room", BOB_D))
                root = (await h._state(rx.State))._get_root_state()
                manager = h._processor._root_context.state_manager
                from reflex.istate.manager.token import BaseStateToken

                shared_root = await manager.get_state(BaseStateToken(ident="ada-room", cls=HiRoom))
                room = await shared_root.get_state(HiRoom)
                return linked, dict(root._reflex_internal_links or {}), set(room._linked_from), room.hi_topic

        linked, after, linked_from, topic = asyncio.run(scenario())
        self.assertTrue(linked, "Ada's tab was linked")
        self.assertEqual(after, {}, "Bob's tab is linked to nothing")
        self.assertNotIn("the-shared-tab", linked_from)
        self.assertEqual(topic, "ada-room topic", "the shared room itself is left alone")

    # -- 1.1428 --------------------------------------------------------------------------------------------------
    def test_14_28_a_binding_without_a_subject_is_nobody(self):
        """
        Scenario 1.1428: an identity with an empty subject is treated as anonymous, never as "anyone".
        Given: Ada's tab, then a binding whose identity carries no subject
        When:  that binding's session sends a page load and an event
        Then:  both go through sign-in and nothing of Ada's reaches the browser.
        """

        async def scenario():
            async with _tab() as (h, events):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/desk", ADA_D))
                await (await _send(h, HiPlain, "write", "/desk", ADA_D, value="Ada's draft"))
                _stand(BOB_D, "", 2)
                h.deltas.clear()
                events.clear()
                await (await _send(h, rx.State, "hydrate", "/desk", BOB_D))
                await (await _send(h, HiPlain, "write", "/desk", BOB_D, value="x"))
                return _text(h.deltas), _text(events)

        deltas, navigations = asyncio.run(scenario())
        self.assertNotIn("Ada's draft", deltas)
        self.assertEqual(navigations.count("/auth/start"), 2)

    # -- 1.1429 --------------------------------------------------------------------------------------------------
    def test_14_29_one_registry_reads_both_host_sources(self):
        """
        Scenario 1.1429: LEX_INSTANCE_HOSTS and the LEX_<ROLE>_HOSTS lists feed one registry every reader uses.
        Given: a deployed instance with only LEX_INSTANCE_HOSTS; only the older lists; both; neither
        When:  the sign-in's origins, the socket's, the framers and lex.hosts.public_hosts are worked out
        Then:  each source alone gives its hosts, both give the union (canonical first, no repeats), and every
               reader agrees; with neither, nothing is accepted and nothing may frame a dashboard.
        """
        from lex import hosts as lex_hosts
        from lex.authentication.dashboards import sites
        from lex.lex_app.reflex import config, design

        instance = json.dumps({"app": {"canonical": "app.example.com", "extra": ["app.example.org"]},
                               "reflex": {"canonical": "dash.example.com"}})
        lists = {"LEX_APP_HOSTS": "app.example.com,app.example.net",
                 "LEX_REFLEX_HOSTS": "dash.example.com,dash.example.net"}
        cases = {
            "instance only": ({"LEX_INSTANCE_HOSTS": instance},
                              ["https://app.example.com", "https://app.example.org"], ["https://dash.example.com"]),
            "lists only": (lists, ["https://app.example.com", "https://app.example.net"],
                           ["https://dash.example.com", "https://dash.example.net"]),
            "both": ({"LEX_INSTANCE_HOSTS": instance, **lists},
                     ["https://app.example.com", "https://app.example.org", "https://app.example.net"],
                     ["https://dash.example.com", "https://dash.example.net"]),
            "neither": ({}, [], []),
        }
        for label, (values, app, dash) in cases.items():
            with self.subTest(label), _env(DEPLOYMENT_ENVIRONMENT="prod", **values):
                self.assertEqual(list(sites.app_origins()), app)
                self.assertEqual(list(sites.reflex_origins()), dash)
                self.assertEqual(design.lex_app_origins(), app, "who may frame a dashboard")
                self.assertEqual(config.public_origins(), dash or [config.NO_DASHBOARD_ORIGIN], "the socket")
                self.assertEqual(lex_hosts.public_hosts("reflex"),
                                 [urlsplit(one).hostname for one in dash] or ["localhost"])
                self.assertEqual([sites.is_reflex_origin(one) for one in dash], [True] * len(dash), "the sign-in")

    # -- 1.1430 --------------------------------------------------------------------------------------------------
    def test_14_30_the_same_process_failure_and_review_say_nothing_to_the_next_person(self):
        """
        Scenario 1.1430: in the same process, a failing run of the last person is silent on the next person's tab.
        Given: Ada's failing job with on_end, in the process Bob's hand-over runs in
        When:  Bob signs in, then the job fails
        Then:  nothing of hers reaches Bob's tab (the supersede path and the per-write guard agree).
        """
        toasts, sent, running, lines, state = self._ada_then_bob(HiFail, other_process=False)
        self.assertNotIn("Ada's payroll 91,000 could not be booked", toasts)
        self.assertNotIn("Ada's", sent)
        self.assertEqual(ENDINGS, [])

    # -- 1.1431 --------------------------------------------------------------------------------------------------
    def test_14_31_a_cached_computed_value_starts_over_with_the_person(self):
        """
        Scenario 1.1431: a cached computed var is computed anew for the next person, and counts as data.
        Given: a cached @rx.var whose value comes from outside the state's fields, computed for Ada on her tab
        When:  Bob signs in on the tab; and, on a tab whose owner record is lost, the hand-over decides
        Then:  Bob's hydrate carries his value, never Ada's cached one; a filled cache is data, so a tree without a
               record holding one starts over.
        """
        from lex.lex_app.reflex.ui import tabs
        from lex.lex_app.reflex.ui.state import State as UiState

        async def scenario():
            async with _tab() as (h, _):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/c", ADA_D))
                ada = _text(h.deltas)
                root = (await h._state(UiState))._get_root_state()
                base = await root.get_state(UiState)
                base._ui_for = ""
                unrecorded = await tabs.holds_data(root)
                base._ui_for = "ada"
                WHO[0] = "Bob's rows 12"
                _stand(BOB_D, "bob", 2)
                h.deltas.clear()
                await (await _send(h, rx.State, "hydrate", "/c", BOB_D))
                return ada, _text(h.deltas), unrecorded

        try:
            ada, bob, unrecorded = asyncio.run(scenario())
        finally:
            WHO[0] = "Ada's rows 91,000"
        self.assertIn("Ada's rows", ada)
        self.assertNotIn("Ada's rows", bob, "the last person's cached value is not sent")
        self.assertIn("Bob's rows 12", bob)
        self.assertTrue(unrecorded, "a filled cache is the last person's data")

