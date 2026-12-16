"""Forms: ``ui.field``, ``ui.step``, the ``ui.form`` page kind, and the dialog of a button that asks.

A form is submitted once, to one handler, which receives the values as a dictionary keyed by each
field's key. Nothing is sent while the user types. What the server checks before the handler's body
runs is in :mod:`lex.lex_app.reflex.ui.forms`; this module draws the fields with RFDS's inputs.
"""

from __future__ import annotations

import dataclasses
import datetime
import functools
import inspect
import json
import re
from typing import Any, ClassVar

import reflex as rx

from lex.lex_app.reflex.ui import forms as rules
from lex.lex_app.reflex.ui import rows, runs
from lex.lex_app.reflex.ui.pages import kinds, tables, vocab
from lex.lex_app.reflex.ui.pages.held import held_in_browser
from lex.lex_app.reflex.ui.pages.parts import Build, Part, called, dialog_id, say, shown, slug, state_field, take

#: Up to this many fixed options are a dropdown (several: boxes to tick); more, or options from the
#: state, a box to type in (several: RFDS's multi-select). RFDS draws the line at the same number.
DROPDOWN_OPTIONS = 12
_CHOICES = ("choice", "choices")

_FIELD = "`ui.field(key, label=, kind=, options=, required=, help=, value=, currency=, lines=)`"
#: The kinds whose value the browser holds while the user edits (RFDS's controlled inputs): another field may show
#: by it (``visible_when=``), and a searched choice may narrow by it.
_HELD_KINDS = ("choice", "choices", "bool")
#: A ``ui.repeat`` without ``max=`` draws this many rows; ``max=`` may draw up to :data:`REPEAT_MOST`.
REPEAT_ROWS = 20
REPEAT_MOST = 500
#: Most files one file field takes (``max_files=``): each is still checked as it arrives, a drop is all or nothing,
#: and the area holding them is sized for the field.
MOST_FILES = 500
#: The longest ``max_length=`` a text field takes, in characters.
MOST_LENGTH = 100_000
#: How long a live form waits after the person's last change before it sends what it holds, in milliseconds.
LIVE_DEBOUNCE_MS = 300
#: The form being built that keeps a draft (``ui.form(draft=True)``): its DOM id, innermost last.
_DRAFTING: list = []
#: Where a ``ui.repeat`` row, drawn once for every row (G80), puts the row's number: in a field's name, its ids and the
#: keys it looks its problem and its draft up by. The browser writes the row's number in its place (:class:`_Numbered`).
ROW_SLOT = "lexrowslotq"
#: The ``ui.repeat`` rows being drawn (:class:`_RowLoop`), innermost last.
_ROWS_LOOP: list = []
#: The highest row number plus one: the server reads a row's number of at most three digits (``forms._ROW``).
ROW_NUMBERS = 1000


@dataclasses.dataclass(eq=False)
class Field(Part):
    nests: ClassVar[bool] = False       # a field belongs to a form, never to a section

    key: str
    label: Any = None
    kind: str | None = None
    options: Any = None
    required: bool = False
    help: Any = None
    value: Any = None
    currency: Any = None
    lines: int | None = None
    accept: tuple = ()                  # a file field: the endings it takes
    max_mb: Any = None                  # a file field: the largest file, in MB
    max_files: int = 1                  # a file field: how many files
    file_check: Any = None              # a file field: check(name, head) -> None to take it, else refused
    visible_when: tuple | None = None   # (another field's key, the value or values that show this one)
    allow_new: bool = False             # a choice that keeps what the user typed when it is not an option
    max_length: int | None = None       # a text field: the most characters it takes
    on_change: Any = None               # an @ui.action run with the form's values when this field changes
    check_file: Any = None              # a file field: check_file(file, held) on each whole file -> None to take it
    draft: bool = True                  # kept in a form's draft (ui.form(draft=True)); False: never
    one_by_one: bool = False            # a file field: each file of a drop is the field's as soon as it arrived

    @property
    def searches(self) -> bool:
        """Whether the options are searched on the server: ``options=`` is a ``@ui.rows`` handler."""
        return rows.is_rows(self.options)

    def searched_id(self, handler: Any) -> str:
        """The field's id among searched fields: the handler that receives it, and its key."""
        return f"{rules.ident(handler)}|{self.key}"

    def file_id(self, handler: Any) -> str:
        """The field's id among file fields: the handler that receives it, and its key."""
        return f"{rules.ident(handler)}|{self.key}"

    @property
    def is_a(self) -> str:
        """The field's kind: as given; a field with options is a choice; else text."""
        return self.kind or ("choice" if self.options is not None else "text")

    def words(self) -> Any:
        """The label: as given, else the key with a capital (``"valid_from"`` is "Valid from")."""
        return say(self.label if self.label is not None else self.key.replace("_", " ").capitalize())

    def check(self, ctx: Build) -> None:
        """Refuse a field that is declared wrongly, naming the page and the slot."""
        kind = self.is_a
        if kind == "file":
            self._check_file(ctx)
        elif (self.accept or self.max_mb is not None or self.max_files != 1 or self.file_check is not None
              or self.check_file is not None):
            raise ctx.fail(f"field `{self.key}` has `accept=`, `max_mb=`, `max_files=` or `check=` and the kind "
                           f"`{kind}`.", "They go with a file field: `ui.field(\"statement\", kind=\"file\", "
                                         "accept=[\".pdf\"])`.")
        if self.allow_new and (kind != "choice" or self.options is None):
            raise ctx.fail(f"field `{self.key}` has `allow_new=True` and is not a choice with options.",
                           "`allow_new=True` lets the user keep what they typed in a choice: give it `options=`, and "
                           "leave `kind=` out.")
        if kind not in rules.KINDS:
            raise ctx.fail(f"field `{self.key}` has the kind `{kind}`.",
                           f"`kind=` is one of {', '.join(rules.KINDS)}.")
        if self.options is not None and kind not in _CHOICES:
            raise ctx.fail(f"field `{self.key}` has `options=` and the kind `{kind}`.",
                           "Only a choice has options: leave `kind=` out for one of them, or write "
                           "`kind=\"choices\"` for several.")
        kind_of = getattr(getattr(self.options, "fn", None), "__ui_kind__", "")
        if kind_of and kind_of != "rows":
            body = self.options.fn.__ui_fn__
            raise ctx.fail(f"field `{self.key}` got `{'.'.join(body.__qualname__.split('.')[-2:])}`, an "
                           f"`@ui.{kind_of}`, as its options.", "Options searched on the server come from a "
                           "`@ui.rows` handler: `options=OrdersState.customers`.")
        if self.searches and (rows.takes_view(self.options) or rows.takes_key(self.options)):
            given = "view" if rows.takes_view(self.options) else "key"
            raise ctx.fail(f"field `{self.key}` searches `{self.options.fn.__ui_key__}`, which takes `{given}`: a "
                           "search gives no " + ("chips or switches" if given == "view" else "row's key") + ".",
                           "Options searched on the server come from a `@ui.rows` handler taking `search` (and "
                           "`values`): `def customers(self, search): ...`.")
        if self.searches and kind == "choices":
            raise ctx.fail(f"field `{self.key}` chooses several from `{self.options.fn.__ui_key__}`, a search.",
                           "A search offers one choice: leave `kind=` out. Several are chosen from `options=` a "
                           "list or a field of the state.")
        if self.searches and self.value is not None:
            raise ctx.fail(f"field `{self.key}` is searched on the server and starts as {called(self.value)}.",
                           "A searched choice starts empty -- the server accepts only what it offered: "
                           "leave `value=` out.")
        if kind in _CHOICES and self.options is None:
            raise ctx.fail(f"field `{self.key}` is a choice without `options=`.",
                           "Give what can be chosen: `options=[\"open\", \"closed\"]`, or "
                           "`options={\"open\": \"Open\", \"closed\": \"Closed\"}` to word them.")
        if self.currency is not None and kind != "money":
            raise ctx.fail(f"field `{self.key}` has `currency=` and the kind `{kind}`.",
                           "`currency=` goes with `kind=\"money\"`.")
        if self.lines is not None and kind != "text":
            raise ctx.fail(f"field `{self.key}` has `lines=` and the kind `{kind}`.",
                           "`lines=` goes with text, the default kind: leave `kind=` out.")
        if self.max_length is not None and kind != "text":
            raise ctx.fail(f"field `{self.key}` has `max_length=` and the kind `{kind}`.",
                           "`max_length=` goes with text, the default kind: leave `kind=` out.")
        if kind == "bool" and not (self.value is None or isinstance(self.value, (bool, rx.Var))):
            raise ctx.fail(f"field `{self.key}` is a yes/no and starts as {called(self.value)}.",
                           "`value=` is `True`, `False` or a state value.")
        if kind == "choices" and not (self.value is None or isinstance(self.value, rx.Var) or (
                isinstance(self.value, (list, tuple)) and all(isinstance(one, str) for one in self.value))):
            raise ctx.fail(f"field `{self.key}` chooses several and starts as {called(self.value)}.",
                           "`value=` is a list of options, such as `value=[\"north\"]`, or a state value.")

    def _check_file(self, ctx: Build) -> None:
        """Refuse a file field declared wrongly."""
        if not self.accept:
            raise ctx.fail(f"field `{self.key}` is a file and does not say which.",
                           "Name the endings it takes: `accept=[\".pdf\"]`, or `accept=[\".csv\", \".xlsx\"]`.")
        for name, given in (("options=", self.options), ("value=", self.value), ("currency=", self.currency),
                            ("lines=", self.lines), ("allow_new=", self.allow_new or None)):
            if given is not None:
                raise ctx.fail(f"field `{self.key}` is a file and has `{name}`.",
                               f"A file field is chosen by the user, as it is: leave `{name}` out.")

    def choices(self, ctx: Build, handler: Any) -> tuple[Any, tuple | None, str]:
        """A choice's options as (RFDS takes them, the fixed values the server accepts, the state field
        holding them)."""
        given = self.options
        if isinstance(given, rx.Var):
            data = given._get_all_var_data()
            source = state_field(given)
            if source is None:              # the server would check the value against another list than is shown
                raise ctx.fail(f"field `{self.key}` takes its options from {called(given)}, worked out from a "
                               "state's values.",
                               "Taken from the state, the options are a field or a computed var of the state whose "
                               "handler receives the form -- lex-app checks the chosen value against that list, as "
                               "the browser shows it: for a list worked out from others (an `rx.cond`, an item of "
                               "a dict, a part of a list), write a computed var, "
                               "`@rx.var def open_regions(self) -> list[str]: ...`.")
            if source[0].get_full_name() != handler.state_full_name:
                raise ctx.fail(f"field `{self.key}` takes its options from another state.",
                               "The options are a fixed list, or a field of the state whose handler receives "
                               "the form: lex-app checks the chosen value against it.")
            listed = rx.Var(_js_expr=f"(({given!s}) || []).map((one) => ({{value: String(one), label: String(one)}}))",
                            _var_type=list[dict[str, str]], _var_data=data)
            return listed, None, source[1]
        pairs = list(given.items()) if isinstance(given, dict) else [(one, None) for one in (given or ())]
        values = [value for value, _ in pairs]
        own = all((isinstance(value, str) and value) or (isinstance(value, int) and not isinstance(value, bool))
                  for value in values)
        if not pairs or isinstance(given, str) or not own or len({str(value) for value in values}) != len(values):
            raise ctx.fail(f"field `{self.key}` got {called(given)} as its options.",
                           "Give a list of texts or whole numbers, each once: `options=[\"open\", \"closed\"]`, "
                           "or `options={\"open\": \"Open\", \"closed\": \"Closed\"}` to word them. The handler "
                           "receives the option itself: `options=[2024, 2025]` gives an int.")
        return ([{"value": str(value), "label": str(value) if label is None else say(label)} for value, label in pairs],
                tuple(values), "")

    def when(self) -> tuple:
        """``visible_when=`` as the server compares it: (the other key, the values that show this field, as
        text)."""
        if self.visible_when is None:
            return ()
        other, wanted = self.visible_when
        listed = wanted if isinstance(wanted, (list, tuple, set, frozenset)) else [wanted]
        return (other, tuple(("true" if one else "false") if isinstance(one, bool) else str(one) for one in listed))

    def expect(self, ctx: Build, handler: Any, space: str = "") -> rules.Expect:
        """The field as the server checks it. ``space``: the workspace a file field's files go to (the
        form's)."""
        if self.is_a == "file":
            from lex.lex_app.reflex.ui import uploads

            limit: tuple = ()
            if isinstance(self.max_mb, tuple):      # the limit follows a value the server holds (G61), to a ceiling
                source = state_field(self.max_mb[0])
                if source is None or source[0].get_full_name() != handler.state_full_name:
                    raise ctx.fail(f"file field `{self.key}` takes its `max_mb=` from {called(self.max_mb[0])}.",
                                   "A limit that follows a value is a field of the state whose handler receives "
                                   "the form (`max_mb=State.limit_mb`): the server reads it there.")
                limit = (source[0].get_full_name(), source[1])
                mb = float(self.max_mb[1])          # the area and the drop zone are sized for the ceiling
            else:
                mb = float(self.max_mb if self.max_mb is not None else uploads.DEFAULT_MB)
            found = uploads.FileField(
                ident=self.file_id(handler), invalid=f"{runs.key_of(handler)}|{self.key}", accept=tuple(self.accept),
                max_bytes=int(mb * 1_000_000), max_files=int(self.max_files), check=self.file_check,
                space=space or uploads.forms_space(mb * int(self.max_files), self.file_id(handler)).name,
                requires=handler.fn.__ui_options__.get("requires"), check_file=self.check_file, limit=limit,
                one_by_one=self.one_by_one)
            if uploads.declare(found, ctx.route):
                raise ctx.fail(f"file field `{self.key}` of `{runs.key_of(handler)}` takes other files elsewhere.",
                               "A handler receives one set of fields: give this form or button a handler of its own.")
            return rules.Expect(self.key, "file", bool(self.required), files=found.ident, many=self.max_files > 1,
                                when=self.when(), options_field=limit[1] if limit else "")
        if self.searches:
            ident = self.searched_id(handler)
            other = rules.searched(ident, self.options, f"{runs.key_of(handler)}|{self.key}", rules.ident(handler))
            if other:
                raise ctx.fail(f"field `{self.key}` of `{runs.key_of(handler)}` searches "
                               f"`{self.options.fn.__ui_key__}`; elsewhere it searches `{other}`.",
                               "A handler receives one set of fields: give this form or button a handler of its own.")
            return rules.Expect(self.key, "choice", bool(self.required), search=ident, when=self.when(),
                                new=self.allow_new)
        fixed, field = self.choices(ctx, handler)[1:] if self.is_a in _CHOICES else (None, "")
        return rules.Expect(self.key, self.is_a, bool(self.required), fixed, field, when=self.when(),
                            new=self.allow_new, most=int(self.max_length or 0))

    def _start(self) -> Any:
        """The value the field starts with, as its input takes it."""
        value = self.value
        if self.is_a == "choices":
            return value.to(list[str]) if isinstance(value, rx.Var) else [str(one) for one in value or ()]
        if isinstance(value, rx.Var):
            if self.is_a == "datetime":
                return wall_time(value)
            return value if self.is_a == "bool" else value.to(str)
        if self.is_a == "bool":
            return bool(value)
        if value is None:
            return ""
        if isinstance(value, datetime.datetime):
            # Shown as the app's wall time, to the minute, as the server reads it back: sent unchanged, the same instant.
            moment = value.astimezone(rules._zone()) if value.tzinfo is not None else value
            return moment.date().isoformat() if self.is_a == "date" else moment.strftime("%Y-%m-%dT%H:%M")
        if isinstance(value, datetime.date):
            return value.isoformat()
        return str(value)

    def _carried(self) -> Any:
        """A datetime field's start value as the server reads it back exactly (ISO, with its offset), or ``None``."""
        value = self.value
        if isinstance(value, rx.Var):
            return rx.cond(value, value.to(str), "")
        if isinstance(value, datetime.datetime):
            return value.isoformat()
        return None

    def control(self, ctx: Build, handler: Any, resets: list | None = None, held: dict | None = None,
                live: "Live | None" = None) -> rx.Component:
        """RFDS's input for the field's kind, with its label, its help and the server's message.

        ``resets`` collects the events that put the field back to its start value (a dialog opening again).
        ``held`` collects, by key, the value the browser holds while the user edits (a choice's, a box's): the
        fields after it read it (``visible_when=``, a search narrowed by the form's values). ``live``: the form is
        live (:class:`Live`): a change of the field is counted, and a field starting from a state value follows it.
        """
        import rfds

        from lex.lex_app.reflex.ui.state import State

        kind, start = self.is_a, self._start()
        drafting = _DRAFTING[-1] if _DRAFTING else ""
        kept_in_draft = bool(drafting) and self.draft and kind != "file" and not self.searches
        if kept_in_draft:       # a form with draft=True: the draft's value once the browser holds one (G60)
            from lex.lex_app.reflex.ui import drafts

            start = drafts.started(drafting, self.key, start,
                                   "bool" if kind == "bool" else "list" if kind == "choices" else "text")
        if _ROWS_LOOP:          # a row number used again after a Remove starts as a new row, never as the removed one
            start = _ROWS_LOOP[-1].fresh(self.key, start)
        follows = live is not None and isinstance(self.value, rx.Var)
        common: dict[str, Any] = {
            "name": self.key, "label": self.words(), "required": bool(self.required),
            "hint": say(self.help) if self.help is not None else None,
            "error": State.ui_invalid.get(f"{runs.key_of(handler)}|{self.key}", ""),
        }
        if kind == "text" and self.lines is not None:
            # A text area is as wide as the form: a note or a pasted list needs the room.
            counted = {"max_length": self.max_length, "show_count": True} if self.max_length else {}
            return self._kept(rfds.textarea(default_value=start, rows=self.lines, width="full", **counted, **common),
                              start, follows)
        if kind == "text":
            if self.max_length:
                return self._kept(self._counted(handler, start, common), start, follows)
            return self._kept(rfds.text_input(default_value=start, **common), start, follows)
        if kind == "email":         # the browser's e-mail keyboard and its saved addresses; the server checks the shape
            return self._kept(rfds.text_input(default_value=start, type="email", input_mode="email",
                                              autocomplete="email", **common), start, follows)
        if kind == "number":
            return self._kept(rfds.number_input(default_value=start, digits=6, **common), start, follows)
        if kind == "year":
            return self._kept(rfds.text_input(default_value=start, input_mode="numeric", max_length=4, width="xs",
                                              **common), start, follows)
        if kind == "datetime":
            # RFDS 1.0.0 has no input for a day with a time: the browser's own, in RFDS's field frame.
            shown = rx.input(type="datetime-local", name=self.key, default_value=start)
            carried = self._carried()
            if carried is None:
                return self._kept(rfds.field(shown, **common), start, follows)
            # The start itself goes beside what is shown (to the minute): sent back unchanged, the server takes it,
            # with its seconds and, in the hour a clock change repeats, the right one of the two (forms._unchanged).
            return self._kept(rfds.field(rx.fragment(shown, rx.el.input(
                type="hidden", name=f"{self.key}{rules.CARRIED}", value=carried)), **common), start, follows)
        if kind == "file":
            return self._file(handler, common, resets, live)
        if self.searches:
            return self._searched(handler, common, resets, held, live)
        # The other inputs are RFDS's controlled ones. Their value is kept in the browser (a client
        # state) until the form is sent: nothing reaches the server while the user types.
        value_of = held
        # A row of a repeat is drawn once for all its rows (G80): its value is that row's in the repeat's one store.
        held = _ROWS_LOOP[-1].held(start) if _ROWS_LOOP else held_in_browser("lexField", start)
        if resets is not None:
            resets.append(held.set_value(start))
        if value_of is not None and kind in _HELD_KINDS:
            value_of[self.key] = held.value
        changed = live.setter(held) if live is not None else held.set_value
        control = self._held_control(ctx, handler, kind, held, changed, common)
        if _ROWS_LOOP:
            # A row's value starts over from its start (a draft's, the state value it follows) when its repeat's
            # stores are emptied: the repeat does that for all its rows, as a row's own mount would stand outside
            # the browser's loop.
            return control
        if kept_in_draft:       # drawn again from a draft: the browser's value starts over from it
            control = rx.el.div(control, on_mount=held.set_value(start), style={"display": "contents"},
                                custom_attrs={"data-lex-drafted": self.key})
        if not follows:
            return control
        # Live: when a handler changes the state value the field starts from, the field shows it.
        key = rx.Var(_js_expr=f"JSON.stringify({start} ?? null)", _var_type=str, _var_data=start._get_all_var_data())
        return rx.fragment(control, rx.el.span(key=key, on_mount=held.set_value(start), hidden=True,
                                               custom_attrs={"data-lex-follows": self.key}))

    def _held_control(self, ctx: Build, handler: Any, kind: str, held: Any, changed: Any, common: dict) -> Any:
        """The controlled RFDS input of a kind the browser holds the value of; ``changed`` takes each new value."""
        import rfds

        if kind == "money":
            from lex.lex_app.reflex.design import format_settings

            return rfds.money_input(value=held.value, on_change=changed, allow_negative=True,
                                    currency=self.currency or format_settings()["base_currency"], **common)
        if kind == "percent":
            return rfds.percent_input(value=held.value, on_change=changed, **common)
        if kind == "date":
            return rfds.date_input(value=held.value, on_change=changed, width="sm", **common)
        if kind == "bool":
            return rfds.checkbox(checked=held.value, on_change=changed, **common)
        options = self.choices(ctx, handler)[0]
        if self.allow_new:          # RFDS's combobox offers what was typed ("Use ...") beside the options
            return rfds.combobox(options=options, value=held.value, on_change=changed, allow_custom=True, **common)
        short = isinstance(options, list) and len(options) <= DROPDOWN_OPTIONS
        if kind == "choices":
            # RFDS: a checkbox group for several of a short list, its multi-select above 12 options.
            pick = rfds.checkbox_group if short else rfds.multi_select
            # RFDS's multi-select has no way to empty it at once; the value is the browser's, so a
            # "Clear" beside it empties it there, shown while something is chosen.
            clear = rfds.button(say("Clear"), intent="tertiary", size="sm", on_click=held.set_value([]),
                                custom_attrs={"data-lex-clear": self.key})
            return rx.fragment(pick(options=options, value=held.value, on_change=changed, **common),
                               rx.cond(held.value.to(list).length() > 0, clear))
        if short:
            return rfds.select(options=options, value=held.value, on_change=changed, **common)
        return rfds.combobox(options=options, value=held.value, on_change=changed, **common)

    def _kept(self, control: rx.Component, start: Any, follows: bool) -> rx.Component:
        """An input the browser keeps (typed into), as drawn; in a live form, starting from a state value, it is
        mounted anew -- with that value -- whenever a handler changes it."""
        if not follows:
            return control
        key = rx.Var(_js_expr=f"String({start} ?? '')", _var_type=str, _var_data=start._get_all_var_data())
        return rx.el.div(control, key=key, style={"display": "contents"}, custom_attrs={"data-lex-follows": self.key})

    def _counted(self, handler: Any, start: Any, common: dict) -> rx.Component:
        """A one-line text input that stops at ``max_length`` characters and counts them as they are typed, with
        RFDS's counter (the one ``rfds.textarea(show_count=True)`` draws) under it."""
        import rfds
        from rfds._vendor.wrappers.day_picker import form_js_var
        from rfds.components.inputs._shared import js_handler, js_str

        most = int(self.max_length or 0)
        count_id = f"lex-count-{slug(f'{runs.key_of(handler)}-{self.key}')}"
        counting = js_handler(f"((e) => rfdsCountChars(e.target, {js_str(count_id)}, {most}))",
                              form_js_var("rfdsCountChars", "rfdsCountChars"))
        if isinstance(start, rx.Var):           # a state value may hold None: counted as no characters
            initial = rx.Var(_js_expr=f"String(({start}) ?? '').length", _var_type=int,
                             _var_data=start._get_all_var_data())
        else:
            initial = len(str(start or ""))
        return rx.fragment(
            rfds.text_input(default_value=start, max_length=most, custom_attrs={"onInput": counting}, **common),
            rx.el.p(initial, f" / {most}", id=count_id, class_name="rfds-field-count",
                    custom_attrs={"data-slot": "rfds-field-count"}))

    def _searched(self, handler: Any, common: dict, resets: list | None, held: dict | None = None,
                  live: "Live | None" = None) -> rx.Component:
        """RFDS's combobox in its server-search mode, over the matches the server keeps for this field.

        The combobox shows and sends what it holds as its value. Here it holds the chosen match's
        label, under a name the server ignores; the id is held beside it and sent under the
        field's key. The first page of matches is asked for when the field appears.

        A rows handler that takes ``values`` gets the values the browser holds for the fields before this one
        (``held``): each search sends them, and when one of them changes the field empties and searches again.
        With ``allow_new=True`` what the user typed may be kept: ``<key>__new`` says it is the user's own.
        """
        import rfds

        from lex.lex_app.reflex.ui.state import State

        ident = self.searched_id(handler)
        matches = State.ui_matches.get(ident, [])
        chosen, words = held_in_browser("lexField", ""), held_in_browser("lexWords", "")
        fresh = held_in_browser("lexNew", False) if self.allow_new else None
        if resets is not None:
            resets.extend([chosen.set_value(""), words.set_value("")])
            if fresh is not None:
                resets.append(fresh.set_value(False))
        if held is not None:
            held[self.key] = chosen.value
        narrowed = rows.takes_values(self.options)
        values = rx.Var.create(dict(held or {})) if narrowed else None

        def ask(text: Any) -> Any:
            return State.ui_search(ident, text, values) if narrowed else State.ui_search(ident, text)

        def pick(value: rx.Var) -> list:
            found = f"(({matches}) || []).find((one) => one.value === {value})"
            data = rx.vars.VarData.merge(matches._get_all_var_data(), value._get_all_var_data())
            label = rx.Var(_js_expr=f"({found}?.label ?? {value})", _var_type=str, _var_data=data)
            picked = [chosen.set_value(value), words.set_value(label)]
            if live is not None:
                picked.append(live.bumped())
            if fresh is not None:
                picked.append(fresh.set_value(rx.Var(_js_expr=f"({found} === undefined)", _var_type=bool,
                                                     _var_data=data)))
            return picked

        box = rfds.combobox(options=matches, on_search=ask, value=words.value, on_change=pick,
                            allow_custom=self.allow_new, **{**common, "name": f"{self.key}__shown"})
        grouped(box)
        said = State.ui_matches_said.get(ident, "").to(str)
        parts: list = [box, rx.el.input(type="hidden", name=self.key, value=chosen.value),
                       rx.cond(said != "", rx.el.p(said, class_name="rfds-field-hint lex-choice-said",
                                                   custom_attrs={"aria-live": "polite", "data-lex-choice-said": ""}))]
        if fresh is not None:
            parts.append(rx.el.input(type="hidden", name=f"{self.key}__new",
                                     value=rx.cond(fresh.value, "true", "")))
        if narrowed:
            # Keyed by the values it narrows by: a change mounts it anew, which empties the field and searches.
            again = [chosen.set_value(""), words.set_value(""), ask("")]
            key = rx.Var(_js_expr=f"JSON.stringify({values})", _var_type=str, _var_data=values._get_all_var_data())
            parts.append(rx.el.span(key=key, on_mount=again, hidden=True))
            return rx.fragment(*parts)
        return rx.fragment(*parts, on_mount=ask(""))

    def _file(self, handler: Any, common: dict, resets: list | None, live: "Live | None" = None) -> rx.Component:
        """RFDS's drop zone, sending what is dropped to the server in chunks (Reflex's chunked upload), with a
        progress bar while it goes and the files the field holds, each with Remove.

        The browser names only the field's id and the visit; the server stages the files in the field's area.
        """
        import rfds

        from lex.lex_app.reflex.ui import uploads
        from lex.lex_app.reflex.ui.state import State

        ident = self.file_id(handler)
        field = uploads._FIELDS[ident]
        upload_id = f"lex-upload-{slug(ident)}"
        progress = held_in_browser("lexUpload", -1)
        if resets is not None:
            resets.append(progress.set_value(-1))
        sending = rx.upload_files_chunk(upload_id=upload_id,
                                        on_upload_progress=lambda moved: progress.set_value(moved["progress"]))
        drop = State.ui_upload(sending, ident, State.ui_visit)
        busy = runs.running(handler)            # the handler reads the files: the field waits until it ends
        zone = rfds.file_upload(upload_id=upload_id, accept=uploads.accept_map(field.accept),
                                max_size=field.max_bytes, max_files=field.max_files, on_drop=drop,
                                show_progress=False, mode=rx.cond(busy, "disabled", "edit"),
                                width="full", **common)     # a drop zone is as wide as the form, its words on one line
        # A limit that follows a state value says the value (G61); RFDS's zone checks only the ceiling.
        size = self.max_mb[0].to(str) if field.limit else None
        if field.max_files == 1:
            one_file(zone, field.max_bytes, size)
        elif size is not None:
            limits_said(zone, say("Up to {count} files, {size} MB each", count=str(field.max_files), size=size))
        fraction = progress.value.to(float)
        percent = rx.Var(_js_expr=f"Math.round(Number({progress.value}) * 100)", _var_type=int,
                         _var_data=progress.value._get_all_var_data())
        bar = rx.cond((fraction >= 0) & (fraction < 1), rfds.progress_bar(percent, label=say("Uploading")))
        files = State.ui_uploads.get(ident, []).to(list[dict[str, str]])
        listed = rx.el.ul(rx.foreach(files, lambda one: rx.el.li(rfds.cluster(
            rx.text(one["name"]), rx.text(one["size"], class_name="rfds-field-hint"),
            rfds.button(say("Remove"), intent="tertiary", size="sm", disabled=busy,
                        on_click=State.ui_upload_remove(ident, one["id"]),
                        custom_attrs={"data-lex-remove": one["id"],
                                      "aria-label": say("Remove {file}", file=one["name"])})))),
            custom_attrs={"data-lex-files": ident, "aria-label": say("Files")})
        # The files held, as ids, in the form: a drop or a Remove changes what the form holds (the guard sees it).
        ids = rx.Var(_js_expr=f"(({files}) || []).map((one) => one.id).join(' ')", _var_type=str,
                     _var_data=files._get_all_var_data())
        parts = [zone, bar, listed, rx.el.input(type="hidden", name=f"{self.key}__files", value=ids)]
        if live is not None:        # a drop the server took, or a Remove, is a change of the form
            parts.append(rx.el.span(key=ids, on_mount=live.bumped(), hidden=True,
                                    custom_attrs={"data-lex-dropped": self.key}))
        return rx.fragment(*parts)

    def _render(self, ctx: Build) -> rx.Component:
        raise ctx.fail(f"field `{self.key}` stands outside a form.",
                       "A field goes in `ui.form(fields=[...])`, a `ui.step(..., fields=[...])` or a button's `ask=[...]`.")


