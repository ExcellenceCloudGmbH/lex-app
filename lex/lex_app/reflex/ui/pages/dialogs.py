"""``ui.dialog``: a dialog declared once, with its fields, its submit and its check, opened by ``ui.button(opens=)``.

lex.ui keeps which dialog is open in its own state (``ui_asking``, as a button's ``confirm=`` and ``ask=`` dialogs
do): the project writes no open flag, no open/close handlers and no setter. The browser names only the dialog's id;
the check and the submit it runs are the server's (:func:`registered`).
"""

from __future__ import annotations

import dataclasses
from typing import Any

import reflex as rx

from lex.lex_app.reflex.ui import forms as rules
from lex.lex_app.reflex.ui import runs
from lex.lex_app.reflex.ui.review import BOX_CHARS, BOXES_MOST
from lex.lex_app.reflex.ui.pages.parts import Build, Part, called, dialog_id, say, take


@dataclasses.dataclass(eq=False)
class Dialog:
    """A declared dialog: what ``ui.dialog(...)`` returns and ``ui.button(opens=)`` takes. It is no slot's part."""

    title: Any                  # a sentence, or a state value (the record it edits)
    body: tuple = ()
    fields: tuple = ()
    submit: Any = None
    submit_label: Any = None
    check: Any = None
    acknowledge: Any = None     # a state value holding the sentences to tick, worked out by the check as it opens
    ack_field: tuple | None = None      # (the state class, the field's name) the boxes are read from on the server
    load: Any = None            # read after it opened, with its values: an action, or a job off the tab's lock (G71)
    once: bool = False          # its submit runs once per opening; what happened stays in the dialog (G71)
    buttons: tuple = ()         # the buttons of its body and fields, in order: each runs with its values (G73)
    disabled: tuple | None = None   # (a state value, the reason): the submit waits while it holds (G84)
    cancel_label: Any = None    # Cancel's words (G85)
    on_dismiss: Any = None      # an @ui.action run when the dialog is dismissed unsent (G86)
    enter_submits: bool = True  # False: Enter in a one-line input does not send it (G87)
    name: str = ""              # what its handlers read as ``self.dialog_name``, from the server (G88)
    stays_open: bool = False    # its @ui.job submit runs with the dialog open: a refusal stands in it (G89)


#: Dialog id (as a page was built) -> the declared dialog: the browser names the id, the server runs its check.
_OPENED: dict[str, Dialog] = {}
#: Where a dialog was built (a route, or ``part:<name>``) -> its ids: a page or part built again forgets them first.
_BUILT_ON: dict[str, set[str]] = {}
#: The ids built for ``ui.open_dialog`` (a page's ``overlays=[DIALOG]``): no button opens them, so
#: ``State.ui_dialog`` refuses them -- only a handler's follow-up (``State.ui_dialog_next``) opens one.
_FOLLOW_ONLY: set[str] = set()
#: A dialog without ``check=``, by its name (:func:`name_of`) -> where a button opens it (a route, or ``part:<name>``)
#: -> that button, named, when it passes values from the page (a state value, an item's or a row's), which a browser
#: could pick; ``""`` when every value it passes is written in the page. A follow-up's values are the server's: such a
#: dialog is refused as a follow-up when a button lets the browser pick them (:func:`_browser_picks`).
_BUTTONS: dict[str, dict[str, str]] = {}
#: The id of a dialog without ``check=`` built for a button whose values are all written in the page -> those values:
#: when the dialog is also a follow-up's, ``State.ui_dialog`` opens it only with exactly these (:func:`pinned`).
_PINNED: dict[str, tuple] = {}
#: The id of a dialog a keyed item's button opens (its first value the item's key) -> that list (``picks.Held``):
#: ``State.ui_dialog`` opens it only for a key the list holds now, before its check runs.
_ITEMS: dict[str, tuple] = {}
#: The name of the box group of a dialog with ``acknowledge=``: its form sends the ticked boxes' numbers under it.
#: A field's key never starts with ``_``, so no field of the project's can take it.
TICKS = "_ack"
#: The most boxes a dialog's ``acknowledge=`` may hold, and the longest sentence of one: more keeps it closed. The
#: same bounds as a review's boxes (:data:`review.BOXES_MOST`, :data:`review.BOX_CHARS`).
TICKS_MOST = BOXES_MOST
TICK_CHARS = BOX_CHARS


def name_of(declared: Dialog) -> str:
    """A declared dialog's name, the same in every process: a digest of what it is as written -- its title, body,
    submit, check, submit words, fields and boxes. Two dialogs that differ in any of these have different names."""
    from lex.lex_app.reflex.ui.pages.parts import digest

    keys = tuple(str(getattr(one, "key", type(one).__name__)) for one in declared.fields)
    ticks = ".".join(str(one) for one in declared.ack_field or ()) if declared.ack_field else ""
    return digest("dialog", declared.title, declared.body, _named(declared.submit), _named(declared.check),
                  "" if declared.submit_label is None else str(declared.submit_label), keys, ticks,
                  _named(declared.load), "once" if declared.once else "", declared.name,
                  "stays" if declared.stays_open else "")


def on_page(name: str, page: str) -> tuple[str, Dialog] | None:
    """(the id, the dialog as built) under which the page ``page`` (a route) built the dialog called ``name``
    (:func:`name_of`) -- in its ``overlays=``, else for a button's ``opens=`` -- so a handler's ``ui.open_dialog``
    opens it there; ``None`` when that page does not hold it. A part built without a route (``ui.embed`` in a raw
    page) counts on a page lex.ui did not build. Matched by name, never by identity: a dialog declared again (a page
    function declaring it, a module reloaded) is the same dialog."""
    from lex.lex_app.reflex.ui.pages import vocab

    places = [str(page or "")] if page else []
    if page not in vocab._SLOTS:
        places.extend(sorted(one for one in _BUILT_ON if one.startswith("part:")))
    found = []
    for where in places:
        for ident in sorted(_BUILT_ON.get(where, ())):
            declared = _OPENED.get(ident)
            if declared is not None and name_of(declared) == str(name or ""):
                found.append((ident not in _FOLLOW_ONLY, ident, declared))
    if not found:
        return None
    _, ident, declared = min(found, key=lambda one: one[:2])
    return ident, declared


