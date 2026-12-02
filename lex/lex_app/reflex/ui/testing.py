"""``ui.testing``: run a lex.ui handler in a unit test, without a browser.

Every function runs the handler through Reflex's own event processor, in a fresh browser tab of a fake
signed-in user, as the browser would send it::

    result = ui.testing.run(Desk, "close", user="anna", grants=[(Fund, "edit")], api=FakeApi(), pk=3)
    assert [toast.message for toast in result.toasts] == ["Fund closed."]

- ``run(State, "handler", ...)`` runs one handler and every handler it hands on, and returns a ``Result``
  (``.fields``, ``.toasts``, ``.goto``, ``.downloads``, ``.refused``, ``.denied``, ``.invalid``, ``.error``).
- ``rows(State.rows, ...)`` returns the rows a table over a ``@ui.rows`` handler would get (``search=``,
  ``filters=``, ``table=ui.table(...)`` for the table's own rules).
- ``search(State.submit, "field", "text")`` returns what a searched form field offers.
- ``Harness(user=...)`` is a tab to drive step by step (``send``, ``fields``, ``tab``, ``sign_in``,
  ``upload``), for a test of several events.
- ``lex_api(client)`` is ``self.api`` answered by lex-app's own views, in this process.
- ``GONE`` seeds a ``ui.private`` field whose value has gone.

Use it for a project's tests of its handlers. Not for what only a browser shows (layout, focus, a script's
effect): that needs an end-to-end test in a browser. The way out to raw Reflex: a raw ``rx.State``'s methods are
tested as plain Python, or end to end.
"""

from __future__ import annotations

import asyncio
import dataclasses
import time
from typing import Any

from lex.lex_app.reflex.ui import context, handlers, pools, results
from lex.lex_app.reflex.ui.rows import takes_values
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
            if not resource or not scope:
                raise ValueError(f"ui.testing: the grant {grant!r} names no scope, so it grants nothing in the app. "
                                 "Write \"app_label.Model:scope\" (\"myproject.Fund:read\"), or (Fund, \"read\").")
        else:
            target, scope = grant
            from lex.lex_app.reflex.auth import _resource_name

            resource = _resource_name(target)
        out.append({"rsname": resource, "scopes": [scope]})
    return out


def _claims(claims: Any) -> dict:
    """``claims=`` checked: the claims of the person's access token, a dict (``{"realm_access": {"roles": [...]}}``)."""
    if claims is None:
        return {}
    if not isinstance(claims, dict):
        raise TypeError(f"ui.testing: claims= is the access token's claims, a dict such as "
                        f"{{\"realm_access\": {{\"roles\": [\"admin\"]}}, \"auth_time\": 1764590000}}; got {claims!r}")
    return dict(claims)


def _route_key_of(path: str) -> str | None:
    """The key of the page ``path`` shows, as Reflex's router keys an app's pages (``orders/[key]`` for
    ``/orders/7``, ``index`` for ``/``); ``None`` when no lex.ui or ``ui.reflex_page`` page matches it."""
    from reflex.route import get_router

    from lex.lex_app.reflex.ui.pages import declare, links

    # Keyed as Reflex keys an app's pages: no slashes around them, "index" for "/" (every app has its index).
    routes = tuple(dict.fromkeys(["index", *(links._route_key(str(route)) for route in
                                             [*handlers._PAGES, *declare._DECLARED, *links._REFLEX_PAGES] if route)]))
    if _ROUTER[0] != routes:
        _ROUTER[:] = [routes, get_router(list(routes))]
    return _ROUTER[1](path) or None


def _route_of(path: str) -> str:
    """The page's route as Reflex's app writes it into every event's router data: ``/orders/[key]`` for ``/orders/7``,
    ``/index`` for ``/``, and ``/404`` for a path no page matches."""
    return "/" + (_route_key_of(path) or "404").strip("/")


