"""A handler's status: marks on the state, the in-process registry of jobs, and the view helpers."""

from __future__ import annotations

import ast
import asyncio
import collections
import contextlib
import dataclasses
import inspect
import os
import textwrap
import threading
import time
import uuid
from typing import Any

#: This backend process. A run started by a process that is gone is cleared (see :func:`sweep`).
BOOT = uuid.uuid4().hex

#: How long a load or a table may read before its part says "This is taking longer than usual.", in seconds
#: (``slow_after=`` on a page or a section changes it).
SLOW_AFTER_SECONDS = 30.0


def key_of(handler: Any) -> str:
    """The key a handler's status is kept under: ``State.handler``."""
    fn = getattr(handler, "fn", handler)
    return str(getattr(fn, "__ui_key__", None) or fn.__qualname__)


def arg_key(args: tuple, kwargs: dict) -> str:
    """The first argument as text ('' without arguments): which row a run is for, for the view."""
    values = [*args, *kwargs.values()]
    return str(values[0]) if values else ""


def call_key(fn: Any, args: tuple, kwargs: dict) -> str:
    """Every argument of one call as stable text: what makes two runs of a job the same run.

    The arguments are bound to ``fn``'s signature first, so ``export(2025, 1)`` and
    ``export(year=2025, month=1)`` are the same call; keyword order never matters.
    """
    try:
        bound = inspect.signature(fn).bind(None, *args, **kwargs)
        bound.apply_defaults()
        values = list(bound.arguments.items())[1:]          # without self
    except (TypeError, ValueError):                         # the body will fail on these arguments anyway
        values = [*enumerate(args), *sorted(kwargs.items(), key=lambda item: str(item[0]))]
    return repr(values)


# -- marks on the state (call while holding the user's lock) ---------------------------


def mark_started(s: Any, key: str, arg: str, press: bool = True) -> None:
    """A run of ``key`` for ``arg`` starts; ``press``: an action's or a job's (a load is no press)."""
    running = dict(s.ui_running)
    running[key] = [*running.get(key, []), arg]
    s.ui_running = running
    failed = dict(s.ui_failed)
    failed.pop(key, None)
    s.ui_failed = failed
    if hasattr(s, "ui_offers"):
        from lex.lex_app.reflex.ui import offers

        if key in s.ui_offers or key in s._ui_offers:   # a new run: the button the last one's refusal offered goes
            offers.note(s, key, ())
        if press:                                       # the next press: a toast's button goes with its toast
            offers.drop_toasts(s)
    busy = getattr(s, "_ui_busy", ())
    if key in busy:
        s._ui_busy = [one for one in busy if one != key]
    lines_clear(s, key)                                  # a new run: the lines the last one said go
    if key in getattr(s, "ui_interrupted", {}):          # a new run: the restart notice of the last one goes
        interrupted = dict(s.ui_interrupted)
        interrupted.pop(key, None)
        s.ui_interrupted = interrupted
    s._ui_boots = {**dict(s._ui_boots), f"{key}|{arg}": BOOT}


#: How long a left page's reset waits for the ``on_end`` a job's end sent (``_ui_holding``), in seconds: the browser
#: sends it back at once; a tab that lost it (closed, its socket gone meanwhile) is reset at its next page open after.
HOLDING_SECONDS = 120


def held(name: str) -> str:
    """An entry of the tab's ``_ui_drafting``/``_ui_holding`` for the state ``name``: stamped with this process and
    the time, so the entry of a process that ended -- or a held reset whose ``on_end`` never came -- is cleared at the
    tab's next page open (:func:`sweep`) instead of waiting until Reflex expires the stored state."""
    return f"{name}|{BOOT}|{int(time.time())}"


def held_name(entry: str) -> str:
    """The state's full name an entry of :func:`held` stands for."""
    return str(entry).split("|", 1)[0]


def held_names(entries: Any) -> set[str]:
    return {held_name(one) for one in entries or ()}