def pinned(ident: str, args: Any) -> bool:
    """Whether ``args`` (what a browser sent) are exactly the values the button built under ``ident`` passes, as they
    cross the browser (JSON): the only values a check-less follow-up dialog opened by a button may hold."""
    import json

    held = _PINNED.get(str(ident or ""))
    if held is None or not isinstance(args, (list, tuple)):
        return False
    return json.loads(json.dumps(list(held), default=str)) == list(args)


def _follows(declared: Dialog) -> bool:
    """Whether a page builds ``declared`` (a dialog without ``check=``) for a handler's ``ui.open_dialog``: its submit
    is guarded as a follow-up's."""
    from lex.lex_app.reflex.ui import review

    fn = getattr(declared.submit, "fn", declared.submit)
    return review._GUARDED.get(rules.ident(getattr(fn, "__ui_fn__", fn))) == review.FOLLOW_UP


def _browser_picks(ctx: Build, declared: Dialog, button: str, follows_on: str) -> Exception:
    return ctx.fail(f"the dialog `{declared.title}` has no check= and a handler opens it with ui.open_dialog "
                    f"({follows_on}), so its submit takes its values only from the server; {button} opens it with "
                    f"values from the page (a state value, an item's or a row's), which a browser could pick.",
                    "Give the dialog a check= -- it runs on the server with the button's values before the dialog "
                    "opens, and may refuse them -- or give the button values written in the page, or open the dialog "
                    "only with ui.open_dialog.")


def follow_only(ident: str) -> bool:
    """Whether ``ident`` is a dialog built only for a handler's ``ui.open_dialog`` (``overlays=``): never opened by a
    browser's event naming it."""
    return str(ident or "") in _FOLLOW_ONLY


def keyed(declared: Dialog) -> bool:
    """Whether the dialog's submit runs only by spending the one-time key its opening issued: a dialog with
    ``check=``, or one a handler opens as its follow-up (its values are the server's)."""
    from lex.lex_app.reflex.ui import review

    if declared.submit is None:
        return False
    fn = getattr(declared.submit, "fn", declared.submit)
    return declared.check is not None or bool(review.guarded(getattr(fn, "__ui_fn__", fn)))


async def ticks_of(state: Any, declared: Dialog) -> list[str] | None:
    """The sentences to tick that the dialog's ``acknowledge=`` state value holds now, read on the server; ``None``
    (and an error in the log) when it is not a list of at most :data:`TICKS_MOST` sentences of at most
    :data:`TICK_CHARS` characters -- the dialog then stays closed: a box is never dropped or cut short."""
    import logging

    cls, name = declared.ack_field or (None, "")
    owner = await state.get_state(cls) if cls is not None else None
    found = getattr(owner, name, None) if owner is not None else None
    lines = list(found) if isinstance(found, (list, tuple)) else None
    if lines is None or len(lines) > TICKS_MOST or not all(
            isinstance(one, str) and one.strip() and len(one) <= TICK_CHARS for one in lines):
        logging.getLogger(__name__).error(
            "lex.ui: the dialog %r ticks %s.%s, which holds no list of at most %d sentences of at most %d characters; "
            "it stays closed", declared.title, getattr(cls, "__name__", "?"), name, TICKS_MOST, TICK_CHARS)
        return None
    return [str(one) for one in lines]


def all_ticked(sent: Any, boxes: int) -> bool:
    """Whether ``sent`` (what the box group sent: the ticked boxes' numbers, as text) ticks each of ``boxes``."""
    if isinstance(sent, str):
        sent = [sent]
    if not isinstance(sent, (list, tuple)):
        return boxes == 0
    ticked = {one for one in sent[:TICKS_MOST + 1] if isinstance(one, str)}
    return all(str(number) in ticked for number in range(boxes))


def forget(where: str) -> None:
    """The page or part ``where`` is about to be built again: the dialogs its last build registered go."""
    where = str(where or "")
    for ident in _BUILT_ON.pop(where, ()):
        _OPENED.pop(ident, None)
        _FOLLOW_ONLY.discard(ident)
        _PINNED.pop(ident, None)
        _ITEMS.pop(ident, None)
    for held in _BUTTONS.values():
        held.pop(where, None)


def item_list(ident: str) -> Any:
    """The lists (``picks.Held``) whose item a keyed item's button opens the dialog ``ident`` for -- one, or several
    ``ui.field_rows`` lists (G95) -- else ``None``."""
    return _ITEMS.get(str(ident or "")) or None


def reads(handler: Any) -> bool:
    """Whether ``handler`` is the ``load=`` of a dialog a page built: a read of lex.ui's, which runs while the tab
    views the app as someone (``ui.view_as``). A load is guarded (it runs only from its dialog), so this is its role
    wherever it runs; a dialog's ``check=`` is a read only as the check (``handlers.run_check``), never on a button."""
    from lex.lex_app.reflex.ui import forms

    target = forms.ident(handler)
    return any(dialog.load is not None and forms.ident(dialog.load) == target for dialog in list(_OPENED.values()))


async def held_back(state: Any, handler: Any) -> str | None:
    """The reason of a dialog's ``disabled=`` that holds back ``handler`` -- that dialog's submit -- now, read from the
    server's state wherever the submit is reached (G84, I-r1-1); ``None`` when none holds. Call holding the tab's
    lock."""
    from lex.lex_app.reflex.ui import forms
    from lex.lex_app.reflex.ui.pages.parts import state_field

    target = forms.ident(handler)
    seen: set = set()
    for declared in list(_OPENED.values()):
        if declared.disabled is None or declared.submit is None or forms.ident(declared.submit) != target:
            continue
        holder_cls, name = state_field(declared.disabled[0])
        if (holder_cls, name) in seen:
            continue
        seen.add((holder_cls, name))
        if getattr(await state.get_state(holder_cls), name, False):
            return declared.disabled[1]
    return None