def _route_values(path: str) -> dict:
    """The values a route's segments take from ``path`` (``{"key": "7"}`` for ``/orders/7`` on ``/orders/[key]``): the
    browser sends them in the event's query, as Reflex's page does."""
    found = _route_key_of(path)
    if not found or found == "index":
        return {}
    shown = [one for one in path.strip("/").split("/") if one]
    values: dict = {}
    for index, segment in enumerate(found.strip("/").split("/")):
        if segment.startswith("[[...") or segment.startswith("[..."):
            # As Reflex's state.js sends a catch-all: always as "splat", its segments as a list, and nothing at all
            # for an optional one with no segment.
            if shown[index:]:
                values["splat"] = list(shown[index:])
            break
        if segment.startswith("[") and index < len(shown):
            values[segment.strip("[]")] = shown[index]
    return values


_ROUTER: list = [None, None]


def _url_params(url: str) -> dict:
    """The page parameters a browser on ``url`` has, as lex-app reads them (``self.params``): the query's values, then
    the route's arguments (``/funds/[key]`` opened as ``/funds/7``: ``key`` is ``"7"``)."""
    from urllib.parse import parse_qs, urlsplit

    parts = urlsplit(url or "/")
    values: dict[str, Any] = {name: found[0] if len(found) == 1 else found
                              for name, found in parse_qs(parts.query).items()}
    route = _route_of(parts.path or "/")
    given = [one for one in (parts.path or "/").strip("/").split("/") if one]
    for index, segment in enumerate(one for one in route.strip("/").split("/") if one):
        if segment.startswith("[") and segment.endswith("]") and not segment.startswith("[[") and index < len(given):
            name = segment[1:-1]
            if not name.startswith("..."):
                values[name] = given[index]
    return values


def _router_data(url: str, token: str | None = None) -> dict:
    """What a browser on ``url`` sends with its events: the page's route, the full path, the query -- and, as Reflex's
    socket adds it to every event, the tab's client token."""
    from urllib.parse import parse_qsl, urlsplit

    parts = urlsplit(url)
    # As the app's router data: the address's query and the route's values (they win), keys with "-" as "_".
    query = {**dict(parse_qsl(parts.query)), **_route_values(parts.path or "/")}
    data = {"pathname": _route_of(parts.path or "/"), "asPath": url,
            "query": {str(key).replace("-", "_"): value for key, value in query.items()}}
    if token is not None:
        data["token"] = token
    return data


#: :func:`_router_data` under a name ``Harness.send``'s own ``_router_data=`` parameter does not hide.
_tab_router_data = _router_data


def _as_browser_sends(name: str, arguments: dict) -> dict:
    """``arguments`` as they reach the server from a browser: through JSON, as Reflex serializes them (a date as its
    ISO text, a Decimal as a number, a dict's keys as text, NaN and Infinity as ``None``). A value Reflex cannot
    serialize is refused: no browser can send it."""
    import json

    from reflex_base.utils import serializers

    def default(value: Any) -> Any:
        out = serializers.serialize(value)
        if out is None:
            raise TypeError(type(value).__name__)
        return out

    picked = {}
    for key, value in arguments.items():
        try:
            # NaN and Infinity reach the server as null, as a browser's JSON.stringify writes them.
            picked[key] = json.loads(json.dumps(value, default=default, ensure_ascii=False),
                                     parse_constant=lambda _constant: None)
        except (TypeError, ValueError) as wrong:
            raise TypeError(f"ui.testing: {name}({key}=...) holds a value a browser cannot send ({wrong}). An event "
                            "argument reaches the server as JSON: pass what the page sends -- text, numbers, lists, "
                            "dicts -- and seed anything else with fields=.") from None
    return picked


@dataclasses.dataclass
class Sent:
    """One update the server sent a tab: what the browser receives over its socket."""

    #: The fields it changes, by name (every state's merged), ``{}`` when it carries only events.
    fields: dict
    #: The same changes per state, as sent: ``{state's full name: {field: value}}``.
    states: dict
    #: The events the browser is told to run itself -- a navigation (``_redirect``), a script, a download -- as
    #: Reflex's ``Event`` (``.name``, ``.payload``).
    events: list
    #: Seconds since the harness opened.
    time: float