def grouped(box: rx.Component) -> rx.Component:
    """A searched choice's options under their groups' headings (G72): before the first option of each group the
    server marked (``"heading"``), a heading line -- hidden from screen readers, which read the group on each option
    instead (RFDS's ``rfds-sr-only``). RFDS's server-searched combobox draws its options with one foreach; it is
    found and drawn again around RFDS's own option."""
    from reflex_components_core.core.foreach import Foreach

    from lex.lex_app.reflex.ui.pages import tree

    def again(node: Any) -> Any:
        option = node.render_fn

        def render(match: rx.Var) -> rx.Component:
            def text(name: str) -> rx.Var:          # a match carries only what its row gives: '' otherwise
                found = match[name]
                return rx.Var(_js_expr=f"(({found}) ?? '')", _var_type=str, _var_data=found._get_all_var_data())

            heading, group = text("heading"), text("group")
            drawn = option(match)
            drawn.custom_attrs = {**(drawn.custom_attrs or {}), "data-lex-choice": ""}     # its note a second line
            drawn.children.append(rx.cond(group != "", rx.el.span(", ", group, class_name="rfds-sr-only")))
            return rx.fragment(rx.cond(heading != "", rx.el.div(heading, class_name="lex-choice-heading",
                                                                custom_attrs={"aria-hidden": "true"})), drawn)

        return Foreach.create(node.iterable, render)

    tree.replace(box, lambda node: isinstance(node, Foreach), again, what="a searched choice's options")
    return box


def limits_said(zone: rx.Component, words: Any) -> rx.Component:
    """RFDS's drop zone with its limits line (its last hint) saying ``words``."""
    from lex.lex_app.reflex.ui.pages import tree

    def worded(node: Any) -> Any:
        spans = [child for child in node.children if type(child).__name__ == "Span"]
        if not spans or "rfds-field-hint" not in tree.classes(spans[-1]):
            raise RuntimeError("lex.ui: RFDS's drop zone is not built as lex.ui reads it (its limits). lex.ui must be "
                               "updated for this version of RFDS.")
        spans[-1].children = [rx.fragment(words)]
        return node

    tree.replace(zone, tree.has_class("rfds-upload-zone"), worded, what="a drop zone's limits")
    return zone


def one_file(zone: rx.Component, max_bytes: int, size: Any = None) -> rx.Component:
    """RFDS's drop zone worded for a field that takes one file (batch S, S12): "Drag a file here or choose one",
    "Choose a file", "One file, up to 5 MB" -- RFDS words every zone for several ("choose files ... 5 MB each").
    ``size``: the limit in MB as a state value says it (a limit that follows one, G61)."""
    from lex.lex_app.reflex.ui.pages import tree

    size = f"{max_bytes / 1_000_000:g}" if size is None else size

    def chosen(node: Any) -> Any:
        node.children = [*node.children[:-1], rx.fragment(say("Choose a file"))]
        return node

    def worded(node: Any) -> Any:
        # RFDS's zone: [its icon, <span> the words, the choose button, <span class="rfds-field-hint"> the limits].
        spans = [child for child in node.children if type(child).__name__ == "Span"]
        if len(spans) < 2 or "rfds-field-hint" not in tree.classes(spans[-1]):
            raise RuntimeError("lex.ui: RFDS's drop zone is not built as lex.ui reads it (its words and its limits). "
                               "lex.ui must be updated for this version of RFDS.")
        spans[0].children = [rx.fragment(say("Drag a file here or choose one"))]
        spans[-1].children = [rx.fragment(say("One file, up to {size} MB", size=size))]
        tree.replace(node, tree.has_class("rfds-button"), chosen, what="a drop zone's choose button")
        return node

    tree.replace(zone, tree.has_class("rfds-upload-zone"), worded, what="a drop zone's words")
    return zone


#: The browser's side of :func:`wall_time`: Reflex sends a ``datetime`` state value as ``str(value)``
#: ("2026-11-30 10:00:00+00:00", or naive "2026-11-30 10:00:00.123456"), which a ``datetime-local`` input drops.
#: Without an offset it is the app's wall time already; with one it is that instant in the app's zone. Anything
#: else is shown as nothing.
_WALL_TIME = """(function lexWallTime(given, zone) {
  const m = String(given ?? "").match(/^(\\d{4}-\\d{2}-\\d{2})[T ](\\d{2}:\\d{2})(?::(\\d{2})(?:\\.\\d+)?)?(Z|[+-]\\d{2}:?\\d{2})?$/);
  if (!m) return "";
  if (!m[4]) return m[1] + "T" + m[2];
  const offset = m[4] === "Z" || m[4].includes(":") ? m[4] : m[4].slice(0, 3) + ":" + m[4].slice(3);
  const at = new Date(m[1] + "T" + m[2] + ":" + (m[3] || "00") + offset);
  if (isNaN(at.getTime())) return "";
  try {
    const parts = {};
    for (const part of new Intl.DateTimeFormat("en-CA", {timeZone: zone, hourCycle: "h23", year: "numeric",
        month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit"}).formatToParts(at)) {
      parts[part.type] = part.value;
    }
    return parts.year + "-" + parts.month + "-" + parts.day + "T" + parts.hour + ":" + parts.minute;
  } catch (failed) {
    return "";
  }
})"""


def wall_time(value: rx.Var) -> rx.Var:
    """A ``datetime`` state value as a ``datetime-local`` input shows it: the app's wall time to the minute
    (``YYYY-MM-DDTHH:MM``), worked out in the browser -- the zone the server reads the sent value back in
    (:func:`lex.lex_app.reflex.ui.forms.zone_name`). The field also carries the value itself
    (:meth:`Field._carried`), so a form sent back unchanged arrives with exactly that value."""
    import json

    return rx.Var(_js_expr=f"{_WALL_TIME}({value}, {json.dumps(rules.zone_name())})", _var_type=str,
                  _var_data=value._get_all_var_data())


