"""Whose a browser tab is: when another person signs in on it, everything it held for the last one ends.

Reflex keys a tab's states by a client token the tab keeps in ``sessionStorage``, and a sign-in does not change it:
a sign-in that ended without lex-app's sign-out (it timed out, the person signed out of lex-app around a framed
dashboard, a project's own sign-out page) leaves the tab's states for whoever signs in next. So the server keeps the
answer, not the browser. The tab's states record the person they were filled for (``ui.State._ui_for``), and before
an event of another person runs, lex-app's session middleware calls :func:`hand_over`:

* the tab's whole state tree goes back to its defaults -- lex.ui's states and the project's own raw ``rx.State``
  fields alike; its links to Reflex's shared states end (the shared states themselves, ``rx.SharedState``, are
  shared by design and are left alone);
* :func:`forget_tab` ends what this process keeps for the tab: every run is stopped and superseded, so a job still
  running writes, says and marks nothing more there and runs no ``on_end``; its private values, workspace areas,
  review keys, followed runs, queue rows, lines and kept table rows go.

A run checks the tab's person again before everything that reaches the tab (``handlers._keeps_tab``: its writes,
progress, lines, results, toasts, refusals, ending and ``on_end``), so a run in another backend process, whose stores
this process cannot reach, writes and says nothing either. A lex.ui opener that meets another person on the tab
(``state._answers_for``, for a resolver of the project's own) calls :func:`forget_tab` and starts a new visit.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def forget_tab(token: str) -> None:
    """Another person signed in on tab ``token``: end everything this process keeps for it (see the module)."""
    if not token:
        return
    from lex.lex_app.reflex.ui import follow, private, queues, review, runs, state
    from lex.lex_app.reflex.ui.pages import rows_table

    runs.forget_tab(token)
    private.forget_tab(token)                   # and the tab's workspace areas, staged files and their links
    review.forget_tab(token)
    follow.forget_tab(token)
    queues.forget_tab(token)
    rows_table.forget_rows(tab=token)
    for key in [one for one in state._FRAME_DECIDED if one[0] == token]:
        state._FRAME_DECIDED.pop(key, None)


def _shared_base() -> Any:
    try:
        from reflex.istate.shared import SharedStateBaseInternal
    except Exception:  # noqa: BLE001 - a Reflex without shared states
        return None
    return SharedStateBaseInternal


async def _own_states(root: Any) -> list:
    """Every state of the tab's tree but the root and the shared ones, loaded (call holding the tab's lock).

    A state manager that keeps a tab's states apart (Redis) holds only those an event used: each is loaded first. One
    that cannot be loaded is logged and skipped.
    """
    shared = _shared_base()

    def own(cls: Any) -> bool:
        return shared is None or not issubclass(cls, shared)

    def below(cls: Any):
        for sub in cls.get_substates():
            if own(sub):
                yield sub
                yield from below(sub)

    found = []
    for cls in below(type(root)):
        try:
            found.append(await root.get_state(cls))
        except Exception:  # noqa: BLE001 - logged; the rest of the tree still counts
            logger.exception("lex.ui: the state %s of a tab could not be loaded", cls.__name__)
    return found


def _cached(state: Any) -> list:
    """``state``'s computed vars whose value it holds computed (a cached ``@rx.var``)."""
    return [cvar for cvar in type(state).computed_vars.values() if cvar._cache_attr in state.__dict__]


def _at_defaults(state: Any) -> bool:
    """Whether ``state``'s own fields all hold their defaults (the router's aside) and no computed value is held: a
    cached ``@rx.var`` may read outside the fields (the signed-in person's rows), so a filled cache is data."""
    from reflex_base.constants import ROUTER_VARS

    if _cached(state):
        return False
    fields = state.get_fields()
    for name in state.base_vars:
        if name in ROUTER_VARS:
            continue
        field = fields[name]
        default = field.default_factory() if field.default_factory else field.default
        if getattr(state, name) != default:
            return False
    for name, default in type(state).backend_vars.items():
        if name not in state.inherited_backend_vars and state._backend_vars.get(name, default) != default:
            return False
    return True