class _Sink:
    """Stands in for the browser socket: records every update with its tab and its time."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, Sent]] = []
        self._start = time.perf_counter()

    async def emit_update(self, update: Any, token: str, **_: Any) -> None:
        delta = getattr(update, "delta", None) or {}
        events = list(getattr(update, "events", None) or [])
        if not delta and not events:
            return
        merged: dict[str, Any] = {}
        for state_values in delta.values():
            for name, value in state_values.items():
                merged[name.removesuffix("_rx_state_")] = value
        states = {name: dict(values) for name, values in delta.items()}
        self.sent.append((str(token), Sent(merged, states, events, time.perf_counter() - self._start)))

    def of(self, token: str) -> list[Sent]:
        return [one for tab, one in self.sent if tab == token]

    def clear(self, token: str) -> None:
        self.sent = [(tab, one) for tab, one in self.sent if tab != token]


class _NoBrowserApp:
    """The App Reflex looks up after each event to update other tabs of a shared state; there are none."""

    event_namespace = None

    def get_load_events(self, path: str) -> list:
        """A page's ``on_load`` events, which Reflex asks for when an event arrives on a tab not yet hydrated: none.
        A test sends a page's loads itself (``h.mount``, ``State.ui_open``), as the page it builds would."""
        return []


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


def _registry_with_app() -> tuple[Any, Any]:
    """Reflex's registry of states and handlers, with a stand-in App (a test has no real one); and the registry it
    was forked from (``None`` when the process's own has an App already)."""
    from reflex_base.registry import RegistrationContext

    _load_app_states()
    current = RegistrationContext.ensure_context()
    if current._app is not None:
        return current, None
    fork = current.fork()
    if current._config is not None:
        fork._set_config(current._config)
    fork._set_app(_NoBrowserApp())
    return fork, current


def _keep_registered(fork: Any, base: Any) -> None:
    """What was registered in a harness's fork -- a state class first imported or defined during the test, its
    handlers -- is registered in the process's registry too.

    A Python class outlives the harness: its computed vars stay in Reflex's class-wide record of which states a
    router change makes dirty. Left out of the registry the next harness forks, every later tab's state tree would
    lack it and an event would fail with "Invalid path" -- whichever test happened to import it first. (The running
    app has one registry, filled before its first event; this keeps the tests' registries as whole.)
    """
    for name, state_cls in fork.base_states.items():
        base.base_states.setdefault(name, state_cls)
    for name, substates in fork.base_state_substates.items():
        base.base_state_substates.setdefault(name, set()).update(substates)
    for name, handler in fork.event_handlers.items():
        base.event_handlers.setdefault(name, handler)


def _held_fields(receives: Any, key: str) -> dict:
    """The fields a page sends with a search of the searched field ``key`` whose rows handler takes ``values``, each
    with its value when nothing is chosen in it: the choices (one, several) and boxes of the form up to ``key``, and
    ``key`` itself -- what the browser holds of them (``Field._searched``); a text box is the browser's own until the
    form is sent."""
    empty = {"choice": "", "choices": [], "bool": False}
    out: dict = {}
    for one in getattr(receives, "fields", ()) or ():
        if one.kind in empty:
            out[one.key] = empty[one.kind]
        if one.key == key:
            break
    return out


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


#: The Harness open in this process, if any: one at a time (see :class:`Harness`).
_OPEN: "Harness | None" = None
#: The tabs of the harnesses that closed since the last one opened: forgotten when the next one opens.
_CLOSED: list[str] = []


def _new_tab() -> str:
    import uuid

    return f"tab-{uuid.uuid4().hex}"


def _event_tab() -> str:
    """The client token of the event being handled, '' outside one."""
    try:
        from reflex_base.event.context import EventContext

        return str(EventContext.get().token or "")
    except Exception:  # noqa: BLE001 - outside an event
        return ""


