"""lex.ui final review, fix batch B1: identity on the tab -- a person change resets what the tab held, the `/auth/*`
pages escape what they echo and carry their own security headers, sign-out is a POST, and one host registry decides
the event socket's origins, who may frame a dashboard and where the sign-in sends the browser.

Intent: Reflex keys a tab's states by a client token the tab keeps across sign-ins, so the server -- not the browser
-- makes sure whoever is signed in on a tab sees nothing of the last person: an anonymous page load gets no state at
all, another person's first event finds a clean state tree, the last person's running job writes, says and leaves
nothing on the tab, a reconnect as another person is a new visit, and a staged file's handle opens only for its owner.
The sign-in's pages echo the address the browser asked for; that address never becomes script, and every such page
says who may frame it and that its type is what it says. Sign-out ends a session only when the dashboard's own page
asks for it by POST. The addresses the sign-in accepts are the addresses the event socket accepts and the addresses
lex-app frames the dashboards from -- one list, `LEX_INSTANCE_HOSTS` -- and a deployed instance never accepts any
origin at all. A regression sends the last person's rows to the next one, lets a superseded job toast another person,
runs a script from `next=`, signs out on a GET or a foreign POST, or leaves the event socket at Reflex's `*`.
Cluster 1hh -- scenarios 1.1412-1.1421. Type: I.
Covers: lex/lex_app/reflex/session.py (LexSessionMiddleware, the /auth/* pages, _safe_next, sign_in_url, navigate),
lex/lex_app/reflex/auth.py (LexUser.sign_out), lex/lex_app/reflex/access.py (LexAccessState.load), lex/lex_app/reflex/
config.py (public_origins), lex/lex_app/reflex/design.py (lex_app_origins, frame_ancestors), lex/lex_app/reflex/ui/
tabs.py (forget_tab), ui/state.py (_answers_for, ui_open), ui/handlers.py (a job or load of another person on the tab),
ui/workspace.py (StagedFile.open), ui/private.py, ui/review.py, ui/follow.py, ui/queues.py, ui/runs.py.
Run: python -m lex pytest lex/test_project/tests/init/test_1hh_ui_identity_on_the_tab.py -v
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import threading
import time
import types
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import context, private, testing, workspace
from lex.lex_app.reflex.ui.pages import declare

pytestmark = pytest.mark.init

ADA_D, ADA_D2, BOB_D = "ab" * 32, "ef" * 32, "cd" * 32
GATE = threading.Event()
HANDLES: list = []
FILES = ui.workspace("hh_files")


class HhDesk(rx.State):
    """A raw Reflex state a page fills: lex-app cannot know what it holds."""

    salaries: list[str] = []

    @rx.event
    def fill(self):
        self.salaries = ["Ada 91,000", "Grace 88,500"]

    @rx.event
    def touch(self):
        pass


class HhNotes(ui.State):
    """A ui.State whose own field a handler fills."""

    note: str = ""

    @ui.action
    def write(self):
        self.note = "Ada's private note"


class HhReport(ui.State):
    """A long job that ends after another person signed in on its tab."""

    plain: str = ""
    _lines: list[dict] = ui.private()

    @ui.job
    def build(self):
        yield ui.progress(0.1, "reading")
        GATE.wait(10)
        self.plain = "Ada's total: 1,000,000"
        self._lines = [{"customer": "Ada's customer", "amount": 1000000}]
        return ui.toast("Ada's report is ready")


class HhVisit(ui.State):
    """A page whose load fills a total and whose action picks a row and says a line."""

    total: str = ""
    picked: str = ""

    @ui.load
    def opened(self):
        self.total = f"total for {self.user.id}"

    @ui.action
    def pick(self, what: str):
        self.picked = what
        return ui.lines(ui.line(f"Picked {what}", tone="warning"))


class HhStaged(ui.State):
    """A file staged in a workspace, and a reader of a handle another person's page kept."""

    seen: str = ""

    @ui.action
    def stage(self):
        HANDLES[:] = [self.workspace(FILES).stage_file("plan.txt", b"Ada's plan")]

    @ui.action
    def read(self):
        self.seen = HANDLES[0].read().decode()