def holds_back(handler: Any) -> bool:
    """Whether some dialog's ``disabled=`` may hold back ``handler`` (its submit)."""
    from lex.lex_app.reflex.ui import forms

    target = forms.ident(handler)
    return any(declared.disabled is not None and declared.submit is not None
               and forms.ident(declared.submit) == target for declared in list(_OPENED.values()))


def registered(ident: str) -> Dialog | None:
    """The dialog a page built under ``ident``; ``None`` for an id no page built."""
    return _OPENED.get(str(ident or ""))


def _kind(handler: Any) -> str:
    return getattr(getattr(handler, "fn", None), "__ui_kind__", "")


def dialog(title: Any, *body: Any, fields: Any = (), submit: Any = None, submit_label: Any = None,
           check: Any = None, acknowledge: Any = None, load: Any = None, once: bool = False, disabled: Any = None,
           cancel_label: Any = None, on_dismiss: Any = None, enter_submits: bool = True, name: Any = None,
           stays_open: bool = False) -> Dialog:
    """A dialog with fields, declared once and opened by a button: no open flag, no open or close handler.

    ::

        EDIT = ui.dialog("Change the deadline", ui.note("The customer is told by mail."),
                         fields=[ui.field("deadline", kind="date", value=OrderState.deadline)],
                         submit=OrderState.set_deadline, submit_label="Save", check=OrderState.can_edit)

        ui.button("Change deadline", opens=EDIT)                          # in a section or a page's actions
        ui.button("Change deadline", row["id"], opens=EDIT)               # on every row: the row's values

    ``body`` is what a section holds -- ``ui.note``, ``ui.text``, ``ui.fact``, ``ui.message``, a table,
    ``ui.custom_block`` -- above the fields; never a button (a dialog's buttons are its submit and Cancel).
    ``fields=`` are ``ui.field``\\ s, checked on the server as a form's; ``submit=`` an ``@ui.action`` or
    ``@ui.job`` that receives the button's values, then ``values``: ``def set_deadline(self, key, values)``. A
    ``ui.Refuse`` from it is shown inside the dialog, which stays open; an action's dialog closes when it succeeds,
    a job's when the job starts. ``submit_label`` is the submit button's words (the handler's name otherwise).

    ``check=`` is an ``@ui.action`` that runs on the server, with the button's values (it takes as many as the
    button passes; one that does not stops the page when it is built), before the dialog opens: it
    may refuse (``ui.Refuse``, a toast; the dialog stays closed -- decided by how the check ended, never by its
    words: ``ui.Refuse("")`` refuses too, with its title or lex-app's standard sentence; it decides in its own
    body: one that hands on to another handler keeps the dialog closed) or fill the state values the fields
    start from (``value=OrderState.deadline``), which each field shows when the dialog opens. The dialog is sent to the
    server, which uses the values it holds for the open dialog -- never values the browser names -- and, with a
    check, runs the check again and arms a one-time key the submit spends as it starts: the submit's event sent
    straight runs nothing ("This dialog is no longer current. Open it again."), nor does one whose check now
    refuses. Such a submit runs only from its dialog: used anywhere else too (a plain button, a form, another
    dialog's check) it is refused when declared. The check runs when the dialog opens and again when it is sent,
    so it must be safe to repeat: it reads and refuses, or fills the fields' values, and changes nothing else.
    Without ``fields=`` it is an information dialog with one Close.

    The title may be a state value that names the record the dialog edits, which the check fills before it opens:
    ``ui.dialog(FundState.edit_title, ...)`` with ``self.edit_title = f"Edit: {fund['name']}"`` in the check; the
    body takes state values too (``ui.text(FundState.summary)``).

    ``acknowledge=MergeState.findings`` (with ``check=``) asks for a box per sentence of that state value, which the
    check works out as the dialog opens (one per finding): the server copies the list then, the submit runs only
    with every box of that copy ticked, and a list that changed by the time the dialog is sent (the check runs
    again) makes the dialog no longer current. At most 50 sentences; more keeps it closed. A dialog with
    ``acknowledge=`` may have no fields. A handler opens a dialog after its work with ``ui.open_dialog``.

    Use it for a change that needs a few values; a whole page of input is a ``ui.form``, a question before a
    handler runs is ``ui.button(confirm=...)``. Cancel, Esc and the focus going back come from RFDS. A dialog
    drawn otherwise is ``rfds.dialog(...)`` in a ``ui.custom_block``, opened by a ``@ui.custom`` handler.

    **Buttons inside it.** The body and ``fields=`` may hold ``ui.button("Read again", State.read_rooms)``: an
    ``@ui.action`` or ``@ui.job`` taking the dialog's values, as its check does. Pressed, it runs without sending
    the dialog: the browser names the dialog and the button's place only (``State.ui_dialog_press``); the server runs
    it while that dialog is open, for its person, after its check runs once more, with the values it holds -- by a one-time
    key, so its event sent straight runs nothing. It takes no values of its own and no ``confirm=``/``ask=``/
    ``opens=``/``to=``. ``fields=`` may also hold notes, texts, facts and messages, drawn where they are written.

    ``load=State.read_rooms`` (an ``@ui.action``, or an ``@ui.job`` that runs off the tab's lock with its progress in
    the dialog) reads what the dialog is about once it has opened, with its values; the submit waits for it ("Still
    checking."). ``once=True`` (with ``check=``, or a dialog only ``ui.open_dialog`` opens): the submit runs once per
    opening -- a second send runs nothing -- and the dialog then shows what happened (a job's progress, the submit's
    ``ui.results``, its refusal) with Close. With ``submit=`` and no fields it is a confirmation the server runs (it
    needs ``check=`` or ``ui.open_dialog``); its body may list what it reaches. ``submit_label`` may be a state value.

    ``disabled=(State.flag, "reason")`` holds the submit back while the state value holds: greyed with the reason,
    and refused on the server in the same words wherever that handler is used -- the dialog's send, its event sent
    straight, a form's submit elsewhere or another dialog's -- so give such a dialog a submit of its own.
    ``cancel_label=`` is Cancel's words. ``on_dismiss=State.drop_hold`` (with ``check=`` or ``ui.open_dialog``) is
    an ``@ui.action`` taking nothing, run when the dialog is dismissed unsent; never while its send runs -- for an
    ``@ui.job`` submit, from the send until the job ends -- nor after a write.

    ``enter_submits=False``: Enter in a one-line input does not send the dialog (its submit button still does).
    ``name="deadline"``: what the dialog's check, submit, ``load=`` and buttons read as ``self.dialog_name`` while they
    run for it -- taken from the dialog the server holds open, never from the browser -- so several dialogs of one
    shape share one handler; ``""`` in a run that is no named dialog's. For a dialog without ``check=`` that
    includes its submit's event sent on its own while it is open; never another dialog's name.
    ``stays_open=True`` (an ``@ui.job`` submit):
    the dialog stays open while the job runs, its bar in it; a ``ui.Refuse`` stands in the dialog with what was typed,
    and the job's success closes it -- only the opening that sent it; a second send while it runs (also of another
    dialog sharing the job) runs nothing, and a toast says the job is running.
    """
    if not (isinstance(title, rx.Var) or (isinstance(title, str) and title.strip())):
        raise ValueError(f"ui.dialog() takes its title first, a sentence or a state value: ui.dialog(\"Change the "
                         f"deadline\", ...); got {title!r}")
    given = tuple(fields) if isinstance(fields, (list, tuple)) else (fields,)
    from lex.lex_app.reflex.ui.pages import vocab

    inputs = tuple(one for one in given if _is_input(one))
    buttons = tuple(one for one in (*body, *given) if isinstance(one, vocab.Button))
    for one in buttons:
        _check_button(title, one)
    if not isinstance(once, bool):
        raise TypeError(f"ui.dialog({title!r}, once=) is True or False; got {once!r}")
    if once and submit is None:
        raise TypeError(f"ui.dialog({title!r}, once=True) runs its submit once per opening: give it submit=.")
    if not isinstance(enter_submits, bool):
        raise TypeError(f"ui.dialog({title!r}, enter_submits=) is True or False; got {enter_submits!r}")
    _stays_open(title, stays_open, submit, once)
    if load is not None and _kind(load) not in ("action", "job"):
        raise TypeError(f"ui.dialog({title!r}, load=) is an @ui.action or @ui.job taking the dialog's values, run once "
                        f"it has opened; got {called(load)}")
    if not (submit_label is None or isinstance(submit_label, rx.Var) or
            (isinstance(submit_label, str) and submit_label.strip())):
        raise TypeError(f"ui.dialog({title!r}, submit_label=) is the submit's words, a sentence or a state value; "
                        f"got {submit_label!r}")
    ack_field = None
    if acknowledge is not None:
        from lex.lex_app.reflex.ui.pages.parts import state_field

        ack_field = state_field(acknowledge, list, list[str]) if isinstance(acknowledge, rx.Var) else None
        if ack_field is None:
            raise TypeError(f"ui.dialog({title!r}, acknowledge=) is a state value holding the sentences to tick -- a "
                            f"field or computed var, `acknowledge=MergeState.findings` -- which the dialog's check "
                            f"fills as it opens; got {acknowledge!r}. Fixed boxes are "
                            f"`ui.button(..., confirm=ui.confirm(..., acknowledge=[...]))`.")
        if check is None or submit is None:
            raise TypeError(f"ui.dialog({title!r}, acknowledge=) needs check= (it works the list out as the dialog "
                            f"opens, and runs again when it is sent) and submit= (what runs once each box is ticked).")
    if inputs and submit is None:
        raise TypeError(f"ui.dialog({title!r}) has fields and no submit=: name the handler that receives what was "
                        f"entered: submit=OrderState.set_deadline.")
    if submit is not None and _kind(submit) not in ("action", "job"):
        raise TypeError(f"ui.dialog({title!r}, submit=) is an @ui.action or @ui.job; got {called(submit)}")
    if check is not None and _kind(check) != "action":
        raise TypeError(f"ui.dialog({title!r}, check=) is a @ui.action, run on the server before the dialog opens; "
                        f"got {called(check)}")
    from lex.lex_app.reflex.ui import review

    review.refuse_unreviewed(submit, f"ui.dialog({title!r}, submit=)",
                             "A dialog sends its fields straight to its submit; put the job on a ui.button of the page "
                             "-- its review asks before it runs -- or give the dialog an @ui.action of its own.")
    if submit is not None and check is not None:     # its submit runs only from this dialog, after the check again
        review.guard(submit, "dialog", check)
    elif submit is not None:                        # a page listing it in overlays= guards it (guard_follow_up)
        review.plain_dialog(submit, _plain_use(title))
    # Its buttons and its load run only from this dialog, with the values the server holds for it (G71, G73).
    for one in {id(handler): handler for handler in (load, *(one.handler for one in buttons))
                if handler is not None}.values():
        review.refuse_unreviewed(one, f"a dialog's button or load= (ui.dialog({title!r}))", "A dialog's button runs its handler "
                                 "straight; put the job on a ui.button of the page, whose review asks before it runs.")
        review.guard_dialog_button(one, check)
    return Dialog(title, tuple(body), given, submit, submit_label, check, acknowledge, ack_field, load, bool(once),
                  buttons, _disabled(title, disabled, submit), _cancel_label(title, cancel_label),
                  _on_dismiss(title, on_dismiss), enter_submits, _name(title, name), stays_open)


