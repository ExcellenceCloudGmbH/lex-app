"""``ui.view_as``: an acting person beside the signed-in one -- an administrator viewing the app as someone else.

The signed-in person stays the one who decides: their token, claims and permissions answer every requirement and
every call of ``self.api``; the tab, its private values, its drafts and its runs stay theirs. Viewing as someone only
names a second person (:class:`Person`) a project's own reads may follow (``ui.view_as.person()``), and makes the tab
read-only: while it lasts every ``@ui.action`` and ``@ui.job`` is refused on the server -- except a handler declared
``while_viewing=True`` (the way back) -- and every write through ``self.api`` is refused, unless the project declared
``ui.view_as(..., writes=True)``. Nothing a browser sends names the acting person: only a handler's body begins it,
after the project's ``may=`` rule answered on the server, and that rule is asked again at every event.

The view's record is kept in the tab's own stored state (``State._ui_view``, a backend field: stored with the state,
never sent to the browser), so it survives a reconnect to another server process; it is bound to the signed-in person
and their sign-in (another person, or a new sign-in, finds nothing), and ends after an hour unused or eight hours. A
view that cannot be resolved fails closed (:func:`settle`).
"""

from __future__ import annotations

import asyncio
import dataclasses
import inspect
import logging
import sys
from typing import Any, Callable

from lex.lex_app.reflex.ui import results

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

#: How long a view lasts without an event, and at most, in seconds.
IDLE_SECONDS = 3600
MOST_SECONDS = 8 * 3600
#: How often the record's last use is written again, in seconds (not at every event).
TOUCH_SECONDS = 60


def _words(key: str, default: str, **values: Any) -> str:
    return results.message(f"lex.ui.view_as.{key}", default, **values)


def _now() -> float:
    import time

    return time.time()


def _ui(state: Any) -> Any:
    from lex.lex_app.reflex.ui import drafts

    return drafts._ui(state)


def _binding(state: Any) -> str:
    """The sign-in the tab belongs to now (lex-app's session binding; ``""`` without one): a new sign-in is a new one."""
    try:
        from lex.lex_app.reflex import session

        return session.binding_digest(getattr(state, "__wrapped__", state))
    except Exception:  # noqa: BLE001 - no binding known: none
        return ""


def _proxied(state: Any) -> bool:
    """Whether ``state`` is a background handler's proxy outside its ``async with``: lex.ui's state is reached through
    it under the tab's lock."""
    try:
        from reflex.istate.proxy import StateProxy
    except Exception:  # noqa: BLE001
        return False
    return isinstance(state, StateProxy) and not state._is_mutable()


async def _with_ui(state: Any, change: Callable[[Any], Any]) -> Any:
    """``change(ui)`` on lex.ui's own state of ``state``'s tab -- under the tab's lock when ``state`` is a background
    proxy -- and what it returns. Raises when the state cannot be reached."""
    from lex.lex_app.reflex.ui.state import State

    if _proxied(state):
        async with state:
            return change(await state.get_state(State))
    target = _ui(state)
    if not isinstance(getattr(target, "__wrapped__", target), State):
        target = await state.get_state(State)
    return change(target)


async def _peek(state: Any, read: Callable[[Any], Any]) -> Any:
    """``read(ui)`` of lex.ui's own state of the tab, changing nothing: a background handler's proxy is read as it was
    loaded, without taking the tab's lock (which would send the browser the state before the handler's own first
    change); any other state, or a proxy whose lex.ui state is not at hand, as :func:`_with_ui` does."""
    from lex.lex_app.reflex.ui.state import State

    if _proxied(state):
        target = _ui(state)
        if isinstance(getattr(target, "__wrapped__", target), State):
            return read(target)
    return await _with_ui(state, read)


@dataclasses.dataclass(frozen=True)
class _Found:
    """What the tab's view record says now, for the person signed in: viewing (``person``), a view that ended and
    has not been told yet (``ended``, the name), or nothing."""

    person: Person | None = None
    ended: str | None = None


