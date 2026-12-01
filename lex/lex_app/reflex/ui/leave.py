"""What a lex.ui page drops when the user leaves it: the states it showed go back to their defaults.

A page's states are learned when the page is built: the states its parts read and whose handlers they call --
raw Reflex in a ``ui.custom_block`` included -- and the states of its loads, its tables' rows handlers and its
buttons. When a tab opens another page (``ui_open``), the states of the page it left go back to their declared
defaults, except:

- a state the new page uses too (a tool's pages may share one);
- a state declared ``class S(ui.State, keep=True)``, every state of a page declared ``@ui.page(keep=True)``, and
  the state of a kept form (``ui.form(keep=True)``);
- a field a load of the state keeps (``@ui.load(keep=(...))``) and a ``ui.private(keep=True)`` value;
- a state with a running job: its reset waits for the job's end, and happens then if the tab is still elsewhere.

A workspace area is not a state: it keeps its own rules. A field the browser stores (``rx.LocalStorage``,
``rx.SessionStorage``, ``rx.Cookie``) is never reset: Reflex would write the default into the browser. A raw
``rx.State`` is reset only when the project defines it (a module under ``PROJECT_ROOT``, never one installed in
site-packages); ``ui.keep(SomeState)`` keeps any state. lex-app's, RFDS's and Reflex's own states are never reset,
nor the tables' states: a table forgets its rows on every new visit already. ``@ui.page(on_leave=Handler)`` runs that
action once on the leave, before the reset. A reload or a reconnect of the same page, and the same route opened
again, is no leave. Only a page declared with ``@ui.page`` drops what it showed; a raw page (``lex_page``) is
learned so that a state it shares with a lex.ui page is kept, and so that what it guards, gates by a step or hands to a
table is known: from its function, as the app starts (``declare.learn_all``), in every process (a production server
does not compile the pages), and again on a tab's reconnect; a ``ui.raw_build`` page as soon as it is handed over. A
raw page that cannot be built so is logged once and unknown: a leave for it resets nothing, and a handler it had
guarded, gated or handed to a table before it failed -- or that a table it had made would hold -- runs nowhere. The
project's ``main()``, the models' dashboard hooks and the frame's header are learned the same way (:func:`learn_part`).

Each leave is noted with a number of the tab's (``_ui_leaving``) and reset by the ``ui_left`` carrying that number,
after the left page's own ``on_leave``: a second page opened before the first leave's events ran is a leave of its
own, reset in its turn.
"""

from __future__ import annotations

import dataclasses
import logging
import os
import re
import sys
from typing import Any

logger = logging.getLogger(__name__)

#: ``useContext(StateContexts.<name>)``: how a built component's hooks name each state it reads.
_CONTEXT = re.compile(r"StateContexts\.(\w+)")


@dataclasses.dataclass(frozen=True)
class PageStates:
    """What one route's page uses, and what leaving it does."""

    states: frozenset = frozenset()     # full names of the states the page uses
    drops: bool = False                 # a ``@ui.page``: its states are reset when the tab leaves it
    keep: bool = False                  # ``@ui.page(keep=True)``: nothing is reset
    on_leave: Any = None                # ``@ui.page(on_leave=)``: an action run once on the leave, before the reset


#: Route -> what its page uses, learned when the page is built.
_PAGES: dict[str, PageStates] = {}
#: The state classes declared ``keep=True`` or given to ``ui.keep`` (and so their subclasses).
_KEEP: set = set()
#: Route -> the function of a raw ``lex_page``, learned the first time a tab opens it (:func:`page`).
_RAW: dict[str, Any] = {}
#: The pages and parts that could not be built while the app started (``declare.learn_all``): a raw page's route, or
#: ``part:<name>`` (:func:`learn_part`). While it holds anything, a lex.ui handler no build has shown runs nowhere
#: (:func:`unstarted`). What they show is unknown: a leave for them resets nothing.
_UNKNOWN: set[str] = set()
#: The raw pages that could not be built when a tab first opened them, later (:func:`page`): unknown, never retried.
_UNLEARNABLE: set[str] = set()
#: The lex.ui handlers (module and qualified name) a build has shown in this process: placed on a button, a form, a
#: dialog, a table, a step, a page's ``on_load``/``on_leave``, or sent by a raw component's event.
_SEEN: set[str] = set()
#: The handlers a raw page that could not be built had guarded (a dialog's check, a confirmation's ticks), gated by a
#: step or handed to a table before it failed: what else it holds is unknown, so they run only from where they are
#: known (:func:`unlearned`).
_UNKNOWN_USES: set[str] = set()
#: The parts lex-app learned (or failed to learn) as the app started, each once per process (:func:`learn_part`): the
#: project's ``main()``, a model's dashboard hook, the frame's header.
_PARTS: set = set()
#: The most leaves a tab keeps waiting for their reset; an older one is dropped without its reset (fail safe).
MAX_LEAVES = 8


