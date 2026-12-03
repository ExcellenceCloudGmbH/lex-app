"""The signed-in user's Keycloak permissions, as permission strings -- and the check that grants by them.

lex-app's permissions are Keycloak UMA grants, the same ones the grid and the REST API enforce. A
handler or a piece of UI gated by a permission *string* reads them here, one string per model-wide
grant (decision D3)::

    "<app_label>.<ModelName>:<scope>"      e.g. "lex_app.Fund:edit"

:func:`permission` spells one for a model, so a page never types it, and :func:`requires` is the
check a raw Reflex handler is guarded with::

    from lex.lex_app.reflex import access, lex_event

    class FundDashboard(rx.State):
        @lex_event(auth=access.requires(access.permission(Fund, "edit")))
        async def revalue(self): ...

RFDS's own ``rfds.auth.requires()`` never grants under lex-app: it reads roles and groups from the
sign-in, which a lex-app sign-in does not carry, so :func:`~lex.lex_app.reflex.auth.lex_event`
refuses it and names :func:`requires`. RFDS's UI checks -- ``rfds.auth.can("x")``, the side
navigation's ``NavItem(permission=...)`` -- and ``rfds.auth.permissions_of`` ask a resolver for the
strings an identity holds; lex-app installs :func:`lex_permission_resolver`.

Keycloak is asked over HTTP with the user's access token, which a resolver -- synchronous, given
only the identity -- cannot do. So the grants are fetched in an event and remembered for that
identity: by :class:`LexAccessState` on every page load (RFDS's ``AccessState`` then loads from
them), by :class:`GrantsRefreshMiddleware` before every event once they are a minute old -- it runs
before RFDS's ``PolicyMiddleware``, so no handler's check reads grants older than that -- and by
:func:`requires` itself (:func:`fresh_grants`). A grant scoped to single records does not open the
whole model, exactly as in :func:`~lex.lex_app.reflex.auth.has_permission`.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Awaitable, Callable, Iterable, Mapping

import reflex as rx
from reflex.middleware import Middleware

#: How long remembered grants answer for an identity. Every page load, and
#: every event once they are older than :data:`GRANTS_REFRESH_SECONDS`,
#: refreshes them; this bounds how long a withdrawn grant keeps answering.
GRANTS_TTL_SECONDS = 300.0

#: How old remembered grants may get before an event refreshes them first.
GRANTS_REFRESH_SECONDS = 60.0

_GRANTS: dict[str, tuple[float, frozenset[str]]] = {}
_LOCK = threading.Lock()


def resource_name(target: Any) -> str:
    """A Keycloak resource name: as given, or the one lex-app registers for a model."""
    from lex.lex_app.reflex.auth import _resource_name

    return _resource_name(target)


def permission(target: Any, scope: str = "read") -> str:
    """The RFDS permission string for ``scope`` on a model (or a Keycloak resource name)."""
    if not scope or ":" in scope:
        raise ValueError(f"permission() takes a Keycloak scope such as 'read', got {scope!r}")
    return f"{resource_name(target)}:{scope}"


def permission_strings(permissions: Iterable[Mapping[str, Any]]) -> frozenset[str]:
    """The RFDS permission strings for a list of Keycloak UMA grants (model-wide grants only)."""
    strings = set()
    for grant in permissions or ():
        if not isinstance(grant, Mapping) or grant.get("resource_set_id") is not None:
            continue
        name = grant.get("rsname")
        if not isinstance(name, str) or not name:
            continue
        for scope in grant.get("scopes") or ():
            if isinstance(scope, str) and scope:
                strings.add(f"{name}:{scope}")
    return frozenset(strings)


def identity_key(identity: Any) -> str:
    """Who grants are remembered for: issuer and subject, never the e-mail address."""
    if identity is None or not getattr(identity, "sub", ""):
        return ""
    return f"{getattr(identity, 'issuer', '') or ''}|{identity.sub}"


def remember_grants(identity: Any, permissions: Iterable[Mapping[str, Any]], *, now: float | None = None) -> frozenset[str]:
    """Remember ``identity``'s grants for the resolver; returns their strings."""
    key = identity_key(identity)
    strings = permission_strings(permissions)
    if key:
        with _LOCK:
            _GRANTS[key] = (time.monotonic() if now is None else now, strings)
    return strings


def grants_age(identity: Any, *, now: float | None = None) -> float | None:
    """Seconds since ``identity``'s grants were remembered; ``None`` when never."""
    key = identity_key(identity)
    with _LOCK:
        entry = _GRANTS.get(key) if key else None
    if entry is None:
        return None
    return (time.monotonic() if now is None else now) - entry[0]


def forget_grants(identity: Any = None) -> None:
    """Forget one identity's remembered grants, or everyone's."""
    with _LOCK:
        if identity is None:
            _GRANTS.clear()
        else:
            _GRANTS.pop(identity_key(identity), None)


def lex_permission_resolver(identity: Any, *, now: float | None = None) -> frozenset[str]:
    """RFDS's permission resolver: the grants last loaded for ``identity``, while fresh.

    Fails closed: an identity nothing was loaded for, or loaded for too long
    ago, holds no permission until its next page load fetches them again.
    """
    key = identity_key(identity)
    if not key:
        return frozenset()
    with _LOCK:
        entry = _GRANTS.get(key)
    if entry is None:
        return frozenset()
    loaded_at, strings = entry
    current = time.monotonic() if now is None else now
    if current - loaded_at > GRANTS_TTL_SECONDS:
        return frozenset()
    return strings