class _TabRecord(list):
    """A copy of what a tab was sent; ``clear()`` also forgets it in the harness, as clearing the record did."""

    def __init__(self, items: list, forget: Any):
        super().__init__(items)
        self._forget = forget

    def clear(self) -> None:
        super().clear()
        self._forget()


class _ByTab:
    """``results.RECORDER`` / ``handlers.OUTCOMES`` while a Harness is open: each item goes to the tab whose event
    produced it (the harness's first tab when no event is known)."""

    def __init__(self, harness: "Harness", attribute: str):
        self._harness, self._attribute = harness, attribute

    def _target(self) -> list:
        return getattr(self._harness._tab_of(_event_tab()), self._attribute)

    def append(self, item: Any) -> None:
        self._target().append(item)

    def extend(self, items: Any) -> None:
        self._target().extend(items)


def _start_verdicts() -> set:
    """The pages and parts the process could not build while it learned the app as it started (``leave._UNKNOWN``):
    while it holds any, every lex.ui handler no build has shown is refused in the process."""
    from lex.lex_app.reflex.ui import leave

    return set(leave._UNKNOWN)


def _restore_start_verdicts(kept: set) -> None:
    """Put the start verdicts back as they were when the harness opened (:func:`_start_verdicts`). What a page that
    failed taught the process otherwise -- the handlers it had guarded, a raw page never retried -- stays, as in a
    process that keeps running."""
    from lex.lex_app.reflex.ui import leave

    leave._UNKNOWN.clear()
    leave._UNKNOWN.update(kept)


