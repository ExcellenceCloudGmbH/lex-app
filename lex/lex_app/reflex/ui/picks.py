"""``ui.pick``: an input on each item of a keyed ``ui.each``, its key and value checked on the server.

A page build learns, for each handler a ``ui.pick`` sends to, the list its keys come from (a field of a state) and
the values it may take (a tick's ``True``/``False``, or the options' keys). The build runs as the app starts, in every
process, so the check holds before any tab opens the page. Before the handler's body runs, the key must be the key of
an item the state holds now and the value one it may take; otherwise the press is refused in words and nothing runs.
"""

from __future__ import annotations

import dataclasses
import inspect
import logging
from typing import Any

from lex.lex_app.reflex.ui import results


@dataclasses.dataclass(frozen=True)
class Held:
    """Where a picked handler's keys and values come from."""

    state: str                      # the items' state, by its full name
    field: str                      # the list field holding the items
    key: str                        # the item's field naming it
    options: tuple | None           # the values a choice may take; ``None``: a tick (True or False)
    where: tuple = ()               # (field, value) pairs the item must also hold (a ui.field_rows dialog row's kind)
    rows: bool = False              # a ``ui.field_rows`` list: a handler may take the keys of several such lists (G95)
    shown: str = ""                 # ``ui.field_rows(visible=)``: the state's field that must hold for a key (R2-1)


#: What a ``ui.field_rows`` adds to the ``where`` of its keyed items (``Build.each``): its lists are rows lists.
ROWS = ("", "ui.field_rows")
#: The first of the pair a ``ui.field_rows(visible=)`` list adds to ``where``: ``(SHOWN, field)`` (R2-1).
SHOWN = "\x00shown"


#: The handler (module and qualified name) -> what a ``ui.pick`` hands it.
_HELD: dict[str, Held] = {}

GONE = ("lex.ui.pick.gone", "This item is no longer here.")
TWICE = ("lex.ui.pick.twice", "This row's key is in two lists. Nothing was done.")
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
#
# A handler a keyed item's button runs (``ui.each(key=)``, ``ui.field_rows(beside=)``, the submit of the dialog such a
# button opens) takes that list's keys only, everywhere: an event never says which button sent it. So, as a table's
# held actions (``table_actions``) and a locked step's handlers (``steps.placed``), it sits nowhere else: the page
# that places it elsewhere -- another page's button, a form's submit, a list of another state -- is refused when it
# is built, in either order. A hand-on (``return State.remove(key)``) is checked as a press is. A ``@ui.rows`` table's
# cell button (``ui.column(show=)``, first value ``row["id"]``) is held the same way, its list the table's rows
# (``Held.field`` empty), checked by the table's own ``row_key`` -- as a table's held actions are. The one exception
# (G95): a handler of the buttons (or the dialog) of several ``ui.field_rows`` lists -- sections a project defines at
# run time -- takes a key any of those lists holds now; never a key of a list of another kind.

#: The handler (module and qualified name) -> where (a route, or ``part:<name>``) -> the lists it takes keys from: one,
#: or several ``ui.field_rows`` lists (G95).
_KEYED: dict[str, dict[str, tuple[Held, ...]]] = {}
#: The handler -> where it is placed otherwise (a plain button, a form's submit, a dialog...).
_PLAIN: dict[str, set[str]] = {}


def _list_of(held: Held) -> str:
    """``State.field``, as the project wrote the list."""
    import reflex as rx

    try:
        name = rx.State.get_class_substate(held.state).__name__
    except Exception:  # noqa: BLE001 - a state not in this app's tree: its full name
        name = held.state
    if not held.field:                          # a table's cell buttons: the table's rows
        owner = getattr(rx.State.get_class_substate(held.state), "owner", None) if name != held.state else None
        handler = getattr(rx.State.get_class_substate(held.state), "handler_name", "") if owner is not None else ""
        return f"{owner.__name__}.{handler} (a table's rows)" if owner is not None and handler else name
    return f"{name}.{held.field}"


def _clash(ctx: Any, handler: Any, keyed_on: str, held: Held, other: str) -> Exception:
    return ctx.fail(f"`{getattr(handler.fn, '__ui_key__', ident(handler))}` runs from a button of the keyed list "
                    f"`{_list_of(held)}` on {keyed_on} (its first value an item's key, checked against the items the "
                    f"state holds), and is also used on {other}.",
                    "A handler of a keyed list's buttons takes that list's keys only: give the other use a handler of "
                    "its own (a method of a few lines calling the shared one). A handler that hands on to it passes "
                    "a key the list holds.")