def install_permission_resolver() -> None:
    """Make RFDS resolve permissions from Keycloak's grants (run by ``create_app``)."""
    from rfds.auth import set_permission_resolver

    set_permission_resolver(lex_permission_resolver)


async def fresh_grants(state: Any) -> frozenset[str]:
    """The permission strings the user of ``state`` holds, loaded again first once they are a minute old.

    What :func:`requires` and :class:`GrantsRefreshMiddleware` read. Fails closed: nobody signed in
    holds none; if Keycloak or the sign-in cannot be asked, the grants stay as remembered, and grants
    nobody could refresh for :data:`GRANTS_TTL_SECONDS` count as none.
    """
    from rfds.auth import current_identity

    from lex.lex_app.reflex.auth import current_permissions

    identity = current_identity(state)
    if not identity_key(identity):
        return frozenset()
    age = grants_age(identity)
    if age is None or age > GRANTS_REFRESH_SECONDS:
        try:
            remember_grants(identity, await current_permissions(state))
        except Exception:  # noqa: BLE001 - could not be asked: what was remembered stays
            pass
    return lex_permission_resolver(identity)


def requires(*permissions: str, any_of: bool = False) -> Callable[[Any], Awaitable[bool]]:
    """A check for :func:`~lex.lex_app.reflex.auth.lex_event`'s ``auth=``: the user holds every permission string.

    Write the strings with :func:`permission`; ``any_of=True`` asks for one of them instead of all::

        @lex_event(auth=requires(permission(Fund, "edit")))
        async def revalue(self): ...

        @lex_event(auth=requires(permission(Fund, "edit"), permission(Fund, "create"), any_of=True))
        async def copy(self): ...

    It reads lex-app's Keycloak grants, at most a minute old (:func:`fresh_grants`) -- which RFDS's
    ``rfds.auth.requires()`` cannot. Only a model-wide grant counts. It fails closed: no sign-in,
    no such grant, or a caller that is not a browser session is a denial, shown as RFDS's "not
    permitted" toast, and the handler never runs. When not to use it: inside a ``ui.State`` write
    ``requires=ui.edit(Fund)`` on the handler; for one model and scope,
    :func:`~lex.lex_app.reflex.auth.has_permission` is the same check.
    """
    needed = tuple(permissions)
    if not needed or not all(isinstance(one, str) and one.count(":") == 1 and all(one.split(":"))
                             for one in needed):
        raise ValueError(f"access.requires() takes permission strings such as permission(Fund, \"edit\") "
                         f"('<app_label>.<Model>:<scope>'); got {needed!r}")

    async def check(ctx: Any) -> bool:
        surface = getattr(ctx, "surface", "browser")
        if str(getattr(surface, "value", surface) or "browser") != "browser":
            return False                    # an agent's call carries no lex-app grants
        held = await fresh_grants(getattr(ctx, "state", None) or ctx)
        return any(one in held for one in needed) if any_of else all(one in held for one in needed)

    check.__qualname__ = check.__name__ = (f"access.requires({', '.join(map(repr, needed))}"
                                           f"{', any_of=True' if any_of else ''})")
    return check


class GrantsRefreshMiddleware(Middleware):
    """Before an event: refresh the signed-in user's remembered grants once they are a minute old.

    ``create_app`` adds it right after the session middleware and **before** RFDS's
    ``PolicyMiddleware``, so every check that asks RFDS's resolver -- ``rfds.auth.permissions_of``,
    ``rfds.auth.principal()``, a project's own -- answers from grants at most
    :data:`GRANTS_REFRESH_SECONDS` old, also on a page left open past :data:`GRANTS_TTL_SECONDS`.
    The fetch is the provider's, cached per access token, so a refresh costs a Keycloak call at
    most once per token. It never stops an event: if anything fails, the grants stay as they were.
    """

    async def preprocess(self, app: Any, state: Any, event: Any) -> Any:
        try:
            await fresh_grants(state)
        except Exception:  # noqa: BLE001 - never stops an event
            pass
        return None

    async def postprocess(self, app: Any, state: Any, event: Any, update: Any) -> Any:
        return update


class LexAccessState(rx.State):
    """Loads the user's Keycloak grants, then RFDS's ``AccessState`` from them.

    Every :func:`~lex.lex_app.reflex.shell.lex_page` loads it, so ``rfds.auth.can``
    and the navigation's permissions are right on the first paint after the
    page's load events.
    """

    @rx.event
    async def load(self):
        """Fetch the grants for the signed-in user and hand over to RFDS's ``AccessState.load``."""
        from rfds.auth import AccessState, current_identity

        from lex.lex_app.reflex.auth import current_permissions

        identity = current_identity(self)
        if identity is not None:
            remember_grants(identity, await current_permissions(self))
            # RFDS's copy of the grants is filled here, in this event, before the page's opener runs (the last of its
            # load events): a page's check in the browser then never meets grants still on their way once the server
            # has granted the page (batch S, S1). The hand-off below loads it again, as RFDS expects of a page load.
            get_state = getattr(self, "get_state", None)
            if get_state is not None:
                await AccessState.load.fn(await get_state(AccessState))
        return AccessState.load       # the hand-off counter leaves with the page load (the session middleware)
