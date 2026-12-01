"""``ui.testing``: run a lex.ui handler in a unit test, without a browser."""

from __future__ import annotations

import asyncio
import dataclasses
import time
from typing import Any

from lex.lex_app.reflex.ui import context, handlers, pools, results
from lex.lex_app.reflex.ui.private import GONE

#: What a ``ui.private`` field holds once its value is gone: seed it with ``fields={"_name": GONE}``
#: to test what a handler does then, and find it in ``result.fields["_name"]``.
__all__ = ["GONE", "Harness", "Result", "lex_api", "rows", "run", "search"]


class _NoApi:
    """What ``self.api`` is in a test that passed no ``api=``."""

    def __getattr__(self, name: str) -> Any:
        raise RuntimeError(
            f"the handler used self.api.{name}(), and ui.testing.run() was given no api=. "
            "Pass a stand-in object with the methods the handler calls."
        )


class LexViews:
    """``self.api`` answered in-process by lex-app's own views: see :func:`lex_api`."""

    def __init__(self, client: Any):
        self.client = client
        self.calls: list[tuple[str, str]] = []
        #: The harness's ``user=`` (``self.user``), which the client's user must be; ``None``: not checked.
        self.acting_for: str | None = None
        self._checked = False

    async def request(self, method: str, url: str, *, params: Any = None, json: Any = None,  # noqa: A002
                      headers: Any = None) -> Any:
        """What lex-app's views answer, in the shape lex.ui's API client reads (httpx's)."""
        import asyncio
        import json as json_mod
        from urllib.parse import urlencode, urlsplit

        parts = urlsplit(url)
        query = urlencode(list(params or []))
        path = parts.path + (f"?{query}" if query else "")
        self.calls.append((method, parts.path))
        body = "" if json is None else json_mod.dumps(json)

        def call() -> Any:
            from django.db import close_old_connections

            try:
                self._check_user()
                return self.client.generic(method, path, data=body, content_type="application/json")
            finally:
                close_old_connections()

        response = await asyncio.to_thread(call)
        if getattr(response, "streaming", False):          # a file: read whole, as httpx gives it
            return _Read(response.status_code, dict(response.headers), b"".join(response.streaming_content))
        return response


    def _check_user(self) -> None:
        """Refuse a test whose ``self.user`` is not the user the API acts as: what it asserts would be wrong."""
        if self.acting_for is None or self._checked:
            return
        signed_in = _client_user(self.client)
        if signed_in is None:
            raise ValueError("ui.testing.lex_api(client): the client is signed in as nobody, so lex-app's API refuses "
                             "every call. Sign it in first (the test case's own sign-in, or client.force_login(user)).")
        names = {str(signed_in.pk), str(getattr(signed_in, "username", "")), str(getattr(signed_in, "email", ""))}
        if self.acting_for not in names:
            who = getattr(signed_in, "username", "") or signed_in.pk
            raise ValueError(f"ui.testing.lex_api(client): lex-app's API acts as the client's user {who!r}, and the "
                             f"handler's self.user is {self.acting_for!r}. Give the handler the same user: "
                             f"user={who!r} (or sign the client in as {self.acting_for!r}).")
        self._checked = True


def _client_user(client: Any) -> Any:
    """The user a Django (or Django REST framework) test client is signed in as, or ``None``."""
    forced = getattr(getattr(client, "handler", None), "_force_user", None)
    if forced is not None:
        return forced
    try:
        pk = client.session.get("_auth_user_id")
    except Exception:  # noqa: BLE001 - no session: nobody
        return None
    if pk is None:
        return None
    from django.contrib.auth import get_user_model

    return get_user_model().objects.filter(pk=pk).first()


class _Read:
    """A streamed answer read whole, as httpx gives it."""

    def __init__(self, status_code: int, headers: dict, content: bytes):
        self.status_code, self.headers, self.content = status_code, headers, content
        self.text = content.decode("utf-8", "replace")

    def json(self) -> Any:
        import json

        return json.loads(self.content)