def drop_held(entries: Any, name: str) -> list[str]:
    """``entries`` without one entry for the state ``name`` (each entry is one working copy or one wait)."""
    out = list(entries or ())
    for index, one in enumerate(out):
        if held_name(one) == name:
            del out[index]
            break
    return out


def mark_progress(s: Any, key: str, report: Any) -> None:
    s.ui_progress = {**dict(s.ui_progress), key: float(report.fraction)}
    s.ui_progress_message = {**dict(s.ui_progress_message), key: str(report.message)}


def mark_finished(s: Any, key: str, arg: str, error: Any = None, in_place: bool = False) -> None:
    """One run of ``key`` for ``arg`` ended. ``error`` is how it failed -- the run's ``handlers.Outcome`` (a refusal
    is one), or a message -- and ``None`` when it did not: a failed run is marked as failed whatever its words, with
    its outcome's sentence (never empty)."""
    running = dict(s.ui_running)
    left = list(running.get(key, []))
    if arg in left:
        left.remove(arg)
    if left:
        running[key] = left
    else:
        running.pop(key, None)
        progress = dict(s.ui_progress)
        progress.pop(key, None)
        s.ui_progress = progress
        messages = dict(s.ui_progress_message)
        messages.pop(key, None)
        s.ui_progress_message = messages
    s.ui_running = running
    if error is not None and error != "":
        from lex.lex_app.reflex.ui import handlers

        told = error if isinstance(error, handlers.Outcome) else handlers.Outcome("error", "", str(error))
        note_failed(s, key, told)
        # A refusal's button (ui.Refuse(action=)) where the refusal is shown in place: a load's part (``in_place``),
        # a form's refusal above its submit (kept in ``ui_refused``). A press's refusal is a toast: its toast keeps it.
        if hasattr(s, "ui_offers") and (in_place or key in dict(getattr(s, "ui_refused", {}))):
            from lex.lex_app.reflex.ui import offers

            offers.note(s, key, told.action)
    if arg not in left:                     # another run with this key and argument keeps the record
        boots = dict(s._ui_boots)
        boots.pop(f"{key}|{arg}", None)
        s._ui_boots = boots
    if not left:                            # no run of it is left: the files it was handed are no longer in use
        from lex.lex_app.reflex.ui import uploads

        uploads.ended(s, key)


def note_failed(s: Any, key: str, told: Any) -> None:
    """``key``'s last run failed as ``told`` (a ``handlers.Outcome``): its sentence in ``ui_failed``, and whether it
    was a refusal (amber in place) or an error (red, with its reference) in ``ui_failed_refused`` (batch S, S18)."""
    s.ui_failed = {**dict(s.ui_failed), key: told.message}
    refused = [one for one in list(getattr(s, "ui_failed_refused", None) or []) if one != key]
    if told.kind != "error":
        refused.append(key)
    if hasattr(s, "ui_failed_refused") and refused != list(s.ui_failed_refused):
        s.ui_failed_refused = refused


def failed_refused(handler: Any) -> Any:
    """In a view: whether the last failure of ``handler`` was a refusal, not an error."""
    from lex.lex_app.reflex.ui.state import State

    return State.ui_failed_refused.contains(key_of(handler))


# -- the lines handlers said (ui.lines) -------------------------------------------------
#
# The text is data: it reaches the browser in ``ui_lines`` and is never stored with the state (``__getstate__``).
# Which handlers have lines is stored (``_ui_lines_keys``, keys only), so a clear after the state was stored still
# sends the browser its update; the text is kept in this process's memory, per tab, so writing one handler's lines
# after a stored round trip keeps the others'.

#: Tab -> handler key -> its lines, the newest tabs last; at most :data:`LINES_TABS` tabs are kept.
_LINES: "collections.OrderedDict[str, dict[str, list]]" = collections.OrderedDict()
LINES_TABS = 2000
#: Tab -> the lex.ui clock when its lines were last written; a tab's lines idle for :data:`LINES_IDLE_SECONDS` go.
_LINES_AT: dict[str, float] = {}
LINES_IDLE_SECONDS = 60 * 60


