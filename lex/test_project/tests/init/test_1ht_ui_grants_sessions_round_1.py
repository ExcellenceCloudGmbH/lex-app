"""lex.ui final review, fix batch B6, fix round 1: a database fault honours only a recent sign-in, one person's
bindings never push out another's or one in use, raw Reflex uploads never fill lex.ui's upload guard, and RFDS's
requires() is refused wherever it hides in an auth expression.

Intent: while the database cannot be asked, a person whose sign-in was checked at most five minutes ago stays signed
in, and nobody else: a binding last checked days ago gets the error toast for that event, and a binding whose
sign-in ended is never kept signed in because the database could be read but not written. A person who makes
bindings without end pushes out only their own oldest; a binding an event (or its job) is running for is never
pushed out, so the handler still knows who it runs for. A project's own Reflex upload handler is not part of lex.ui's
upload guard: thirty raw uploads in a minute neither fail nor keep a lex.ui file field from taking the next file.
RFDS's requires() -- which can only deny under lex-app -- is refused when written, alone, in rfds.auth.all_of or in a
check of the project's own that wraps it. A regression keeps a long-ended sign-in alive during an outage, lets one
user's flood blank another user's identity mid-handler, answers 429 to ordinary raw uploads, or silently denies
every user.
Cluster 1ht -- scenarios 1.1507-1.1510. Type: I (Reflex's event processor with LexSessionMiddleware, the ASGI layer)
and U (lex_event).
Covers: lex/lex_app/reflex/session.py (FAULT_GRACE_SECONDS, _load_standing's revoke, STANDINGS_PER_PERSON, pin,
_sweep, the upload note only for State.ui_upload), lex/lex_app/reflex/auth.py (lex_event, _rfds_requires_in).
Run: python -m lex pytest lex/test_project/tests/init/test_1ht_ui_grants_sessions_round_1.py -v
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
import os
import pathlib
import tempfile
import time
import uuid
from types import SimpleNamespace
from unittest import mock

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import access, session
from lex.lex_app.reflex.auth import lex_event
from lex.lex_app.reflex.ui import private, testing, workspace
from lex.lex_app.reflex.ui.pages import declare
from lex.lex_app.reflex.ui.state import State
from lex.test_project.tests.init.test_1hs_ui_grants_sessions_targets import (
    ADA_D,
    ADA_HANDLE,
    BOB_D,
    _app_chain,
    _Chain,
    _dev_env,
    _send,
    _stand,
    _standing,
    _tab,
    _text,
)

pytestmark = pytest.mark.init

GATE: dict = {}


class HtDesk(rx.State):
    """A raw state: a handler that marks, and a background one that asks who it runs for after a while."""

    marked: bool = False
    seen: str = ""

    @rx.event
    def mark(self):
        self.marked = True

    @rx.event(background=True)
    async def watch(self):
        await GATE["go"].wait()
        async with self:
            self.seen = str(session.profile(self).get("sub") or "")


class HtRaw(rx.State):
    """A project's own Reflex upload handler (chunked, as lex.ui's)."""

    received: int = 0

    @rx.event(background=True)
    async def take(self, chunks: rx.UploadChunkIterator):
        async for _ in chunks:
            pass
        async with self:
            self.received += 1


class HtForm(ui.State):
    @ui.action
    def keep(self, values):
        pass


def _form_page():
    return ui.form(title="Receipt", submit=HtForm.keep, fields=[ui.field("receipt", kind="file", accept=[".pdf"])])


FORM = "/ht/form"


async def _post(h, handler: str, args: dict, *, cookie: str = "", name: str = "a.pdf") -> int:
    """One POST to Reflex's upload route for ``h``'s tab through lex-app's ASGI layer; its status, once handled."""
    from starlette.requests import Request

    from reflex._upload import upload as route

    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"__reflex_event_args\"\r\n\r\n"
            f"{json.dumps(args)}\r\n").encode()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"files\"; filename=\"{name}\"\r\n"
             f"Content-Type: application/octet-stream\r\n\r\n").encode() + b"%PDF-1.7 x\r\n"
    body += f"--{boundary}--\r\n".encode()
    started: list = []

    async def enqueue(token, event):
        future = await h._processor.enqueue(token, event)
        started.append(future)
        return future

    async def inner(scope, receive, send):
        response = await route(SimpleNamespace(event_processor=SimpleNamespace(enqueue=enqueue)))(
            Request(scope, receive))
        await response(scope, receive, send)

    headers = [(b"host", b"localhost:8503"), (b"content-type", f"multipart/form-data; boundary={boundary}".encode()),
               (b"reflex-client-token", h.token.encode()), (b"reflex-event-handler", handler.encode())]
    if cookie:
        headers.append((b"cookie", f"lex_rdash={cookie}".encode()))
    parts, sent = [body], []

    async def receive():
        if parts:
            return {"type": "http.request", "body": parts.pop(0), "more_body": False}
        await asyncio.Event().wait()

    async def send(message):
        sent.append(message)

    await session.transformer(inner)({"type": "http", "method": "POST", "path": "/_upload", "scheme": "http",
                                      "query_string": b"", "headers": headers}, receive, send)
    for future in started:
        await testing._Watched(future, h._processor, handler)
    return int(next((m for m in sent if m["type"] == "http.response.start"), {"status": 0})["status"])


