"""A form's values on the server: what each kind of field accepts, and which handler receives which fields.

A form is submitted once, to one handler. Before that handler's body runs, lex-app checks what the
browser sent against the fields the page declared -- required, and the field's kind -- and turns
each value into a Python value. A value that does not pass never reaches the body: its message is
kept for the field (``ui_invalid``) and the handler ends there.

A choice searched on the server (``options=`` a ``@ui.rows`` handler) is the one field that talks to
the server before the form is sent: :func:`ask` records what the user typed, in order, and
:func:`search` runs the rows handler for it without holding the tab,
keeps a page of matches for the browser (``ui_matches``, never stored with the state: a label is data)
and remembers, on the server only, every value it offered to the tab (``_ui_offered``, the ids). The
form's value is checked against those.
"""

from __future__ import annotations

import asyncio
import dataclasses
import datetime
import inspect
import math
import re
from decimal import Decimal
from typing import Any

from lex.lex_app.reflex.ui import results, runs

#: What a field can be: the words ``ui.fact`` takes for showing a value.
KINDS = ("text", "number", "money", "percent", "date", "datetime", "year", "bool", "choice", "choices", "file", "email")

#: The name of the handler argument that receives a form's values.
VALUES = "values"

#: How many matches a searched choice offers at a time: the first page of what the search found.
MATCHES = 50
#: Most values a searched choice remembers having offered to a tab; past it, only the latest search's count.
OFFERED = 1000
#: The shortest time between two runs of one field's search in a tab, in seconds. One run at a time:
#: what is typed meanwhile is searched when it ends (the newest text only), so a search sent in a loop
#: takes one of the shared pool's workers, never all of them.
SEARCH_INTERVAL = 0.25
#: (tab, field) -> when its last run ended; the (tab, field)s whose search is running now.
_SEARCHED: dict[tuple[str, str], float] = {}
_SEARCHING: set[tuple[str, str]] = set()

_YES = (True, "on", "true", "True", "1", "yes")


@dataclasses.dataclass(frozen=True)
class Expect:
    """One field as the server checks it."""

    key: str
    kind: str = "text"
    required: bool = False
    options: tuple | None = None        # a fixed choice's values (one or several)
    options_field: str = ""             # options from the state: the field of the handler's state holding them
    search: str = ""                    # searched on the server: the field's id, under which the offered values are kept
    files: str = ""                     # a file field: its id; the files are the server's (``uploads``), never sent
    many: bool = False                  # a file field taking several files: the handler gets a list
    rows: tuple = ()                    # ``ui.repeat``: the Expect of each field of a row
    low: int = 0                        # ``ui.repeat``: the fewest rows (``min=``)
    high: int = 0                       # ``ui.repeat``: the most rows (``max=``, else the rows it draws)
    when: tuple = ()                    # ``visible_when=``: (the other field's key, the values that show it, as text)
    new: bool = False                   # ``allow_new=True``: a value not among the options is the user's own
    most: int = 0                       # ``max_length=``: the most characters a text takes (0: none of its own)
    #: ``ui.field_rows(visible=)``: the field of the handler's state saying whether the rows are shown (G95); while
    #: it does not hold, the rows arrive empty and nothing in them is read.
    shown_field: str = ""
    #: Judged for a side button that does not need it (``ui.button(needs=[...])``): nothing in it is required --
    #: a ``ui.field_rows`` row's own ``required`` too -- and every value is still read by its kind.
    relaxed: bool = False


def needing(fields: tuple, needs: tuple) -> tuple:
    """``fields`` as a side button with ``needs=`` judges them: the ones it names are required (a repeat: one row at
    least), every other is :attr:`Expect.relaxed` -- not required, no fewest rows, its rows' fields not required."""
    def relax(expect: Expect) -> Expect:
        return dataclasses.replace(expect, required=False, low=0, relaxed=True,
                                   rows=tuple(relax(one) for one in expect.rows))

    def need(expect: Expect) -> Expect:
        if expect.kind == "repeat":
            return dataclasses.replace(expect, low=max(expect.low, 1))
        return dataclasses.replace(expect, required=True)

    return tuple(need(one) if one.key in needs else relax(one) for one in fields)


@dataclasses.dataclass(frozen=True)
class Check:
    """A rule across a form's fields (``ui.check``): ``holds(values)`` is true when it is kept; ``words`` say what is
    missing while it is not; ``fields`` the keys it reads -- it is judged only once each holds a value that passed its
    own rules, and a refusal is marked at the first."""

    words: str
    holds: Any
    fields: tuple


def _unfilled(value: Any) -> bool:
    """Whether a checked value holds nothing: no value, empty text, no rows or choices (a box's ``False`` is one)."""
    return value is None or value == "" or value == [] or value == {}


#: (tab, visit, form, rule) of the failing rules already logged: once per form opening (bounded).
_LOGGED: "dict[tuple, None]" = {}
LOGGED_MOST = 1000


def _copied(value: Any) -> Any:
    """``value`` with every dict, list and tuple copied (the values a rule gets): a rule changing them changes nothing
    the handler receives. Other values -- numbers, dates, files -- are the same objects (none of them is changed in
    place)."""
    if isinstance(value, dict):
        return {key: _copied(one) for key, one in value.items()}
    if isinstance(value, list):
        return [_copied(one) for one in value]
    if isinstance(value, tuple):
        return tuple(_copied(one) for one in value)
    return value


def opening_of(state: Any) -> tuple:
    """The form opening ``state``'s event belongs to: (the tab, its visit). ``()`` without a tab."""
    try:
        tab = str(getattr(state, "__wrapped__", state).router.session.client_token or "")
    except Exception:  # noqa: BLE001 - no router data: no opening known
        return ()
    return (tab, str(getattr(state, "ui_visit", "") or ""))


def failing(receives: "Receives", values: dict, problems: dict, opening: tuple = ()) -> list[int]:
    """The places in ``receives.checks`` of the rules that do not hold for ``values`` (as :func:`check` read them):
    a rule is judged only when none of its fields has a problem of its own and each holds a value; it gets a copy of
    the values. A rule that raises is the project's mistake: logged once per form opening (``opening``), and counted
    as not kept -- the server never takes a value it could not judge."""
    if not receives.checks:
        return []
    wrong = {str(name).split(".", 1)[0] for name in problems}
    out: list[int] = []
    for index, one in enumerate(receives.checks):
        if any(key in wrong or _unfilled(values.get(key)) for key in one.fields):
            continue
        try:
            kept = bool(one.holds(_copied(values)))
        except Exception:  # noqa: BLE001 - a project's rule failing is logged; the form is not taken
            seen = (*opening, receives.where, index) if opening else None
            if seen is None or seen not in _LOGGED:
                import logging

                logging.getLogger(__name__).exception("lex.ui: the rule %r of %s failed; the form is not taken",
                                                      one.words, receives.where or "a form")
                if seen is not None:
                    _LOGGED[seen] = None
                    while len(_LOGGED) > LOGGED_MOST:
                        _LOGGED.pop(next(iter(_LOGGED)))
            kept = False
        if not kept:
            out.append(index)
    return out


def crossed(receives: "Receives", values: dict, problems: dict, opening: tuple = ()) -> dict[str, str]:
    """The rules that do not hold, as problems: each one's words at its first field (a field's own problem, or an
    earlier rule's there, stays)."""
    out: dict[str, str] = {}
    for index in failing(receives, values, problems, opening):
        one = receives.checks[index]
        if one.fields[0] not in problems and one.fields[0] not in out:
            out[one.fields[0]] = one.words
    return out


@dataclasses.dataclass(frozen=True)
class Receives:
    """What a handler receives as its ``values``: the fields, and for a wizard which step holds which."""

    fields: tuple = ()
    steps: tuple = ()                   # per step, the keys of its fields; empty for a form without steps
    where: str = ""                     # the page and slot that declared it, for a message
    dialog: bool = False                # a button's ask= dialog: an action's stays open until it succeeds
    #: A field's ``on_change=`` handler: its values are read by each field's own rules, and a value that does not pass
    #: arrives empty instead of stopping it -- the person is still filling the form in. It marks nothing: no field
    #: message, no "sent", no result, no wizard step, no file handed over, no dialog closed.
    live: bool = False
    #: A live handler of a ``ui.dialog``'s field: the dialog's submit (its id). It runs only while that dialog is open
    #: in the tab, for the person it was opened for, and its leading values are the ones the server holds for it.
    live_dialog: str = ""
    #: A live handler of a ``ui.repeat`` row's field: the repeat's key. It takes the row's place in the checked rows
    #: before ``values``, and runs only for a place those rows hold.
    live_row: str = ""
    #: A button beside a form's submit (``ui.form(buttons=)``): the submit's key. Its values are checked as the
    #: submit's -- a problem is marked at the field, under the submit's key, and the body does not run -- and nothing
    #: else is marked: no "sent", no result, no wizard step, no file handed over; its refusal is a toast.
    aside: str = ""
    #: The state whose fields the checks read (a choice's options from the state, a ``ui.field_rows``'s rows): the
    #: submit's (its full name). A button beside the submit, or a field's ``on_change=``, of another state is checked
    #: against the submit's state -- the rows and options the form showed -- never its own. ``""``: the handler's own.
    owner: str = ""
    #: The form's rules across fields (``ui.check``, G79): judged at the press -- a rule that does not hold marks its
    #: words at its first field -- and, with ``missing=True``, in the live "Still missing:" line.
    checks: tuple = ()

    @property
    def marks(self) -> bool:
        """Whether the handler is the form's own submit, which marks the form (sent, done, its refusal in place)."""
        return not self.live and not self.aside


