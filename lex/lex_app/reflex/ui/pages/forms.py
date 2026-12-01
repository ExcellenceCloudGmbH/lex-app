"""Forms: ``ui.field``, ``ui.step``, the ``ui.form`` page kind, and the dialog of a button that asks.

A form is submitted once, to one handler, which receives the values as a dictionary keyed by each
field's key. Nothing is sent while the user types. What the server checks before the handler's body
runs is in :mod:`lex.lex_app.reflex.ui.forms`; this module draws the fields with RFDS's inputs.
"""

from __future__ import annotations

import dataclasses
import datetime
import inspect
import re
from typing import Any, ClassVar

import reflex as rx

from lex.lex_app.reflex.ui import forms as rules
from lex.lex_app.reflex.ui import rows, runs
from lex.lex_app.reflex.ui.pages import kinds, tables, vocab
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
REPEAT_MOST = 50
#: Most files one file field takes at once (``max_files=``).
MOST_FILES = 20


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
        elif self.accept or self.max_mb is not None or self.max_files != 1 or self.file_check is not None:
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

            mb = float(self.max_mb if self.max_mb is not None else uploads.DEFAULT_MB)
            found = uploads.FileField(
                ident=self.file_id(handler), invalid=f"{runs.key_of(handler)}|{self.key}", accept=tuple(self.accept),
                max_bytes=int(mb * 1_000_000), max_files=int(self.max_files), check=self.file_check,
                space=space or uploads.forms_space(mb * int(self.max_files)).name,
                requires=handler.fn.__ui_options__.get("requires"))
            if uploads.declare(found, ctx.route):
                raise ctx.fail(f"file field `{self.key}` of `{runs.key_of(handler)}` takes other files elsewhere.",
                               "A handler receives one set of fields: give this form or button a handler of its own.")
            return rules.Expect(self.key, "file", bool(self.required), files=found.ident, many=self.max_files > 1,
                                when=self.when())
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
                            new=self.allow_new)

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

    def control(self, ctx: Build, handler: Any, resets: list | None = None, held: dict | None = None) -> rx.Component:
        """RFDS's input for the field's kind, with its label, its help and the server's message.

        ``resets`` collects the events that put the field back to its start value (a dialog opening again).
        ``held`` collects, by key, the value the browser holds while the user edits (a choice's, a box's): the
        fields after it read it (``visible_when=``, a search narrowed by the form's values).
        """
        import rfds
        from rfds.components.inputs._shared import client_state

        from lex.lex_app.reflex.ui.state import State

        kind, start = self.is_a, self._start()
        common: dict[str, Any] = {
            "name": self.key, "label": self.words(), "required": bool(self.required),
            "hint": say(self.help) if self.help is not None else None,
            "error": State.ui_invalid.get(f"{runs.key_of(handler)}|{self.key}", ""),
        }
        if kind == "text" and self.lines is not None:
            # A text area is as wide as the form: a note or a pasted list needs the room.
            return rfds.textarea(default_value=start, rows=self.lines, width="full", **common)
        if kind == "text":
            return rfds.text_input(default_value=start, **common)
        if kind == "number":
            return rfds.number_input(default_value=start, digits=6, **common)
        if kind == "year":
            return rfds.text_input(default_value=start, input_mode="numeric", max_length=4, width="xs", **common)
        if kind == "datetime":
            # RFDS 1.0.0 has no input for a day with a time: the browser's own, in RFDS's field frame.
            shown = rx.input(type="datetime-local", name=self.key, default_value=start)
            carried = self._carried()
            if carried is None:
                return rfds.field(shown, **common)
            # The start itself goes beside what is shown (to the minute): sent back unchanged, the server takes it,
            # with its seconds and, in the hour a clock change repeats, the right one of the two (forms._unchanged).
            return rfds.field(rx.fragment(shown, rx.el.input(type="hidden", name=f"{self.key}{rules.CARRIED}",
                                                             value=carried)), **common)
        if kind == "file":
            return self._file(handler, common, resets)
        if self.searches:
            return self._searched(handler, common, resets, held)
        # The other inputs are RFDS's controlled ones. Their value is kept in the browser (a client
        # state) until the form is sent: nothing reaches the server while the user types.
        value_of = held
        held = client_state("lexField", start)
        if resets is not None:
            resets.append(held.set_value(start))
        if value_of is not None and kind in _HELD_KINDS:
            value_of[self.key] = held.value
        if kind == "money":
            from lex.lex_app.reflex.design import format_settings

            return rfds.money_input(value=held.value, on_change=held.set_value, allow_negative=True,
                                    currency=self.currency or format_settings()["base_currency"], **common)
        if kind == "percent":
            return rfds.percent_input(value=held.value, on_change=held.set_value, **common)
        if kind == "date":
            return rfds.date_input(value=held.value, on_change=held.set_value, width="sm", **common)
        if kind == "bool":
            return rfds.checkbox(checked=held.value, on_change=held.set_value, **common)
        options = self.choices(ctx, handler)[0]
        if self.allow_new:          # RFDS's combobox offers what was typed ("Use ...") beside the options
            return rfds.combobox(options=options, value=held.value, on_change=held.set_value, allow_custom=True,
                                 **common)
        short = isinstance(options, list) and len(options) <= DROPDOWN_OPTIONS
        if kind == "choices":
            # RFDS: a checkbox group for several of a short list, its multi-select above 12 options.
            pick = rfds.checkbox_group if short else rfds.multi_select
            # RFDS's multi-select has no way to empty it at once; the value is the browser's, so a
            # "Clear" beside it empties it there, shown while something is chosen.
            clear = rfds.button(say("Clear"), intent="tertiary", size="sm", on_click=held.set_value([]),
                                custom_attrs={"data-lex-clear": self.key})
            return rx.fragment(pick(options=options, value=held.value, on_change=held.set_value, **common),
                               rx.cond(held.value.to(list).length() > 0, clear))
        if short:
            return rfds.select(options=options, value=held.value, on_change=held.set_value, **common)
        return rfds.combobox(options=options, value=held.value, on_change=held.set_value, **common)

    def _searched(self, handler: Any, common: dict, resets: list | None, held: dict | None = None) -> rx.Component:
        """RFDS's combobox in its server-search mode, over the matches the server keeps for this field.

        The combobox shows and sends what it holds as its value. Here it holds the chosen match's
        label, under a name the server ignores; the id is held beside it and sent under the
        field's key. The first page of matches is asked for when the field appears.

        A rows handler that takes ``values`` gets the values the browser holds for the fields before this one
        (``held``): each search sends them, and when one of them changes the field empties and searches again.
        With ``allow_new=True`` what the user typed may be kept: ``<key>__new`` says it is the user's own.
        """
        import rfds
        from rfds.components.inputs._shared import client_state

        from lex.lex_app.reflex.ui.state import State

        ident = self.searched_id(handler)
        matches = State.ui_matches.get(ident, [])
        chosen, words = client_state("lexField", ""), client_state("lexWords", "")
        fresh = client_state("lexNew", False) if self.allow_new else None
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
            if fresh is not None:
                picked.append(fresh.set_value(rx.Var(_js_expr=f"({found} === undefined)", _var_type=bool,
                                                     _var_data=data)))
            return picked

        box = rfds.combobox(options=matches, on_search=ask, value=words.value, on_change=pick,
                            allow_custom=self.allow_new, **{**common, "name": f"{self.key}__shown"})
        parts: list = [box, rx.el.input(type="hidden", name=self.key, value=chosen.value)]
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

    def _file(self, handler: Any, common: dict, resets: list | None) -> rx.Component:
        """RFDS's drop zone, sending what is dropped to the server in chunks (Reflex's chunked upload), with a
        progress bar while it goes and the files the field holds, each with Remove.

        The browser names only the field's id and the visit; the server stages the files in the field's area.
        """
        import rfds
        from rfds.components.inputs._shared import client_state

        from lex.lex_app.reflex.ui import uploads
        from lex.lex_app.reflex.ui.state import State

        ident = self.file_id(handler)
        field = uploads._FIELDS[ident]
        upload_id = f"lex-upload-{slug(ident)}"
        progress = client_state("lexUpload", -1)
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
        return rx.fragment(zone, bar, listed, rx.el.input(type="hidden", name=f"{self.key}__files", value=ids))

    def _render(self, ctx: Build) -> rx.Component:
        raise ctx.fail(f"field `{self.key}` stands outside a form.",
                       "A field goes in `ui.form(fields=[...])`, a `ui.step(..., fields=[...])` or a button's `ask=[...]`.")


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
          visible_when: Any = None, allow_new: bool = False) -> Field:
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
    required; ``max_mb=`` (10 by default) and ``max_files=`` (1; up to 20) are its limits;
    ``check(name, head)`` receives the file's name and its first 8 KB and returns ``None`` to take
    it; a sentence, or a ``ui.Refuse`` returned or raised, refuses it. The handler receives a
    ``ui.StagedFile`` (``None`` when none), a list with ``max_files=`` above 1. A new visit drops
    what the field holds; a successful submit empties it. ``ui.preview(State.file)`` shows a
    staged PDF or image in the page.

    ``visible_when=("reason", "other")`` shows the field only while the field ``reason`` (an earlier
    choice or box) has that value -- or one of a list of values; hidden, its value arrives empty and
    ``required=`` is not asked. A searched choice's ``@ui.rows`` handler may take ``values``: what
    the earlier choices and boxes hold now, so one choice narrows another.

    ``allow_new=True`` on a choice lets the user keep what they typed when it is not an option: the
    handler receives ``{"value": ..., "new": True}`` for it, ``{"value": option, "new": False}``
    for an option.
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
    if max_mb is not None and (isinstance(max_mb, bool) or not isinstance(max_mb, (int, float)) or max_mb <= 0):
        raise TypeError(f"ui.field({key!r}, max_mb=) is the largest file in MB, a number above 0; got {max_mb!r}")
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
    return Field(key, label, kind, options, required, help, value, currency, lines, endings, max_mb, max_files, check,
                 visible_when, allow_new)