def lex_api(client: Any) -> LexViews:
    """``self.api`` as lex-app's real API, answered in this process by its views: no server, no HTTP.

    ``client`` is Django's (or Django REST framework's) test client, signed in: lex-app's API acts as
    *the client's user*, as it acts as the signed-in user in the browser. Every call goes through
    lex-app's own views -- the model's permissions, validation, lifecycle hooks, audit entries and
    calculations -- so a test checks what the page will really do. The handler's ``self.user`` is the
    harness's ``user=``, and it must be the same user (its username, id or e-mail): the first call
    refuses a test where they differ, saying what to write::

        ui.testing.run(OrdersState, "approve", user="e2e_user", api=ui.testing.lex_api(self.client), key=7)

    ``.calls`` lists the requests made (method, path).
    """
    return LexViews(client)


def _grants(grants: Any) -> list[dict]:
    """``[(Model, "read"), "app.Model:scope"]`` as Keycloak's permission list."""
    out = []
    for grant in grants or ():
        if isinstance(grant, str):
            resource, _, scope = grant.rpartition(":")
        else:
            target, scope = grant
            from lex.lex_app.reflex.auth import _resource_name

            resource = _resource_name(target)
        out.append({"rsname": resource, "scopes": [scope]})
    return out


def _router_data(url: str) -> dict:
    """What a browser on ``url`` sends with its events: the path, the full path, the query."""
    from urllib.parse import parse_qsl, urlsplit

    parts = urlsplit(url)
    return {"pathname": parts.path or "/", "asPath": url, "query": dict(parse_qsl(parts.query))}


class _Sink:
    """Stands in for the browser socket: records every update with its time."""

    def __init__(self) -> None:
        self.updates: list[dict] = []
        self.times: list[float] = []
        self._start = time.perf_counter()

    async def emit_update(self, update: Any, token: str, **_: Any) -> None:
        delta = getattr(update, "delta", None)
        if not delta:
            return
        merged: dict[str, Any] = {}
        for state_values in delta.values():
            for name, value in state_values.items():
                merged[name.removesuffix("_rx_state_")] = value
        self.updates.append(merged)
        self.times.append(time.perf_counter() - self._start)


class _NoBrowserApp:
    """The App Reflex looks up after each event to update other tabs of a shared state; there are none."""

    event_namespace = None


def _load_app_states() -> None:
    """Import the states an app has defined before its first event.

    ``rfds.toast`` is loaded lazily and brings in RFDS's shared feed, which defines Reflex's
    shared states. Loaded halfway through a test, they would register in that harness's fork
    only, after the user's state tree was built without them, and every later event would fail.
    ``lex.lex_app.reflex.data`` (a failure's classification imports it) defines a state whose
    computed vars follow the router, so it must exist before a test moves the browser; so must
    ``lex.lex_app.reflex.dashboards``' state (a page's permission check, a person change on the tab and
    a live part's refresh import it).
    """
    import rfds

    import lex.lex_app.reflex.auth  # noqa: F401 - defines the signed-in user's state (a grant check imports it)
    import lex.lex_app.reflex.dashboards  # noqa: F401 - defines LexDashboardState
    import lex.lex_app.reflex.data  # noqa: F401 - defines LexRecordState

    rfds.toast  # noqa: B018 - the lazy import is the point


def _registry_with_app() -> Any:
    """Reflex's registry of states and handlers, with a stand-in App (a test has no real one)."""
    from reflex_base.registry import RegistrationContext

    _load_app_states()
    current = RegistrationContext.ensure_context()
    if current._app is not None:
        return current
    fork = current.fork()
    if current._config is not None:
        fork._set_config(current._config)
    fork._set_app(_NoBrowserApp())
    return fork


#: Longest one event may take in a test before the harness fails it (a stuck event, a dead processor).
SEND_TIMEOUT_SECONDS = 30