#: Handler id (module and qualified name) -> what it receives. Filled when a page is built.
_RECEIVES: dict[str, Receives] = {}


def ident(handler: Any) -> str:
    """A handler's module-qualified id: two states in different modules may share a name."""
    fn = getattr(handler, "fn", handler)
    body = getattr(fn, "__ui_fn__", fn)
    return f"{body.__module__}.{body.__qualname__}"


def register(handler: Any, receives: Receives) -> None:
    """Record that ``handler`` receives these fields. A handler is the submit of one set of fields."""
    name = ident(handler)
    known = _RECEIVES.get(name)
    if known is not None and (known.fields, known.steps, known.live, known.live_row, known.aside, known.owner) != (
            receives.fields, receives.steps, receives.live, receives.live_row, receives.aside, receives.owner):
        raise ValueError(f"`{runs.key_of(handler)}` already receives the fields of {known.where}, which are not "
                         f"the same as these. A handler receives one set of fields: give this form or button a "
                         f"handler of its own.")
    _RECEIVES[name] = receives


@dataclasses.dataclass(frozen=True)
class Search:
    """A choice searched on the server: the rows handler that searches, and the field's key in ``ui_invalid``."""

    source: Any
    invalid: str
    receives: str = ""                  # the id of the handler whose form holds it: its values are checked as that form


#: Searched field id (``module.State.handler|key``) -> its search. Filled when a page is built; the
#: browser names only the id, and an id that is not here is ignored.
_SEARCHES: dict[str, Search] = {}


def searched(field: str, source: Any, invalid: str, receives: str = "") -> str:
    """Record that the field ``field`` is searched by the rows handler ``source``.

    Returns ``""``, or the rows handler the field already searches when it is another one.
    """
    known = _SEARCHES.get(field)
    if known is not None and known.source.fn.__ui_key__ != source.fn.__ui_key__:
        return known.source.fn.__ui_key__
    _SEARCHES[field] = Search(source, invalid, receives)
    return ""


def _row_text(key: str, row: dict, name: str, index: int) -> str:
    """A row's ``"group"``, ``"note"`` or ``"disabled"`` (G72) as the text shown, at most ``rows.SAID_CHARS``; ``""``
    when it is not there. Anything but text (or nothing) is the rows handler's mistake."""
    from lex.lex_app.reflex.ui import rows

    found = row.get(name)
    if found in (None, "", False):
        return ""
    if not isinstance(found, str):
        raise rows.RowsError(f"{key}: row {index} has {name}={found!r}; a choice's row gives \"{name}\" as a "
                             f"sentence" + (" -- the reason it cannot be picked: "
                                            "`\"disabled\": \"Booked all day.\"`." if name == "disabled" else "."))
    return " ".join(found.split())[:rows.SAID_CHARS]


def _offer(key: str, raw: Any, text: str) -> dict[str, tuple[Any, str, dict]]:
    """A page of the rows ``raw`` as matches: the value as text -> (the row's own id, its label, how it is shown:
    ``{"description", "disabled", "group"}``).

    ``text`` is what the user typed when the rows handler does not search itself: its words are
    then matched against the labels, folded as RFDS's browser filter folds them.
    """
    from rfds.components.inputs.combobox import fold_match

    from lex.lex_app.reflex.ui import rows

    found: dict[str, tuple[Any, str]] = {}
    for index, row in enumerate(rows.checked(key, raw)):
        missing = [name for name in ("id", "label") if row.get(name) in (None, "")]
        if missing:
            raise rows.RowsError(f"{key}: row {index} has no {' and no '.join(missing)}. The rows of a choice give "
                                 "`id`, the value the handler receives, and `label`, the words the user reads: "
                                 "`{\"id\": order.id, \"label\": order.name}`.")
        ident, label = row["id"], str(row["label"])
        if text and not fold_match(text, label):
            continue
        value = str(ident)
        if value in found:
            raise rows.RowsError(f"{key}: two rows have the id {value!r}; `id` is different on every row.")
        reason, note = _row_text(key, row, "disabled", index), _row_text(key, row, "note", index)
        shown = {"description": reason or note, "disabled": "true" if reason else "",
                 "group": _row_text(key, row, "group", index)}
        found[value] = (ident, label, shown)    # the handler receives the row's own id: an int stays an int
        if len(found) == MATCHES:
            break
    return found


def _unpickable_digest(field: str, text: Any) -> str:
    """A disabled option's value or label as the server notes it: a digest of the text folded as typed (spaces
    collapsed, case folded), so no row data is kept with the stored state."""
    import hashlib

    folded = " ".join(str(text or "").split()).casefold()
    return hashlib.sha256(f"{field}\x00{folded}".encode("utf-8")).hexdigest()[:32]


def unpickable(state: Any, field: str, raw: Any) -> str | None:
    """The reason the searched field ``field`` refuses ``raw`` -- the value or the label of an option offered
    disabled, as sent or typed -- or ``None``. Its words are the row's reason while this process holds them, else
    lex-app's sentence."""
    if state is None or not " ".join(str(raw or "").split()):
        return None
    digest = _unpickable_digest(field, raw)
    if digest not in list(dict(getattr(state, "_ui_unpickable", None) or {}).get(field) or []):
        return None
    why = dict(dict(getattr(state, "_ui_unpickable_why", None) or {}).get(field) or {}).get(digest)
    return str(why) if why else _say("unpickable", "This option cannot be chosen.")


def forget_offers(state: Any, *, visit: bool = False) -> None:
    """Drop what searched choices offered to another user of the tab; on a new visit, the matches shown.

    ``state`` is the tab's ``ui.State`` (call while holding its lock). The offers stay for the same
    user across visits: a kept form accepts a value chosen before the user left (1.935).
    """
    from lex.lex_app.reflex.ui import context

    user = context.user_id_of(state)
    if str(state._ui_offered_to or "") != user:
        if state._ui_offered or state.ui_matches or state._ui_unpickable or state.ui_matches_said:
            state._ui_offered, state.ui_matches, state.ui_matches_said = {}, {}, {}
            state._ui_unpickable, state._ui_unpickable_why = {}, {}
        state._ui_offered_to = user
    elif visit and (state.ui_matches or state.ui_matches_said):
        state.ui_matches, state.ui_matches_said = {}, {}


def ask(state: Any, field: str, text: Any, values: Any = None) -> Any:
    """The user typed ``text`` into the searched field ``field`` (``""`` when it opens).

    ``values``: what the browser holds for the form's earlier choices and boxes, for a rows handler that takes
    ``values``; kept with the search, checked as the form checks them when it runs.

    Runs in order with the tab's other events, and at once: it records what was typed as the
    field's latest search and returns the event that runs it without holding the tab
    (:func:`search`). ``None`` for a field the server does not know.
    """
    if str(field) not in _SEARCHES:
        return None
    forget_offers(state)
    text = " ".join(str(text or "").split())[:200]
    held = dict(state._ui_searching)
    number = int((held.get(field) or [0])[0]) + 1
    given = {str(name): one for name, one in dict(values).items()} if isinstance(values, dict) else {}
    state._ui_searching = {**held, field: [number, text, given]}
    return type(state).ui_search_run(field, number)


def _given(state: Any, found: Search, field: str) -> dict:
    """The form's values sent with the latest search of ``field``, as its form checks them; a value that does not
    pass is left out. Call holding the tab's lock."""
    held = dict(state._ui_searching).get(field) or []
    raw = dict(held[2]) if len(held) > 2 and isinstance(held[2], dict) else {}
    receives = _RECEIVES.get(found.receives)
    if not raw or receives is None:
        return {}
    expects = tuple(one for one in receives.fields if one.key in raw and one.kind not in ("file", "repeat"))
    values, problems = check(Receives(fields=expects), raw, state)
    return {name: value for name, value in values.items() if name not in problems}


def _latest(state: Any, field: str, number: int) -> str | None:
    """What was typed for the search ``number`` of ``field``; ``None`` once a newer search was asked."""
    held = dict(state._ui_searching).get(field) or [0, ""]
    return str(held[1]) if int(held[0]) == int(number) else None