async def holds_data(root: Any) -> bool:
    """Whether any state of the tab's tree holds something other than its defaults (call holding the tab's lock)."""
    return not all(_at_defaults(one) for one in await _own_states(root))


async def start_over(root: Any) -> None:
    """Put every state of the tab's tree back to its defaults (call holding the tab's lock).

    The root state's own fields (whether the page is hydrated) and every ``rx.SharedState`` -- shared between tabs by
    design, so resetting it would reset it for everyone -- are left as they are; the tab's links to shared states are
    dropped first (:func:`_unlink_shared`). A state that cannot be reset is logged and skipped: the others still
    start over.
    """
    await _unlink_shared(root)
    for state in await _own_states(root):
        try:
            _reset_one(state)                       # each on its own: its substates are in the list too
        except Exception:  # noqa: BLE001
            logger.exception("lex.ui: the state %s could not start over", type(state).__name__)


def _reset_one(state: Any) -> None:
    """``state``'s own fields back to their defaults, as Reflex's ``reset`` does, without its substates -- and every
    computed value it holds dropped (Reflex's ``reset`` keeps them): a cached ``@rx.var`` reading outside the fields
    (the signed-in person's rows) is computed anew for the next person and sent with the next delta."""
    import copy

    for name, cvar in type(state).computed_vars.items():
        cvar.mark_dirty(state)
        state.dirty_vars.add(name)

    from reflex_base.constants import ROUTER_VARS

    fields = state.get_fields()
    for name in state.base_vars:
        if name in ROUTER_VARS:
            continue
        field = fields[name]
        setattr(state, name, field.default_factory() if field.default_factory else copy.deepcopy(field.default))
    for name, value in type(state).backend_vars.items():
        if name not in state.inherited_backend_vars:
            setattr(state, name, copy.deepcopy(value))


async def _unlink_shared(root: Any) -> None:
    """The tab's links to shared states (``rx.SharedState._link_to``) end: the shared state stops sending its changes
    to this tab, and the tab's own copy is shown again. A project links again in a handler of the new person."""
    links = dict(getattr(root, "_reflex_internal_links", None) or {})
    for name in links:
        try:
            linked = await root.get_state(root.get_class_substate(name))
            await linked._unlink()
        except Exception:  # noqa: BLE001 - logged; the link goes all the same
            logger.exception("lex.ui: the tab's link to the shared state %s could not be ended", name)
            (getattr(root, "_reflex_internal_links", None) or {}).pop(name, None)


async def hand_over(root: Any, person: str, tokens: Any) -> bool:
    """The tab of ``root`` is ``person``'s from now on (lex-app's session middleware, before the event runs).

    The tab's states record whom they were filled for (``ui.State._ui_for``). The record is written again by every
    event of that person, so it lives exactly as long as the tree it describes: a state manager that expires each
    state on its own (Redis: one key and one time-to-live per state, renewed when an event writes it) renews the
    record with every event, so it is always the last of the tree's keys to expire -- a quiet hour never takes the
    record and leaves the person's states.

    Another person: the whole tree starts over and :func:`forget_tab` runs for each of ``tokens`` (the tab's client
    token as the event and as the router know it). No record (a new tab, or one whose states all expired): the tree is
    taken as the person's only when every state holds its defaults -- nobody's data is in it -- and starts over
    otherwise (a record lost on its own, as an eviction under memory pressure can); what this process keeps for the tab
    is forgotten either way. Returns whether the tab changed hands. Call holding the tab's lock.
    """
    from lex.lex_app.reflex.ui.state import State as UiState

    base = await root.get_state(UiState)
    held = str(base._ui_for or "")
    if held == person:
        base._ui_for = person                   # written again: the record's lifetime is the tree's
        return False
    if held or await holds_data(root):
        await start_over(root)
    for token in {str(one) for one in tokens if one}:
        forget_tab(token)
    (await root.get_state(UiState))._ui_for = person
    return True
