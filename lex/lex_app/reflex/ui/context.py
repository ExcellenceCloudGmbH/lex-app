"""One handler invocation: who is acting, the page's parameters, and lex-app's API as the user."""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextvars
import dataclasses
from typing import Any, Awaitable, Callable, Mapping, Sequence
from urllib.parse import parse_qs, urlsplit

from lex.lex_app.reflex.ui import guard, workcopy

#: How long a body waits for the event loop to answer (an API call, a grant lookup).
LOOP_TIMEOUT_SECONDS = 60.0

#: The body's helpers on ``self`` (``ui.State``). A field, method or computed var of a ``ui.State``
#: may not take these names, nor may a page route's dynamic argument (Reflex makes it a field of
#: every state, which it reads before the helper).
RESERVED = ("user", "api", "params", "can", "state", "tab_id", "progress", "workspace", "dialog_name")

#: lex.ui's handler decorators, as ``ui.<name>``: a public method of a ``ui.State`` that carries one of them is a
#: lex.ui handler. Any other public method is one Reflex lets the browser call, which ``lex reflex check`` reports;
#: the check reads this list, so a new kind of handler is added here, beside the decorators' own modules
#: (``handlers``: action, job, load, custom; ``rows``; ``queues``).
HANDLER_DECORATORS = ("action", "job", "load", "rows", "custom", "queue")