class _Watched:
    """An event's future that fails instead of hanging.

    Reflex's processor runs every event from one queue task. When that task dies -- a handler passed on an
    event the registry lacks, and Reflex raised ``KeyError: No registered handler found for event`` -- the
    event's future never resolves and an awaiting test would block forever. Awaiting this raises the task's
    exception as soon as it has died, and an ``AssertionError`` after :data:`SEND_TIMEOUT_SECONDS`.
    """

    def __init__(self, future: Any, processor: Any, name: str):
        self._future, self._processor, self._name = future, processor, name

    def __getattr__(self, name: str) -> Any:
        return getattr(self._future, name)

    async def _guard(self, waiting: Any) -> Any:
        waiter = asyncio.ensure_future(waiting)
        # Read once, at await time: with no queue task only the timeout guards the wait.
        queue_task = getattr(self._processor, "_queue_task", None)
        watched = {waiter} | ({queue_task} if queue_task is not None else set())
        try:
            done, _ = await asyncio.wait(watched, timeout=SEND_TIMEOUT_SECONDS,
                                         return_when=asyncio.FIRST_COMPLETED)
        finally:
            if not waiter.done():
                waiter.cancel()      # the caller was cancelled, or the wait ended without it
        if waiter in done:
            return waiter.result()
        if queue_task is not None and queue_task in done:
            failure = queue_task.exception() if not queue_task.cancelled() else None
            if failure is not None:
                raise failure
            raise AssertionError(f"{self._name}: Reflex's event processor stopped before the event finished")
        raise AssertionError(f"{self._name} did not finish within {SEND_TIMEOUT_SECONDS} s: a handler is stuck, or "
                             "it passed on an event the test never runs")

    def __await__(self):
        return self._guard(asyncio.shield(self._future) if isinstance(self._future, asyncio.Future)
                           else self._future).__await__()

    async def wait_all(self) -> Any:
        return await self._guard(self._future.wait_all())