async def search(state: Any, field: str, number: int) -> None:
    """Run the newest search of the searched field ``field`` -- ``number`` or one asked since -- and offer
    its matches; one run at a time per tab and field, at most one every :data:`SEARCH_INTERVAL`.

    A search asked while one runs is not run beside it: the running one, when it ends, runs the newest
    text asked meanwhile (the texts typed in between are never searched).
    """
    import time

    key = (str(state.router.session.client_token or ""), str(field))
    if key in _SEARCHING:
        return                                      # the running search runs the newest when it ends
    _SEARCHING.add(key)
    try:
        done = 0
        while True:
            async with state:
                newest = int((dict(state._ui_searching).get(field) or [0])[0])
            if newest <= done or newest < int(number):
                return
            wait = SEARCH_INTERVAL - (time.monotonic() - _SEARCHED.get(key, 0.0))
            if wait > 0:
                await asyncio.sleep(wait)
            await _search_once(state, field, newest)
            _SEARCHED[key] = time.monotonic()
            done = newest
    finally:
        _SEARCHING.discard(key)
        now = time.monotonic()
        for old in [one for one, ended in _SEARCHED.items() if now - ended > SEARCH_INTERVAL]:
            _SEARCHED.pop(old, None)


async def _search_once(state: Any, field: str, number: int) -> None:
    """Run the search ``number`` of the searched field ``field`` and offer its matches.

    ``state`` is the tab's ``ui.State`` behind a background proxy: the rows handler runs as the user,
    as a table's does, on a copy taken under the user's lock, while the tab's other events go on.
    Its matches are offered only if no newer search of the same field was asked meanwhile; each
    field has its own, so two searched fields never cancel each other. A failure is shown at the
    field, never the exception's text.
    """
    from lex.lex_app.reflex.ui import rows

    found = _SEARCHES.get(str(field))
    if found is None:
        return
    source = found.source
    key = source.fn.__ui_key__
    async with state:
        text = _latest(state, field, number)
        if text is None:
            return
        given = _given(state, found, field)
        owner = await state.get_state(source.state)
        try:
            draft = rows.copy_of(owner)
        except Exception as exc:  # noqa: BLE001 - reported at the field, below
            draft, failure = None, exc
        else:
            failure = None
    offered: dict = {}
    if failure is None:
        try:
            raw = await rows.read(source, owner, search=text, draft=draft, values=given, said=True)
            offered = _offer(key, raw.rows, "" if rows.takes_search(source) else text)
        except Exception as exc:  # noqa: BLE001 - as a table: logged with a reference, never the exception's text
            failure = exc
    async with state:
        if _latest(state, field, number) is None:
            return                                  # a newer search of this field was asked: its matches count
        if failure is not None:
            state.ui_invalid = {**dict(state.ui_invalid), found.invalid: rows.describe(failure, key, "")}
            state.ui_matches = {**dict(state.ui_matches), field: []}
            state.ui_matches_said = {name: one for name, one in dict(state.ui_matches_said).items() if name != field}
            return
        shown, group = [], None
        for value, (_, label, how) in offered.items():
            heading = how["group"] if how["group"] and how["group"] != group else ""
            group = how["group"]                    # a heading over the rows that follow with the same group (G72)
            extra = {"description": how["description"], "disabled": how["disabled"], "heading": heading,
                     "group": how["group"]}         # only what the row gives: nothing else of it reaches the browser
            shown.append({"value": value, "label": label, **{name: one for name, one in extra.items() if one}})
        state.ui_matches = {**dict(state.ui_matches), field: shown}
        state.ui_matches_said = {**{name: one for name, one in dict(state.ui_matches_said).items() if name != field},
                                 **({field: raw.note} if raw.note else {})}
        # A disabled option is never accepted: not offered, an earlier offer of it withdrawn, and its value and label
        # noted as digests (stored: no row data), its reason beside them (never stored: O-4).
        refused = {value for value, (_, _, how) in offered.items() if how["disabled"]}
        kept = {**dict(dict(state._ui_offered).get(field) or {}),
                **{value: one for value, (one, _, how) in offered.items() if not how["disabled"]}}
        if len(kept) > OFFERED:
            kept = {value: one for value, (one, _, how) in offered.items() if not how["disabled"]}
        kept = {value: one for value, one in kept.items() if value not in refused}
        state._ui_offered = {**dict(state._ui_offered), field: kept}
        now = {}
        for value, (_, label, how) in offered.items():
            for text in (value, label):
                digest = _unpickable_digest(field, text)
                if now.get(digest) is None:     # a disabled option's text wins whatever the rows' order (O-r1-2)
                    now[digest] = how["description"] if how["disabled"] else None
        reasons = {**dict(dict(state._ui_unpickable_why).get(field) or {})}
        digests = [one for one in list(dict(state._ui_unpickable).get(field) or []) if now.get(one, "") is not None]
        for digest, why in now.items():
            if why is not None:
                digests = [one for one in digests if one != digest] + [digest]
                reasons[digest] = why
        digests = digests[-2 * OFFERED:]
        state._ui_unpickable = {**dict(state._ui_unpickable), field: digests}
        state._ui_unpickable_why = {**dict(state._ui_unpickable_why),
                                    field: {one: reasons[one] for one in digests if one in reasons}}


#: Handler key -> its state class, for the forms declared ``keep=True``: their result stays across visits.
_KEPT: dict[str, Any] = {}
#: The full names of the states a kept form's result lives in: the submit handler's, and those of the
#: ``@ui.rows`` handlers its result's tables read. Their private values stay across visits and a load
#: does not reset them.
_KEPT_STATES: set[str] = set()


def keep(handler: Any, states: Any = ()) -> None:
    """Record that the form of ``handler`` keeps its result when the user leaves the page and comes back.

    ``states``: the other states its result lives in (the states of the rows handlers it reads).
    """
    _KEPT[runs.key_of(handler)] = handler.state
    _KEPT_STATES.update(one.get_full_name() for one in (handler.state, *states))


def kept() -> dict[str, Any]:
    """Handler key -> state class, for every form declared ``keep=True``."""
    return dict(_KEPT)


def keeps(state_cls: Any) -> bool:
    """Whether a kept form's result lives in ``state_cls`` (a state class, or its full name): its values stay
    across visits, a load keeps it."""
    return (state_cls if isinstance(state_cls, str) else state_cls.get_full_name()) in _KEPT_STATES


def gone_message() -> str:
    """What a kept form says when the result it kept is no longer there."""
    return results.message("lex.ui.form.gone", "The last result is no longer available: results are kept only "
                                               "for a while. Send the form again.")


def of(fn: Any) -> Receives | None:
    """What the handler whose body is ``fn`` receives; ``None`` when it is no form's or dialog's handler."""
    return _RECEIVES.get(f"{fn.__module__}.{fn.__qualname__}")


#: The ids (:func:`ident`) of the handlers a guarded form (``ui.form(guard=True)``) sends to, as its page was built.
GUARDED: set[str] = set()


def guarded(fn: Any) -> bool:
    """Whether the handler whose body is ``fn`` is the submit of a guarded form: its navigation waits for the page to
    re-take the form's snapshot (``State.ui_go``)."""
    return f"{fn.__module__}.{fn.__qualname__}" in GUARDED


def _say(key: str, default: str, **params: Any) -> str:
    return results.message(f"lex.ui.field.{key}", default, **params)


#: The most digits a number, an amount or a percent takes before its point, and after it. A value past them is refused
#: at the field, so no value a browser sends makes the server work for long (lex.ui review B4).
INTEGER_DIGITS = 30
DECIMAL_DIGITS = 12
#: The one grammar of a number a browser sends as text: an optional sign, ASCII digits, an optional point -- no
#: exponent, no ``_``, no space inside, no other script's digits. RFDS's inputs send their canonical decimal text.
_NUMBER = re.compile(rf"[+-]?(?:[0-9]{{1,{INTEGER_DIGITS}}}(?:\.[0-9]{{0,{DECIMAL_DIGITS}}})?"
                     rf"|\.[0-9]{{1,{DECIMAL_DIGITS}}})")
_LONGEST = 2 + INTEGER_DIGITS + DECIMAL_DIGITS
#: A day, and a day with a time (seconds, their fraction and an offset optional), as the browser's inputs send them.
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_MOMENT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?"
                     r"(?:Z|[+-][0-9]{2}:[0-9]{2})?")
_YEAR = re.compile(r"[0-9]{4}")
#: An e-mail address's shape: a local part, "@", a domain of two labels or more; no spaces, one "@" (RFC 5321's lengths).
#: Neither part takes control or invisible format characters (a NUL, a zero-width space, a direction mark).
_UNSEEN = r"\x00-\x1f\x7f\u200b-\u200f\u2028-\u202e\u2060\ufeff"
_EMAIL = re.compile(rf"[^\s@{_UNSEEN}]{{1,64}}@(?=.{{1,253}}$)[^\s@.{_UNSEEN}]+(?:\.[^\s@.{_UNSEEN}]+)+")
#: A ``ui.repeat`` row's number in a field's name (``holders.3.name``): rows are numbered below 1000.
_ROW = re.compile(r"[0-9]{1,3}")
#: The highest place a row handler's ``row`` is read as: anything else is no row (a repeat draws at most 500).
REPEAT_PLACES = 1000


def _text(raw: Any, most: int) -> str:
    """``raw`` (text or a whole number) trimmed, or ``""`` when it is far longer than ``most`` characters: no rule
    here reads more, so nothing longer is even looked at."""
    if not isinstance(raw, (str, int)) or isinstance(raw, bool):
        return ""
    text = str(raw) if isinstance(raw, str) or abs(raw) < 10 ** most else ""
    return text.strip() if len(text) <= 4 * most else ""


