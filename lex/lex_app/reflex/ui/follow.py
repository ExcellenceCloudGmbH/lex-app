"""``ui.follow(State.job)``: a page shows the person's run of a job going in another tab, until it ends.

The job wrapper tells this module when a run starts, reports progress and ends (:func:`began`, :func:`progressed`,
:func:`ended`), per person, job and tab, in this process's memory. A load that returns ``ui.follow(State.job)``
starts following (:func:`start`): the tab marks the job running with a mark of the follow's own, beside any run of
the tab's, and shows the other tab's progress, so every view of the job (its button's spinner, a form's progress,
Stop) shows it too; the follow removes its own mark, and only it, when it ends. lex-app's frame sends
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
#: The running mark a follow places for the run it shows: the call a job without arguments marks (``""``), so every
#: view of the job shows it running; the follow removes the one it placed, and only that one, when it ends.
FOLLOWED = ""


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


def _show(state: Any, key: str, others: dict, place: bool = False) -> None:
    """The tab's marks for ``key`` say the other tab's run: its progress -- and, as the follow starts (``place``), one
    running mark of its own beside the tab's own runs' marks. Hold the tab's lock."""
    fraction, message = max(others.values())
    if place:
        running = dict(state.ui_running)
        state.ui_running = {**running, key: [*running.get(key, []), FOLLOWED]}
    state.ui_progress = {**dict(state.ui_progress), key: fraction}
    state.ui_progress_message = {**dict(state.ui_progress_message), key: message}


def _unmark(state: Any, key: str) -> None:
    """The follow's own running mark goes -- one, the one it placed: a run of this tab keeps its own marks, and its
    progress while it runs. Hold the tab's lock."""
    running = dict(state.ui_running)
    left = list(running.get(key, []))
    if FOLLOWED in left:
        left.remove(FOLLOWED)
    if left:
        running[key] = left
        state.ui_running = running
        return
    if key in running:
        running.pop(key)
        state.ui_running = running
    for name in ("ui_progress", "ui_progress_message"):
        values = dict(getattr(state, name))
        if key in values:
            values.pop(key)
            setattr(state, name, values)


def leave_all(state: Any, token: str) -> None:
    """A new visit: each followed run's own mark goes (the marks of a run of this tab stay). The caller then forgets
    what was followed. Hold the tab's lock."""
    for key in dict(state._ui_following):
        _unmark(state, key)


def start(state: Any, item: Any, ident: str, session: Any, load: Any) -> None:
    """A load (``ident``, the handler ``load``) returned ``ui.follow``: show the person's run going in another tab, if
    one goes; nothing when none does. Hold the tab's lock."""
    token = _token()
    others = running_elsewhere(session.user.id if session is not None else "", item.key, token)
    if not others or _own(state, item.key, token):
        return
    # Followed already (the load ran again in the same visit: a reconnect, Try again): its one mark is there.
    placed = item.key in dict(state._ui_following)
    _LOADS[ident] = load
    state._ui_following = {**dict(state._ui_following), item.key: ident}
    state.ui_following = sorted(state._ui_following)
    _show(state, item.key, others, place=not placed)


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
        _unmark(state, key)                 # its own mark, always: a run of this tab keeps its own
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