def _read(ui: Any, owner: str, binding: str, now: float) -> tuple[_Found, dict | None]:
    """The record of ``ui`` (lex.ui's state) judged for ``owner`` and ``binding``: what it says, and the record to
    write instead (``None``: unchanged). Another person's or another sign-in's record is dropped; one past its times
    or unreadable becomes an ended view, to be told."""
    record = getattr(ui, "_ui_view", None)
    if not record:
        return _Found(), None
    if not owner:                               # nobody known as signed in: the record cannot be judged
        raise LookupError("the person signed in on the tab is not known")
    if not isinstance(record, dict) or record.get("owner") != owner:
        return _Found(), {}                     # another person's (or nobody's): not this person's view
    kept_binding = record.get("binding", "")
    if binding and kept_binding and kept_binding != binding:
        # Another sign-in of the same person: the view does not carry over -- it ends, said at the next write. An
        # event that names no sign-in (``""``) judges nothing by it.
        name = record.get("name") if isinstance(record.get("name"), str) else ""
        if "ended" in record:
            return _Found(ended=str(record.get("ended") or "")), None
        return _Found(ended=name), _ended(owner, binding, name)
    if "ended" in record:
        return _Found(ended=str(record.get("ended") or "")), None
    try:
        fields = [record["id"], record["name"], record.get("username", ""), record.get("email", "")]
        times = [record["began"], record["used"]]
        if not all(isinstance(one, str) for one in fields) or not all(
                isinstance(one, (int, float)) and not isinstance(one, bool) for one in times):
            raise TypeError("a view record of the wrong shape")
        person = Person(*fields)
        began, used = float(times[0]), float(times[1])
    except Exception:  # noqa: BLE001 - an unreadable record: the view has ended
        name = record.get("name") if isinstance(record.get("name"), str) else ""
        return _Found(ended=name), _ended(owner, binding, name)
    if now - used > IDLE_SECONDS or now - began > MOST_SECONDS:
        return _Found(ended=person.name), _ended(owner, binding, person.name)
    if now - used > TOUCH_SECONDS:
        return _Found(person=person), {**record, "used": now}
    return _Found(person=person), None


def _ended(owner: str, binding: str, name: str) -> dict:
    return {"owner": owner, "binding": binding, "ended": name}


def _write(ui: Any, record: dict) -> None:
    ui._ui_view = record
    shown = "" if not record or "ended" in record else str(record.get("name") or "")
    if ui.ui_viewing != shown:
        ui.ui_viewing = shown


def _ended_refusal(name: str) -> results.Refuse:
    if name:
        return results.Refuse(_words("ended", "Viewing the app as {name} has ended: nothing was changed. Try again "
                                              "to act as yourself.", name=name))
    return results.Refuse(_words("ended_someone", "Viewing the app as someone else has ended: nothing was changed. "
                                                  "Try again to act as yourself."))


def _unchecked() -> results.Refuse:
    return results.Refuse(_words("unchecked", "Whether this tab views the app as someone else cannot be checked now: "
                                              "nothing was changed. Reload the page."))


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
    """Before a handler runs (``handlers._session``): who the tab views the app as (``session.acting``), and the
    refusal that stops the handler. ``writes``: an action or a job that is no read of lex.ui's (a dialog's check or
    load, a field's ``on_change=``) and not declared ``while_viewing=True``; a file dropped.

    It fails closed. The view's record lives in the tab's own stored state (``State._ui_view``, never sent to the
    browser), bound to the signed-in person and their sign-in. A view that cannot be resolved -- past its times, the
    record unreadable, ``may=`` no longer granting or failing -- ends: reads run with nobody acting,
    the banner clears, and the person's next write is refused once in words ("... has ended: nothing was changed"). A
    record that cannot be reached at all refuses every write and runs reads with nobody acting."""
    from lex.lex_app.reflex.ui import context

    session.acting = None
    declared = _DECLARED
    session.viewing_writes = bool(declared is not None and declared.writes)
    owner, binding, now = context.user_id_of(state), _binding(state), _now()
    if declared is None:
        # No project views as anyone in this process -- yet a record may say the tab views (M-r1-1): it is kept, and
        # writes are refused while it is there; reads run with nobody acting. No record: nothing to judge.
        try:
            record = await _peek(state, lambda ui: getattr(ui, "_ui_view", None))
        except Exception:  # noqa: BLE001 - unreadable: no declaration, no record known to this process
            record = None
        if record and isinstance(record, dict) and record.get("owner") in (owner, None) and "ended" not in record:
            session.viewing_record = True
            return _unchecked() if writes else None
        return None
    try:
        found, rewrite = await _peek(state, lambda ui: _read(ui, owner, binding, now))
    except Exception:  # noqa: BLE001 - the record cannot be reached: nothing may be written meanwhile
        logger.warning("lex.ui: the view record of a tab could not be read; its writes are refused", exc_info=True)
        session.viewing_writes = False
        return _unchecked() if writes else None
    person, ended = found.person, found.ended
    if person is not None:
        user = await context.with_permissions(session)
        verdict = await asyncio.to_thread(_ask, declared, user, person)
        if verdict is not None:             # no longer granted (or failing): the view ends, said at the next write
            person, ended, rewrite = None, person.name, _ended(owner, binding, person.name)
    if ended is not None and writes:        # the person is told once, and nothing is written
        rewrite = {}
    if rewrite is not None:
        try:
            await _with_ui(state, lambda ui: _write(ui, rewrite))
        except Exception:  # noqa: BLE001 - not written: the next event judges the record again
            logger.warning("lex.ui: the view record of a tab could not be written", exc_info=True)
    if ended is not None:
        session.viewing_writes = False
        return _ended_refusal(ended) if writes else None
    session.acting = person
    if person is not None and writes and not declared.writes:
        return results.Refuse(_words("read_only", "You are viewing the app as {name}: nothing can be changed.",
                                     name=person.name))
    return None


