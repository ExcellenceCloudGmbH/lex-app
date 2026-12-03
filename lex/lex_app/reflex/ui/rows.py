"""@ui.rows: a handler that returns a table's rows, and the one way lex-app reads them."""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import functools
import inspect
from typing import Any, Callable

import reflex as rx

from lex.lex_app.reflex.ui import context, guard, workcopy


class RowsError(Exception):
    """A rows handler returned something a table cannot show. The message says what to write."""


#: The longest line a searched choice's rows handler says about its list, or gives a row (a note, a group, a reason).
SAID_CHARS = 300


@dataclasses.dataclass(frozen=True)
class Matches:
    """What ``ui.matches`` returns: a searched choice's rows and a line about the list they came from."""

    rows: Any
    note: str = ""


def matches(rows: Any, *, note: str = "") -> Matches:
    """What a searched choice's rows handler returns to say something about the list it searched (G72):
    ``return ui.matches(found, note=f"Showing {len(found)} of {total} rooms.")``.

    The note is shown under the field until its next search, as the server worked it out. Each row may also carry
    ``"group"`` (a heading over the rows that follow with the same group), ``"note"`` (a second line) and
    ``"disabled"`` (the reason it cannot be picked, a sentence: the option is drawn disabled, never accepted on the
    server, and a form sending it is refused at the field in those words). A table's rows are a plain list.
    """
    if not isinstance(note, str):
        raise TypeError(f"ui.matches(note=) is a sentence about the list searched; got {note!r}")
    return Matches(rows, note[:SAID_CHARS])


class ReadOnly(workcopy.Draft):
    """What a ``@ui.rows`` body sees as ``self``: the state's fields, which it may read but not set."""

    __slots__ = ()

    def __setattr__(self, name: str, value: Any) -> None:
        state_cls = object.__getattribute__(self, "_cls")
        raise AttributeError(f"{state_cls.__name__}.{name}: `@ui.rows` reads; change the state in a "
                             "`@ui.load` or an `@ui.action`.")


def rows(fn: Callable[..., Any] | None = None, *, requires: Any = None) -> Any:
    """A table's rows: a plain function that returns them as a list of dicts.

    lex-app calls it when a table on the page asks -- when the table appears, on refresh
    (``ui.refresh``), after an action of the same state succeeds or a job of it ends without failing,
    when the page opens again, and for
    each search when it takes ``search`` -- as the user, off the event loop, on a read-only copy of
    the state. lex-app keeps the rows in the server's memory for that table and tab (never in a
    stored state) and searches, filters, sorts and pages them itself, sending the browser only the
    visible page; a page turn or a sort does not call the handler again.

    It takes no arguments, or one: ``search``. A rows handler with ``search`` receives the table's
    search text and does the search itself (a ranked search, a search in another system). The options of
    a searched choice (``ui.field(options=State.rows)``) may also take ``values``: what the form's earlier
    choices and boxes hold now, so one choice narrows another (``{}`` in a table).

    It reads only: setting a field fails the read. The database is reached through ``self.api``,
    or directly when ``requires=`` says what the handler needs, as for every handler. What it reads
    from another state (``self.state(Other)``) is read again when that state's handler returns
    ``ui.refresh(State.rows)``.

    ``self.params`` comes from the address and can be anything: pass ``self.user`` to your logic
    so that it returns only what this user may see.
    """

    def decorate(fn: Callable[..., Any]) -> Any:
        from lex.lex_app.reflex.ui import handlers

        handlers._check_plain(fn, "rows")
        if inspect.isgeneratorfunction(fn):
            raise TypeError(f"@ui.rows {fn.__qualname__} returns its rows; it does not yield. "
                            "Return a list of dicts.")
        names = [name for name in inspect.signature(fn).parameters][1:]
        if names != ["key"] and (len(set(names)) != len(names) or not set(names) <= {"search", "values", "view"}):
            raise TypeError(f"@ui.rows {fn.__qualname__} takes no arguments, or `search` alone; got "
                            f"{', '.join(names)}. Read the page's values from `self.params`; the options of a "
                            f"searched choice may also take `values`, the form's earlier choices; a table with "
                            f"chips or switches may also give `view`, what the person chose to see; a row's details "
                            f"(`ui.table(expand=)`) take `key` alone, the row's key.")
        key = fn.__qualname__
        requirements = guard.normalise(requires)

        @functools.wraps(fn)
        def wrapper(self, *args: Any, **kwargs: Any) -> None:
            # A Reflex state turns every public method into an event; this one is read by tables only.
            if context.active() is not None:
                raise handlers._sibling_call(key, fn.__name__)
            raise RuntimeError(f"{key} is a @ui.rows handler: a table reads it (`ui.table({key}, ...)`); "
                               "it is not an event to send.")

        handlers._mark(wrapper, fn, "rows", requires=requirements, search="search" in names,
                       values="values" in names, view="view" in names, key=names == ["key"])
        wrapper.__ui_again__ = functools.partial(rows, requires=requires)
        return rx.event(wrapper)

    return decorate(fn) if fn is not None else decorate