def field(key: str, *, label: Any = None, kind: str | None = None, options: Any = None, required: bool = False,
          help: Any = None, value: Any = None, currency: Any = None,  # noqa: A002 - the design's word
          lines: int | None = None, accept: Any = None, max_mb: Any = None, max_files: int = 1, check: Any = None,
          visible_when: Any = None, allow_new: bool = False, max_length: int | None = None,
          on_change: Any = None, check_file: Any = None, draft: bool = True, one_by_one: bool = False) -> Field:
    """One input of a form. The handler finds what was entered under ``key``: ``values["name"]``.

    ``kind`` says what the value is, and with it what the handler receives:

    =============  ==========================================  ==========================
    ``text``       a line of text (the default), or several    ``str``, ``""`` when empty
                   with ``lines=``
    ``number``     a number                                    ``int``, or ``Decimal`` with decimals
    ``money``      an amount, in ``currency=`` (a code such    ``Decimal``
                   as ``"EUR"``; else the home currency)
    ``percent``    a percentage: 5.25 % arrives as 0.0525      ``Decimal``
    ``date``       a day                                       ``datetime.date``
    ``datetime``   a day and a time, in the app's time zone    ``datetime.datetime``
    ``year``       four digits                                 ``int``
    ``email``      an e-mail address (its shape checked; the   ``str``, ``""`` when empty
                   browser's e-mail keyboard and autocomplete)
    ``bool``       a box to tick                               ``bool``
    ``choice``     one of ``options=``                         the option itself (``str``,
                                                               ``int``, a row's ``id``)
    ``choices``    several of ``options=``: boxes to tick,     a ``list`` of them, in the
                   or a list to pick from above 12 options     order of the options
    =============  ==========================================  ==========================

    Nothing entered arrives as ``None`` (``""`` for text, ``False`` for a box, ``[]`` for
    several). ``options=`` is a list of texts or whole numbers, a dict of value to wording, or a
    field of the handler's own state; a field with options is a choice, and ``kind="choices"``
    lets the user choose several of them. The handler receives each option's own value, whatever
    the browser showed: ``options=[2024, 2025]`` gives an ``int``, as does ``{1: "Q1"}``. A state
    field that holds nothing yet (``None``: not loaded, or the load refused) offers nothing, so
    every value is refused -- except with ``allow_new=True``, where what was typed is the user's own.

    A number, an amount and a percent take at most 30 digits before the point and 12 after it,
    written plainly: no exponent (``1e3``), no ``_``, no other script's digits -- anything else is
    "Enter a number, such as 1250.50." at the field, at once. A year is four digits from 0001; a
    date is ``YYYY-MM-DD``. A date and time is read as the app's wall time (``LEX_TIME_ZONE``), and
    a fixed or state ``value=`` is shown in that zone, to the minute; the field carries the value
    itself beside it, so a form sent back unchanged arrives with exactly that value (seconds, and the
    right one of a repeated autumn hour, kept). A time sent with an offset is that instant in the zone.

    One among thousands, or among names that must not all reach the browser, is searched on the
    server: ``options=`` names a ``@ui.rows`` handler, whose rows give ``id`` (what the handler
    receives, of its own type: a number stays a number) and ``label`` (the words the user reads)::

        @ui.rows
        def customers(self, search):
            return [{"id": c.id, "label": c.name} for c in find_customers(self.user, search)]

        ui.field("customer", options=OrdersState.customers, required=True)

    The user types; the rows handler runs as the user and the browser gets a page of matches,
    id and label only. A rows handler without ``search`` returns every row, and lex-app matches
    the typed words against the labels. The first page is there when the field opens. The value
    sent back must be one this browser tab was offered, else it is refused at the field. A
    searched choice starts empty (no ``value=``) and chooses one (not ``kind="choices"``).

    ``label`` defaults to the key with a capital; ``help`` is a sentence under it; ``value`` is
    what the field starts with (a value -- a list for several -- or a state value the page's
    load filled). ``required=True`` (for several: at least one) and the
    kind are checked before the handler runs, and the message is shown at the field.

    ``lines=6`` makes a text field several lines high, for notes, a comment or a pasted list:
    ``ui.field("notes", lines=6)``. The handler still gets a ``str``, with its line breaks, trimmed
    at the ends (``values["codes"].splitlines()`` for a list). It goes with text only.

    ``kind="file"`` takes files: ``ui.field("statement", kind="file", accept=[".pdf"], max_mb=20,
    check=is_pdf)``. RFDS's drop zone sends the file to the server in chunks as soon as it is
    dropped, with a progress bar; lex-app keeps it in a ``ui.workspace`` area of the tab and the
    person (the form's ``workspace=``, else lex-app's own area for forms), never in Reflex's public
    upload folder, and lists it under the field with Remove. ``accept=`` (the endings it takes) is
    required; ``max_mb=`` (10 by default) and ``max_files=`` (1; up to 500) are its limits;
    ``check(name, head)`` receives the file's name and its first 8 KB and returns ``None`` to take
    it; a sentence, or a ``ui.Refuse`` returned or raised, refuses it. The handler receives a
    ``ui.StagedFile`` (``None`` when none), a list with ``max_files=`` above 1. A new visit drops
    what the field holds; a successful submit empties it. ``ui.preview(State.file)`` shows a
    staged PDF or image in the page.

    ``max_mb=State.limit_mb`` makes the limit follow a value the server holds -- a field of the
    receiving handler's state, which another field's ``on_change=`` sets -- read on the server when a
    drop starts and again when the form is sent (a file larger than the limit then is refused at the
    field), at most a ceiling: 200 MB, or the one given as ``max_mb=(State.limit_mb, 20)``, which also
    sizes the field's area. ``check_file(file, held)`` runs once a whole file has arrived (the size
    limit stops a larger one before more is read): ``file`` is the ``ui.StagedFile``, with
    ``.sha256`` worked out as its bytes arrived, and ``held`` the files the field holds already (this
    drop's earlier ones included); it returns ``None`` to take it, a sentence or a ``ui.Refuse`` to
    refuse the drop -- a duplicate by content: ``"Already added." if file.sha256 in {one.sha256 for
    one in held} else None``. It may read the file (``file.open()``, in parts); it runs in a thread.
    ``one_by_one=True`` (with ``max_files=`` above 1) makes each file of a drop the field's as soon as
    it has arrived -- listed at once, and a field's ``on_change=`` runs with the files held so far
    while the next one arrives (a job started there reads one while more come) -- instead of the drop
    as a whole; a later file's problem refuses that file and the ones after it (the drop stops there).

    ``draft=False`` keeps the field out of a form's draft (``ui.form(draft=True)``): for anything as
    sensitive as a ``ui.private`` value, such as a one-time code.

    ``visible_when=("reason", "other")`` shows the field only while the field ``reason`` (an earlier
    choice or box) has that value -- or one of a list of values; hidden, its value arrives empty and
    ``required=`` is not asked. A searched choice's ``@ui.rows`` handler may take ``values``: what
    the earlier choices and boxes hold now, so one choice narrows another.

    ``allow_new=True`` on a choice lets the user keep what they typed when it is not an option: the
    handler receives ``{"value": ..., "new": True}`` for it, ``{"value": option, "new": False}``
    for an option.

    ``max_length=280`` on a text field (one line or ``lines=``): the browser stops at 280 characters and
    counts them under the field as they are typed; the server refuses a longer value at the field ("At
    most 280 characters."), counting the trimmed text as the browser does (a line break is one).

    ``on_change=State.region_changed`` runs that ``@ui.action`` when this field's value changes, 300 ms
    after the person's last change: ``def region_changed(self, values)``. The browser sends the whole
    form; the server works out which fields changed and runs their handlers, with every value read by
    its field's rules -- a value that does not pass (yet) arrives empty -- and nothing marked (no
    message at a field, no result, the form not sent). The handler may set state values: options taken
    from a state field follow at once, and in such a form a field whose ``value=`` is a state value
    shows it again whenever a handler changes it. On a file field it runs once the server took a drop,
    with the staged files in ``values``. In a ``ui.dialog`` it takes the values the dialog holds before
    ``values``, as the dialog's submit does (``def fund_changed(self, pk, values)``), and runs while that
    dialog is open. On a field of a ``ui.repeat`` row it takes the row's place in ``values[repeat]`` first
    (``def item_changed(self, row, values)``) and runs for each row whose field changed (not in a dialog).
    A refusal is a toast. Use it for a choice that loads what
    another field offers, a value proposed from another, a file read as it arrives; for a check that
    only matters when the form is sent, check in the submit. The way out: RFDS's inputs in a
    ``ui.custom_block`` with an ``@ui.custom`` handler of your own.
    """
    if not isinstance(key, str) or not key.isidentifier() or key.startswith("_"):
        raise TypeError(f"ui.field() takes the key first, the name the handler finds the value under: "
                        f"`ui.field(\"name\")`; got {key!r}")
    if not isinstance(required, bool):
        raise TypeError(f"ui.field({key!r}, required=) is True or False; got {required!r}")
    if lines is not None and (not isinstance(lines, int) or isinstance(lines, bool) or lines < 2):
        raise TypeError(f"ui.field({key!r}, lines=) is how many lines the field shows, 2 or more; got {lines!r}. "
                        "A field of one line is the default: leave `lines=` out.")
    endings: tuple = ()
    if accept is not None:
        given = [accept] if isinstance(accept, str) else accept
        if not isinstance(given, (list, tuple)) or not given or not all(
                isinstance(one, str) and one.strip(".").strip() and "/" not in one for one in given):
            raise TypeError(f"ui.field({key!r}, accept=) is the endings the file field takes: accept=[\".pdf\"]; "
                            f"got {accept!r}")
        endings = tuple(dict.fromkeys("." + one.strip().lower().lstrip(".") for one in given))
    if isinstance(max_mb, rx.Var):
        from lex.lex_app.reflex.ui import uploads

        max_mb = (max_mb, uploads.FOLLOWING_MB)
    if isinstance(max_mb, tuple) and not (
            len(max_mb) == 2 and isinstance(max_mb[0], rx.Var) and not isinstance(max_mb[1], bool)
            and isinstance(max_mb[1], (int, float)) and 0 < max_mb[1] < float("inf")):
        raise TypeError(f"ui.field({key!r}, max_mb=) follows a state value with a ceiling as (State.limit_mb, 20): the "
                        f"value, then the most it may say in MB; got {max_mb!r}")
    if max_mb is not None and not isinstance(max_mb, tuple) and (
            isinstance(max_mb, bool) or not isinstance(max_mb, (int, float)) or max_mb <= 0):
        raise TypeError(f"ui.field({key!r}, max_mb=) is the largest file in MB, a number above 0, or a field of the "
                        f"receiving handler's state holding it (max_mb=State.limit_mb); got {max_mb!r}")
    if check_file is not None and (not callable(check_file) or not _takes_two(check_file)):
        raise TypeError(f"ui.field({key!r}, check_file=) is a function check_file(file, held) that returns a sentence "
                        f"to refuse the whole file, or None; got {check_file!r}")
    if not isinstance(draft, bool):
        raise TypeError(f"ui.field({key!r}, draft=) is True or False; got {draft!r}")
    if not isinstance(one_by_one, bool):
        raise TypeError(f"ui.field({key!r}, one_by_one=) is True or False; got {one_by_one!r}")
    if one_by_one and (kind != "file" or max_files < 2):
        raise TypeError(f"ui.field({key!r}, one_by_one=True) hands each file of a drop on as it arrives: it goes with "
                        f"kind=\"file\" and max_files= above 1")
    if isinstance(max_files, bool) or not isinstance(max_files, int) or not 1 <= max_files <= MOST_FILES:
        raise TypeError(f"ui.field({key!r}, max_files=) is how many files the field takes, 1 to {MOST_FILES}; "
                        f"got {max_files!r}")
    if check is not None and (not callable(check) or not _takes_two(check)):
        raise TypeError(f"ui.field({key!r}, check=) is a function check(name, head) that returns a sentence to "
                        f"refuse the file, or None; got {check!r}")
    if visible_when is not None and not (isinstance(visible_when, tuple) and len(visible_when) == 2
                                         and isinstance(visible_when[0], str) and visible_when[0] != key):
        raise TypeError(f"ui.field({key!r}, visible_when=) is (another field's key, its value), such as "
                        f"visible_when=(\"reason\", \"other\"), or a list of values; got {visible_when!r}")
    if not isinstance(allow_new, bool):
        raise TypeError(f"ui.field({key!r}, allow_new=) is True or False; got {allow_new!r}")
    if max_length is not None and (isinstance(max_length, bool) or not isinstance(max_length, int)
                                   or not 1 <= max_length <= MOST_LENGTH):
        raise TypeError(f"ui.field({key!r}, max_length=) is the most characters the text takes, 1 to "
                        f"{MOST_LENGTH:,}; got {max_length!r}")
    if max_length is not None and (kind not in (None, "text") or options is not None):
        raise TypeError(f"ui.field({key!r}, max_length=) goes with a text field: leave kind= and options= out")
    if on_change is not None and getattr(getattr(on_change, "fn", None), "__ui_kind__", "") != "action":
        raise TypeError(f"ui.field({key!r}, on_change=) is an @ui.action run with the form's values when the field "
                        f"changes: on_change=State.region_changed, `def region_changed(self, values)`; got "
                        f"{called(on_change)}")
    return Field(key, label, kind, options, required, help, value, currency, lines, endings, max_mb, max_files, check,
                 visible_when, allow_new, max_length, on_change, check_file, draft, one_by_one)


def _takes_two(fn: Any) -> bool:
    try:
        inspect.signature(fn).bind("name", b"head")
    except (TypeError, ValueError):
        return False
    return True


#: No value given to :meth:`_RowHeld.set_value`: the setter itself.
_UNSET = object()


def _new_row_start(field: Any) -> Any:
    """What a field of a new row starts as: its own fixed ``value=``, else empty for its kind."""
    if field.value is not None and not isinstance(field.value, rx.Var):
        return field._start()
    return False if field.is_a == "bool" else [] if field.is_a == "choices" else ""


class _RowLoop:
    """A ``ui.repeat`` row being built once for all its rows: the row's number (the browser's loop variable), and a
    store per field whose value the browser holds (a choice, a box, a date) -- ``{row number: value}`` -- with the
    events that empty them (:meth:`Repeat.control` puts the rows back to their start with them)."""

    def __init__(self) -> None:
        self.number: Any = None
        self.resets: list = []
        self.stores: list = []
        self.gone: Any = None               # the numbers removed since the rows started (Q-7): used again, fresh
        self.defaults: dict = {}            # a row field's name -> its start as a new row (its own value=, else empty)

    def held(self, start: Any) -> "_RowHeld":
        store = held_in_browser("lexRowField", {})
        self.resets.append(store.set_value({}))
        self.stores.append(store)
        return _RowHeld(store, self.number, start)

    def fresh(self, name: str, start: Any) -> Any:
        """``start`` of the field ``name`` for the row being drawn -- unless the row's number was removed and is used
        again: then the field's start as a new row."""
        if self.gone is None or name not in self.defaults:
            return start
        given = start if isinstance(start, rx.Var) else rx.Var.create(start)
        new = self.defaults[name]
        new_var = new if isinstance(new, rx.Var) else rx.Var.create(new)
        data = rx.vars.VarData.merge(given._get_all_var_data(), new_var._get_all_var_data(),
                                     self.gone.value._get_all_var_data())
        return rx.Var(_js_expr=f"((({self.gone.value}) || []).includes({self.number}) ? ({new_var}) : ({given}))",
                      _var_type=given._var_type, _var_data=data)

    def cleared(self, number: Any) -> list:
        """The events that forget what the browser held for row ``number`` (its Remove): a number used again starts
        empty."""
        out = []
        for store in self.stores:
            now = f"refs[{json.dumps('_client_state_' + store._getter_name)}]"
            out.append(store.set_value(rx.Var(
                _js_expr=f"((m) => {{ const k = String({number}); if (!m || !(k in m)) return m ?? {{}}; "
                         f"const left = {{...m}}; delete left[k]; return left; }})({now})",
                _var_type=dict, _var_data=store.value._get_all_var_data())))
        return out


class _RowHeld:
    """What one field of the row being drawn holds, as :func:`held_in_browser` gives it (``value``, ``set``,
    ``set_value``): that row's entry of the field's store, or the field's start while the person has not changed it.

    The store's hooks never read the row (``{}`` to start with): they stand outside the browser's loop."""

    def __init__(self, store: Any, number: Any, start: Any) -> None:
        self.store, self.number = store, number
        self.start = start if isinstance(start, rx.Var) else rx.Var.create(start)

    @property
    def value(self) -> rx.Var:
        data = rx.vars.VarData.merge(self.store.value._get_all_var_data(), self.start._get_all_var_data())
        return rx.Var(_js_expr=f"((m, n) => (m && Object.prototype.hasOwnProperty.call(m, n)) ? m[n] : ({self.start}))"
                               f"({self.store.value}, String({self.number}))",
                      _var_type=self.start._var_type, _var_data=data)

    @property
    def set(self) -> rx.Var:
        from rfds.components.inputs._shared import js_fn

        # The new store from the one held now -- Reflex's client state keeps the value itself, never an updater; its
        # global copy is current at once, so two changes in one moment both stay.
        now = f"refs[{json.dumps('_client_state_' + self.store._getter_name)}]"
        return js_fn(f"((value) => ({self.store.set})({{...(({now}) ?? {{}}), [String({self.number})]: value}}))",
                     self.store.set, self.store.value)

    def set_value(self, value: Any = _UNSET) -> rx.Var:
        """The setter (no value), or an event setting ``value`` -- as a client state's ``set_value`` does, a value
        that is the trigger's own argument (``_e``) included."""
        from reflex_base.event import EventChain
        from reflex_base.vars.base import LiteralVar
        from reflex_base.vars.function import ArgsFunctionOperationBuilder, FunctionVar

        if value is _UNSET:
            return self.set
        given = LiteralVar.create(value)
        text = str(given)
        return ArgsFunctionOperationBuilder.create(
            args_names=(re.sub(r"(\?\.)?\[\".*\"\]", "", text),) if text.startswith("_") else (),
            return_expr=self.set.to(FunctionVar).call(given)).to(FunctionVar, EventChain)


_STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"' + r"|'(?:[^'\\\n]|\\.)*'")


def _numbered(node: Any, number: str) -> Any:
    """``node`` (a rendered component) with :data:`ROW_SLOT` in each of its strings replaced by the row's number,
    ``number`` (a JS expression): ``"items.<slot>.topic"`` becomes ``"items." + String(number) + ".topic"``. Only
    quoted text changes; a name of code that holds the slot (a ref) is left as it is."""
    if isinstance(node, str):
        if ROW_SLOT not in node:
            return node

        def one(found: Any) -> str:
            text = found.group(0)
            quote = text[0]
            return text.replace(ROW_SLOT, f"{quote}+String({number})+{quote}")

        return _STRING.sub(one, node)
    if isinstance(node, dict):
        return {key: _numbered(value, number) for key, value in node.items()}
    if isinstance(node, (list, tuple)):
        return type(node)(_numbered(one, number) for one in node)
    return node


def _fragment_class() -> type:
    from reflex_components_core.base.fragment import Fragment

    return Fragment


class _Numbered(_fragment_class()):
    """A ``ui.repeat`` row drawn for every row of the browser's list: rendered with the row's number in place of
    :data:`ROW_SLOT`, keyed by it (a row keeps what was typed when another is removed)."""

    @classmethod
    def numbered(cls, row: rx.Component, number: rx.Var) -> rx.Component:
        made = cls.create(row, key=number)
        object.__setattr__(made, "_lex_number", str(number))
        return made

    def render(self) -> dict:
        return _numbered(super().render(), getattr(self, "_lex_number", "0"))


@dataclasses.dataclass(eq=False)
class Repeat(Part):
    """Rows of the same fields: ``ui.repeat("holders", [ui.field("name"), ...])``."""

    nests: ClassVar[bool] = False

    key: str
    fields: tuple = ()
    min: int = 1
    max: int | None = None
    add_label: Any = None
    grow: bool = False
    label: Any = None
    help: Any = None
    visible_when: tuple | None = None
    value: Any = None                   # the rows it starts from: a state value, or a list of dicts
    is_a: ClassVar[str] = "repeat"
    allow_new: ClassVar[bool] = False
    on_change: ClassVar[Any] = None

    @property
    def required(self) -> bool:
        return self.min > 0 or any(one.required for one in self.fields)

    @property
    def most(self) -> int:
        """How many rows it draws, and takes at most."""
        return self.max if self.max is not None else REPEAT_ROWS

    def words(self) -> Any:
        return say(self.label if self.label is not None else self.key.replace("_", " ").capitalize())

    def check(self, ctx: Build) -> None:
        """Refuse rows declared wrongly."""
        found = take(ctx, list(self.fields), (Field,), f"`ui.repeat({self.key!r}, fields)` holds {_FIELD}s.")
        if not found:
            raise ctx.fail(f"`ui.repeat({self.key!r})` has no fields.", "Give it the fields of a row: "
                                                                        "`ui.repeat(\"holders\", [ui.field(\"name\")])`.")
        seen: dict = {}
        for one in found:
            one.check(ctx)
            if one.is_a == "file" or one.searches:
                raise ctx.fail(f"`ui.repeat({self.key!r})` holds the field `{one.key}`, "
                               f"{'a file' if one.is_a == 'file' else 'a choice searched on the server'}.",
                               "A row holds fields the browser keeps: text, numbers, dates, boxes and choices from "
                               "fixed options. Put the file or the searched choice beside the rows.")
            if one.key in seen:
                raise ctx.fail(f"two fields of `ui.repeat({self.key!r})` have the key `{one.key}`.",
                               "Each field of a row has its own key.")
            if one.on_change is not None:       # its shape first, before the form registers anything
                try:
                    _receiver(ctx, one.on_change, also=1)
                except Exception as wrong:
                    raise ctx.fail(f"the field `{one.key}` of a `ui.repeat({self.key!r})` row has `on_change=` "
                                   f"{called(one.on_change)}, which does not take the row and the form's values.",
                                   "A row's `on_change=` names an `@ui.action` taking the row's place in "
                                   f"`values[{self.key!r}]` and then `values`: "
                                   "`def item_changed(self, row, values): ...`.") from wrong
            _check_when(ctx, one, seen)
            seen[one.key] = one

    def expect(self, ctx: Build, handler: Any, space: str = "") -> rules.Expect:
        rows = tuple(one.expect(ctx, handler) for one in self.fields)
        when = Field.when(self) if self.visible_when is not None else ()
        return rules.Expect(self.key, "repeat", False, rows=rows, low=self.min, high=self.most, when=when)

    def _seeded(self) -> tuple[Any, Any]:
        """(the rows shown at the start -- their numbers --, how many) when the rows start from ``value=``: as many as
        it holds, at least ``min=`` (and one), at most the rows drawn."""
        start = max(self.min, 1)
        if isinstance(self.value, rx.Var):
            data = self.value._get_all_var_data()
            count = rx.Var(_js_expr=f"Math.min({self.most}, Math.max({start}, ((({self.value}) || []).length) || 0))",
                           _var_type=int, _var_data=data)
            numbers = rx.Var(_js_expr=f"Array.from({{length: {count}}}, (_, at) => at)", _var_type=list[int],
                             _var_data=data)
            return numbers, count
        count = min(self.most, max(start, len(self.value)))
        return list(range(count)), count

    def _row_value(self, number: int, one: Any) -> Any:
        """The value the field ``one`` of row ``number`` starts from: the row's own when ``value=`` holds it."""
        if self.value is None:
            return one.value
        if not isinstance(self.value, rx.Var):
            row = self.value[number] if number < len(self.value) else {}
            return row.get(one.key, one.value)
        cell = f"((({self.value}) || [])[{number}] || {{}})[{json.dumps(one.key)}]"
        data = self.value._get_all_var_data()
        # Each kind as its input takes it -- the conversion Field._start makes of a field's own value: a box a
        # boolean, several choices a list of texts, a date and time the app's wall time, a day its ISO date, any other
        # (a number, a choice whose option is a number) its text.
        if one.is_a == "bool":
            return rx.Var(_js_expr=f"Boolean({cell})", _var_type=bool, _var_data=data)
        if one.is_a == "choices":
            return rx.Var(_js_expr=f"(({cell}) || []).map((one) => String(one))", _var_type=list[str], _var_data=data)
        if one.is_a == "datetime":
            return wall_time(rx.Var(_js_expr=cell, _var_type=str, _var_data=data))
        if one.is_a == "date":
            return rx.Var(_js_expr=f"String(({cell}) ?? '').slice(0, 10)", _var_type=str, _var_data=data)
        return rx.Var(_js_expr=f"((value) => value == null ? '' : String(value))({cell})", _var_type=str,
                      _var_data=data)

    def control(self, ctx: Build, handler: Any, resets: list | None = None, held: dict | None = None,
                live: "Live | None" = None) -> rx.Component:
        """The rows the browser holds, drawn from its list of row numbers: one row is built, and drawn for each (G80).

        The rows are numbered as they are added; Remove takes a row out of the list, Add puts the next number
        in. Each row's field is sent as ``<key>.<number>.<field>``, and its message comes back under that
        name. With ``value=`` the rows and their fields start from it. A row is built once, its number left as
        :data:`ROW_SLOT` in every name, id and key, and the browser writes each row's number there
        (:class:`_Numbered`); what the browser holds of each field (a choice, a box, a date) is one store per field,
        keyed by the row's number (:class:`_RowLoop`). So the page weighs the same for 20 rows or 500.
        """
        import rfds
        from rfds.components.inputs._shared import js_handler

        from lex.lex_app.reflex.ui.state import State

        start = max(self.min, 1)
        first, count = self._seeded() if self.value is not None else (list(range(start)), start)
        drafting = _DRAFTING[-1] if _DRAFTING else ""
        if drafting:            # drawn again from a draft: the rows it holds (G60)
            from lex.lex_app.reflex.ui import drafts

            first, count = drafts.rows_started(drafting, self.key, first, count, ROW_NUMBERS)
        shown = held_in_browser("lexRows", first)
        gone = held_in_browser("lexGone", [])
        listed = rx.vars.VarData.merge(shown.value._get_all_var_data(), gone.value._get_all_var_data())
        bump = [live.bumped()] if live is not None else []
        loop = _RowLoop()
        loop.gone = gone
        # The next row takes the lowest number no shown row holds (Q-7): numbers never run out below the cap, and a
        # number used again starts as a new row (``gone``), never with what the removed row held.
        free = f"((rows) => {{ let n = 0; while (rows.includes(n)) n++; return n; }})(({shown.value}) || [])"

        def row(number: rx.Var) -> rx.Component:
            loop.number = number
            row_held: dict = {}
            controls = []
            _ROWS_LOOP.append(loop)
            try:
                for one in self.fields:
                    loop.defaults[f"{self.key}.{ROW_SLOT}.{one.key}"] = _new_row_start(one)
                    named = dataclasses.replace(
                        one, key=f"{self.key}.{ROW_SLOT}.{one.key}",
                        label=one.label if one.label is not None else one.key.replace("_", " ").capitalize(),
                        value=self._row_value(number, one),
                        visible_when=None if one.visible_when is None else
                        (f"{self.key}.{ROW_SLOT}.{one.visible_when[0]}", one.visible_when[1]))
                    controls.append(_when(named, named.control(ctx, handler, None, row_held, live), row_held))
            finally:
                _ROWS_LOOP.pop()
            many = rx.Var(_js_expr=f"(({shown.value}) || []).length > {self.min}", _var_type=bool, _var_data=listed)
            take_out = rx.Var(_js_expr=f"(({shown.value}) || []).filter((one) => one !== {number})",
                              _var_type=list[int], _var_data=listed)
            # Screen readers hear which row: its place among the rows shown (rows are numbered as they are added).
            place = rx.Var(_js_expr=f"((({shown.value}) || []).indexOf({number}) + 1)", _var_type=int,
                           _var_data=listed)
            gone_too = rx.Var(_js_expr=f"[...(({gone.value}) || []).filter((one) => one !== {number}), {number}]",
                              _var_type=list[int], _var_data=gone.value._get_all_var_data())
            remove = rx.cond(many, rfds.button(say("Remove"), intent="tertiary", size="sm",
                                               on_click=[shown.set_value(take_out), gone.set_value(gone_too),
                                                         *loop.cleared(number),
                                                         State.ui_row_removed(runs.key_of(handler),
                                                                              rules.ident(handler), self.key,
                                                                              number), *bump],
                                               custom_attrs={"data-lex-remove-row": number.to(str),
                                                             "aria-label": say("Remove row {number}", number=place)}))
            attrs: dict = {"data-lex-row": number.to(str), "role": "group",
                           "aria-label": say("Row {number}", number=place)}
            if self.grow:       # typing into the last row adds an empty one under it
                attrs["onInput"] = js_handler(
                    f"(() => {{ const rows = ({shown.value}) || []; "
                    f"if (rows[rows.length - 1] === {number} && rows.length < {self.most}) "
                    f"{{ ({shown.set})([...rows, {free}]); }} }})",
                    shown.value, shown.set, gone.value)
            return _Numbered.numbered(rx.el.div(rfds.cluster(*controls, remove, gap="3", align="end"),
                                                custom_attrs=attrs), number)

        rows = rx.foreach(shown.value.to(list[int]), row)
        # Back to the start (a dialog opening again, the state value it follows, a draft): the rows, and every value
        # the browser held for them.
        again = [shown.set_value(first), gone.set_value([]), *loop.resets]
        if resets is not None:
            resets.extend(again)
        add = rx.Var(_js_expr=f"[...(({shown.value}) || []), {free}]", _var_type=list[int], _var_data=listed)
        # Full: as many rows shown as the app allows -- the only reason Add stops (numbers are used again).
        full = rx.Var(_js_expr=f"((({shown.value}) || []).length >= {self.most})", _var_type=bool, _var_data=listed)
        adding = rfds.button(say(self.add_label) if self.add_label is not None else say("Add a row"), intent="secondary",
                             size="sm", icon="plus", on_click=[shown.set_value(add), *bump],
                             disabled=full, custom_attrs={"data-lex-add-row": self.key})
        problem = State.ui_invalid.get(f"{runs.key_of(handler)}|{self.key}", "").to(str)
        heading = [rx.el.legend(self.words(), class_name="rfds-field-label")]
        if self.help is not None:
            heading.append(rx.el.p(say(self.help), class_name="rfds-field-hint"))
        extra: list = []
        if live is not None and isinstance(self.value, rx.Var):     # the rows follow the state value
            key = rx.Var(_js_expr=f"JSON.stringify({self.value} ?? null)", _var_type=str,
                         _var_data=self.value._get_all_var_data())
            extra.append(rx.el.span(key=key, on_mount=again, hidden=True, custom_attrs={"data-lex-follows": self.key}))
        # The app's cap, said beside Add once it is reached (R1): never a button that just stops working.
        cap = rx.cond(full, rx.el.p(say("At most {count} rows.", count=self.most), class_name="rfds-field-hint",
                                    custom_attrs={"data-lex-rows-full": self.key}))
        if drafting:            # the rows start over from the draft when the form is drawn again
            extra.append(rx.el.span(on_mount=again, hidden=True, custom_attrs={"data-lex-drafted": self.key}))
        return rx.el.fieldset(*heading, rfds.stack(rows, gap="2"), rx.cond(problem != "", rfds.inline_message(
            problem, tone="danger")), rfds.cluster(adding, cap, gap="3", align="center"), *extra,
            custom_attrs={"data-lex-repeat": self.key}, class_name="rfds-form-section")

    def _render(self, ctx: Build) -> rx.Component:
        raise ctx.fail(f"`ui.repeat({self.key!r})` stands outside a form.",
                       "Rows go in `ui.form(fields=[...])`, a `ui.step(..., fields=[...])` or a dialog's `fields=`.")