def _takes_two(fn: Any) -> bool:
    try:
        inspect.signature(fn).bind("name", b"head")
    except (TypeError, ValueError):
        return False
    return True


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
    is_a: ClassVar[str] = "repeat"
    allow_new: ClassVar[bool] = False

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
            _check_when(ctx, one, seen)
            seen[one.key] = one

    def expect(self, ctx: Build, handler: Any, space: str = "") -> rules.Expect:
        rows = tuple(one.expect(ctx, handler) for one in self.fields)
        when = Field.when(self) if self.visible_when is not None else ()
        return rules.Expect(self.key, "repeat", False, rows=rows, low=self.min, high=self.most, when=when)

    def control(self, ctx: Build, handler: Any, resets: list | None = None, held: dict | None = None) -> rx.Component:
        """Every row drawn, the ones not in the list the browser holds hidden and left out of what is sent.

        The rows are numbered as they are added; Remove takes a row out of the list, Add puts the next number
        in. Each row's field is sent as ``<key>.<number>.<field>``, and its message comes back under that
        name.
        """
        import rfds
        from rfds.components.inputs._shared import client_state, js_handler

        from lex.lex_app.reflex.ui.state import State

        start = max(self.min, 1)
        shown = client_state("lexRows", list(range(start)))
        after = client_state("lexNext", start)
        if resets is not None:
            resets.extend([shown.set_value(list(range(start))), after.set_value(start)])
        rows: list = []
        for number in range(self.most):
            row_held: dict = {}
            controls = []
            for one in self.fields:
                named = dataclasses.replace(one, key=f"{self.key}.{number}.{one.key}", label=one.label if one.label
                                            is not None else one.key.replace("_", " ").capitalize(),
                                            visible_when=None if one.visible_when is None else
                                            (f"{self.key}.{number}.{one.visible_when[0]}", one.visible_when[1]))
                controls.append(_when(named, named.control(ctx, handler, resets, row_held), row_held))
            present = rx.Var(_js_expr=f"(({shown.value}) || []).includes({number})", _var_type=bool,
                             _var_data=shown.value._get_all_var_data())
            many = rx.Var(_js_expr=f"(({shown.value}) || []).length > {self.min}", _var_type=bool,
                          _var_data=shown.value._get_all_var_data())
            take_out = rx.Var(_js_expr=f"(({shown.value}) || []).filter((one) => one !== {number})",
                              _var_type=list[int], _var_data=shown.value._get_all_var_data())
            # Screen readers hear which row: its place among the rows shown (rows are numbered as they are added).
            place = rx.Var(_js_expr=f"((({shown.value}) || []).indexOf({number}) + 1)", _var_type=int,
                           _var_data=shown.value._get_all_var_data())
            remove = rx.cond(many, rfds.button(say("Remove"), intent="tertiary", size="sm",
                                               on_click=shown.set_value(take_out),
                                               custom_attrs={"data-lex-remove-row": str(number),
                                                             "aria-label": say("Remove row {number}", number=place)}))
            attrs: dict = {"data-lex-row": str(number), "role": "group",
                           "aria-label": say("Row {number}", number=place)}
            if self.grow:       # typing into the last row adds an empty one under it
                attrs["onInput"] = js_handler(
                    f"(() => {{ const rows = ({shown.value}) || []; const next = {after.value}; "
                    f"if (rows[rows.length - 1] === {number} && next < {self.most}) "
                    f"{{ ({shown.set})([...rows, next]); ({after.set})(next + 1); }} }})",
                    shown.value, after.value, shown.set, after.set)
            row = rx.el.div(rfds.cluster(*controls, remove, gap="3", align="end"), custom_attrs=attrs)
            rows.append(_fieldset(row, present))
        add = rx.Var(_js_expr=f"[...(({shown.value}) || []), {after.value}]", _var_type=list[int],
                     _var_data=rx.vars.VarData.merge(shown.value._get_all_var_data(), after.value._get_all_var_data()))
        count = rx.Var(_js_expr=f"({after.value}) + 1", _var_type=int, _var_data=after.value._get_all_var_data())
        full = rx.Var(_js_expr=f"(({after.value}) >= {self.most})", _var_type=bool,
                      _var_data=after.value._get_all_var_data())
        adding = rfds.button(say(self.add_label) if self.add_label is not None else say("Add a row"), intent="secondary",
                             size="sm", icon="plus", on_click=[shown.set_value(add), after.set_value(count)],
                             disabled=full, custom_attrs={"data-lex-add-row": self.key})
        problem = State.ui_invalid.get(f"{runs.key_of(handler)}|{self.key}", "").to(str)
        heading = [rx.el.legend(self.words(), class_name="rfds-field-label")]
        if self.help is not None:
            heading.append(rx.el.p(say(self.help), class_name="rfds-field-hint"))
        return rx.el.fieldset(*heading, rfds.stack(*rows, gap="2"), rx.cond(problem != "", rfds.inline_message(
            problem, tone="danger")), adding, custom_attrs={"data-lex-repeat": self.key},
            class_name="rfds-form-section")

    def _render(self, ctx: Build) -> rx.Component:
        raise ctx.fail(f"`ui.repeat({self.key!r})` stands outside a form.",
                       "Rows go in `ui.form(fields=[...])`, a `ui.step(..., fields=[...])` or a dialog's `fields=`.")