def _visit_page():
    return ui.record(title="Visit", load=HhVisit.opened,
                     sections=[ui.section("Visit", ui.text(HhVisit.total), ui.text(HhVisit.picked),
                                          ui.button("Pick", HhVisit.pick, "x"))])


VISIT_ROUTE = "/hh/visit"


# -- the real session middleware in Reflex's event processor -------------------------------------------------------


class _Chain:
    """What ``App._preprocess`` does with lex-app's middlewares: the first answer stops the event."""

    def __init__(self, *middlewares):
        self.middlewares = middlewares

    async def _preprocess(self, state, event):
        for one in self.middlewares:
            out = await one.preprocess(app=None, state=state, event=event)
            if out is not None:
                return out
        return None

    async def _postprocess(self, state, event, update):
        return update


def _who(sub):
    from rfds.auth import Identity

    return Identity(sub=sub, issuer="iss", email=None, name=sub, roles=frozenset(), groups=frozenset(), auth_time=None)


def _stand(digest, sub, binding):
    from lex.lex_app.reflex import session

    session._STANDINGS[digest] = session.Standing(time.monotonic(), binding, _who(sub), {"sub": sub, "name": sub})


def _ended(digest, binding):
    from lex.lex_app.reflex import session

    session._STANDINGS[digest] = session.Standing(time.monotonic(), binding, None, {}, "ended:logout")


def _data(url, binding=None):
    headers = {"origin": "http://localhost:8502", "host": "localhost:8503"}
    if binding:
        headers["x-lex-binding"] = binding
    return {**testing._router_data(url), "headers": headers}


@contextlib.asynccontextmanager
async def _tab(token="the-shared-tab"):
    """A harness whose events pass lex-app's session middleware, with the user read from the session (as deployed).

    Yields the harness and the frontend events the server sent the browser (a navigation, a script); ``h.deltas``
    holds every delta sent, per state."""
    from lex.lex_app.reflex import session

    async with testing.Harness(token=token) as h:
        h._processor.middleware = _Chain(session.LexSessionMiddleware())
        resolver, user_of = context.set_resolver(None), context.set_user_id_of(None)
        events = _Since(lambda: h.events)
        h.deltas = _Since(lambda: [one.states for one in h.sent if one.states])     # every delta as sent, per state
        try:
            yield h, events
        finally:
            context.set_resolver(resolver)
            context.set_user_id_of(user_of)
            session.forget()


async def _send(h, state_cls, handler, url, binding, **arguments):
    return await h.send(state_cls, handler, _router_data=_data(url, binding), **arguments)


class _Since:
    """What the tab received from a point on, read from the harness's public record; ``clear()`` moves the point."""

    def __init__(self, read):
        self._read, self._from = read, 0

    def clear(self) -> None:
        self._from = len(self._read())

    def __iter__(self):
        return iter(self._read()[self._from:])


def _text(items) -> str:
    return json.dumps(list(items) if isinstance(items, _Since) else items, default=str)


async def _until(check, what, seconds=5):
    deadline = time.monotonic() + seconds
    while not await check():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} never happened")
        await asyncio.sleep(0.01)


# -- the /auth/* pages over ASGI -----------------------------------------------------------------------------------


async def _call(scope, body=b""):
    from lex.lex_app.reflex import session

    async def inner(scope, receive, send):
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    sent: list = []

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        sent.append(message)

    await session.transformer(inner)(scope, receive, send)
    start = next(m for m in sent if m["type"] == "http.response.start")
    headers: dict = {}
    for key, value in start["headers"]:
        headers.setdefault(key.decode().lower(), []).append(value.decode())
    return start["status"], headers, b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body").decode()


def _scope(path, query="", method="GET", cookie="", origin=None):
    headers = [(b"host", b"localhost:8503")]
    if cookie:
        headers.append((b"cookie", cookie.encode()))
    if origin:
        headers.append((b"origin", origin.encode()))
    return {"type": "http", "method": method, "path": path, "scheme": "http", "query_string": query.encode(),
            "headers": headers}


def _dev_env():
    env = {k: v for k, v in os.environ.items() if k not in ("DEPLOYMENT_ENVIRONMENT", "LEX_INSTANCE_HOSTS")}
    env["REFLEX_USE_SINGLE_PORT"] = "true"
    return env