def repeat(key: str, fields: Any, *, min: int = 1, max: int | None = None,  # noqa: A002 - the design's words
           add_label: Any = None, grow: bool = False, label: Any = None, help: Any = None,  # noqa: A002
           visible_when: Any = None, value: Any = None) -> Repeat:
    """Rows of the same fields that the user adds and removes: ``ui.repeat("holders", [ui.field("name"),
    ui.field("share", kind="percent")], min=1, add_label="Add a holder")``.

    Use it for a list the user enters in one go -- the holders of an account, the lines of an order -- where
    each row is a few fields. The handler receives ``values["holders"]`` as a list of dicts, one per row, in
    order; each row's fields are checked like any field, and a row left empty is skipped. ``min=`` rows are
    drawn at the start (at least one), and fewer filled in is refused at the rows; ``max=`` is the most (20
    without it, at most 500: the app's cap, said beside Add once reached; each row is drawn in the page,
    so a large cap makes the page heavier; a ``min=`` above the rows drawn is refused). ``grow=True`` adds an empty row as the
    user types into the last one. A row holds text, numbers, dates, boxes and fixed choices; ``visible_when=``
    inside a row reads that row. A row's field may take ``on_change=``: ``def item_changed(self, row, values)``
    runs for the row that changed, ``row`` its place in ``values["holders"]``, worked out and checked on the
    server (``ui.field``).

    ``value=State.lines`` fills the rows from a state value -- a list of dicts keyed by the row's
    fields, which a load or a dialog's check filled (a template, saved rows read back) -- or from a
    fixed list of dicts: as many rows as it holds (at least ``min=``, at most the rows drawn), each
    field starting from its row's value. They stay the user's to edit, add and remove, and what is
    sent is checked on the server like any rows. A dialog puts them back each time it opens. For rows
    the server keeps and changes one at a time, show a ``ui.table`` and ``row_actions=`` instead. The
    way out: a ``ui.custom_block`` with RFDS's inputs and an ``@ui.custom`` handler.
    """
    if not isinstance(key, str) or not key.isidentifier() or key.startswith("_"):
        raise TypeError(f"ui.repeat() takes the key first, the name the handler finds the rows under: "
                        f"`ui.repeat(\"holders\", [...])`; got {key!r}")
    for name, given in (("min", min), ("max", max)):
        if given is not None and (isinstance(given, bool) or not isinstance(given, int) or given < 0):
            raise TypeError(f"ui.repeat({key!r}, {name}=) is a number of rows, 0 or more; got {given!r}")
    if max is not None and not 1 <= max <= REPEAT_MOST:
        raise TypeError(f"ui.repeat({key!r}, max=) is 1 to {REPEAT_MOST} rows; got {max!r}")
    if max is not None and min > max:
        raise TypeError(f"ui.repeat({key!r}): min={min} is more than max={max}")
    if max is None and min > REPEAT_ROWS:
        raise TypeError(f"ui.repeat({key!r}): min={min} is more than the {REPEAT_ROWS} rows drawn without max=, so the "
                        f"form could never be sent; give max= (at most {REPEAT_MOST}), at least min=")
    if not isinstance(grow, bool):
        raise TypeError(f"ui.repeat({key!r}, grow=) is True or False; got {grow!r}")
    if visible_when is not None and not (isinstance(visible_when, tuple) and len(visible_when) == 2
                                         and isinstance(visible_when[0], str)):
        raise TypeError(f"ui.repeat({key!r}, visible_when=) is (another field's key, its value); got {visible_when!r}")
    given = kinds._many(fields)
    if value is not None and not isinstance(value, rx.Var):
        keys = {one.key for one in given if isinstance(one, Field)}
        if not isinstance(value, (list, tuple)) or not all(
                isinstance(row, dict) and all(isinstance(name, str) and name in keys for name in row) for row in value):
            raise TypeError(f"ui.repeat({key!r}, value=) is the rows it starts from: a state value, or a list of dicts "
                            f"keyed by the row's fields ({', '.join(sorted(keys)) or 'none'}); got {value!r}")
        value = [dict(row) for row in value]
    return Repeat(key, given, min, max, add_label, grow, label, help, visible_when, value)


#: A ``ui.field_rows`` without ``max=`` draws this many slots; ``max=`` up to :data:`FIELD_ROWS_MOST`.
FIELD_ROWS = 20
FIELD_ROWS_MOST = 50


#: Whether the row at ``n`` lies on a stripe (``zebra=True``, G94): every second row shown, counted from the first
#: shown one -- a row the server hides is no line of the stripes.
STRIPE_JS = ("((rows, n) => { const list = Array.isArray(rows) ? rows : []; const row = list[n]; "
             "if (!row || row.hidden) return false; let shown = 0; "
             "for (let i = 0; i < n; i++) { if (list[i] && !list[i].hidden) shown += 1; } return shown % 2 === 1; })")
#: What a row's slot shows as its error (G93): the last send's problem at the slot when there is one, else the row's
#: ``"finding"`` -- a sentence the server worked out, kept in the state until the server drops it -- else nothing.
ROW_PROBLEM_JS = ("((problem, finding) => (problem != null && String(problem) !== '') ? String(problem) "
                  ": (typeof finding === 'string' && finding.length <= 300 ? finding : ''))")


@dataclasses.dataclass(eq=False)
class FieldRows(Part):
    """Rows the server gives, each its own field: ``ui.field_rows("steps", State.steps)``."""

    nests: ClassVar[bool] = False

    key: str
    rows: Any
    max: int | None = None
    label: Any = None
    help: Any = None
    beside: Any = None
    opens: Any = None                   # {dialog name: ui.dialog}: what a row of the kind "dialog" opens
    headings: tuple | None = None       # the columns' headings: the rows' inputs, then beside='s parts (G94)
    zebra: bool = False                 # every second shown row on the look's stripe (G94)
    visible: Any = None                 # a bool field of the rows' state: the list is drawn, sent and read only then (G95)
    is_a: ClassVar[str] = "rows"
    allow_new: ClassVar[bool] = False
    on_change: ClassVar[Any] = None
    visible_when: ClassVar[Any] = None
    required: ClassVar[bool] = False    # each row says whether it is: the server asks it, the form cannot know

    @property
    def most(self) -> int:
        """How many slots it draws, and rows it takes at most."""
        return self.max if self.max is not None else FIELD_ROWS

    def words(self) -> Any:
        return say(self.label if self.label is not None else self.key.replace("_", " ").capitalize())

    def check(self, ctx: Build) -> None:
        if state_field(self.rows) is None:
            raise ctx.fail(f"`ui.field_rows({self.key!r})` takes its rows from {called(self.rows)}, worked out from a "
                           "state's values.",
                           "The rows are a field (or a computed var) of the state whose handler receives the form: the "
                           "server reads them there when the form is sent, as the browser shows them.")

    def expect(self, ctx: Build, handler: Any, space: str = "") -> rules.Expect:
        source = state_field(self.rows)
        if source is None or source[0].get_full_name() != handler.state_full_name:
            raise ctx.fail(f"`ui.field_rows({self.key!r})` takes its rows from another state than its form's handler.",
                           "The rows are a field of the state whose handler receives the form: the server checks each "
                           "value against the rows that state holds.")
        shown = ""
        if self.visible is not None:
            held = state_field(self.visible)
            if held is None or held[0].get_full_name() != handler.state_full_name:
                raise ctx.fail(f"`ui.field_rows({self.key!r}, visible=)` is {called(self.visible)}, not a field of "
                               "the state whose handler receives the form.",
                               "The server reads whether the rows are shown when the form is sent: give a True/False "
                               f"field (or computed var) of that state, `visible=State.{self.key}_shown`.")
            shown = held[1]
        return rules.Expect(self.key, "rows", False, options_field=source[1], high=self.most, shown_field=shown)

    def _cell(self, expr: str, kind: type = str) -> rx.Var:
        return rx.Var(_js_expr=expr, _var_type=kind, _var_data=self.rows._get_all_var_data())

    def control(self, ctx: Build, handler: Any, resets: list | None = None, held: dict | None = None,
                live: "Live | None" = None) -> rx.Component:
        """A slot for each row the form may hold: the slot of a row the state holds draws that row's input -- of the
        row's kind, starting from its value -- and the row's key beside it (``<key>.<n>.__key``); the others draw
        nothing, so they send nothing. Each slot is keyed by its row: rows the server changes show their own values."""
        import rfds

        from lex.lex_app.reflex.ui.state import State

        listed = f"(({self.rows}) || [])"
        slots: list = []
        for number in range(self.most):
            row = f"({listed}[{number}] || {{}})"
            name = f"{self.key}.{number}"
            text = self._cell(f"((value) => value == null ? '' : String(value))({row}.value)")
            day = self._cell(f"String({row}.value ?? '').slice(0, 10)")
            ticked = self._cell(f"Boolean({row}.value)", bool)
            if _DRAFTING:       # a form with draft=True: the draft's value for this row (kept for its key only)
                from lex.lex_app.reflex.ui import drafts

                text, day, ticked = (drafts.started(_DRAFTING[-1], name, one, kind, row_key=f"{row}.key")
                                     for one, kind in ((text, "text"), (day, "text"), (ticked, "bool")))
            options = self._cell(f"((given) => Array.isArray(given) ? given.map((one) => ({{value: String(one), "
                                 f"label: String(one)}})) : Object.entries(given || {{}}).map(([one, words]) => "
                                 f"({{value: String(one), label: String(words)}})))({row}.options)",
                                 list[dict[str, str]])
            problem = State.ui_invalid.get(f"{runs.key_of(handler)}|{name}", "")
            common: dict[str, Any] = {
                "name": name, "label": self._cell(f"String({row}.label ?? {row}.key ?? '')"),
                # The last send's problem at the slot, else the row's finding (G93): both the server's.
                "error": rx.Var(_js_expr=f"({ROW_PROBLEM_JS})({problem}, {row}.finding)", _var_type=str,
                                _var_data=rx.vars.VarData.merge(problem._get_all_var_data(),
                                                                self.rows._get_all_var_data())),
            }
            date_held, box_held, choice_held = (held_in_browser("lexRowDay", ""),
                                                held_in_browser("lexRowBox", False),
                                                held_in_browser("lexRowChoice", ""))

            def changed(one: Any) -> Any:
                return live.setter(one) if live is not None else one.set_value

            starts = [date_held.set_value(day), box_held.set_value(ticked), choice_held.set_value(text)]
            if resets is not None:
                resets.extend(starts)
            # A choice that keeps the person's own text is drawn apart ("choice+new"); a dialog row draws nothing
            # here -- its button is drawn over the rows, once for all (:meth:`_dialog_rows`), its value never sent.
            control = rx.match(
                self._cell(f"String({row}.kind ?? 'text') + ({row}.kind === 'choice' && {row}.allow_new === true "
                           f"? '+new' : '')"),
                ("choice+new", rfds.combobox(options=options, value=choice_held.value, on_change=changed(choice_held),
                                             allow_custom=True, **common)),
                ("dialog", rx.fragment()),
                ("number", rfds.number_input(default_value=text, digits=6, **common)),
                ("year", rfds.text_input(default_value=text, input_mode="numeric", max_length=4, width="xs",
                                         **common)),
                ("date", rfds.date_input(value=date_held.value, on_change=changed(date_held), width="sm", **common)),
                ("bool", rfds.checkbox(checked=box_held.value, on_change=changed(box_held), **common)),
                ("choice", rfds.combobox(options=options, value=choice_held.value, on_change=changed(choice_held),
                                         **common)),
                rfds.text_input(default_value=text, **common))
            hint = self._cell(f"(({row}.help ?? '') === '' ? '' : String({row}.help))")
            # Keyed by what draws the input -- never the row's other cells (its status, its tag, ``hidden``): the
            # server changing those keeps what the person typed; a new value from the server shows.
            key = self._cell(f"JSON.stringify([{row}.key, {row}.kind, {row}.value, {row}.options])")
            # A row the server hides keeps its input in the form: still sent, still checked.
            style: dict[str, Any] = {"display": rx.cond(self._cell(f"(Boolean({row}.hidden) || {row}.kind === 'dialog')",
                                                                bool), "none", "block")}
            if self.gridded:         # its line of the grid: the input first, its parts beside it
                style.update(gridColumn="1", gridRow=str(number + 1 + self.top), **self.cell_room)
            slot = rx.el.div(control, rx.cond(hint != "", rx.el.p(hint, class_name="rfds-field-hint")),
                             rx.el.input(type="hidden", name=f"{name}{rules.ROW_KEY}",
                                         value=self._cell(f"String({row}.key ?? '')")),
                             key=key, on_mount=starts, style=style, custom_attrs={"data-lex-row-slot": str(number)})
            slots.append(rx.cond(self._cell(f"({listed}.length > {number})", bool), slot))
        problem = State.ui_invalid.get(f"{runs.key_of(handler)}|{self.key}", "").to(str)
        heading = [rx.el.legend(self.words(), class_name="rfds-field-label")]
        if self.help is not None:
            heading.append(rx.el.p(say(self.help), class_name="rfds-field-hint"))
        if not self.gridded:
            rows = rfds.stack(*slots, gap="3")
        else:
            drawn = (self._dialog_rows(ctx, handler) if self.opens else []) + ([self._beside(ctx)] if self.beside is not None
                                                                                else [])
            rows = rx.el.div(*self._stripes(listed), *self._headings(), *slots, *drawn,
                             custom_attrs={"data-lex-rows-grid": self.key},
                             style={"display": "grid", "gridTemplateColumns": "minmax(0, 1fr) auto",
                                    "columnGap": "var(--rfds-space-4)", "alignItems": "start"})
        drawn = rx.el.fieldset(*heading, rx.cond(problem != "", rfds.inline_message(problem, tone="danger")),
                               rows, custom_attrs={"data-lex-field-rows": self.key}, class_name="rfds-form-section")
        # A list the state hides (G95) is not drawn: none of its inputs is in the form, and the server reads it empty.
        return rx.cond(self.visible.to(bool), drawn) if self.visible is not None else drawn

    @property
    def gridded(self) -> bool:
        """Whether the rows are a grid: parts beside them, rows edited in a dialog drawn over their slots, headings over
        the columns or zebra stripes behind the rows."""
        return self.beside is not None or bool(self.opens) or bool(self.headings) or self.zebra

    def _marks(self) -> tuple:
        """What the list adds to its keyed items' ``where``: that it is a rows list (G95) and, with ``visible=``, the
        state's field a key of it needs to hold (R2-1)."""
        from lex.lex_app.reflex.ui import picks

        held = state_field(self.visible) if self.visible is not None else None
        return (picks.ROWS, *(((picks.SHOWN, held[1]),) if held is not None else ()))

    @property
    def top(self) -> int:
        """The grid lines above the first row: one for the headings."""
        return 1 if self.headings else 0

    @property
    def cell_room(self) -> dict:
        """A cell's spacing on its line: room on every side on a stripe, else only below."""
        if self.zebra:
            return {"padding": "var(--rfds-space-2) var(--rfds-space-3)"}
        return {"paddingBottom": "var(--rfds-space-3)"}

    def _headings(self) -> list:
        """``headings=``: each column's heading on the grid's first line (G94)."""
        if not self.headings:
            return []
        return [rx.el.div(say(words), class_name="rfds-field-label", custom_attrs={"data-lex-rows-heading": "true"},
                          style={"gridColumn": str(column + 1), "gridRow": "1", "color": "var(--lex-muted)",
                                 "fontWeight": "600", **self.cell_room})
                for column, words in enumerate(self.headings)]

    def _stripes(self, listed: str) -> list:
        """``zebra=True``: a band behind every slot's line, the look's stripe on every second shown row (G94)."""
        if not self.zebra:
            return []
        bands = []
        for number in range(self.most):
            striped = self._cell(f"({STRIPE_JS})({listed}, {number})", bool)
            held = self._cell(f"({listed}.length > {number} && !({listed}[{number}] || {{}}).hidden)", bool)
            bands.append(rx.el.div(custom_attrs={"data-lex-rows-stripe": str(number), "aria-hidden": "true"},
                                   # Stretched to its line's height (the grid starts its items at the top).
                                   style={"gridColumn": "1 / -1", "gridRow": str(number + 1 + self.top),
                                          "alignSelf": "stretch",
                                          "borderRadius": "var(--lex-r-control)",
                                          "background": rx.cond(striped, "var(--lex-stripe)", "transparent"),
                                          "display": rx.cond(held, "block", "none")}))
        return bands

    def _dialog_rows(self, ctx: Build, handler: Any) -> list:
        """A row of the kind ``"dialog"``: its label, its value as the button that opens its dialog (the value its
        words; empty, the dialog's title) for that row's key -- checked against the rows the state holds, as a keyed
        item's (``ui.each(key=)``) -- its help and its problem. Built once over the rows per dialog (a foreach on the
        grid, as ``beside=``): one dialog serves every row. Its value is the state's: the form never sends it."""
        from lex.lex_app.reflex.ui.state import State

        from lex.lex_app.reflex.ui import picks

        owner, field = state_field(self.rows)
        at = ctx.at(f"{ctx.slot}.opens" if ctx.slot else "opens")
        single = len(self.opens) == 1
        drawn = []

        def drawer(name: str, declared: Any) -> Any:
            def one(row: Any, index: Any) -> rx.Component:
                data = row._get_all_var_data()
                mine = (f"(({row})?.kind === 'dialog'" + ("" if single else f" && ({row})?.dialog === {json.dumps(name)}")
                        + ")")
                shown = rx.Var(_js_expr=f"({mine} && !({row})?.hidden)", _var_type=bool, _var_data=data)
                words = rx.Var(_js_expr=f"((value) => value == null ? '' : String(value))(({row})?.value)",
                               _var_type=str, _var_data=data)
                label = rx.Var(_js_expr=f"String(({row})?.label ?? ({row})?.key ?? '')", _var_type=str, _var_data=data)
                hint = rx.Var(_js_expr=f"String(({row})?.help ?? '')", _var_type=str, _var_data=data)
                invalid = State.ui_invalid
                slot = f"{json.dumps(runs.key_of(handler) + '|' + self.key + '.')} + String({index})"
                problem = rx.Var(_js_expr=f"({ROW_PROBLEM_JS})((({invalid}) || {{}})[{slot}], ({row})?.finding)",
                                 _var_type=str,
                                 _var_data=rx.vars.VarData.merge(invalid._get_all_var_data(),
                                                                 index._get_all_var_data(), data))
                button = vocab.item_parts(at, vocab.button(words, row["key"], opens=declared), row,
                                          (owner, field, "key", (("kind", "dialog"), *self._marks()) if single
                                           else (("kind", "dialog"), ("dialog", name), *self._marks())),
                                          "ui.field_rows(opens=)")
                return rx.el.div(rx.el.p(label, class_name="rfds-field-label"), button,
                                 rx.cond(hint != "", rx.el.p(hint, class_name="rfds-field-hint")),
                                 rx.cond(problem != "", rx.el.p(problem, class_name="rfds-field-error",
                                                                role="alert")),
                                 key=row["key"].to(str), custom_attrs={"data-lex-dialog-row": name},
                                 style={"gridColumn": "1", "gridRow": index + 1 + self.top, **self.cell_room,
                                        "display": rx.cond(shown, "block", "none")})

            return one

        for name, declared in self.opens.items():
            drawn.append(rx.foreach(self.rows.to(list[dict[str, Any]]), drawer(name, declared)))
        return drawn

    def _beside(self, ctx: Build) -> rx.Component:
        """``beside=``'s parts for every row, built once (a foreach over the rows), each group on its row's line of
        the grid. The rows are keyed by ``"key"``: a pick and a keyed button there are checked against them."""
        from lex.lex_app.reflex.ui import picks
        from lex.lex_app.reflex.ui.pages import vocab

        owner, field = state_field(self.rows)
        at = ctx.at(f"{ctx.slot}.beside" if ctx.slot else "beside")

        def one(row: Any, index: Any) -> rx.Component:
            hidden = rx.Var(_js_expr=f"Boolean(({row})?.hidden)", _var_type=bool, _var_data=row._get_all_var_data())
            drawn = vocab.item_parts(at, self.beside(row), row, (owner, field, "key", self._marks()),
                                     "ui.field_rows(beside=)", across=True)
            return rx.el.div(drawn, key=row["key"].to(str),
                             custom_attrs={"data-lex-row-beside": "true"},
                             style={"gridColumn": "2", "gridRow": index + 1 + self.top, **self.cell_room,
                                    "display": rx.cond(hidden, "none", "block")})

        return rx.foreach(self.rows.to(list[dict[str, Any]]), one)

    def _render(self, ctx: Build) -> rx.Component:
        raise ctx.fail(f"`ui.field_rows({self.key!r})` stands outside a form.",
                       "Rows go in `ui.form(fields=[...])`, `ui.fields([...], submit=...)` or a dialog's `fields=`.")


