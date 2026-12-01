"""Sign-in for Reflex dashboards without Reflex Enterprise: the Django hand-off (decisions E2-E11).

A Reflex dashboard never runs an OpenID Connect flow and never holds a Keycloak token in the
browser. It borrows the user's lex-app sign-in through the dashboard hand-off that Streamlit's
proxy uses in hand-off mode, with its own audience, ``reflex``
(:mod:`lex.authentication.dashboards`)::

    page event, no binding  ->  /auth/start  ->  <app>/oidc/handoff?aud=reflex  ->  /auth/handoff
                                (a nonce)        (a single-use code)               (redeem, cookie)

Django mints the code for the browser's active sign-in; the backend redeems it in-process --
same image, same database -- into a ``DashboardBinding`` and keeps only its opaque handle, in an
HttpOnly cookie (``lex_rdash``; ``__Host-lex_rdash`` over https). Everything that knows the user
stays in Django: ``broker.access_token`` refreshes once per sign-in for every holder of it, and a
sign-out or a back-channel logout ends the sign-in, so the binding stops answering.

Three pieces put that into Reflex:

* :func:`transformer` -- an ASGI layer outermost on the backend. It answers the hand-off routes
  (``/auth/start``, ``/auth/handoff``, ``/auth/logout``, ``/auth/blocked``) -- each answer with its
  own security headers (:func:`_secured`), since no layer inside it sees them -- and on the event
  socket (``/_event``) it removes every cookie and adds ``X-Lex-Binding``: the SHA-256 of the
  handle, the form the database stores it in. Reflex copies the socket's request headers into
  state and sends them to the browser, so a cookie on that socket would be readable by page
  scripts; the digest is useless outside the server -- a browser cannot set a header on a
  WebSocket, and a digest presented as a cookie is hashed again and matches nothing. An upload
  (``/_upload``) is guarded the same way and notes whose binding sent it, so that a file reaches a
  tab only from the person signed in on it (:func:`upload_sent_by`).
* :class:`LexSessionMiddleware` -- before every event, the binding's standing, read off the event
  loop and cached per process for :data:`CHECK_SECONDS` (at most :data:`STANDINGS_LIMIT` of
  them; a handle that names no binding is never kept). An anonymous session -- no binding, or
  one whose sign-in ended -- is sent through the hand-off, by a full page load (``rx.redirect``
  would route a same-host URL inside the frontend and never reach the backend); none of its
  events runs, Reflex's own included, so no state reaches it at all. A signed-in event of another
  person than the one the tab's states were filled for starts the tab's whole state tree over
  first (``ui.tabs.hand_over``).
* :func:`identity` -- the user as RFDS sees it (``rfds.auth.set_identity_resolver``), read from
  that cache, so ``can()``, the navigation and ``PolicyMiddleware`` work as before.

The access token for lex-app's API comes from :func:`access_token`, only when a handler asks.
"""

from __future__ import annotations

import asyncio
import collections
import dataclasses
import html
import json
import logging
import os
import re
import secrets
import threading
import time
import weakref
from typing import Any, Mapping
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from lex.authentication.dashboards import cookies as dash_cookies
from lex.authentication.dashboards import sites

logger = logging.getLogger(__name__)

#: The hand-off audience of a Reflex dashboard.
AUD = "reflex"

#: The binding's handle (``__Host-`` only over https; see ``dash_cookies.cookie_name``). Not
#: Streamlit's ``lex_dash``: both run on ``localhost`` in development, and cookies ignore ports.
HANDLE_COOKIE = "__Host-lex_rdash"
#: The hand-off nonces in flight.
NONCE_COOKIE = "__Host-lex_rdash_hs"

#: The header the socket guard adds: the SHA-256 of the handle.
BINDING_HEADER = "x-lex-binding"

START_PATH = "/auth/start"
HANDOFF_PATH = "/auth/handoff"
LOGOUT_PATH = "/auth/logout"
BLOCKED_PATH = "/auth/blocked"

#: How long a binding's standing is trusted before the database is asked again. A sign-out
#: elsewhere reaches a dashboard within this.
CHECK_SECONDS = 60.0

#: A token handed out must stay valid at least this long.
TOKEN_MIN_TTL = 60

#: Hand-offs in a row after which a page that still has no binding stops trying: the browser is
#: not keeping the cookie (a frame where third-party cookies are blocked).
ATTEMPTS_BEFORE_BLOCKED = 2

_PAGE_STYLE = "font:16px system-ui,Arial,sans-serif;padding:24px;text-align:center"
_TRUTHY = {"1", "true", "yes", "y", "on"}


# -- where things are ----------------------------------------------------------


def _header(headers: Mapping[str, Any] | None, name: str) -> str:
    for key, value in (headers or {}).items():
        if str(key).lower() == name:
            return str(value or "")
    return ""