#: The longest ``name=`` of a dialog (G88): a short word or phrase a handler compares against.
NAME_CHARS = 100


def _name(title: Any, given: Any) -> str:
    """``name="deadline"`` (G88): what the dialog's handlers read as ``self.dialog_name``."""
    if given is None:
        return ""
    if not (isinstance(given, str) and given.strip() and len(given) <= NAME_CHARS and "\n" not in given
            and "\r" not in given):
        raise TypeError(f"ui.dialog({title!r}, name=) is a short name on one line (at most {NAME_CHARS} characters) "
                        f"its handlers read as self.dialog_name, such as name=\"deadline\"; got {given!r}")
    return given.strip()


def _stays_open(title: Any, given: Any, submit: Any, once: bool) -> None:
    """``stays_open=True`` (G89): an @ui.job submit, without once=True."""
    if not isinstance(given, bool):
        raise TypeError(f"ui.dialog({title!r}, stays_open=) is True or False; got {given!r}")
    if not given:
        return
    if submit is None or _kind(submit) != "job":
        raise TypeError(f"ui.dialog({title!r}, stays_open=True) keeps the dialog open while its @ui.job submit runs; "
                        f"its submit is {called(submit) if submit is not None else 'missing'}. An @ui.action's "
                        f"dialog already stays open until it succeeds.")
    if once:
        raise TypeError(f"ui.dialog({title!r}, stays_open=True, once=True): once=True already keeps the dialog open, "
                        f"showing what happened; use one of them.")