def _tab_of(s: Any) -> str:
    from lex.lex_app.reflex.ui import workcopy

    try:
        return str(workcopy.raw(s).router.session.client_token or "")
    except Exception:  # noqa: BLE001 - no router: one anonymous tab
        return ""


def _show_lines(s: Any, keys: list, held: dict) -> None:
    s._ui_lines_keys = list(keys)
    s.ui_lines = {key: [dict(one) for one in held[key]] for key in keys if key in held}


def lines_write(s: Any, key: str, lines: list) -> None:
    """``key``'s lines are ``lines``: the browser gets them, beside the other handlers'. Hold the tab's lock."""
    from lex.lex_app.reflex.ui import private

    tab = _tab_of(s)
    with _LOCK:
        held = _LINES.setdefault(tab, {})
        _LINES.move_to_end(tab)
        _LINES_AT[tab] = private._now()
        held[key] = [dict(one) for one in lines]
        while len(_LINES) > LINES_TABS:
            _LINES_AT.pop(_LINES.popitem(last=False)[0], None)
        held = dict(held)
    keys = [one for one in getattr(s, "_ui_lines_keys", ()) if one != key]
    _show_lines(s, [*keys, key], held)


def lines_clear(s: Any, key: str) -> None:
    """``key``'s lines go (its new run). Nothing is sent when it had none. Hold the tab's lock."""
    if key not in (getattr(s, "_ui_lines_keys", None) or ()):
        return
    tab = _tab_of(s)
    with _LOCK:
        held = _LINES.get(tab, {})
        held.pop(key, None)
        held = dict(held)
    _show_lines(s, [one for one in s._ui_lines_keys if one != key], held)


def lines_clear_all(s: Any) -> None:
    """Every handler's lines go (a new visit). Hold the tab's lock."""
    with _LOCK:
        _LINES.pop(_tab_of(s), None)
        _LINES_AT.pop(_tab_of(s), None)
    if getattr(s, "_ui_lines_keys", None) or getattr(s, "ui_lines", None):
        _show_lines(s, [], {})


# -- the registry of jobs in this process ----------------------------------------------


@dataclasses.dataclass
class Run:
    cancel: bool = False
    #: A newer run of the same ``latest=True`` job started in the tab: this one writes nothing more.
    superseded: bool = False
    #: Another person signed in on the tab (:func:`forget_tab`): superseded, and its end leaves no mark on the tab.
    forgotten: bool = False
    #: The review key the run was started with (``confirm=``): the same event again is that start, sent twice.
    review: str = ""


_ACTIVE: dict[tuple[str, str, str], Run] = {}
_LOCK = threading.Lock()


def claim(token: str, key: str, arg: str) -> Run | None:
    """Claim the run of ``key`` for ``arg`` in one tab; ``None`` when it is already running."""
    with _LOCK:
        if (token, key, arg) in _ACTIVE:
            return None
        run = _ACTIVE[(token, key, arg)] = Run()
        return run


def active(token: str, key: str, arg: str) -> Run | None:
    """The run of ``key`` for ``arg`` going in one tab, or ``None``."""
    with _LOCK:
        return _ACTIVE.get((token, key, arg))


def visit_of(claimed_as: str) -> str:
    """The visit a ``stop_on_leave`` run's claim names (``"...|visit 3"``), else ``""``."""
    import re

    found = re.search(r"\|visit (\d+)(?:\|[0-9a-f]{32})?$", claimed_as)    # its last part (latest=: then a uuid)
    return found.group(1) if found else ""


def older_visits(token: str, key: str, visit: str) -> list[Run]:
    """The runs of the ``stop_on_leave`` job ``key`` in one tab claimed in a visit other than ``visit``."""
    with _LOCK:
        return [run for (tab, name, arg), run in _ACTIVE.items()
                if tab == token and name == key and visit_of(arg) not in ("", visit)]


def release(token: str, key: str, arg: str) -> None:
    with _LOCK:
        _ACTIVE.pop((token, key, arg), None)


#: Job id (module and qualified name) -> its declared words, else the words of the first button that runs it.
_WORDS: dict[str, str] = {}