class Harness:
    """Reflex's own event processor, with a fake browser and a fake signed-in user.

    ``async with Harness(user="anna", grants=[(Ticket, "read")]) as h:`` then ``await (await
    h.send(State, "handler", code="X"))``.
    """

    def __init__(self, *, user: str = "tester", grants: Any = (), params: dict | None = None,
                 api: Any = None, token: str = "tab1"):
        self.token = token
        self._session_args = (user, _grants(grants), dict(params or {}), api)
        self._sink = _Sink()
        self._opened = False
        self.results: list = []
        self.outcomes: list = []

    @property
    def updates(self) -> list[dict]:
        return self._sink.updates

    @property
    def update_times(self) -> list[float]:
        return self._sink.times

    @property
    def not_found(self) -> str:
        """The sentence of the first ``ui.NotFound`` a handler raised in this harness, else ``""``."""
        return next((o.message for o in self.outcomes if o.kind == "missing"), "")

    async def __aenter__(self) -> "Harness":
        from reflex_base.event.processor import BaseStateEventProcessor
        from reflex_base.registry import RegistrationContext

        user, grants, params, api = self._session_args
        from lex.lex_app.reflex.ui import forms, state

        # A new browser and a new server: what the server process remembers per tab starts empty too.
        state._FRAME_DECIDED.clear()
        state._FRAME_DECIDING.clear()
        forms._SEARCHED.clear()
        forms._SEARCHING.clear()

        if isinstance(api, LexViews):
            api.acting_for = user               # the API acts as the client's user: the same one, or refused

        async def resolve(state: Any) -> context.Session:
            async def token() -> str:
                return "test-token"

            async def permissions() -> list:
                return list(grants)

            views = api if isinstance(api, LexViews) else None
            stand_in = None if views is not None else api if api is not None else _NoApi()
            return context.Session(user=context.User(id=user, name=user, username=user, email=f"{user}@example.test"),
                                   params=context.Params(params), token=token, permissions=permissions,
                                   api=stand_in, api_client=views, tab=self.token)

        self._previous = (context.set_resolver(resolve), results.RECORDER, handlers.OUTCOMES,
                          context.set_user_id_of(lambda state: user))
        results.RECORDER = self.results
        handlers.OUTCOMES = self.outcomes
        self._registry = RegistrationContext.set(_registry_with_app())
        self._processor = BaseStateEventProcessor()
        self._running = self._processor.configure(event_namespace=self._sink)
        await self._running.__aenter__()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        from reflex_base.registry import RegistrationContext

        try:
            await self._running.__aexit__(*exc)
        finally:
            RegistrationContext.reset(self._registry)
            resolver, recorder, outcomes, user_id_of = self._previous
            context.set_resolver(resolver)
            context.set_user_id_of(user_id_of)
            results.RECORDER = recorder
            handlers.OUTCOMES = outcomes
            pools.shutdown()

    async def _state(self, state_cls: Any) -> Any:
        from reflex.istate.manager.token import BaseStateToken

        manager = self._processor._root_context.state_manager
        root = (await manager.get_state(BaseStateToken(ident=self.token, cls=state_cls)))._get_root_state()
        return await root.get_state(state_cls)

    async def send(self, state_cls: Any, handler: str, *, _router_data: dict | None = None,
                   **arguments: Any) -> Any:
        """Send one event, as the browser would; returns a future that resolves when it has run."""
        from reflex_base.event import Event

        name = f"{state_cls.get_full_name()}.{handler}"
        future = await self._processor.enqueue(self.token, Event(name=name, router_data=_router_data or {},
                                                                 payload=arguments))
        return _Watched(future, self._processor, name)

    async def fields(self, state_cls: Any) -> dict:
        """The state's own fields and the status fields, as they stand."""
        from lex.lex_app.reflex.ui import workcopy

        state = await self._state(state_cls)
        values = workcopy.snapshot(state)
        for name in ("ui_running", "ui_failed", "ui_progress", "ui_progress_message", "ui_visit", "ui_error",
                     "ui_invalid", "ui_step", "ui_done", "ui_refused", "ui_asking"):
            values[name] = workcopy._plain(getattr(state, name))
        return values

    async def open_tab(self, url: str = "/") -> None:
        """Connect the tab on ``url`` as a browser would, and forget the whole-state sync of a new tab.

        ``run`` calls it before seeding ``fields=``: the seed is what the browser already shows,
        so the updates recorded afterwards are only what the handler sent.
        """
        import reflex as rx

        await (await self.send(rx.State, "hydrate", _router_data=_router_data(url)))
        await (await self.send(rx.State, "set_is_hydrated", _router_data=_router_data(url), value=True))
        self._opened = True
        self._sink.updates.clear()
        self._sink.times.clear()

    async def navigate(self, url: str) -> None:
        """The browser is now on ``url`` (a path, with a query string or not); no page load runs."""
        import reflex as rx

        if not self._opened:
            await self.open_tab(url)
            return
        await (await self.send(rx.State, "set_is_hydrated", _router_data=_router_data(url), value=True))

    async def mount(self, state_cls: Any, handler: str, *, url: str = "/", sent_from: str | None = None,
                    route: str | None = None, **arguments: Any) -> Any:
        """The browser opens ``url``, where a component mounts with ``on_mount=state_cls.handler``.

        Reflex sends a component's mount events before the page's ``on_load`` events, so the
        load's event goes first; once its run has started, the browser's events from ``url``
        follow and then the page's opener (``ui_open`` with ``route``, by default the path of
        ``url``). On a navigation the mount event still carries the page the browser left: pass
        it as ``sent_from``. Returns the load's future; the opener has run when this returns.
        """
        from urllib.parse import urlsplit

        from lex.lex_app.reflex.ui.state import State

        origin = sent_from or url
        if not self._opened:
            await self.open_tab(origin)
        load = handlers.load_id(getattr(state_cls, handler))
        before = dict((await self._state(State))._ui_load_runs).get(load)
        future = await self.send(state_cls, handler, _router_data=_router_data(origin), **arguments)
        deadline = time.monotonic() + 5
        while dict((await self._state(State))._ui_load_runs).get(load) == before:
            if future.done() or time.monotonic() > deadline:
                raise AssertionError(f"{load} sent on mount never started a run")
            await asyncio.sleep(0.001)
        await self.navigate(url)
        page = route if route is not None else (urlsplit(url).path or "/")
        await (await self.send(State, "ui_open", page=page))
        return future

    async def set_fields(self, state_cls: Any, **values: Any) -> None:
        """Seed fields of ``state_cls``; a ``ui.private`` field takes a value, or :data:`GONE`."""
        from lex.lex_app.reflex.ui import private, workcopy

        state = await self._state(state_cls)
        kept = private.fields(type(workcopy.raw(state)))
        for name, value in values.items():
            if name in kept:                    # the field's own way in: never Reflex's typed setter
                private.put(state, kept[name], value)
            else:
                setattr(state, name, value)

    async def search(self, handler: Any, key: str, text: str) -> list[dict]:
        """The user types ``text`` into the searched field ``key`` of the form ``handler`` receives.

        Returns the matches the browser is offered (``{"value", "label"}``), after the field's
        ``@ui.rows`` handler ran as the user. The form must be declared (its page built), as when
        lex-app starts.
        """
        from lex.lex_app.reflex.ui import forms
        from lex.lex_app.reflex.ui.state import State

        field = f"{forms.ident(handler)}|{key}"
        if field not in forms._SEARCHES:
            raise ValueError(f"{forms.ident(handler)} has no searched field {key!r}: a searched field is "
                             f"ui.field({key!r}, options=State.rows_handler) in the form whose submit= is that "
                             "handler, and the form's page is built first")
        if not self._opened:
            await self.open_tab()
        await (await self.send(State, "ui_search", field=field, text=text)).wait_all()
        return [dict(one) for one in dict((await self._state(State)).ui_matches).get(field, [])]

    async def upload(self, handler: Any, key: str, files: Any, *, visit: int | None = None,
                     chunk: int = 65536, cut: int | None = None) -> int:
        """The user drops ``files`` on the file field ``key`` of the form ``handler`` receives.

        ``files`` is ``{"name.pdf": b"..."}`` or a list of ``(name, bytes)``. They travel as the browser sends them:
        a multipart request to Reflex's own upload route, read in parts of ``chunk`` bytes, which hands the chunks to
        ``State.ui_upload``. Returns the route's status code once the server has finished with them (202: taken; 400:
        refused part way -- the field says why). ``visit`` is the visit the page was on (the tab's current one by
        default). ``cut``: the browser goes away after that many parts (a closed tab, a lost connection). The form's
        page must be built first, as when lex-app starts.
        """
        import json
        import uuid
        from types import SimpleNamespace

        from reflex.utils.format import format_event_handler
        from starlette.requests import Request

        from lex.lex_app.reflex.ui import forms, uploads
        from lex.lex_app.reflex.ui.state import State

        try:
            from reflex._upload import upload as route
        except ImportError:  # an older Reflex keeps it in the app module
            from reflex.app import upload as route

        field = f"{forms.ident(handler)}|{key}"
        if field not in uploads._FIELDS:
            raise ValueError(f"{forms.ident(handler)} has no file field {key!r}: a file field is ui.field({key!r}, "
                             "kind=\"file\", accept=[...]) in the form whose submit= is that handler, and the form's "
                             "page is built first")
        if not self._opened:
            await self.open_tab()
        if visit is None:
            visit = int((await self._state(State)).ui_visit)
        pairs = list(files.items()) if isinstance(files, dict) else list(files)
        boundary = uuid.uuid4().hex
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"__reflex_event_args\"\r\n\r\n"
                f"{json.dumps({'field': field, 'visit': visit})}\r\n").encode()
        for name, data in pairs:
            body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"files\"; filename=\"{name}\"\r\n"
                     f"Content-Type: application/octet-stream\r\n\r\n").encode() + bytes(data) + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        parts = [body[start:start + chunk] for start in range(0, len(body), chunk)] or [b""]
        started: list = []

        async def enqueue(token: str, event: Any) -> Any:
            future = await self._processor.enqueue(token, event)
            started.append(future)
            return future

        sent_parts = [0]

        async def receive() -> dict:
            if cut is not None and sent_parts[0] >= cut:
                await asyncio.sleep(0.1)            # the server reads what it already has before the browser goes
                return {"type": "http.disconnect"}
            sent_parts[0] += 1
            part = parts.pop(0) if parts else b""
            return {"type": "http.request", "body": part, "more_body": bool(parts)}

        name = format_event_handler(State.ui_upload)
        request = Request({"type": "http", "method": "POST", "path": "/_upload", "query_string": b"", "headers": [
            (b"content-type", f"multipart/form-data; boundary={boundary}".encode()),
            (b"reflex-client-token", self.token.encode()), (b"reflex-event-handler", name.encode())]}, receive)
        response = await route(SimpleNamespace(event_processor=SimpleNamespace(enqueue=enqueue)))(request)
        for future in started:
            try:
                await _Watched(future, self._processor, name)
            except asyncio.CancelledError:
                if not future.cancelled():         # the test itself was cancelled
                    raise
        return int(response.status_code)


