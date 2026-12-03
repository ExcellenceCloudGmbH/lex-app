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
_ITEMS: dict[str, Any] = {}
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
                  "" if declared.submit_label is None else str(declared.submit_label), keys, ticks)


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
    """The list (``picks.Held``) whose item a keyed item's button opens the dialog ``ident`` for, else ``None``."""
    return _ITEMS.get(str(ident or ""))


def registered(ident: str) -> Dialog | None:
    """The dialog a page built under ``ident``; ``None`` for an id no page built."""
    return _OPENED.get(str(ident or ""))


def _kind(handler: Any) -> str:
    return getattr(getattr(handler, "fn", None), "__ui_kind__", "")


def dialog(title: Any, *body: Any, fields: Any = (), submit: Any = None, submit_label: Any = None,
           check: Any = None, acknowledge: Any = None) -> Dialog:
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
    """
    if not (isinstance(title, rx.Var) or (isinstance(title, str) and title.strip())):
        raise ValueError(f"ui.dialog() takes its title first, a sentence or a state value: ui.dialog(\"Change the "
                         f"deadline\", ...); got {title!r}")
    given = tuple(fields) if isinstance(fields, (list, tuple)) else (fields,)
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
    if given and submit is None:
        raise TypeError(f"ui.dialog({title!r}) has fields and no submit=: name the handler that receives what was "
                        f"entered: submit=OrderState.set_deadline.")
    if submit is not None and not given and acknowledge is None:
        raise TypeError(f"ui.dialog({title!r}) has submit= and no fields: a dialog without fields is information "
                        f"with one Close. To ask before a handler runs, write ui.button(..., confirm=\"...?\").")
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
    return Dialog(title, tuple(body), given, submit, submit_label, check, acknowledge, ack_field)


def _body(ctx: Build, parts: tuple) -> list:
    """The dialog's body, built as a section's content (no buttons, no sections)."""
    from lex.lex_app.reflex.ui.pages import kinds, tables, vocab

    allowed = tuple(kind for kind in vocab.CONTENT if kind not in (vocab.Button, vocab.Menu, vocab.Reveal, vocab.Steps))
    found = take(ctx, list(parts), (*allowed, tables.Table),
                 "a dialog's body shows what a section holds -- `ui.note`, `ui.text`, `ui.fact`, `ui.message`, a "
                 "table, `ui.custom_block(...)` -- and never a button: its buttons are its submit and Cancel.")
    return kinds._stacked(ctx, found)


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
        return ctx.asked[written]
    at = ctx.at(f"{ctx.slot}.opens" if ctx.slot else "opens")
    ident = dialog_id(ctx, "dialog", declared.title, _named(declared.submit), _named(declared.check), *written[2:],
                      owner=declared)
    is_open = State.ui_asking == ident
    if declared.check is not None and not follow:
        _check_takes(at, declared, button)
    if declared.check is None and declared.submit is not None and not follow:
        from lex.lex_app.reflex.ui import table_actions

        picks = any(isinstance(one, rx.Var) for one in button.args)
        named = f"the button `{button.label}` on page `{ctx.page}`"
        if picks and _follows(declared):            # a page lists it in overlays= already
            raise _browser_picks(at, declared, named, "a page lists it in overlays=")
        _BUTTONS.setdefault(name_of(declared), {})[table_actions.where(ctx)] = named if picks else ""
        if not picks:
            _PINNED[ident] = tuple(button.args)
    body = _body(at, declared.body)
    resets: list = []
    cancel = rfds.button(say("Cancel"), on_click=State.ui_ask_close(False))
    if declared.submit is not None:
        handler = forms._receiver(at, declared.submit, also=_before_values(declared.submit) if follow
                                  else len(button.args))
        asked = forms._fields(at.at(f"{at.slot}.fields"), list(declared.fields))
        receives = rules.Receives(fields=tuple(one.expect(at, handler) for one in asked),
                                  where=f"the dialog `{declared.title}` on page `{ctx.page}`", dialog=True)
        forms._register(at, handler, receives)
        live = forms.live_of(at, handler, receives, ident, asked,
                             dialog=_before_values(declared.submit) if follow else len(button.args))
        with form_scope(ident):
            controls = forms._controls(at, handler, asked, resets, live=live)
        if declared.acknowledge is not None:
            controls.append(_ticks(handler, resets))
        words = declared.submit_label if declared.submit_label is not None else \
            handler.fn.__name__.replace("_", " ").capitalize()
        runs.name_job(handler, words)
        why_not = exclusive_reason(ctx, handler)
        send = rfds.button(say(words), type="submit", intent="primary", loading=runs.running(handler), **why_not)
        if live is None:
            content = rfds.form(*body, *controls, forms._refusal(handler), forms.footer(send, cancel, dialog=True), id=ident,
                                on_submit=lambda data: State.ui_dialog_submit(ident, data))
        else:
            content = rfds.form(*body, *controls, forms._refusal(handler), forms.footer(send, cancel, dialog=True),
                                *live.watchers(), id=ident, on_submit=lambda data: State.ui_dialog_submit(ident, data),
                                custom_attrs={"onInput": live.on_input()})
        if resets:      # the dialog's content mounts when it opens: each field starts from its value as it is now
            content = rx.fragment(content, on_mount=list(resets))
    else:
        close = rfds.button(say("Close"), intent="primary", on_click=State.ui_ask_close(False))
        content = rfds.stack(*body, forms.footer(close, dialog=True))
    shown = kinds._rfds(at, lambda: rfds.dialog(content, open=is_open, on_open_change=State.ui_ask_close,
                                                title=_title(declared)))
    ctx.overlays.append(shown)
    _OPENED[ident] = declared
    if item is not None:
        _ITEMS[ident] = item
    if follow:
        _FOLLOW_ONLY.add(ident)
    from lex.lex_app.reflex.ui import table_actions

    _BUILT_ON.setdefault(table_actions.where(ctx), set()).add(ident)
    ctx.asked[written] = [*resets, State.ui_dialog(ident, list(button.args))]
    return ctx.asked[written]


def _title(declared: Dialog) -> Any:
    """The dialog's title as drawn: a state value is shown as it is -- and while it is empty (nothing filled it yet),
    the dialog is named by its submit's words, so it always has an accessible name."""
    if not isinstance(declared.title, rx.Var):
        return say(declared.title)
    if declared.submit_label is not None:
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