def refuse_write(inv: Any) -> None:
    """A write through ``self.api`` while the tab views the app as someone: refused unless the project allows writes.
    Asked of the tab's record at the write, so a job that started before the view began is refused once it has."""
    session = inv.session
    person = getattr(session, "acting", None)
    declared = _DECLARED
    if declared is None and getattr(session, "viewing_record", False):
        raise _unchecked()                      # a view this process cannot judge: nothing is written (M-r1-1)
    if person is None and declared is not None:
        from lex.lex_app.reflex.ui import context

        owner, binding, now = context.user_id_of(inv.live), _binding(inv.live), _now()
        try:
            found = inv.on_loop(_with_ui(inv.live, lambda ui: _read(ui, owner, binding, now)[0]))
        except Exception:  # noqa: BLE001 - the record cannot be reached: fail closed
            raise _unchecked() from None
        if found.ended is not None:
            raise _ended_refusal(found.ended)
        person = found.person
    if person is not None and not (declared is not None and declared.writes):
        raise results.Refuse(_words("read_only", "You are viewing the app as {name}: nothing can be changed.",
                                    name=person.name))


class _ReadOnlyApi:
    """A stand-in ``self.api`` (tests) where views may be: its reads as they are, its writes refused while viewing."""

    _WRITES = ("create", "update", "delete", "calculate")

    def __init__(self, api: Any, inv: Any) -> None:
        self._api, self._inv = api, inv

    def __getattr__(self, name: str) -> Any:
        if name in self._WRITES:
            refuse_write(self._inv)
        return getattr(self._api, name)


def name_of(state: Any) -> str:
    """The acting person's name for the browser (``State.ui_viewing``), read from the tab's record when a page opens
    (holding the tab's lock): ``""`` when not viewing. Another person's or another sign-in's record is dropped here."""
    from lex.lex_app.reflex.ui import context

    ui = _ui(state)
    if _DECLARED is None:                       # a view this process cannot judge: kept, never cleared (M-r1-1)
        record = getattr(ui, "_ui_view", None)
        if isinstance(record, dict) and record.get("owner") == context.user_id_of(state) and "ended" not in record:
            return str(record.get("name") or "")
        return ""
    try:
        found, rewrite = _read(ui, context.user_id_of(state), _binding(state), _now())
    except LookupError:                         # nobody known: no view is shown (its writes are refused meanwhile)
        return ""
    if rewrite is not None:
        ui._ui_view = rewrite
    return found.person.name if found.person is not None else ""


def _closed_for_switch(ui: Any, tab: str) -> None:
    """Nothing opened under one identity is confirmed under the other: the tab's open dialog closes, and every
    one-time key of the tab (a dialog's, a review's) ends."""
    from lex.lex_app.reflex.ui import review

    ui._ui_drop_key()
    ui._ui_close_asking()
    if tab:
        review.forget_tab(tab)


class ViewAs:
    """``ui.view_as``: declare who may view the app as whom; begin and end it in a handler; read who is acting.

    A server process without the declaration that finds a tab's view record cannot judge it: it keeps the record
    and refuses writes until end runs or the state expires (``ui.view_as.end(self)``, M-r1-1)."""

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
        from lex.lex_app.reflex.ui import context as ctx

        ui, now = _ui(inv.live), _now()
        _write(ui, {"owner": ctx.user_id_of(inv.live), "binding": _binding(inv.live), "id": person.id,
                    "name": person.name, "username": person.username, "email": person.email, "began": now,
                    "used": now})
        _closed_for_switch(ui, inv.session.tab)

    def end(self, state: Any) -> None:
        """In an ``@ui.action``'s body (declared ``while_viewing=True``): view the app as the signed-in person again."""
        from lex.lex_app.reflex.ui import context

        inv = context.current()
        if inv.kind != "action":
            raise TypeError("ui.view_as.end(self) runs in an @ui.action's body")
        ui = _ui(inv.live)
        _write(ui, {})
        _closed_for_switch(ui, inv.session.tab)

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