def field_rows(key: str, rows: Any, *, max: int | None = None, label: Any = None,  # noqa: A002 - the design's word
               help: Any = None, beside: Any = None, opens: Any = None, headings: Any = None,  # noqa: A002
               zebra: bool = False, visible: Any = None) -> FieldRows:
    """Rows the server gives, each its own field, edited in place and sent with the form:
    ``ui.field_rows("steps", CloseState.steps)``.

    ``rows`` is a field of the state whose handler receives the form (a ``list[dict]`` a load filled), one dict
    per row: ``{"key": "valuation", "label": "Valuation date", "kind": "date", "value": "2026-03-31",
    "required": True}``, with ``"options"`` (a list, or a dict of value to words) for a choice and ``"help"``
    for a sentence under it. ``kind`` is ``text`` (the default), ``number``, ``date``, ``year``, ``bool`` or
    ``choice``. A row takes no placeholder: what helps the person fill it in is its ``"help"`` line under it (RFDS
    keeps hints out of the input, where they would vanish as the person types). Each row is drawn as its own
    input, starting from its value; the handler receives
    ``values["steps"]`` as ``{row key: value}`` in the rows' order, each read by its row's kind, ``required``
    and options -- the rows the state holds when the form is sent, never what the browser says a row is. A
    value that does not pass is marked at its row and the handler does not run. Rows that changed after the
    page drew them (another key at a place, or a drawn row the state no longer holds) refuse the whole
    field: "These rows changed while you edited them. Check them and send again." ``max=`` slots are drawn
    (20 without it, at most 50); more rows, or a row with another kind, no key, or a key twice (a key is 1-64 letters, digits, ``_`` or ``-``) is the
    project's mistake: the handler does not run and the log says why.

    ``beside=lambda row: [ui.status(row["state"], tones=TONES), ui.button("Remind", State.remind, row["key"])]``
    draws parts in each row's line, beside its input: a status or a tag, a per-row button or menu, a
    ``ui.each(row["findings"], ...)`` with an action each. They are built once for every row (as ``ui.each``'s), so
    a button's dialog has fixed words; their handlers are their own and are not given the form's values. A
    ``ui.pick`` there and a ``ui.button`` whose first value is ``row["key"]`` are checked against the rows the state
    holds now. ``"hidden": True`` on a row (set by the server, a filter a handler applies) keeps its line off the
    page and its input in the form: its value is still sent and checked by its kind, and a hidden row whose value
    does not pass is named above the rows ("Rows the filter hides need attention: Note."). A filter, never a secret:
    a hidden row (label, value, options) still reaches the browser, where it can be shown and changed.

    A choice row with ``"allow_new": True`` keeps what the person typed when it is not an option (RFDS's combobox
    offers it): the handler gets the option, or that text with its spaces collapsed (at most 200 characters).

    A row edited elsewhere is of the kind ``"dialog"``: ``ui.field_rows("steps", State.steps, opens=PEOPLE)`` draws
    its label and its value as a button (the value its words; empty, the dialog's title) that opens ``PEOPLE`` for
    that row -- its key is the dialog's first value, checked against the rows the state holds. The dialog's submit
    (``def save_people(self, key, values)``) writes the row's ``"value"`` in the state (a summary such as "3
    people"); the form never sends it, and the handler gets the value the state holds, a ``"required"`` row
    refused while it is empty ("Fill this in."). Several dialogs: ``opens={"people": PEOPLE, "accounts":
    ACCOUNTS}`` and ``"dialog": "people"`` on the row.

    ``"finding": "More than the hall seats."`` on a row is a sentence the server worked out about it (at most
    300 characters), drawn at the row as its problem is -- while the last send left no problem there -- and kept
    until the server drops it from the row. It never stops a send: one that is not text, or longer, is dropped and
    logged.

    ``headings=["Shift", "State"]`` draws a heading over each column: the rows' inputs, then ``beside=``'s parts (one
    heading without ``beside=``, two with it). ``zebra=True`` lays every second shown row on the look's stripe (a
    row the server hides counts for nothing).

    ``visible=State.evening_shown`` (a True/False field of the rows' state): the list is drawn only while it holds;
    while it does not, the handler gets the list empty and nothing in it is read or checked -- the server reads the
    field when the form is sent, whatever the browser drew. With ``label=`` a state value, a form can hold sections
    the project defines at run time: declare as many lists as it may need, each shown by its field. One dialog may
    serve the dialog rows of several rows lists of one state (``opens=PEOPLE`` on each): its key is checked against
    the rows each of those lists holds now -- a list hidden by its ``visible=`` holds none -- and a key two of them
    hold is refused ("This row's key is in two lists.") and logged: give the rows keys of their own across the
    lists (``"evening-guests"``) and find the row by its key in the handler. The same holds for a ``beside=``
    button's handler shared by several rows lists.

    Use it for a fixed list of settings of different kinds saved together -- the steps of a closing, each
    with its own date, choice or note. For rows the person adds and removes, all of one shape, use
    ``ui.repeat``; for a value among thousands, a searched ``ui.field``. The way out: RFDS's inputs in a
    ``ui.custom_block`` with an ``@ui.custom`` handler.
    """
    if not isinstance(key, str) or not key.isidentifier() or key.startswith("_"):
        raise TypeError(f"ui.field_rows() takes the key first, the name the handler finds the rows under: "
                        f"`ui.field_rows(\"steps\", State.steps)`; got {key!r}")
    if not isinstance(rows, rx.Var):
        raise TypeError(f"ui.field_rows({key!r}, rows) takes the rows from a field of the state: "
                        f"`ui.field_rows({key!r}, State.{key})`, a list of dicts the load filled; got {rows!r}")
    if max is not None and (isinstance(max, bool) or not isinstance(max, int) or not 1 <= max <= FIELD_ROWS_MOST):
        raise TypeError(f"ui.field_rows({key!r}, max=) is 1 to {FIELD_ROWS_MOST} rows; got {max!r}")
    if beside is not None and not callable(beside):
        raise TypeError(f"ui.field_rows({key!r}, beside=) is a function of the row returning its parts: "
                        f"`beside=lambda row: [ui.status(row[\"state\"]), ui.button(\"Remind\", State.remind, "
                        f"row[\"key\"])]`; got {beside!r}")
    from lex.lex_app.reflex.ui.pages.dialogs import Dialog

    if isinstance(opens, Dialog):
        opens = {"dialog": opens}
    if opens is not None and not (isinstance(opens, dict) and opens and all(
            isinstance(name, str) and name and isinstance(one, Dialog) for name, one in opens.items())):
        raise TypeError(f"ui.field_rows({key!r}, opens=) is the ui.dialog a row of the kind \"dialog\" opens, or "
                        f"{{name: ui.dialog}} for rows naming theirs (\"dialog\": name); got {opens!r}")
    columns = 2 if beside is not None else 1
    if headings is not None and not (isinstance(headings, (list, tuple)) and len(headings) == columns and all(
            isinstance(one, rx.Var) or (isinstance(one, str) and one.strip()) for one in headings)):
        raise TypeError(f"ui.field_rows({key!r}, headings=) is one heading per column -- the rows' inputs"
                        + (", then beside='s parts" if beside is not None else "") + f": {columns} sentence"
                        + ("s" if columns > 1 else "") + f"; got {headings!r}")
    if not isinstance(zebra, bool):
        raise TypeError(f"ui.field_rows({key!r}, zebra=) is True or False; got {zebra!r}")
    if visible is not None and not isinstance(visible, rx.Var):
        raise TypeError(f"ui.field_rows({key!r}, visible=) is a True/False field of the rows' state, which the server "
                        f"reads when the form is sent: `visible=State.{key}_shown`; got {visible!r}")
    return FieldRows(key, rows, max, label, help, beside, dict(opens) if opens else None,
                     tuple(headings) if headings is not None else None, zebra, visible)


@dataclasses.dataclass(eq=False)
class Fields(Part):
    """A form as a part of a page: ``ui.fields([...], submit=State.handler)`` in a section or a step's body."""

    ui_name: ClassVar[str] = "fields"

    items: tuple
    submit: Any
    submit_label: Any = None
    buttons: tuple = ()
    missing: bool = False
    workspace: Any = None
    visible: Any = None
    enter_submits: bool = True
    checks: tuple = ()
    guard: Any = False

    def _render(self, ctx: Build) -> rx.Component:
        import rfds
        from rfds.components.inputs import form_scope, required_legend

        from lex.lex_app.reflex.ui.pages import steps as page_steps

        if ctx.loop:
            raise ctx.fail("`ui.fields` is drawn for every item (`ui.each`, a table's rows).",
                           "A form is one per page part: put `ui.fields` in a section or a step, and a value per item "
                           "in it as `ui.repeat` rows or `ui.field_rows`.")
        handler = _receiver(ctx.at("submit"), self.submit)
        page_steps.placed(ctx.at("submit"), handler)        # a locked step's handlers sit nowhere else
        key = runs.key_of(handler)
        found = _fields(ctx.at("fields"), list(self.items))
        if not found:
            raise ctx.at("fields").fail("`ui.fields` has no fields.", "Give it `ui.fields([ui.field(\"name\")], "
                                                                      "submit=State.handler)`.")
        space = self.workspace.name if self.workspace is not None else ""
        receives = rules.Receives(fields=tuple(one.expect(ctx.at("fields"), handler, space) for one in found),
                                  where=f"`ui.fields` on page `{ctx.page}`",
                                  checks=_checks(ctx.at("checks"), self.checks, found))
        _register(ctx.at("submit"), handler, receives)
        form_id = slug(key)
        if self.guard == "save" and handler.fn.__ui_kind__ != "action":
            raise ctx.at("guard").fail("`guard=\"save\"` offers Save and continue on a job's form.",
                                       "Save and continue sends the form and leaves once it succeeded: it needs an "
                                       "`@ui.action` submit. Write `guard=True` here.")
        live = live_of(ctx.at("fields"), handler, receives, form_id, found, self.missing)
        with form_scope(form_id):
            controls = _controls(ctx.at("fields"), handler, found, held={}, live=live)
        words = self.submit_label if self.submit_label is not None else \
            handler.fn.__name__.replace("_", " ").capitalize()
        runs.name_job(handler, words)
        send = rfds.button(say(words), type="submit", intent="primary", loading=runs.running(handler),
                           **vocab.exclusive_why_not(ctx, handler, {}))
        parts: list = [required_legend()] if any(one.required for one in found) else []
        parts.extend([*controls, _refusal(handler)])
        if self.missing:
            parts.append(missing_line(handler, found, self.checks))
        parts.append(footer(send, *aside(ctx, handler, self.buttons, receives, form_id)))
        attrs: dict = {"data-lex-fields": key, **(_no_enter() if not self.enter_submits else {})}
        if live is not None:
            parts.extend(live.watchers())
            attrs["onInput"] = live.on_input()
        shown_parts: list = [rfds.form(*parts, id=form_id, on_submit=handler, custom_attrs=attrs)]
        if self.guard == "save":         # the page's leave question on this form, no heading of its own (G91)
            shown_parts.append(_save_guard(form_id, handler, False))
        elif self.guard:
            shown_parts.append(_guard(form_id, handler))
        if handler.fn.__ui_kind__ == "job":
            shown_parts.append(job_progress(handler))
        return rfds.stack(*shown_parts)


#: A form's key handler that keeps Enter in a one-line input from sending it (``enter_submits=False``): a text area's
#: Enter, a button's and every other key are left alone.
ENTER_JS = ("((event) => { const target = event.target || {}; if (event.key === 'Enter' && target.tagName === 'INPUT' "
            "&& !['submit', 'button', 'reset', 'image'].includes(String(target.type || ''))) event.preventDefault(); })")


def _no_enter() -> dict:
    """The custom attributes of a form whose Enter does not send it."""
    from rfds.components.inputs._shared import js_handler

    return {"onKeyDown": js_handler(ENTER_JS), "data-lex-enter": "off"}


def fields(items: Any, *, submit: Any = None, submit_label: Any = None, buttons: Any = (), missing: bool = False,
           workspace: Any = None, visible: Any = None, enter_submits: bool = True, checks: Any = (),
           guard: Any = False) -> Fields:
    """A form as a part of a page: its fields and its submit button, in a section or a step of ``ui.steps``.

    ``ui.fields([ui.field("fund", options=FUNDS, on_change=Tool.fund_changed), ui.field("statements",
    kind="file", accept=[".pdf"], max_files=20)], submit=Tool.set_up, submit_label="Continue")``. Its fields
    are ``ui.form``'s -- every kind, ``on_change=``, file fields read as dropped, ``ui.repeat`` rows,
    ``ui.field_rows`` -- checked on the server as a form's; ``submit=`` is the ``@ui.action`` or ``@ui.job``
    receiving ``values``, its button named after it or ``submit_label=``; its refusal shows above the button.
    ``buttons=``, ``missing=True``, ``checks=``, ``workspace=`` and ``enter_submits=False`` are ``ui.form``'s,
    and so is ``guard=``: ``guard=True`` asks "Leave without sending?" before the page is left while this form
    holds what was not sent, ``guard="save"`` (an ``@ui.action`` submit) offers Save and continue -- the page's
    heading stays the page's; the part adds none.

    In a step's body its handlers -- the submit, the buttons, the fields' ``on_change=`` -- are the step's:
    while the step is locked each is refused on the server with the step's reason, and so is a file dropped on
    one of its fields. A submit may move on: ``return ui.goto("?step=decide")``.

    Use it where input belongs to a part of a page: a tool's setup step, a record's settings section. For a
    page that is a form, use ``ui.form`` (title, result, wizard, ``keep=``, ``draft=``); for a few values a
    button asks for, ``ask=`` or a ``ui.dialog``. Not inside ``ui.each`` or a dialog. The way out: RFDS's
    inputs in a ``ui.custom_block`` with an ``@ui.custom`` handler.
    """
    if getattr(getattr(submit, "fn", None), "__ui_kind__", "") not in ("action", "job"):
        raise TypeError(f"ui.fields(..., submit=) is the @ui.action or @ui.job that receives the values: "
                        f"`ui.fields([...], submit=State.save)`, `def save(self, values)`; got {called(submit)}")
    from lex.lex_app.reflex.ui import review

    review.refuse_unreviewed(submit, "ui.fields(submit=)",
                             "A form sends what was entered straight to its submit; give it an @ui.action or a plain "
                             "@ui.job, and put the reviewed job on a ui.button of the page.")
    review.plain(submit, "a ui.fields' submit=")
    if not isinstance(missing, bool):
        raise TypeError(f"ui.fields(missing=) is True or False; got {missing!r}")
    if workspace is not None:
        from lex.lex_app.reflex.ui.workspace import Workspace

        if not isinstance(workspace, Workspace):
            raise TypeError(f"ui.fields(workspace=) is a ui.workspace declared at module level; got {workspace!r}")
    if not isinstance(enter_submits, bool):
        raise TypeError(f"ui.fields(enter_submits=) is True or False; got {enter_submits!r}")
    if not (guard is True or guard is False or guard == "save"):
        raise TypeError(f"ui.fields(guard=) is True, False or \"save\" (Save and continue, Discard, Back to editing); "
                        f"got {guard!r}")
    return Fields(kinds._many(items), submit, submit_label, kinds._many(buttons), missing, workspace, visible,
                  enter_submits, _given_checks("ui.fields", checks), guard)