def name_job(handler: Any, words: Any) -> None:
    """A button saying ``words`` runs ``handler``: its refusals name the job so (the first button wins)."""
    fn = getattr(handler, "fn", handler)
    body = getattr(fn, "__ui_fn__", None)
    if body is not None and isinstance(words, str) and words.strip():
        _WORDS.setdefault(f"{body.__module__}.{body.__qualname__}", words.strip())


#: Job and action ids whose words were declared with the handler (``@ui.job(words=)``): no button renames them.
_DECLARED: set[str] = set()


def declare_words(fn: Any, words: str) -> None:
    """``@ui.job(words=)`` / ``@ui.action(words=)``: the handler's own words, which every button running it, its hold,
    its working line and its refusals say (G78) -- never the first button's label."""
    place = f"{fn.__module__}.{fn.__qualname__}"
    _WORDS[place] = words.strip()
    _DECLARED.add(place)


def declared_words(fn: Any) -> str:
    """The words declared with ``fn`` (its body), or ``""``."""
    place = f"{fn.__module__}.{fn.__qualname__}"
    return _WORDS.get(place, "") if place in _DECLARED else ""


def words_of(fn: Any) -> str:
    """How a job's refusal names it: its declared words (``words=``), else its first button's words, else its name as a
    form's submit button says it."""
    return _WORDS.get(f"{fn.__module__}.{fn.__qualname__}") or fn.__name__.replace("_", " ").strip().capitalize()


#: A job's progress message while its start waits for the run of the page left to stop (``stop_on_leave``): never a
#: job's own words (it begins with a word joiner); the progress bar says :data:`WAITING_WORDS` for it, translated.
WAITING = "⁠lex.ui.waiting"
WAITING_WORDS = "Waiting for the last run to stop"


def can_stop(handler: Any) -> bool:
    """Whether a run of the job ``handler`` can be stopped: its body yields (the stop is raised at its next
    ``yield``), returns a generator method's run (``return self._steps()``: the runner goes through what it
    returns), or calls ``self.progress`` (raised there) -- itself, or in a method of its state it calls, looked for
    three calls deep. A body that only loops over a generator method (``for chunk in self._chunks(): ...``) runs it
    as plain Python, so no yield reaches the runner; such a body, like any other that does none of this, runs to its
    end whatever is pressed, so no Stop is offered for it."""
    fn = getattr(handler, "fn", handler)
    body = inspect.unwrap(getattr(fn, "__ui_fn__", fn))
    owner = getattr(handler, "state", None)

    def names(code: Any) -> set:
        found = set(code.co_names)
        for one in code.co_consts:
            if inspect.iscode(one):         # a function or a lambda inside the body (a library's callback)
                found |= names(one)
        return found

    def method(name: str) -> Any:
        found = inspect.getattr_static(owner, name, None) if owner is not None else None
        found = getattr(found, "__func__", found)
        return inspect.unwrap(found) if inspect.isfunction(found) else None

    def reports(one: Any, depth: int, seen: set) -> bool:
        """``one`` calls ``self.progress``, itself or through the state's own methods it names."""
        code = getattr(one, "__code__", None)
        if code is None or code in seen:
            return False
        seen.add(code)
        called = names(code)
        if "progress" in called:
            return True
        if depth <= 0:
            return False
        return any(reports(found, depth - 1, seen) for found in map(method, called) if found is not None)

    def returned(one: Any) -> list:
        """The state's methods ``one`` returns a call of (``return self._steps()``), read from its source."""
        try:
            tree = ast.parse(textwrap.dedent(inspect.getsource(one)))
        except (OSError, TypeError, SyntaxError):
            return []
        defined = next((node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))),
                       None)
        if defined is None or not defined.args.args:
            return []
        me = defined.args.args[0].arg
        found: list = []

        def walk(node: Any) -> None:
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                    continue                # a nested function's return is not this body's
                if isinstance(child, ast.Return) and isinstance(child.value, ast.Call):
                    call = child.value.func
                    if isinstance(call, ast.Attribute) and isinstance(call.value, ast.Name) and call.value.id == me:
                        found.append(call.attr)
                walk(child)

        walk(defined)
        return [one for one in map(method, found) if one is not None]

    def hands_back(one: Any, depth: int, seen: set) -> bool:
        """``one`` returns a generator method's run, directly or through a method that returns one."""
        if depth <= 0 or one in seen:
            return False
        seen.add(one)
        return any(inspect.isgeneratorfunction(found) or hands_back(found, depth - 1, seen)
                   for found in returned(one))

    if inspect.isgeneratorfunction(body):
        return True
    return reports(body, 3, set()) or hands_back(body, 3, set())