def _secured(test, headers, body=""):
    """Every /auth/* answer says its type is what it is, who may frame it, and runs only its own scripts."""
    test.assertEqual(headers.get("x-content-type-options"), ["nosniff"])
    policy = " ".join(headers.get("content-security-policy", []))
    test.assertIn("frame-ancestors", policy)
    test.assertIn("default-src 'none'", policy)
    for script in re.findall(r"<script([^>]*)>", body):
        nonce = re.search(r'nonce="([^"]+)"', script)
        test.assertIsNotNone(nonce, "a script without the page's nonce would not run")
        test.assertIn(f"'nonce-{nonce.group(1)}'", policy)


class TestCluster01hh_IdentityOnTheTab(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        _visit_page.__name__ = "hh_visit"
        declare.page(VISIT_ROUTE)(_visit_page)
        others = {route: one for route, one in declare._DECLARED.items() if route != VISIT_ROUTE and not one.done}
        for route in others:
            declare._DECLARED.pop(route)
        try:
            declare.finalize()
        finally:
            declare._DECLARED.update(others)

    def setUp(self):
        from lex.lex_app.reflex import session

        session.forget()
        private.clear()
        workspace.clear()
        GATE.clear()
        HANDLES.clear()

    def tearDown(self):
        GATE.set()

    # -- 1.1412 --------------------------------------------------------------------------------------------------
    def test_14_12_an_anonymous_page_load_gets_no_state_and_goes_to_sign_in(self):
        """
        Scenario 1.1412: an anonymous hydrate carries nothing of the tab's states and is sent through sign-in.
        Given: Ada filled a raw state on a tab; her sign-in then ended without lex-app's sign-out
        When:  the tab is loaded again with no sign-in (a hydrate), then sends an event of its own
        Then:  no state reaches the browser at all, the browser is sent to /auth/start, and the event runs nothing.
        """

        async def scenario():
            async with _tab() as (h, events):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/desk", ADA_D))
                await (await _send(h, HhDesk, "fill", "/desk", ADA_D))
                _ended(ADA_D, 1)
                h.deltas.clear()
                events.clear()
                await (await _send(h, rx.State, "hydrate", "/desk", ADA_D))
                hydrate = (list(h.deltas), _text(events))
                events.clear()
                await (await _send(h, HhDesk, "touch", "/desk", ADA_D))
                return hydrate, list(h.deltas), _text(events)

        (updates, navigation), after, again = asyncio.run(scenario())
        self.assertEqual(updates, [], "an anonymous hydrate sends no state: the last person's rows stay on the server")
        self.assertNotIn("Ada 91,000", _text(updates))
        self.assertIn("/auth/start", navigation, "the page goes through sign-in at once")
        self.assertEqual(after, [])
        self.assertIn("/auth/start", again)

    # -- 1.1413 --------------------------------------------------------------------------------------------------
    def test_14_13_another_person_on_the_tab_finds_a_clean_state_tree(self):
        """
        Scenario 1.1413: another person's first event on a tab starts from fresh states, raw and lex.ui alike.
        Given: Ada filled a raw state and a ui.State field on a tab
        When:  Ada's sign-in is renewed (a new binding, the same person), then Bob signs in on the same tab
        Then:  Ada keeps her states; Bob's hydrate carries none of Ada's values, and both states hold their defaults.
        """

        async def scenario():
            async with _tab() as (h, _):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/desk", ADA_D))
                await (await _send(h, HhDesk, "fill", "/desk", ADA_D))
                await (await _send(h, HhNotes, "write", "/desk", ADA_D)).wait_all()
                _stand(ADA_D2, "ada", 3)                       # Ada again: a renewed sign-in
                h.deltas.clear()
                await (await _send(h, rx.State, "hydrate", "/desk", ADA_D2))
                renewed = _text(h.deltas)
                _stand(BOB_D, "bob", 2)
                h.deltas.clear()
                await (await _send(h, rx.State, "hydrate", "/desk", BOB_D))
                bob = _text(h.deltas)
                return renewed, bob, (await h._state(HhDesk)).salaries, (await h._state(HhNotes)).note

        renewed, bob, salaries, note = asyncio.run(scenario())
        self.assertIn("Ada 91,000", renewed, "the same person keeps her tab")
        self.assertIn("Ada's private note", renewed)
        self.assertNotIn("Ada 91,000", bob, "Bob's hydrate carries none of Ada's raw state")
        self.assertNotIn("Ada's private note", bob, "nor her ui.State fields")
        self.assertEqual(salaries, [])
        self.assertEqual(note, "")

    # -- 1.1414 --------------------------------------------------------------------------------------------------
    def test_14_14_the_last_persons_running_job_writes_and_says_nothing_to_the_next(self):
        """
        Scenario 1.1414: a job still running when another person signs in on its tab ends writing nothing there.
        Given: Ada started a long job on a tab
        When:  Bob signs in on the tab while it runs, and it then ends
        Then:  its fields, its private value and its toast never reach Bob, and the tab shows no run of it.
        """

        async def scenario():
            async with _tab() as (h, _):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/report", ADA_D))
                run = await _send(h, HhReport, "build", "/report", ADA_D)

                async def going():
                    return bool(dict((await h._state(ui.State)).ui_running).get("HhReport.build"))

                await _until(going, "Ada's job")
                _stand(BOB_D, "bob", 2)
                await (await _send(h, rx.State, "hydrate", "/report", BOB_D))
                h.results.clear()
                h.deltas.clear()
                GATE.set()
                await run.wait_all()
                await asyncio.sleep(0.1)
                state = await h._state(HhReport)
                kept = private.peek(state, "_lines")
                return (state.plain, kept, [getattr(one, "message", None) for one in h.results],
                        dict((await h._state(ui.State)).ui_running), _text(h.deltas))

        plain, kept, toasts, running, updates = asyncio.run(scenario())
        self.assertEqual(plain, "", "Ada's job wrote nothing into Bob's tab")
        self.assertNotEqual(kept, [{"customer": "Ada's customer", "amount": 1000000}],
                            "her private value is neither kept for nor readable by Bob")
        self.assertNotIn("Ada's report is ready", toasts, "her toast never reaches Bob's browser")
        self.assertEqual(running, {})
        self.assertNotIn("Ada's", updates)

    # -- 1.1415 --------------------------------------------------------------------------------------------------
    def test_14_15_another_person_at_the_same_address_is_a_new_visit(self):
        """
        Scenario 1.1415: another person opening the page the tab showed, on a new connection, starts a new visit.
        Given: Ada picked a row on a page (a field set, a line said)
        When:  Bob is signed in on the tab and the page opens at the same address on a new connection
        Then:  it is a new visit: Ada's pick and line are gone and the load ran for Bob.
        """

        def sign_in(user):
            async def resolve(state):
                async def token():
                    return "test-token"

                async def permissions():
                    return []

                return context.Session(user=context.User(id=user, name=user, username=user,
                                                         email=f"{user}@example.test"),
                                       params=context.Params({}), token=token, permissions=permissions,
                                       api=testing._NoApi(), tab="tab1")

            context.set_resolver(resolve)
            context.set_user_id_of(lambda state: user)

        async def open_page(h, sid):
            data = {**testing._router_data(VISIT_ROUTE), "sid": sid}
            if not h._opened:
                await h.open_tab(VISIT_ROUTE)
            await (await h.send(rx.State, "set_is_hydrated", _router_data=data, value=True))
            await (await h.send(ui.State, "ui_open", _router_data=data, page=VISIT_ROUTE)).wait_all()

        async def scenario():
            async with testing.Harness(user="ada") as h:
                await open_page(h, "s1")
                await (await h.send(HhVisit, "pick", what="Ada's salary 9,000")).wait_all()
                ada = ((await h._state(ui.State)).ui_visit, (await h.fields(HhVisit))["picked"])
                sign_in("bob")
                await open_page(h, "s2")
                await asyncio.sleep(0.3)
                base = await h._state(ui.State)
                fields = await h.fields(HhVisit)
                return ada, (base.ui_visit, dict(base.ui_lines), fields["picked"], fields["total"])

        ada, bob = asyncio.run(scenario())
        self.assertEqual(ada[1], "Ada's salary 9,000")
        self.assertGreater(bob[0], ada[0], "Bob's page open is a new visit")
        self.assertEqual(bob[2], "", "Ada's pick is not in Bob's page")
        self.assertNotIn("Ada's salary", json.dumps(bob[1]), "nor her line")
        self.assertEqual(bob[3], "total for bob")

    # -- 1.1416 --------------------------------------------------------------------------------------------------
    def test_14_16_a_staged_files_handle_opens_only_for_its_owner(self):
        """
        Scenario 1.1416: StagedFile.open() in a handler refuses a file of another person's area.
        Given: Ada staged a file and its handle was kept where Bob's handler can reach it
        When:  Ada reads it, then Bob's handler on the same tab reads it
        Then:  Ada reads her bytes; Bob is told it is no longer available and reads nothing.
        """

        async def as_user(user, handler):
            async with testing.Harness(user=user) as h:
                await (await h.send(HhStaged, handler)).wait_all()
                return (await h.fields(HhStaged))["seen"], [o.message for o in h.outcomes]

        async def scenario():
            async with testing.Harness(user="ada") as h:
                await (await h.send(HhStaged, "stage")).wait_all()
                await (await h.send(HhStaged, "read")).wait_all()
                ada = (await h.fields(HhStaged))["seen"]
            return ada, await as_user("bob", "read")

        ada, (bob, outcomes) = asyncio.run(scenario())
        self.assertEqual(ada, "Ada's plan")
        self.assertEqual(bob, "", "Bob's handler read nothing of Ada's file")
        self.assertTrue(any("no longer available" in one for one in outcomes), outcomes)

    # -- 1.1417 --------------------------------------------------------------------------------------------------
    def test_14_17_the_auth_pages_never_run_what_next_carries_and_carry_their_own_headers(self):
        """
        Scenario 1.1417: /auth/* pages escape the address they echo and send CSP, nosniff and frame-ancestors.
        Given: a hand-off coming back with `next=` holding a closing script tag, while the database is down
        When:  /auth/handoff answers, and /auth/start and /auth/blocked are asked with such a `next=`
        Then:  no script tag of the address reaches the page; each answer carries its own security headers and its
               scripts run only by the page's nonce; an address holding < > or " comes back as "/".
        """
        from lex.lex_app.reflex import django_orm, session

        payload = '/</script><script>alert(document.domain)</script>'

        async def db_down(*args, **kwargs):
            raise RuntimeError("could not connect to server")

        async def scenario():
            nonce = "n" * 32
            back = session.with_marker(payload, 1)
            query = urlencode({"code": "c" * 43, "state": nonce, "next": back})
            handoff = await _call(_scope(session.HANDOFF_PATH, query, cookie=f"lex_rdash_hs={nonce}"))
            start = await _call(_scope(session.START_PATH, urlencode({"next": '/funds?x="><img src=x>'})))
            blocked = await _call(_scope(session.BLOCKED_PATH, urlencode({"next": payload})))
            refused = await _call(_scope(session.HANDOFF_PATH, urlencode({"error": "login_required", "next": payload})))
            return handoff, start, blocked, refused

        with mock.patch.dict(os.environ, _dev_env(), clear=True), mock.patch.object(django_orm, "run_orm", db_down):
            (status, headers, body), start, blocked, refused = asyncio.run(scenario())
        self.assertEqual(status, 503)
        self.assertNotIn("</script><script>alert", body, "the address never closes the page's script")
        _secured(self, headers, body)
        returned = parse_qs(urlsplit(start[1]["location"][0]).query)["return"][0]
        self.assertEqual(urlsplit(returned).path, "/", 'an address with < > or " is not taken back to')
        _secured(self, start[1])
        self.assertNotIn("<script>alert", blocked[2])
        _secured(self, blocked[1], blocked[2])
        self.assertEqual(refused[0], 401)
        self.assertNotIn("</script><script>alert", refused[2])
        _secured(self, refused[1], refused[2])
        self.assertEqual(session._safe_next('/a"b'), "/")
        self.assertEqual(session._safe_next("/funds?year=2025"), "/funds?year=2025")

    # -- 1.1418 --------------------------------------------------------------------------------------------------
    def test_14_18_sign_out_ends_the_session_only_on_the_dashboards_own_post(self):
        """
        Scenario 1.1418: /auth/logout signs out on a POST from the dashboard's own page, and on nothing else.
        Given: a browser with a dashboard session
        When:  /auth/logout is opened by GET, posted from another site, then posted from the dashboard's page;
               and the /logout page's sign-out event runs
        Then:  the GET and the foreign POST end nothing; the dashboard's POST revokes the session, deletes the
               cookie and goes to lex-app's sign-out; the event posts a form after the tab forgot its token.
        """
        from lex.lex_app.reflex import django_orm, session
        from lex.lex_app.reflex.auth import LexUser

        calls: list = []

        async def run_orm(fn, *args, **kwargs):
            calls.append(fn.__name__)
            return None

        cookie = "lex_rdash=the-handle"

        async def scenario():
            got = await _call(_scope(session.LOGOUT_PATH, cookie=cookie))
            got_calls = list(calls)
            foreign = await _call(_scope(session.LOGOUT_PATH, method="POST", cookie=cookie,
                                         origin="https://attacker.example"))
            foreign_calls = list(calls)
            own = await _call(_scope(session.LOGOUT_PATH, method="POST", cookie=cookie,
                                     origin="http://localhost:8503"))
            return got, got_calls, foreign, foreign_calls, own, list(calls)

        with mock.patch.dict(os.environ, _dev_env(), clear=True), mock.patch.object(django_orm, "run_orm", run_orm):
            got, got_calls, foreign, foreign_calls, own, own_calls = asyncio.run(scenario())
        self.assertEqual(got_calls, [], "a GET revokes nothing")
        self.assertEqual(got[0], 200)
        self.assertIn('method="post"', got[2].lower(), "the GET page offers a button that posts")
        self.assertFalse(any("Max-Age=0" in line for line in got[1].get("set-cookie", [])), "the cookie stays")
        _secured(self, got[1], got[2])
        self.assertEqual(foreign[0], 403)
        self.assertEqual(foreign_calls, [], "a post from another site revokes nothing")
        self.assertEqual(own[0], 303)
        self.assertIn("_revoke_handle", own_calls)
        self.assertIn("/oidc/total_logout", own[1]["location"][0])
        self.assertTrue(any("lex_rdash=" in line and ("Max-Age=0" in line or "expires" in line.lower())
                            for line in own[1].get("set-cookie", [])))

        async def sign_out():
            async with _tab() as (h, events):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/logout", ADA_D))
                events.clear()
                await (await _send(h, LexUser, "sign_out", "/logout", ADA_D))
                return _text(events)

        script = asyncio.run(sign_out())
        self.assertIn("sessionStorage.removeItem", script)
        self.assertIn("post", script.lower())
        self.assertIn("submit", script)
        self.assertNotIn("location.assign", script, "sign-out is never a GET of /auth/logout")

    # -- 1.1419 --------------------------------------------------------------------------------------------------
    def test_14_19_the_hand_off_counter_leaves_the_address_on_any_page(self):
        """
        Scenario 1.1419: the session layer takes `lex_hs` off the address of any signed-in page, raw ones too.
        Given: a raw page loaded after a hand-off, its address still carrying the counter
        When:  the page hydrates signed in, and another loads without the counter
        Then:  the browser is told to put the address back without `lex_hs` -- only where it was there.
        """

        async def scenario():
            async with _tab() as (h, events):
                _stand(ADA_D, "ada", 1)
                await (await _send(h, rx.State, "hydrate", "/raw?x=1&lex_hs=1", ADA_D))
                marked = _text(events)
                events.clear()
                await (await _send(h, rx.State, "hydrate", "/raw?x=1", ADA_D))
                return marked, _text(events)

        marked, clean = asyncio.run(scenario())
        call = re.search(r"replaceState\([^)]*\)", marked)
        self.assertIsNotNone(call, "a signed-in raw page loses the counter too")
        self.assertIn("/raw?x=1", call.group(0))
        self.assertNotIn("lex_hs", call.group(0))
        self.assertNotIn("replaceState", clean)

    # -- 1.1420 --------------------------------------------------------------------------------------------------
    def test_14_20_one_host_list_decides_socket_origins_and_framers(self):
        """
        Scenario 1.1420: LEX_INSTANCE_HOSTS alone sets the event socket's origins and who may frame a dashboard.
        Given: a deployed instance configured as the docs show, with only LEX_INSTANCE_HOSTS
        When:  the socket's origins and the framing policy are worked out; and once with no dashboard host at all
        Then:  the socket accepts exactly the dashboards' origins and the policy names exactly the app's; with no
               host the socket accepts no browser origin (never Reflex's `*`) and no other site may frame it.
        """
        from lex.lex_app.reflex import config, design

        hosts = {"app": {"canonical": "app.example.com", "extra": ["app.example.org"]},
                 "reflex": {"canonical": "dashboards.example.com", "extra": ["dashboards.example.org"]}}
        base = {k: v for k, v in os.environ.items()
                if k not in ("LEX_REFLEX_HOSTS", "LEX_APP_HOSTS", "REFLEX_URL", "DOMAIN_HOSTED", "LEX_INSTANCE_HOSTS")}
        deployed = {**base, "DEPLOYMENT_ENVIRONMENT": "prod", "LEX_INSTANCE_HOSTS": json.dumps(hosts)}
        with mock.patch.dict(os.environ, deployed, clear=True):
            cors, framers, policy = config.public_origins(), design.lex_app_origins(), design.frame_ancestors()
        self.assertEqual(cors, ["https://dashboards.example.com", "https://dashboards.example.org"])
        self.assertEqual(framers, ["https://app.example.com", "https://app.example.org"])
        self.assertEqual(policy, "frame-ancestors 'self' https://app.example.com https://app.example.org")

        with mock.patch.dict(os.environ, {**base, "DEPLOYMENT_ENVIRONMENT": "prod"}, clear=True):
            cors, framers = config.public_origins(), design.lex_app_origins()
        self.assertTrue(cors, "an empty list would leave Reflex's * in place")
        self.assertNotIn("*", cors)
        self.assertTrue(all(one.endswith(".invalid") for one in cors), cors)
        self.assertEqual(framers, [], "deployed, no localhost port may frame a dashboard")

        with mock.patch.dict(os.environ, base, clear=True):
            self.assertEqual(config.public_origins(), [], "a local run keeps Reflex's own default")
            self.assertEqual(design.lex_app_origins(), list(design.LOCAL_FRAMERS))

    # -- 1.1421 --------------------------------------------------------------------------------------------------
    def test_14_21_sign_in_and_sign_out_go_to_the_origin_the_page_was_reached_on(self):
        """
        Scenario 1.1421: sign_in_url and sign_out_url use the page's validated origin, not the socket's Host.
        Given: a deployed single-port dashboard behind a proxy that rewrote Host to an internal name
        When:  the sign-in and sign-out addresses are worked out for a page on a listed origin, and for one whose
               Origin is not listed
        Then:  the listed origin is used; an unlisted one gives a path on the page's own origin, never the Host.
        """
        from lex.lex_app.reflex import session

        hosts = {"app": {"canonical": "app.example.com"}, "reflex": {"canonical": "dashboards.example.com"}}
        env = {k: v for k, v in os.environ.items() if k != "LEX_INSTANCE_HOSTS"}
        env.update({"DEPLOYMENT_ENVIRONMENT": "prod", "LEX_INSTANCE_HOSTS": json.dumps(hosts),
                    "REFLEX_USE_SINGLE_PORT": "true"})

        def state(origin):
            headers = types.SimpleNamespace(origin=origin, host="reflex-backend.internal:8000", raw_headers={})
            return types.SimpleNamespace(router=types.SimpleNamespace(headers=headers,
                                                                      url="https://dashboards.example.com/funds"))

        with mock.patch.dict(os.environ, env, clear=True):
            listed = session.sign_in_url(state("https://dashboards.example.com"))
            out = session.sign_out_url(state("https://dashboards.example.com"))
            forged = session.sign_in_url(state("https://attacker.example"))
        self.assertTrue(listed.startswith("https://dashboards.example.com/auth/start?"), listed)
        self.assertEqual(out, "https://dashboards.example.com/auth/logout")
        self.assertTrue(forged.startswith("/auth/start?"), forged)
        self.assertNotIn("internal", listed + out + forged)