@dataclasses.dataclass
class Result:
    """What one handler run did."""

    fields: dict
    updates: list
    update_times: list
    results: list
    outcomes: list

    @property
    def goto(self) -> str | None:
        paths = [r.path for r in self.results if isinstance(r, results.Goto)]
        return paths[-1] if paths else None

    @property
    def toasts(self) -> list:
        return [r for r in self.results if isinstance(r, results.Toast)]

    @property
    def downloads(self) -> list:
        return [r for r in self.results if isinstance(r, results.Download)]

    @property
    def refused(self) -> str:
        return next((o.message for o in self.outcomes if o.kind == "refused"), "")

    @property
    def denied(self) -> bool:
        return any(o.kind == "denied" for o in self.outcomes)

    @property
    def not_found(self) -> str:
        """The sentence of a ``ui.NotFound`` the handler raised, else ``""``."""
        return next((o.message for o in self.outcomes if o.kind == "missing"), "")

    @property
    def error(self) -> str:
        return next((o.message for o in self.outcomes if o.kind == "error"), "")

    @property
    def invalid(self) -> dict:
        """Field key -> what was wrong with the value sent for it; empty when the handler's body ran."""
        return {name.rpartition("|")[2]: text for name, text in self.fields["ui_invalid"].items()}

    @property
    def running(self) -> dict:
        return self.fields["ui_running"]

    @property
    def failed(self) -> dict:
        return self.fields["ui_failed"]