def _number(raw: Any) -> Decimal | None:
    """``raw`` as a number within :data:`INTEGER_DIGITS` and :data:`DECIMAL_DIGITS`, else ``None``.

    Text must match the one grammar (:data:`_NUMBER`); a value already a number (a JSON number, a test's ``Decimal``)
    must fit the same bounds. Each check takes a few steps whatever was sent, so a refusal is at once.
    """
    if isinstance(raw, bool):
        return None
    if isinstance(raw, Decimal):
        number: Decimal | None = raw
    elif isinstance(raw, int):
        number = Decimal(raw) if abs(raw) < 10 ** INTEGER_DIGITS else None
    elif isinstance(raw, float):
        number = Decimal(repr(raw)) if math.isfinite(raw) else None
    elif isinstance(raw, str):
        text = _text(raw, _LONGEST)
        number = Decimal(text) if len(text) <= _LONGEST and _NUMBER.fullmatch(text) else None
    else:
        number = None
    if number is None or not number.is_finite():
        return None
    if (number and number.adjusted() >= INTEGER_DIGITS) or int(number.as_tuple().exponent) < -DECIMAL_DIGITS:
        return None
    return number


def whole(raw: Any, most: int = 10 ** 9) -> int | None:
    """A whole number a browser sent as an event's argument (a visit, a step, a leave's or a search's number): an
    ``int`` from 0 to ``most``, or ASCII digits. Anything else is ``None``, so a made-up value is ignored, never a
    failure."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if 0 <= raw <= most else None
    if isinstance(raw, str) and len(raw) <= len(str(most)) and re.fullmatch(r"[0-9]+", raw):
        return int(raw) if int(raw) <= most else None
    return None


def _zone() -> datetime.tzinfo:
    """The app's time zone: a date and time typed without one is meant in it."""
    try:
        from zoneinfo import ZoneInfo

        from lex.lex_app.reflex.design import format_settings

        return ZoneInfo(format_settings()["timezone"])
    except Exception:  # noqa: BLE001 - no setting, or an unknown zone
        return datetime.timezone.utc


def zone_name() -> str:
    """The app's time zone by its IANA name, ``"UTC"`` when none is set or it is unknown: the zone a date and time is
    shown in (``ui.field(kind="datetime")``'s start) and read back in."""
    return str(getattr(_zone(), "key", "") or "UTC")


def _several(expect: Expect, raw: Any, options: Any) -> tuple[list, str]:
    """Several of the options: a list of their own values in the order of the options, each once; ``[]`` for none.

    A form sends one chosen value alone as a text, and an unticked box group as ``False``.
    """
    if raw is None or raw is False or (isinstance(raw, str) and not raw.strip()):
        chosen: list = []
    elif isinstance(raw, str):
        chosen = [raw]
    elif isinstance(raw, (list, tuple)) and all(isinstance(one, str) for one in raw):
        chosen = list(raw)
    else:
        return [], _say("options", "Choose from the options.")
    allowed = expect.options if expect.options is not None else options
    own = {str(one): one for one in allowed or ()}          # each option's own value, by the text the browser sent
    if any(one not in own for one in chosen):               # no options (a state field not filled yet): none is one
        return [], _say("options", "Choose from the options.")
    chosen = [one for text, one in own.items() if text in chosen]
    chosen = list(dict.fromkeys(chosen))
    if expect.required and not chosen:
        return [], _say("several", "Choose at least one.")
    return chosen, ""


def clean(expect: Expect, raw: Any, options: Any = None) -> tuple[Any, str]:
    """``raw`` (what the browser sent for one field) as (the Python value, the problem or '').

    Nothing entered is ``""`` for text, ``False`` for a yes/no, ``[]`` for several choices and
    ``None`` for every other kind. A value that is already of its kind (a test passing a
    ``Decimal``) is kept, within the same bounds. Each kind has one strict form, read in a few steps
    whatever was sent: a number by :data:`_NUMBER`, a year by four ASCII digits from 0001, a day as
    ``YYYY-MM-DD``, a date and time as ``YYYY-MM-DDTHH:MM[:SS[.ffffff]][offset]`` in the app's zone.
    ``options`` ``None`` (a state field not filled yet) is no option at all.
    """
    kind = expect.kind
    if kind == "choices":
        return _several(expect, raw, options)
    if kind == "bool":
        value = raw in _YES
        return value, (_say("tick", "Tick this box to continue.") if expect.required and not value else "")
    if isinstance(raw, (list, tuple)):          # a name sent twice: the last one counts
        raw = raw[-1] if raw else ""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        empty = "" if kind in ("text", "email") else None
        if not expect.required:
            return empty, ""
        return empty, (_say("choose", "Choose one.") if kind == "choice" else _say("required", "Enter a value."))
    if kind == "email":                         # its shape only: whether it reaches anyone is not known here
        text = _text(raw, 320)
        if not _EMAIL.fullmatch(text) or ".." in text:
            return "", _say("email", "Enter an e-mail address, such as name@example.com.")
        return text, ""
    if kind == "text":
        text = str(raw).strip()
        # Counted as the browser counts: a line break is one character there, and a form's payload sends it as CRLF
        # (FormData). Code points: never more than the browser counted. The text itself is kept as it was sent.
        if expect.most and len(text.replace("\r\n", "\n")) > expect.most:
            return "", _say("too_long", "At most {count} characters.", count=expect.most)
        return text, ""
    if kind == "choice":
        value = str(raw)
        allowed = expect.options if expect.options is not None else options
        if expect.search:                       # only what the server offered to this tab
            allowed = options or {}
        if allowed is None:                     # no options (a state field not filled yet): none is valid,
            if expect.new:                      # and with allow_new=True what was typed is the user's own
                return {"value": " ".join(value.split()), "new": True}, ""
            allowed = ()
        own = dict(allowed) if expect.search else {str(one): one for one in allowed}
        if value not in own:
            if expect.new:                      # allow_new=True: what the user typed, as typed
                return {"value": " ".join(value.split()), "new": True}, ""
            return None, _say("option", "Choose one of the options.")
        if expect.new:
            return {"value": own[value], "new": False}, ""
        return own[value], ""                   # the option's own value: an int stays an int
    if kind in ("number", "money", "percent"):
        number = _number(raw)
        if number is None:
            return None, _say("number", "Enter a number, such as 1250.50.")
        if kind == "number" and number == number.to_integral_value():
            return int(number), ""
        return number, ""
    if kind == "year":
        text = _text(raw, 4)
        if not _YEAR.fullmatch(text) or text == "0000":
            return None, _say("year", "Enter a year with four digits, such as 2026.")
        return int(text), ""
    if kind == "date":
        if isinstance(raw, datetime.date) and not isinstance(raw, datetime.datetime):
            return raw, ""
        text = _text(raw, 10)
        try:
            if _DAY.fullmatch(text):
                return datetime.date.fromisoformat(text), ""
        except ValueError:                      # a day that does not exist, such as 2026-02-30
            pass
        return None, _say("date", "Enter a date.")
    if kind == "datetime":
        moment = raw if isinstance(raw, datetime.datetime) else None
        if moment is None:
            text = _text(raw, 32)
            try:
                moment = datetime.datetime.fromisoformat(text) if _MOMENT.fullmatch(text) else None
            except ValueError:
                moment = None
        moment = _in_zone(moment) if moment is not None else None
        if moment is None:
            return None, _say("datetime", "Enter a date and a time.")
        return moment, ""
    raise ValueError(f"unknown field kind {kind!r}")


def _in_zone(moment: datetime.datetime) -> datetime.datetime | None:
    """``moment`` in the app's time zone: without an offset it is meant there; with one, it is the same instant
    there. ``None`` when that instant has no wall time there (an offset at the edge of year 1 or 9999)."""
    zone = _zone()
    try:
        return moment.astimezone(zone) if moment.tzinfo is not None else moment.replace(tzinfo=zone)
    except (OverflowError, ValueError):
        return None


#: A datetime field's start value, carried beside what the field shows: sent as ``<key>__was``.
CARRIED = "__was"


def _unchanged(moment: Any, carried: Any) -> Any:
    """The start value a datetime field carried, when what was sent is the wall time the field showed for it.

    The field shows its start to the minute; the start itself may hold seconds, a fraction, or fall in the hour a
    clock change repeats, which a wall time cannot tell apart. Sent back unchanged, the value is the start as it
    was. The carried text is the browser's, so it is taken only when its own wall time in the app's zone, to the
    minute, is exactly what was sent: it can make the value more precise, never another one.
    """
    if not isinstance(moment, datetime.datetime) or moment.second or moment.microsecond:
        return moment
    text = _text(carried, 32)
    try:
        was = _in_zone(datetime.datetime.fromisoformat(text)) if _MOMENT.fullmatch(text) else None
    except ValueError:
        was = None
    if was is None or was.replace(tzinfo=None, second=0, microsecond=0, fold=0) != moment.replace(tzinfo=None,
                                                                                                    fold=0):
        return moment
    return was