def _scope_headers(scope: Mapping[str, Any]) -> dict[str, str]:
    return {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers") or []}


def _scheme(headers: Mapping[str, str], fallback: str) -> str:
    """``https`` or ``http`` as the browser used it: ``X-Forwarded-Proto`` behind an ingress."""
    forwarded = _header(headers, "x-forwarded-proto").split(",")[0].strip().lower()
    if forwarded in ("http", "https"):
        return forwarded
    return "https" if fallback in ("https", "wss") else "http"


def request_origin(scope: Mapping[str, Any]) -> str | None:
    """The origin the browser reached this backend on, when it is one of the instance's Reflex
    origins (loopback in development); ``None`` otherwise -- nothing is ever sent to a host the
    instance does not list."""
    headers = _scope_headers(scope)
    host = _header(headers, "x-forwarded-host").split(",")[0].strip() or _header(headers, "host")
    if not host:
        return None
    origin = sites.normalize_origin(f"{_scheme(headers, scope.get('scheme', 'http'))}://{host}")
    return origin if origin and sites.is_reflex_origin(origin) else None


def single_port() -> bool:
    """Whether the pages are served from the backend's own origin.

    Production serves both on one port, and so does a development run behind
    lex-app's single-port proxy (``REFLEX_USE_SINGLE_PORT``). Only a plain local
    development run has the frontend on its own port.
    """
    if (os.getenv("REFLEX_USE_SINGLE_PORT") or "").strip().lower() in _TRUTHY:
        return True
    try:
        from reflex.utils.exec import is_prod_mode

        return bool(is_prod_mode())
    except Exception:  # noqa: BLE001 - outside a Reflex process
        return False


def frontend_origin(backend_origin: str) -> str:
    """Where the pages of a backend reached on ``backend_origin`` are served."""
    if single_port():
        return backend_origin
    from reflex.config import get_config

    parts = urlsplit(backend_origin)
    hostname = parts.hostname or "localhost"
    host = f"[{hostname}]" if ":" in hostname else hostname
    return f"{parts.scheme}://{host}:{get_config().frontend_port}"


def _event_path() -> str:
    try:
        from reflex.config import get_config

        return get_config().prepend_backend_path("/_event")
    except Exception:  # noqa: BLE001
        return "/_event"


def _upload_path() -> str:
    try:
        from reflex.config import get_config

        return get_config().prepend_backend_path("/_upload")
    except Exception:  # noqa: BLE001
        return "/_upload"


def _secure(origin: str) -> bool:
    return origin.startswith("https://")


def _cookie(headers: Mapping[str, str], name: str, secure: bool) -> str:
    from starlette.requests import cookie_parser

    return cookie_parser(_header(headers, "cookie")).get(dash_cookies.cookie_name(name, secure), "")


#: Characters an address to come back to never holds: it is echoed into the hand-off's pages.
_NOT_IN_NEXT = ("\\", "<", ">", '"')


def _safe_next(raw: str | None) -> str:
    """A same-origin path and query to come back to; ``/`` for anything else -- an address holding a backslash, a
    control character (``links.safe_target``, the one rule for every target), ``<``, ``>`` or ``"`` included (a
    page's own links never carry them unencoded)."""
    from lex.lex_app.reflex.ui.pages.links import safe_target

    if raw and (not raw.startswith("/") or safe_target(raw, outside=False) is None):
        return "/"
    parts = urlsplit(raw or "/")
    if parts.scheme or parts.netloc or not (parts.path or "/").startswith("/") or \
            any(c in (raw or "") for c in _NOT_IN_NEXT):
        return "/"
    path = parts.path or "/"
    if path.startswith("//"):
        return "/"
    return path + (f"?{parts.query}" if parts.query else "")


def _attempts(next_path: str) -> int:
    """The hand-off counter (``lex_hs``) in ``next_path``: 1-3 ASCII digits, else 0 -- the address came from a link
    anyone can write, so anything else (``²``, a thousand digits) is no counter, never a failure."""
    value = dict(parse_qsl(urlsplit(next_path).query)).get(dash_cookies.LOOP_MARKER, "0")
    return int(value) if re.fullmatch(r"[0-9]{1,3}", value) else 0


def with_marker(next_path: str, attempts: int | None) -> str:
    """``next_path`` with the hand-off counter set to ``attempts`` (``None`` removes it)."""
    parts = urlsplit(next_path)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != dash_cookies.LOOP_MARKER]
    if attempts is not None:
        query.append((dash_cookies.LOOP_MARKER, str(attempts)))
    return urlunsplit(("", "", parts.path or "/", urlencode(query), ""))


# -- the binding's standing ------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class Standing:
    """What one binding amounts to, as last read from the database.

    ``identity`` is RFDS's ``Identity`` while the sign-in stands, else ``None`` with ``reason``
    saying why (``unknown_handle``, ``logout``, ``ended:<reason>``, ``user_inactive`` ...).
    ``profile`` holds the names lex-app shows (``sub``, ``email``, ``preferred_username``,
    ``name``).
    """

    checked_at: float
    binding_id: int | None = None
    identity: Any = None
    profile: Mapping[str, str] = dataclasses.field(default_factory=dict)
    reason: str = ""


#: The most bindings whose standing one process keeps; the least recently used leaves first (and its token),
#: never one an event is running for (:func:`_pinned`).
STANDINGS_LIMIT = 10_000

#: The most bindings of one person (one ``sub``) kept: a person who makes bindings without end pushes out only
#: their own oldest, never another person's.
STANDINGS_PER_PERSON = 50

#: How long after its last successful check a binding's sign-in is still honoured while the database cannot be
#: asked (:class:`LexSessionMiddleware`); older, that event is refused with an error toast.
FAULT_GRACE_SECONDS = 300.0

#: Kept standings, least recently used first. A handle that names no binding is never kept: anyone can make one up.
_STANDINGS: "collections.OrderedDict[str, Standing]" = collections.OrderedDict()
#: Per person (``sub``): their kept bindings' digests, least recently used first.
_BY_PERSON: "dict[str, collections.OrderedDict[str, None]]" = {}
#: Per binding digest: the asyncio tasks of the events running for it (weak), which keep it from being evicted.
_PINS: "dict[str, list[weakref.ref]]" = {}
_TOKENS: dict[int, tuple[str, int]] = {}
_LOCK = threading.Lock()
_SWEPT = [0.0]


def binding_digest(state: Any) -> str:
    """The ``X-Lex-Binding`` of the session owning ``state`` (``""`` without a binding)."""
    try:
        headers = state.router.headers.raw_headers
    except Exception:  # noqa: BLE001 - a state without router data
        return ""
    value = _header(headers, BINDING_HEADER)
    return value if len(value) == 64 and all(c in "0123456789abcdef" for c in value) else ""


def _sub(standing: Standing | None) -> str:
    who = standing.identity if standing is not None else None
    return str(getattr(who, "sub", "") or "") if who is not None else ""


def cached(digest: str) -> Standing | None:
    """The binding's last standing this process read (however old), or ``None``; it counts as used now."""
    with _LOCK:
        known = _STANDINGS.get(digest) if digest else None
        if known is not None:
            _STANDINGS.move_to_end(digest)
            mine = _BY_PERSON.get(_sub(known))
            if mine is not None and digest in mine:
                mine.move_to_end(digest)
        return known


def pin(digest: str) -> None:
    """Keep ``digest``'s standing from being evicted while the current asyncio task -- the event running for it,
    and a job started in it -- is not done. :class:`LexSessionMiddleware` pins every signed-in event's binding."""
    try:
        task = asyncio.current_task()
    except RuntimeError:  # no running loop
        task = None
    if task is None or not digest:
        return
    with _LOCK:
        alive = [one for one in _PINS.get(digest, []) if (t := one()) is not None and not t.done() and t is not task]
        _PINS[digest] = [*alive, weakref.ref(task)]


def _pinned(digest: str) -> bool:
    """Whether an event is still running for ``digest``. Call holding :data:`_LOCK`."""
    alive = [one for one in _PINS.get(digest, []) if (t := one()) is not None and not t.done()]
    if alive:
        _PINS[digest] = alive
    else:
        _PINS.pop(digest, None)
    return bool(alive)


def forget(digest: str | None = None) -> None:
    """Forget one binding's standing (and token), or every one."""
    with _LOCK:
        if digest is None:
            _STANDINGS.clear()
            _BY_PERSON.clear()
            _PINS.clear()
            _TOKENS.clear()
            _UPLOADS.clear()
            return
        _drop(digest)


def _unindex(digest: str, standing: Standing | None) -> None:
    """Take ``digest`` out of its person's list. Call holding :data:`_LOCK`."""
    sub = _sub(standing)
    mine = _BY_PERSON.get(sub)
    if mine is not None:
        mine.pop(digest, None)
        if not mine:
            del _BY_PERSON[sub]


def _drop(digest: str) -> None:
    """Forget one standing and its token. Call holding :data:`_LOCK`."""
    standing = _STANDINGS.pop(digest, None)
    _unindex(digest, standing)
    if standing is not None and standing.binding_id is not None:
        _TOKENS.pop(standing.binding_id, None)