def place_key(ctx: Any, handler: Any, held: Held) -> None:
    """A page being built places ``handler`` on a keyed item's button, the item's key its first value. Refused when it
    is placed anywhere else, or on another list's buttons, in either order."""
    from lex.lex_app.reflex.ui import table_actions

    name, route = ident(handler), table_actions.where(ctx)
    plain = sorted(_PLAIN.get(name, ()))
    if plain:
        raise _clash(ctx, handler, route, held, plain[0])
    for where, helds in sorted(_KEYED.get(name, {}).items()):
        for known in helds:
            if known != held and not (known.rows and held.rows):
                raise _clash(ctx, handler, where, known, f"{route} as a button of another list, `{_list_of(held)}`")
    places = _KEYED.setdefault(name, {})
    if held not in places.get(route, ()):
        places[route] = (*places.get(route, ()), held)


def place_plain(ctx: Any, handler: Any) -> None:
    """A page being built places ``handler`` otherwise (not as a keyed item's button). Refused when a keyed list's
    buttons run it, in either order."""
    from lex.lex_app.reflex.ui import table_actions

    name, route = ident(handler), table_actions.where(ctx)
    keyed_at = sorted(_KEYED.get(name, {}).items())
    if keyed_at:
        raise _clash(ctx, handler, keyed_at[0][0], keyed_at[0][1][0], route)
    _PLAIN.setdefault(name, set()).add(route)


def forget(route: str) -> None:
    """The page at ``route`` is about to be built (again): the places its last build recorded go."""
    route = str(route or "")
    for registry in (_KEYED, _PLAIN):
        for name in list(registry):
            places = registry[name]
            if isinstance(places, dict):
                places.pop(route, None)
            else:
                places.discard(route)
            if not places:
                registry.pop(name)


def keyed(fn: Any) -> bool:
    return bool(_KEYED.get(f"{fn.__module__}.{fn.__qualname__}"))


async def key_held(state: Any, held: Held, key: Any) -> bool:
    """Whether ``key`` (as a browser sent it) is the key of an item ``held``'s list holds now, for this tab."""
    import reflex as rx

    from lex.lex_app.reflex.ui import workcopy

    if not isinstance(key, (str, int)) or isinstance(key, bool):
        return False
    owner = rx.State.get_class_substate(held.state)
    if not held.field:                          # a table's cell: the rows the table holds now, for this tab and person
        table = workcopy.raw(await state.get_state(owner))
        try:
            await table.row_key(key)            # as a table's held actions check a row (``table_actions.given``)
        except results.Refuse:
            return False
        return True
    live = workcopy.raw(state)
    holder = live if isinstance(live, owner) else await state.get_state(owner)
    if held.shown and not getattr(holder, held.shown, False):
        return False                            # a list the state hides: none of its keys is held (R2-1)
    items = getattr(holder, held.field)
    held_keys = {str(item.get(held.key)) for item in (items or ()) if isinstance(item, dict) and held.key in item
                 and all(item.get(name) == value for name, value in held.where)}
    return str(key) in held_keys


async def key_checked(state: Any, fn: Any, args: tuple, kwargs: dict) -> None:
    """Raise ``ui.Refuse`` ("This item is no longer here.") unless the first value of this call of ``fn`` is the key
    of an item its list holds now. The values are left as they are: the handler gets what it was given."""
    helds = list(dict.fromkeys(one for places in _KEYED[f"{fn.__module__}.{fn.__qualname__}"].values()
                               for one in places))
    try:
        bound = inspect.signature(fn).bind_partial(None, *args, **kwargs)
    except TypeError:
        raise results.Refuse(results.message(*GONE)) from None
    names = list(bound.arguments)[1:]
    first = list(inspect.signature(fn).parameters)[1:2]
    if not names or not first or names[0] != first[0]:
        raise results.Refuse(results.message(*GONE))
    refused = await key_refusal(state, helds, bound.arguments[names[0]], f"{fn.__module__}.{fn.__qualname__}")
    if refused is not None:
        raise results.Refuse(results.message(*refused))


async def key_refusal(state: Any, helds: Any, key: Any, what: str = "") -> tuple | None:
    """``None`` when exactly one of the lists ``helds`` holds ``key`` now (several lists only for ``ui.field_rows``,
    G95); else what refuses it: :data:`GONE` (none holds it), or :data:`TWICE` (two hold it -- shared lists keep their
    keys apart, so the handler is never handed a row of the wrong list; the log names the key, R2-2)."""
    holding = [held for held in helds if await key_held(state, held, key)]
    if not holding:
        return GONE
    if len(holding) > 1:
        logging.getLogger("lex.ui.picks").error(
            "lex.ui: the key %r is held by %d rows lists that %s shares (%s); refused -- give the rows keys of their "
            "own across the lists", key, len(holding), what or "a dialog", ", ".join(_list_of(one) for one in holding))
        return TWICE
    return None