def run(state_cls: Any, handler: str, *, user: str = "tester", grants: Any = (), params: dict | None = None,
        fields: dict | None = None, api: Any = None, **arguments: Any) -> Result:
    """Run one handler to completion and report what it did.

    ``grants`` are ``(Model, "read")`` pairs or ``"app_label.Model:scope"`` strings. ``fields``
    seeds the state. ``api`` is the stand-in ``self.api`` returns; a handler that uses
    ``self.api`` needs one.
    """

    async def scenario() -> Result:
        async with Harness(user=user, grants=grants, params=params, api=api) as harness:
            await harness.open_tab()
            if fields:
                await harness.set_fields(state_cls, **fields)
            future = await harness.send(state_cls, handler, **arguments)
            await future             # a handler's own failure is in the outcomes; anything else is a bug
            await asyncio.sleep(0.05)
            return Result(fields=await harness.fields(state_cls), updates=list(harness.updates),
                          update_times=list(harness.update_times), results=list(harness.results),
                          outcomes=list(harness.outcomes))

    return asyncio.run(scenario())


def search(handler: Any, key: str, text: str, *, user: str = "tester", grants: Any = (),
           params: dict | None = None, api: Any = None) -> list[dict]:
    """The matches a searched field offers when the user types ``text``: ``[{"value", "label"}]``.

    ``ui.testing.search(OrdersState.create, "customer", "acm")`` -- the form whose ``submit=`` is
    ``OrdersState.create`` has ``ui.field("customer", options=OrdersState.customers)``. Its rows
    handler runs as ``user`` with ``grants`` and the page's ``params``, as when the user types. The
    form's page must be built first (as when lex-app starts). For several steps in one test, use
    ``Harness.search``.
    """

    async def scenario() -> list[dict]:
        async with Harness(user=user, grants=grants, params=params, api=api) as harness:
            return await harness.search(handler, key, text)

    return asyncio.run(scenario())


