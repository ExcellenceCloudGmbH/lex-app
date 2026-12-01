"""lex.ui final review, fix batch B6: grants that grant, a session layer that holds under load and faults, and
addresses that stay on the dashboards or go to an http(s) site.

Intent: a handler guarded by a permission string grants to whoever Keycloak grants it -- `lex_event(auth=
access.requires(...))` reads lex-app's grants, fresh or a page left open for minutes, and RFDS's own `requires()`,
which reads roles a lex-app sign-in never carries, is refused when the handler is written instead of refusing every
user for ever. The grants behind RFDS's permission checks are refreshed before the checks run. A token without a
subject never receives another user's grants when Keycloak cannot be asked. The sign-in's memory of bindings stays
bounded however many made-up cookies arrive, and a database fault while checking a sign-in keeps the person signed in
(or refuses that one event) instead of sending everyone through the sign-in. An upload reaches a tab only from the
person signed in on it. A record the user may not read is not read for them, and "missing" tells nothing about
whether it exists. Every address lex.ui sends a browser to -- `ui.goto`, `ui.link(href=)`, `ui.download(url=)`, the
error page's "Try again", the sign-in's return address, a step's address, the log dialog's lex-app -- is a path of the
dashboards or an http(s) address, never `javascript:`, never another site in disguise (`//host`, `/\\host`, a tab).
A regression refuses every guarded handler, shows one user's grants to another, lets the process grow without bound,
signs people out on a database blip, stages another person's file, reads rows for a non-reader, or runs script.
Cluster 1hs -- scenarios 1.1497-1.1506. Type: I (the compiled app's middlewares in Reflex's event processor, the ASGI
layer, ui.testing.Harness) and U (ui.goto, ui.link, ui.download).
Covers: lex/lex_app/reflex/access.py (requires, fresh_grants, GrantsRefreshMiddleware), lex/lex_app/reflex/auth.py
(lex_event, permissions_of), lex/lex_app/reflex/app.py (middleware order), lex/lex_app/reflex/session.py (standing
cache, LexSessionMiddleware on a fault, the upload guard, _safe_next), lex/lex_app/reflex/ui/uploads.py (receive),
lex/lex_app/reflex/dashboards.py (current_record, resolve), lex/lex_app/reflex/ui/pages/links.py (safe_target),
lex/lex_app/reflex/ui/results.py (goto, download), lex/lex_app/reflex/ui/pages/vocab.py (ui.link href),
lex/lex_app/reflex/ui/handlers.py (_return_path), lex/lex_app/reflex/ui/pages/steps.py, lex/lex_app/reflex/embed.py
(open_log).
Run: python -m lex pytest lex/test_project/tests/init/test_1hs_ui_grants_sessions_targets.py -v
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import hashlib
import json
import os
import pathlib
import secrets
import tempfile
import time
import uuid
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import access, auth, session
from lex.lex_app.reflex.auth import lex_event
from lex.lex_app.reflex.ui import context, private, testing, workspace
from lex.lex_app.reflex.ui.pages import declare
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

FUND = "lex_app.Fund"


def _digest(handle: str) -> str:
    return hashlib.sha256(handle.encode()).hexdigest()


ADA_HANDLE, BOB_HANDLE = "ada-handle-1hs", "bob-handle-1hs"
ADA_D, BOB_D = _digest(ADA_HANDLE), _digest(BOB_HANDLE)
#: What Keycloak answers per access token (``None``: it could not be asked).
KEYCLOAK: dict = {}


def _token(claims: dict) -> str:
    import jwt

    return jwt.encode({**claims, "exp": int(time.time()) + 3600}, "k" * 32, algorithm="HS256")


def _needs(scope: str):
    """The permission check a guarded handler is written with: lex-app's own (before B6 there was none, and
    `lex_event`'s docstring offered RFDS's `requires()`)."""
    requires = getattr(access, "requires", None)
    if requires is None:
        from rfds.auth import requires
    return requires(access.permission(FUND, scope))


def _by_resolver(ctx) -> bool:
    """A check that asks RFDS's permission resolver, as `rfds.auth.permissions_of` / `principal()` do."""
    from rfds.auth import current_identity, permissions_of

    return access.permission(FUND, "edit") in permissions_of(current_identity(ctx.state))


class HsDesk(rx.State):
    """A raw Reflex state with guarded handlers."""

    revalued: bool = False
    looked: bool = False
    marked: bool = False

    @lex_event(auth=_needs("edit"))
    def revalue(self):
        self.revalued = True

    @lex_event(auth=_by_resolver)
    def look(self):
        self.looked = True

    @rx.event
    def mark(self):
        self.marked = True

    @rx.event
    def reset_marks(self):
        self.revalued = self.looked = self.marked = False