def keep_state(cls: Any) -> None:
    """``class S(ui.State, keep=True)``: a leave never resets ``cls`` or a subclass."""
    _KEEP.add(cls)


def keep(state_cls: Any) -> Any:
    """Keep a state as it is when the user leaves a page that shows it: ``ui.keep(Filters)``, or above the class.

    When the tab opens another page, lex.ui puts the states the left page used back to their defaults (see
    ``@ui.page``). Use this for a state that is meant to outlive its page -- a choice the user made that every page
    reads, a raw Reflex state of your own (``rx.State``), a library's state you show::

        @ui.keep
        class Filters(rx.State):
            region: str = ""

    A ``ui.State`` of your own says the same with ``class Filters(ui.State, keep=True)``. Not for a state that only
    one page shows: that page's data should go when the user moves on; ``@ui.page(keep=True)`` keeps a whole page.
    Returns the class, so it works as a decorator.
    """
    import reflex as rx

    if not (isinstance(state_cls, type) and issubclass(state_cls, rx.State)):
        raise TypeError(f"ui.keep() takes a state class, such as ui.keep(Filters) or @ui.keep above it; "
                        f"got {state_cls!r}")
    keep_state(state_cls)
    return state_cls


def kept(cls: Any) -> bool:
    """Whether a leave leaves ``cls`` as it is: declared ``keep=True``, or a kept form's state."""
    from lex.lex_app.reflex.ui import forms

    return any(base in _KEEP for base in getattr(cls, "__mro__", ())) or forms.keeps(cls)


def page(route: str, starting: bool = False) -> PageStates | None:
    """What the page at ``route`` uses; ``None`` for a route never built.

    A raw ``lex_page`` not learned yet is learned now, from its function, once per process; one that fails is
    logged once (a warning naming the route and the exception's type) and stays unknown: ``None``.
    """
    if not route:
        return None
    found = _PAGES.get(route)
    if found is None and route in _RAW and route not in _UNKNOWN and route not in _UNLEARNABLE:
        from lex.lex_app.reflex.ui import table_actions

        before = _protected()
        with table_actions.expecting() as expected:
            try:
                learn_raw(route, _RAW[route]())
            except Exception as exc:  # noqa: BLE001 - unknown: a leave for it resets nothing
                _UNKNOWN_USES.update((_protected() - before) | expected)
                logger.warning("lex.ui: the raw page %s could not be built to learn the states it shows (%s); a "
                               "leave for it resets nothing", route, type(exc).__name__)
                if starting:
                    _failed(route)          # while the app starts: what no page shows is refused too
                else:
                    _UNLEARNABLE.add(route)
        found = _PAGES.get(route)
    return found


