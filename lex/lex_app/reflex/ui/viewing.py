"""``ui.view_as``: an acting person beside the signed-in one -- an administrator viewing the app as someone else.

The signed-in person stays the one who decides: their token, claims and permissions answer every requirement and
every call of ``self.api``; the tab, its private values, its drafts and its runs stay theirs. Viewing as someone only
names a second person (:class:`Person`) a project's own reads may follow (``ui.view_as.person()``), and makes the tab
read-only: while it lasts every ``@ui.action`` and ``@ui.job`` is refused on the server -- except a handler declared
``while_viewing=True`` (the way back) -- and every write through ``self.api`` is refused, unless the project declared
``ui.view_as(..., writes=True)``. Nothing a browser sends names the acting person: only a handler's body begins it,
after the project's ``may=`` rule answered on the server, and that rule is asked again at every event.

The acting person is kept as a ``ui.private`` value is -- in this process's memory, bound to the tab and to the
signed-in person (another person signing in on the tab finds nothing), gone after an hour unused or eight hours.
"""

from __future__ import annotations

import asyncio
import dataclasses
import inspect
import logging
import sys
from typing import Any, Callable

from lex.lex_app.reflex.ui import private, results

logger = logging.getLogger(__name__)


@dataclasses.dataclass(frozen=True)
class Person:
    """Who the signed-in person views the app as: an id and the words that name them. It carries no permissions and
    no token: what may be done is always the signed-in person's."""

    id: str
    name: str
    username: str = ""
    email: str = ""

    def __post_init__(self) -> None:
        for field, most in (("id", 200), ("name", 200), ("username", 200), ("email", 320)):
            value = getattr(self, field)
            if not isinstance(value, str) or len(value) > most or any(ord(one) < 32 for one in value):
                raise TypeError(f"ui.Person({field}=) is text on one line, at most {most} characters; got {value!r}")
        if not self.id.strip() or not self.name.strip():
            raise TypeError("ui.Person(id, name) needs the person's id and the words that name them: "
                            "ui.Person(\"17\", \"Anna Berg\")")


@dataclasses.dataclass(frozen=True)
class Declared:
    """What ``ui.view_as(...)`` declared: who may view as whom, and whether writes are allowed while viewing."""

    may: Callable[[Any, Person], Any]
    writes: bool
    module: str


#: The project's declaration, or ``None`` (viewing as someone is then impossible).
_DECLARED: Declared | None = None

#: Where the acting person is kept: lex.ui's own state, for the tab and the signed-in person, across pages.
_FIELD = private.Private(idle_minutes=60, max_hours=8, keep=True)
_FIELD.name = "_ui_view_as"


def _words(key: str, default: str, **values: Any) -> str:
    return results.message(f"lex.ui.view_as.{key}", default, **values)


def _ui(state: Any) -> Any:
    from lex.lex_app.reflex.ui import drafts

    return drafts._ui(state)


def kept(state: Any) -> Person | None:
    """The acting person kept for ``state``'s tab and its signed-in person, or ``None``."""
    found = private.peek(_ui(state), _FIELD)
    return found if isinstance(found, Person) else None


async def _kept_for(state: Any) -> Person | None:
    """:func:`kept` for any state of the tab: one under lex.ui's own state directly, another (lex.ui's own views) by
    asking Reflex for lex.ui's state of the same tab."""
    from lex.lex_app.reflex.ui.state import State

    target = _ui(state)
    if not isinstance(getattr(target, "__wrapped__", target), State):
        try:
            target = await state.get_state(State)
        except Exception:  # noqa: BLE001 - no lex.ui state reachable: its handlers ask again with their own state
            return None
    found = private.peek(target, _FIELD)
    return found if isinstance(found, Person) else None


def _ask(declared: Declared, user: Any, person: Person) -> str | None:
    """The project's ``may=`` for ``user`` and ``person``: ``None`` when it grants, else the refusal's words. A rule
    that fails or answers anything but ``True`` refuses."""
    try:
        answer = declared.may(user, person)
    except results.Refuse as refused:
        return str(refused.message or "") or _words("may_not", "You may not view the app as {name}.", name=person.name)
    except Exception:  # noqa: BLE001 - the project's rule failing is logged; nothing is granted
        logger.exception("lex.ui: ui.view_as(may=) failed for %s", person.id)
        answer = False
    if answer is True:
        return None
    if isinstance(answer, str) and answer.strip():
        return answer
    return _words("may_not", "You may not view the app as {name}.", name=person.name)


async def settle(state: Any, session: Any, writes: bool) -> Exception | None:
    """Before a handler runs (``handlers._session``): the acting person of the tab, asked of the project's rule again
    (``session.acting``), and the refusal that stops the handler: a write while viewing, or once the view is no longer
    granted (a read then runs with nobody acting).
    ``writes``: the handler is an action or a job not declared ``while_viewing=True``."""
    person = await _kept_for(state)
    session.acting = person
    declared = _DECLARED
    session.viewing_writes = bool(declared is not None and declared.writes)
    if person is None:
        return None
    if declared is None:                         # the declaration went (a reload): no view is granted any more
        return results.Refuse(_words("ended", "Viewing as {name} has ended. Reload the page.", name=person.name))
    from lex.lex_app.reflex.ui import context

    user = await context.with_permissions(session)
    refusal = await asyncio.to_thread(_ask, declared, user, person)
    if refusal is not None:
        # No longer granted: nobody is acting for a read (the signed-in person's own view, never another's), and no
        # write runs until the view is ended -- the way back (``while_viewing=True``) still does.
        session.acting, session.viewing_writes = None, False
        if writes:
            return results.Refuse(_words("no_longer", "You may no longer view the app as {name}. End the view to go "
                                                      "on.", name=person.name))
        return None
    if writes and not declared.writes:
        return results.Refuse(_words("read_only", "You are viewing the app as {name}: nothing can be changed.",
                                     name=person.name))
    return None