class HsReceipts(ui.State):
    """A form whose file field a person drops a receipt on."""

    @ui.action
    def keep(self, values):
        pass


class HsBroken(ui.State):
    """A page whose load fails: the error page offers "Try again"."""

    @ui.load
    def opened(self):
        raise RuntimeError("the source is down")


def _receipts_page():
    return ui.form(title="Receipts", submit=HsReceipts.keep, fields=[ui.field("receipt", kind="file", accept=[".pdf"])])


def _broken_page():
    return ui.record(title="Broken", load=HsBroken.opened, sections=[ui.section("Broken", ui.text("x"))])


def _steps_page():
    return ui.record(title="Steps", sections=[ui.section("Steps", ui.steps([
        ui.step("First", body=[ui.text("First.")]), ui.step("Second", body=[ui.text("Second.")])]))])


RECEIPTS, BROKEN, STEPS = "/hs/receipts", "/hs/broken", "/hs/steps"


# -- Reflex's event processor with the app's own middlewares ---------------------------------------------------------


class _Chain:
    """What ``App._preprocess`` does with the app's middlewares, in the app's order: the first answer stops the event."""

    def __init__(self, *middlewares, app=None):
        self.middlewares, self.app = middlewares, app

    async def _preprocess(self, state, event):
        for one in self.middlewares:
            out = await one.preprocess(app=self.app, state=state, event=event)
            if out is not None:
                return out
        return None

    async def _postprocess(self, state, event, update):
        return update


def _app_chain() -> _Chain:
    from lex.test_project.tests.init._reflex_compiled import compiled_app

    app = compiled_app().app
    return _Chain(*app._middlewares, app=app)


def _who(sub):
    from rfds.auth import Identity

    return Identity(sub=sub, issuer="iss", email=None, name=sub, roles=frozenset(), groups=frozenset(), auth_time=None)


def _standing(sub, binding, *, age=0.0):
    return session.Standing(time.monotonic() - age, binding, _who(sub), {"sub": sub, "name": sub})


def _stand(digest, sub, binding, *, age=0.0, token=None):
    session._STANDINGS[digest] = _standing(sub, binding, age=age)
    if token is not None:
        session._TOKENS[binding] = (token, int(time.time()) + 3600)


def _data(url, binding=None):
    headers = {"origin": "http://localhost:8502", "host": "localhost:8503"}
    if binding:
        headers["x-lex-binding"] = binding
    return {**testing._router_data(url), "headers": headers}


def _root(url="http://localhost:8502/", binding=""):
    """A root Reflex state whose router is on ``url`` with the socket's binding, the way an event sees it."""
    from reflex.istate.data import HeaderData, ReflexURL, RouterData
    from reflex.state import State as Root

    headers = {"host": "localhost:8503", "origin": "http://localhost:8502"}
    if binding:
        headers["x-lex-binding"] = binding
    root = Root()
    root.router = RouterData(url=ReflexURL(url), headers=HeaderData.from_router_data({"headers": headers}))
    return root


def _text(items) -> str:
    return json.dumps(items, default=str)


@contextlib.asynccontextmanager
async def _tab(chain, token="the-1hs-tab"):
    """A harness whose events pass ``chain``, with the user read from the session (as deployed); yields it and the
    frontend events the server sent the browser."""
    events: list = []
    async with testing.Harness(token=token) as h:
        h._processor.middleware = chain
        resolver, user_of = context.set_resolver(None), context.set_user_id_of(None)
        original = h._sink.emit_update

        async def record(update, token, **kwargs):
            events.extend(getattr(update, "events", None) or [])
            await original(update, token, **kwargs)

        h._sink.emit_update = record
        try:
            yield h, events
        finally:
            context.set_resolver(resolver)
            context.set_user_id_of(user_of)


@contextlib.asynccontextmanager
async def _recorded(**harness):
    """A harness with lex.ui's test user; yields it and the frontend events the server sent the browser."""
    events: list = []
    async with testing.Harness(**harness) as h:
        original = h._sink.emit_update

        async def record(update, token, **kwargs):
            events.extend(getattr(update, "events", None) or [])
            await original(update, token, **kwargs)

        h._sink.emit_update = record
        yield h, events