def _empty(expect: Expect) -> Any:
    """What a field arrives as when nothing was entered (or it was hidden)."""
    if expect.kind in ("text", "email"):
        return ""
    if expect.kind == "bool":
        return False
    if expect.kind in ("choices", "repeat") or (expect.kind == "file" and expect.many):
        return []
    if expect.kind == "rows":
        return {}
    return None


def _shows(expect: Expect, values: dict, hidden: set) -> bool:
    """Whether ``expect`` is shown, given the values of the fields before it (``visible_when=``)."""
    if not expect.when:
        return True
    other, allowed = expect.when
    if other in hidden:
        return False
    value = values.get(other)
    if isinstance(value, dict) and "new" in value:          # allow_new: what was chosen or typed
        value = value.get("value")
    if isinstance(value, bool):
        return ("true" if value else "false") in allowed
    if isinstance(value, (list, tuple)):
        return any(str(one) in allowed for one in value)
    return value is not None and str(value) in allowed


def _blank(value: Any) -> bool:
    return value is None or value is False or value == [] or (isinstance(value, str) and not value.strip())


def _rows(expect: Expect, given: dict, state: Any) -> tuple[list, dict]:
    """A ``ui.repeat``'s rows read from ``given`` (``key.<row>.<field>``): (the rows' values, the problems by name).

    A row whose fields are all left empty is skipped (the empty row ``grow=True`` adds); every other row's fields
    are checked like any field, the problem kept under ``key.<row>.<field>``.
    """
    prefix = f"{expect.key}."
    named = (str(name)[len(prefix):].split(".", 1)[0] for name in given if str(name).startswith(prefix))
    numbers = sorted({int(row) for row in named if _ROW.fullmatch(row)})     # any other row name is ignored
    most = max(expect.high, 1)
    rows: list = []
    problems: dict[str, str] = {}
    for number in numbers:
        part = {one.key: given.get(f"{prefix}{number}.{one.key}") for one in expect.rows}
        if all(_blank(value) for value in part.values()):
            continue
        if len(rows) > most:                    # past max= + 1: refused below, the rest is not read
            break
        part.update({f"{one.key}{CARRIED}": given.get(f"{prefix}{number}.{one.key}{CARRIED}")
                     for one in expect.rows if one.kind == "datetime"})
        values, wrong = check(Receives(fields=expect.rows), part, state)
        rows.append(values)
        problems.update({f"{prefix}{number}.{name}": text for name, text in wrong.items()})
    if len(rows) > most:
        problems = {expect.key: _say("rows_most", "At most {count} rows.", count=most)}
    elif len(rows) < expect.low:
        problems[expect.key] = (_say("rows_fewest", "Fill in at least {count} rows.", count=expect.low)
                                if expect.low > 1 else _say("rows_one", "Fill in at least one row."))
    return rows, problems


#: The kinds a row of ``ui.field_rows`` may be: each is drawn by the browser in every slot.
ROW_KINDS = ("text", "number", "date", "year", "bool", "choice", "dialog")
#: A server row's key: what its value is filed under, and part of the name its input is sent by.
_ROW_KEY = re.compile(r"[A-Za-z0-9_-]{1,64}")
#: The most characters of a row's ``"finding"`` (G93): a sentence the server worked out, drawn at the row.
ROW_FINDING_MOST = 300
#: A row's key sent beside its value: ``<field>.<slot>`` + this.
ROW_KEY = ".__key"


def rows_changed() -> str:
    return _say("rows_changed", "These rows changed while you edited them. Check them and send again.")


def server_rows(expect: Expect, state: Any) -> list[dict]:
    """The rows of a ``ui.field_rows`` as the state holds them now, checked: a list of at most ``expect.high`` dicts,
    each with a key of its own (1-64 letters, digits, ``_``, ``-``), a kind of :data:`ROW_KINDS` and, for a choice,
    its options. Anything else is the project's mistake: ``ValueError`` (the handler does not run, the log says
    why)."""
    rows = getattr(state, expect.options_field, None) if state is not None else None
    where = f"ui.field_rows({expect.key!r}) over `{expect.options_field}`"
    if rows is None:
        return []
    if not isinstance(rows, (list, tuple)) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"{where}: the rows are a list of dicts")
    if len(rows) > expect.high:
        raise ValueError(f"{where}: {len(rows)} rows, and the form draws {expect.high} (max=)")
    seen: set = set()
    for index, row in enumerate(rows):
        key, kind = row.get("key"), row.get("kind", "text")
        if not isinstance(key, str) or not _ROW_KEY.fullmatch(key) or key in seen:
            raise ValueError(f"{where}: row {index}'s key is not 1-64 letters, digits, _ or -, once")
        if kind not in ROW_KINDS:
            raise ValueError(f"{where}: row {index} has the kind {kind!r}; a row is one of {', '.join(ROW_KINDS)}")
        if kind == "choice" and not isinstance(row.get("options"), (list, tuple, dict)):
            raise ValueError(f"{where}: row {index} is a choice without options")
        if not isinstance(row.get("hidden", False), bool):
            raise ValueError(f"{where}: row {index}'s hidden is {row.get('hidden')!r}; it is True or False")
        seen.add(key)
    return [_finding_checked(where, index, row) for index, row in enumerate(rows)]


def _finding_checked(where: str, index: int, row: dict) -> dict:
    """A copy of ``row``; a ``"finding"`` that is not text of at most :data:`ROW_FINDING_MOST` characters is dropped
    and logged -- a finding never stops a send (R2-3)."""
    import logging

    row = dict(row)
    finding = row.get("finding")
    if finding is not None and not (isinstance(finding, str) and len(finding) <= ROW_FINDING_MOST):
        logging.getLogger("lex.ui.forms").error("lex.ui: %s: row %d's finding is not a sentence of at most %d "
                                                "characters; dropped", where, index, ROW_FINDING_MOST)
        row.pop("finding")
    return row


#: The most characters of a choice row's own text (``"allow_new": True``).
ROW_NEW_MOST = 200


def row_expect(row: dict, *, relaxed: bool = False) -> Expect:
    """One server row as the server checks its value: its kind, ``required`` (not for a side button that does not
    need the rows: ``relaxed``), options, and for a choice with ``"allow_new": True`` the person's own text."""
    kind = str(row.get("kind", "text"))
    options = row.get("options") if kind == "choice" else None
    if isinstance(options, dict):
        options = tuple(options)
    new = kind == "choice" and row.get("allow_new") is True
    return Expect(str(row["key"]), kind, bool(row.get("required")) and not relaxed,
                  tuple(options) if options is not None else None, new=new, most=ROW_NEW_MOST if new else 0)


def _row_value(one: Expect, row: dict, raw: Any) -> tuple[Any, str]:
    """One server row's value: a dialog row's is the state's own (the form never sends it), checked only for being
    filled when the row is required; a choice row that keeps the person's own text gives the option or that text (at
    most :data:`ROW_NEW_MOST` characters); every other row is read by its kind."""
    if one.kind == "dialog":
        value = row.get("value")
        return value, (_say("dialog_row", "Fill this in.") if one.required and _blank(value) else "")
    value, problem = clean(one, raw)
    if one.new and isinstance(value, dict):
        value = value["value"]
        if len(str(value)) > ROW_NEW_MOST:
            return None, _say("too_long", "At most {count} characters.", count=ROW_NEW_MOST)
    return value, problem


def _field_rows(expect: Expect, given: dict, state: Any) -> tuple[dict, dict]:
    """A ``ui.field_rows``'s values: (row key -> the value read by that row's own kind, the problems by name).

    The rows are the state's now; the browser's slot ``<key>.<n>`` is the server's row ``n`` only when the key sent
    beside it is that row's key -- else the rows moved after the page drew them and the whole field is refused, so no
    value is ever filed under another row. A key sent for a slot past the state's rows (the server dropped a row the
    page drew) refuses the field too: the person's value for it is never dropped unsaid. A bad value is marked at its
    slot and arrives empty."""
    rows = server_rows(expect, state)
    if any(str(given.get(f"{expect.key}.{index}{ROW_KEY}") or "") != row["key"] for index, row in enumerate(rows)):
        return {}, {expect.key: rows_changed()}
    prefix = f"{expect.key}."
    beyond = [str(name)[len(prefix):-len(ROW_KEY)] for name, value in given.items()
              if str(name).startswith(prefix) and str(name).endswith(ROW_KEY) and str(value or "").strip()]
    if any(not _ROW.fullmatch(slot) or int(slot) >= len(rows) for slot in beyond):
        return {}, {expect.key: rows_changed()}     # a row the page drew is gone: its value would vanish unsaid
    values: dict = {}
    problems: dict[str, str] = {}
    unseen: list[str] = []
    for index, row in enumerate(rows):
        one = row_expect(row, relaxed=expect.relaxed)
        values[one.key], problem = _row_value(one, row, given.get(f"{expect.key}.{index}"))
        if problem:
            problems[f"{expect.key}.{index}"] = problem
            if row.get("hidden"):               # the server hides the row: its problem is named where it shows
                unseen.append(str(row.get("label") or row["key"]))
    if unseen:
        problems[expect.key] = _say("rows_hidden", "Rows the filter hides need attention: {rows}.",
                                    rows=", ".join(unseen))
    return values, problems


