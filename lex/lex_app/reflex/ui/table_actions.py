"""The handlers a table holds for its rows: what they are given, checked on the server.

A table's toolbar action that needs a selection (``ui.button(..., needs="many")``), a group's action
(``ui.table(group_actions=[...])``) and a card's toggle (``ui.cards(toggle=ui.toggle(...))``) run a lex.ui handler
for rows the person chose in the browser. The browser never names those rows to the handler: the click names the
table (a token), and the server takes the rows from the table's own state -- its selection, a group value or a key
-- and checks them against the rows the table holds now. A handler that also takes ``view`` is given what the person
-- chose with the table's chips and switches, read from the same state. A row the table does not hold, or a call that does not come
from its table, is refused before the handler runs.
"""

from __future__ import annotations

import contextlib
import contextvars
from typing import Any, Iterator

#: What a table's click sends as the handler's first value: this, then the table state's full name.
TOKEN = "lex.ui.table:"

#: Where each kind of handler is held: what it is given in place of the token.
KINDS = ("keys", "key", "group", "toggle")


#: A handler's module-qualified id -> {(route, table state full name): kind} -- where tables hold it. A page built
#: again forgets its route's entries first (:func:`forget`).
_HELD: dict[str, dict[tuple[str, str], str]] = {}
#: A handler's module-qualified id -> the routes where it is placed outside a table (a button, a form, a dialog).
_PLAIN: dict[str, set[str]] = {}
#: Table state full name -> its class.
_TABLES: dict[str, type] = {}
#: While lex-app learns a page as the app starts (``leave.learn_part``): the handlers the tables made so far will hold.
_EXPECTING: contextvars.ContextVar["set[str] | None"] = contextvars.ContextVar("lex_ui_expecting", default=None)


@contextlib.contextmanager
def expecting() -> Iterator[set[str]]:
    """Collect the handlers the tables made inside the block will hold (:func:`expect`): when the build fails before a
    table is built, they are refused rather than run with the browser's keys."""
    token = _EXPECTING.set(set())
    try:
        yield _EXPECTING.get()
    finally:
        _EXPECTING.reset(token)


def expect(*handlers: Any) -> None:
    """A table was made that will hold ``handlers`` once it is built (its ``needs=`` actions, group actions, a card's
    toggle); noted only while lex-app learns a page (:func:`expecting`)."""
    found = _EXPECTING.get()
    if found is not None:
        found.update(ident(one) for one in handlers if one is not None)


def ident(handler: Any) -> str:
    fn = getattr(handler, "fn", handler)
    body = getattr(fn, "__ui_fn__", fn)
    return f"{body.__module__}.{body.__qualname__}"


def where(ctx: Any) -> str:
    """The route a part is built for; a part without one (a dashboard, ``ui.embed``) by its name."""
    return str(ctx.route or f"part:{ctx.page}")


def _clash(ctx: Any, handler: Any, held_on: str, plain_on: str) -> Exception:
    return ctx.fail(f"`{handler.fn.__ui_key__}` is a table's action on {held_on} (given its rows by the table) and is "
                    f"also used outside a table on {plain_on}.",
                    "A handler a table holds runs only from that table: give the other use a handler of its own "
                    "(a method of a few lines calling the shared one).")


def hold(ctx: Any, handler: Any, table: type, kind: str) -> str:
    """``table`` (a rows table state) holds ``handler`` as ``kind`` on the page ``ctx`` builds; returns the token its
    click sends. Refused when the handler is also placed outside a table (:func:`placed`), in either order."""
    name, route, key = table.get_full_name(), where(ctx), ident(handler)
    plain = sorted(_PLAIN.get(key, ()))
    if plain:
        raise _clash(ctx, handler, route, plain[0])
    _TABLES[name] = table
    _HELD.setdefault(key, {})[(route, name)] = kind
    from lex.lex_app.reflex.ui import leave

    leave.seen(handler)
    return TOKEN + name