def refuse_write(session: Any) -> None:
    """``self.api``'s writes while viewing as someone: refused unless the project allows writes."""
    person = getattr(session, "acting", None)
    if person is not None and not getattr(session, "viewing_writes", False):
        raise results.Refuse(_words("read_only", "You are viewing the app as {name}: nothing can be changed.",
                                    name=person.name))


class _ReadOnlyApi:
    """A stand-in ``self.api`` (tests) while viewing as someone: its reads as they are, its writes refused."""

    _WRITES = ("create", "update", "delete", "calculate")

    def __init__(self, api: Any, session: Any) -> None:
        self._api, self._session = api, session

    def __getattr__(self, name: str) -> Any:
        if name in self._WRITES:
            refuse_write(self._session)
        return getattr(self._api, name)


def name_of(state: Any) -> str:
    """The acting person's name for the browser (``State.ui_viewing``): ``""`` when not viewing."""
    person = kept(state)
    return person.name if person is not None else ""


class ViewAs:
    """``ui.view_as``: declare who may view the app as whom; begin and end it in a handler; read who is acting."""

    def __call__(self, *, may: Callable[[Any, Person], Any], writes: bool = False) -> None:
        """``ui.view_as(may=may_view_as)``, once, at module level: ``may_view_as(user, person)`` -- ``user`` the
        signed-in person (``.permissions``, ``.roles``, ``.claims`` as in a ``@ui.rule``), ``person`` a
        :class:`Person` -- returns ``True`` to allow, else ``False`` or the refusal's sentence. It is asked when a
        view begins and again at every event while it lasts, on the server. ``writes=True`` lets handlers and
        ``self.api`` write while viewing (the signed-in person's permissions still decide); by default viewing is
        read-only."""
        global _DECLARED
        if not callable(may):
            raise TypeError(f"ui.view_as(may=) is a function may(user, person) returning True to allow; got {may!r}")
        try:
            inspect.signature(may).bind(None, None)
        except (TypeError, ValueError) as wrong:
            raise TypeError("ui.view_as(may=) is called with the signed-in user and the person: "
                            "`def may_view_as(user, person): ...`") from wrong
        if not isinstance(writes, bool):
            raise TypeError(f"ui.view_as(writes=) is True or False; got {writes!r}")
        module = str(sys._getframe(1).f_globals.get("__name__", ""))
        if _DECLARED is not None and _DECLARED.module != module:
            raise ValueError(f"ui.view_as() is already declared, in module {_DECLARED.module!r}: a project declares "
                             f"once who may view the app as whom; move this call ({module!r}) there.")
        _DECLARED = Declared(may, writes, module)

    def begin(self, state: Any, person: Person) -> None:
        """In an ``@ui.action``'s body: view the app as ``person`` from now on, in this tab, once the project's rule
        allows it for the signed-in person. Refused (``ui.Refuse``) when it does not, when nothing is declared, and
        for the signed-in person themselves."""
        from lex.lex_app.reflex.ui import context

        inv = context.current()
        if inv.kind != "action":
            raise TypeError("ui.view_as.begin(self, person) runs in an @ui.action's body: it changes the tab at once")
        if not isinstance(person, Person):
            raise TypeError(f"ui.view_as.begin(self, person) takes a ui.Person(id, name); got {person!r}")
        declared = _DECLARED
        if declared is None:
            raise results.Refuse(_words("none", "Viewing the app as someone else is not available."))
        if person.id == inv.session.user.id:
            raise results.Refuse(_words("self", "You are signed in as {name} already.", name=person.name))
        user = inv.on_loop(context.with_permissions(inv.session))
        refusal = _ask(declared, user, person)
        if refusal is not None:
            raise results.Refuse(refusal)
        private.put(_ui(inv.live), _FIELD, person)
        _ui(inv.live).ui_viewing = person.name

    def end(self, state: Any) -> None:
        """In an ``@ui.action``'s body (declared ``while_viewing=True``): view the app as the signed-in person again."""
        from lex.lex_app.reflex.ui import context

        inv = context.current()
        if inv.kind != "action":
            raise TypeError("ui.view_as.end(self) runs in an @ui.action's body")
        private.put(_ui(inv.live), _FIELD, None)
        _ui(inv.live).ui_viewing = ""

    def person(self) -> Person | None:
        """In a handler's body: who the tab views the app as (a :class:`Person`), or ``None``. The signed-in person is
        ``self.user`` throughout, whose permissions decide."""
        from lex.lex_app.reflex.ui import context

        return context.current().session.acting

    @property
    def shown(self) -> Any:
        """The acting person's name in the browser (``""`` when not viewing): for a banner or a raw component."""
        from lex.lex_app.reflex.ui.state import State

        return State.ui_viewing

    @property
    def said(self) -> Any:
        """"Viewing the app as Anna Berg" while the tab views it as someone, else ``""``: the sentence of
        ``ui.frame(banner=ui.message(ui.view_as.said), banner_action=ui.button("Exit", ...))``."""
        global _SAID
        if _SAID is None:
            import reflex as rx

            from lex.lex_app.reflex.ui.pages.parts import say
            from lex.lex_app.reflex.ui.state import State

            _SAID = rx.cond(State.ui_viewing != "", say("Viewing the app as {name}", name=State.ui_viewing), "")
        return _SAID


#: ``ui.view_as.said``, made once: the frame's banner knows it by itself.
_SAID: Any = None

view_as = ViewAs()


def forget() -> None:
    """Forget the declaration (tests)."""
    global _DECLARED
    _DECLARED = None