#: Job id (module and qualified name) -> how many of its runs hold a place under its ``limit=`` in this process.
_PLACES: dict[str, int] = {}


def take_place(key: str, limit: int) -> bool:
    """Take one of ``limit`` places for a run of ``key`` in this process; ``False`` when all are taken."""
    with _LOCK:
        if _PLACES.get(key, 0) >= limit:
            return False
        _PLACES[key] = _PLACES.get(key, 0) + 1
        return True


def give_place(key: str) -> None:
    with _LOCK:
        left = _PLACES.get(key, 0) - 1
        if left > 0:
            _PLACES[key] = left
        else:
            _PLACES.pop(key, None)


def supersede(token: str, key: str, newer: Run) -> int:
    """A newer run of ``key`` starts in one tab (``latest=True``): every other run of it stops and is discarded."""
    with _LOCK:
        found = [run for (tab, name, _), run in _ACTIVE.items() if tab == token and name == key and run is not newer]
    for run in found:
        run.superseded = True
        run.cancel = True
    return len(found)


def sweep_lines() -> int:
    """The lex.ui clock: the lines of a tab nobody wrote to for :data:`LINES_IDLE_SECONDS` go; returns how many tabs.
    (A closed tab's lines would otherwise stay until :data:`LINES_TABS` newer tabs pushed them out.)"""
    from lex.lex_app.reflex.ui import private

    now = private._now()
    with _LOCK:
        gone = [tab for tab in _LINES if now - _LINES_AT.get(tab, 0.0) > LINES_IDLE_SECONDS]
        for tab in gone:
            _LINES.pop(tab, None)
            _LINES_AT.pop(tab, None)
    return len(gone)


def forget_tab(token: str) -> int:
    """Another person signed in on tab ``token``: every run of it stops at its next yield and writes, says and marks
    nothing more there, its end included; the lines kept for the tab go. Returns how many runs."""
    with _LOCK:
        found = [run for (tab, _, _), run in _ACTIVE.items() if tab == token]
        _LINES.pop(token, None)
        _LINES_AT.pop(token, None)
    for run in found:
        run.forgotten = run.superseded = run.cancel = True
    return len(found)


def request_cancel(token: str, key: str) -> int:
    """Ask every run of ``key`` in one tab to stop at its next yield; returns how many."""
    with _LOCK:
        found = [run for (tab, name, _), run in _ACTIVE.items() if tab == token and name == key]
    for run in found:
        run.cancel = True
    return len(found)


# -- view helpers ----------------------------------------------------------------------


def _as_text(arg: Any) -> Any:
    from reflex.vars.base import Var

    if isinstance(arg, Var):
        return Var(_js_expr=f"String({arg!s})", _var_data=arg._get_all_var_data()).to(str)
    return str(arg)


def running(handler: Any, arg: Any = None) -> Any:
    """In a view: whether ``handler`` is running -- for the call with ``arg``, when given."""
    from lex.lex_app.reflex.ui.state import State

    active = State.ui_running.get(key_of(handler), [])
    return active.length() > 0 if arg is None else active.contains(_as_text(arg))


def loaded(handler: Any) -> Any:
    """In a view: whether the load ``handler`` has finished since the page opened."""
    from lex.lex_app.reflex.ui.state import State

    return State.ui_loaded.get(key_of(handler), False)


def failed(handler: Any) -> Any:
    """In a view: the failure message of ``handler``'s last run, or ''."""
    from lex.lex_app.reflex.ui.state import State

    return State.ui_failed.get(key_of(handler), "")