@dataclasses.dataclass(frozen=True)
class User:
    """The signed-in user."""

    id: str = ""
    name: str = ""
    username: str = ""
    email: str = ""
    #: The permissions read for a project's rule or frame function, which run outside a handler body.
    _permissions: tuple | None = dataclasses.field(default=None, compare=False, repr=False)
    #: The token's claims read for a rule or a frame function, as (name, value) pairs.
    _claims: tuple | None = dataclasses.field(default=None, compare=False, repr=False)

    @property
    def permissions(self) -> list:
        """The user's Keycloak permissions, as Keycloak lists them (``{"rsname": ..., "scopes": [...]}``).

        For a project's own logic that takes the permission list; to ask about one model, use
        ``self.can(Model, "read")``. Inside a handler body, a ``@ui.rule``, a function of the user
        given to ``ui.frame`` and ``ui.frame(opened=)``.
        """
        if self._permissions is not None:
            return list(self._permissions)
        inv = active()
        if inv is None:
            raise RuntimeError("self.user.permissions only works inside a lex.ui handler body, a @ui.rule "
                               "or a function lex-app's frame calls")
        return list(inv.on_loop(inv.session.permissions()))

    @property
    def claims(self) -> dict:
        """The claims of the sign-in's access token, as the identity provider signed them: a copy, ``{}`` when the
        token cannot be verified (or nobody is signed in).

        The token is the one the server holds for the sign-in, never one a browser sends, verified with the
        identity provider's keys. Inside a handler body, a ``@ui.rule`` and a function of the user lex-app's frame
        calls. For the two read most, see :attr:`roles` and :attr:`auth_time`.
        """
        import copy

        if self._claims is not None:
            return copy.deepcopy(dict(self._claims))
        inv = active()
        if inv is None:
            raise RuntimeError("self.user.claims only works inside a lex.ui handler body, a @ui.rule "
                               "or a function lex-app's frame calls")
        claims = getattr(inv.session, "claims", None)
        return copy.deepcopy(dict(inv.on_loop(claims()))) if claims is not None else {}

    @property
    def roles(self) -> list:
        """The user's roles in the token: the realm's (``realm_access``) and this app's client's
        (``resource_access[<client>]``), each once, in that order."""
        return token_roles(self.claims)

    @property
    def auth_time(self) -> Any:
        """When the user signed in (the token's ``auth_time``), as a UTC ``datetime``; ``None`` without it."""
        import datetime

        value = self.claims.get("auth_time")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        try:
            return datetime.datetime.fromtimestamp(value, tz=datetime.timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None

    @classmethod
    def from_profile(cls, profile: Mapping[str, Any]) -> "User":
        return cls(id=str(profile.get("sub") or ""), name=str(profile.get("name") or ""),
                   username=str(profile.get("preferred_username") or ""), email=str(profile.get("email") or ""))


def token_roles(claims: Mapping[str, Any]) -> list:
    """The realm's roles, then this app's client's roles, of a token's claims (``realm_access``, ``resource_access``)."""
    try:
        from oauth2_authcodeflow.conf import settings    # the client lex-app signs in as (OIDC_RP_CLIENT_ID)
    except Exception:  # noqa: BLE001 - no sign-in library: the realm's roles only
        settings = None
    found: list[str] = []

    def add(roles: Any) -> None:
        for one in roles if isinstance(roles, (list, tuple)) else ():
            if isinstance(one, str) and one not in found:
                found.append(one)

    realm = claims.get("realm_access")
    add(realm.get("roles") if isinstance(realm, Mapping) else None)
    client = str(getattr(settings, "OIDC_RP_CLIENT_ID", "") or "")
    access = claims.get("resource_access")
    mine = access.get(client) if isinstance(access, Mapping) and client else None
    add(mine.get("roles") if isinstance(mine, Mapping) else None)
    return found


async def with_permissions(session: "Session") -> User:
    """The session's user, carrying its permissions and its token's claims, for code that runs outside a handler body.

    Rules and the frame's functions of the user run on worker threads, where no handler body is
    active; their ``user.permissions`` and ``user.claims`` are read here first, on the event loop (cached per token).
    """
    claims = await session.claims() if session.claims is not None else {}
    return dataclasses.replace(session.user, _permissions=tuple(await session.permissions()),
                               _claims=tuple(dict(claims).items()))


class Params:
    """The page's route and query values: ``params.key``, ``params["key"]`` or ``params.get("w")``."""

    def __init__(self, values: Mapping[str, Any]):
        self._values = dict(values)

    def get(self, name: str, default: Any = None) -> Any:
        return self._values.get(name, default)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        try:
            return self._values[name]
        except KeyError:
            raise AttributeError(f"the page has no parameter {name!r}; use params.get({name!r}) for an optional one") from None

    def __getitem__(self, name: str) -> Any:
        try:
            return self._values[name]
        except KeyError:
            raise KeyError(f"the page has no parameter {name!r}; use params.get({name!r}) for an optional one") from None

    def __contains__(self, name: str) -> bool:
        return name in self._values


@dataclasses.dataclass
class Session:
    """Who is acting, resolved on the event loop before a handler body runs."""

    user: User
    params: Params
    token: Callable[[], Awaitable[str]]
    permissions: Callable[[], Awaitable[list]]
    #: A stand-in for ``self.api`` (tests); ``None`` = lex-app's API with the user's token.
    api: Any = None
    #: An httpx-style async client for ``LexApi`` (tests).
    api_client: Any = None
    #: The browser tab the event came from (Reflex's client token): ``self.tab_id``.
    tab: str = ""
    #: The answers of the project's rules (``@ui.rule``) in this event: each is asked once.
    rules: dict = dataclasses.field(default_factory=dict)
    #: The claims of the sign-in's access token, verified on the server (``self.user.claims``); ``None``: none.
    claims: Callable[[], Awaitable[dict]] | None = None
    #: The person the tab views the app as (``ui.view_as``), set by lex.ui before a handler runs; ``None``: the
    #: signed-in person. It decides nothing: ``user``, its token and its permissions do.
    acting: Any = None
    #: Whether writes are allowed while viewing as someone (``ui.view_as(writes=True)``).
    viewing_writes: bool = False
    #: A view record found in a process that declares no ``ui.view_as``: its writes are refused (M-r1-1).
    viewing_record: bool = False


def _params_of(state: Any) -> Params:
    values: dict[str, Any] = {}
    try:
        for name, found in parse_qs(urlsplit(str(state.router.url)).query).items():
            values[name] = found[0] if len(found) == 1 else found
    except Exception:  # noqa: BLE001 - a state without router data has no parameters
        pass
    try:
        values.update(dict(state.router.page.params))
    except Exception:  # noqa: BLE001
        pass
    return Params(values)


async def _default_resolve(state: Any) -> Session:
    from lex.lex_app.reflex import auth, session

    target = workcopy.raw(state)
    digest = session.binding_digest(target)

    async def token() -> str:
        return await session.access_token_of(digest)

    async def permissions() -> list:
        return await auth.permissions_of(await token())

    async def claims() -> dict:
        return await auth.claims_of(await token())

    try:
        tab = str(target.router.session.client_token or "")
    except Exception:  # noqa: BLE001 - a state without router data comes from no tab
        tab = ""
    return Session(user=User.from_profile(session.profile(target)), params=_params_of(target),
                   token=token, permissions=permissions, tab=tab, claims=claims)


_resolver: Callable[[Any], Awaitable[Session]] = _default_resolve


def set_resolver(fn: Callable[[Any], Awaitable[Session]] | None) -> Callable[[Any], Awaitable[Session]]:
    """Replace how a session is resolved (tests); ``None`` restores lex-app's own. Returns the previous."""
    global _resolver
    previous = _resolver
    _resolver = fn or _default_resolve
    return previous


async def resolve(state: Any) -> Session:
    return await _resolver(state)


def _profile_user_id(state: Any) -> str:
    from lex.lex_app.reflex import session

    return User.from_profile(session.profile(workcopy.raw(state))).id


_user_id_of: Callable[[Any], str] = _profile_user_id


def set_user_id_of(fn: Callable[[Any], str] | None) -> Callable[[Any], str]:
    """Replace how the signed-in user's id is found without waiting (tests); returns the previous."""
    global _user_id_of
    previous = _user_id_of
    _user_id_of = fn or _profile_user_id
    return previous


def user_id_of(state: Any) -> str:
    """The id of the user signed in on ``state``'s tab, found at once (a private value is bound to it)."""
    try:
        return str(_user_id_of(state) or "")
    except Exception:  # noqa: BLE001 - nobody known: bound to nobody, so it matches no signed-in user
        return ""


@dataclasses.dataclass
class Invocation:
    """One run of one handler."""

    handler: str
    kind: str                       # "action", "job" or "load"
    session: Session
    loop: asyncio.AbstractEventLoop
    live: Any                       # the live state (action) or the background proxy (load, job)
    orm: bool = False
    drafts: dict = dataclasses.field(default_factory=dict)   # state class -> Draft (load, job)
    saved: dict = dataclasses.field(default_factory=dict)    # live state object id -> (state, snapshot) (action)
    operation: Any = None           # the claim holder of a run: a job's Operation
    areas: dict = dataclasses.field(default_factory=dict)    # workspace name -> the area a job pinned
    dialog: str = ""                # the name= of the ui.dialog it runs for, from the server: self.dialog_name (G88)

    def on_loop(self, coro: Awaitable[Any]) -> Any:
        """Run ``coro`` on the event loop from the body's thread and wait for it."""
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self.loop:
            if hasattr(coro, "close"):
                coro.close()
            raise RuntimeError("on_loop is for a handler body's worker thread; code already on the "
                               "event loop should await the coroutine instead")
        future = asyncio.run_coroutine_threadsafe(coro, self.loop)
        try:
            return future.result(LOOP_TIMEOUT_SECONDS)
        except concurrent.futures.TimeoutError:
            future.cancel()
            raise

    def can(self, target: Any, scope: str = "read") -> bool:
        """Whether Keycloak grants the user ``scope`` on ``target`` (model-wide)."""
        return guard.granted((guard.Requirement(target, scope),), self.on_loop(self.session.permissions()))

    def state_of(self, state_cls: Any) -> Any:
        """Another state of the same user: live in an action, a working copy in a load or job."""
        if self.kind == "action":
            other = self.on_loop(self.live.get_state(state_cls))
            self.saved.setdefault(id(other), (other, workcopy.snapshot(other)))
            return other
        if state_cls not in self.drafts:
            if self.kind == "rows":
                from lex.lex_app.reflex.ui.rows import ReadOnly

                self.drafts[state_cls] = ReadOnly(state_cls, self.on_loop(self._snapshot_of(state_cls)))
            else:
                self.drafts[state_cls] = self.on_loop(self._draft_of(state_cls))
        return self.drafts[state_cls]

    async def _snapshot_of(self, state_cls: Any) -> dict:
        """A rows handler's read of another state of the user: a table's event already holds the user's lock; a
        searched choice's search runs in the background (``State.ui_search_run``) and takes it for the read."""
        from reflex.istate.proxy import StateProxy

        if isinstance(self.live, StateProxy) and not self.live._is_mutable():
            async with self.live:
                return workcopy.snapshot(await self.live.get_state(state_cls))
        return workcopy.snapshot(await self.live.get_state(state_cls))

    async def _draft_of(self, state_cls: Any) -> workcopy.Draft:
        async with self.live:
            other = await self.live.get_state(state_cls)
            if self.kind == "job":                # a leave's reset of it waits for the job's end
                from lex.lex_app.reflex.ui.state import State

                base = await self.live.get_state(State)
                from lex.lex_app.reflex.ui import runs

                base._ui_drafting = [*base._ui_drafting, runs.held(state_cls.get_full_name())]
            return workcopy.Draft(state_cls, workcopy.snapshot(other))


_CURRENT: contextvars.ContextVar[Invocation] = contextvars.ContextVar("lex_ui_invocation")


def enter(inv: Invocation) -> contextvars.Token:
    return _CURRENT.set(inv)


def leave(token: contextvars.Token) -> None:
    _CURRENT.reset(token)


def active() -> Invocation | None:
    """The invocation whose body runs on this thread, or ``None`` outside a handler body."""
    return _CURRENT.get(None)


def current() -> Invocation:
    try:
        return _CURRENT.get()
    except LookupError:
        raise RuntimeError("self.user, self.api, self.params, self.can and self.state only work "
                           "inside a lex.ui handler (@ui.load, @ui.action, @ui.job)") from None


class Rows(list):
    """Rows of a model, with the total ``count`` across all pages."""

    count: int = 0


#: The most rows ``self.api.all()`` reads: a ``@ui.rows`` handler holds them all in memory.
ALL_LIMIT = 10_000
#: How many rows ``self.api.all()`` asks lex-app's API for at once.
ALL_PAGE = 1000


def record_keys(model: Any) -> tuple[str, ...]:
    """The names a record's key comes back under from ``list``/``all`` whatever ``fields=`` names: ``id`` (lex-app's
    API key) and the model's own primary key's name. A stand-in for ``self.api`` keeps them too (batch S, S4)."""
    own = getattr(getattr(model, "_meta", None), "pk", None)
    return ("id", "pk", *((own.name,) if own is not None else ()))


class Api:
    """lex-app's API as the signed-in user, for a handler body (synchronous)."""

    def __init__(self, inv: Invocation):
        self._inv = inv

    def _call(self, method: str, *args: Any, **kwargs: Any) -> Any:
        async def call() -> Any:
            from lex.lex_app.reflex.data import LexApi

            api = LexApi(await self._inv.session.token(), client=self._inv.session.api_client)
            return await getattr(api, method)(*args, **kwargs)

        return self._inv.on_loop(call())

    def list(self, model: Any, *, filters: Mapping[str, Any] | None = None, search: str | None = None,
             ordering: str | None = None, page: int = 1, per_page: int = 25,
             fields: Sequence[str] | None = None) -> Rows:
        """One page of a model's records, as plain rows with ``.count``.

        ``search=`` matches the first plain text field the model itself declares (never the
        ``created_by`` audit field every LexModel inherits); ``filters={"<field>__icontains": text}``
        searches another field. ``fields=`` keeps those fields of each row (a foreign key with its related record's
        name), and always the record's key (``id``), which a table over the rows needs. ``page`` and ``per_page`` are
        1 or more; a filter named like one of the
        list's own parameters (``page``, ``perPage``, ``ordering``, ``as_of``, ``serializer``...) is
        refused with a ``ValueError``: the API would take it as that parameter, not as a filter.
        """
        from lex.lex_app.reflex.data import _default_search_field, is_control, scope_params, wire_value

        own = [key for key in (filters or {}) if is_control(key)]
        if own:
            raise ValueError(f"self.api.list(filters=...): {own[0]!r} is one of lex-app's own list parameters, not a "
                             f"filter; the page, the page size and the order are page=, per_page= and ordering=")
        params = scope_params(filters or {})
        if search:
            field = _default_search_field(model) if not isinstance(model, str) else ""
            if not field:
                name = getattr(model, "__name__", model)
                raise ValueError(f"{name} declares no text field to search (lex-app's own created_by and edited_by "
                                 f"are not searched); pass filters={{'<field>__icontains': text}} instead of search=")
            params.append((f"{field}__icontains", str(search)))
        data = self._call("list", model, page=page, per_page=per_page, ordering=ordering, params=params)
        # A foreign key asked for keeps its related record's name beside it (`<fk>__short_description`); the record's
        # key always comes back, named or not: a table over the rows is keyed by it (batch S, S4).
        wanted = None if fields is None else {*fields, *(f"{name}__short_description" for name in fields),
                                              *record_keys(model)}
        rows = Rows({name: wire_value(value) for name, value in row.items() if wanted is None or name in wanted}
                    for row in data["results"])
        rows.count = int(data["count"])
        return rows

    def all(self, model: Any, *, filters: Mapping[str, Any] | None = None, search: str | None = None,
            ordering: str | None = None, fields: Sequence[str] | None = None) -> Rows:
        """Every record of a model the user may read, as plain rows: for a ``@ui.rows`` handler.

        Reads page after page in a stable order (``ordering``, then the key). The pages are read one
        after another, not at one moment: a record created or deleted meanwhile can shift a page, so a
        row may then be read twice or missed (a table over it shows it on the next read). More than
        :data:`ALL_LIMIT` rows is refused in words, asking the user to narrow them: ``filters=`` is how a
        handler reads fewer. A table over the handler then searches, filters by date, exports and
        totals every row; it reads them once, and turns pages, sorts and filters among them in the
        server's memory until it is refreshed (``ui.refresh``) or the page opens again::

            @ui.rows
            def orders(self):
                return self.api.all(Order, filters={"region": self.params.key})
        """
        from lex.lex_app.reflex.ui import results

        key = "id" if isinstance(model, str) else model._meta.pk.name
        order = ordering or ""
        if order.lstrip("-") not in (key, "pk"):
            order = f"{order},{key}" if order else key
        rows = Rows()
        page = 1
        while True:
            got = self.list(model, filters=filters, search=search, ordering=order, page=page, per_page=ALL_PAGE,
                            fields=fields)
            if page == 1 and got.count > ALL_LIMIT:
                name = model if isinstance(model, str) else str(model._meta.verbose_name_plural)
                raise results.Refuse(results.message(
                    "lex.ui.api.too_many", "There are {count} {what} here, more than can be shown at once "
                    "({limit}). Narrow them down first.", count=f"{got.count:,}", what=name, limit=f"{ALL_LIMIT:,}"))
            rows.extend(got)
            if not got or len(rows) >= got.count or len(got) < ALL_PAGE:
                break
            page += 1
        rows.count = len(rows)
        return rows

    def get(self, model: Any, pk: Any) -> dict:
        return self._call("get", model, pk)

    def _writes(self) -> None:
        """A write while viewing as someone (``ui.view_as``) is refused, unless the project allows writes."""
        from lex.lex_app.reflex.ui import viewing

        viewing.refuse_write(self._inv)

    def create(self, model: Any, data: Mapping[str, Any]) -> dict:
        self._writes()
        return self._call("create", model, data)

    def update(self, model: Any, pk: Any, data: Mapping[str, Any]) -> dict:
        self._writes()
        return self._call("update", model, pk, data)

    def delete(self, model: Any, pk: Any) -> None:
        self._writes()
        return self._call("delete", model, pk)

    def calculate(self, model: Any, pk: Any) -> dict:
        """Start a calculation record's run, as the Calculate button does; answers the record, ``IN_PROGRESS``.

        Prefer it to ``update(Model, pk, {"calculate": "true"})``, which starts the run under an id
        the grid's log button does not find.
        """
        self._writes()
        return self._call("calculate", model, pk)

    def file(self, model: Any, pk: Any, field: str) -> dict:
        """A record's file, downloaded as the user: ``{"data": bytes}``, or ``{"url": ...}`` from a storage that serves it."""
        return self._call("file", model, pk, field)

    def log(self, model: Any, pk: Any) -> list[str]:
        """The log of a calculation record's newest run, one Markdown text per entry (``[]`` before one is stored)."""
        return self._call("log", model, pk)


def api_of(inv: Invocation) -> Any:
    """``self.api``: the session's stand-in when it has one, else lex-app's API."""
    if inv.session.api is None:
        return Api(inv)
    from lex.lex_app.reflex.ui import viewing

    if viewing._DECLARED is not None:           # views may be: a stand-in's writes are refused while viewing too
        return viewing._ReadOnlyApi(inv.session.api, inv)
    return inv.session.api
