"""The button a refusal offers (``ui.Refuse(action=ui.button(...))``) where the refusal is shown in place.

A press's refusal is a toast, and the toast carries its button as ``ui.toast(action=)`` does. A refusal shown in
place -- a table whose read it refused, a section or part whose load it refused, a page a rule refused -- is drawn
from the state, and a button there cannot be bound to a handler chosen at run time. So the place is noted on the
server: the button's words reach the browser (``State.ui_offers``, a table's ``refused_offer``), the handler and its
values stay on the server (``State._ui_offers``, a table's ``_refused_offer``), and the press sends only the place.
The server then hands on the handler the refusal named -- an ``@ui.action`` or ``@ui.job`` declared in the code,
found among the states by its id -- which runs as its button would: its own ``requires=``, its refusals, and the
guards lex-app learned as the app started. The browser never names a handler or its values.
"""

from __future__ import annotations

from typing import Any


def kept(action: tuple) -> tuple[str, list]:
    """(the button's words, [the handler's id, its values]) of a refusal's ``action``; ``("", [])`` without one."""
    if not action:
        return "", []
    from lex.lex_app.reflex.ui import handlers

    label, handler, values = action
    return str(label), [handlers.load_id(handler), list(values)]


def note(state: Any, place: str, action: tuple) -> None:
    """``place``'s refusal on lex.ui's ``State`` offers ``action`` (``()``: none; what was offered there goes)."""
    label, call = kept(action)
    shown, calls = dict(state.ui_offers), dict(state._ui_offers)
    if not label and place not in shown and place not in calls:
        return
    if label:
        shown[place], calls[place] = label, call
    else:
        shown.pop(place, None)
        calls.pop(place, None)
    state.ui_offers, state._ui_offers = shown, calls


def event_of(call: Any) -> Any:
    """The event that runs a kept offer -- its handler with its values -- or ``None`` when it names no ``@ui.action``
    or ``@ui.job`` of this app (a stale offer after the code changed)."""
    if not isinstance(call, (list, tuple)) or len(call) != 2:
        return None
    from lex.lex_app.reflex.ui import handlers

    try:
        _, handler = handlers.declared_handler(str(call[0]))
    except LookupError:
        return None
    values = list(call[1] or ())
    return handler(*values) if values else handler


def button(label: Any, event: Any) -> Any:
    """RFDS's small secondary button with the offer's words, beside Try again; nothing while ``label`` is empty."""
    import reflex as rx
    import rfds

    return rx.cond(label != "", rfds.button(label, intent="secondary", size="sm", on_click=event,
                                            custom_attrs={"data-lex-offer": "true"}))


def place_button(place: str) -> Any:
    """The button a refusal noted at ``place`` (:func:`note`) offers."""
    from lex.lex_app.reflex.ui.state import State

    return button(State.ui_offers.get(place, "").to(str), State.ui_offered(place))


def page_place(route: str) -> str:
    """Where a page's rule's refusal is noted: ``page:<route>``."""
    return f"page:{route}"