def check(words: str, holds: Any, *, fields: Any) -> rules.Check:
    """A rule across a form's fields, judged on the server: ``ui.check("A deadline after the date", lambda values:
    values["deadline"] > values["date"], fields=["deadline", "date"])`` in ``ui.form(checks=[...])`` or
    ``ui.fields(checks=[...])``.

    ``holds(values)`` gets the form's values as the submit does (each read by its field's own rules) and returns
    whether the rule is kept. It is judged only once every field in ``fields=`` holds a value that passed its own
    rules -- an empty field is "Still missing:" by itself, a wrong one is marked by its kind -- so it may compare them
    without guarding against ``None``. ``words`` say what is missing while it is not kept: the press marks them at the
    first of ``fields=`` (the handler does not run), and ``ui.form(missing=True)`` lists them in its "Still missing:"
    line as the person types, after the empty fields. A button beside the submit with ``needs=`` judges only the rules
    whose fields it all needs. A rule gets a copy of the values: changing them changes nothing the handler
    receives. A rule that raises is the project's mistake: logged once per form opening, and the form is not taken.
    """
    if not isinstance(words, str) or not words.strip():
        raise TypeError(f"ui.check(words, holds, fields=) takes first what is missing while the rule is not kept, such "
                        f"as \"A deadline after the date\"; got {words!r}")
    if not callable(holds):
        raise TypeError(f"ui.check({words!r}, holds) takes a function of the form's values returning whether the rule "
                        f"is kept: lambda values: values[\"deadline\"] > values[\"date\"]; got {holds!r}")
    try:
        inspect.signature(holds).bind({})
    except (TypeError, ValueError) as wrong:
        raise TypeError(f"ui.check({words!r}, holds) is called with the form's values only: `def holds(values)`; "
                        f"got {holds!r}") from wrong
    named = [fields] if isinstance(fields, str) else fields
    if not isinstance(named, (list, tuple)) or not named or not all(isinstance(one, str) and one for one in named):
        raise TypeError(f"ui.check({words!r}, fields=) names the fields the rule reads, by their keys: "
                        f"fields=[\"deadline\", \"date\"]; got {fields!r}")
    return rules.Check(words.strip(), holds, tuple(dict.fromkeys(named)))


def _given_checks(where: str, checks: Any) -> tuple:
    """``checks=`` of ``ui.form`` / ``ui.fields``: ``ui.check``s only."""
    given = kinds._many(checks)
    for one in given:
        if not isinstance(one, rules.Check):
            raise TypeError(f"{where}(checks=) holds ui.check(...)s: ui.check(\"A deadline after the date\", "
                            f"lambda values: ..., fields=[\"deadline\", \"date\"]); got {one!r}")
    return tuple(given)


def _checks(ctx: Build, checks: tuple, fields: list) -> tuple:
    """A form's rules, each naming only fields the form holds."""
    held = {one.key for one in fields}
    for one in checks:
        unknown = [key for key in one.fields if key not in held]
        if unknown:
            raise ctx.fail(f"the rule `{one.words}` reads `{unknown[0]}`, which is not a field of the form.",
                           "`ui.check(..., fields=)` names the form's fields by their keys: "
                           f"{', '.join(sorted(held))}.")
    return tuple(checks)


def _fieldset(component: rx.Component, shown: Any) -> rx.Component:
    """``component`` while ``shown`` holds; otherwise hidden, and what it holds left out of what the form
    sends."""
    hidden = rx.Var(_js_expr=f"!({shown})", _var_type=bool, _var_data=shown._get_all_var_data())
    return rx.el.fieldset(component, disabled=hidden,
                          style={"display": rx.cond(shown, "contents", "none"), "border": "0", "margin": "0",
                                 "padding": "0", "minWidth": "0"})


def _when(one: Any, control: rx.Component, held: dict) -> rx.Component:
    """The field's control, shown only while the field it depends on holds one of its values
    (``visible_when=``)."""
    if one.visible_when is None:
        return control
    other, allowed = Field.when(one)
    value = held[other]
    listed = rx.Var.create(list(allowed))
    data = rx.vars.VarData.merge(value._get_all_var_data(), listed._get_all_var_data())
    shown = rx.Var(_js_expr=f"((value, allowed) => Array.isArray(value) ? value.some((one) => allowed.includes(String(one)))"
                            f" : typeof value === 'boolean' ? allowed.includes(value ? 'true' : 'false')"
                            f" : allowed.includes(String(value ?? '')))({value}, {listed})", _var_type=bool, _var_data=data)
    return _fieldset(control, shown)


def _check_when(ctx: Build, one: Any, seen: dict) -> None:
    """Refuse a ``visible_when=`` that names no earlier field the browser holds a value of."""
    if one.visible_when is None:
        return
    other = one.visible_when[0]
    found = seen.get(other)
    if found is None:
        raise ctx.fail(f"field `{one.key}` is shown by `{other}`, which is not a field before it.",
                       f"`visible_when=(\"{other}\", ...)` names a choice or a box written before `{one.key}`.")
    if found.is_a not in _HELD_KINDS:
        raise ctx.fail(f"field `{one.key}` is shown by `{other}`, a field of the kind `{found.is_a}`.",
                       "`visible_when=` reads a choice, several choices or a box: its value is known while the user "
                       "edits. Show by another field, or check the value in the handler.")


def _controls(ctx: Build, handler: Any, fields: list, resets: list | None = None, held: dict | None = None,
              live: "Live | None" = None) -> list:
    """The controls of ``fields``, in order; a field with ``visible_when=`` shown by the one it names."""
    held = {} if held is None else held
    return [_when(one, one.control(ctx, handler, resets, held, live), held) for one in fields]


@dataclasses.dataclass(eq=False)
class Live:
    """A live form being drawn (a field's ``on_change=``, ``ui.form(missing=True)``): its DOM id, the handler that
    receives it, and the counter its fields add one to on every change (the browser's; never sent)."""

    form_id: str
    handler: Any
    changes: Any

    def bumped(self) -> rx.Var:
        """The event that counts one change: an ``on_mount``, or one of a list of events (a pick, Add, Remove)."""
        return self.changes.set_value(rx.Var(_js_expr="((n) => (Number(n) || 0) + 1)"))

    def setter(self, held: Any) -> rx.Var:
        """``held``'s setter that also counts the change: a controlled input's ``on_change``."""
        from rfds.components.inputs._shared import js_fn

        return js_fn(f"((value) => {{ ({held.set})(value); ({self.changes.set})((n) => (Number(n) || 0) + 1); }})",
                     held.set, self.changes.set)

    def on_input(self) -> rx.Var:
        """The form's ``onInput``: typing into any input the browser keeps (text, a number, a date and time) counts."""
        from rfds.components.inputs._shared import js_handler

        return js_handler(f"((e) => ({self.changes.set})((n) => (Number(n) || 0) + 1))", self.changes.set)

    def values(self) -> rx.Var:
        """What the form holds now, as its submit would send it (RFDS's ``rfdsFormEntries``)."""
        return form_values(self.form_id)

    def watchers(self) -> list:
        """What sends the form to the server: once as it mounts (the baseline), then 300 ms after the last change.

        Each live form waits on a timer of its own (keyed by its DOM id): Reflex's ``debounce`` keys its timer by the
        event's name, which every live form shares, so a change in one form would put off another's."""
        from rfds.components.inputs._shared import js_fn

        from lex.lex_app.reflex.ui.state import State

        form = rules.ident(self.handler)
        settled = held_in_browser("lexSettled", 0)
        slot = json.dumps(self.form_id)
        wait = js_fn(f"(() => {{ const timers = (window.lexLiveTimers ??= {{}}); clearTimeout(timers[{slot}]); "
                     f"timers[{slot}] = setTimeout(() => {{ delete timers[{slot}]; "
                     f"({settled.set})((n) => (Number(n) || 0) + 1); }}, {LIVE_DEBOUNCE_MS}); }})", settled.set)
        count, done = self.changes.value, settled.value
        changed = rx.cond(count.to(int) > 0, rx.el.span(key=count.to(str), on_mount=wait, hidden=True))
        sent = rx.cond(done.to(int) > 0, rx.el.span(key=done.to(str), hidden=True,
                                                    on_mount=State.ui_form_live(form, self.values(), False)))
        return [rx.el.span(on_mount=State.ui_form_live(form, self.values(), True), hidden=True,
                           custom_attrs={"data-lex-live": form}), changed, sent]


def form_values(form_id: str) -> rx.Var:
    """What the form ``form_id`` (its DOM id) holds when the event is sent, as its submit would send it: RFDS's
    ``rfdsFormEntries``. Read by the browser at that moment, never stored."""
    from reflex_base.utils.imports import ImportVar
    from rfds._vendor.wrappers.form_root import _form_js

    return rx.Var(_js_expr=f"((() => {{ const form = document.getElementById({json.dumps(form_id)}); "
                           f"return form ? rfdsFormEntries(form) : {{}}; }})())", _var_type=dict,
                  _var_data=rx.vars.VarData(imports={_form_js(): [ImportVar(tag="rfdsFormEntries")]}))


def aside(ctx: Build, handler: Any, buttons: tuple, receives: rules.Receives, form_id: str) -> list:
    """The buttons beside the form's submit (``buttons=``), drawn: each sends its ``@ui.action`` what the form holds
    now, without sending the form. Each handler is registered with the form's fields, checked as the submit's
    (``Receives.aside``: a problem shows at its field) against the submit's state (``Receives.owner``: its rows and
    options, whichever state the button's handler is on), marking nothing else."""
    import rfds

    drawn: list = []
    for index, given in enumerate(buttons):
        at = ctx.at(f"buttons[{index}]")
        if not isinstance(given, vocab.Button):
            raise at.fail(f"`buttons=` got {called(given)}.",
                          "`buttons=` holds `ui.button(label, State.handler)`s, each an `@ui.action` taking `values`: "
                          "it runs with what the form holds, without sending it.")
        written = [name for name, value in (("to=", given.to), ("opens=", given.opens), ("ask=", given.ask or None),
                                            ("confirm=", given.confirm),
                                            ("needs=", None if isinstance(given.needs, tuple) else given.needs))
                   if value is not None] + (["its values"] if given.args or given.values else [])
        if written:
            raise at.fail(f"the button `{given.label}` in `buttons=` has {written[0]}.",
                          "A button beside the submit sends its handler what the form holds, and nothing else: write "
                          "`ui.button(\"Save as template\", State.save_template)`; a link or a dialog goes in "
                          "`actions=`.")
        fn = getattr(given.handler, "fn", None)
        if getattr(fn, "__ui_kind__", "") != "action":
            raise at.fail(f"the button `{given.label}` in `buttons=` runs {called(given.handler)}.",
                          "A button beside the submit runs an `@ui.action` taking `values` (a short handler: a "
                          "template saved, a check): `def save_template(self, values): ...`. Long work is the "
                          "submit's.")
        if rules.ident(given.handler) == rules.ident(handler):
            raise at.fail(f"the button `{given.label}` in `buttons=` runs the form's own submit.",
                          "The submit button is the form's already; `buttons=` names other handlers.")
        try:
            _receiver(at, given.handler)
        except Exception as wrong:
            raise at.fail(f"the button `{given.label}` in `buttons=` runs a handler that does not take only the "
                          "form's values.", "Write `def save_template(self, values): ...`.") from wrong
        judged = receives
        if isinstance(given.needs, tuple):      # it needs these fields filled; the others may be empty for it
            held = {one.key for one in receives.fields}
            unknown = [one for one in given.needs if one not in held]
            if unknown:
                raise at.fail(f"the button `{given.label}` in `buttons=` has `needs=` naming `{unknown[0]}`, which "
                              "is not a field of the form.",
                              f"`needs=` names the form's fields by their keys: {', '.join(sorted(held))}.")
            judged = dataclasses.replace(receives, fields=rules.needing(receives.fields, given.needs),
                                         checks=tuple(one for one in receives.checks
                                                      if set(one.fields) <= set(given.needs)))
        _register(at, given.handler, dataclasses.replace(judged, steps=(), dialog=False, live=False, live_row="",
                                                         aside=runs.key_of(handler), owner=handler.state_full_name,
                                                         where=f"`buttons=` of a form on page `{ctx.page}`"))
        # No placement of its own: ``ui.button`` showed the handler (``review.plain``), and a lockable step elsewhere
        # holding it is refused by ``_register`` above (other fields) or by the submit's own placement.
        attrs = {"data-lex-form-button": given.handler.fn.__name__}
        drawn.append(rfds.button(say(given.label), type="button", intent="secondary",
                                 loading=runs.running(given.handler), on_click=given.handler(form_values(form_id)),
                                 custom_attrs=attrs, **vocab.exclusive_why_not(ctx, given.handler, {})))
    return drawn


def live_of(ctx: Build, handler: Any, receives: rules.Receives, form_id: str, fields: list,
            missing: bool = False, dialog: int | None = None) -> "Live | None":
    """The form ``handler`` receives (``receives``, as registered) as a live form, when it is one: its ``on_change=``
    handlers checked and registered (with the form's fields, read in live mode) and the form recorded for
    ``State.ui_form_live``; ``None`` for a form that is not live, which is drawn as before. ``dialog``: the form is a
    ``ui.dialog``'s, whose submit takes that many values before ``values`` -- its ``on_change=`` handlers take them
    too (the values held for the open dialog: the record it is for)."""
    from lex.lex_app.reflex.ui import table_actions

    changing = [one for one in fields if isinstance(one, Field) and one.on_change is not None]
    in_rows = [(repeat, one) for repeat in fields if isinstance(repeat, Repeat) for one in repeat.fields
               if one.on_change is not None]
    if not changing and not missing and not in_rows:
        return None
    pairs = []
    for one in changing:
        at = ctx.at(f"{ctx.slot}.{one.key}.on_change" if ctx.slot else f"{one.key}.on_change")
        if rules.ident(one.on_change) == rules.ident(handler):
            raise at.fail(f"field `{one.key}` has `on_change=` its form's own submit.",
                          "The submit runs when the form is sent; `on_change=` names another `@ui.action`, run while "
                          "the form is filled in: `def region_changed(self, values): ...`.")
        before = int(dialog or 0)
        try:
            _receiver(at, one.on_change, also=before)
        except Exception as wrong:
            if before:
                raise at.fail(f"field `{one.key}` of a dialog has `on_change=` {called(one.on_change)}, which does not "
                              f"take the dialog's {before} value{'' if before == 1 else 's'} and then `values`.",
                              "In a dialog, `on_change=` takes the values the dialog holds (the record it is for) "
                              "before `values`, as its submit does: `def fund_changed(self, key, values): ...`.") \
                    from wrong
            raise at.fail(f"field `{one.key}` has `on_change=` {called(one.on_change)}, which does not take the form's "
                          "values.", "`on_change=` names an `@ui.action` taking only `values`: "
                                     "`def region_changed(self, values): ...`.") from wrong
        _register(at, one.on_change, dataclasses.replace(
            receives, steps=(), dialog=False, live=True, live_dialog=rules.ident(handler) if dialog is not None else "",
            owner=handler.state_full_name, where=f"`on_change=` of `{one.key}` on page `{ctx.page}`"))
        pairs.append((one.key, one.on_change))
    rows = []
    for repeat, one in in_rows:
        at = ctx.at(f"{ctx.slot}.{repeat.key}.{one.key}.on_change" if ctx.slot else f"{repeat.key}.{one.key}.on_change")
        if dialog is not None:
            raise at.fail(f"the field `{one.key}` of a `ui.repeat({repeat.key!r})` row in a dialog has `on_change=`.",
                          "In a dialog, put `on_change=` on a field of the dialog: its handler takes the dialog's "
                          "values and `values`, whose rows it reads.")
        if rules.ident(one.on_change) == rules.ident(handler):
            raise at.fail(f"the field `{one.key}` of a row has `on_change=` its form's own submit.",
                          "The submit runs when the form is sent; `on_change=` names another `@ui.action`, run for the "
                          "row that changed: `def item_changed(self, row, values): ...`.")
        try:
            _receiver(at, one.on_change, also=1)
        except Exception as wrong:
            raise at.fail(f"the field `{one.key}` of a `ui.repeat({repeat.key!r})` row has `on_change=` "
                          f"{called(one.on_change)}, which does not take the row and the form's values.",
                          "A row's `on_change=` names an `@ui.action` taking the row's place in "
                          f"`values[{repeat.key!r}]` and then `values`: `def item_changed(self, row, values): ...`.") \
                from wrong
        _register(at, one.on_change, dataclasses.replace(
            receives, steps=(), dialog=False, live=True, live_row=repeat.key, owner=handler.state_full_name,
            where=f"`on_change=` of `{repeat.key}.{one.key}` on page `{ctx.page}`"))
        rows.append((repeat.key, one.key, one.on_change))
    rules.live(handler, on_change=pairs, missing=missing, where=table_actions.where(ctx), dialog=dialog is not None,
               rows=rows)
    return Live(form_id, handler, held_in_browser("lexChanges", 0))


@dataclasses.dataclass(eq=False)
class Step:
    """One step: of a wizard (a title and its fields), or of a page (``ui.steps``: a title, its body, its
    marks)."""

    title: Any
    fields: tuple = ()
    body: tuple = ()
    done: Any = None
    locked: Any = None


def step(title: str, *, fields: Any = None, body: Any = None, done: Any = None, locked: Any = None) -> Step:
    """One step: ``fields=`` makes it a wizard's step, ``body=`` a page's step.

    A wizard's: ``ui.form(steps=[ui.step("Details", fields=[...]), ...])`` -- one form shown a step at a time.
    A page's: ``ui.steps([ui.step("Review", body=[...], done=State.reviewed,
    locked=State.why_review_waits)])`` -- ``done=`` a state value true once the step is done, ``locked=`` a
    state value holding why it cannot be opened yet (``""`` when it can), each a field or a computed var (an
    expression is refused when the page is built: the server reads the lock as the browser shows it). A step
    has one or the other: both are refused.
    """
    if not isinstance(title, str) or not title:
        raise TypeError(f"ui.step() takes its title first, a sentence; got {title!r}")
    if (fields is None) == (body is None):
        raise TypeError(f"ui.step({title!r}) takes `fields=` (a wizard's step) or `body=` (a step of ui.steps), one "
                        "of them.")
    if fields is not None and (done is not None or locked is not None):
        raise TypeError(f"ui.step({title!r}, fields=...) is a wizard's step: `done=` and `locked=` go with `body=`, "
                        "a step of ui.steps.")
    return Step(title, kinds._many(fields), kinds._many(body), done, locked)


def _fields(ctx: Build, given: Any, seen: dict | None = None) -> list:
    """The fields of one slot, each checked; a key may be used once in a form."""
    found = take(ctx, given, (Field, Repeat, FieldRows), f"`{ctx.slot.split('[')[0].split('.')[-1]}=` holds {_FIELD}.")
    seen = {} if seen is None else seen
    for one in found:
        one.check(ctx)
        if one.key in seen:
            raise ctx.fail(f"two fields have the key `{one.key}`.",
                           "The handler finds each value under its field's key: give each field its own.")
        _check_when(ctx, one, seen)
        seen[one.key] = one
    return found


def _receiver(ctx: Build, handler: Any, also: int = 0) -> Any:
    """``handler`` checked to be one that can receive values: an action or a job taking ``values`` last."""
    fn = getattr(handler, "fn", None)
    body = getattr(fn, "__ui_fn__", None)
    name = ".".join(body.__qualname__.split(".")[-2:]) if body is not None else ""
    if body is None or getattr(fn, "__ui_kind__", "") not in ("action", "job"):
        got = f"`{name}`, which is an `@ui.{fn.__ui_kind__}`" if body is not None else called(handler)
        raise ctx.fail(f"got {got}.", "The values go to a handler declared with `@ui.action` or `@ui.job`: "
                                      "`def create(self, values): ...`.")
    names = list(inspect.signature(body).parameters)[1:]
    if len(names) != also + 1 or names[-1] != rules.VALUES:
        before = "".join(f", {one}" for one in names[:also]) if len(names) >= also else ", key" * also
        raise ctx.fail(f"`{name}` takes ({', '.join(['self', *names])}).",
                       f"It receives what was entered as its last argument, called `values`: "
                       f"`def {body.__name__}(self{before}, values): ...`; `values[\"name\"]` is the field "
                       f"`ui.field(\"name\")`.")
    built_after(ctx, handler)             # a form's or a dialog's submit: the job's follow-up beside it (O-5)
    return handler


def built_after(ctx: Build, handler: Any) -> None:
    """Build the dialogs ``handler`` opens after it (``@ui.job(opens_after=)``) beside the page ``ctx`` builds, as a
    page's ``overlays=`` would: wherever the job runs from -- a button, a form's or a dialog's submit, a dialog's
    button or load (G75, O-5)."""
    from lex.lex_app.reflex.ui import handlers as ui_handlers
    from lex.lex_app.reflex.ui.pages import dialogs

    for after in ui_handlers.opens_after(handler):
        dialogs.follow_up(ctx, after)


def _register(ctx: Build, handler: Any, receives: rules.Receives) -> None:
    try:
        rules.register(handler, receives)
    except ValueError as wrong:
        raise ctx.fail(str(wrong).split(". ")[0] + ".", "A handler receives one set of fields: give this one a "
                                                        "handler of its own.") from None