def progress_of(handler: Any) -> dict[str, Any]:
    """In a view: ``{"fraction": ..., "message": ...}`` as last yielded by ``handler``."""
    from lex.lex_app.reflex.ui.state import State

    key = key_of(handler)
    return {"fraction": State.ui_progress.get(key, 0.0), "message": State.ui_progress_message.get(key, "")}


def cancel(handler: Any) -> Any:
    """In a view: the event a Cancel button sends for ``handler``."""
    from lex.lex_app.reflex.ui.state import State

    return State.ui_cancel(key_of(handler))


# -- runs whose process is gone ---------------------------------------------------------

HEARTBEAT_SECONDS = 10
HEARTBEAT_TTL_SECONDS = 30
#: How often the heartbeat removes the staged files of processes that ended (``workspace.sweep_dirs``), besides at
#: start-up: a process that ended just before this one started is swept once its folder is old enough.
SWEEP_DIRS_SECONDS = 300
#: Longest a Redis call may take: a sweep runs under the user's lock, a beat must not stall.
REDIS_TIMEOUT_SECONDS = 2

_CLIENT: Any = None


def _redis() -> Any:
    """This process's Redis client, built on first use; ``None`` only when Redis is not configured.

    Raises when the client cannot be built: callers treat that as "unknown", not as "no Redis".
    """
    global _CLIENT
    if _CLIENT is not None:
        return _CLIENT
    from reflex.utils import prerequisites

    client = prerequisites.get_redis()
    if client is not None:
        _CLIENT = client
    return client


def _renew_after_fork() -> None:
    """A forked worker is another process: its own id, and not its parent's Redis connection."""
    global BOOT, _CLIENT
    BOOT = uuid.uuid4().hex
    _CLIENT = None


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_renew_after_fork)


def _heartbeat_key(boot: str) -> str:
    return f"lex:ui:boot:{boot}"


async def alive(boot: str) -> bool:
    """Whether the backend process ``boot`` is still running."""
    if boot == BOOT:
        return True
    try:
        redis = _redis()
        if redis is None:
            return False  # one process holds every tab: another boot id is a process that ended
        return bool(await asyncio.wait_for(redis.exists(_heartbeat_key(boot)), REDIS_TIMEOUT_SECONDS))
    except Exception:  # noqa: BLE001 - Redis unreachable or slow: do not clear what may still run
        return True


