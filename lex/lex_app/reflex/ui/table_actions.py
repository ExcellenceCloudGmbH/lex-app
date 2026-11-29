"""The handlers a table holds for its rows: what they are given, checked on the server.

A table's toolbar action that needs a selection (``ui.button(..., needs="many")``), a group's action
(``ui.table(group_actions=[...])``) and a card's toggle (``ui.cards(toggle=ui.toggle(...))``) run a lex.ui handler
for rows the person chose in the browser. The browser never names those rows to the handler: the click names the
table (a token), and the server takes the rows from the table's own state -- its selection, a group value or a key
-- and checks them against the rows the table holds now. A row the table does not hold, or a call that does not come
from its table, is refused before the handler runs.
"""

from __future__ import annotations

import dataclasses
from typing import Any

#: What a table's click sends as the handler's first value: this, then the table state's full name.
TOKEN = "lex.ui.table:"

#: Where each kind of handler is held: what it is given in place of the token.
KINDS = ("keys", "key", "group", "toggle")


@dataclasses.dataclass(frozen=True)
class Held:
    kind: str                       # "keys" (needs="many"), "key" (needs="one"), "group", "toggle"
    table: str                      # the table state's full name


#: A handler's module-qualified id -> table state full name -> how that table holds it.
_HELD: dict[str, dict[str, Held]] = {}
#: Table state full name -> its class.
_TABLES: dict[str, type] = {}


def ident(handler: Any) -> str:
    fn = getattr(handler, "fn", handler)
    body = getattr(fn, "__ui_fn__", fn)
    return f"{body.__module__}.{body.__qualname__}"


def hold(handler: Any, table: type, kind: str) -> str:
    """``table`` (a rows table state) holds ``handler`` as ``kind``; returns the token its click sends."""
    name = table.get_full_name()
    _TABLES[name] = table
    _HELD.setdefault(ident(handler), {})[name] = Held(kind, name)
    return TOKEN + name


def holds(fn: Any) -> bool:
    """Whether a table holds the handler whose body is ``fn``."""
    return f"{fn.__module__}.{fn.__qualname__}" in _HELD


def refuse(key: str, sentence: str) -> Exception:
    """A refusal in the app's language: ``lex.ui.table.<key>``, else ``sentence``."""
    from lex.lex_app.reflex.ui import results

    return results.Refuse(results.message(f"lex.ui.table.{key}", sentence))


async def given(state: Any, fn: Any, args: tuple, kwargs: dict) -> tuple[tuple, dict]:
    """The values the handler whose body is ``fn`` runs with: the table's rows in place of the token.

    The browser sends the token as the handler's first value (``keys``, ``key``, ``group``): the table's name, and
    after a ``|`` the group's value or the row's key the click was on. ``state`` is the handler's live state (hold
    the user's lock). Raises ``ui.Refuse`` when the call does not come from a table holding the handler, or names a
    row the table does not hold now. A handler no table holds gets its values unchanged.
    """
    import inspect

    held = _HELD.get(f"{fn.__module__}.{fn.__qualname__}")
    if not held:
        return args, kwargs
    try:
        bound = inspect.signature(fn).bind_partial(None, *args, **kwargs).arguments
    except TypeError:
        bound = {}
    names = list(inspect.signature(fn).parameters)[1:]
    first = names[0] if names else ""
    token = bound.get(first)
    sent = token[len(TOKEN):] if isinstance(token, str) and token.startswith(TOKEN) else ""
    name, _, rest = sent.partition("|")
    how = held.get(name)
    if how is None or name not in _TABLES:
        raise refuse("elsewhere", "This action works on the rows of its table: use it from there.")
    from lex.lex_app.reflex.ui import workcopy

    table = workcopy.raw(await state.get_state(_TABLES[name]))     # a job's state is behind its proxy
    if how.kind in ("keys", "key"):
        value: Any = await table.chosen_keys(one=how.kind == "key")
    elif how.kind == "group":
        value = await table.group_value(rest)
    else:
        value = await table.row_key(rest)
        if len(names) > 1:
            bound[names[1]] = bool(bound.get(names[1]))
    bound[first] = value
    bound.pop(next(iter(inspect.signature(fn).parameters)), None)       # self
    return (), dict(bound)