def is_rows(handler: Any) -> bool:
    """Whether ``handler`` (``State.name``) is a ``@ui.rows`` handler."""
    return getattr(getattr(handler, "fn", None), "__ui_kind__", "") == "rows"


def takes_search(handler: Any) -> bool:
    return bool(handler.fn.__ui_options__.get("search"))


def takes_view(handler: Any) -> bool:
    """Whether a rows handler takes ``view``: what the person chose with a table's chips and switches."""
    return is_rows(handler) and bool(handler.fn.__ui_options__.get("view"))


def takes_key(handler: Any) -> bool:
    """Whether a rows handler takes ``key`` alone: the details of one row (``ui.table(expand=)``)."""
    return is_rows(handler) and bool(handler.fn.__ui_options__.get("key"))


def takes_values(handler: Any) -> bool:
    """Whether a rows handler takes ``values``: a searched choice narrowed by the form's values."""
    return is_rows(handler) and bool(handler.fn.__ui_options__.get("values"))


def owner_of(handler: Any) -> type:
    """The state class a rows handler belongs to."""
    return handler.state


def copy_of(owner: Any) -> ReadOnly:
    """The read-only copy a rows handler of ``owner`` reads. Take it while holding the user's lock."""
    live = workcopy.raw(owner)
    return ReadOnly(type(live), workcopy.snapshot(live))


async def read(handler: Any, owner: Any, *, search: str = "", draft: ReadOnly | None = None,
               values: dict | None = None, view: dict | None = None, key: Any = None, said: bool = False) -> Any:
    """Run the rows handler of ``owner`` (the live state) as the user and return what it returned.

    ``draft``: the copy to read, taken earlier under the user's lock (a read that runs without it).
    Raises what the body raised, ``guard``'s refusal when ``requires=`` is not met, or
    :class:`RowsError` when the value is not a list of dicts.
    """
    from lex.lex_app.reflex.ui import handlers

    fn = handler.fn.__ui_fn__
    options = handler.fn.__ui_options__
    ui_key = handler.fn.__ui_key__
    requirements = options.get("requires")
    session, failure = await handlers._session(owner, requirements)
    if failure is not None:
        raise failure
    live = workcopy.raw(owner)
    if draft is None:
        draft = copy_of(owner)
    inv = context.Invocation(handler=ui_key, kind="rows", session=session, loop=asyncio.get_running_loop(),
                             live=owner, orm=requirements is not None)
    inv.drafts[type(live)] = draft
    named: dict[str, Any] = {}              # by name: the handler may take them in any order
    if options.get("search"):
        named["search"] = search
    if options.get("values"):
        named["values"] = dict(values or {})
    if options.get("view"):
        named["view"] = dict(view or {})
    if options.get("key"):
        named["key"] = key
    value: Any = None
    async with contextlib.aclosing(handlers._drive(inv, "interactive", fn, draft, (), named)) as steps:
        async for step in steps:
            value = step.value
    if said:                                # a searched choice: its rows, and what the handler said about them
        if isinstance(value, Matches):
            return Matches(checked(ui_key, value.rows), value.note)
        return Matches(checked(ui_key, value))
    if isinstance(value, Matches):
        raise RowsError(f"{ui_key} returned ui.matches(...), which a searched choice's options return; a table's "
                        "rows are a list of dicts.")
    return checked(ui_key, value)


def checked(key: str, value: Any) -> list:
    """``value`` as a list of dicts, or a :class:`RowsError` that says what was returned."""
    if not isinstance(value, (list, tuple)):
        raise RowsError(f"{key} returned {type(value).__name__}; a @ui.rows handler returns a list of dicts.")
    out = []
    for index, row in enumerate(value):
        if not isinstance(row, dict):
            if hasattr(row, "_asdict"):
                row = row._asdict()
            elif hasattr(row, "keys") and hasattr(row, "__getitem__"):
                row = {k: row[k] for k in row.keys()}
            else:
                raise RowsError(f"{key} returned {type(row).__name__} as row {index}; each row is a dict "
                                "of field name to value.")
        out.append(row)
    return out


def describe(exc: BaseException, key: str, user: str) -> str:
    """The message a table shows for a failed read (logged once, with a reference)."""
    return failure(exc, key, user).args[0]


def failure(exc: BaseException, key: str, user: str) -> Exception:
    """RFDS's ``RFDSUserError`` a table shows for a failed read (logged once, with a reference), carrying the button
    a refusal offers (``ui.Refuse(action=)``) as ``lex_action`` for the table's own Try again row."""
    from rfds.errors import RFDSUserError

    from lex.lex_app.reflex.ui import handlers

    if isinstance(exc, RowsError):
        exc = RuntimeError(str(exc))
    outcome = handlers._classify(key, exc, user=user)
    error = RFDSUserError(outcome.message)
    error.lex_action = outcome.action
    error.lex_refused = outcome.kind != "error"     # a refusal shows amber in the table, a failure red (batch S, S18)
    return error