async def _send(h, state_cls, handler, url, binding, **arguments):
    return await h.send(state_cls, handler, _router_data=_data(url, binding), **arguments)


def _keycloak():
    return mock.patch.object(auth, "_fetch_uma_permissions", lambda token: KEYCLOAK.get(token))


async def _upload(h, field: str, visit: int, *, cookie: str = "", name: str = "receipt.pdf",
                  data: bytes = b"%PDF-1.7 receipt") -> int:
    """A browser's POST to Reflex's upload route for ``h``'s tab, through lex-app's ASGI layer, carrying the handle
    cookie ``cookie`` (none when empty); returns the status once the handler has finished with the files."""
    from reflex.utils.format import format_event_handler
    from starlette.requests import Request

    try:
        from reflex._upload import upload as route
    except ImportError:  # an older Reflex keeps it in the app module
        from reflex.app import upload as route

    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"__reflex_event_args\"\r\n\r\n"
            f"{json.dumps({'field': field, 'visit': visit})}\r\n").encode()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"files\"; filename=\"{name}\"\r\n"
             f"Content-Type: application/octet-stream\r\n\r\n").encode() + data + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    handler = format_event_handler(State.ui_upload)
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
    scope = {"type": "http", "method": "POST", "path": "/_upload", "scheme": "http", "query_string": b"",
             "headers": headers}
    parts = [body]
    sent: list = []

    async def receive():
        if parts:
            return {"type": "http.request", "body": parts.pop(0), "more_body": False}
        await asyncio.Event().wait()            # the browser stays until the answer is sent (the listener is cancelled)

    async def send(message):
        sent.append(message)

    await session.transformer(inner)(scope, receive, send)
    for future in started:
        await testing._Watched(future, h._processor, handler)
    start = next((m for m in sent if m["type"] == "http.response.start"), {"status": 0})
    return int(start["status"])


async def _call(scope):
    """One request through lex-app's ASGI layer; (status, headers)."""
    async def inner(scope, receive, send):
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    sent: list = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    await session.transformer(inner)(scope, receive, send)
    start = next(m for m in sent if m["type"] == "http.response.start")
    headers: dict = {}
    for key, value in start["headers"]:
        headers.setdefault(key.decode().lower(), []).append(value.decode())
    return start["status"], headers


def _dev_env():
    env = {k: v for k, v in os.environ.items() if k not in ("DEPLOYMENT_ENVIRONMENT", "LEX_INSTANCE_HOSTS")}
    env["REFLEX_USE_SINGLE_PORT"] = "true"
    return env