def rows(handler: Any, *, user: str = "tester", grants: Any = (), params: dict | None = None, api: Any = None,
         fields: dict | None = None, search: str = "", filters: dict | None = None, table: Any = None,
         view: dict | None = None, key: Any = None) -> list[dict]:
    """The rows a table over the ``@ui.rows`` ``handler`` would get, after its search and filters.

    ``view={"scope": "mine"}`` is what a handler taking ``view`` is given (a table's chips and switches);
    ``key="7"`` is the row's key a details handler taking ``key`` is given (``ui.table(expand=)``).

    Run as ``user`` with ``grants`` and the page's ``params``; ``fields`` seeds the state. A
    broken handler raises here (a list that is not of dicts, a write to the state, a missing
    permission as ``PermissionError``) instead of showing the table's error, so a project's test
    fails on it. Given ``table=ui.table(...)``, the rows go through that table's own rules -- its
    checks, the fields the browser receives, its search over its text columns and tags -- and
    come back as the browser would get them.
    """
    from rfds.state.table import query_rows

    from lex.lex_app.reflex.ui import rows as rows_mod

    async def scenario() -> list[dict]:
        async with Harness(user=user, grants=grants, params=params, api=api) as harness:
            await harness.open_tab()
            if fields:
                await harness.set_fields(handler.state, **fields)
            owner = await harness._state(handler.state)
            try:
                got = await rows_mod.read(handler, owner, search=search, view=view, key=key)
            except handlers._NotPermitted:
                raise PermissionError(f"{handler.fn.__ui_key__} requires a permission the user does not have") from None
            for outcome in harness.outcomes:
                if outcome.kind != "ok":
                    raise AssertionError(outcome.message)
            return got

    found = asyncio.run(scenario())
    if table is not None:
        from lex.lex_app.reflex.ui.pages import rows_table
        from lex.lex_app.reflex.ui.pages.parts import Build

        if table.source is not handler:
            raise ValueError("ui.testing.rows(handler, table=...): the table must read that handler")
        table.build(Build(page="test", caption="Rows"))
        cls = rows_table._CACHE_BY_TABLE[table]
        wired = cls._wire(handler.fn.__ui_key__, found)
        refused = [name for name in (filters or {}) if name not in cls.choice_fields]
        if refused:
            raise ValueError(f"the table has no filter {', '.join(refused)}: its filters are "
                             f"{', '.join(cls.choice_fields) or 'none'}")
        picked = {name: {"op": "eq", "value": value} for name, value in (filters or {}).items()}
        return cls._matching(wired, sort=[], filters=picked, query=search)
    text = "" if rows_mod.takes_search(handler) else search
    picked = {name: {"op": "eq", "value": value} for name, value in (filters or {}).items()}
    if not text and not picked:
        return found
    matched, _ = query_rows(found, filters=picked, query=text, offset=0, limit=max(len(found), 1))
    return matched