def placed(ctx: Any, handler: Any) -> None:
    """A page being built places ``handler`` outside a table (a button, a form's submit, a dialog). Refused when a
    table holds it, in either order."""
    key = ident(handler)
    route = where(ctx)
    held = sorted(_HELD.get(key, ()))
    if held:
        raise _clash(ctx, handler, held[0][0], route)
    _PLAIN.setdefault(key, set()).add(route)
    from lex.lex_app.reflex.ui import leave

    leave.seen(handler)


def forget(route: str) -> None:
    """The page at ``route`` is about to be built (again): what its last build recorded goes."""
    route = str(route or "")
    for key in list(_HELD):
        _HELD[key] = {place: kind for place, kind in _HELD[key].items() if place[0] != route}
        if not _HELD[key]:
            _HELD.pop(key)
    for key in list(_PLAIN):
        _PLAIN[key].discard(route)
        if not _PLAIN[key]:
            _PLAIN.pop(key)


def holds(fn: Any) -> bool:
    """Whether a table holds the handler whose body is ``fn``."""
    return bool(_HELD.get(f"{fn.__module__}.{fn.__qualname__}"))


def refuse(key: str, sentence: str) -> Exception:
    """A refusal in the app's language: ``lex.ui.table.<key>``, else ``sentence``."""
    from lex.lex_app.reflex.ui import results

    return results.Refuse(results.message(f"lex.ui.table.{key}", sentence))


def sent_table(fn: Any, args: tuple, kwargs: dict) -> str:
    """The table named by the token a table's button sent as the handler's first value ('' when it names none)."""
    import inspect

    try:
        bound = inspect.signature(fn).bind_partial(None, *args, **kwargs).arguments
    except TypeError:
        return ""
    names = list(inspect.signature(fn).parameters)[1:]
    token = bound.get(names[0]) if names else None
    sent = token[len(TOKEN):] if isinstance(token, str) and token.startswith(TOKEN) else ""
    return sent.partition("|")[0]


async def given(state: Any, fn: Any, args: tuple, kwargs: dict) -> tuple[tuple, dict]:
    """The values the handler whose body is ``fn`` runs with: the table's rows in place of the token.

    The browser sends the token as the handler's first value (``keys``, ``key``, ``group``): the table's name, and
    after a ``|`` the group's value or the row's key the click was on. ``state`` is the handler's live state (hold
    the user's lock). Raises ``ui.Refuse`` when the call does not come from a table holding the handler, or names a
    row the table does not hold now. A handler no table holds gets its values unchanged.
    """
    import inspect

    from lex.lex_app.reflex.ui import leave

    if leave.unlearned(fn):                 # held by a raw page that could not be built: only that page's table knows
        raise refuse("elsewhere", "This action works on the rows of its table: use it from there.")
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
    how = next((kind for (_, table), kind in held.items() if table == name), None)
    if how is None or name not in _TABLES:
        raise refuse("elsewhere", "This action works on the rows of its table: use it from there.")
    from lex.lex_app.reflex.ui import workcopy

    table = workcopy.raw(await state.get_state(_TABLES[name]))     # a job's state is behind its proxy
    if how in ("keys", "key"):
        value: Any = await table.chosen_keys(one=how == "key")
        if how == "keys":
            value = sorted(value)           # the same rows are the same call, whatever order they were ticked in
    elif how == "group":
        value = await table.group_value(rest)
    else:
        value = await table.row_key(rest)
        if len(names) > 1:
            bound[names[1]] = bool(bound.get(names[1]))
    bound[first] = value
    bound.pop(next(iter(inspect.signature(fn).parameters)), None)       # self
    if how != "toggle" and "view" in names[1:]:
        # What the person chose with the table's chips and switches, as the server holds it: never what the browser
        # sent. In the parameter's own place, so a review's summary and its key see it as the job does.
        bound["view"] = table._view()
        bound = {name: bound[name] for name in names if name in bound}
    return (), dict(bound)