def learn_part(key: Any, name: str, build: Any) -> Any:
    """Build a part of the app that is no route of its own -- the project's ``main()``, a model's dashboard hook, the
    frame's header -- once per process (``key`` names it), as the app starts: what it guards or hands to a table is
    known before any tab shows it. Returns what ``build()`` returned; ``None`` when it was learned before or failed.

    A part that cannot be built does not stop the start: it is logged once as an error naming it (``name``), and fails
    closed -- the handlers it had guarded, gated or handed to a table before it failed, and those of the tables it had
    made, run nowhere in this process (:func:`unlearned`), nor does any lex.ui handler no completed build has shown
    (:func:`unstarted`). A completed build's raw components are walked for the handlers they send (:func:`seen`).
    """
    if key in _PARTS:
        return None
    _PARTS.add(key)
    from lex.lex_app.reflex.ui import table_actions

    before = _protected()
    with table_actions.expecting() as expected:
        try:
            built = build()
        except Exception as exc:  # noqa: BLE001 - fail closed: what it held runs nowhere
            _UNKNOWN_USES.update((_protected() - before) | expected)
            logger.error("lex.ui: %s could not be built as the app started (%s); the handlers it guards or hands to "
                         "a table run nowhere in this process", name, type(exc).__name__, exc_info=True)
            _failed(f"part:{name}")
            return None
    for one in built if isinstance(built, (list, tuple)) else (built,):
        states_in(one)                      # the handlers its raw components send: shown by a completed build
    return built


def _failed(what: str) -> None:
    """``what`` (a raw page's route, ``part:<name>``) could not be built: from now on a lex.ui handler no completed
    build has shown runs nowhere in this process -- it may be one the failed build would have guarded. Said once."""
    if not _UNKNOWN:
        logger.error("lex.ui: a page or part of the app could not be built as the app started (see above); every "
                     "lex.ui action or job no page shows is refused in this process until it restarts")
    _UNKNOWN.add(what)


def seen(*handlers: Any) -> None:
    """A build shows ``handlers`` (lex.ui handlers, or their bodies): they are known in this process."""
    for one in handlers:
        fn = getattr(one, "fn", one)
        body = getattr(fn, "__ui_fn__", fn)
        if getattr(body, "__qualname__", None):
            _SEEN.add(f"{body.__module__}.{body.__qualname__}")


def unstarted(fn: Any) -> bool:
    """Whether the handler whose body is ``fn`` runs nowhere because a page or part failed as the app started and no
    completed build has shown the handler: a handler cannot tell it is guarded until its button is built."""
    return bool(_UNKNOWN) and f"{fn.__module__}.{fn.__qualname__}" not in _SEEN


def _protected() -> set[str]:
    """The handlers a page's build has guarded, gated by a step or handed to a table so far."""
    from lex.lex_app.reflex.ui import review, table_actions
    from lex.lex_app.reflex.ui.pages import steps

    return {*review._GUARDED, *steps._GATED, *table_actions._HELD}


def learn_all_raw() -> None:
    """Learn every registered raw page now, each once: what a page guards, gates by a step or hands to a table is
    known in this process before any tab opens the page (``declare.learn_all``). A page that cannot be built is logged
    once and unknown (see :func:`page`)."""
    for route in list(_RAW):
        page(route, starting=True)


def unlearned(fn: Any) -> bool:
    """Whether the handler whose body is ``fn`` was guarded, gated or held by a page or part that could not be built
    (a raw page, ``main()``, a dashboard hook, the frame's header): it runs nowhere."""
    return f"{fn.__module__}.{fn.__qualname__}" in _UNKNOWN_USES


def raw_page(route: str, page_fn: Any) -> None:
    """``lex_page`` registers a raw page's function: :func:`page` learns it when a tab first opens it."""
    known = _PAGES.get(route)
    if known is None or not known.drops:
        _RAW[route] = page_fn


def learn(route: str, component: Any, kind: Any = None, *, keep: bool = False, on_leave: Any = None) -> None:
    """Record what the ``@ui.page`` at ``route`` uses: its built ``component`` and its ``kind``'s handlers."""
    _PAGES[route] = PageStates(states_in(component, kind), drops=True, keep=keep, on_leave=on_leave)


def learn_raw(route: str, component: Any) -> None:
    """Record what a raw page uses, so that a lex.ui page leaving for it keeps the states it shares."""
    known = _PAGES.get(route)
    if known is not None and known.drops:           # a @ui.page: learned from its own build
        return
    _PAGES[route] = PageStates(states_in(component), drops=False)


def _classes() -> dict[str, Any]:
    """Every state class by its full name and by the name its context has in the browser."""
    from reflex.state import State as Root

    found: dict[str, Any] = {}
    stack = [Root]
    while stack:
        cls = stack.pop()
        name = cls.get_full_name()
        found[name] = cls
        found[name.replace(".", "__")] = cls
        stack.extend(cls.get_substates())
    return found