def _open_one(state: Any) -> Dialog | None:
    """The ``ui.dialog`` the server holds open on ``state``'s tab (``State.ui_asking``), else ``None``."""
    try:
        asking = str(state.ui_asking or "")
    except Exception:  # noqa: BLE001 - a state without lex.ui's fields: no dialog open
        return None
    return _OPENED.get(asking) if asking else None


def running_for(state: Any, fn: Any) -> str:
    """The ``name=`` of the dialog the server holds open on ``state``'s tab when ``fn`` is one of its handlers -- its
    submit, ``load=`` or a button's (G88); ``""`` otherwise. Read from the server's state, never from an event. Call
    holding the tab's lock."""
    from lex.lex_app.reflex.ui import forms

    declared = _open_one(state)
    if declared is None or not declared.name:
        return ""
    target = forms.ident(fn)
    ours = (declared.submit, declared.load, *(button.handler for button in declared.buttons))
    return declared.name if any(one is not None and forms.ident(one) == target for one in ours) else ""


def kept_open(state: Any, fn: Any) -> str:
    """The open dialog's opening (``State._ui_dialog_opening``) when it is a ``stays_open=True`` dialog whose submit
    is ``fn`` (G89); ``""`` otherwise. Call holding the tab's lock."""
    from lex.lex_app.reflex.ui import forms

    declared = _open_one(state)
    if declared is None or not declared.stays_open or declared.submit is None or \
            forms.ident(declared.submit) != forms.ident(fn):
        return ""
    return str(state._ui_dialog_opening or "")


def still_open(state: Any, opening: str) -> bool:
    """Whether the dialog opening ``opening`` (:func:`kept_open`) is still the one open on ``state``'s tab. Call
    holding the tab's lock."""
    return bool(opening) and bool(state.ui_asking) and str(state._ui_dialog_opening or "") == opening


def _disabled(title: Any, given: Any, submit: Any) -> tuple | None:
    """``disabled=(State.flag, "reason")`` (G84): a field or computed var of a state, which the server reads at the send,
    and the sentence the greyed submit and the refusal say."""
    if given is None:
        return None
    from lex.lex_app.reflex.ui.pages.parts import state_field

    if not (isinstance(given, tuple) and len(given) == 2 and isinstance(given[0], rx.Var)
            and state_field(given[0]) is not None and isinstance(given[1], str) and given[1].strip()):
        raise TypeError(f"ui.dialog({title!r}, disabled=) is (a state value, the reason): the submit waits while the "
                        f"value holds, refused on the server in the reason's words -- "
                        f"disabled=(PlanState.locked, \"The plan is locked by someone else.\"); got {given!r}")
    if submit is None:
        raise TypeError(f"ui.dialog({title!r}, disabled=) holds back its submit, and it has none: give it submit=.")
    return (given[0], given[1].strip())


def _cancel_label(title: Any, given: Any) -> Any:
    """``cancel_label="Keep editing"`` (G85): Cancel's words."""
    if given is not None and not (isinstance(given, str) and given.strip()):
        raise TypeError(f"ui.dialog({title!r}, cancel_label=) is Cancel's words, a sentence such as \"Keep editing\"; "
                        f"got {given!r}")
    return given.strip() if isinstance(given, str) else None


def _on_dismiss(title: Any, given: Any) -> Any:
    """``on_dismiss=State.drop_hold`` (G86): an @ui.action taking nothing, run when the dialog is dismissed unsent."""
    if given is None:
        return None
    import inspect

    body = getattr(getattr(given, "fn", None), "__ui_fn__", None)
    takes_nothing = True
    if body is not None:
        try:
            inspect.signature(body).bind(None)
        except TypeError:
            takes_nothing = False
    if _kind(given) != "action" or not takes_nothing:
        raise TypeError(f"ui.dialog({title!r}, on_dismiss=) is an @ui.action taking nothing, run when the dialog is "
                        f"dismissed unsent (Cancel, its X, Escape, the page left): `def drop_hold(self): ...`; got "
                        f"{called(given)}")
    return given


def _check_button(title: Any, button: Any) -> None:
    """A button in a dialog (G73): it runs an action or a job with the dialog's values, and nothing else."""
    wrong = ("values of its own" if button.args else "to=" if button.to is not None else
             "confirm=" if button.confirm is not None else "ask=" if button.ask else
             "opens=" if button.opens is not None else "needs=" if button.needs is not None else
             "no handler" if _kind(button.handler) not in ("action", "job") else "")
    if wrong:
        raise TypeError(f"ui.dialog({title!r}) holds the button `{button.label}` with {wrong}: a dialog's button runs "
                        f"an @ui.action or @ui.job with the dialog's values, as its check does -- "
                        f"`ui.button(\"Read again\", State.read_rooms)` and `def read_rooms(self, key)`. A link "
                        f"is `ui.link`; a question before it runs is the dialog itself.")


