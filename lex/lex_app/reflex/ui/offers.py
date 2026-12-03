"""The button a refusal offers (``ui.Refuse(action=ui.button(...))``), kept on the server while the refusal shows.

A refusal is drawn from the state -- a table whose read it refused, a section or part whose load it refused, a page a
rule refused, a form's refusal above its submit button -- or shown as a toast, and a button there cannot be bound to a
handler chosen at run time. So the place is noted on the server: the button's words reach the browser
(``State.ui_offers``, a table's ``refused_offer``), the handler, its values, the page and the person stay on the server
(``State._ui_offers``, a table's ``_refused_offer``), and the press sends only the place. The server then hands on the
handler the refusal named -- an ``@ui.action`` or ``@ui.job`` declared in the code, found among the states by its id
-- which runs as its button would: its own ``requires=``, its refusals, and the guards lex-app learned as the app
started. The browser never chooses a handler or its values.

An offer lives only while its refusal is shown there:

- it is pressed once: the press takes it, and a second press runs nothing, as a place never offered;
- it runs only on the page it was offered on (the tab's page now), for the person it was offered to;
- a new visit -- another page opened, or the same one anew -- takes every offer of the last page, except a kept form's
  (``ui.form(keep=True)``), whose refusal stays shown with it on that form's page;
- a new run of a part's load, a table's read that succeeds, a form sent again, a page whose rule now grants take the
  offer of that place;
- a toast's offer is one at a time (``toast:<n>``): the toast's close takes it (its ``on_dismiss``), and so do the next
  press of the tab (an action or a job starting) and the next refusal shown as a toast. A toast closed with no word to
  the server (the tab gone) leaves it until one of those, or the next visit.
"""

from __future__ import annotations

from typing import Any

#: Where a toast's offer is noted: ``toast:<n>``, one at a time.
TOAST = "toast:"


def kept(action: tuple, page: str = "", person: str = "") -> tuple[str, list]:
    """(the button's words, [the handler's id, its values, the page, the person]) of a refusal's ``action``;
    ``("", [])`` without one."""
    if not action:
        return "", []
    from lex.lex_app.reflex.ui import handlers

    label, handler, values = action
    return str(label), [handlers.load_id(handler), list(values), str(page or ""), str(person or "")]


def note(state: Any, place: str, action: tuple) -> None:
    """``place``'s refusal on lex.ui's ``State`` offers ``action`` (``()``: none; what was offered there goes), on the
    page the tab shows now."""
    from lex.lex_app.reflex.ui import context

    label, call = kept(action, getattr(state, "_ui_page", ""), context.user_id_of(state)) if action else ("", [])
    shown, calls = dict(state.ui_offers), dict(state._ui_offers)
    if not label and place not in shown and place not in calls:
        return
    if label:
        shown[place], calls[place] = label, call
    else:
        shown.pop(place, None)
        calls.pop(place, None)
    state.ui_offers, state._ui_offers = shown, calls


def keep_only(state: Any, places: Any) -> None:
    """A new visit: every offer goes but those of ``places`` (a kept form's refusal, still shown with it)."""
    wanted = set(places)
    if not state.ui_offers and not state._ui_offers:
        return
    state.ui_offers = {k: v for k, v in dict(state.ui_offers).items() if k in wanted}
    state._ui_offers = {k: v for k, v in dict(state._ui_offers).items() if k in wanted}


def drop_toasts(state: Any) -> None:
    """The tab's toast offer goes: the next press, or the next refusal shown as a toast."""
    if any(str(one).startswith(TOAST) for one in (*dict(state.ui_offers), *dict(state._ui_offers))):
        state.ui_offers = {k: v for k, v in dict(state.ui_offers).items() if not str(k).startswith(TOAST)}
        state._ui_offers = {k: v for k, v in dict(state._ui_offers).items() if not str(k).startswith(TOAST)}


def toast_place(state: Any, action: tuple) -> str:
    """A refusal shown as a toast offers ``action``: noted at a new ``toast:<n>`` place, the one toast offer of the
    tab (the last one's goes). ``state`` is lex.ui's ``State``, its lock held."""
    drop_toasts(state)
    state._ui_toast_seq = int(getattr(state, "_ui_toast_seq", 0) or 0) + 1
    place = f"{TOAST}{state._ui_toast_seq}"
    note(state, place, action)
    return place


def take(state: Any, place: str) -> Any:
    """A press on ``place``'s button: the event that runs its offer, once, or ``None`` -- a place offering nothing,
    an offer of another page or person, a press already taken. The offer goes with the press."""
    from lex.lex_app.reflex.ui import context

    place = str(place)
    call = dict(state._ui_offers).get(place)
    if not dict(state.ui_offers).get(place) or call is None:
        return None
    note(state, place, ())                          # pressed once: taken, whatever follows
    page = str(getattr(state, "_ui_page", "") or "")
    if not isinstance(call, (list, tuple)) or len(call) != 4 or call[2] != page:
        return None
    if place.startswith("page:") and place != page_place(page):
        return None
    if call[3] != context.user_id_of(state):
        return None
    return event_of(call)


def event_of(call: Any) -> Any:
    """The event that runs a kept offer -- its handler with its values -- or ``None`` when it names no ``@ui.action``
    or ``@ui.job`` of this app (a stale offer after the code changed)."""
    if not isinstance(call, (list, tuple)) or len(call) < 2:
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