def _evict(digests: Any, keep: str) -> bool:
    """Drop the first of ``digests`` (oldest first) that no event is running for and is not ``keep``; whether one
    was. Call holding :data:`_LOCK`."""
    for digest in list(digests):
        if digest != keep and not _pinned(digest):
            _drop(digest)
            return True
    return False


def _sweep(now: float, added: str) -> None:
    """Bound what is kept, after ``added`` was remembered. Call holding :data:`_LOCK`.

    A standing that is no sign-in (ended, signed out) and is older than :data:`CHECK_SECONDS` would be
    read again anyway: it goes. A person holds at most :data:`STANDINGS_PER_PERSON` bindings, their own
    least recently used leaving first; past :data:`STANDINGS_LIMIT`, the least recently used of anyone's.
    A binding an event is running for (:func:`pin`) never leaves -- the map may then exceed the limit for
    as long as those events run. A signed-in standing is otherwise kept however old: synchronous readers
    (:func:`identity`, :func:`profile`) answer from it during a long job.
    """
    if now - _SWEPT[0] >= CHECK_SECONDS:
        _SWEPT[0] = now
        for digest in [d for d, one in _STANDINGS.items() if one.identity is None and now - one.checked_at
                       >= CHECK_SECONDS]:
            _drop(digest)
        for digest in [d for d in _PINS if d not in _STANDINGS]:
            _pinned(digest)                     # forgets pins whose events ended
    mine = _BY_PERSON.get(_sub(_STANDINGS.get(added)))
    while mine is not None and len(mine) > STANDINGS_PER_PERSON and _evict(mine, added):
        pass
    while len(_STANDINGS) > STANDINGS_LIMIT and _evict(_STANDINGS, added):
        pass


def _remember(digest: str, standing: Standing) -> Standing:
    with _LOCK:
        if standing.reason == "unknown_handle":
            _drop(digest)                       # a handle anyone can make up is never kept
            return standing
        _unindex(digest, _STANDINGS.get(digest))
        _STANDINGS[digest] = standing
        _STANDINGS.move_to_end(digest)
        sub = _sub(standing)
        if sub:
            _BY_PERSON.setdefault(sub, collections.OrderedDict())[digest] = None
        if standing.identity is None and standing.binding_id is not None:
            _TOKENS.pop(standing.binding_id, None)
        _sweep(time.monotonic(), digest)
    return standing


def _issuer(binding: Any) -> str:
    claims = getattr(binding.session, "claims", None) or {}
    issuer = claims.get("iss") if isinstance(claims, Mapping) else None
    if issuer:
        return str(issuer)
    from lex.lex_app.reflex.auth import lex_oidc_setting

    return lex_oidc_setting("issuer_uri") or "lex"


def _load_standing(digest: str) -> Standing:
    """The binding behind ``digest``, from the database (a worker thread; no Keycloak call)."""
    from rfds.auth import Identity

    from lex.authentication.dashboards import broker, handoff
    from lex.authentication.models import DashboardBinding

    now = time.monotonic()
    binding = (
        DashboardBinding.objects.select_related("session", "session__user")
        .filter(handle_hash=digest, aud=AUD, revoked_at__isnull=True)
        .first()
    )
    if binding is None:
        return Standing(now, reason="unknown_handle")
    problem = broker.standing_problem(binding)
    if problem is not None:
        try:
            handoff.revoke(binding, problem)
        except Exception:  # noqa: BLE001 - a read-only database: the sign-in has still ended, revoked or not
            logger.warning("Reflex dashboard: a binding whose sign-in ended could not be revoked", exc_info=True)
        return Standing(now, binding.pk, reason=problem)
    profile = handoff.identity(binding)
    if not profile.get("sub"):
        # Nobody to tell apart from the next person on a tab: never signed in (``ui.tabs``).
        return Standing(now, binding.pk, reason="no_subject")
    identity = Identity(
        sub=profile["sub"], issuer=_issuer(binding), email=profile["email"] or None,
        name=profile["name"] or None, roles=frozenset(), groups=frozenset(), auth_time=None,
    )
    return Standing(now, binding.pk, identity, dict(profile))


async def standing(digest: str, *, now: float | None = None) -> Standing:
    """The binding's standing: cached for :data:`CHECK_SECONDS`, else read off the event loop."""
    current = time.monotonic() if now is None else now
    known = cached(digest)
    if known is not None and current - known.checked_at < CHECK_SECONDS:
        return known
    from lex.lex_app.reflex.django_orm import run_orm

    return _remember(digest, await run_orm(_load_standing, digest))


def identity(state: Any) -> Any:
    """RFDS's identity resolver: the user of ``state``'s session, or ``None`` (anonymous).

    Synchronous, as RFDS asks it: it reads what :class:`LexSessionMiddleware` loaded before the
    event.
    """
    known = cached(binding_digest(state))
    return known.identity if known is not None else None


def profile(state: Any) -> Mapping[str, str]:
    """The names lex-app shows for ``state``'s user (empty when anonymous)."""
    known = cached(binding_digest(state))
    return known.profile if known is not None and known.identity is not None else {}


def _token_expiry(token: str) -> int:
    try:
        import jwt

        return int(jwt.decode(token, options={"verify_signature": False, "verify_exp": False}).get("exp") or 0)
    except Exception:  # noqa: BLE001
        return 0


def _fresh_token(binding_id: int) -> str:
    """A fresh access token of the binding's sign-in (a worker thread); ``""`` when Keycloak is down."""
    from oauth2_authcodeflow.exceptions import OIDCAuthUnavailable

    from lex.authentication.dashboards import broker
    from lex.authentication.models import DashboardBinding

    binding = DashboardBinding.objects.select_related("session", "session__user").get(pk=binding_id)
    try:
        return broker.access_token(binding)
    except OIDCAuthUnavailable:
        return ""


async def access_token_of(digest: str) -> str:
    """The access token of the sign-in behind a binding digest (see :func:`access_token`)."""
    from oauth2_authcodeflow.exceptions import OIDCSessionEnded

    from lex.lex_app.reflex.django_orm import run_orm

    known = await standing(digest) if digest else None
    if known is None or known.identity is None or known.binding_id is None:
        return ""
    with _LOCK:
        held = _TOKENS.get(known.binding_id)
    if held and held[1] - time.time() >= TOKEN_MIN_TTL:
        return held[0]
    try:
        token = await run_orm(_fresh_token, known.binding_id)
    except OIDCSessionEnded as exc:
        _remember(digest, Standing(time.monotonic(), known.binding_id, reason=f"ended:{exc}"))
        return ""
    if token:
        with _LOCK:
            _TOKENS[known.binding_id] = (token, _token_expiry(token))
    return token


async def access_token(state: Any) -> str:
    """The user's access token for lex-app's API, valid at least :data:`TOKEN_MIN_TTL` seconds.

    ``""`` when there is no sign-in, when it has ended (the binding is then forgotten), or while
    Keycloak cannot be reached and no valid token is left. The browser never sees it.
    """
    return await access_token_of(binding_digest(state))


# -- sending a session through the hand-off ---------------------------------------------