def _body(ctx: Build, parts: tuple) -> list:
    """The dialog's body, built as a section's content (no buttons, no sections)."""
    from lex.lex_app.reflex.ui.pages import kinds, tables, vocab

    allowed = tuple(kind for kind in vocab.CONTENT if kind not in (vocab.Button, vocab.Menu, vocab.Reveal, vocab.Steps))
    found = take(ctx, list(parts), (*allowed, tables.Table, _pressed_class()),
                 "a dialog's body shows what a section holds -- `ui.note`, `ui.text`, `ui.fact`, `ui.message`, a "
                 "table, `ui.custom_block(...)` -- and never a button: its buttons are its submit and Cancel.")
    return kinds._stacked(ctx, found)


def _pressed_class() -> type:
    """The class of a dialog's button as built (G73), made once: vocab is imported only when a dialog is built."""
    if _PRESSED:
        return _PRESSED[0]
    from lex.lex_app.reflex.ui.pages import vocab

    @dataclasses.dataclass(eq=False)
    class Pressed(vocab.Button):
        """A button of a dialog (G73), as built: pressing it names the dialog and its place, nothing else."""

        dialog: str = ""
        number: int = 0

        def click(self, ctx: Build) -> Any:
            from lex.lex_app.reflex.ui.state import State

            return State.ui_dialog_press(self.dialog, self.number)

    _PRESSED.append(Pressed)
    return Pressed


_PRESSED: list = []  # the class, made once vocab is importable


def _pressing(parts: tuple, declared: Dialog, ident: str) -> list:
    """``parts`` with each of the dialog's buttons as built for the dialog ``ident`` (its place, by number)."""
    from lex.lex_app.reflex.ui.pages import vocab

    places = {id(one): number for number, one in enumerate(declared.buttons)}
    out = []
    for one in parts:
        if isinstance(one, vocab.Button) and id(one) in places:
            given = {f.name: getattr(one, f.name) for f in dataclasses.fields(one) if f.init}
            if declared.once and given.get("visible") is None:     # written, its buttons run nothing: not shown
                from lex.lex_app.reflex.ui.state import State

                given["visible"] = State.ui_dialog_written != ident
            one = _pressed_class()(**given, dialog=ident, number=places[id(one)])
        out.append(one)
    return out


def _is_input(one: Any) -> bool:
    from lex.lex_app.reflex.ui.pages import forms as page_forms

    return isinstance(one, (page_forms.Field, page_forms.Repeat, page_forms.FieldRows))


def _outcome(handler: Any, close: Any) -> rx.Component:
    """What a written ``once=True`` dialog shows instead of its fields (G71): a job's progress while it runs, the
    submit's refusal or failure, its ``ui.results`` lines (``State.ui_dialog_results``), or "Done." when it said
    nothing; Close."""
    import rfds

    from lex.lex_app.reflex.ui.pages import forms, jobparts
    from lex.lex_app.reflex.ui.state import State

    lines = State.ui_dialog_results
    failed = runs.failed(handler).to(str)
    refused = State.ui_refused.get(runs.key_of(handler), {}).get("message", "").to(str)
    quiet = ~runs.running(handler) & (failed == "") & (refused == "") & (lines.length() == 0)
    parts: list = []
    if _kind(handler) == "job":
        parts.append(forms.job_progress(handler))
    parts.extend([forms._refusal(handler),
                  rx.cond(failed != "", rfds.inline_message(failed, tone="danger", role="alert")),
                  rx.cond(lines.length() > 0, jobparts.result_lines(lines)),
                  rx.cond(quiet, rfds.inline_message(say("Done."), tone="success")),
                  forms.footer(close, dialog=True)])
    return rfds.stack(*parts, custom_attrs={"data-lex-dialog-written": "true"})


@dataclasses.dataclass(frozen=True)
class _FollowUp:
    """What a page's ``overlays=[DIALOG]`` builds the dialog as: a button no one sees, for ``ui.open_dialog``."""

    opens: Dialog
    label: str = ""
    args: tuple = ()


def _plain_use(title: Any) -> str:
    return f"the dialog `{title}` (without check=)"


def follow_up(ctx: Build, declared: Dialog) -> None:
    """Build ``declared`` beside the page ``ctx`` builds, for a handler that opens it with ``ui.open_dialog``: drawn
    and registered as a button's ``opens=`` dialog is, with the values the handler gives (unknown at build), under an
    id no browser event opens (:func:`follow_only`). Its submit runs only by the key its opening issues: one without
    ``check=`` is guarded here, as the page is built -- in every process, as the app starts."""
    from lex.lex_app.reflex.ui import review

    at = ctx.at("overlays", "overlays")
    if declared.submit is not None and declared.check is None:
        picked = sorted(one for one in _BUTTONS.get(name_of(declared), {}).values() if one)
        if picked:                                  # a button already lets the browser pick its values
            raise _browser_picks(at, declared, picked[0], f"page `{ctx.page}` lists it in overlays=")
        try:
            review.guard_follow_up(declared.submit, _plain_use(declared.title))
        except TypeError as wrong:
            first, _, rest = str(wrong).partition(": ")
            raise at.fail(first + ".", rest) from None
    opened(at, _FollowUp(declared), follow=True)


def _before_values(handler: Any) -> int:
    """How many values a dialog's submit takes before ``values``: a follow-up's handler gives them."""
    import inspect

    body = getattr(handler.fn, "__ui_fn__", handler.fn)
    return max(len(inspect.signature(body).parameters) - 2, 0)