def _resettable(cls: Any) -> bool:
    """Whether a leave may reset ``cls``: a page's own state -- a ``ui.State`` subclass, or a raw state the project
    defines (in a custom block) -- never lex-app's base state, nor a state lex-app, RFDS, Reflex or a library made."""
    from lex.lex_app.reflex.ui.state import State

    if cls is State or getattr(cls, "_mixin", False):
        return False
    if issubclass(cls, State):
        return True
    return _in_project(cls)


def _in_project(cls: Any) -> bool:
    """Whether the project defines ``cls``: its module is the app's, or a file under ``PROJECT_ROOT`` (the working
    directory without it) that is not an installed package."""
    from lex.lex_app.reflex.ui.state import _maker

    module = cls.__module__
    if _maker(module):
        return False
    try:
        from reflex.config import get_config

        app = str(get_config().app_name or "")
        if app and (module == app or module.startswith(app + ".")):
            return True
    except Exception:  # noqa: BLE001 - no app configured: decided by the file
        pass
    path = getattr(sys.modules.get(module), "__file__", None)
    if not path:
        return False
    path = os.path.realpath(path)
    if {"site-packages", "dist-packages"} & set(path.split(os.sep)):
        return False
    root = os.path.realpath(os.environ.get("PROJECT_ROOT") or os.getcwd())
    return path.startswith(root.rstrip(os.sep) + os.sep)


def states_in(component: Any, *parts: Any) -> frozenset:
    """The full names of the states ``component`` and the lex.ui ``parts`` use, that a leave may reset."""
    names: set[str] = set()
    if component is not None:
        _walk_component(component, names)
    for part in parts:
        _walk_parts(part, names, set())
    classes = _classes()
    found = {classes[name] for name in names if name in classes}
    return frozenset(cls.get_full_name() for cls in found if _resettable(cls))


def _var_states(var: Any, names: set[str]) -> None:
    data = var._get_all_var_data() if hasattr(var, "_get_all_var_data") else None
    if data is None:
        return
    if data.state:
        names.add(data.state)
    hooks = data.hooks or ()
    for hook in (hooks.keys() if isinstance(hooks, dict) else hooks):
        names.update(_CONTEXT.findall(str(hook[0] if isinstance(hook, tuple) else hook)))


def _handler_state(handler: Any, names: set[str]) -> None:
    if getattr(getattr(handler, "fn", None), "__ui_kind__", ""):
        seen(handler)                       # a lex.ui handler a built component sends
    state = getattr(handler, "state", None)
    if state is not None and hasattr(state, "get_full_name"):
        names.add(state.get_full_name())


def _walk_component(root: Any, names: set[str]) -> None:
    """Every state a built component reads or sends an event to: its vars, its hooks, its event handlers."""
    from reflex.event import EventChain, EventSpec
    from reflex.vars.base import Var
    from reflex_base.components.component import BaseComponent, Component

    seen: set[int] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, Var):
            _var_states(node, names)
            continue
        if not isinstance(node, BaseComponent):
            continue
        if isinstance(node, Component):
            for var in node._get_vars(include_children=False):
                _var_states(var, names)
            for trigger in (node.event_triggers or {}).values():
                if isinstance(trigger, EventChain):
                    for spec in trigger.events:
                        if isinstance(spec, EventSpec):
                            _handler_state(spec.handler, names)
            for _, value in node._iter_set_props():
                if isinstance(value, BaseComponent):
                    stack.append(value)
                elif isinstance(value, (list, tuple)):
                    stack.extend(one for one in value if isinstance(one, BaseComponent))
        for case in getattr(node, "match_cases", None) or ():          # rx.match keeps its cases apart
            stack.extend(one for one in (case if isinstance(case, (list, tuple)) else (case,))
                         if isinstance(one, (BaseComponent, Var)))
        default = getattr(node, "default", None)
        if isinstance(default, BaseComponent):
            stack.append(default)
        stack.extend(child for child in getattr(node, "children", None) or () if isinstance(child, BaseComponent))