def _backend_origin_of(state: Any) -> str:
    """The origin the browser reached the backend on, when the instance lists it; ``""`` otherwise (an address
    built on it is then a path, on the page's own origin).

    Served on one port (production), that is the page's ``Origin`` -- the one origin the browser itself names --
    never the socket's ``Host``, which a proxy may have rewritten to an internal name. A development run on two
    ports reaches the backend on its own port: the ``Host``, with the page's scheme.
    """
    try:
        headers = state.router.headers
        page = sites.normalize_origin(headers.origin) or ""
        host = headers.host
    except Exception:  # noqa: BLE001
        return ""
    if single_port():
        return page if page and sites.is_reflex_origin(page) else ""
    origin = sites.normalize_origin(f"{urlsplit(page).scheme or 'http'}://{host}") if host else None
    return origin if origin and sites.is_reflex_origin(origin) else ""


def _page_path(state: Any) -> str:
    try:
        url = urlsplit(str(state.router.url))
    except Exception:  # noqa: BLE001
        return "/"
    return _safe_next(url.path + (f"?{url.query}" if url.query else ""))


def sign_in_url(state: Any) -> str:
    """Where an anonymous session goes: the hand-off for the page it is on -- or, after
    :data:`ATTEMPTS_BEFORE_BLOCKED` hand-offs that left no binding, the page saying the browser
    keeps no cookie here."""
    origin = _backend_origin_of(state)
    page = _page_path(state)
    path = BLOCKED_PATH if _attempts(page) >= ATTEMPTS_BEFORE_BLOCKED else START_PATH
    return f"{origin}{path}?{urlencode({'next': page})}"


def sign_out_url(state: Any) -> str:
    """The backend's sign-out for ``state``'s session (see ``/auth/logout``): it signs out on a POST from the
    dashboard's own page only -- ``navigate(sign_out_url(state), post=True)``."""
    return f"{_backend_origin_of(state)}{LOGOUT_PATH}"


#: Where Reflex keeps a browser tab's client token (``TOKEN_KEY`` in its ``state.js``): the key of the
#: tab's states on the server.
TAB_TOKEN_KEY = "token"


def navigate(url: str, *, new_tab_token: bool = False, post: bool = False,
             fields: Mapping[str, str] | None = None) -> Any:
    """An event that loads ``url`` as a whole page, in the frame the dashboard is in.

    ``new_tab_token``: the tab forgets its client token first, so the page loaded next starts with a new
    one -- and with new states (the server also starts a tab over for another person, see
    :class:`LexSessionMiddleware`). ``post``: the page is asked for by a form's POST, as the backend's
    sign-out (:func:`sign_out_url`) takes it, instead of a GET; ``fields`` are the form's hidden values
    (the sign-out's ``token``, :func:`sign_out_token`).
    """
    import reflex as rx

    target = json.dumps(url)
    if post:
        inputs = "".join(
            f"var i=document.createElement('input');i.type='hidden';i.name={json.dumps(str(name))};"
            f"i.value={json.dumps(str(value))};f.appendChild(i);"
            for name, value in (fields or {}).items()
        )
        script = (f"var f=document.createElement('form');f.method='post';f.action={target};{inputs}"
                  f"document.body.appendChild(f);f.submit()")
    else:
        script = f"window.location.assign({target})"
    if new_tab_token:
        script = f"window.sessionStorage.removeItem({json.dumps(TAB_TOKEN_KEY)}); {script}"
    return rx.call_script(script)


def marker_cleanup(state: Any) -> Any:
    """An event taking the hand-off counter (``lex_hs``) off the address bar, or ``None``.

    The counter tells a page that a hand-off already ran (:func:`sign_in_url`); once the binding
    answers it has done its job, and left in place it would count a later, unrelated sign-in (a
    copied address would open ``/auth/blocked`` for whoever receives it). The session middleware
    sends it with every signed-in page load, of any page -- a raw ``@rx.page`` one too.
    """
    page = _page_path(state)
    if not _attempts(page) or identity(state) is None:
        return None
    import reflex as rx

    clean = with_marker(page, None)
    return rx.call_script(f"window.history.replaceState(window.history.state, '', {json.dumps(clean)})")


def _is_page_load(state: Any, event: Any) -> bool:
    """Whether ``event`` is Reflex's hydrate: the page asking for the tab's whole state."""
    from reflex_base.event import get_hydrate_event

    return getattr(event, "name", None) == get_hydrate_event(state._get_root_state())


def _tab_tokens(state: Any) -> tuple[str, str]:
    """The tab's client token, as the event and as the router carry it (the same in a browser)."""
    from reflex_base.event.context import EventContext

    try:
        event_token = str(EventContext.get().token or "")
    except Exception:  # noqa: BLE001 - outside an event
        event_token = ""
    try:
        routed = str(state.router.session.client_token or "")
    except Exception:  # noqa: BLE001
        routed = ""
    return event_token, routed


try:
    from reflex.middleware import Middleware as _Middleware
except Exception:  # noqa: BLE001 - imported outside a Reflex install (Django-only tooling)
    _Middleware = object  # type: ignore[assignment,misc]


class LexSessionMiddleware(_Middleware):  # type: ignore[misc,valid-type]
    """Before every event: the session's binding, whose the tab is, and the hand-off for a session without one.

    Runs before RFDS's ``PolicyMiddleware`` (``create_app`` adds it first), so RFDS reads an
    identity that is at most :data:`CHECK_SECONDS` old.

    * **Anonymous** -- no binding, one whose sign-in ended, or an identity without a subject.
      Every event, Reflex's own included (the page load, dispatching its loads, client storage),
      is replaced by the hand-off and runs nothing: no field of any state, nor any uncached
      computed var, reaches the browser before the user is signed in.
    * **Signed in.** The tab's states record the person they were filled for; under another person
      the whole tree starts over and everything this process keeps for the tab ends before the
      event runs (``ui.tabs.hand_over``): whoever signs in next on a tab never sees the last
      person's states, whichever way the last sign-in ended. A page load also takes the hand-off
      counter off the address (:func:`marker_cleanup`).
    * **The database cannot be asked.** The person checked on the binding at most
      :data:`FAULT_GRACE_SECONDS` (five minutes) ago stays signed in; any other event -- nobody known,
      or a check older than that -- gets an error toast and runs nothing. Neither is sent through the
      sign-in. A binding whose sign-in ended is never kept signed in by a database that can be read but
      not written: its standing says ended whether or not the revoke succeeds.
    """

    async def preprocess(self, app: Any, state: Any, event: Any) -> Any:
        from lex.lex_app.reflex.ui.pages import declare

        await declare.ensure_learned()       # the app's pages, if the server did not learn them as it made the app
        digest = binding_digest(state)
        try:
            known = await standing(digest) if digest else None
        except Exception:  # noqa: BLE001 - the database could not be asked
            logger.warning("Reflex dashboard: the sign-in could not be checked", exc_info=True)
            known = cached(digest)
            if known is None or known.identity is None or \
                    time.monotonic() - known.checked_at > FAULT_GRACE_SECONDS:
                # Nobody known on this tab, or not checked for too long: this one event runs nothing, and the
                # browser is told -- never sent through the sign-in, which would mint a new binding per attempt and
                # end at "blocked".
                return _unchecked()
            # The person checked on this binding at most FAULT_GRACE_SECONDS ago stays signed in meanwhile.
        who = known.identity if known is not None else None
        person = str(getattr(who, "sub", "") or "") if who is not None else ""
        if person:
            from lex.lex_app.reflex.ui import tabs

            pin(digest)                         # its standing stays while this event (and a job it runs) goes on
            await tabs.hand_over(state._get_root_state(), person, _tab_tokens(state))
            if _is_page_load(state, event):
                await _clean_address(state)
            return None
        from reflex.event import Event
        from reflex.state import StateUpdate

        return StateUpdate(events=Event.from_event_type(navigate(sign_in_url(state))))


