"""``ui.pick``: an input on each item of a keyed ``ui.each``, its key and value checked on the server.

A page build learns, for each handler a ``ui.pick`` sends to, the list its keys come from (a field of a state) and
the values it may take (a tick's ``True``/``False``, or the options' keys). The build runs as the app starts, in every
process, so the check holds before any tab opens the page. Before the handler's body runs, the key must be the key of
an item the state holds now and the value one it may take; otherwise the press is refused in words and nothing runs.
"""

from __future__ import annotations

import dataclasses
import inspect
from typing import Any

from lex.lex_app.reflex.ui import results


@dataclasses.dataclass(frozen=True)
class Held:
    """Where a picked handler's keys and values come from."""

    state: str                      # the items' state, by its full name
    field: str                      # the list field holding the items
    key: str                        # the item's field naming it
    options: tuple | None           # the values a choice may take; ``None``: a tick (True or False)


#: The handler (module and qualified name) -> what a ``ui.pick`` hands it.
_HELD: dict[str, Held] = {}

GONE = ("lex.ui.pick.gone", "This item is no longer here.")
NOT_OFFERED = ("lex.ui.pick.not_offered", "That choice is not offered.")


def ident(handler: Any) -> str:
    fn = getattr(handler, "fn", handler)
    body = getattr(fn, "__ui_fn__", fn)
    return f"{body.__module__}.{body.__qualname__}"


def hold(handler: Any, held: Held, where: str) -> None:
    """A build places ``handler`` on a ``ui.pick``: it takes its key from ``held``. A handler takes its keys from one
    list only (a second, different one is refused)."""
    name = ident(handler)
    known = _HELD.get(name)
    if known is not None and known != held:
        raise TypeError(f"{name} takes its keys from {known.state.rsplit('.', 1)[-1]}.{known.field} already, and "
                        f"{where} would hand it keys of another list or other values: give each list its own handler "
                        f"(both may call a method of the state).")
    _HELD[name] = held


def holds(fn: Any) -> bool:
    return f"{fn.__module__}.{fn.__qualname__}" in _HELD


async def checked(state: Any, fn: Any, args: tuple, kwargs: dict) -> tuple[tuple, dict]:
    """``args``/``kwargs`` of a picked handler, checked against the items its state holds now: the key as the item's
    own and the value as one it may take (a tick's a bool). Raises ``ui.Refuse`` when either is not."""
    from lex.lex_app.reflex.ui import workcopy

    held = _HELD[f"{fn.__module__}.{fn.__qualname__}"]
    try:
        bound = inspect.signature(fn).bind(None, *args, **kwargs)
    except TypeError:                               # a value missing, or one more than the pick sends
        raise results.Refuse(results.message(*NOT_OFFERED)) from None
    names = list(bound.arguments)[1:]
    if len(names) != 2:                             # exactly the key and the value (``ui.pick`` refuses others)
        raise results.Refuse(results.message(*NOT_OFFERED))
    key, value = bound.arguments[names[0]], bound.arguments[names[1]]
    import reflex as rx

    owner = rx.State.get_class_substate(held.state)
    live = workcopy.raw(state)
    items = getattr(live if isinstance(live, owner) else await state.get_state(owner), held.field)
    keys = {str(item.get(held.key)) for item in (items or ()) if isinstance(item, dict) and held.key in item}
    if not isinstance(key, (str, int)) or isinstance(key, bool) or str(key) not in keys:
        raise results.Refuse(results.message(*GONE))
    if held.options is None:
        if not isinstance(value, bool):
            raise results.Refuse(results.message(*NOT_OFFERED))
    elif not isinstance(value, str) or value not in held.options:
        raise results.Refuse(results.message(*NOT_OFFERED))
    bound.arguments[names[0]] = str(key)
    return tuple(bound.args[1:]), dict(bound.kwargs)


# -- a keyed item's button: its first value is the item's key, checked the same way ----------------------------------

#: The handler (module and qualified name) -> the list a ``ui.button`` in a keyed ``ui.each`` (or a
#: ``ui.field_rows(beside=)``) hands it the key of, as its first value. ``options`` is unused (``None``).
_KEYED: dict[str, Held] = {}


def hold_key(handler: Any, held: Held, where: str) -> None:
    """A build places ``handler`` on a button of a keyed item, the item's key its first value: before the handler
    runs, that key must be an item the state holds now. A handler takes its keys from one list only."""
    name = ident(handler)
    known = _KEYED.get(name)
    if known is not None and known != held:
        raise TypeError(f"{name} takes its first value from {known.state.rsplit('.', 1)[-1]}.{known.field}'s keys "
                        f"already, and {where} would hand it the keys of another list: give each list its own handler "
                        f"(both may call a method of the state).")
    _KEYED[name] = held


def keyed(fn: Any) -> bool:
    return f"{fn.__module__}.{fn.__qualname__}" in _KEYED


async def key_checked(state: Any, fn: Any, args: tuple, kwargs: dict) -> None:
    """Raise ``ui.Refuse`` ("This item is no longer here.") unless the first value of this call of ``fn`` is the key
    of an item its list holds now. The values are left as they are: the handler gets what it was given."""
    import reflex as rx

    from lex.lex_app.reflex.ui import workcopy

    held = _KEYED[f"{fn.__module__}.{fn.__qualname__}"]
    try:
        bound = inspect.signature(fn).bind_partial(None, *args, **kwargs)
    except TypeError:
        raise results.Refuse(results.message(*GONE)) from None
    names = list(bound.arguments)[1:]
    first = list(inspect.signature(fn).parameters)[1:2]
    if not names or not first or names[0] != first[0]:
        raise results.Refuse(results.message(*GONE))
    key = bound.arguments[names[0]]
    owner = rx.State.get_class_substate(held.state)
    live = workcopy.raw(state)
    items = getattr(live if isinstance(live, owner) else await state.get_state(owner), held.field)
    keys = {str(item.get(held.key)) for item in (items or ()) if isinstance(item, dict) and held.key in item}
    if not isinstance(key, (str, int)) or isinstance(key, bool) or str(key) not in keys:
        raise results.Refuse(results.message(*GONE))