def _walk_parts(part: Any, names: set[str], seen: set[int]) -> None:
    """The states of the handlers and values lex.ui parts hold: loads, rows handlers, buttons, values."""
    from reflex.event import EventHandler, EventSpec
    from reflex.vars.base import Var

    if isinstance(part, (list, tuple, set, frozenset)):
        for one in part:
            _walk_parts(one, names, seen)
        return
    if isinstance(part, dict):
        for one in part.values():
            _walk_parts(one, names, seen)
        return
    if isinstance(part, EventHandler):
        _handler_state(part, names)
        return
    if isinstance(part, EventSpec):
        _handler_state(part.handler, names)
        return
    if isinstance(part, Var):
        _var_states(part, names)
        return
    if not dataclasses.is_dataclass(part) or isinstance(part, type) or id(part) in seen:
        return
    seen.add(id(part))
    for field in dataclasses.fields(part):
        _walk_parts(getattr(part, field.name), names, seen)


def _job_running(state: Any, cls: Any) -> bool:
    """Whether a ``@ui.job`` of ``cls`` runs in this tab, or a running job holds a working copy of ``cls``
    (``self.state(cls)``), or ``cls``'s reset waits for a job's ``on_end`` (``state`` is any ``ui.State`` of the tab)."""
    name = cls.get_full_name()
    from lex.lex_app.reflex.ui import runs

    if name in runs.held_names(getattr(state, "_ui_drafting", ())) | runs.held_names(getattr(state, "_ui_holding", ())):
        return True
    running = dict(state.ui_running)
    for handler in getattr(cls, "event_handlers", {}).values():
        fn = getattr(handler, "fn", None)
        if getattr(fn, "__ui_kind__", "") == "job" and running.get(fn.__ui_key__):
            return True
    return False


def _loads_of(cls: Any) -> list:
    """The ``@ui.load`` handlers of ``cls``."""
    return [handler for handler in getattr(cls, "event_handlers", {}).values()
            if getattr(getattr(handler, "fn", None), "__ui_kind__", "") == "load"]


def _kept_fields(cls: Any) -> tuple:
    """What a leave keeps of ``cls``: the fields its loads keep (``@ui.load(keep=(...))``), and every field the
    browser stores (local storage, session storage, a cookie), whose default Reflex would write into the browser."""
    names: list[str] = []
    for handler in _loads_of(cls):
        names.extend(handler.fn.__ui_options__.get("keep", ()))
    names.extend(name for name in getattr(cls, "base_vars", {}) if cls._is_client_storage(name))
    return tuple(names)


def takes_to(handler: Any) -> bool:
    """Whether the ``on_leave`` action ``handler`` takes ``to`` by name: the address the tab went to, passed as a
    keyword. (Reflex builds an event from the names a handler declares: a ``**kwargs`` one cannot be given ``to``.)"""
    import inspect

    body = getattr(getattr(handler, "fn", None), "__ui_fn__", None)
    try:
        return body is not None and "to" in inspect.signature(body).parameters
    except (TypeError, ValueError):
        return False


def on_open(state: Any, previous: str, page_route: str, to: str = "") -> list:
    """A new visit of ``page_route`` after ``previous`` (call in ``ui_open``, holding the tab's lock).

    Returns the events that make the leave: the left page's ``on_leave`` (given ``to``, the address the tab went to,
    when it takes it), then ``ui_left``, which resets. A state whose reset waits for its job is no longer waiting once
    the tab opens a page that uses it.
    """
    from lex.lex_app.reflex.ui.state import State

    now = page(page_route)
    if state._ui_leave_pending and now is not None:
        state._ui_leave_pending = [name for name in state._ui_leave_pending if name not in now.states]
    events: list = []
    owed = str(getattr(state, "_ui_leave_owed", "") or "")
    if owed and now is not None:
        # The tab reached a page lex.ui knows after one it does not (a raw page): the lex.ui page left before it is
        # reset now, minus what this page shows -- its on_leave ran when it was left.
        state._ui_leave_owed = ""
        if owed != page_route:
            events.append(State.ui_left(_note_leave(state, owed, page_route)))
    if not previous or previous == page_route:
        return events
    left = page(previous)
    if left is None or not left.drops:
        return events
    leaving = [] if left.on_leave is None else [left.on_leave(to=str(to or "")[:2000])] \
        if takes_to(left.on_leave) else [left.on_leave]
    if now is None:
        # A page lex.ui does not know (an app.add_page page): it is left now, so its on_leave runs; what it showed
        # is reset once the tab opens a page lex.ui knows, which may show some of it (never here: unknown).
        state._ui_leave_owed = previous
        return [*events, *leaving]
    return [*events, *leaving, State.ui_left(_note_leave(state, previous, page_route))]


