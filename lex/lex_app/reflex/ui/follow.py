"""``ui.follow(State.job)``: a page shows the person's run of a job going in another tab, until it ends.

The job wrapper tells this module when a run starts, reports progress and ends (:func:`began`, :func:`progressed`,
:func:`ended`), per person, job and tab, in this process's memory. A load that returns ``ui.follow(State.job)``
starts following (:func:`start`): the tab's own marks for that job -- running, its progress -- show the other tab's
run, so every view of the job (its button's spinner, a form's progress, Stop) shows it too. lex-app's frame sends
``State.ui_follow_tick`` every two seconds while something is followed (:func:`tick`); when the run has ended the
follow ends and the load that followed runs again.
"""

from __future__ import annotations

import threading
from typing import Any

#: (person, job key) -> tab -> [runs going, fraction, message].
_RUNS: dict[tuple[str, str], dict[str, list]] = {}
_LOCK = threading.Lock()
#: Load id -> the load, for the loads that followed a run: they run again when it ends.
_LOADS: dict[str, Any] = {}
#: Seconds between two ticks of the frame while a run is followed.
TICK_SECONDS = 2


def began(owner: str, key: str, token: str) -> None:
    """A run of the job ``key`` started in tab ``token`` for ``owner``."""
    if not owner or not token:
        return
    with _LOCK:
        one = _RUNS.setdefault((owner, key), {}).setdefault(token, [0, 0.0, ""])
        one[0] += 1


def progressed(owner: str, key: str, token: str, report: Any) -> None:
    """The run said how far it is."""
    with _LOCK:
        one = _RUNS.get((owner, key), {}).get(token)
        if one is not None:
            one[1], one[2] = float(report.fraction), str(report.message)


def ended(owner: str, key: str, token: str) -> None:
    """A run of ``key`` in tab ``token`` ended."""
    with _LOCK:
        runs = _RUNS.get((owner, key))
        one = runs.get(token) if runs else None
        if one is None:
            return
        one[0] -= 1
        if one[0] <= 0:
            runs.pop(token, None)
        if not runs:
            _RUNS.pop((owner, key), None)


def running_elsewhere(owner: str, key: str, token: str) -> dict[str, tuple[float, str]]:
    """The person's runs of ``key`` going in tabs other than ``token``: tab -> (fraction, message)."""
    with _LOCK:
        return {tab: (one[1], one[2]) for tab, one in dict(_RUNS.get((owner, key), {})).items() if tab != token}


def _token() -> str:
    from reflex_base.event.context import EventContext

    return str(EventContext.get().token or "")


def _own(state: Any, key: str, token: str) -> bool:
    """Whether this tab runs ``key`` itself (its marks are its own run's)."""
    from lex.lex_app.reflex.ui import runs

    with runs._LOCK:
        return any(tab == token and name == key for tab, name, _ in runs._ACTIVE)


def _show(state: Any, key: str, others: dict) -> None:
    """The tab's marks for ``key`` say the other tab's run: running, with its progress. Hold the tab's lock."""
    fraction, message = max(others.values())
    state.ui_running = {**dict(state.ui_running), key: [""]}
    state.ui_progress = {**dict(state.ui_progress), key: fraction}
    state.ui_progress_message = {**dict(state.ui_progress_message), key: message}


def _unmark(state: Any, key: str) -> None:
    """The followed run's marks go (only those: this tab ran none of its own). Hold the tab's lock."""
    for name in ("ui_running", "ui_progress", "ui_progress_message"):
        values = dict(getattr(state, name))
        if key in values:
            values.pop(key)
            setattr(state, name, values)


def leave_all(state: Any, token: str) -> None:
    """A new visit: each followed run's marks go -- except where this tab runs that job itself (its marks are then its
    own run's). The caller then forgets what was followed. Hold the tab's lock."""
    for key in dict(state._ui_following):
        if not _own(state, key, token):
            _unmark(state, key)


def start(state: Any, item: Any, ident: str, session: Any, load: Any) -> None:
    """A load (``ident``, the handler ``load``) returned ``ui.follow``: show the person's run going in another tab, if
    one goes; nothing when none does. Hold the tab's lock."""
    token = _token()
    others = running_elsewhere(session.user.id if session is not None else "", item.key, token)
    if not others or _own(state, item.key, token):
        return
    _LOADS[ident] = load
    state._ui_following = {**dict(state._ui_following), item.key: ident}
    state.ui_following = sorted(state._ui_following)
    _show(state, item.key, others)


async def tick(state: Any) -> list:
    """The frame's tick: each followed run's progress again; a run that ended stops being followed, and the load that
    followed it runs again (as a refresh: no skeleton). Returns those loads' events. Called holding the tab's lock."""
    from lex.lex_app.reflex.ui import context, handlers

    following = dict(state._ui_following)
    if not following:
        return []
    token, owner = _token(), context.user_id_of(state)
    again: list = []
    for key, ident in list(following.items()):
        others = running_elsewhere(owner, key, token)
        if others and not _own(state, key, token):
            _show(state, key, others)
            continue
        following.pop(key)
        if not _own(state, key, token):
            _unmark(state, key)
        load = _LOADS.get(ident)
        if load is not None:
            event = await handlers.rerun(state, ident, load)
            if event is not None:
                again.append(event)
    state._ui_following = following
    state.ui_following = sorted(following)
    return again


def cancel(state: Any, key: str) -> int:
    """Stop pressed here: the person's followed run of ``key`` in another tab stops too (at its next yield)."""
    from lex.lex_app.reflex.ui import context, runs

    if key not in dict(state._ui_following):
        return 0
    owner = context.user_id_of(state)
    return sum(runs.request_cancel(tab, key) for tab in running_elsewhere(owner, key, _token()))


def forget_tab(token: str) -> None:
    """Another person signed in on tab ``token``: its runs are no longer followed from the last person's other tabs
    (they were stopped, see ``tabs.forget_tab``)."""
    with _LOCK:
        for place in list(_RUNS):
            _RUNS[place].pop(token, None)
            if not _RUNS[place]:
                _RUNS.pop(place, None)


def clear() -> None:
    """Forget every run (tests)."""
    with _LOCK:
        _RUNS.clear()
    _LOADS.clear()