def check(receives: Receives, raw: Any, state: Any = None) -> tuple[dict, dict]:
    """Every field of ``receives`` read from ``raw``: (the values by key, the problems by key).

    A field hidden by ``visible_when=`` arrives empty, whatever was sent, and has no problem. A file field's files
    are the ones the server holds for it, never what the browser sent.
    """
    given = raw if isinstance(raw, dict) else {}
    values: dict[str, Any] = {}
    problems: dict[str, str] = {}
    hidden: set = set()
    for expect in receives.fields:
        if not _shows(expect, values, hidden):
            hidden.add(expect.key)
            values[expect.key] = _empty(expect)
            continue
        if expect.kind == "repeat":
            values[expect.key], wrong = _rows(expect, given, state)
            problems.update(wrong)
            continue
        if expect.kind == "rows":                   # ui.field_rows: the server's rows, each by its own kind
            if expect.shown_field and state is not None and not getattr(state, expect.shown_field, False):
                values[expect.key] = {}             # a list the state hides (G95): not drawn, not read
                continue
            values[expect.key], wrong = _field_rows(expect, given, state)
            problems.update(wrong)
            continue
        if expect.kind == "file":
            from lex.lex_app.reflex.ui import uploads

            files = uploads.taken(state, expect.files)
            values[expect.key] = list(files) if expect.many else (files[0] if files else None)
            if expect.required and not files:
                problems[expect.key] = _say("file", "Choose a file.")
            if expect.options_field and state is not None:  # a limit that follows a state value: as it is now
                field = uploads._FIELDS.get(expect.files)
                ceiling = field.max_bytes if field is not None else uploads.FOLLOWING_MB * 1_000_000
                most = uploads.bytes_within(getattr(state, expect.options_field, None), ceiling)
                over = [one for one in files if one.size > most]
                if over:
                    problems[expect.key] = uploads.too_large(over[0].name, most)
            continue
        options = getattr(state, expect.options_field, None) if expect.options_field and state is not None else None
        if expect.search:
            if state is not None:
                forget_offers(state)                # offered to another user of the tab: not this one's
            held = getattr(state, "_ui_offered", None) if state is not None else None
            options = dict(dict(held or {}).get(expect.search) or {})
            typed = expect.new and str(given.get(f"{expect.key}__new") or "") in ("true", "1")
            if typed:
                options = {}                        # the user's own text, though it reads like an offered id
            # An option offered disabled -- its value, or its label typed as the person's own text -- is refused in its
            # reason's words (G72, O-3).
            reason = unpickable(state, expect.search, given.get(expect.key))
            if reason is not None and (typed or str(given.get(expect.key) or "") not in options):
                values[expect.key], problems[expect.key] = None, reason
                continue
        values[expect.key], problem = clean(expect, given.get(expect.key), options)
        if problem:
            problems[expect.key] = problem
        elif expect.kind == "datetime":             # sent back as it was shown: the start value itself
            values[expect.key] = _unchanged(values[expect.key], given.get(f"{expect.key}{CARRIED}"))
    return values, problems


def _emptied(receives: Receives, values: dict, problems: dict) -> dict:
    """``values`` as a live handler receives them: a field with a problem arrives empty, so whatever it gets was read
    by the field's own rules, or is nothing. A row of ``ui.repeat`` already holds ``None`` for a value that did not
    pass; rows past ``max=`` (which no browser sends) make the rows arrive empty."""
    wrong = {name.split(".", 1)[0] for name in problems}
    out = dict(values)
    for expect in receives.fields:
        if expect.kind == "repeat":
            if len(out.get(expect.key) or ()) > max(expect.high, 1):
                out[expect.key] = []
        elif expect.kind == "rows":             # a bad row already arrives empty; rows that moved arrive as none
            continue
        elif expect.key in wrong:
            out[expect.key] = _empty(expect)
    return out


# -- live forms: a field's ``on_change=``, a form's ``missing=True`` ----------------------------------------------

@dataclasses.dataclass(frozen=True)
class LiveForm:
    """A live form as its page was built: the handler that receives it, the ``on_change=`` handler of each field that
    has one (in the order of the fields), whether it says what is still missing, and whether it is a ``ui.dialog``'s
    (its handlers then receive the values held for the open dialog first, as its submit does)."""

    receiver: Any
    on_change: tuple = ()               # ((the field's key, its handler), ...)
    missing: bool = False
    dialog: bool = False
    #: The ``on_change=`` handlers of ``ui.repeat`` rows' fields: ((the repeat's key, the field's key, its handler),
    #: ...).
    rows: tuple = ()


#: Receiving handler id (:func:`ident`) -> its live form. Filled when a page is built, in every process; the browser
#: names only the id, and an id that is not here is ignored.
_LIVE: dict[str, LiveForm] = {}
#: Where a live form was built (a route, or ``part:<name>``) -> the ids of its live forms: a page built again forgets
#: what its last build held, and a page's opening keeps the baselines of its own forms (:func:`live_on`).
_LIVE_ON: dict[str, set[str]] = {}
#: The most live forms a tab keeps a baseline for (``_ui_live_seen``): far more than one page shows.
LIVE_FORMS_KEPT = 20


def live(handler: Any, *, on_change: Any = (), missing: bool = False, where: str = "", dialog: bool = False,
         rows: Any = ()) -> None:
    """Record that the form ``handler`` receives is live: ``on_change`` its fields' handlers, ``missing`` its line,
    ``where`` the page (or ``part:<name>``) that built it, ``dialog`` whether it is a ``ui.dialog``'s, ``rows`` the
    handlers of its ``ui.repeat`` rows' fields ((repeat, field, handler), ...)."""
    from lex.lex_app.reflex.ui import leave

    pairs, row_handlers = tuple(on_change), tuple(rows)
    leave.seen(*(one for _, one in pairs), *(one for _, _, one in row_handlers))   # shown by the page declaring them
    name = ident(handler)
    _LIVE[name] = LiveForm(handler, pairs, bool(missing), bool(dialog), row_handlers)
    _LIVE_ON.setdefault(str(where or ""), set()).add(name)


def forget_built(where: str) -> None:
    """The page or part ``where`` is about to be built again: the live forms only its last build held go."""
    for name in _LIVE_ON.pop(str(where or ""), ()):
        if not any(name in held for held in _LIVE_ON.values()):
            _LIVE.pop(name, None)


def live_on(page: str) -> set[str]:
    """The ids of the live forms the page at the route ``page`` holds; on a page lex.ui did not build (a raw page),
    those of the parts built without a route (``ui.embed``), as a dialog's or a file field's are found."""
    from lex.lex_app.reflex.ui.pages import vocab

    found = set(_LIVE_ON.get(str(page or ""), ()))
    if page not in vocab._SLOTS:
        for where, held in _LIVE_ON.items():
            if where.startswith("part:") or where == "":
                found |= held
    return found


