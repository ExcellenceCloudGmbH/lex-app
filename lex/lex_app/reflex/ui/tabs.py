"""Whose a browser tab is: when another person signs in on it, everything it held for the last one ends.

Reflex keys a tab's states by a client token the tab keeps in ``sessionStorage``, and a sign-in does not change it:
a sign-in that ended without lex-app's sign-out (it timed out, the person signed out of lex-app around a framed
dashboard, a project's own sign-out page) leaves the tab's states for whoever signs in next. So the server keeps the
answer, not the browser. The tab's states record the person they were filled for (``ui.State._ui_for``), and before
an event of another person runs, lex-app's session middleware calls :func:`hand_over`:

* the tab's whole state tree goes back to its defaults -- lex.ui's states and the project's own raw ``rx.State``
  fields alike (Reflex's shared states, ``rx.SharedState``, are shared by design and are left alone);
* :func:`forget_tab` ends what this process keeps for the tab: every run is stopped and superseded, so a job still
  running writes, says and marks nothing more there and runs no ``on_end``; its private values, workspace areas,
  review keys, followed runs, queue rows, lines and kept table rows go.

A run checks the tab's person again each time it writes (``handlers._theirs``), so a run in another backend process,
whose stores this process cannot reach, writes nothing either. A lex.ui opener that meets another person on the tab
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


async def start_over(root: Any) -> None:
    """Put every state of the tab's tree back to its defaults (call holding the tab's lock).

    Each state is loaded first (a state manager that keeps a tab's states apart, Redis, holds only those an event
    used), then reset. The root state's own fields (whether the page is hydrated, its links to shared states) and
    every ``rx.SharedState`` -- shared between tabs by design -- are left as they are. A state that cannot be loaded
    or reset is logged and skipped: the others still start over.
    """
    shared = _shared_base()

    def own(cls: Any) -> bool:
        return shared is None or not issubclass(cls, shared)

    def below(cls: Any):
        for sub in cls.get_substates():
            if own(sub):
                yield sub
                yield from below(sub)

    for cls in below(type(root)):
        try:
            await root.get_state(cls)
        except Exception:  # noqa: BLE001 - logged; the rest of the tree still starts over
            logger.exception("lex.ui: the state %s could not be loaded to start over", cls.__name__)
    for child in list(root.substates.values()):
        if not own(type(child)):
            continue
        try:
            child.reset()
        except Exception:  # noqa: BLE001
            logger.exception("lex.ui: the state %s could not start over", type(child).__name__)


async def hand_over(root: Any, person: str, tokens: Any) -> bool:
    """The tab of ``root`` is ``person``'s from now on (lex-app's session middleware, before the event runs).

    When its states were filled for anybody else -- or for nobody known, a tree from before this was recorded -- the
    whole tree starts over and :func:`forget_tab` runs for each of ``tokens`` (the tab's client token as the event and
    as the router know it). Returns whether it did. Call holding the tab's lock.
    """
    from lex.lex_app.reflex.ui.state import State as UiState

    base = await root.get_state(UiState)
    if str(base._ui_for or "") == person:
        return False
    await start_over(root)
    for token in {str(one) for one in tokens if one}:
        forget_tab(token)
    (await root.get_state(UiState))._ui_for = person
    return True