def missing_line(handler: Any, fields: list, checks: tuple = ()) -> rx.Component:
    """"Still missing: Name, Deadline" above a live form's submit button: the required fields the server found empty
    and the rules across fields it found not kept (``ui_missing``, keys only: a rule's is ``check.<n>``), worded with
    the fields' own labels and the rules' own words; nothing while none is."""
    from lex.lex_app.reflex.ui.state import State

    key = runs.key_of(handler)
    labels = rx.Var.create({**{one.key: one.words() for one in fields},
                            **{f"check.{index}": say(one.words) for index, one in enumerate(checks)}})
    listed = State.ui_missing.get(key, []).to(list[str])
    words = rx.Var(_js_expr=f"(({listed}) || []).map((one) => (({labels}) || {{}})[one] ?? one).join(', ')",
                   _var_type=str, _var_data=rx.vars.VarData.merge(listed._get_all_var_data(),
                                                                   labels._get_all_var_data()))
    return rx.cond(words != "", rx.el.p(say("Still missing:"), " ", words, class_name="rfds-field-hint",
                                        custom_attrs={"data-lex-missing": key}))


def footer(primary: Any, *others: Any, dialog: bool = False) -> rx.Component:
    """A form's or a dialog's buttons, as the look draws them: the others first (Cancel, Back, a form's own
    buttons), the primary action last, on the right (batch T).

    The bar says which it is (``data-lex-footer``): a dialog's sits on the right, a form's keeps its other buttons on
    the left and puts the primary at the right end. Cancel is a plain button (``type="button"``), so Enter still
    sends the form through its one submit button.
    """
    from rfds.components.inputs import form_actions

    return form_actions(*others, primary, custom_attrs={"data-lex-footer": "dialog" if dialog else "form"})


def _refusal(handler: Any) -> rx.Component:
    """The form's last refusal, above its submit button: RFDS's inline message, headed by its title."""
    import rfds

    from lex.lex_app.reflex.ui.state import State

    from lex.lex_app.reflex.ui import offers

    refusal = State.ui_refused.get(runs.key_of(handler), {})
    title, message = refusal.get("title", "").to(str), refusal.get("message", "").to(str)
    # Red: a value the form or dialog holds was refused, and it stays open to put it right (batch T; a refused
    # press -- a toast, a page -- stays amber). "alert": it is new, and the form did not do what was asked.
    said = rx.cond(title != "", rfds.inline_message(message, title=title, tone="danger", role="alert"),
                   rfds.inline_message(message, tone="danger", role="alert"))
    # The refusal's own button (ui.Refuse(action=)) under it, drawn once: the one event the refusal adds to the form.
    return rx.cond(message != "", rx.fragment(said, offers.place_button(runs.key_of(handler))))


def job_progress(handler: Any, *, named: bool = False, label: Any = None, stop: bool = True) -> rx.Component:
    """A job's progress while it runs, with a way to stop it: a form's submit, a ``ui.export`` card, a table's
    toolbar and ``ui.job_progress`` show it. ``label``: the words while the job has said nothing, and the job Stop
    names.

    Stop is offered only for a job that can stop (:func:`runs.can_stop`: it yields, or calls ``self.progress``).
    ``named``: several jobs may show their progress side by side (a table's), so the bar without a message and the
    Stop say which job they are about. While the start waits for the run of the page left to stop
    (``stop_on_leave``), the bar says so (:data:`runs.WAITING`)."""
    import rfds

    from lex.lex_app.reflex.ui.state import State

    key = runs.key_of(handler)
    fraction = State.ui_progress.get(key, 0.0)
    message = State.ui_progress_message.get(key, "")
    percent = rx.Var(_js_expr=f"Math.round(({fraction!s}) * 100)", _var_type=int,
                     _var_data=fraction._get_all_var_data())
    body = getattr(handler.fn, "__ui_fn__", handler.fn)
    # A job's declared words (``@ui.job(words=)``, G78) name its bar anywhere; side by side, else its button's.
    words = label if label is not None else runs.words_of(body) if named else runs.declared_words(body)
    idle = say(words) if words else say("Working")
    label = rx.cond(message == runs.WAITING, say(runs.WAITING_WORDS), rx.cond(message != "", message, idle))
    parts: list = [rfds.progress_bar(percent, label=label, indeterminate=fraction <= 0)]
    if stop and runs.can_stop(handler):           # ``stop=False``: a job that only watches (batch S, S17)
        attrs = {"aria-label": say("Stop {job}", job=say(words))} if words else {}
        parts.append(rfds.button(say("Stop"), on_click=runs.cancel(handler), custom_attrs=attrs))
    return rx.cond(runs.running(handler), rfds.stack(*parts))


#: The earlier name of :func:`job_progress`.
_progress = job_progress


@dataclasses.dataclass(eq=False)
class Form(kinds.Kind):
    title: Any
    load: Any = None
    fields: tuple = ()
    steps: tuple = ()
    submit: Any = None
    result: tuple = ()
    actions: tuple = ()
    tabs: bool = False
    keep: bool = False
    workspace: Any = None
    guard: Any = False                  # True: stay or leave; "save": Save and continue, Discard, Back to editing
    missing: bool = False
    buttons: tuple = ()
    enter_submits: bool = True
    draft: bool = False
    checks: tuple = ()

    def loads(self) -> tuple[list, list]:
        parts = [part for part in self.result if isinstance(part, kinds.Section)]
        return ([self.load] if self.load is not None else []), [part.load for part in parts if part.load is not None]

    def _steps(self, ctx: Build) -> list:
        """Per step, its title and its checked fields; a form without steps is one untitled step."""
        if bool(self.fields) == bool(self.steps):
            raise ctx.at("fields").fail("a form has `fields=` or `steps=`, one of them." if self.fields
                                        else "the form has no fields.",
                                        "Write `fields=[ui.field(\"name\"), ...]`, or for a wizard "
                                        "`steps=[ui.step(\"Details\", fields=[...]), ...]`.")
        if self.fields:
            return [(None, _fields(ctx.at("fields"), list(self.fields)))]
        given = take(ctx.at("steps"), list(self.steps), (Step,), "`steps=` holds `ui.step(title, fields=[...])`.")
        for index, one in enumerate(given):
            if one.body:
                raise ctx.at(f"steps[{index}]").fail(f"the step `{one.title}` has `body=`, a page's step, in a form.",
                                                     "A wizard's step holds fields: `ui.step(title, fields=[...])`; "
                                                     "steps with a body go in `ui.steps([...])`.")
        if len(given) < 2:
            raise ctx.at("steps").fail("a wizard with one step.", "One step is a form: write `fields=[...]`.")
        seen: dict = {}
        found = []
        for index, one in enumerate(given):
            fields = _fields(ctx.at(f"steps[{index}].fields"), list(one.fields), seen)
            if not fields:
                raise ctx.at(f"steps[{index}]").fail(f"the step `{one.title}` has no fields.",
                                                     "Give it `fields=[ui.field(...)]`, or leave the step out.")
            found.append((one.title, fields))
        return found

    def _result(self, ctx: Build) -> list:
        """What the page shows after a successful submit, built."""
        import rfds

        parts = take(ctx, list(self.result), (*vocab.CONTENT, tables.Table, kinds.Section),
                     "`result=` holds what a section holds -- `ui.text`, `ui.table`, `ui.button`... -- or "
                     "`ui.section(title, ...)`s.")
        if self.tabs:
            return self._tabs(ctx, parts)
        built: list = []
        loose: list = []
        for index, part in enumerate(parts):
            if not isinstance(part, kinds.Section):
                loose.append(part)
                continue
            built.extend(kinds._stacked(ctx, loose))
            loose = []
            at = ctx.at(f"result[{index}]")
            built.append(shown(at, part.titled(at), part.visible))
        built.extend(kinds._stacked(ctx, loose))
        return built

    def _tabs(self, ctx: Build, parts: list) -> list:
        """The result with ``tabs=True``: what every tab shares, then RFDS's tabs, one per section."""
        import rfds
        from rfds.components.navigation import TabSpec

        sections = [part for part in parts if isinstance(part, kinds.Section)]
        if len(sections) < 2:
            raise ctx.fail(f"`tabs=True` shows the result's sections one at a time, and it has {len(sections)}.",
                           "Give `result=` two or more `ui.section(title, ...)`s, one per tab, or leave `tabs=` out.")
        first = parts.index(sections[0])
        after = [part for part in parts[first:] if not isinstance(part, kinds.Section)]
        if after:
            raise ctx.fail(f"{called(after[0])} comes after a section, and with `tabs=True` the sections are the tabs.",
                           "Put what every tab shares first, then the sections.")
        for index, part in enumerate(parts):
            if isinstance(part, kinds.Section):
                part.fixed(ctx.at(f"result[{index}]"), "a tab")
        titles = [part.title for part in sections]
        twice = sorted({title for title in titles if titles.count(title) > 1})
        if twice:
            raise ctx.fail(f"two sections are both called `{twice[0]}`.", "Give each tab's section its own title.")
        specs: list = []
        shown: dict = {}
        for index, (part, ident) in enumerate(zip(sections, kinds._section_ids(titles)), start=first):
            at = ctx.at(f"result[{index}]")
            if part.collapsed:
                raise at.fail(f"the section `{part.title}` is collapsed, and a tab is opened by its tab.",
                              "Leave `collapsed=` out.")
            needs, by_state = kinds.tab_visible(at, part, index == first)
            if by_state is not None:
                shown[ident] = by_state
            specs.append(TabSpec(value=ident, label_id=part.title, label_default=part.title,
                                 content=rx.el.div(part.body(at), id=ident), permission=needs))
        current = held_in_browser("lexTab", specs[0].value)
        tabs = kinds.hide_tabs(kinds._rfds(ctx, lambda: rfds.tabs(*specs, value=current.value, on_change=current.set,
                                                                  label=say("Result"))), shown)
        return [*kinds._stacked(ctx, parts[:first]), tabs]

    def _page(self, ctx: Build, width: str = "form") -> rx.Component:
        import rfds
        from rfds.components.inputs import form_scope, required_legend
        from rfds.components.navigation import StepSpec, stepper

        from lex.lex_app.reflex.ui.state import State

        if self.submit is None:
            raise ctx.at("submit").fail("the form has no `submit=`.",
                                        "Name the handler that receives the values: `submit=OrdersState.create`.")
        if isinstance(self.submit, vocab.Button):
            raise ctx.at("submit").fail("`submit=` got a `ui.button`.",
                                        "Name the handler itself: `submit=OrdersState.create`. The button is "
                                        "called after it (\"Create\").")
        handler = _receiver(ctx.at("submit"), self.submit)
        from lex.lex_app.reflex.ui.pages import steps as page_steps

        page_steps.placed(ctx.at("submit"), handler)    # a locked step's handler sits nowhere else
        key = runs.key_of(handler)
        title, actions, steps = self._title(ctx), self._buttons(ctx, lead=False), self._steps(ctx)
        every = [one for _, fields in steps for one in fields]
        wizard = len(steps) > 1
        space = self.workspace.name if self.workspace is not None else ""
        receives = rules.Receives(
            fields=tuple(one.expect(ctx.at("fields"), handler, space) for one in every),
            steps=tuple(tuple(one.key for one in fields) for _, fields in steps) if wizard else (),
            where=f"page `{ctx.page}`", checks=_checks(ctx.at("checks"), self.checks, every))
        _register(ctx.at("submit"), handler, receives)
        if self.tabs and not self.result:
            raise ctx.at("result").fail("`tabs=True` shows the result's sections one at a time, and it has 0.",
                                        "Give `result=` two or more `ui.section(title, ...)`s, one per tab, or leave "
                                        "`tabs=` out.")
        if self.load is not None:
            ctx = dataclasses.replace(ctx, under_load=True)

        form_id = slug(key)
        at = State.ui_step.get(key, 0)
        last = len(steps) - 1
        body: list = []
        if any(one.required for one in every):
            body.append(required_legend())
        held: dict = {}             # what the browser holds of each field, read by the fields after it
        live = live_of(ctx.at("fields"), handler, receives, form_id, every, self.missing)
        if self.guard == "save":
            if wizard or handler.fn.__ui_kind__ != "action":
                raise ctx.at("guard").fail("`guard=\"save\"` offers Save and continue on a "
                                           + ("wizard" if wizard else "job's form") + ".",
                                           "Save and continue sends the form and leaves once it succeeded: it needs "
                                           "one `@ui.action` submit, without steps. Write `guard=True` here.")
        if self.draft:
            from lex.lex_app.reflex.ui import drafts

            drafts.declare(key, form_id, [one.key for one in every
                                          if getattr(one, "draft", True) and one.is_a != "file"
                                          and not getattr(one, "searches", False)])
            _DRAFTING.append(form_id)
        try:
            with form_scope(form_id):
                groups = [_controls(ctx.at("fields"), handler, fields, held=held, live=live) for _, fields in steps]
        finally:
            if self.draft:
                _DRAFTING.pop()
        if wizard:
            # Every step's fields stay in the one form, the other steps hidden: it is sent whole, once.
            body.insert(0, kinds._rfds(ctx.at("steps"), lambda: stepper(
                [StepSpec(id=f"step-{index + 1}", label_id=text, label_default=text)
                 for index, (text, _) in enumerate(steps)], current=at, label=say("Steps"))))
            body.extend(rx.el.div(rfds.stack(*group), hidden=at != index) for index, group in enumerate(groups))
        else:
            body.extend(groups[0])
        name = say(handler.fn.__name__.replace("_", " ").capitalize())
        send = rfds.button(rx.cond(at < last, say("Continue"), name) if wizard else name, type="submit",
                           intent="primary", loading=runs.running(handler), **vocab.exclusive_why_not(ctx, handler, {}))
        buttons = [send]
        if wizard:
            if self.buttons:
                raise ctx.at("buttons").fail("a wizard has `buttons=`.",
                                             "A wizard's Continue judges one step at a time, and a button beside it "
                                             "would act on steps not reached: give the form `fields=`, or put the "
                                             "action on the result.")
            buttons.append(rx.cond(at > 0, rfds.button(say("Back"), intent="tertiary", on_click=State.ui_step_back(key))))
        buttons.extend(aside(ctx.at("buttons"), handler, self.buttons, receives, form_id))
        attrs: dict = _no_enter() if not self.enter_submits else {}
        if live is None:
            form = rfds.form(*body, _refusal(handler), footer(*buttons), id=form_id, on_submit=handler,
                             custom_attrs=attrs)
        else:
            missing = [missing_line(handler, every, self.checks)] if self.missing else []
            form = rfds.form(*body, _refusal(handler), *missing, footer(*buttons), *live.watchers(), id=form_id,
                             on_submit=handler, custom_attrs={"onInput": live.on_input(), **attrs})
        if self.draft:
            form = _drafted(form, form_id, handler, [one.key for one in every if one.key not in drafts._FORMS[key][1]])
        if self.guard == "save":
            form = rx.fragment(form, _save_guard(form_id, handler, self.draft))
        elif self.guard:
            form = rx.fragment(form, _guard(form_id, handler))
        # An exclusive run's working line above the form; what the submit and the actions said (ui.lines) under it.
        entry: list = [*kinds.working_line(ctx), form, *self._notices(ctx, also=[handler], working=False)]
        if handler.fn.__ui_kind__ == "job":
            entry.append(job_progress(handler))
        if self.keep:       # the user may have been away when its failure was toasted, or its result went
            # A refusal is already above the submit button, with its title (and kept across visits): not twice.
            problem = runs.failed(handler)
            refused = State.ui_refused.get(key, {}).get("message", "").to(str)
            entry.append(rx.cond((problem != "") & (refused == ""), rfds.inline_message(problem, tone="warning")))
        header = kinds._rfds(ctx, lambda: rfds.page_header(title=title, path=ctx.route or "/",
                                                            secondary_actions=actions))
        whole: list = [rfds.page(header, *entry, width=width)]     # a form is narrow (a calculation's: full, S10)
        if self.result:
            # Its tables are named by the form's title, which the page's heading already shows.
            after = dataclasses.replace(ctx.at("result"), under_load=True, caption=self.title, headed=True)
            # Its result takes the page's width: it is where the tables are.
            shown_after = self._result(after)
            whole.append(rx.cond(State.ui_done.get(key, False), rfds.page(rfds.stack(*shown_after))))
        else:
            shown_after = []
        if self.keep:
            rules.keep(handler, self._kept_states(ctx.at("result"), handler, shown_after))
        return kinds.states(ctx, self.load, rx.fragment(*whole), "rect")

    def _kept_states(self, ctx: Build, handler: Any, result: list) -> list:
        """The states a kept result lives in besides the submit handler's: those its tables read.

        Refuses a result that shows a field of the page's load's state (another state than the
        submit handler's) that the load resets on every visit: kept, the result would come back
        without it.
        """
        from lex.lex_app.reflex.ui.pages.rows_table import LexRowsTableState
        from lex.lex_app.reflex.ui.state import State as UiState

        read: dict[str, set] = {}
        for var in rx.fragment(*result)._get_vars(include_children=True):
            data = var._get_all_var_data()
            for name, names in (dict(data.field_dependencies) if data is not None else {}).items():
                read.setdefault(name, set()).update(names)
        states: list = []
        load_state = getattr(self.load, "state", None)
        for name, names in sorted(read.items()):
            try:
                cls = rx.State.get_class_substate(name)
            except Exception:  # noqa: BLE001 - not a state of this app's tree
                continue
            if issubclass(cls, LexRowsTableState):
                states.append(cls.owner)
                continue
            if cls is handler.state or cls is not load_state or not issubclass(cls, UiState):
                continue
            exempt = set(getattr(self.load.fn, "__ui_options__", {}).get("keep") or ())
            reset = sorted(field for field in names if field not in exempt and not field.startswith("ui_"))
            if reset:
                load = f"{cls.__name__}.{self.load.fn.__name__}"
                raise ctx.fail(f"the kept result shows {cls.__name__}.{reset[0]}, which the page's load {load} "
                               "resets on every visit: the result would come back without it.",
                               f"Keep it in {handler.state.__name__}, the state the form submits to (a kept form "
                               f"keeps that state's fields), or write `@ui.load(keep=(\"{reset[0]}\",))` on {load}.")
        return states


@functools.cache
def _form_parts() -> dict[str, type]:
    """lex-app's own form helpers (``_js/lex_forms.jsx``), built on first use: declaring their asset reads the Reflex
    configuration."""
    from reflex_base.components.component import field as prop

    from lex.lex_app.reflex._js import asset_import

    class LexFormDraft(rx.Component):
        """Keeps a form's draft on the server and draws the form again from it (``ui.form(draft=True)``)."""

        library = asset_import("lex_forms.jsx")
        tag = "LexFormDraft"
        form_id: rx.Var[str] = prop(doc="The form's DOM id.")
        sent: rx.Var[int] = prop(doc="How often the form was sent with success: a new value forgets the draft.")
        skip: rx.Var[list[str]] = prop(doc="The fields a draft never holds, not even on its way to the server.")
        read: rx.Var[Any] = prop(doc="How the form is read: as its submit reads it (RFDS's rfdsFormEntries).")
        on_keep: rx.EventHandler[lambda values, sent, path: [values, sent, path]] = prop(
            doc="What the form holds 800 ms after a change, with its sends and its address.")
        on_ask: rx.EventHandler[lambda path: [path]] = prop(doc="Drawn, or moved: the server answers the address.")

    class LexFormGuard(rx.Component):
        """A form's leave question with Save and continue (``ui.form(guard="save")``)."""

        library = asset_import("lex_forms.jsx")
        tag = "LexFormGuard"
        form_id: rx.Var[str] = prop(doc="The form's DOM id.")
        snapshot_key: rx.Var[int] = prop(doc="A new value takes the clean snapshot again.")
        sent: rx.Var[int] = prop(doc="How often the form was sent with success.")
        answer: rx.Var[str] = prop(doc="The form's problems and refusal as text: a change is the server's no.")
        running: rx.Var[bool] = prop(doc="A send of the form is running: Save and continue waits for its answer.")
        offer_save: rx.Var[bool] = prop(doc="Offer Save and continue.")
        title: rx.Var[str] = prop(doc="The question.")
        description: rx.Var[str] = prop(doc="What leaving does.")
        stay_label: rx.Var[str] = prop(doc="Back to editing.")
        leave_label: rx.Var[str] = prop(doc="Discard.")
        save_label: rx.Var[str] = prop(doc="Save and continue.")
        read: rx.Var[Any] = prop(doc="How the form is read: as its submit reads it (RFDS's rfdsFormEntries).")
        on_discard: rx.EventHandler[lambda: []] = prop(doc="Runs before the page is left without sending.")

    for component in (LexFormDraft, LexFormGuard):
        component.__qualname__ = component.__name__
    return {"draft": LexFormDraft, "guard": LexFormGuard}


def _drafted(form: rx.Component, form_id: str, handler: Any, skipped: Any = ()) -> rx.Component:
    """``form`` keeping its draft on the server (G60): asked for once drawn, sent 800 ms after a change."""
    from lex.lex_app.reflex.ui.state import State

    key = runs.key_of(handler)
    return _form_parts()["draft"].create(form, form_id=form_id, sent=State.ui_sent.get(key, 0).to(int),
                                         skip=sorted(skipped), read=_form_reader(),
                                         on_keep=lambda values, sent, path: State.ui_draft_keep(key, values, sent,
                                                                                               path),
                                         on_ask=lambda path: State.ui_draft_ask(key, path))