def _unchecked() -> Any:
    """The answer to an event whose sign-in could not be checked: an error toast, no state, nothing run."""
    from reflex.event import Event
    from reflex.state import StateUpdate
    from rfds.components.feedback import toast

    from lex.lex_app.reflex.ui.results import message

    words = message("lex.session.unchecked", "Your sign-in could not be checked just now. Try again in a moment.")
    return StateUpdate(events=Event.from_event_type(toast.error(words, id="lex-sign-in-unchecked")))


async def _clean_address(state: Any) -> None:
    """A signed-in page load whose address still carries the hand-off counter: the browser drops it."""
    cleanup = marker_cleanup(state)
    if cleanup is None:
        return
    from reflex.event import Event
    from reflex_base.event.context import EventContext

    await EventContext.get().emit_event(*Event.from_event_type(cleanup))


# -- the hand-off routes -----------------------------------------------------------------


def _for_script(value: Any) -> str:
    """``value`` as JSON that may stand inside a ``<script>`` element: nothing in it can end the element, open
    markup or a comment, or end a line of the script."""
    return (json.dumps(value).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def _identity_provider_origin() -> str | None:
    """The origin of the identity provider (Keycloak) lex-app signs in with: its sign-out is a hop of ours."""
    issuer = None
    try:
        from django.conf import settings

        issuer = getattr(settings, "OIDC_OP_ISSUER", None)
    except Exception:  # noqa: BLE001 - Django not set up
        pass
    if not issuer:
        from lex.lex_app.reflex.auth import lex_oidc_setting

        issuer = lex_oidc_setting("issuer_uri")
    return sites.origin_of(issuer) if issuer else None


def sign_out_hops(origin: str | None = None) -> list[str]:
    """Where the browser goes after posting the sign-out: lex-app's sign-out (its app origins, and lex-app's
    development origin when not deployed), the identity provider's end of session, and back to the dashboard's
    pages. A ``form-action`` policy is checked against every one of them, redirects included: an enforcing policy on
    a page that signs out must allow them all."""
    hops = [*_message_targets()]
    provider = _identity_provider_origin()
    if provider:
        hops.append(provider)
    if origin:
        hops.append(sites.normalize_origin(frontend_origin(origin)) or "")
    return [one for one in dict.fromkeys(hops) if one]


def _policy(nonce: str = "", origin: str | None = None) -> str:
    """The Content-Security-Policy of an ``/auth/*`` answer: nothing loads, only the page's own script runs (by its
    nonce), a form posts only here -- and the sign-out it posts goes on through :func:`sign_out_hops`, which
    browsers check against ``form-action`` too -- and only lex-app's origins may frame it."""
    from lex.lex_app.reflex.design import frame_ancestors

    scripts = f"'nonce-{nonce}'" if nonce else "'none'"
    forms = " ".join(["'self'", *sign_out_hops(origin)])
    return (f"default-src 'none'; script-src {scripts}; style-src 'unsafe-inline'; form-action {forms}; "
            f"base-uri 'none'; {frame_ancestors()}")


def _secured(response: Any, nonce: str = "", origin: str | None = None) -> Any:
    """The headers of every ``/auth/*`` answer, set here: :func:`transformer` is the outermost layer, so lex-app's
    framing policy and RFDS's security headers never reach these answers. Never cached, no referrer, the type as
    sent (``nosniff``), and :func:`_policy`."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = _policy(nonce, origin)
    return response


def _redirect(target: str) -> Any:
    from starlette.responses import RedirectResponse

    return _secured(RedirectResponse(target, status_code=303))


def _page(status: int, title: str, *paragraphs: str, script: str = "", data: Any = None,
          origin: str | None = None) -> Any:
    """The one way an ``/auth/*`` page is written.

    ``paragraphs`` are HTML the caller built, every value in it escaped (``html.escape``). ``script`` is the page's
    own code, a constant: what it works on arrives as ``data``, written as JSON that cannot end the script element
    (:func:`_for_script`) and read as ``d``. The script runs by the page's nonce only.
    """
    from starlette.responses import HTMLResponse

    nonce = secrets.token_urlsafe(18) if script else ""
    code = (f"<script nonce=\"{nonce}\">(function(){{var d={_for_script(data)};{script}}})();</script>"
            if script else "")
    body = "".join(f"<p>{p}</p>" for p in paragraphs)
    return _secured(HTMLResponse(
        f"<!doctype html><html><head><meta charset=\"utf-8\"><title>{html.escape(title)}</title></head>"
        f"<body><div style=\"{_PAGE_STYLE}\">{body}</div>{code}</body></html>",
        status_code=status,
    ), nonce, origin)


def _message_targets() -> list[str]:
    """Origins the dashboard's ``lex-auth`` messages may go to: the instance's app origins (and
    lex-app's development origin when not deployed). A message to any other parent is dropped
    by the browser."""
    targets = list(sites.app_origins())
    if not sites.is_deployed() and sites.DEV_APP_ORIGIN not in targets:
        targets.append(sites.DEV_APP_ORIGIN)
    return targets


def _required_page(reason: str, next_path: str, origin: str) -> Any:
    """The page a frame shows when the browser has no lex-app sign-in to hand off (401).

    It tells lex-app around it -- ``{"type": "lex-auth", "v": 2, "event": "required",
    "surface": "reflex"}``, with no secret -- which renews its own sign-in and reloads the
    dashboard; and it marks this tab so the dashboard says ``restored`` once it is back. Opened
    on its own, it offers lex-app's sign-in, which comes back here.
    """
    clean = with_marker(next_path, None)
    page_url = frontend_origin(origin) + clean
    app_origin = sites.pick_app_origin(urlsplit(origin).netloc)
    sign_in = f"{app_origin}/oidc/authenticate?{urlencode({'next': page_url})}" if app_origin else page_url
    message = {"type": "lex-auth", "v": 2, "event": "required", "surface": "reflex", "reason": reason}
    script = (
        "try{window.sessionStorage.setItem('lex.reflex.authRequired','1');}catch(e){}"
        "if(window.parent&&window.parent!==window){"
        "document.getElementById('framed').hidden=false;document.getElementById('standalone').hidden=true;"
        "d.m.at=Date.now();for(var i=0;i<d.t.length;i++){try{window.parent.postMessage(d.m,d.t[i]);}catch(e){}}}"
    )
    return _page(
        401, "Sign-in required", "Your sign-in for this dashboard has ended.",
        f"<span id=\"framed\" hidden><a href=\"{html.escape(page_url, quote=True)}\">Reload the dashboard</a></span>"
        f"<span id=\"standalone\"><a href=\"{html.escape(sign_in, quote=True)}\" target=\"_top\">Sign in again</a></span>",
        script=script, data={"m": message, "t": _message_targets()},
    )


def _redeem(code: str, origin: str, state: str) -> tuple[str, str]:
    from lex.authentication.dashboards import handoff

    try:
        return handoff.redeem(code, aud=AUD, origin=origin, state=state).handle, ""
    except handoff.HandoffError as exc:
        return "", exc.reason


def _revoke_handle(handle: str, reason: str) -> None:
    from lex.authentication.dashboards import handoff

    binding = handoff.resolve(handle, aud=AUD)
    if binding is not None:
        handoff.revoke(binding, reason)


def _set_cookie(response: Any, name: str, value: str, max_age: int, secure: bool) -> None:
    line = dash_cookies.set_cookie_header(dash_cookies.cookie_name(name, secure), value, max_age=max_age,
                                          secure=secure)
    response.headers.append("set-cookie", line)


def _delete_cookie(response: Any, name: str, secure: bool) -> None:
    response.headers.append("set-cookie", dash_cookies.delete_cookie_header(dash_cookies.cookie_name(name, secure),
                                                                           secure=secure))


def _store_nonces(response: Any, nonces: list[str], secure: bool) -> None:
    value = dash_cookies.nonce_cookie_value(nonces)
    if value:
        _set_cookie(response, NONCE_COOKIE, value, dash_cookies.NONCE_MAX_AGE, secure)
    else:
        _delete_cookie(response, NONCE_COOKIE, secure)


async def _start(scope: Mapping[str, Any]) -> Any:
    """``/auth/start?next=<path>``: a nonce, then the browser goes to lex-app's hand-off."""
    origin = request_origin(scope)
    if origin is None:
        return _page(400, "Not a dashboard", "This address is not one of this instance's dashboards.")
    headers = _scope_headers(scope)
    query = dict(parse_qsl(scope.get("query_string", b"").decode("latin-1")))
    next_path = _safe_next(query.get("next"))
    app_origin = sites.pick_app_origin(urlsplit(origin).netloc)
    if app_origin is None:
        return _page(500, "Not configured", "This instance names no app host to sign in through.")
    secure = _secure(origin)
    nonce = secrets.token_urlsafe(24)
    back = origin + with_marker(next_path, _attempts(next_path) + 1)
    target = f"{app_origin}/oidc/handoff?" + urlencode({"aud": AUD, "return": back, "state": nonce})
    response = _redirect(target)
    pending = [nonce] + dash_cookies.pending_nonces(_cookie(headers, NONCE_COOKIE, secure))
    _store_nonces(response, pending, secure)
    return response


async def _handoff(scope: Mapping[str, Any]) -> Any:
    """``/auth/handoff``: where lex-app sends the browser back with a code (or an error)."""
    from lex.lex_app.reflex.django_orm import run_orm

    origin = request_origin(scope)
    if origin is None:
        return _page(400, "Not a dashboard", "This address is not one of this instance's dashboards.")
    headers = _scope_headers(scope)
    query = dict(parse_qsl(scope.get("query_string", b"").decode("latin-1")))
    secure = _secure(origin)
    next_path = _safe_next(query.get("next"))
    state = query.get("state", "")
    nonces = dash_cookies.pending_nonces(_cookie(headers, NONCE_COOKIE, secure))
    matched = bool(state) and any(secrets.compare_digest(n.encode(), state.encode("utf-8", "ignore")) for n in nonces)
    remaining = [n for n in nonces if n != state]

    if query.get("error"):
        reason = "login_required" if query["error"] == "login_required" else "handoff_failed"
        response = _required_page(reason, next_path, origin)
        if matched:
            _store_nonces(response, remaining, secure)
        return response
    code = query.get("code", "")
    page = frontend_origin(origin) + next_path
    if not matched or not code:
        # No nonce of ours (cookies blocked, or a code meant for another browser): never
        # redeemed here. The page's counter decides between one more hand-off and the
        # blocked-cookie page.
        return _redirect(page)
    try:
        handle, failure = await run_orm(_redeem, code, origin, state)
    except Exception:  # noqa: BLE001 - the database could not be asked
        logger.warning("Reflex dashboard hand-off could not be redeemed; retrying", exc_info=True)
        response = _page(503, "Temporarily unavailable", "Sign-in is temporarily unavailable. Retrying...",
                         script="setTimeout(function(){window.location.assign(d);},5000);", data=page)
        response.headers["Retry-After"] = "5"
        return response
    if not handle:
        logger.info("Reflex dashboard hand-off refused: %s", failure)
        response = _required_page("session_ended" if failure == "session_ended" else "handoff_failed",
                                  next_path, origin)
        _store_nonces(response, remaining, secure)
        return response
    response = _redirect(page)
    _set_cookie(response, HANDLE_COOKIE, handle, dash_cookies.HANDLE_MAX_AGE, secure)
    _store_nonces(response, remaining, secure)
    return response


#: What the sign-out form's token is an HMAC under (with the project's ``SECRET_KEY``).
_SIGN_OUT_SALT = "lex.reflex.session.sign-out"
#: The most a sign-out POST's body is read (it holds one token).
_SIGN_OUT_BODY_LIMIT = 4096


def sign_out_token(digest: str) -> str:
    """The sign-out form's token for the session whose binding digest is ``digest`` (``X-Lex-Binding``): an HMAC of
    it under the project's ``SECRET_KEY`` (Django's ``salted_hmac``). Only a page of this dashboard's session can
    know it; ``""`` without a session."""
    if not digest:
        return ""
    from django.utils.crypto import salted_hmac

    return salted_hmac(_SIGN_OUT_SALT, digest, algorithm="sha256").hexdigest()


def _sent_origin(scope: Mapping[str, Any]) -> str | None:
    """The POST's ``Origin``, normalized; ``None`` when absent or ``null`` (a page sent without a referrer)."""
    return sites.normalize_origin(_header(_scope_headers(scope), "origin"))


def _own_origins(origin: str) -> tuple[str, ...]:
    """This backend's origin, and the frontend's it serves (a development run on two ports)."""
    return tuple(one for one in (origin, sites.normalize_origin(frontend_origin(origin))) if one)


async def _logout_page(scope: Mapping[str, Any]) -> Any:
    """``GET /auth/logout``: nothing ends; a button that posts here, with the session's token, does (a link or a
    prefetch never signs out)."""
    from lex.authentication.dashboards.handoff import digest as digest_of

    origin = request_origin(scope)
    if origin is None:
        return _page(400, "Not a dashboard", "This address is not one of this instance's dashboards.")
    handle = _cookie(_scope_headers(scope), HANDLE_COOKIE, _secure(origin))
    if not handle:
        return _page(200, "Not signed in", "This browser holds no sign-in for the dashboards.", origin=origin)
    token = sign_out_token(digest_of(handle))
    return _page(200, "Sign out", "Sign out of the dashboards and lex-app?",
                 f"<form method=\"post\" action=\"{html.escape(LOGOUT_PATH, quote=True)}\">"
                 f"<input type=\"hidden\" name=\"token\" value=\"{html.escape(token, quote=True)}\">"
                 f"<button type=\"submit\">Sign out</button></form>", origin=origin)


async def _read_body(receive: Any, limit: int) -> bytes:
    """A request's body, at most ``limit`` bytes (``b""`` past it)."""
    body = b""
    while True:
        message = await receive()
        if message.get("type") != "http.request":
            return b""
        body += message.get("body", b"")
        if len(body) > limit:
            return b""
        if not message.get("more_body"):
            return body


async def _logout(scope: Mapping[str, Any], body: bytes = b"") -> Any:
    """``POST /auth/logout``: the binding is revoked, then lex-app signs the user out, and Keycloak with it.

    Taken from the dashboard's own page only: a POST from another origin ends nothing (403); one whose ``Origin`` is
    missing or ``null`` -- a page sent without a referrer, such as the ``GET`` page's button -- needs the session's
    token (:func:`sign_out_token`) in its form, and so does any POST that carries one.
    """
    from lex.authentication.dashboards.handoff import digest as digest_of
    from lex.lex_app.reflex.django_orm import run_orm

    origin = request_origin(scope)
    if origin is None:
        return _page(400, "Not a dashboard", "This address is not one of this instance's dashboards.")
    secure = _secure(origin)
    handle = _cookie(_scope_headers(scope), HANDLE_COOKIE, secure)
    sent = _sent_origin(scope)
    token = dict(parse_qsl(body.decode("latin-1"))).get("token", "")
    expected = sign_out_token(digest_of(handle)) if handle else ""
    token_ok = bool(token) and bool(expected) and secrets.compare_digest(token, expected)
    if (sent is not None and sent not in _own_origins(origin)) or (token and not token_ok) or \
            (sent is None and not token_ok):
        return _page(403, "Not signed out", "A sign-out is taken only from the dashboard's own page.", origin=origin)
    if handle:
        try:
            await run_orm(_revoke_handle, handle, "logout")
        except Exception:  # noqa: BLE001 - the cookie still goes
            logger.warning("Reflex dashboard sign-out could not revoke its binding", exc_info=True)
        _forget_private_values(digest_of(handle))
        forget(digest_of(handle))
    back = frontend_origin(origin) + "/"
    app_origin = sites.pick_app_origin(urlsplit(origin).netloc)
    target = f"{app_origin}/oidc/total_logout?{urlencode({'next': back})}" if app_origin else back
    response = _secured(_redirect(target), origin=origin)
    _delete_cookie(response, HANDLE_COOKIE, secure)
    return response


def _forget_private_values(digest: str) -> None:
    """Drop the signed-out user's ``ui.private`` values held in this process.

    ``LexUser.sign_out`` does it too, but a project may sign out through its own page, which
    loads this route without that event.
    """
    known = cached(digest)
    if known is None or known.identity is None:
        return
    from lex.lex_app.reflex.ui import context, private

    private.forget(context.User.from_profile(known.profile).id)


async def _blocked(scope: Mapping[str, Any]) -> Any:
    """``/auth/blocked``: the browser keeps no dashboard cookie here (no redirect loop)."""
    origin = request_origin(scope) or ""
    query = dict(parse_qsl(scope.get("query_string", b"").decode("latin-1")))
    page = (frontend_origin(origin) if origin else "") + with_marker(_safe_next(query.get("next")), None)
    return _page(
        200, "Cookies blocked",
        "This browser does not keep the dashboard's sign-in here, so it cannot stay signed in inside lex-app.",
        f"<a href=\"{html.escape(page, quote=True)}\" target=\"_blank\" rel=\"noopener\">Open the dashboard in its own tab</a>",
    )


#: The hand-off routes a GET (or HEAD) asks for; the sign-out itself is a POST (:func:`_logout`).
_ROUTES = {START_PATH: _start, HANDOFF_PATH: _handoff, LOGOUT_PATH: _logout_page, BLOCKED_PATH: _blocked}


def _guarded(scope: Mapping[str, Any]) -> dict[str, Any]:
    """The event socket's scope with no cookie, and the binding's digest as ``X-Lex-Binding``."""
    from lex.authentication.dashboards.handoff import digest as digest_of

    headers = _scope_headers(scope)
    origin = request_origin(scope)
    secure = _secure(origin) if origin else _scheme(headers, scope.get("scheme", "http")) == "https"
    handle = _cookie(headers, HANDLE_COOKIE, secure)
    kept = [(k, v) for k, v in scope.get("headers") or [] if k.lower() not in (b"cookie", BINDING_HEADER.encode())]
    if handle:
        kept.append((BINDING_HEADER.encode(), digest_of(handle).encode()))
    return {**scope, "headers": kept}


#: How long an upload's sender is remembered for its handler to compare (it starts within moments). An upload
#: that came with another person's sign-in keeps the tab's uploads refused this long: a handler cannot tell which
#: request it serves, so none of them is taken while a foreign one may still be waiting.
UPLOAD_SECONDS = 60.0
#: The most uploads one tab may have waiting for their handler; more are refused (429).
UPLOADS_PER_TAB = 16
#: The most tabs with uploads waiting in one process; more are refused (429) until some are done.
UPLOAD_TABS_LIMIT = 10_000
#: Per tab token: the binding digest each upload waiting for its handler was sent with, and when -- oldest first.
#: ``None`` for an upload a two-port development run could not send the handle cookie with.
_UPLOADS: dict[str, list[tuple[str | None, float]]] = {}


def _note_upload(tab: str, sent_with: str | None, now: float) -> bool:
    """Remember that an upload for ``tab`` came with ``sent_with``; ``False`` when there are too many waiting."""
    with _LOCK:
        waiting = [one for one in _UPLOADS.get(tab, []) if now - one[1] < UPLOAD_SECONDS]
        if len(waiting) >= UPLOADS_PER_TAB:
            _UPLOADS[tab] = waiting
            return False
        if tab not in _UPLOADS and len(_UPLOADS) >= UPLOAD_TABS_LIMIT:
            for other in [t for t, ones in _UPLOADS.items() if all(now - one[1] >= UPLOAD_SECONDS for one in ones)]:
                del _UPLOADS[other]
            if len(_UPLOADS) >= UPLOAD_TABS_LIMIT:
                return False
        _UPLOADS[tab] = [*waiting, (sent_with, now)]
        return True


def upload_sent_by(state: Any, tab: str) -> bool:
    """Whether the upload ``state``'s tab is receiving was sent by the person signed in on that tab.

    ``uploads.receive`` asks before it reads a byte. Reflex's upload route builds the event from the
    tab's client token alone, so the person is the tab's -- whoever holds the token. The ASGI layer
    noted the binding each upload request came with (its handle cookie, digested as on the event
    socket); every upload waiting for ``tab`` must have come with the tab's own, and one of them is
    then taken. A handler cannot tell which of the waiting requests it serves, so while one that came
    with another sign-in (or none) waits -- at most :data:`UPLOAD_SECONDS` -- every upload to the tab
    is refused. In a two-port development run the browser cannot send the cookie to the backend's
    port: an upload without one is the tab's own there, never when deployed or on one port. A state
    without a binding -- no lex-app sign-in on it, as under ``ui.testing`` -- has nothing to compare.
    """
    own = binding_digest(state)
    if not own:
        return True
    now = time.monotonic()
    with _LOCK:
        waiting = [one for one in _UPLOADS.get(tab, []) if now - one[1] < UPLOAD_SECONDS]
        if not waiting or any(sent is not None and sent != own for sent, _ in waiting):
            if waiting:
                _UPLOADS[tab] = waiting
            else:
                _UPLOADS.pop(tab, None)
            return False
        if waiting[1:]:
            _UPLOADS[tab] = waiting[1:]
        else:
            _UPLOADS.pop(tab, None)
        return True


_UI_UPLOAD: list[str] = []


def _ui_upload_handler() -> str:
    """The name Reflex's upload route is sent for lex.ui's file fields (``State.ui_upload``)."""
    if not _UI_UPLOAD:
        from reflex.utils.format import format_event_handler

        from lex.lex_app.reflex.ui.state import State

        _UI_UPLOAD.append(format_event_handler(State.ui_upload))
    return _UI_UPLOAD[0]


def _upload_sender(scope: Mapping[str, Any]) -> str | None:
    """The binding digest an upload request came with (``""``: none; ``None``: none could be sent, see
    :func:`upload_sent_by`)."""
    from lex.authentication.dashboards.handoff import digest as digest_of

    headers = _scope_headers(scope)
    origin = request_origin(scope)
    secure = _secure(origin) if origin else _scheme(headers, scope.get("scheme", "http")) == "https"
    handle = _cookie(headers, HANDLE_COOKIE, secure)
    if handle:
        return digest_of(handle)
    return None if not single_port() and not sites.is_deployed() else ""


async def _refuse(scope: Any, receive: Any, send: Any, status: int, words: str) -> None:
    from starlette.responses import PlainTextResponse

    await _secured(PlainTextResponse(words, status_code=status))(scope, receive, send)


def transformer(app: Any) -> Any:
    """The ASGI layer: the hand-off routes, and the guard on the event socket and the upload route (see the module)."""
    from lex.lex_app.reflex.ui import workspace

    event_path = _event_path()
    upload_path = _upload_path()

    async def asgi(scope: Any, receive: Any, send: Any) -> None:
        kind = scope.get("type")
        if kind not in ("http", "websocket"):
            await app(scope, receive, send)
            return
        path = scope.get("path") or ""
        if kind == "http" and path in _ROUTES and scope.get("method") in ("GET", "HEAD"):
            response = await _ROUTES[path](scope)
            await response(scope, receive, send)
            return
        if kind == "http" and path == LOGOUT_PATH and scope.get("method") == "POST":
            response = await _logout(scope, await _read_body(receive, _SIGN_OUT_BODY_LIMIT))
            await response(scope, receive, send)
            return
        if kind == "http" and path.startswith(workspace.FILES_PREFIX) and scope.get("method") in ("GET", "HEAD"):
            response = await workspace.serve(scope)
            await response(scope, receive, send)
            return
        if kind == "http" and path.startswith(workspace.PREVIEW_PREFIX) and scope.get("method") in ("GET", "HEAD"):
            response = await workspace.serve_preview(scope)
            await response(scope, receive, send)
            return
        if kind == "http" and path == upload_path:
            headers = _scope_headers(scope)
            tab = _header(headers, "reflex-client-token")
            # Only lex.ui's own upload handler takes the notes up (``uploads.receive``); a project's raw Reflex
            # upload handler never would, so its uploads are not noted: they neither fill the tab's quota nor wait.
            ours = _header(headers, "reflex-event-handler") == _ui_upload_handler()
            if ours and tab and not _note_upload(tab, _upload_sender(scope), time.monotonic()):
                await _refuse(scope, receive, send, 429, "Too many uploads are waiting. Try again in a moment.")
                return
            scope = _guarded(scope)
        if path == event_path or path.startswith(event_path.rstrip("/") + "/"):
            scope = _guarded(scope)
        await app(scope, receive, send)

    asgi.lex_session = True  # type: ignore[attr-defined]
    return asgi


# -- exports bound to the user (decision E10) -------------------------------------------


def _state_principal(state: Any) -> str:
    who = identity(state)
    return who.sub if who is not None else ""


async def _request_principal(request: Any) -> str:
    from lex.authentication.dashboards.handoff import digest as digest_of

    scope = request.scope
    origin = request_origin(scope)
    secure = _secure(origin) if origin else request.url.scheme == "https"
    handle = _cookie(_scope_headers(scope), HANDLE_COOKIE, secure)
    if not handle:
        return ""
    known = await standing(digest_of(handle))
    return known.identity.sub if known.identity is not None else ""


def proxy_auth() -> Any:
    """The ``ProxyAuth`` RFDS's open path is configured with. Its headers are never read -- the
    identity resolver answers first -- so only the sign-in URL matters, for a session RFDS meets
    without a binding (lex-app's middleware has normally sent it through the hand-off already)."""
    from rfds.auth import ProxyAuth

    return ProxyAuth(sign_in_url=START_PATH, issuer="lex")


def install(app: Any) -> None:
    """Sign-in for ``app``: the ASGI layer outermost, the middleware first, RFDS's resolvers.

    ``create_app`` calls it before ``rfds.install``, so this middleware runs before RFDS's
    ``PolicyMiddleware``.
    """
    from rfds.auth import set_identity_resolver
    from rfds.platform.tickets import set_principal_resolvers

    # The state that records whom a tab's states were filled for (``ui.tabs``) exists before any tab's tree does.
    from lex.lex_app.reflex.ui import state as _ui_state  # noqa: F401

    transformers = list(app.api_transformer or [])
    if not any(getattr(t, "__name__", "") == "transformer" and t is transformer for t in transformers):
        transformers.append(transformer)
    app.api_transformer = transformers
    app.add_middleware(LexSessionMiddleware(), index=0)
    set_identity_resolver(identity)
    set_principal_resolvers(state=_state_principal, request=_request_principal)


__all__ = [
    "AUD",
    "BINDING_HEADER",
    "CHECK_SECONDS",
    "HANDLE_COOKIE",
    "LexSessionMiddleware",
    "NONCE_COOKIE",
    "Standing",
    "access_token",
    "binding_digest",
    "forget",
    "frontend_origin",
    "identity",
    "install",
    "marker_cleanup",
    "navigate",
    "profile",
    "proxy_auth",
    "request_origin",
    "sign_in_url",
    "sign_out_hops",
    "sign_out_token",
    "sign_out_url",
    "standing",
    "transformer",
    "with_marker",
]