async def sweep(s: Any, alive: Any = None) -> int:
    """Clear the marks of runs whose process is gone; returns how many. Call under the lock.

    One time budget for the whole sweep and one question per process; marks left unanswered stay
    for the next page open.
    """
    check = alive or globals()["alive"]
    boots = dict(s._ui_boots)
    gone: dict[str, bool] = {}
    held_by = [str(one).split("|") for one in [*getattr(s, "_ui_drafting", ()), *getattr(s, "_ui_holding", ())]]
    # A raw hold (ui.hold) names the process that took it: it is judged by that process alone, never by the runs.
    raw = {page: dict(hold) for page, hold in dict(getattr(s, "_ui_exclusive", {}) or {}).items()
           if str(dict(hold).get("key", "")).startswith("raw|")}

    async def ask() -> None:
        for boot in dict.fromkeys([*boots.values(), *(one[1] for one in held_by if len(one) == 3),
                                   *(str(hold.get("boot", "")) for hold in raw.values() if hold.get("boot"))]):
            if boot == BOOT:
                continue
            try:
                gone[boot] = not await check(boot)
            except Exception:  # noqa: BLE001 - unknown: leave the marks
                gone[boot] = False

    try:
        await asyncio.wait_for(ask(), REDIS_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        pass
    from lex.lex_app.reflex.ui import handlers, results

    cleared = 0
    for entry, boot in boots.items():
        if gone.get(boot):
            key, _, arg = entry.partition("|")
            mark_finished(s, key, arg)
            while arg in dict(s.ui_running).get(key, []):   # every run under this record
                mark_finished(s, key, arg)
            from lex.lex_app.reflex.ui import forms

            forms.read_ended(s, key)                        # a dialog's load= gone with its process (O-r1-1)
            if key in handlers._JOB_WORKSPACE:             # ui.outcome shows it; no process saw the end: no on_end
                s.ui_interrupted = {**dict(s.ui_interrupted), key: results.message(
                    "lex.ui.job.interrupted", "This run was interrupted when the server restarted.")}
            cleared += 1
    running = dict(s.ui_running)
    for page, hold in list(dict(getattr(s, "_ui_exclusive", {}) or {}).items()):
        key = dict(hold).get("key", "")
        if page in raw:                             # a raw hold: free only when the process that took it is gone
            if gone.get(str(raw[page].get("boot", ""))):
                handlers._exclusive_release(s, key, page)
            continue
        if cleared and not running.get(key):        # its process is gone: its page is free again
            handlers._exclusive_release(s, key, page)
    now = time.time()

    def stale(entry: str, bounded: bool) -> bool:
        """An entry of a process that ended, one written before entries were stamped, or a held reset too old."""
        parts = str(entry).split("|")
        if len(parts) != 3:
            return True
        if gone.get(parts[1]):
            return True
        try:
            return bounded and now - float(parts[2]) > HOLDING_SECONDS
        except ValueError:
            return True

    for name, bounded in (("_ui_drafting", False), ("_ui_holding", True)):
        entries = list(getattr(s, name, ()) or ())
        kept = [one for one in entries if not stale(one, bounded)]
        if kept != entries:
            setattr(s, name, kept)
            cleared += len(entries) - len(kept)
    return cleared


async def _close(client: Any) -> None:
    closer = getattr(client, "aclose", None) or getattr(client, "close", None)
    if closer is None:
        return
    result = closer()
    if inspect.isawaitable(result):
        await asyncio.wait_for(result, REDIS_TIMEOUT_SECONDS)


@contextlib.asynccontextmanager
async def heartbeat(app: Any):
    """A lifespan task: while the backend runs, keep this process's heartbeat in Redis.

    The same clock drops the ``ui.private`` values that are past their idle time or maximum age, and every
    :data:`SWEEP_DIRS_SECONDS` removes the staged files of processes that ended (as at start-up).
    """
    global _CLIENT

    async def beat() -> None:
        import time

        from lex.lex_app.reflex.ui import private, queues, workspace

        swept = time.monotonic()
        while True:
            if time.monotonic() - swept >= SWEEP_DIRS_SECONDS:
                swept = time.monotonic()
                with contextlib.suppress(Exception):
                    await workspace.sweep_dirs()    # a process that ended after this one started
            with contextlib.suppress(Exception):
                private.sweep()         # private values past their idle time or age leave memory
            with contextlib.suppress(Exception):
                workspace.sweep()       # areas past their idle time or age leave too
            with contextlib.suppress(Exception):
                queues.sweep()          # a queue's rows no table or run used for an hour
            with contextlib.suppress(Exception):
                sweep_lines()           # a tab's lines nobody wrote to for an hour
            try:
                redis = _redis()
                if redis is not None:
                    await asyncio.wait_for(
                        redis.set(_heartbeat_key(BOOT), "1", ex=HEARTBEAT_TTL_SECONDS), REDIS_TIMEOUT_SECONDS
                    )
            except Exception:  # noqa: BLE001 - a missed beat only delays a sweep
                pass
            await asyncio.sleep(HEARTBEAT_SECONDS)

    from lex.lex_app.reflex.ui import workspace

    with contextlib.suppress(Exception):
        await workspace.sweep_dirs()    # staged files of processes that ended
    workspace.warn_if_many_processes()
    task = asyncio.ensure_future(beat())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        try:
            client = _redis()
            if client is not None:
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(client.delete(_heartbeat_key(BOOT)), REDIS_TIMEOUT_SECONDS)
                with contextlib.suppress(Exception):
                    await _close(client)
        except Exception:  # noqa: BLE001 - nothing to clean up
            pass
        _CLIENT = None