def _form_reader() -> rx.Var:
    """RFDS's ``rfdsFormEntries``, the function a form's submit reads it with, as a value a component takes."""
    from reflex_base.utils.imports import ImportVar
    from rfds._vendor.wrappers.form_root import _form_js

    return rx.Var(_js_expr="rfdsFormEntries", _var_type=Any,
                  _var_data=rx.vars.VarData(imports={_form_js(): [ImportVar(tag="rfdsFormEntries")]}))


def _save_guard(form_id: str, handler: Any, draft: bool) -> rx.Component:
    """The leave question of ``ui.form(guard="save")`` (G57): Save and continue, Discard, Back to editing. The
    server's answer to Save and continue is ``ui_sent`` (sent: leave) or the form's problems and refusal (stay)."""
    from lex.lex_app.reflex.ui import forms as receiving
    from lex.lex_app.reflex.ui.state import State

    key = runs.key_of(handler)
    receiving.GUARDED.add(receiving.ident(handler))     # its navigation waits for the new snapshot (State.ui_go)
    done = State.ui_sent.get(key, 0)
    data = rx.vars.VarData.merge(done._get_all_var_data(), State.ui_visit._get_all_var_data())
    snapshot = rx.Var(_js_expr=f"((Number({done}) || 0) * 100000 + Number({State.ui_visit}))", _var_type=int,
                      _var_data=data)
    said = rx.vars.VarData.merge(State.ui_invalid._get_all_var_data(), State.ui_refused._get_all_var_data(),
                                 State.ui_failed._get_all_var_data())
    named = json.dumps(key)
    answer = rx.Var(_js_expr=f"JSON.stringify([(({State.ui_refused}) || {{}})[{named}] ?? null, "
                             f"Object.entries(({State.ui_invalid}) || {{}}).filter(([name]) => name.startsWith("
                             f"{json.dumps(key + '|')})), (({State.ui_failed}) || {{}})[{named}] ?? ''])",
                    _var_type=str, _var_data=said)
    return _form_parts()["guard"].create(
        form_id=form_id, snapshot_key=snapshot, sent=done.to(int), answer=answer, running=runs.running(handler),
        offer_save=True, read=_form_reader(),
        title=say("Leave without sending?"),
        description=say("What you entered has not been sent. Send it now, or leave it behind."),
        stay_label=say("Back to editing"), leave_label=say("Discard"), save_label=say("Save and continue"),
        **({"on_discard": State.ui_draft_drop(key)} if draft else {}))


def _guard(form_id: str, handler: Any) -> rx.Component:
    """RFDS's unsaved-changes guard on the form ``form_id``: reloading, closing the tab and in-app navigation
    (a link, a step of the page, Back) ask first while what is in the form differs from what it held when it
    opened or was last sent with success. The snapshot is taken again after each success (``ui_sent``) and on a
    new visit: a refused submit stays unsent."""
    from rfds.patterns.forms.guard import _guard_class

    from lex.lex_app.reflex.ui import forms as receiving
    from lex.lex_app.reflex.ui.state import State

    receiving.GUARDED.add(receiving.ident(handler))     # its navigation waits for the new snapshot (State.ui_go)
    done = State.ui_sent.get(runs.key_of(handler), 0)
    data = rx.vars.VarData.merge(done._get_all_var_data(), State.ui_visit._get_all_var_data())
    sent = rx.Var(_js_expr=f"((Number({done}) || 0) * 100000 + Number({State.ui_visit}))", _var_type=int,
                  _var_data=data)
    return _guard_class().create(
        when=rx.Var.create(False), form_id=form_id, snapshot_key=sent, title=say("Leave without sending?"),
        description=say("What you entered has not been sent. If you leave now, it is lost."),
        stay_label=say("Keep editing"), leave_label=say("Leave"))


def form(*, title: Any, load: Any = None, fields: Any = (), steps: Any = (), submit: Any = None,
         result: Any = (), actions: Any = (), tabs: bool = False, keep: bool = False, workspace: Any = None,
         guard: Any = False, overlays: Any = (), missing: bool = False, buttons: Any = (),
         enter_submits: bool = True, draft: bool = False, checks: Any = ()) -> Form:
    """Entering something, at once or in steps. A tool is a form with a ``result=``.

    ``fields=`` is a list of ``ui.field``; ``steps=[ui.step("Details", fields=[...]), ...]`` makes
    it a wizard instead. ``submit=`` names the handler -- an ``@ui.action``, or an ``@ui.job`` for
    long work -- that receives what was entered, once, as its ``values`` argument::

        @ui.action
        def create(self, values):
            orders.create(self.user.id, values["name"], values["amount"])
            return ui.goto(ui.address(order_list))

    Before the body runs lex-app checks every field (``required=``, and that the value is of the
    field's kind); a problem is shown at its field and the body does not run. The submit button is
    called after the handler (``create`` is "Create"), shows it running, and for a job its progress
    with a way to stop it. A refusal (``ui.Refuse``) is shown in the form, above the submit button,
    until the form is sent again; an unexpected failure is a toast, as for every handler.

    ``result=`` is what the page shows once the handler has succeeded, and until the form is sent
    again: what a section holds, or ``ui.section``\\ s. The handler keeps what the result shows in
    its state -- large data in a field whose name starts with ``_``, which stays on the server,
    personal data in a ``ui.private`` field -- and a ``@ui.rows`` handler reads it (a computed var
    may read a ``_`` field, never a private one: copy what the page shows into a field instead).
    ``actions`` are placed in the page header, none of them as the primary one: that is the
    submit button. ``tabs=True`` shows the result's sections one at a time, as on a record page:
    each section's title is its tab, and what comes before the first section is above the tabs.

    A new visit starts the form over: its result leaves. ``keep=True`` keeps the result when the
    user leaves the page and comes back -- a job that finished meanwhile shows what it found, one
    still running its progress -- for as long as what the result shows is kept. The one ``keep=True``
    is enough: the private fields of the submit handler's state, and of the states whose rows the
    result's tables read, stay across visits, and a load of those states does not reset them. A
    result that shows a field of another state, which the page's load resets, is refused when the
    page is built, saying what to write. A kept form also keeps its refusal above its submit
    button, shows its handler's last other failure under it, and says so when its result is no
    longer kept. What was typed is not kept by lex-app (it may be personal): to show it again,
    the handler sets a field and the input starts from it (a searched choice starts empty, also
    on a kept form)::

        @ui.job
        def build(self, values):
            self.customer = values["customer"]          # ui.field("customer", value=ReportState.customer)
            self._lines = invoices_of(self.user.id, values["customer"])

    ``workspace=`` is the ``ui.workspace`` a file field's files go to (``self.workspace(WS)`` in the handler
    finds them there; they stay until the area goes or the handler removes them); without it they go to
    lex-app's own area for forms and are deleted once the handler has finished with them. ``guard=True`` asks
    "Leave without sending?" before the page is left -- a reload, the tab closed, a link, another step --
    while the form holds what was not sent. ``overlays=[...]`` are raw components drawn beside the page (a raw
    dialog), as on ``ui.record``, and ``ui.dialog``\\ s a handler opens as its follow-up (``ui.open_dialog``).

    ``missing=True`` shows "Still missing: Name, Deadline" above the submit button as the person
    fills the form in: the required fields it shows (in a wizard, of the steps up to the open one)
    that hold nothing, worked out on the server from what the form holds, 300 ms after the last
    change. It helps; the submit still checks every field. A field's ``on_change=`` (``ui.field``)
    makes the form live in the same way.

    ``buttons=[ui.button("Save as template", State.save_template)]`` puts buttons beside the submit, each
    an ``@ui.action`` taking ``values``: it runs with what the form holds now, and the form is not sent.
    Each value is checked as the submit's (a problem shows at its field, and the handler does not run);
    nothing else is marked -- no result, the files stay in their fields -- and a refusal is a toast. Not
    on a wizard. For an action that needs nothing of the form, use ``actions=``. A button that runs
    on a half-filled form says which fields it needs: ``ui.button("Save draft", State.save_draft,
    needs=["title"])`` -- those must be filled, every other may be empty (each value is still read
    by its kind) -- so the submit's fields can stay ``required=True`` and ``missing=True`` names them.

    ``enter_submits=False``: Enter in a one-line input does not send the form (its button still does).

    ``checks=[ui.check("A deadline after the date", lambda values: values["deadline"] > values["date"],
    fields=["deadline", "date"])]``: rules across fields, judged on the server. At the press a rule
    that does not hold is marked at its first field, in its words, and the handler does not run;
    with ``missing=True`` it joins the "Still missing:" line as the person types. A rule is judged
    only once each of its fields holds a value that passed its own rules (an empty or a wrong one is
    said by the field itself).

    ``guard="save"`` asks "Save and continue", "Discard" or "Back to editing" before the page is
    left with unsent input: Save and continue sends the form as its button does and leaves only once
    it succeeded; a problem or a refusal keeps the person on the form. A reload or a closed tab gets
    the browser's own question. For an ``@ui.action`` submit, not a wizard.

    ``draft=True`` keeps what the person types as a draft on the server -- for this tab, this person
    and this page's address only, never in the browser's storage, kept as a ``ui.private`` value is
    (60 minutes idle, 8 hours at most) -- and draws the form from it when the page is opened again, a
    reload included. It is dropped once the form is sent with success, on the guard's Discard, and
    when the person signs out. Files are not kept (a file field starts empty: the person drops them
    again), nor a choice searched on the server, nor a field marked ``ui.field(..., draft=False)`` --
    mark so anything as sensitive as a ``ui.private`` value (a one-time code). The submit checks
    restored values as any input.
    """
    if not isinstance(tabs, bool):
        raise TypeError(f"ui.form(tabs=) takes True or False; got {tabs!r}. `tabs=True` shows the result's sections "
                        "one at a time.")
    if not isinstance(keep, bool):
        raise TypeError(f"ui.form(keep=) is True or False; got {keep!r}")
    if not (guard is True or guard is False or guard == "save"):
        raise TypeError(f"ui.form(guard=) is True, False or \"save\" (Save and continue, Discard, Back to editing); "
                        f"got {guard!r}")
    for name, given in (("missing", missing), ("enter_submits", enter_submits), ("draft", draft)):
        if not isinstance(given, bool):
            raise TypeError(f"ui.form({name}=) is True or False; got {given!r}")
    if workspace is not None:
        from lex.lex_app.reflex.ui.workspace import Workspace

        if not isinstance(workspace, Workspace):
            raise TypeError(f"ui.form(workspace=) is a ui.workspace declared at module level; got {workspace!r}")
    if getattr(getattr(submit, "fn", None), "__ui_kind__", "") in ("action", "job"):
        from lex.lex_app.reflex.ui import review

        review.refuse_unreviewed(submit, "ui.form(submit=)",
                                 "A form sends what was entered straight to its submit; give the form an @ui.action "
                                 "or a plain @ui.job, and put the reviewed job on a ui.button of the page.")
        review.plain(submit, "a ui.form's submit=")
    return kinds.overlaid(Form(title, load, kinds._many(fields), kinds._many(steps), submit, kinds._many(result),
                               kinds._many(actions), tabs, keep, workspace, guard, missing, kinds._many(buttons),
                               enter_submits, draft, _given_checks("ui.form", checks)),
                          overlays)


def dialog(ctx: Build, button: Any) -> Any:
    """The dialog of a button with ``confirm=`` or ``ask=``; returns the event that opens it.

    One dialog per button as written, also for a button on every row of a table: the row's values
    are kept with the open dialog and passed on when it is answered.
    """
    import rfds
    from rfds.components.inputs import form_scope

    from lex.lex_app.reflex.ui.state import State

    handler, question = button.handler, button.confirm
    written = (rules.ident(handler), str(button.label), str(question), button.tone,
               tuple(one.key for one in button.ask if isinstance(one, Field)), tuple(str(one) for one in button.args))
    if written in ctx.asked:
        return ctx.asked[written]
    richer = question if isinstance(question, vocab.Confirm) else None      # ui.confirm(...): body, ticks
    if richer is not None:
        question = richer.question
        if richer.acknowledge and button.ask:
            raise ctx.fail(f"the button `{button.label}` has `ask=` and `ui.confirm(acknowledge=...)`: acknowledge= "
                           "and ask= would be two forms in one dialog.",
                           "Ask for the values and the ticks in one place: give `ask=` a required box, "
                           "`ui.field(\"told\", kind=\"bool\", required=True, label=\"I told the customer\")`.")
    # The question as written, encoded stably (a ui.confirm's body may hold sets, functions): its text is the cache's.
    ident = dialog_id(ctx, "ask", *written[:2], button.confirm, *written[3:])
    is_open = State.ui_asking == ident
    passed = [State.ui_asking_args[index] for index in range(len(button.args))]
    opening: list = []
    if question is not None:
        if isinstance(question, str) and vocab.check_question(question):
            raise ctx.fail(f"`confirm=` is `{question}`.",
                           "Ask what is about to happen, naming the action and its object, as a question: "
                           "`confirm=\"Close this order?\"`. The button to agree repeats the button's label.")
        question = say(question)
    explained: list = []                                # ui.confirm's body and its "cannot be undone"
    if richer is not None:
        from lex.lex_app.reflex.ui.pages import dialogs

        explained = dialogs._body(ctx.at(f"{ctx.slot}.confirm" if ctx.slot else "confirm"), richer.body)
        if richer.irreversible:
            explained.append(rx.text(say("This cannot be undone.")))
    danger = button.tone == "danger" or (richer is not None and richer.irreversible)
    if richer is not None and richer.acknowledge and not button.ask:
        return _acknowledged(ctx, button, richer, ident, is_open, question, explained, danger, written)
    if button.ask:
        _receiver(ctx, handler, also=len(passed))
        asked = _fields(ctx.at(f"{ctx.slot}.ask" if ctx.slot else "ask"), list(button.ask))
        for one in [*asked, *(row for repeat in asked if isinstance(repeat, Repeat) for row in repeat.fields)]:
            if getattr(one, "on_change", None) is not None:
                raise ctx.fail(f"the field `{one.key}` of the button `{button.label}`'s `ask=` has `on_change=`.",
                               "A button's `ask=` is a short dialog of a few values; a field that runs a handler as it "
                               "changes goes in a `ui.dialog(..., fields=[...])` or a `ui.form`.")
        _register(ctx, handler, rules.Receives(fields=tuple(one.expect(ctx, handler) for one in asked),
                                               where=f"the button `{button.label}` on page `{ctx.page}`", dialog=True))
        with form_scope(ident):
            controls = _controls(ctx, handler, asked, opening)
        send = rfds.button(say(button.label), type="submit", loading=runs.running(handler),
                           intent="danger" if danger else "primary", **vocab.exclusive_why_not(ctx, handler, {}))
        body = rfds.form(*explained, *controls, _refusal(handler),
                         footer(send, rfds.button(say("Cancel"), on_click=State.ui_ask_close(False)), dialog=True),
                         id=ident, on_submit=lambda data: handler(*passed, data))
        shown_dialog = kinds._rfds(ctx, lambda: rfds.dialog(body, open=is_open, on_open_change=State.ui_ask_close,
                                                            title=say(button.label), description=question))
    else:
        shown_dialog = kinds._rfds(ctx, lambda: rfds.confirm_dialog(
            open=is_open, on_open_change=State.ui_ask_close, title=question,
            body=rfds.stack(*explained) if explained else rx.fragment(),
            confirm_label=say(button.label), on_confirm=vocab.pressed([State.ui_ask_close(False), handler(*passed)]),
            tone="danger" if danger else "neutral"))
    own_words(ctx, button, shown_dialog)
    ctx.overlays.append(shown_dialog)
    ctx.asked[written] = [*opening, State.ui_ask(ident, list(button.args))]
    return ctx.asked[written]


def _button_named(button: Any, loop: tuple = ()) -> str:
    """A button as a sentence names it: by its label, or -- a label from the item, a state value -- by its handler."""
    if isinstance(button.label, str):
        return f"the button `{button.label}`"
    fn = getattr(getattr(button, "handler", None), "fn", None)
    name = getattr(getattr(fn, "__ui_fn__", fn), "__name__", "")
    text = str(button.label)
    whose = "comes from the item" if any(one in text for one in loop) else "is a state value"
    return f"a button whose label {whose}{f' (running `{name}`)' if name else ''}"


def own_words(ctx: Build, button: Any, shown_dialog: Any) -> None:
    """Refuse a dialog drawn once beside the page that uses the words of one item of a loop.

    A button in ``ui.each`` or a table's rows is drawn once per item, its ``confirm=``/``ask=`` dialog (or its job's
    review) once for all of them: the item's values are held with the open dialog, but its words -- the button's
    label, which names the dialog and its button, the question, a ``ui.confirm`` body, a field's start value -- are
    out of the loop's reach there (the page fails in the browser).
    """
    if not ctx.loop:
        return
    text = str(shown_dialog)
    for name in ctx.loop:
        if re.search(rf"(?<![\w$.\"']){re.escape(name)}(?![\w$\"'])", text):
            raise ctx.fail(f"{_button_named(button, ctx.loop)} is drawn for every item (`ui.each`, a table's rows "
                           "or their details), and its dialog once, beside the page, for all of them: it cannot show "
                           "the words of one item.",
                           "Give the button fixed words -- its label, its question, the body of `ui.confirm` -- and "
                           "put the item's values after the handler, which receives them: `ui.button(\"Remove\", "
                           "State.remove, item[\"id\"], confirm=\"Remove this item?\")`. To name the item, ask on a "
                           "page of its own (`ui.button(\"Remove\", to=item_page, key=item[\"id\"])`). A button "
                           "labelled with the item's value opens a `ui.dialog`, one for every item, which takes the "
                           "item's values: `ui.button(item[\"region\"], item[\"id\"], opens=CHOOSE)`.")


#: Dialog id -> (the button's handler, how many boxes it asks to tick): a ``ui.confirm(acknowledge=)`` dialog's,
#: as the page was built. The browser names the id; the server counts the ticks and hands the handler on.
_ACKNOWLEDGED: dict[str, tuple] = {}
#: Where such a dialog was built (a route, or ``part:<name>``) -> its ids: forgotten when it is built again.
_ACKNOWLEDGED_ON: dict[str, set[str]] = {}


def forget(where: str) -> None:
    """The page or part ``where`` is about to be built again: the confirmations its last build registered go."""
    for ident in _ACKNOWLEDGED_ON.pop(str(where or ""), ()):
        _ACKNOWLEDGED.pop(ident, None)


def acknowledged(ident: str) -> tuple | None:
    """(the handler, the number of boxes) of the ``ui.confirm(acknowledge=)`` dialog ``ident``; ``None`` if
    none."""
    return _ACKNOWLEDGED.get(str(ident or ""))


def _acknowledged(ctx: Build, button: Any, richer: Any, ident: str, is_open: Any, question: Any, explained: list,
                  danger: bool, written: tuple) -> list:
    """The dialog of a ``ui.confirm(acknowledge=)``: its boxes are a form sent to ``State.ui_confirm``, which
    counts them on the server and only then hands on the button's handler with the values held for the
    dialog."""
    import rfds
    from rfds.components.inputs import form_scope

    from lex.lex_app.reflex.ui.state import State

    handler = button.handler
    if getattr(getattr(handler, "fn", None), "__ui_kind__", "") not in ("action", "job"):   # nothing counts its ticks
        raise ctx.fail(f"the button `{button.label}` asks for ticks (`ui.confirm(acknowledge=...)`) before "
                       f"{called(handler)}.",
                       "The ticks are enforced on the server for a @ui.action or @ui.job: use a plain "
                       "`confirm=ui.confirm(...)` and check what matters in the handler, or give it a lex.ui handler.")
    opening: list = []
    boxes = [Field(f"ack_{index}", line, "bool", required=True) for index, line in enumerate(richer.acknowledge)]
    with form_scope(ident):
        controls = [one.control(ctx, handler, opening) for one in boxes]
    send = rfds.button(say(button.label), type="submit", intent="danger" if danger else "primary",
                       loading=runs.running(handler), **vocab.exclusive_why_not(ctx, handler, {}))
    body = rfds.form(*explained, *controls,
                     footer(send, rfds.button(say("Cancel"), on_click=State.ui_ask_close(False)), dialog=True),
                     id=ident, on_submit=lambda data: State.ui_confirm(ident, data))
    shown_dialog = kinds._rfds(ctx, lambda: rfds.dialog(body, open=is_open, on_open_change=State.ui_ask_close,
                                                        title=question))
    own_words(ctx, button, shown_dialog)
    ctx.overlays.append(shown_dialog)
    _ACKNOWLEDGED[ident] = (handler, len(boxes))
    from lex.lex_app.reflex.ui import table_actions

    _ACKNOWLEDGED_ON.setdefault(table_actions.where(ctx), set()).add(ident)
    ctx.asked[written] = [*opening, State.ui_ask(ident, list(button.args))]
    return ctx.asked[written]