class TestCluster01hs_GrantsSessionsTargets(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        _app_chain()                            # the app is compiled before this batch declares its pages
        pages = {RECEIPTS: _receipts_page, BROKEN: _broken_page, STEPS: _steps_page}
        for route, fn in pages.items():
            fn.__name__ = "hs_" + route.rsplit("/", 1)[-1]
            declare.page(route)(fn)
        others = {route: one for route, one in declare._DECLARED.items() if route not in pages and not one.done}
        for route in others:
            declare._DECLARED.pop(route)
        try:
            declare.finalize()
        finally:
            declare._DECLARED.update(others)

    def setUp(self):
        from rfds.auth import identity as rfds_identity
        from rfds.auth import set_identity_resolver

        # RFDS's resolvers as create_app installs them (an earlier batch may have left its own in place).
        saved = (list(rfds_identity._RESOLVER), list(rfds_identity._PERMISSIONS))
        set_identity_resolver(session.identity)
        access.install_permission_resolver()

        def restore():
            rfds_identity._RESOLVER[:], rfds_identity._PERMISSIONS[:] = saved

        self.addCleanup(restore)
        session.forget()
        access.forget_grants()
        auth._UMA.clear()
        auth._LAST_BY_SUBJECT.clear()
        KEYCLOAK.clear()
        private.clear()
        workspace.clear()
        self.addCleanup(session.forget)
        self.addCleanup(access.forget_grants)
        self.addCleanup(auth._UMA.clear)
        self.addCleanup(auth._LAST_BY_SUBJECT.clear)

    # -- 1.1497 --------------------------------------------------------------------------------------------------
    def test_14_97_a_handler_guarded_by_a_permission_string_grants_to_whom_keycloak_grants_it(self):
        """
        Scenario 1.1497: lex_event(auth=access.requires(permission(...))) through the app's own middlewares.
        Given: the compiled app's middlewares in its order; Ada signed in; Keycloak grants her edit on lex_app.Fund
        When:  she presses a handler guarded by that permission string -- with grants loaded just now, then with
               grants last loaded six minutes ago (a page left open), then once Keycloak grants her only read
        Then:  the handler runs in the first two cases and is refused with RFDS's "not permitted" toast in the third.
        """
        ada_token = _token({"sub": "ada"})

        async def scenario():
            async with _tab(_app_chain()) as (h, events):
                _stand(ADA_D, "ada", 7, token=ada_token)
                KEYCLOAK[ada_token] = [{"rsname": FUND, "scopes": ["edit", "read"]}]
                await (await _send(h, rx.State, "hydrate", "/desk", ADA_D))
                await (await _send(h, HsDesk, "revalue", "/desk", ADA_D))
                fresh = (await h._state(HsDesk)).revalued
                await (await _send(h, HsDesk, "reset_marks", "/desk", ADA_D))
                access.remember_grants(_who("ada"), [], now=time.monotonic() - 360)    # a page left open
                auth._UMA.clear()
                await (await _send(h, HsDesk, "revalue", "/desk", ADA_D))
                aged = (await h._state(HsDesk)).revalued
                await (await _send(h, HsDesk, "reset_marks", "/desk", ADA_D))
                KEYCLOAK[ada_token] = [{"rsname": FUND, "scopes": ["read"]}]
                auth._UMA.clear()
                access.forget_grants()
                events.clear()
                await (await _send(h, HsDesk, "revalue", "/desk", ADA_D))
                return fresh, aged, (await h._state(HsDesk)).revalued, _text(events)

        with _keycloak():
            fresh, aged, without, told = asyncio.run(scenario())
        self.assertTrue(fresh, "a fresh grant of edit lets the guarded handler run")
        self.assertTrue(aged, "grants six minutes old are loaded again before the check, not taken as none")
        self.assertFalse(without, "read is not edit: the handler never runs")
        self.assertIn("rfds-auth-denied", told, "the person is told it is not permitted")

    # -- 1.1498 --------------------------------------------------------------------------------------------------
    def test_14_98_the_grants_are_refreshed_before_the_checks_and_rfds_requires_is_refused_when_written(self):
        """
        Scenario 1.1498: the app refreshes grants before RFDS's checks; lex_event refuses a check that never grants.
        Given: the compiled app; Ada signed in with grants last loaded six minutes ago; Keycloak grants her edit
        When:  she presses a handler whose check asks RFDS's permission resolver; a handler is written with RFDS's own
               requires(); access.requires is asked for any of two permissions
        Then:  the grants are refreshed before the policy runs (GrantsRefreshMiddleware before PolicyMiddleware) and the
               handler runs; lex_event refuses RFDS's requires() alone or in a list, naming access.requires; access.
               requires refuses a string that is no permission and grants any_of when one is held.
        """
        from rfds.auth import requires as rfds_requires

        ada_token = _token({"sub": "ada"})
        names = [type(one).__name__ for one in _app_chain().middlewares]

        async def scenario():
            async with _tab(_app_chain()) as (h, events):
                _stand(ADA_D, "ada", 7, token=ada_token)
                KEYCLOAK[ada_token] = [{"rsname": FUND, "scopes": ["edit"]}]
                await (await _send(h, rx.State, "hydrate", "/desk", ADA_D))
                access.remember_grants(_who("ada"), [], now=time.monotonic() - 360)
                auth._UMA.clear()
                await (await _send(h, HsDesk, "look", "/desk", ADA_D))
                return (await h._state(HsDesk)).looked

        with _keycloak():
            looked = asyncio.run(scenario())
        self.assertLess(names.index("GrantsRefreshMiddleware"), names.index("PolicyMiddleware"), names)
        self.assertLess(names.index("LexSessionMiddleware"), names.index("GrantsRefreshMiddleware"), names)
        self.assertTrue(looked, "RFDS's resolver answers from grants refreshed before the policy ran")

        for written in (rfds_requires(access.permission(FUND, "edit")), [rfds_requires(access.permission(FUND))]):
            with self.subTest(auth=written), self.assertRaises(TypeError) as refused:
                lex_event(lambda self: None, auth=written)
            self.assertIn("access.requires", str(refused.exception))
        for wrong in ("", "lex_app.Fund", 7):
            with self.subTest(permission=wrong), self.assertRaises(ValueError):
                access.requires(wrong)

        root = _root(binding=ADA_D)
        _stand(ADA_D, "ada", 7, token=ada_token)
        KEYCLOAK[ada_token] = [{"rsname": FUND, "scopes": ["read"]}]
        with _keycloak():
            either = asyncio.run(access.requires(access.permission(FUND, "edit"), access.permission(FUND, "read"),
                                                 any_of=True)(SimpleNamespace(state=root)))
            both = asyncio.run(access.requires(access.permission(FUND, "edit"), access.permission(FUND, "read"))(
                SimpleNamespace(state=root)))
            nobody = asyncio.run(access.requires(access.permission(FUND))(SimpleNamespace(state=_root())))
        self.assertEqual((either, both, nobody), (True, False, False))

    # -- 1.1499 --------------------------------------------------------------------------------------------------
    def test_14_99_a_token_without_a_subject_never_receives_another_users_grants(self):
        """
        Scenario 1.1499: Keycloak cannot be asked for a token without `sub`; that token gets no grants.
        Given: two signed-in users whose access tokens carry no `sub` (lightweight tokens); Keycloak granted the
               admin edit on lex_app.Payroll, then cannot be reached for the clerk; Ada's token carries a `sub`
        When:  the clerk's permissions are asked, and a check of edit on Payroll runs for the clerk; Ada's renewed
               token is asked while Keycloak cannot be reached
        Then:  the clerk gets none and the check denies; Ada keeps the grants she was last given.
        """
        admin_token, clerk_token = _token({"preferred_username": "admin"}), _token({"preferred_username": "clerk"})
        ada_first, ada_renewed = _token({"sub": "ada", "n": 1}), _token({"sub": "ada", "n": 2})
        payroll = [{"rsname": "lex_app.Payroll", "scopes": ["read", "edit"]}]
        KEYCLOAK.update({admin_token: payroll, clerk_token: None, ada_first: [{"rsname": FUND, "scopes": ["read"]}],
                         ada_renewed: None})
        _stand(ADA_D, "admin", 11, token=admin_token)
        _stand(BOB_D, "clerk", 12, token=clerk_token)

        with _keycloak():
            admin = asyncio.run(auth.current_permissions(_root(binding=ADA_D)))
            clerk = asyncio.run(auth.current_permissions(_root(binding=BOB_D)))
            may_edit = asyncio.run(auth.has_permission("lex_app.Payroll", "edit")(_root(binding=BOB_D)))
            first = asyncio.run(auth.permissions_of(ada_first))
            renewed = asyncio.run(auth.permissions_of(ada_renewed))
        self.assertEqual(admin, payroll)
        self.assertEqual(clerk, [], "no subject: never the last grants someone else was given")
        self.assertFalse(may_edit)
        self.assertEqual(renewed, first, "a Keycloak blip keeps what the same subject was last granted")

    # -- 1.1500 --------------------------------------------------------------------------------------------------
    def test_15_00_made_up_cookies_and_many_sign_ins_keep_the_binding_memory_bounded(self):
        """
        Scenario 1.1500: the standings the session layer keeps are bounded.
        Given: a client that sends 5,000 events, each with another made-up handle (no such binding)
        When:  each passes LexSessionMiddleware; then more signed-in bindings are checked than the cap allows
        Then:  no made-up handle is remembered (each is sent through the sign-in); the signed-in bindings kept never
               exceed the cap, the newest stay, and an access token is kept only for a binding that is kept.
        """
        from lex.lex_app.reflex import django_orm

        async def direct(fn, *args, **kwargs):
            return fn(*args, **kwargs)

        def unknown(digest):
            return session.Standing(time.monotonic(), reason="unknown_handle")

        event = SimpleNamespace(name="reflex___state____state.hydrate", state_cls=rx.State, payload={})

        async def flood(count):
            middleware, sent = session.LexSessionMiddleware(), 0
            for _ in range(count):
                out = await middleware.preprocess(app=None, state=_root(binding=secrets.token_hex(32)), event=event)
                sent += "/auth/start" in _text(getattr(out, "events", None))
            return sent

        with mock.patch.object(django_orm, "run_orm", direct), mock.patch.object(session, "_load_standing", unknown):
            sent = asyncio.run(flood(5000))
        self.assertEqual(sent, 5000, "every made-up handle is sent through the sign-in")
        self.assertEqual(len(session._STANDINGS), 0, "a handle with no binding is not remembered")

        signed_in = {_digest(f"user-{n}"): n for n in range(1, 201)}

        def known(digest):
            n = signed_in[digest]
            return _standing(f"user-{n}", n)

        async def check_all():
            for digest, n in signed_in.items():
                await session.standing(digest)
                with session._LOCK:
                    session._TOKENS[n] = (f"token-{n}", int(time.time()) + 3600)

        with mock.patch.object(session, "STANDINGS_LIMIT", 50), mock.patch.object(django_orm, "run_orm", direct), \
                mock.patch.object(session, "_load_standing", known):
            asyncio.run(check_all())
        self.assertLessEqual(len(session._STANDINGS), 50)
        self.assertIsNotNone(session.cached(_digest("user-200")), "the newest binding stays")
        kept = {one.binding_id for one in session._STANDINGS.values()}
        self.assertTrue(set(session._TOKENS) <= kept | {200}, "no token outlives its binding's standing")
        self.assertLessEqual(len(session._TOKENS), 51)

    # -- 1.1501 --------------------------------------------------------------------------------------------------
    def test_15_01_a_database_fault_while_checking_a_sign_in_keeps_the_person_or_refuses_one_event(self):
        """
        Scenario 1.1501: the standing check raises (the database cannot be asked).
        Given: Ada signed in on a tab, her standing last checked two minutes ago; then the database fails
        When:  she presses a handler; then a tab with a binding never checked in this process sends an event
        Then:  Ada's handler runs as Ada and nobody is sent through the sign-in; the unchecked tab's event runs
               nothing, is told the sign-in could not be checked, and is not sent through the sign-in either.
        """

        def broken(digest):
            raise RuntimeError("could not connect to server")

        async def scenario():
            async with _tab(_Chain(session.LexSessionMiddleware())) as (h, events):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/desk", ADA_D))
                session._STANDINGS[ADA_D] = dataclasses.replace(session._STANDINGS[ADA_D],
                                                                checked_at=time.monotonic() - 120)
                events.clear()
                with mock.patch.object(session, "_load_standing", broken):
                    await (await _send(h, HsDesk, "mark", "/desk", ADA_D))
                    kept = ((await h._state(HsDesk)).marked, _text(events))
                    await (await _send(h, HsDesk, "reset_marks", "/desk", ADA_D))
            async with _tab(_Chain(session.LexSessionMiddleware()), token="another-1hs-tab") as (h, events):
                with mock.patch.object(session, "_load_standing", broken):
                    await (await _send(h, HsDesk, "mark", "/desk", BOB_D))
                    refused = ((await h._state(HsDesk)).marked, _text(events))
            return kept, refused

        (ran, told), (ran_unchecked, told_unchecked) = asyncio.run(scenario())
        self.assertTrue(ran, "the cached sign-in stands while the database cannot be asked")
        self.assertNotIn("/auth/start", told)
        self.assertFalse(ran_unchecked)
        self.assertNotIn("/auth/start", told_unchecked, "a database blip never sends a browser through the sign-in")
        self.assertIn("could not be checked", told_unchecked)

    # -- 1.1502 --------------------------------------------------------------------------------------------------
    def test_15_02_an_upload_reaches_a_tab_only_from_the_person_signed_in_on_it(self):
        """
        Scenario 1.1502: /_upload is guarded like the event socket.
        Given: Ada signed in on a tab showing a form with a file field (served on one port, as deployed); Bob signed
               in elsewhere has her tab's token
        When:  Ada posts a file to /_upload with her own handle cookie; then Bob posts one with her tab's token and
               his own cookie; then someone posts one with her token and no cookie; then, once Bob's has been
               refused, Ada posts another within a minute
        Then:  Ada's first is staged on her field; neither Bob's nor the cookie-less one is; her second is refused
               too while a foreign upload may still be waiting (the server cannot tell which request a handler serves).
        """
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        field = f"{HsReceipts.keep.fn.__ui_fn__.__module__}.{HsReceipts.keep.fn.__ui_fn__.__qualname__}|receipt"

        async def scenario():
            async with _tab(_Chain(session.LexSessionMiddleware())) as (h, events):
                _stand(ADA_D, "ada", 1)
                _stand(BOB_D, "bob", 2)
                await (await _send(h, rx.State, "hydrate", RECEIPTS, ADA_D))
                await (await _send(h, State, "ui_open", RECEIPTS, ADA_D, page=RECEIPTS))
                visit = int((await h._state(State)).ui_visit)
                await _upload(h, field, visit, cookie=ADA_HANDLE, name="adas.pdf")
                by_ada = dict((await h._state(State)).ui_uploads)
                await _upload(h, field, visit, cookie=BOB_HANDLE, name="bobs.pdf")
                by_bob = dict((await h._state(State)).ui_uploads)
                await _upload(h, field, visit, name="nobodys.pdf")
                by_nobody = dict((await h._state(State)).ui_uploads)
                await _upload(h, field, visit, cookie=ADA_HANDLE, name="again.pdf")
                return by_ada, by_bob, by_nobody, dict((await h._state(State)).ui_uploads)

        env = {**_dev_env(), "LEX_UI_WORKSPACE_DIR": str(pathlib.Path(directory.name) / "ws")}
        with mock.patch.dict(os.environ, env, clear=True):
            by_ada, by_bob, by_nobody, again = asyncio.run(scenario())
        self.assertEqual([one["name"] for one in by_ada.get(field, [])], ["adas.pdf"],
                         "Ada's own upload is staged: the guard refuses only another person")
        self.assertNotIn("bobs.pdf", _text(by_bob), "another person's upload never lands on Ada's field")
        self.assertNotIn("nobodys.pdf", _text(by_nobody))
        self.assertNotIn("again.pdf", _text(again))

    # -- 1.1503 --------------------------------------------------------------------------------------------------
    def test_15_03_a_record_the_user_may_not_read_is_not_read_and_missing_tells_nothing(self):
        """
        Scenario 1.1503: current_record and the record dashboard ask for read on the model first.
        Given: a page on ?model=<model>&pk=1 (and pk=999999); the user holds edit, not read, on that model
        When:  a dashboard's state asks current_record, and the page's resolve runs
        Then:  current_record is None without reading the row; resolve shows "missing record" for both pks alike.
        """
        from asgiref.sync import async_to_sync

        from lex.lex_app.reflex.dashboards import LexDashboardState, current_record
        from lex.test_project.tests.init._reflex_compiled import example_model

        model = example_model()
        resource = f"{model._meta.app_label}.{model.__name__}"
        name = model._meta.model_name

        async def edit_only(_state):
            return [{"rsname": resource, "scopes": ["edit"]}]

        def page(pk):
            root = _root(f"http://localhost:8502/?model={name}&pk={pk}", binding=ADA_D)
            return root.get_substate(LexDashboardState.get_full_name().split("."))

        with mock.patch("lex.lex_app.reflex.dashboards._project_app_label", return_value="lex_app"), \
                mock.patch.object(auth, "current_permissions", edit_only), \
                mock.patch.object(model._default_manager, "filter", side_effect=AssertionError("a row was read")):
            record = async_to_sync(current_record)(page(1))
            pinned = async_to_sync(current_record)(page(1), model)
            views = []
            for pk in ("1", "999999"):
                shown = page(pk)
                async_to_sync(LexDashboardState.resolve.fn)(shown)
                views.append((shown.view, shown.model, shown.pk))
        self.assertIsNone(record)
        self.assertIsNone(pinned)
        self.assertEqual(views, [("missing_record", name, "1"), ("missing_record", name, "999999")])

    # -- 1.1504 --------------------------------------------------------------------------------------------------
    def test_15_04_goto_link_and_download_take_a_path_or_an_http_address_only(self):
        """
        Scenario 1.1504: one rule for every address a handler or a link hands the browser.
        Given: addresses from data: javascript:, data:, vbscript:, mailto:, //host, /\\host, a tab or newline in the
               address, https: without a host, a relative word, white space before javascript:
        When:  ui.goto, ui.link(href=) and ui.download(url=) are given them; then good ones
        Then:  every bad one is refused with what to write; a path, a ?query of the page, http(s) addresses pass, and
               ui.goto's outside address is a full navigation while a path stays a page change.
        """
        bad = ["javascript:alert(1)", "JavaScript:alert(1)", " javascript:alert(1)", "javascript://%0aalert(1)",
               "data:text/html,<script>x</script>", "vbscript:x", "mailto:someone@example.com", "//evil.example",
               "/\\evil.example", "/\t/evil.example", "/\n/evil.example", "https:evil.example", "https:///evil",
               "funds/1", "https://exa\tmple.com/"]
        for address in bad:
            with self.subTest(goto=address), self.assertRaises(ValueError) as refused:
                ui.goto(address)
            self.assertIn("http", str(refused.exception))
            with self.subTest(download=address), self.assertRaises(ValueError):
                ui.download(url=address)
            with self.subTest(link=address), self.assertRaises(ValueError):
                ui.link("Open", href=address)
        for address in ("/funds/1", "/funds?year=2025", "?step=review", "https://example.com/a?b=c",
                        "HTTPS://Example.com", "http://localhost:3000/x"):
            with self.subTest(good=address):
                self.assertEqual(ui.goto(address).path, address)
                self.assertEqual(ui.download(url=address).url, address)
        for address in ("https://example.com/a", "http://example.com"):
            with self.subTest(href=address):
                ui.link("Open", href=address)
        from lex.lex_app.reflex.ui import results

        outside = _text(results.to_events([ui.goto("https://example.com/x")]))
        inside = _text(results.to_events([ui.goto("/funds?next=https://example.com")]))
        self.assertIn("window.location", outside)
        self.assertNotIn("window.location", inside, "a path with an address in its query is still a page change")

    # -- 1.1505 --------------------------------------------------------------------------------------------------
    def test_15_05_return_addresses_from_the_browser_stay_on_the_dashboards(self):
        """
        Scenario 1.1505: the error page's "Try again", the sign-in's return address and a step's address.
        Given: a page whose load fails, opened at "/\\t/evil.example" and at "/\\\\evil.example"; /auth/start asked with
               such a next=; a page with steps opened at "/\\\\evil.example/x?step=nope"
        When:  the load fails; /auth/start answers; the step the address names does not exist
        Then:  "Try again" leads to "/"; the sign-in's return address is "/"; the address is put back to the steps
               page's own route, never to another site.
        """

        async def failed_at(url):
            async with testing.Harness(user="anna") as h:
                await h.navigate(url)
                await (await h.send(State, "ui_open", page=BROKEN)).wait_all()     # the load it started too
                return dict((await h.fields(HsBroken))["ui_error"])

        async def steps_at(url):
            async with _recorded(user="anna") as (h, events):
                await h.navigate(url)
                await (await h.send(State, "ui_open", page=STEPS))
                return _text(events)

        for url, back in (("/hs/broken?x=1", "/hs/broken?x=1"), ("/\t/evil.example", "/"), ("/\\evil.example", "/")):
            with self.subTest(url=url):
                error = asyncio.run(failed_at(url))
                self.assertEqual(error.get("path"), back, error)
        moved = asyncio.run(steps_at("/\\evil.example/x?step=nope"))
        self.assertIn(STEPS + "?step=", moved, "the address goes back to the steps page")
        self.assertNotIn("evil.example", moved)

        async def started(next_path):
            scope = {"type": "http", "method": "GET", "path": session.START_PATH, "scheme": "http",
                     "query_string": urlencode({"next": next_path}).encode(), "headers": [(b"host", b"localhost:8503")]}
            return await _call(scope)

        with mock.patch.dict(os.environ, _dev_env(), clear=True):
            for next_path in ("/\t/evil.example", "/\\evil.example", "\t//evil.example", "/\x0b/evil.example"):
                with self.subTest(next=next_path):
                    status, headers = asyncio.run(started(next_path))
                    returned = parse_qs(urlsplit(headers["location"][0]).query)["return"][0]
                    self.assertEqual(urlsplit(returned).path, "/", returned)
                    self.assertNotIn("evil.example", returned)

    # -- 1.1506 --------------------------------------------------------------------------------------------------
    def test_15_06_the_log_dialog_frames_only_a_lex_app_origin(self):
        """
        Scenario 1.1506: open_log's `base` is checked against lex-app's origins.
        Given: lex-app served on https://app.example.test (and localhost in development)
        When:  a widget asks for a calculation's log with base https://evil.example, javascript:..., a listed origin
               with a path, and a local port
        Then:  an unlisted or non-http(s) base is dropped (the log opens on lex-app's own address); a listed origin
               and a local port are kept as their origin.
        """
        from lex.lex_app.reflex import embed

        origins = ["https://app.example.test", "http://localhost:*"]
        kept = {}
        with mock.patch("lex.lex_app.reflex.design.lex_app_origins", return_value=origins):
            for base in ("https://evil.example", "javascript:alert(1)//", "https://app.example.test.evil.example",
                         "https://app.example.test/some/path", "http://localhost:3000", "http://localhost.evil:3000"):
                state = type("Log", (), {})()
                state.__dict__.update(log_open=False, log_manifest={}, log_title="", log_base="")
                embed.LexWidgetLogState.open_log.fn(state, {"model": "fund", "pk": 7, "base": base})
                self.assertTrue(state.log_open)
                kept[base] = state.log_base
        self.assertEqual(kept, {
            "https://evil.example": "", "javascript:alert(1)//": "", "https://app.example.test.evil.example": "",
            "https://app.example.test/some/path": "https://app.example.test", "http://localhost:3000":
                "http://localhost:3000", "http://localhost.evil:3000": ""})