def _ticks(handler: Any, resets: list) -> rx.Component:
    """The boxes of a dialog with ``acknowledge=``: one per sentence the server copied as it opened
    (``ui_asking_ticks``), a box group whose ticked numbers the submit counts on the server."""
    import rfds
    from lex.lex_app.reflex.ui.pages.held import held_in_browser

    from lex.lex_app.reflex.ui.state import State

    lines = State.ui_asking_ticks
    options = rx.Var(_js_expr=f"(({lines}) || []).map((line, at) => ({{value: String(at), label: line}}))",
                     _var_type=list[dict[str, str]], _var_data=lines._get_all_var_data())
    ticked = held_in_browser("lexTicks", [])
    resets.append(ticked.set_value([]))
    return rx.cond(lines.length() > 0, rfds.checkbox_group(
        options=options, value=ticked.value, on_change=ticked.set_value, name=TICKS,
        label=say("Tick each to confirm"), required=True,
        error=State.ui_invalid.get(f"{runs.key_of(handler)}|{TICKS}", "")))


def opened(ctx: Build, button: Any, follow: bool = False) -> list:
    """The dialog ``button`` opens (``opens=``), built beside the page once; returns the events that open it.

    One dialog per button as written, also for a button on every row of a table: the row's values are kept
    with the open dialog (``ui_asking_args``) and passed on to the check and the submit. ``follow``: built for
    ``ui.open_dialog`` (``overlays=``), whose values a handler gives when it opens the dialog.
    """
    import rfds
    from rfds.components.inputs import form_scope

    from lex.lex_app.reflex.ui.pages import forms, kinds
    from lex.lex_app.reflex.ui.state import State

    declared: Dialog = button.opens
    from lex.lex_app.reflex.ui.pages import steps, vocab

    # A keyed item's button (its first value the item's key) opens the dialog for an item the list holds only: its
    # opening is checked (``State.ui_dialog``, :data:`_ITEMS`) and its submit takes that list's keys only.
    item = None if follow else vocab.keyed_by(ctx, tuple(button.args))
    steps.placed(ctx, declared.submit, keyed=item)    # a locked step's, a keyed list's handlers sit nowhere else
    steps.placed(ctx, declared.check)
    written = ("dialog", id(declared), str(button.label), tuple(str(one) for one in button.args))
    if written in ctx.asked:
        built = ctx.asked.get(("ident", written))
        if item is not None and built in _ITEMS and item not in _ITEMS[built]:
            _ITEMS[built] = (*_ITEMS[built], item)    # the same row button over another rows list (G95)
        return ctx.asked[written]
    at = ctx.at(f"{ctx.slot}.opens" if ctx.slot else "opens")
    ident = dialog_id(ctx, "dialog", declared.title, _named(declared.submit), _named(declared.check), *written[2:],
                      owner=declared)
    is_open = State.ui_asking == ident
    if declared.check is not None and not follow:
        _check_takes(at, declared, button)
    if declared.check is None and declared.submit is not None and not follow and (
            declared.once or declared.on_dismiss is not None or not any(_is_input(one) for one in declared.fields)):
        why = ("once=True" if declared.once else "on_dismiss= (a dismissal must be able to end its send)"
               if declared.on_dismiss is not None else "submit= and no fields (a confirmation)")
        raise at.fail(f"the dialog `{declared.title}` has {why} and no check=, and the button `{button.label}` opens "
                      f"it: its submit would run on an opening the browser chose.",
                      "Give the dialog a check= -- it runs on the server before the dialog opens and again when it "
                      "is sent, and its opening issues the one-time key the submit spends -- or open it only with "
                      "ui.open_dialog (a page's overlays=, or @ui.job(opens_after=)).")
    if declared.check is None and declared.submit is not None and not follow:
        from lex.lex_app.reflex.ui import table_actions

        picks = any(isinstance(one, rx.Var) for one in button.args)
        named = f"the button `{button.label}` on page `{ctx.page}`"
        if picks and _follows(declared):            # a page lists it in overlays= already
            raise _browser_picks(at, declared, named, "a page lists it in overlays=")
        _BUTTONS.setdefault(name_of(declared), {})[table_actions.where(ctx)] = named if picks else ""
        if not picks:
            _PINNED[ident] = tuple(button.args)
    for runs_here in (declared.load, *(one.handler for one in declared.buttons)):
        forms.built_after(ctx, runs_here)          # a dialog's button or load: its job's follow-up (O-5)
    body = _body(at, tuple(_pressing(declared.body, declared, ident)))
    resets: list = []
    cancel = rfds.button(say(declared.cancel_label or "Cancel"), on_click=State.ui_ask_close(False))
    if declared.submit is not None:
        handler = forms._receiver(at, declared.submit, also=_before_values(declared.submit) if follow
                                  else len(button.args))
        items = _pressing(declared.fields, declared, ident)
        asked = forms._fields(at.at(f"{at.slot}.fields"), [one for one in items if _is_input(one)])
        receives = rules.Receives(fields=tuple(one.expect(at, handler) for one in asked),
                                  where=f"the dialog `{declared.title}` on page `{ctx.page}`", dialog=True)
        forms._register(at, handler, receives)
        live = forms.live_of(at, handler, receives, ident, asked,
                             dialog=_before_values(declared.submit) if follow else len(button.args))
        with form_scope(ident):
            built = iter(forms._controls(at, handler, asked, resets, live=live))
        controls = []
        for one in items:           # notes, facts and buttons between and below the fields, where written (G73)
            if _is_input(one):
                controls.append(next(built))
            else:
                controls.extend(_body(at.at(f"{at.slot}.fields"), (one,)))
        if declared.acknowledge is not None:
            controls.append(_ticks(handler, resets))
        named = handler.fn.__name__.replace("_", " ").capitalize()
        words = declared.submit_label if declared.submit_label is not None else named
        runs.name_job(handler, named if isinstance(words, rx.Var) else words)
        shown = rx.cond(words.to(str) != "", words, say(named)) if isinstance(words, rx.Var) else say(words)
        waiting: dict = {}
        greyed: list = []
        if declared.load is not None:         # the submit waits for what the dialog reads (G71)
            reading = runs.running(declared.load) | (State.ui_dialog_reading == ident)   # from its dispatch (O-2)
            greyed.append((reading, say("Still checking.")))
        if declared.disabled is not None:     # ... and while the state says so (G84), refused on the server too
            held = declared.disabled[0].to(bool)
            greyed.append((held, say(declared.disabled[1])))
        if greyed:
            disabled = greyed[0][0] if len(greyed) == 1 else greyed[0][0] | greyed[1][0]
            reason = None
            for flag, words in reversed(greyed):
                reason = rx.cond(flag, words, reason)
            waiting = {"disabled": disabled, "disabled_reason": reason}
        why_not = vocab.exclusive_why_not(ctx, handler, waiting)
        send = rfds.button(shown, type="submit", intent="primary", loading=runs.running(handler), **why_not)
        above = list(body) if not declared.once else []    # a written dialog keeps its body above what happened
        if declared.load is not None and _kind(declared.load) == "job":
            above.append(forms.job_progress(declared.load, stop=False))    # the read's progress (G71)
        keys = forms._no_enter() if not declared.enter_submits else {}     # Enter kept from sending it (G87)
        # A job the dialog stays open for (G89): its bar in the dialog, above its refusal and its buttons.
        bar = [forms.job_progress(handler)] if declared.stays_open else []
        if live is None:
            content = rfds.form(*above, *controls, *bar, forms._refusal(handler),
                                forms.footer(send, cancel, dialog=True), id=ident,
                                on_submit=lambda data: State.ui_dialog_submit(ident, data),
                                **({"custom_attrs": keys} if keys else {}))
        else:
            content = rfds.form(*above, *controls, *bar, forms._refusal(handler),
                                forms.footer(send, cancel, dialog=True), *live.watchers(), id=ident,
                                on_submit=lambda data: State.ui_dialog_submit(ident, data),
                                custom_attrs={"onInput": live.on_input(), **keys})
        if declared.once:
            close = rfds.button(say("Close"), intent="primary", on_click=State.ui_ask_close(False))
            content = rfds.stack(*body, rx.cond(State.ui_dialog_written == ident, _outcome(handler, close), content))
        if resets:      # the dialog's content mounts when it opens: each field starts from its value as it is now
            content = rx.fragment(content, on_mount=list(resets))
    else:
        close = rfds.button(say("Close"), intent="primary", on_click=State.ui_ask_close(False))
        reading = [forms.job_progress(declared.load, stop=False)] if declared.load is not None and \
            _kind(declared.load) == "job" else []
        content = rfds.stack(*body, *reading, forms.footer(close, dialog=True))
    shown = kinds._rfds(at, lambda: rfds.dialog(content, open=is_open, on_open_change=State.ui_ask_close,
                                                title=_title(declared)))
    ctx.overlays.append(shown)
    _OPENED[ident] = declared
    if item is not None:
        _ITEMS[ident] = (*(one for one in _ITEMS.get(ident, ()) if one != item), item)
    if follow:
        _FOLLOW_ONLY.add(ident)
    from lex.lex_app.reflex.ui import table_actions

    _BUILT_ON.setdefault(table_actions.where(ctx), set()).add(ident)
    ctx.asked[written] = [*resets, State.ui_dialog(ident, list(button.args))]
    ctx.asked[("ident", written)] = ident
    return ctx.asked[written]