def repeat(key: str, fields: Any, *, min: int = 1, max: int | None = None,  # noqa: A002 - the design's words
           add_label: Any = None, grow: bool = False, label: Any = None, help: Any = None,  # noqa: A002
           visible_when: Any = None) -> Repeat:
    """Rows of the same fields that the user adds and removes: ``ui.repeat("holders", [ui.field("name"),
    ui.field("share", kind="percent")], min=1, add_label="Add a holder")``.

    Use it for a list the user enters in one go -- the holders of an account, the lines of an order -- where
    each row is a few fields. The handler receives ``values["holders"]`` as a list of dicts, one per row, in
    order; each row's fields are checked like any field, and a row left empty is skipped. ``min=`` rows are
    drawn at the start (at least one), and fewer filled in is refused at the rows; ``max=`` is the most (20
    without it, at most 50; a ``min=`` above the rows drawn is refused). ``grow=True`` adds an empty row as the user types into the last one. A row holds
    text, numbers, dates, boxes and fixed choices; ``visible_when=`` inside a row reads that row. For rows the
    server keeps (records already saved), show a ``ui.table`` and ``row_actions=`` instead. The way out: a
    ``ui.custom_block`` with RFDS's inputs and an ``@ui.custom`` handler.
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
    return Repeat(key, kinds._many(fields), min, max, add_label, grow, label, help, visible_when)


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


def _controls(ctx: Build, handler: Any, fields: list, resets: list | None = None, held: dict | None = None) -> list:
    """The controls of ``fields``, in order; a field with ``visible_when=`` shown by the one it names."""
    held = {} if held is None else held
    return [_when(one, one.control(ctx, handler, resets, held), held) for one in fields]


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
    found = take(ctx, given, (Field, Repeat), f"`{ctx.slot.split('[')[0].split('.')[-1]}=` holds {_FIELD}.")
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
    return handler


def _register(ctx: Build, handler: Any, receives: rules.Receives) -> None:
    try:
        rules.register(handler, receives)
    except ValueError as wrong:
        raise ctx.fail(str(wrong).split(". ")[0] + ".", "A handler receives one set of fields: give this one a "
                                                        "handler of its own.") from None


def _refusal(handler: Any) -> rx.Component:
    """The form's last refusal, above its submit button: RFDS's inline message, headed by its title."""
    import rfds

    from lex.lex_app.reflex.ui.state import State

    refusal = State.ui_refused.get(runs.key_of(handler), {})
    title, message = refusal.get("title", "").to(str), refusal.get("message", "").to(str)
    # A warning, as the toast it replaces; "alert": it is new, and the form did not do what was asked.
    return rx.cond(message != "", rx.cond(
        title != "", rfds.inline_message(message, title=title, tone="warning", role="alert"),
        rfds.inline_message(message, tone="warning", role="alert")))


def job_progress(handler: Any, *, named: bool = False) -> rx.Component:
    """A job's progress while it runs, with a way to stop it: a form's submit, a ``ui.export`` card and a table's
    toolbar show it.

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
    words = runs.words_of(getattr(handler.fn, "__ui_fn__", handler.fn)) if named else ""
    idle = say(words) if words else say("Working")
    label = rx.cond(message == runs.WAITING, say(runs.WAITING_WORDS), rx.cond(message != "", message, idle))
    parts: list = [rfds.progress_bar(percent, label=label, indeterminate=fraction <= 0)]
    if runs.can_stop(handler):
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
    guard: bool = False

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
        from rfds.components.inputs._shared import client_state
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
        current = client_state("lexTab", specs[0].value)
        tabs = kinds.hide_tabs(kinds._rfds(ctx, lambda: rfds.tabs(*specs, value=current.value, on_change=current.set,
                                                                  label=say("Result"))), shown)
        return [*kinds._stacked(ctx, parts[:first]), tabs]

    def _page(self, ctx: Build) -> rx.Component:
        import rfds
        from rfds.components.inputs import form_actions, form_scope, required_legend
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
        _register(ctx.at("submit"), handler, rules.Receives(
            fields=tuple(one.expect(ctx.at("fields"), handler, space) for one in every),
            steps=tuple(tuple(one.key for one in fields) for _, fields in steps) if wizard else (),
            where=f"page `{ctx.page}`"))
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
        with form_scope(form_id):
            groups = [_controls(ctx.at("fields"), handler, fields, held=held) for _, fields in steps]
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
            buttons.append(rx.cond(at > 0, rfds.button(say("Back"), intent="tertiary", on_click=State.ui_step_back(key))))
        form = rfds.form(*body, _refusal(handler), form_actions(*buttons), id=form_id, on_submit=handler)
        if self.guard:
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
        whole: list = [rfds.page(header, *entry, width="form")]            # a form is narrow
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
         guard: bool = False, overlays: Any = ()) -> Form:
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
    dialog), as on ``ui.record``.
    """
    if not isinstance(tabs, bool):
        raise TypeError(f"ui.form(tabs=) takes True or False; got {tabs!r}. `tabs=True` shows the result's sections "
                        "one at a time.")
    if not isinstance(keep, bool):
        raise TypeError(f"ui.form(keep=) is True or False; got {keep!r}")
    if not isinstance(guard, bool):
        raise TypeError(f"ui.form(guard=) is True or False; got {guard!r}")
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
                               kinds._many(actions), tabs, keep, workspace, guard), overlays)


def dialog(ctx: Build, button: Any) -> Any:
    """The dialog of a button with ``confirm=`` or ``ask=``; returns the event that opens it.

    One dialog per button as written, also for a button on every row of a table: the row's values
    are kept with the open dialog and passed on when it is answered.
    """
    import rfds
    from rfds.components.inputs import form_actions, form_scope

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
        _register(ctx, handler, rules.Receives(fields=tuple(one.expect(ctx, handler) for one in asked),
                                               where=f"the button `{button.label}` on page `{ctx.page}`", dialog=True))
        with form_scope(ident):
            controls = _controls(ctx, handler, asked, opening)
        send = rfds.button(say(button.label), type="submit", loading=runs.running(handler),
                           intent="danger" if danger else "primary", **vocab.exclusive_why_not(ctx, handler, {}))
        body = rfds.form(*explained, *controls, _refusal(handler),
                         form_actions(send, rfds.button(say("Cancel"), on_click=State.ui_ask_close(False))),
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
                           "page of its own (`ui.button(\"Remove\", to=item_page, key=item[\"id\"])`).")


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
    from rfds.components.inputs import form_actions, form_scope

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
                     form_actions(send, rfds.button(say("Cancel"), on_click=State.ui_ask_close(False))),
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
