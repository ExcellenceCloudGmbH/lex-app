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

A workspace area is not a state: it keeps its own rules. lex-app's, RFDS's and Reflex's own states are never reset,
nor the tables' states: a table forgets its rows on every new visit already. ``@ui.page(on_leave=Handler)`` runs that
action once on the leave, before the reset. A reload or a reconnect of the same page, and the same route opened
again, is no leave. Only a page declared with ``@ui.page`` drops what it showed; a raw page (``lex_page``) is
learned only so that a state it shares with a lex.ui page is kept.
"""

from __future__ import annotations

import dataclasses
import re
from typing import Any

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
#: The state classes declared ``keep=True`` (and so their subclasses).
_KEEP: set = set()


def keep_state(cls: Any) -> None:
    """``class S(ui.State, keep=True)``: a leave never resets ``cls`` or a subclass."""
    _KEEP.add(cls)


def kept(cls: Any) -> bool:
    """Whether a leave leaves ``cls`` as it is: declared ``keep=True``, or a kept form's state."""
    from lex.lex_app.reflex.ui import forms

    return any(base in _KEEP for base in getattr(cls, "__mro__", ())) or forms.keeps(cls)


def page(route: str) -> PageStates | None:
    """What the page at ``route`` uses; ``None`` for a route never built."""
    return _PAGES.get(route) if route else None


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
    """Whether a leave may reset ``cls``: a page's own state -- a ``ui.State`` subclass, or a raw state of the
    project's (in a custom block) -- never lex-app's base state, nor a state lex-app, RFDS or Reflex made."""
    from lex.lex_app.reflex.ui.state import State, _maker

    if cls is State or getattr(cls, "_mixin", False):
        return False
    if issubclass(cls, State):
        return True
    return not _maker(cls.__module__)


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
    """Whether a ``@ui.job`` of ``cls`` runs in this tab (``state`` is any ``ui.State`` of the tab)."""
    running = dict(state.ui_running)
    for handler in getattr(cls, "event_handlers", {}).values():
        fn = getattr(handler, "fn", None)
        if getattr(fn, "__ui_kind__", "") == "job" and running.get(fn.__ui_key__):
            return True
    return False


def _load_keeps(cls: Any) -> tuple:
    """The fields the loads of ``cls`` keep (``@ui.load(keep=(...))``): a leave keeps them too."""
    kept_names: list[str] = []
    for handler in getattr(cls, "event_handlers", {}).values():
        fn = getattr(handler, "fn", None)
        if getattr(fn, "__ui_kind__", "") == "load":
            kept_names.extend(fn.__ui_options__.get("keep", ()))
    return tuple(kept_names)


def on_open(state: Any, previous: str, page_route: str) -> list:
    """A new visit of ``page_route`` after ``previous`` (call in ``ui_open``, holding the tab's lock).

    Returns the events that make the leave: the left page's ``on_leave``, then ``ui_left``, which resets. A state
    whose reset waits for its job is no longer waiting once the tab opens a page that uses it.
    """
    from lex.lex_app.reflex.ui.state import State

    now = page(page_route)
    if state._ui_leave_pending and now is not None:
        state._ui_leave_pending = [name for name in state._ui_leave_pending if name not in now.states]
    if not previous or previous == page_route:
        return []
    left = page(previous)
    if left is None or not left.drops:
        return []
    state._ui_leaving = previous
    return [*([left.on_leave] if left.on_leave is not None else []), State.ui_left]


async def reset_left(state: Any) -> None:
    """``ui_left``: reset the states of the page the tab left, as :func:`on_open` noted it."""
    from lex.lex_app.reflex.ui import workcopy

    previous, state._ui_leaving = state._ui_leaving, ""
    left = page(previous)
    if left is None or left.keep:
        return
    now = page(state._ui_page)
    staying = now.states if now is not None else frozenset()
    classes = _classes()
    pending = list(state._ui_leave_pending)
    for name in sorted(left.states - staying):
        cls = classes.get(name)
        if cls is None or kept(cls):
            continue
        if _job_running(state, cls):                # reset when the job ends (:func:`after_job`)
            if name not in pending:
                pending.append(name)
            continue
        workcopy.reset(await state.get_state(cls), keep=_load_keeps(cls))
    if pending != list(state._ui_leave_pending):
        state._ui_leave_pending = pending


def after_job(state: Any, own: Any) -> None:
    """A job of ``own`` ended (call holding its lock): a reset that waited for it happens now, if the tab is still
    on a page that does not use ``own`` and no other job of ``own`` runs."""
    from lex.lex_app.reflex.ui import workcopy

    name = own.get_full_name()
    pending = list(getattr(state, "_ui_leave_pending", ()) or ())
    if name not in pending or _job_running(state, own):
        return
    state._ui_leave_pending = [one for one in pending if one != name]
    now = page(state._ui_page)
    if now is not None and name in now.states:      # the tab came back to a page that shows it
        return
    workcopy.reset(state, keep=_load_keeps(own))