class TestCluster01ht_GrantsSessionsRound1(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        _app_chain()                            # the app is compiled (and every state it defines) first
        _form_page.__name__ = "ht_form"
        declare.page(FORM)(_form_page)
        others = {route: one for route, one in declare._DECLARED.items() if route != FORM and not one.done}
        for route in others:
            declare._DECLARED.pop(route)
        try:
            declare.finalize()
        finally:
            declare._DECLARED.update(others)

    def setUp(self):
        from rfds.auth import identity as rfds_identity
        from rfds.auth import set_identity_resolver

        saved = (list(rfds_identity._RESOLVER), list(rfds_identity._PERMISSIONS))
        set_identity_resolver(session.identity)
        access.install_permission_resolver()

        def restore():
            rfds_identity._RESOLVER[:], rfds_identity._PERMISSIONS[:] = saved

        self.addCleanup(restore)
        session.forget()
        private.clear()
        workspace.clear()
        self.addCleanup(session.forget)

    # -- 1.1507 --------------------------------------------------------------------------------------------------
    def test_15_07_a_database_fault_honours_only_a_recent_sign_in_and_never_an_ended_one(self):
        """
        Scenario 1.1507: the database-fault fallback is bounded in time, and a read-only database cannot feed it.
        Given: Ada's sign-in last checked 3 days ago, then one last checked 90 seconds ago; the database failing
        When:  she presses a handler each time; then her binding's sign-in has ended, the database can be read but
               not written (the revoke fails), and she presses again with a standing 90 seconds old
        Then:  3 days old: nothing runs, "could not be checked", no sign-in; 90 seconds: the handler runs as Ada;
               ended: nothing runs and the browser goes through the sign-in (her sign-in has ended).
        """
        from django.db.utils import OperationalError

        def broken(digest):
            raise OperationalError("could not connect to server")

        binding = mock.MagicMock()
        binding.objects.select_related.return_value.filter.return_value.first.return_value = SimpleNamespace(pk=1)

        async def press(age, *, fault):
            async with _tab(_Chain(session.LexSessionMiddleware()), token=f"ht-{age}-{fault}") as (h, events):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/desk", ADA_D))
                session._STANDINGS[ADA_D] = dataclasses.replace(session._STANDINGS[ADA_D],
                                                                checked_at=time.monotonic() - age)
                events.clear()
                with fault():
                    await (await _send(h, HtDesk, "mark", "/desk", ADA_D))
                return (await h._state(HtDesk)).marked, _text(events)

        def down():
            return mock.patch.object(session, "_load_standing", broken)

        def read_only():
            stack = contextlib.ExitStack()
            stack.enter_context(mock.patch("lex.authentication.models.DashboardBinding", binding))
            stack.enter_context(mock.patch("lex.authentication.dashboards.broker.standing_problem",
                                           return_value="user_inactive"))
            stack.enter_context(mock.patch("lex.authentication.dashboards.handoff.revoke",
                                           side_effect=OperationalError("cannot execute UPDATE in a read-only "
                                                                        "transaction")))
            return stack

        old, old_told = asyncio.run(press(3 * 24 * 3600, fault=down))
        recent, recent_told = asyncio.run(press(90, fault=down))
        ended, ended_told = asyncio.run(press(90, fault=read_only))
        self.assertFalse(old, "a sign-in last checked days ago is not honoured during the fault")
        self.assertIn("could not be checked", old_told)
        self.assertNotIn("/auth/start", old_told)
        self.assertTrue(recent, "a sign-in checked 90 seconds ago stands while the database cannot be asked")
        self.assertNotIn("/auth/start", recent_told)
        self.assertFalse(ended, "an ended sign-in is never kept because its revoke could not be written")
        self.assertIn("/auth/start", ended_told)
        self.assertIsNone(session.cached(ADA_D).identity, "the standing says ended")

    # -- 1.1508 --------------------------------------------------------------------------------------------------
    def test_15_08_one_persons_flood_pushes_out_only_their_own_and_never_a_binding_in_use(self):
        """
        Scenario 1.1508: bindings are bounded per person, and a binding an event runs for is pinned.
        Given: Bob's binding checked; then Mallory's 200 bindings checked; then, with room for 20 bindings in all,
               Bob's background handler running while 200 other people's bindings are checked
        When:  the handler asks who it runs for after the flood
        Then:  Mallory keeps at most STANDINGS_PER_PERSON bindings, her newest; Bob's stays; the running handler
               still reads Bob.
        """
        from lex.lex_app.reflex import django_orm

        async def direct(fn, *args, **kwargs):
            return fn(*args, **kwargs)

        people = {}

        def load(digest):
            sub, n = people[digest]
            return _standing(sub, n)

        async def flood(subs, start):
            for n, sub in enumerate(subs, start=start):
                digest = f"{n:064x}"
                people[digest] = (sub, n)
                await session.standing(digest)

        with mock.patch.object(django_orm, "run_orm", direct), mock.patch.object(session, "_load_standing", load):
            _stand(BOB_D, "bob", 2)
            asyncio.run(flood(["mallory"] * 200, 1000))
            mallory = [d for d, one in session._STANDINGS.items() if one.identity.sub == "mallory"]
            self.assertLessEqual(len(mallory), getattr(session, "STANDINGS_PER_PERSON", 50))
            self.assertIn(f"{1199:064x}", mallory, "her newest stays")
            self.assertIsNotNone(session.cached(BOB_D), "another person's binding is not pushed out by her flood")

            async def scenario():
                GATE["go"] = asyncio.Event()
                async with _tab(_Chain(session.LexSessionMiddleware()), token="ht-pinned") as (h, events):
                    await (await _send(h, rx.State, "hydrate", "/desk", BOB_D))
                    running = await _send(h, HtDesk, "watch", "/desk", BOB_D)
                    await asyncio.sleep(0.1)
                    await flood([f"user-{n}" for n in range(200)], 5000)
                    kept = len(session._STANDINGS)
                    GATE["go"].set()
                    await running.wait_all()
                    return (await h._state(HtDesk)).seen, kept

            with mock.patch.object(session, "STANDINGS_LIMIT", 20):
                seen, kept = asyncio.run(scenario())
        self.assertEqual(seen, "bob", "the handler still knows who it runs for after 200 other bindings")
        self.assertLessEqual(kept, 21, "the cap holds for everyone else")

    # -- 1.1509 --------------------------------------------------------------------------------------------------
    def test_15_09_raw_reflex_uploads_never_fill_the_upload_guard(self):
        """
        Scenario 1.1509: only lex.ui's own upload handler is noted by the upload guard.
        Given: Ada on a tab with a lex.ui file field (one port, as deployed); the project's own Reflex upload handler
        When:  she sends 30 raw uploads within a minute, then drops a file on the lex.ui field
        Then:  every raw upload is taken (no 429) and the lex.ui field stages the file.
        """
        from reflex.utils.format import format_event_handler

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        ui_field = f"{HtForm.keep.fn.__ui_fn__.__module__}.{HtForm.keep.fn.__ui_fn__.__qualname__}|receipt"

        async def scenario():
            async with _tab(_Chain(session.LexSessionMiddleware()), token="ht-raw") as (h, events):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", FORM, ADA_D))
                await (await _send(h, State, "ui_open", FORM, ADA_D, page=FORM))
                raw = [await _post(h, format_event_handler(HtRaw.take), {}, cookie=ADA_HANDLE) for _ in range(30)]
                visit = int((await h._state(State)).ui_visit)
                status = await _post(h, format_event_handler(State.ui_upload), {"field": ui_field, "visit": visit},
                                     cookie=ADA_HANDLE, name="receipt.pdf")
                return raw, (await h._state(HtRaw)).received, status, dict((await h._state(State)).ui_uploads)

        env = {**_dev_env(), "LEX_UI_WORKSPACE_DIR": str(pathlib.Path(directory.name) / "ws")}
        with mock.patch.dict(os.environ, env, clear=True):
            raw, received, status, shown = asyncio.run(scenario())
        self.assertNotIn(429, raw, "raw uploads are not counted by lex.ui's guard")
        self.assertEqual(received, 30)
        self.assertNotEqual(status, 429)
        self.assertEqual([one["name"] for one in shown.get(ui_field, [])], ["receipt.pdf"])

    # -- 1.1510 --------------------------------------------------------------------------------------------------
    def test_15_10_rfds_requires_is_refused_wherever_it_appears_in_the_auth_expression(self):
        """
        Scenario 1.1510: lex_event walks the auth expression for RFDS's requires().
        Given: rfds.auth.all_of(requires(...)), all_of nested in all_of, a project's own check closing over one
        When:  each is given to lex_event(auth=), alone or in a list
        Then:  each is refused at write time naming access.requires; all_of(access.requires(...), browser_only) and
               has_permission are accepted.
        """
        from rfds.auth import all_of, browser_only
        from rfds.auth import requires as rfds_requires

        from lex.lex_app.reflex.auth import has_permission

        hidden = rfds_requires(access.permission("lex_app.Fund", "edit"))

        def ours(ctx):
            return ctx is not None and hidden(ctx)

        for written in (all_of(hidden), all_of(browser_only, all_of(hidden)), ours, [browser_only, all_of(hidden)]):
            with self.subTest(auth=written):
                with self.assertRaises(TypeError) as refused:
                    lex_event(lambda self: None, auth=written)
                self.assertIn("access.requires", str(refused.exception))
        for fine in (all_of(access.requires(access.permission("lex_app.Fund", "edit")), browser_only),
                     has_permission("lex_app.Fund", "edit"), [browser_only]):
            with self.subTest(auth=fine):
                lex_event(lambda self: None, auth=fine)