def _note_leave(state: Any, previous: str, page_route: str) -> int:
    """Note the leave of ``previous`` for ``page_route`` with the tab's next number (``ui_left`` resets by it)."""
    number = int(state._ui_leave_seq) + 1
    state._ui_leave_seq = number
    # At most MAX_LEAVES wait: an older one is dropped, and its ui_left then resets nothing (fail safe).
    state._ui_leaving = [*[list(one) for one in state._ui_leaving], [number, previous, page_route]][-MAX_LEAVES:]
    return number


async def reset_left(state: Any, number: int) -> None:
    """``ui_left(number)``: reset the states of the page left by the leave ``number``, as :func:`on_open` noted it.

    What stays: the states of the page that leave opened and of the page the tab shows now. When either is a page
    lex.ui does not know -- a raw page it could not learn, a page added with ``app.add_page`` -- nothing is reset.
    A load still running for a reset state is dropped when it ends.
    """
    from lex.lex_app.reflex.ui import handlers, workcopy

    noted = [list(one) for one in state._ui_leaving]
    mine = next((one for one in noted if one[0] == number), None)
    if mine is None:                                # not a leave this tab noted, or already reset
        return
    state._ui_leaving = [one for one in noted if one[0] != number]
    _, previous, opened = mine
    left = page(previous)
    if left is None or left.keep or page(opened) is None or page(state._ui_page) is None:
        return                                      # kept, or what the tab shows is not known: nothing is reset
    staying: frozenset = frozenset()
    for route in {opened, state._ui_page}:
        shown = page(route)
        staying |= shown.states if shown is not None else frozenset()
    classes = _classes()
    pending = list(state._ui_leave_pending)
    dropped: set[str] = set()
    for name in sorted(left.states - staying):
        cls = classes.get(name)
        if cls is None or kept(cls):
            continue
        if _job_running(state, cls):                # reset when the job ends (:func:`after_job`)
            if name not in pending:
                pending.append(name)
            continue
        workcopy.reset(await state.get_state(cls), keep=_kept_fields(cls))
        dropped |= {handlers.load_id(one) for one in _loads_of(cls)}
    if pending != list(state._ui_leave_pending):
        state._ui_leave_pending = pending
    runs = dict(state._ui_load_runs)
    if dropped & set(runs):                         # a load still running for them: its result is stale
        state._ui_load_runs = {ident: token for ident, token in runs.items() if ident not in dropped}


async def after_job(state: Any) -> None:
    """A job ended, or the ``on_end`` it sent ran (call holding the tab's lock; ``state`` is any ``ui.State`` of the
    tab): each reset that waited happens now -- for a state no job of the tab runs for, holds a working copy of or
    waits on -- if the tab is still on a page that does not use it."""
    from lex.lex_app.reflex.ui import workcopy

    pending = list(getattr(state, "_ui_leave_pending", ()) or ())
    if not pending:
        return
    classes = _classes()
    now = page(state._ui_page)
    waiting: list[str] = []
    for name in pending:
        cls = classes.get(name)
        if cls is None:
            continue
        if _job_running(state, cls):
            waiting.append(name)
            continue
        if now is None or name in now.states:       # it shows it, or what it shows is not known
            continue
        target = state if type(workcopy.raw(state)) is cls else await state.get_state(cls)
        workcopy.reset(target, keep=_kept_fields(cls))
    if waiting != pending:
        state._ui_leave_pending = waiting
