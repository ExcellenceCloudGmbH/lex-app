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
from lex.lex_app.reflex.ui.pages.parts import Build, Part, called, dialog_id, say, take


@dataclasses.dataclass(eq=False)
class Dialog:
    """A declared dialog: what ``ui.dialog(...)`` returns and ``ui.button(opens=)`` takes. It is no slot's part."""

    title: str
    body: tuple = ()
    fields: tuple = ()
    submit: Any = None
    submit_label: Any = None
    check: Any = None


#: Dialog id (as a page was built) -> the declared dialog: the browser names the id, the server runs its check.
_OPENED: dict[str, Dialog] = {}
#: Where a dialog was built (a route, or ``part:<name>``) -> its ids: a page or part built again forgets them first.
_BUILT_ON: dict[str, set[str]] = {}


def forget(where: str) -> None:
    """The page or part ``where`` is about to be built again: the dialogs its last build registered go."""
    for ident in _BUILT_ON.pop(str(where or ""), ()):
        _OPENED.pop(ident, None)


def registered(ident: str) -> Dialog | None:
    """The dialog a page built under ``ident``; ``None`` for an id no page built."""
    return _OPENED.get(str(ident or ""))


def _kind(handler: Any) -> str:
    return getattr(getattr(handler, "fn", None), "__ui_kind__", "")


def dialog(title: str, *body: Any, fields: Any = (), submit: Any = None, submit_label: Any = None,
           check: Any = None) -> Dialog:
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

    Use it for a change that needs a few values; a whole page of input is a ``ui.form``, a question before a
    handler runs is ``ui.button(confirm=...)``. Cancel, Esc and the focus going back come from RFDS. A dialog
    drawn otherwise is ``rfds.dialog(...)`` in a ``ui.custom_block``, opened by a ``@ui.custom`` handler.
    """
    if not isinstance(title, str) or not title.strip():
        raise ValueError(f"ui.dialog() takes its title first, a sentence: ui.dialog(\"Change the deadline\", ...); "
                         f"got {title!r}")
    given = tuple(fields) if isinstance(fields, (list, tuple)) else (fields,)
    if given and submit is None:
        raise TypeError(f"ui.dialog({title!r}) has fields and no submit=: name the handler that receives what was "
                        f"entered: submit=OrderState.set_deadline.")
    if submit is not None and not given:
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
    elif submit is not None:
        review.plain(submit, f"the dialog `{title}` (without check=)")
    return Dialog(title, tuple(body), given, submit, submit_label, check)


def _body(ctx: Build, parts: tuple) -> list:
    """The dialog's body, built as a section's content (no buttons, no sections)."""
    from lex.lex_app.reflex.ui.pages import kinds, tables, vocab

    allowed = tuple(kind for kind in vocab.CONTENT if kind not in (vocab.Button, vocab.Menu, vocab.Reveal, vocab.Steps))
    found = take(ctx, list(parts), (*allowed, tables.Table),
                 "a dialog's body shows what a section holds -- `ui.note`, `ui.text`, `ui.fact`, `ui.message`, a "
                 "table, `ui.custom_block(...)` -- and never a button: its buttons are its submit and Cancel.")
    return kinds._stacked(ctx, found)


def opened(ctx: Build, button: Any) -> list:
    """The dialog ``button`` opens (``opens=``), built beside the page once; returns the events that open it.

    One dialog per button as written, also for a button on every row of a table: the row's values are kept
    with the open dialog (``ui_asking_args``) and passed on to the check and the submit.
    """
    import rfds
    from rfds.components.inputs import form_actions, form_scope

    from lex.lex_app.reflex.ui.pages import forms, kinds
    from lex.lex_app.reflex.ui.state import State

    declared: Dialog = button.opens
    from lex.lex_app.reflex.ui.pages import steps

    for one in (declared.submit, declared.check):  # a locked step's handlers sit nowhere else
        steps.placed(ctx, one)
    written = ("dialog", id(declared), str(button.label), tuple(str(one) for one in button.args))
    if written in ctx.asked:
        return ctx.asked[written]
    at = ctx.at(f"{ctx.slot}.opens" if ctx.slot else "opens")
    ident = dialog_id(ctx, "dialog", declared.title, _named(declared.submit), _named(declared.check), *written[2:],
                      owner=declared)
    is_open = State.ui_asking == ident
    if declared.check is not None:
        _check_takes(at, declared, button)
    body = _body(at, declared.body)
    resets: list = []
    cancel = rfds.button(say("Cancel"), on_click=State.ui_ask_close(False))
    if declared.submit is not None:
        handler = forms._receiver(at, declared.submit, also=len(button.args))
        asked = forms._fields(at.at(f"{at.slot}.fields"), list(declared.fields))
        forms._register(at, handler, rules.Receives(
            fields=tuple(one.expect(at, handler) for one in asked),
            where=f"the dialog `{declared.title}` on page `{ctx.page}`", dialog=True))
        with form_scope(ident):
            controls = forms._controls(at, handler, asked, resets)
        words = declared.submit_label if declared.submit_label is not None else \
            handler.fn.__name__.replace("_", " ").capitalize()
        runs.name_job(handler, words)
        why_not = exclusive_reason(ctx, handler)
        send = rfds.button(say(words), type="submit", intent="primary", loading=runs.running(handler), **why_not)
        content = rfds.form(*body, *controls, forms._refusal(handler), form_actions(send, cancel), id=ident,
                            on_submit=lambda data: State.ui_dialog_submit(ident, data))
        if resets:      # the dialog's content mounts when it opens: each field starts from its value as it is now
            content = rx.fragment(content, on_mount=list(resets))
    else:
        close = rfds.button(say("Close"), intent="primary", on_click=State.ui_ask_close(False))
        content = rfds.stack(*body, form_actions(close))
    shown = kinds._rfds(at, lambda: rfds.dialog(content, open=is_open, on_open_change=State.ui_ask_close,
                                                title=say(declared.title)))
    ctx.overlays.append(shown)
    _OPENED[ident] = declared
    from lex.lex_app.reflex.ui import table_actions

    _BUILT_ON.setdefault(table_actions.where(ctx), set()).add(ident)
    ctx.asked[written] = [*resets, State.ui_dialog(ident, list(button.args))]
    return ctx.asked[written]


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