def _title(declared: Dialog) -> Any:
    """The dialog's title as drawn: a state value is shown as it is -- and while it is empty (nothing filled it yet),
    the dialog is named by its submit's words, so it always has an accessible name."""
    if not isinstance(declared.title, rx.Var):
        return say(declared.title)
    if isinstance(declared.submit_label, rx.Var) and declared.submit is not None:
        named = say(declared.submit.fn.__name__.replace("_", " ").capitalize())
        fallback = rx.cond(declared.submit_label.to(str) != "", declared.submit_label, named)
    elif declared.submit_label is not None:
        fallback = say(declared.submit_label)
    elif declared.submit is not None:
        fallback = say(declared.submit.fn.__name__.replace("_", " ").capitalize())
    else:
        fallback = say("Details")
    return rx.cond(declared.title.to(str) != "", declared.title, fallback)


def _check_takes(ctx: Build, declared: Dialog, button: Any) -> None:
    """Refuse the build when the dialog's check cannot take the values its button passes (it would fail at every
    press, and the dialog would never open)."""
    import inspect

    body = getattr(declared.check.fn, "__ui_fn__", declared.check.fn)
    signature = inspect.signature(body)
    try:
        signature.bind(None, *button.args)
    except TypeError:
        names = list(signature.parameters)[1:]
        given = len(button.args)
        written = "".join(f", {one}" for one in names[:given]) if len(names) >= given else ", key" * given
        raise ctx.fail(f"the check `{body.__name__}` of the dialog `{declared.title}` takes "
                       f"({', '.join(['self', *names])}), and the button `{button.label}` opening it passes "
                       f"{given} value{'' if given == 1 else 's'}.",
                       f"The check is called with the button's values, as the submit is before `values`: "
                       f"`def {body.__name__}(self{written}): ...`.") from None


def _named(handler: Any) -> str:
    """A dialog's handler by its module-qualified name ('' for none): part of the dialog's id."""
    if handler is None:
        return ""
    fn = getattr(handler, "fn", handler)
    body = getattr(fn, "__ui_fn__", fn)
    return f"{body.__module__}.{body.__qualname__}"


def exclusive_reason(ctx: Build, handler: Any) -> dict:
    """RFDS's ``disabled``/``disabled_reason`` while another exclusive handler runs on the page (``exclusive=True``)."""
    from lex.lex_app.reflex.ui.pages import vocab

    return vocab.exclusive_why_not(ctx, handler, {})