def _plain(value: Any) -> Any:
    """What a browser sent for one field, reduced to what can tell a change: text, numbers, booleans and flat lists of
    them; anything else (nested, unexpected) is one marker. Never recursive, whatever was sent."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [one if one is None or isinstance(one, (str, int, float, bool)) else "?" for one in value]
    return "?"


def _seen(receives: Receives, given: dict, state: Any) -> dict[str, str]:
    """A digest of each field's value as the browser holds it now, by key: a file field's is the files the server
    holds for it (never what the browser names), a ``ui.repeat``'s its rows. ``state`` ``None``: the empty form's
    (no file held)."""
    import hashlib
    import json

    out: dict[str, str] = {}
    for expect in receives.fields:
        if expect.kind == "file":
            from lex.lex_app.reflex.ui import uploads

            part: Any = [one.key for one in uploads.taken(state, expect.files)] if state is not None else []
        elif expect.kind in ("repeat", "rows"):
            prefix = f"{expect.key}."
            part = sorted([str(name), _plain(value)] for name, value in given.items() if str(name).startswith(prefix))
        else:
            part = [_plain(given.get(expect.key)), _plain(given.get(f"{expect.key}__new"))]
        text = json.dumps(part, sort_keys=True, default=str)
        out[expect.key] = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:24]
    return out


def _missing(receives: Receives, given: dict, state: Any, key: str, owner: Any = None) -> list[str]:
    """The keys of the required fields the form shows that hold nothing, in the order of the form; in a wizard only
    those of the steps up to the one open. ``owner``: the receiving handler's state, whose fields hold a choice's
    options and a ``ui.field_rows``'s rows (the tab's ``ui.State`` when not given)."""
    owner = state if owner is None else owner
    values, problems = check(receives, given, owner)
    reached: set | None = None
    if receives.steps:
        step = min(max(int(dict(state.ui_step).get(key, 0)), 0), len(receives.steps) - 1)
        reached = {name for keys in receives.steps[:step + 1] for name in keys}
    hidden: set = set()
    missing: list[str] = []
    for expect in receives.fields:
        if not _shows(expect, values, hidden):
            hidden.add(expect.key)
            continue
        if reached is not None and expect.key not in reached:
            continue
        if expect.kind == "repeat":
            if expect.key in problems:
                missing.append(expect.key)
        elif expect.kind == "rows":             # a required row of the server's that holds nothing
            rows = server_rows(expect, owner) if expect.key not in problems else []
            if any(one.get("required") and _blank(one.get("value") if one.get("kind") == "dialog"   # the state's
                                                  else _plain(given.get(f"{expect.key}.{index}")))
                   for index, one in enumerate(rows)):
                missing.append(expect.key)
        elif expect.required and _blank(values.get(expect.key)) and (
                expect.kind == "file" or _blank(_plain(given.get(expect.key)))):
            missing.append(expect.key)
    # The rules across fields that do not hold (G79): after the empty fields, each under ``check.<n>``, the line's words
    # its own; in a wizard only a rule all of whose fields are in the steps reached.
    shown = {one.key for one in receives.fields} - hidden
    for index in failing(receives, values, problems, opening_of(state)):
        fields = receives.checks[index].fields
        if all(key in shown and (reached is None or key in reached) for key in fields):
            missing.append(f"check.{index}")
    return missing


def live_event(state: Any, form: Any, raw: Any, start: bool, owner: Any = None) -> list:
    """``State.ui_form_live``: the live form ``form`` (its receiving handler's id) holds ``raw`` now.

    Works out what is still missing (``missing=True``), and which fields changed since the last time this tab sent
    this form -- by the server's digests, never a name the browser gives -- and returns the ``on_change=`` handlers of
    those fields, each once, handed the values as sent (each handler reads them by its fields' rules). ``start``: the
    form has just mounted, and what it holds is the baseline. Call holding the tab's lock.
    """
    name = str(form or "")
    found, receives = _LIVE.get(name), _RECEIVES.get(name)
    if found is None or receives is None:
        return []
    given = {str(one): value for one, value in raw.items()} if isinstance(raw, dict) else {}
    key = runs.key_of(found.receiver)
    if found.missing:
        try:
            missing = _missing(receives, given, state, key, owner)
        except ValueError as wrong:             # the state's rows are malformed: the project's mistake, never a raise
            from lex.lex_app.reflex.ui import handlers

            handlers.logger.error("lex.ui: the live form `%s` cannot say what is missing: %s", key, wrong)
            missing = []                        # no line: the submit refuses with lex-app's sentence
        shown = dict(state.ui_missing)
        if shown.get(key) != missing:
            state.ui_missing = {**shown, key: missing}
    seen = _seen(receives, given, state)
    kept = dict(state._ui_live_seen)
    # No baseline (the page's opening set none, a start that never came, a form the tab forgot): what changed is told
    # against the empty form, so a change is never lost.
    before = None if start else kept.get(name) or _seen(receives, {}, None)
    rows_ran = _rows_changed(receives, found.rows, given, seen, before or {})   # the rows' digests join the baseline
    kept.pop(name, None)
    kept[name] = seen
    while len(kept) > LIVE_FORMS_KEPT:
        kept.pop(next(iter(kept)))
    state._ui_live_seen = kept
    if before is None:                          # the start: the baseline, nothing ran before it
        return []
    leading: list = []
    if found.dialog:                            # a dialog's: only while it is the open one, with the values it holds
        held = dialog_values(state, name)
        if held is None:
            return []
        leading = held
    events: list = []
    ran: set = set()
    for field, handler in found.on_change:
        if seen.get(field) != before.get(field) and ident(handler) not in ran:
            ran.add(ident(handler))
            events.append(handler(*leading, given))
    for place, handler in rows_ran:            # each handler once per row, as each field's handler runs once
        if (place, ident(handler)) not in ran:
            ran.add((place, ident(handler)))
            events.append(handler(place, given))
    return events


def _row_numbers(expect: Expect, given: dict) -> list[int]:
    """The rows of the repeat ``expect`` the browser sent that hold something, by their numbers, in order -- the rows
    its handler receives, at most ``max=`` of them (a further row is never read)."""
    prefix = f"{expect.key}."
    named = (str(name)[len(prefix):].split(".", 1)[0] for name in given if str(name).startswith(prefix))
    numbers = sorted({int(row) for row in named if _ROW.fullmatch(row)})
    held = [number for number in numbers
            if not all(_blank(given.get(f"{prefix}{number}.{one.key}")) for one in expect.rows)]
    return held[:max(expect.high, 1)]


def _rows_changed(receives: Receives, handlers: tuple, given: dict, seen: dict, before: dict) -> list:
    """The ``ui.repeat`` row handlers to run: (the row's place among the rows its handler receives, the handler), for
    each row whose field with a handler changed, in the rows' order. ``seen`` gets the digest of each such row field
    (``<repeat>.<n>.<field>``, as the form names it); a value that holds nothing digests as nothing, so a row added
    empty, or a field left empty while another is typed, is no change."""
    import hashlib
    import json

    out: list = []
    for expect in receives.fields:
        mine = [(field, handler) for repeat, field, handler in handlers if repeat == expect.key]
        if expect.kind != "repeat" or not mine:
            continue
        for place, number in enumerate(_row_numbers(expect, given)):
            for field, handler in mine:
                name = f"{expect.key}.{number}.{field}"
                value = given.get(name)
                text = json.dumps(None if _blank(value) else _plain(value), sort_keys=True, default=str)
                seen[name] = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:24]
                was = before.get(name) or hashlib.sha256(b"null").hexdigest()[:24]
                if seen[name] != was:
                    out.append((place, handler))
    return out


def dialog_values(state: Any, submit: str) -> list | None:
    """The values the server holds for the open ``ui.dialog`` whose submit is ``submit`` (its id), when that dialog is
    open in this tab for the person signed in now; ``None`` otherwise."""
    from lex.lex_app.reflex.ui import context
    from lex.lex_app.reflex.ui.pages import dialogs

    opened = dialogs.registered(str(state.ui_asking or ""))
    if opened is None or opened.submit is None or ident(opened.submit) != submit:
        return None
    if str(state._ui_dialog_for or "") != context.user_id_of(state):
        return None
    return list(state._ui_dialog_args)


def forget_live(state: Any, keep: Any = ()) -> None:
    """A new visit: the live forms' baselines and missing lines of the last one go -- except those of ``keep`` (the
    ids of the live forms the opened page holds: a form's start, sent as it mounted, may reach the server before the
    page's opener does). A form of the page without a baseline is told against the empty form. Call holding the tab's
    lock."""
    keep = set(keep or ())
    seen = {name: one for name, one in dict(state._ui_live_seen).items() if name in keep}
    if seen != dict(state._ui_live_seen):
        state._ui_live_seen = seen
    lines = {runs.key_of(_LIVE[name].receiver) for name in keep if name in _LIVE}
    missing = {key: one for key, one in dict(state.ui_missing).items() if key in lines}
    if missing != dict(state.ui_missing):
        state.ui_missing = missing


def files_in(receives: Receives, values: dict) -> list:
    """The staged files ``values`` holds for the file fields of ``receives``."""
    found: list = []
    for expect in receives.fields:
        if expect.kind == "file":
            value = values.get(expect.key)
            found.extend(value if isinstance(value, list) else [value] if value is not None else [])
    return found


def mark_fields(state: Any, key: str, receives: Receives, named: dict, owner: Any = None) -> None:
    """``ui.Refuse(fields=)``: each named field's words drawn as its own problem, under the form's ``key``. A name is
    a field's key, or ``"<rows key>.<row key>"`` for a ``ui.field_rows`` row (found among the rows ``owner``, the
    submit's state, holds now). A name the form does not hold is logged and dropped: nothing else is marked."""
    import logging

    if not isinstance(named, dict):             # only ui.Refuse(fields=) reaches here, checked when raised
        return
    known = {one.key: one for one in receives.fields}
    problems: dict[str, str] = {}
    for name, text in named.items():
        if not isinstance(name, str) or not isinstance(text, str):
            continue
        head, _, rest = str(name).partition(".")
        one = known.get(head)
        if one is not None and not rest:
            problems[head] = str(text)
            continue
        if one is not None and one.kind == "rows":
            try:
                rows = server_rows(one, owner if owner is not None else state)
            except ValueError:
                rows = []
            index = next((at for at, row in enumerate(rows) if row["key"] == rest), None)
            if index is not None:
                problems[f"{head}.{index}"] = str(text)
                continue
        logging.getLogger(__name__).warning("lex.ui: ui.Refuse(fields=) names %r, which %s does not hold; dropped",
                                            name, receives.where or "the form")
    if problems:
        _set_invalid(state, key, {**{name.split("|", 1)[1]: text for name, text in dict(state.ui_invalid).items()
                                     if name.startswith(f"{key}|")}, **problems})


def _set_invalid(state: Any, key: str, problems: dict) -> None:
    kept = {name: text for name, text in dict(state.ui_invalid).items() if not name.startswith(f"{key}|")}
    state.ui_invalid = {**kept, **{f"{key}|{field}": text for field, text in problems.items()}}


async def owner_of(state: Any, receives: Receives | None) -> Any:
    """The state whose fields ``receives``'s checks read (:attr:`Receives.owner`): ``state`` itself, or the submit's
    state of the same tab. Call holding the tab's lock (in a job, inside ``async with self``)."""
    name = receives.owner if receives is not None else ""
    if not name or type(getattr(state, "__wrapped__", state)).get_full_name() == name:
        return state
    import reflex as rx

    return await state.get_state(rx.State.get_class_substate(name))


def receive(state: Any, key: str, fn: Any, receives: Receives, args: tuple, kwargs: dict,
            kind: str = "action", run: str = "", owner: Any = None) -> tuple[tuple, str, bool]:
    """Check the values a handler was sent, before its body runs. Call while holding the user's lock.

    Returns (the arguments for the body, with the values checked and typed; the run's first other
    argument as text, for the view; whether the body runs). The body does not run while a field has
    a problem -- the messages are kept for the fields -- or while a wizard has steps left: its
    Continue button sends the same form, and only the last step's reaches the body. The form's last
    refusal and result leave: they were for other input. A dialog that starts a job closes now, so
    the user keeps working -- unless it is declared ``stays_open=True`` (G89); one that runs an action stays open
    until it succeeds (:func:`done`).
    ``run`` names this start of a job: the files the form hands it are its own (``uploads.sending``), released
    when it ends however it ends, never by another run of the same handler. ``owner``: the state the checks read
    (:func:`owner_of`), ``state`` when not given.
    """
    bound = inspect.signature(fn).bind(None, *args, **kwargs)
    others = tuple(value for name, value in list(bound.arguments.items())[1:] if name != VALUES)
    if writes_once(state, fn) and str(state.ui_dialog_written or "") == str(state.ui_asking or ""):
        return others, "", False        # once=True: this opening was written; a late start writes nothing (O-1)
    from lex.lex_app.reflex.ui import review

    # The run's argument shows in the page (ui_running): a dialog's guarded submit holds values only the server has.
    arg = "" if review.guarded(fn) == "dialog" else runs.arg_key(others, {})
    if receives.live and receives.live_dialog:  # a dialog's live handler: the open dialog's own values, or nothing
        held = dialog_values(state, receives.live_dialog)
        if held is None or len(held) != len(others):
            return others, "", False
        others, arg = tuple(held), ""
    values, problems = check(receives, bound.arguments.get(VALUES), state if owner is None else owner)
    if receives.live and receives.live_row:     # a row's on_change: its place, among the rows the checked values hold
        emptied = _emptied(receives, values, problems)
        place = whole(others[0], REPEAT_PLACES) if len(others) == 1 else None
        if place is None or place >= len(emptied.get(receives.live_row) or ()):
            return others, "", False
        return (place, emptied), "", True
    if receives.live:                   # a field's on_change: the person is still filling the form in
        return (*others, _emptied(receives, values, problems)), arg, True
    problems = {**problems, **crossed(receives, values, problems, opening_of(state))}  # rules across fields (G79)
    if receives.aside:                  # a button beside the submit: checked as the submit, marks nothing else
        _set_invalid(state, receives.aside, problems)
        return (*others, values), arg, not problems
    go = not problems
    if receives.steps:
        last = len(receives.steps) - 1
        step = min(max(int(dict(state.ui_step).get(key, 0)), 0), last)
        wrong = [index for index, keys in enumerate(receives.steps)
                 if any(name.split(".", 1)[0] in keys for name in problems)]
        if wrong and wrong[0] <= step:
            reached = {name for keys in receives.steps[:step + 1] for name in keys}
            problems = {name: text for name, text in problems.items() if name.split(".", 1)[0] in reached}
            step, go = wrong[0], False
        elif step < last:                   # this step is fine: the next one, whose fields are not judged yet
            problems, step, go = {}, step + 1, False
        state.ui_step = {**dict(state.ui_step), key: step}
    _set_invalid(state, key, problems)
    state.ui_done = {**dict(state.ui_done), key: False}         # the last result leaves: it was for other input
    state.ui_refused = {name: one for name, one in dict(state.ui_refused).items() if name != key}
    written = go and writes_once(state, fn)
    if written:                     # once=True: this opening's write has started; the dialog shows what happens (G71)
        state.ui_dialog_written, state.ui_dialog_results = str(state.ui_asking), []
        _written_once(state, fn)
    if go and kind == "job" and state.ui_asking and not written and not _stays_open_for(state, fn):
        state._ui_close_asking()                    # the dialog that asked closes (not one kept open for it, G89)
    if go:
        sent = files_in(receives, values)
        if sent:                                    # a success empties their fields (``done``)
            from lex.lex_app.reflex.ui import uploads

            uploads.sending(state, key, sent, run=run)
    return (*others, values), arg, go


def _stays_open_for(state: Any, fn: Any) -> bool:
    """Whether the open dialog of ``state``'s tab is a ``ui.dialog(stays_open=True)`` whose submit is ``fn`` (G89)."""
    from lex.lex_app.reflex.ui.pages import dialogs

    return bool(dialogs.kept_open(state, fn))


def writes_once(state: Any, fn: Any) -> bool:
    """Whether ``fn`` is the submit of the open ``ui.dialog(once=True)`` of ``state``'s tab (G71)."""
    from lex.lex_app.reflex.ui.pages import dialogs

    opened = dialogs.registered(str(state.ui_asking or ""))
    return opened is not None and opened.once and opened.submit is not None and ident(opened.submit) == ident(fn)


def _written_once(state: Any, fn: Any) -> None:
    """The write of the open ``once=True`` dialog is recorded (O-1): the opening's one-time key is spent, so no later
    send arms another start, and every start of the submit already armed on this tab for this person -- a send that
    armed one while this write was starting -- is no longer current."""
    from lex.lex_app.reflex.ui import context, review

    state._ui_drop_key()
    try:
        tab = str(state.router.session.client_token or "")
    except Exception:  # noqa: BLE001 - no router: nothing armed can be found for it either
        tab = ""
    review.cancel_armed(tab=tab, owner=context.user_id_of(state), job=ident(fn))


def read_ended(state: Any, key: str) -> None:
    """A run of the handler ``key`` ended however it ended (refused before it started too): when it is the open
    dialog's ``load=``, the dialog is no longer reading (O-2). Call holding the tab's lock."""
    from lex.lex_app.reflex.ui.pages import dialogs

    reading = str(getattr(state, "ui_dialog_reading", "") or "")
    if not reading:
        return
    opened = dialogs.registered(reading)
    if opened is None or opened.load is None or runs.key_of(opened.load) == key:
        state.ui_dialog_reading = ""


def written_by(state: Any, key: str) -> bool:
    """Whether the handler ``key`` (``runs.key_of``) wrote the open, written ``once=True`` dialog: its ``ui.results``
    stay in that dialog (G71)."""
    from lex.lex_app.reflex.ui.pages import dialogs

    asking = str(state.ui_asking or "")
    opened = dialogs.registered(asking)
    return opened is not None and opened.once and opened.submit is not None and bool(asking) and \
        str(state.ui_dialog_written or "") == asking and runs.key_of(opened.submit) == key


def accepted(state: Any, key: str) -> None:
    """A job the form started that leaving does not stop: what was entered is taken, as after a success -- a guarded
    form (``ui.form(guard=True)``) is clean again (``ui_sent``), and its draft goes."""
    state.ui_sent = {**dict(state.ui_sent), key: int(dict(state.ui_sent).get(key, 0)) + 1}
    _drop_draft(state, key)


def _drop_draft(state: Any, key: str) -> None:
    """The form ``key`` was sent with success: its draft (``ui.form(draft=True)``) goes."""
    from lex.lex_app.reflex.ui import drafts

    if key in drafts._FORMS:
        drafts.drop(state, key)


def refused(state: Any, key: str, title: str, message: str) -> None:
    """The handler refused what its form sent: kept for the form, shown above its submit button."""
    state.ui_refused = {**dict(state.ui_refused), key: {"title": str(title or ""), "message": str(message)}}


def done(state: Any, key: str, *, close: bool = False, run: str | None = None) -> None:
    """The handler's body finished: what the form shows after a successful submit appears.

    ``close``: the handler is an action whose dialog asked, or a job whose ``stays_open=True`` dialog is still the
    opening that sent it (G89); it closes now that the handler succeeded. ``run``: the
    job's start that finished (:func:`receive`): only the files handed to it leave their fields.
    """
    state.ui_done = {**dict(state.ui_done), key: True}
    state.ui_sent = {**dict(state.ui_sent), key: int(dict(state.ui_sent).get(key, 0)) + 1}
    _drop_draft(state, key)
    if close and state.ui_asking and str(state.ui_dialog_written or "") != str(state.ui_asking):
        state._ui_close_asking()                    # a written once=True dialog stays, showing what happened
    from lex.lex_app.reflex.ui import uploads

    uploads.sent(state, key, run=run)               # the files the form sent leave their fields