class Harness:
    """Reflex's own event processor, with a fake browser tab and a fake signed-in user.

    ``async with Harness(user="anna", grants=[(Ticket, "read")]) as h:`` then ``await (await
    h.send(State, "handler", code="X"))``.

    Each Harness is a new server process and a new browser tab: its tab has an id of its own (``token=``, a fresh one
    by default), every event carries it as Reflex's socket does (``self.tab_id`` and the router's client token are
    the same), and when the next Harness opens, everything the process kept for the last one's tabs -- runs, private
    values, workspace areas, review keys, followed runs, queue rows, kept table rows -- is forgotten, as when the
    person leaves (until then a link a handler handed out, a download, still answers). What this server decided about
    its own start -- a page or part that could not be built while it learned the app (a reconnect learns again),
    which refuses every lex.ui handler no build has shown -- ends with it: the next Harness starts as the process was
    before this one opened. One Harness is open at a time: opening a second while one is open raises. :meth:`tab`
    opens another tab on the same server, of the same person or another; :meth:`sign_in` signs another person in on
    a tab.
    """

    def __init__(self, *, user: str = "tester", grants: Any = (), params: dict | None = None,
                 api: Any = None, token: str | None = None, claims: dict | None = None):
        self.token = str(token) if token else _new_tab()
        self._session_args = (user, _grants(grants), dict(params or {}), api)
        #: The claims of the person's access token (``self.user.claims``), as the server verified them.
        self._claims = _claims(claims)
        self._sink = _Sink()
        self._opened = False
        self._url = "/"
        self._root: Harness = self
        self._tabs: list[Harness] = [self]
        self._processor: Any = None
        self.results: list = []
        self.outcomes: list = []

    def _record(self, items: list) -> "_TabRecord":
        return _TabRecord(items, lambda: self._sink.clear(self.token))

    @property
    def updates(self) -> list[dict]:
        """Each change this tab's browser was sent since the tab opened, in order: the fields it changes.

        This and :attr:`update_times`, :attr:`sent` and :attr:`events` are read from one record of the tab;
        ``.clear()`` on any of them forgets what the tab was sent so far, so the next read starts there.
        """
        return self._record([one.fields for one in self._sink.of(self.token) if one.fields])

    @property
    def update_times(self) -> list[float]:
        """When each of :attr:`updates` was sent: seconds since the harness opened."""
        return self._record([one.time for one in self._sink.of(self.token) if one.fields])

    @property
    def sent(self) -> list[Sent]:
        """Every update this tab's browser was sent since the tab opened -- changes and events alike -- in order."""
        return self._record(self._sink.of(self.token))

    @property
    def events(self) -> list:
        """The events the server told this tab's browser to run itself, in order: a navigation (``_redirect``), a
        script (``_call_script``), a download. Each is Reflex's ``Event``: ``.name`` and ``.payload``."""
        return self._record([event for one in self._sink.of(self.token) for event in one.events])

    @property
    def not_found(self) -> str:
        """The sentence of the first ``ui.NotFound`` a handler raised in this tab, else ``""``."""
        return next((o.message for o in self.outcomes if o.kind == "missing"), "")

    def tab(self, *, user: str | None = None, grants: Any = None, params: dict | None = None, api: Any = None,
            token: str | None = None, claims: dict | None = None) -> "Harness":
        """Another browser tab on this harness's server: of the same person by default, or of ``user``.

        ``two = h.tab()`` -- then ``await two.open_tab()`` and ``await two.send(...)`` as with ``h``. ``user``,
        ``grants``, ``params`` and ``api`` default to the harness's own (``grants=``/``params=``/``api=`` of another
        ``user`` default to none). Its events run as its person, in its tab; ``two.updates``, ``two.events``,
        ``two.results`` and ``two.outcomes`` are its own. It closes with the harness: do not ``async with`` it.
        """
        root = self._root
        if root._processor is None:
            raise RuntimeError("h.tab(): open the harness first (async with ui.testing.Harness(...) as h)")
        own_user, own_grants, own_params, own_api = root._session_args
        other = user is not None and user != own_user
        tab = Harness.__new__(Harness)
        tab.token = str(token) if token else _new_tab()
        if any(one.token == tab.token for one in root._tabs):
            raise ValueError(f"h.tab(token={tab.token!r}): the harness has a tab of that id already")
        tab._session_args = (user if user is not None else own_user,
                             _grants(grants) if grants is not None else [] if other else own_grants,
                             dict(params) if params is not None else {} if other else own_params,
                             api if api is not None else None if other else own_api)
        if isinstance(tab._session_args[3], LexViews):
            tab._session_args[3].acting_for = tab._session_args[0]
        tab._sink, tab._processor, tab._root, tab._tabs = root._sink, root._processor, root, root._tabs
        tab._opened, tab._url, tab.results, tab.outcomes = False, "/", [], []
        tab._claims = _claims(claims) if claims is not None else {} if other else dict(root._claims)
        root._tabs.append(tab)
        return tab

    def sign_in(self, user: str, *, grants: Any = (), params: dict | None = None, api: Any = None,
                claims: dict | None = None) -> None:
        """Another person signs in on this tab: its next events are ``user``'s, with ``grants``, ``params``,
        ``api`` and ``claims`` (none by default). The tab keeps its id, as a browser tab does across a sign-in; what
        the server does when a tab changes hands is what the test then sees."""
        if isinstance(api, LexViews):
            api.acting_for = user
        self._session_args = (user, _grants(grants), dict(params or {}), api)
        self._claims = _claims(claims)

    def _tab_of(self, token: str) -> "Harness":
        return next((one for one in self._root._tabs if one.token == token), self._root)

    def _session(self, state: Any) -> context.Session:
        """The session of the tab ``state``'s event came from: its person, grants, page parameters and API."""
        from lex.lex_app.reflex.ui import workcopy

        try:
            token = str(workcopy.raw(state).router.session.client_token or "")
        except Exception:  # noqa: BLE001 - a state without router data: the event's tab
            token = ""
        tab = self._tab_of(token or _event_tab())
        user, grants, params, api = tab._session_args
        params = {**_url_params(tab._url), **params}       # the page's address, as a browser's router reads it
        claims = dict(getattr(tab, "_claims", None) or {})

        async def access_token() -> str:
            return "test-token"

        async def permissions() -> list:
            return list(grants)

        async def token_claims() -> dict:
            return dict(claims)

        views = api if isinstance(api, LexViews) else None
        stand_in = None if views is not None else api if api is not None else _NoApi()
        return context.Session(user=context.User(id=user, name=user, username=user, email=f"{user}@example.test"),
                               params=context.Params(params), token=access_token, permissions=permissions,
                               api=stand_in, api_client=views, tab=tab.token, claims=token_claims)

    def _user_of(self, state: Any) -> str:
        return self._session(state).user.id

    async def __aenter__(self) -> "Harness":
        global _OPEN
        from reflex_base.event.processor import BaseStateEventProcessor
        from reflex_base.registry import RegistrationContext

        if self._root is not self:
            raise TypeError("h.tab() opens and closes with its harness: use it without async with")
        if _OPEN is not None:
            raise RuntimeError(
                f"ui.testing: a Harness is open already (user {_OPEN._session_args[0]!r}); one is open at a time, "
                "since it stands for the whole server. For another tab -- of the same person or another -- use "
                "h.tab(user=...) on the open one; for a new server, open the next Harness after this one closed.")
        _OPEN = self
        try:
            user, grants, params, api = self._session_args
            from lex.lex_app.reflex.ui import forms, state, tabs

            # A new browser and a new server: what the server process remembers per tab starts empty too -- every
            # tab of the harnesses before this one is forgotten, as when its person left (runs stop and write nothing).
            for token in list(_CLOSED):
                tabs.forget_tab(token)
            _CLOSED.clear()
            self._started = _start_verdicts()       # put back when it closes: this server's start is its own
            state._FRAME_DECIDED.clear()
            state._FRAME_DECIDING.clear()
            forms._SEARCHED.clear()
            forms._SEARCHING.clear()

            if isinstance(api, LexViews):
                api.acting_for = user               # the API acts as the client's user: the same one, or refused

            async def resolve(state: Any) -> context.Session:
                return self._session(state)

            self._previous = (context.set_resolver(resolve), results.RECORDER, handlers.OUTCOMES,
                              context.set_user_id_of(self._user_of))
            results.RECORDER = _ByTab(self, "results")
            handlers.OUTCOMES = _ByTab(self, "outcomes")
            self._fork, self._forked_from = _registry_with_app()
            self._registry = RegistrationContext.set(self._fork)
            self._processor = BaseStateEventProcessor()
            self._running = self._processor.configure(event_namespace=self._sink)
            await self._running.__aenter__()
        except BaseException:
            self._close()
            raise
        return self

    async def __aexit__(self, *exc: Any) -> None:
        try:
            await self._running.__aexit__(*exc)
        finally:
            self._close()

    def _close(self) -> None:
        """Put back what the harness replaced, stop its pools and forget everything kept for its tabs."""
        global _OPEN
        from reflex_base.registry import RegistrationContext

        try:
            if hasattr(self, "_registry"):
                RegistrationContext.reset(self._registry)
                if self._forked_from is not None:
                    _keep_registered(self._fork, self._forked_from)
            if hasattr(self, "_previous"):
                resolver, recorder, outcomes, user_id_of = self._previous
                context.set_resolver(resolver)
                context.set_user_id_of(user_id_of)
                results.RECORDER = recorder
                handlers.OUTCOMES = outcomes
            pools.shutdown()
            if hasattr(self, "_started"):
                _restore_start_verdicts(self._started)
            # Forgotten when the next Harness opens, not now: a link the run handed out (a download) still answers
            # for the test that holds it, as it would while the person's tab is open.
            _CLOSED.extend(one.token for one in self._tabs)
        finally:
            self._processor = None
            if _OPEN is self:
                _OPEN = None

    async def _state(self, state_cls: Any) -> Any:
        from reflex.istate.manager.token import BaseStateToken

        manager = self._processor._root_context.state_manager
        root = (await manager.get_state(BaseStateToken(ident=self.token, cls=state_cls)))._get_root_state()
        return await root.get_state(state_cls)

    async def send(self, state_cls: Any, handler: str, *, _router_data: dict | None = None,
                   **arguments: Any) -> Any:
        """Send one event, as the browser would; returns a future that resolves when it has run.

        The arguments travel as a browser sends them, through JSON: a date arrives as its ISO text, a Decimal as a
        number, a dict's keys as text; a value no browser can send raises ``TypeError``. The event carries the
        tab's page (the last :meth:`open_tab` or :meth:`navigate`) and its id, as Reflex's socket adds them.
        """
        from reflex_base.event import Event

        name = f"{state_cls.get_full_name()}.{handler}"
        router = _tab_router_data(self._url, self.token)
        router.update(_router_data or {})
        future = await self._processor.enqueue(self.token, Event(name=name, router_data=router,
                                                                 payload=_as_browser_sends(name, arguments)))
        return _Watched(future, self._processor, name)

    async def fields(self, state_cls: Any) -> dict:
        """The state's own fields and the status fields (of a ``ui.State``), as they stand."""
        from lex.lex_app.reflex.ui import workcopy

        state = await self._state(state_cls)
        values = workcopy.snapshot(state)
        for name in ("ui_running", "ui_failed", "ui_progress", "ui_progress_message", "ui_visit", "ui_error",
                     "ui_invalid", "ui_step", "ui_done", "ui_refused", "ui_asking", "ui_asking_ticks", "ui_missing",
                     "ui_uploads", "ui_sent"):
            try:
                values[name] = workcopy._plain(getattr(state, name))
            except AttributeError:          # a state of lex.ui's own parts (a review's): it has its fields only
                continue
        return values

    async def open_tab(self, url: str = "/") -> None:
        """Connect the tab on ``url`` as a browser would, and forget the whole-state sync of a new tab.

        ``run`` calls it before seeding ``fields=``: the seed is what the browser already shows,
        so the updates recorded afterwards are only what the handler sent.
        """
        import reflex as rx

        self._url = url
        await (await self.send(rx.State, "hydrate", _router_data=_router_data(url)))
        await (await self.send(rx.State, "set_is_hydrated", _router_data=_router_data(url), value=True))
        self._opened = True
        self._sink.clear(self.token)

    async def navigate(self, url: str) -> None:
        """The browser is now on ``url`` (a path, with a query string or not); no page load runs."""
        import reflex as rx

        if not self._opened:
            await self.open_tab(url)
            return
        self._url = url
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

    async def search(self, handler: Any, key: str, text: str, *, values: dict | None = None) -> list[dict]:
        """The user types ``text`` into the searched field ``key`` of the form ``handler`` receives.

        Returns the matches the browser is offered (``{"value", "label"}``), after the field's
        ``@ui.rows`` handler ran as the user. The form must be declared (its page built), as when
        lex-app starts.

        A rows handler that takes ``values`` gets what the form holds, as the browser sends it with each search: the
        choices and boxes up to this field. ``values={"region": "north"}`` is what the person chose in them; without
        it, what :meth:`fill` last gave the form on this tab (its choices and boxes), else nothing chosen. A field
        the browser does not send with the search (a text box, a field after this one) given in ``values=`` is a
        ``ValueError``: no browser sends it.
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
        arguments: dict = {"field": field, "text": text}
        found = forms._SEARCHES[field]
        if takes_values(found.source):
            sent = _held_fields(forms._RECEIVES.get(found.receives), key)
            if values is not None:
                stray = sorted(str(name) for name in values if str(name) not in sent)
                if stray:
                    raise ValueError(f"ui.testing: search({key!r}, values=) names {stray[0]!r}, which the browser does "
                                     f"not send with the search: it sends the choices and boxes up to {key!r} "
                                     f"({', '.join(sent) or 'none'}).")
                given = dict(values)
            else:
                filled = getattr(self, "_filled", {}).get(forms.ident(handler), {})
                given = {name: one for name, one in filled.items() if name in sent}
            # As the page sends it: every choice and box up to the field, as it holds it (empty when none is chosen).
            arguments["values"] = {name: given.get(name, empty) for name, empty in sent.items()}
        elif values is not None:
            raise ValueError(f"ui.testing: search({key!r}, values=): its rows handler takes no `values`, so the "
                             "browser sends none with the search. Give the handler `values` to narrow by the form.")
        await (await self.send(State, "ui_search", **arguments)).wait_all()
        return [dict(one) for one in dict((await self._state(State)).ui_matches).get(field, [])]

    async def fill(self, handler: Any, values: dict, *, start: bool = False) -> None:
        """The person has filled the live form ``handler`` receives (a field's ``on_change=``, ``ui.form(missing=True)``)
        so that it holds ``values``: what the page sends 300 ms after their last change, ``{"key": "text", ...}`` as
        the form holds it. ``start=True`` is what the page sends as the form appears: the baseline, which runs no
        handler. Returns once every ``on_change=`` handler it started has run. The form's page must be built first,
        as when lex-app starts.
        """
        from lex.lex_app.reflex.ui import forms
        from lex.lex_app.reflex.ui.state import State

        form = forms.ident(handler)
        if form not in forms._LIVE:
            raise ValueError(f"{form} receives no live form: a live form has a field with on_change= or "
                             "ui.form(missing=True), and its page is built first")
        if not self._opened:
            await self.open_tab()
        self._filled = {**getattr(self, "_filled", {}), form: dict(values)}     # what the form holds, for search()
        await (await self.send(State, "ui_form_live", form=form, values=dict(values), start=bool(start))).wait_all()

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
    #: The events the browser was told to run itself (a navigation, a script), as ``Harness.events``.
    events: list = dataclasses.field(default_factory=list)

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
        fields: dict | None = None, api: Any = None, claims: dict | None = None, **arguments: Any) -> Result:
    """Run one handler to completion, in a fresh browser tab, and report what it did.

    ``grants`` are ``(Model, "read")`` pairs or ``"app_label.Model:scope"`` strings. ``fields``
    seeds the state. ``api`` is the stand-in ``self.api`` returns; a handler that uses
    ``self.api`` needs one. ``claims`` are the person's access-token claims (``self.user.claims``,
    ``.roles``, ``.auth_time``). The arguments reach the handler as a browser sends them (through
    JSON); the run ends when the handler and every handler it handed on have run.
    """

    async def scenario() -> Result:
        async with Harness(user=user, grants=grants, params=params, api=api, claims=claims) as harness:
            await harness.open_tab()
            if fields:
                await harness.set_fields(state_cls, **fields)
            future = await harness.send(state_cls, handler, **arguments)
            # The handler and every handler it handed on (a handler's own failure is in the outcomes).
            await future.wait_all()
            return Result(fields=await harness.fields(state_cls), updates=list(harness.updates),
                          update_times=list(harness.update_times), results=list(harness.results),
                          outcomes=list(harness.outcomes), events=list(harness.events))

    return asyncio.run(scenario())


def search(handler: Any, key: str, text: str, *, user: str = "tester", grants: Any = (),
           params: dict | None = None, api: Any = None, values: dict | None = None) -> list[dict]:
    """The matches a searched field offers when the user types ``text``: ``[{"value", "label"}]``.

    ``ui.testing.search(OrdersState.create, "customer", "acm")`` -- the form whose ``submit=`` is
    ``OrdersState.create`` has ``ui.field("customer", options=OrdersState.customers)``. Its rows
    handler runs as ``user`` with ``grants`` and the page's ``params``, as when the user types. The
    form's page must be built first (as when lex-app starts). ``values={"region": "north"}``: what the form's
    choices and boxes before the field hold, for a rows handler that takes ``values`` (``Harness.search``). For
    several steps in one test, use ``Harness.search``.
    """

    async def scenario() -> list[dict]:
        async with Harness(user=user, grants=grants, params=params, api=api) as harness:
            return await harness.search(handler, key, text, values=values)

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
            sent = _as_browser_sends(f"ui.testing.rows({handler.fn.__ui_key__})", {"view": view, "key": key})
            try:
                got = await rows_mod.read(handler, owner, search=search, view=sent["view"], key=sent["key"])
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
