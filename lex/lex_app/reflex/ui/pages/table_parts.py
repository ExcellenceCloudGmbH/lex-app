"""What a ``ui.table`` over a ``@ui.rows`` handler adds for picking and seeing rows: selection with the toolbar's
actions, groups, details, chips and switches, a kept view, the data's own total row; and ``ui.cards``.

The rows stay on the server (``rows_table``): the browser gets the page it shows and names a row only by its key,
which the server checks against the rows the table holds before a handler is given it (``table_actions``).
"""

from __future__ import annotations

import dataclasses
import inspect
import threading
from typing import Any, Callable

import reflex as rx

from lex.lex_app.reflex.ui.pages.parts import Build, called, say, take

#: ``select=``'s values, as RFDS's ``data_table(selectable=)`` calls them.
SELECT = {"many": "multi", "one": "single"}
#: The most groups a table shows at first before "Show N more" (``more_after=``) is pointless.
MOST_AFTER = 200


# -- chips and switches --------------------------------------------------------------------------------------
@dataclasses.dataclass(frozen=True)
class Chips:
    """``ui.chips(name, options, counts=)``: one choice among a few, shown as chips; the rows handler gets it."""

    name: str
    options: tuple                      # ((value, label), ...) in order; the first is chosen at first
    counts: Any = None                  # a state value: {value: count}
    label: Any = None


@dataclasses.dataclass(frozen=True)
class SwitchFilter:
    """``ui.switch_filter(name, label)``: on or off; the rows handler gets it."""

    name: str
    label: Any
    visible_when: tuple = ()            # (the chips' name, the values that show it), G90
    hidden: str = ""                    # the empty table's line, "{count} closed hidden", G90


VIEW_PARTS = (Chips, SwitchFilter)


def _name(where: str, name: Any) -> str:
    if not (isinstance(name, str) and name.isidentifier()):
        raise ValueError(f"{where} takes a name first, the key the rows handler's `view` holds it under, such as "
                         f"\"scope\"; got {name!r}")
    return name


def chips(name: str, options: dict, *, counts: Any = None, label: Any = None) -> Chips:
    """One choice among a few, as chips above a table: ``ui.chips("scope", {"mine": "For me", "all": "All"})``.

    It goes in ``ui.table(filters=[...])``. The first option is chosen at first; the table's ``@ui.rows`` handler
    takes ``view`` and reads the choice there, ``view["scope"]`` (one of the keys), and is asked again when it
    changes. ``counts=State.scope_counts`` (a state value ``{"mine": 3, "all": 12}``) shows a count on each chip.
    ``label=`` names the group of chips for screen readers.

    Use chips for two to eight choices a person switches between often, which only the handler can answer
    ("For me"); a column's values are a dropdown (``filters=["status"]``). The way out: ``rfds.chip`` in a
    ``ui.custom_block`` with an ``@ui.custom`` handler.
    """
    where = "ui.chips("
    name = _name(where, name)
    if not isinstance(options, dict) or not 2 <= len(options) <= 8:
        raise TypeError(f"ui.chips({name!r}, options) takes 2 to 8 choices, {{value: label}}: "
                        "{\"mine\": \"For me\", \"all\": \"All\"}")
    pairs = []
    for value, words in options.items():
        if not (isinstance(value, str) and value) or not (isinstance(words, str) and words.strip()):
            raise TypeError(f"ui.chips({name!r}): each choice is a value and its label, both text; got "
                            f"{value!r}: {words!r}")
        pairs.append((value, words))
    if counts is not None and not isinstance(counts, rx.Var):
        raise TypeError(f"ui.chips({name!r}, counts=) takes a state value holding {{value: count}}, such as "
                        "counts=State.scope_counts")
    return Chips(name, tuple(pairs), counts, label)


def switch_filter(name: str, label: str, *, visible_when: Any = None, hidden: Any = None) -> SwitchFilter:
    """On or off above a table: ``ui.switch_filter("closed", "Show closed")``.

    It goes in ``ui.table(filters=[...])``. It starts off; the table's ``@ui.rows`` handler takes ``view`` and
    reads ``view["closed"]`` (``True`` or ``False``), and is asked again when it changes. Use it for one choice that
    widens or narrows what the handler returns. The way out: ``rfds.switch`` in a ``ui.custom_block``.

    ``visible_when=("queue", "open")`` (or a list of values) shows it only while the table's chips ``queue`` hold
    that value; otherwise the handler reads it off, whatever was switched. ``hidden="{count} closed hidden"``: when
    the handler returns no rows while the switch is off, the server asks it once more with the switch on and the
    table's empty state says these words under its ``empty=``, ``{count}`` the rows it would show.
    """
    name = _name("ui.switch_filter(", name)
    if not (isinstance(label, str) and label.strip()):
        raise TypeError(f"ui.switch_filter({name!r}, label) takes the words beside the switch: \"Show closed\"")
    when: tuple = ()
    if visible_when is not None:
        listed = visible_when[1] if isinstance(visible_when, tuple) and len(visible_when) == 2 else None
        values = tuple(listed) if isinstance(listed, (list, tuple)) else (listed,)
        if not (isinstance(visible_when, tuple) and len(visible_when) == 2 and isinstance(visible_when[0], str)
                and visible_when[0].isidentifier() and values and all(isinstance(one, str) and one for one in values)):
            raise TypeError(f"ui.switch_filter({name!r}, visible_when=) is (the chips' name, the value that shows it), "
                            f"such as visible_when=(\"queue\", \"open\"), or a list of values; got {visible_when!r}")
        when = (visible_when[0], values)
    if hidden is not None and not (isinstance(hidden, str) and "{count}" in hidden and "\n" not in hidden
                                   and len(hidden) <= 120):
        raise TypeError(f"ui.switch_filter({name!r}, hidden=) is the line an empty table says about the rows the switch "
                        f"hides, with {{count}} in it: hidden=\"{{count}} closed hidden\"; got {hidden!r}")
    return SwitchFilter(name, label, when, hidden or "")


# -- the card's toggle -----------------------------------------------------------------------------------------
@dataclasses.dataclass(frozen=True)
class Toggle:
    """``ui.toggle(field, handler, label=)``: a card's on/off switch."""

    field: str
    handler: Any
    label: Any = None


def toggle(field: str, handler: Any, *, label: Any = None) -> Toggle:
    """A card's switch: ``ui.cards(..., toggle=ui.toggle("enabled", State.set_enabled, label="On"))``.

    The switch shows the row's ``field`` (true or false). Turning it runs the handler with ``key`` (the card's row
    key, as text, checked on the server against the rows the cards hold) and ``on`` (the new value); the cards read
    their rows again after it, as a table does after a handler of its state. The handler runs only from its cards:
    used elsewhere too (a button, a form, another table's action) the page is refused when built -- give the other
    use a handler of its own.

    Use it for one on/off setting per item that applies at once (a rule enabled, a subscription paused); a setting
    that needs a reason or a confirmation is a button with ``ask=`` or ``confirm=``. The way out: ``rx.switch`` in a
    ``ui.custom_block`` with an ``@ui.custom`` handler (checking the key itself).
    """
    if not (isinstance(field, str) and field.isidentifier()):
        raise ValueError(f"ui.toggle() takes the row's field first, true or false, such as \"enabled\"; got {field!r}")
    if getattr(getattr(handler, "fn", None), "__ui_kind__", "") not in ("action", "job"):
        raise TypeError(f"ui.toggle({field!r}, handler) runs a @ui.action (or a @ui.job) taking `key` and `on`; "
                        f"got {called(handler)}")
    _takes(handler, ("key", "on"), f"ui.toggle({field!r}, ...)")
    from lex.lex_app.reflex.ui import review

    review.refuse_unreviewed(handler, f"ui.toggle({field!r}, ...)",
                             "A card's switch runs its handler as it is turned; put the job on a ui.button of the "
                             "card's actions, where its review asks before it runs.")
    return Toggle(field, handler, label)


def _takes(handler: Any, names: tuple, where: str) -> None:
    """``handler``'s body takes ``names`` first (after ``self``): what lex.ui gives it from the table."""
    body = getattr(handler.fn, "__ui_fn__", handler.fn)
    given = list(inspect.signature(body).parameters)[1:1 + len(names)]
    if tuple(given) != names:
        raise TypeError(f"{where}: {body.__qualname__} takes {', '.join(names)} first -- what the table gives it, "
                        f"checked on the server; it takes {', '.join(given) or 'nothing'}.")


def _view_only_with_views(ctx: Build, table: Any, button: Any) -> None:
    """A table's action that takes ``view`` -- what the person chose with the table's chips and switches -- needs a
    table that has some: otherwise ``view`` is always empty, which is a mistake in the handler or the table."""
    body = getattr(button.handler.fn, "__ui_fn__", button.handler.fn)
    if "view" in list(inspect.signature(body).parameters)[1:] and not table.views:
        raise ctx.fail(f"`{body.__qualname__}` takes `view`, and the table has no `ui.chips(...)` or "
                       f"`ui.switch_filter(...)`.",
                       "`view` is what the person chose with the table's chips and switches: add "
                       "`filters=[ui.chips(\"scope\", {...})]` to the table, or take no `view`.")


def view_only_when_held(ctx: Build, button: Any, where: str) -> None:
    """Refuse ``button`` -- a toolbar button without ``needs=``, or a row's button -- when its handler takes ``view``.

    Only a handler the table holds (a toolbar button with ``needs=``, a group action) is given ``view`` by the
    server, read from the table's state as the button is pressed. Any other button runs its handler with what the
    browser sends: its ``view`` would be the browser's (or missing), never the chips the person chose. A button
    whose own values reach ``view`` (``ui.button("Grid", State.show, "grid")``) passes it itself and is kept."""
    handler = getattr(button, "handler", None)
    fn = getattr(handler, "fn", None)
    if fn is None:
        return
    body = getattr(fn, "__ui_fn__", fn)
    try:
        names = list(inspect.signature(body).parameters)[1:]
    except (TypeError, ValueError):
        return
    if "view" in names and len(tuple(getattr(button, "args", ()) or ())) <= names.index("view"):
        # (a button that passes `view` itself, ``ui.button("Grid", State.show, "grid")``, gives its own value)
        raise ctx.fail(f"`{body.__qualname__}` takes `view`, and `{button.label}` is {where}: the server gives "
                       f"`view` only to an action the table holds, so this one would get what the browser sent.",
                       "Hold it in the table: a toolbar button with `needs=\"many\"` (the handler takes `keys` "
                       "first, then `view`) or a group action; pass the value from the button yourself; or take "
                       "no `view` and read what you need on the server.")


# -- ui.table(...)'s new options, checked where they are written --------------------------------------------
#: What a group row's cell may be (``group_cells=``), besides a function of the group's rows.
GROUP_CELLS = ("sum", "count")


def checked(*, select: Any, select_if: Any, actions: Any, group_by: Any, group_actions: Any, more_after: Any,
            expand: Any, expand_columns: Any, remember: Any, total_row: Any, sticky_header: Any,
            views: tuple, group_cells: Any = None, group_label: Any = None, group_tick: Any = False) -> dict:
    """``ui.table``'s family C options, each checked on its own; how they fit the table is checked when it is built."""
    from lex.lex_app.reflex.ui.pages import vocab

    if select is not None and select not in SELECT:
        raise ValueError(f"ui.table(select=) is \"many\" (a tick per row) or \"one\"; got {select!r}")
    for word, value in (("select_if", select_if), ("group_by", group_by)):
        if value is not None and not (isinstance(value, str) and value.isidentifier()):
            raise ValueError(f"ui.table({word}=) names a field of the rows; got {value!r}")
    acts = tuple(actions) if isinstance(actions, (list, tuple)) else (actions,)
    for one in acts:
        if not isinstance(one, (vocab.Button, vocab.Link)):
            raise TypeError(f"ui.table(actions=) holds ui.button(...)s and ui.link(...)s; got {called(one)}")
    grouped = tuple(group_actions) if isinstance(group_actions, (list, tuple)) else (group_actions,)
    for one in grouped:
        if not (isinstance(one, vocab.Button) and one.runs_handler is not None and one.opens is None
                and not one.args and one.needs is None):
            raise TypeError("ui.table(group_actions=) holds ui.button(label, State.handler)s; the handler takes "
                            f"`group`, the group's value; got {called(one)}")
        _takes(one.handler, ("group",), f"ui.table(group_actions=[ui.button({one.label!r}, ...)])")
    if more_after is not None and (isinstance(more_after, bool) or not isinstance(more_after, int)
                                   or not 1 <= more_after <= MOST_AFTER):
        raise ValueError(f"ui.table(more_after=) is how many rows a group shows before \"Show N more\": 1 to "
                         f"{MOST_AFTER}; got {more_after!r}")
    if remember is not None and remember != "browser":
        raise ValueError(f"ui.table(remember=) is \"browser\": the filters, chips and switches kept in this "
                         f"browser; got {remember!r}")
    if not isinstance(sticky_header, bool):
        raise TypeError(f"ui.table(sticky_header=) is True or False; got {sticky_header!r}")
    if group_cells is not None:
        if not isinstance(group_cells, dict) or not group_cells:
            raise TypeError(f"ui.table(group_cells=) takes {{column: \"sum\" | \"count\" | a function of the group's "
                            f"rows}}: group_cells={{\"amount\": \"sum\"}}; got {group_cells!r}")
        for name, how in group_cells.items():
            if not (isinstance(name, str) and name.isidentifier()):
                raise ValueError(f"ui.table(group_cells=) names columns; got {name!r}")
            if how not in GROUP_CELLS and not (callable(how) and not hasattr(how, "fn")):
                raise TypeError(f"ui.table(group_cells={{{name!r}: ...}}) is \"sum\", \"count\" or a function of the "
                                f"group's rows returning the value (lambda rows: ...); got {called(how)}")
    if not isinstance(group_tick, bool):
        raise TypeError(f"ui.table(group_tick=) is True or False: a tick on each group row; got {group_tick!r}")
    if group_label is not None and not (callable(group_label) and not hasattr(group_label, "fn")):
        raise TypeError(f"ui.table(group_label=) is a function of the group's first row returning ui.text, ui.status "
                        f"or ui.link: group_label=lambda row: ui.text(row[\"path\"]); got {called(group_label)}")
    cols = tuple(expand_columns) if isinstance(expand_columns, (list, tuple)) else (expand_columns,)
    names = [one.name for one in views]
    if len(set(names)) != len(names):
        raise ValueError(f"ui.table(filters=): two chips or switches are called {names[0]!r}; give each its own name")
    chips_of = {one.name: {value for value, _ in one.options} for one in views if isinstance(one, Chips)}
    for one in views:
        if isinstance(one, SwitchFilter) and one.visible_when:
            group, values = one.visible_when
            if group not in chips_of or not set(values) <= chips_of[group]:
                raise ValueError(f"ui.switch_filter({one.name!r}, visible_when={one.visible_when!r}) names chips of the "
                                 f"same table and values they offer; the table's chips are "
                                 f"{ {name: sorted(held) for name, held in chips_of.items()} }")
    if len([one for one in views if isinstance(one, SwitchFilter) and one.hidden]) > 1:
        raise ValueError("ui.table(filters=): one switch of a table may say hidden=: the empty table says one line.")
    return {"select": select, "select_if": select_if, "actions": acts, "group_by": group_by,
            "group_actions": grouped, "more_after": more_after, "expand": expand, "expand_columns": cols,
            "views": tuple(views), "remember": remember, "total_row": total_row, "sticky_header": sticky_header,
            "group_cells": tuple(dict(group_cells or {}).items()), "group_label": group_label,
            "group_tick": group_tick}


def model_refusals(ctx: Build, table: Any) -> None:
    """A model table reads one page at a time through the API: the options that need every row are refused."""
    used = [word for word, value in (("select=", table.select), ("group_by=", table.group_by),
                                     ("expand=", table.expand), ("total_row=", table.total_row),
                                     ("remember=", table.remember), ("actions=", table.actions),
                                     ("live=", table.live), ("group_actions=", table.group_actions),
                                     ("select_if=", table.select_if), ("more_after=", table.more_after),
                                     ("group_tick=", table.group_tick), ("group_cells=", table.group_cells),
                                     ("group_label=", table.group_label), ("expand_columns=", table.expand_columns))
            if value is not False and value not in (None, ())]
    if table.views:
        used.append("ui.chips / ui.switch_filter")
    if used:
        model = table.source
        raise ctx.fail(f"`{used[0]}` works on a table over a `@ui.rows` handler; this table reads the model "
                       f"{model.__name__} through the API, one page at a time.",
                       f"Read the rows in a `@ui.rows` handler and table that: `@ui.rows def "
                       f"{model._meta.model_name}s(self): return self.api.all({model.__name__})`, then "
                       f"`ui.table(State.{model._meta.model_name}s, ...)`.")


def unasked(ctx: Build, handler: Any, *, views: bool) -> None:
    """Refuse a table's rows handler that takes what the table never gives: ``key`` (a row's details handler), or
    ``view`` on a table without chips or switches."""
    from lex.lex_app.reflex.ui import rows as rows_mod

    if rows_mod.takes_key(handler):
        raise ctx.fail(f"the rows come from {handler.fn.__ui_key__}, which takes `key`: a row's details.",
                       "Give it to the table over the rows: `expand=State.lines, expand_columns=[...]`; the rows "
                       "come from a `@ui.rows` handler taking no `key`.")
    if rows_mod.takes_view(handler) and not views:
        raise ctx.fail(f"{handler.fn.__ui_key__} takes `view`, and the table has no chips or switches to give it.",
                       "Add them to `filters=[ui.chips(...), ui.switch_filter(...)]`, or leave `view` out.")


def rows_options(ctx: Build, table: Any, cols: list) -> dict:
    """The table state's configuration for the family C options, checked against the table; ``"fields"``: the row
    fields they read (sent to the browser with each row)."""
    from lex.lex_app.reflex.ui import rows as rows_mod
    from lex.lex_app.reflex.ui.pages import tables, vocab

    handler = table.source
    owner = handler.state
    unasked(ctx, handler, views=bool(table.views))
    fields: set[str] = set()
    out: dict[str, Any] = {}
    needing = [one for one in table.actions if isinstance(one, vocab.Button) and one.needs]
    if getattr(table, "ticked", None) is not None:  # the ticks are a field of the rows handler's own state
        from lex.lex_app.reflex.ui.pages.parts import state_field

        found = state_field(table.ticked)
        kind = getattr(getattr(found[0], found[1], None), "_var_type", None) if found else None
        if not table.select:
            raise ctx.fail("`ticked=` and the table's rows cannot be ticked.",
                           "Let rows be ticked: `ui.table(State.rows, select=\"many\", ticked=State.chosen)`.")
        if found is None or not issubclass(owner, found[0]) or kind != list[str]:
            raise ctx.fail(f"`ticked=` is {called(table.ticked)}.",
                           f"Give it a `list[str]` field of {owner.__name__}, the state of the rows handler: "
                           f"`chosen: list[str] = []`, then `ticked={owner.__name__}.chosen`.")
        out["ticked_field"] = found[1]
    if table.select:
        out["select"] = table.select
        if table.select_if:
            out["select_if"] = table.select_if
            fields.add(table.select_if)
    elif table.select_if or needing:
        what = "`select_if=`" if table.select_if else f"the button `{needing[0].label}` with `needs=`"
        raise ctx.fail(f"{what}, and the table has no `select=`.",
                       "Let rows be ticked: `ui.table(State.rows, select=\"many\", actions=[ui.button(\"Send\", "
                       "State.send, needs=\"many\")])`.")
    for one in needing:
        _takes(one.handler, ("keys",) if one.needs == "many" else ("key",),
               f"ui.button({one.label!r}, ..., needs={one.needs!r})")
    for one in (*needing, *table.group_actions):
        _view_only_with_views(ctx, table, one)
    if table.group_by:
        out["group_by"] = table.group_by
        out["more_after"] = int(table.more_after or 0)
        fields |= {table.group_by, "_group", "_count", "_open", "_more"}
        if table.group_cells:
            out["group_cells"] = _group_cells(ctx, table, cols)
            fields.add("_cells")
        if table.group_label is not None:
            part, seen = tables._record(table.group_label)
            if not isinstance(part, (vocab.Text, vocab.Status, vocab.Link)):
                raise ctx.fail(f"`group_label=` returned {called(part)}.",
                               "Return the second line of the group's label from its first row: `ui.text(...)`, "
                               "`ui.status(...)` or `ui.link(...)`.")
            out["group_first"] = tuple(sorted(seen))
            fields |= {*seen, "_first"}
        if table.group_tick:
            if table.select != "many":
                raise ctx.fail("`group_tick=True` and the table's rows cannot be ticked several at once.",
                               "A group's tick ticks all its rows: give the table `select=\"many\"`.")
            out["group_tick"] = True
            fields.add("_tickable")
    elif table.group_actions or table.more_after or table.group_cells or table.group_label is not None \
            or table.group_tick:
        given = ("group_actions=" if table.group_actions else "more_after=" if table.more_after
                 else "group_cells=" if table.group_cells else "group_label=" if table.group_label is not None
                 else "group_tick=")
        raise ctx.fail(f"`{given}` without `group_by=`.",
                       "Name the field that groups the rows: `group_by=\"folder\"`.")
    if table.expand is not None:
        if rows_mod.is_rows(table.expand):
            detail = table.expand
            if detail.state is not owner or not rows_mod.takes_key(detail):
                raise ctx.fail(f"`expand=` is {detail.fn.__ui_key__}, which is not a `@ui.rows` of "
                               f"{owner.__name__} taking `key`.",
                               f"Give the row's details from the table's own state: `@ui.rows def lines(self, key): "
                               f"...` on {owner.__name__}, then `expand={owner.__name__}.lines, "
                               "expand_columns=[...]`.")
            if not table.expand_columns:
                raise ctx.fail("`expand=` reads a row's details from a rows handler, and `expand_columns=` is empty.",
                               "Name the details' columns as a table's: `expand_columns=[\"item\", "
                               "ui.column(\"amount\", kind=\"money\", currency=\"EUR\")]`.")
            inner = [c if isinstance(c, tables.Column) else tables.Column(str(c)) for c in table.expand_columns]
            if any(c.show is not None or c.open is not None for c in inner):
                raise ctx.fail("an `expand_columns=` column has `show=` or `open=`.",
                               "A row's details show values: give each column a `kind=`.")
            out["expand_handler"] = detail.fn.__name__
            extra = [c.currency for c in inner if c.currency and not tables._CODE.fullmatch(c.currency)]
            out["expand_fields"] = tuple(dict.fromkeys([c.key for c in inner] + extra))
        elif callable(table.expand):
            parts, seen = tables._record(table.expand)
            parts = parts if isinstance(parts, (list, tuple)) else [parts]
            take(ctx.at("expand"), list(parts), vocab.CONTENT,
                 "`expand=lambda row: [...]` returns what a section holds: `ui.fact(\"Owner\", row[\"owner\"])`, "
                 "`ui.text(...)`.")
            fields |= seen
        else:
            raise ctx.fail(f"`expand=` got {called(table.expand)}.",
                           "Give a function of the row returning parts, `expand=lambda row: [ui.fact(\"Owner\", "
                           "row[\"owner\"])]`, or a `@ui.rows` handler taking `key` with `expand_columns=`.")
    elif table.expand_columns:
        raise ctx.fail("`expand_columns=` without `expand=`.",
                       "Give the rows handler that reads a row's details: `expand=State.lines`.")
    if table.views:
        if not rows_mod.takes_view(handler):
            raise ctx.fail(f"the table has chips or switches, and {handler.fn.__ui_key__} does not take `view`.",
                           f"Read what the person chose there: `@ui.rows def {handler.fn.__name__}(self, view): ... "
                           f"view[\"{table.views[0].name}\"]`.")
        columns = {c.key for c in cols}
        clash = [one.name for one in table.views if one.name in columns and one.name in table.filters]
        if clash:
            raise ctx.fail(f"`{clash[0]}` is both a column's filter and a chip or switch.", "Give the chips another name.")
        out["view_spec"] = tuple((one.name, "chips", tuple(value for value, _ in one.options)) if isinstance(one, Chips)
                                 else (one.name, "switch", ()) for one in table.views)
        when = tuple((one.name, *one.visible_when) for one in table.views
                     if isinstance(one, SwitchFilter) and one.visible_when)
        if when:                                # a switch for one chip's value: off in the view otherwise (G90)
            out["switch_when"] = when
        counted = next((one.name for one in table.views if isinstance(one, SwitchFilter) and one.hidden), "")
        if counted:                             # what the switch hides, counted when the rows are none (G90)
            out["hidden_switch"] = counted
    if rows_mod.takes_view(handler):
        out["takes_view"] = True
    if table.remember:
        if not (table.filters or table.views):
            raise ctx.fail("`remember=\"browser\"` and the table has no filters, chips or switches to keep.",
                           "Give it `filters=[...]`, or leave `remember=` out.")
        out["remember"] = True
    if table.total_row is not None:
        total = table.total_row
        if not rows_mod.is_rows(total) or total.state is not owner or rows_mod.takes_key(total) \
                or rows_mod.takes_search(total):
            raise ctx.fail(f"`total_row=` got {called(total) if not rows_mod.is_rows(total) else total.fn.__ui_key__}.",
                           f"Give a `@ui.rows` of {owner.__name__} returning the one total row: `@ui.rows def "
                           f"total(self): return [{{\"{cols[0].key}\": \"Total\", ...}}]`.")
        if table.totals:
            raise ctx.fail("`total_row=` and `totals=`: two total rows.",
                           "Keep `total_row=` for the data's own total, or `totals=` for lex-app's sum.")
        out["total_handler"] = total.fn.__name__
    out["fields"] = fields
    return out


def _group_cells(ctx: Build, table: Any, cols: list) -> tuple:
    """``group_cells=`` checked against the table's columns: ((column, "sum" | "count" | function), ...)."""
    from lex.lex_app.reflex.ui.pages import tables

    keys = {c.key: c for c in cols}
    for name, how in table.group_cells:
        if name not in keys:
            raise ctx.fail(f"`group_cells=` names {name}, which is not a column.",
                           f"Give a group row cells under the table's columns: {', '.join(keys)}.")
        if name == cols[0].key:
            raise ctx.fail(f"`group_cells=` names {name}, the first column, where the group's name stands.",
                           "Give the group its cells under the other columns; its name's second line is "
                           "`group_label=`.")
        if how == "sum" and keys[name].kind not in tables._NUMERIC:
            raise ctx.fail(f"`group_cells=` sums {name}, which is not a number.",
                           "Give the column kind=\"number\", \"money\" or \"percent\", or count its rows: \"count\".")
        if how == "count" and keys[name].kind not in (*tables._NUMERIC, None, "text"):
            raise ctx.fail(f"`group_cells=` counts the rows under {name}, a `{keys[name].kind}` column.",
                           "Put the count under a number or text column.")
    return tuple(table.group_cells)


# -- the toolbar ---------------------------------------------------------------------------------------------
def toolbar_actions(ctx: Build, table: Any, state: Any) -> list:
    """The table's ``actions=`` in its toolbar, the ticked rows' count with Clear first (``select=``)."""
    import rfds

    from lex.lex_app.reflex.ui import table_actions
    from lex.lex_app.reflex.ui.pages import vocab

    at = ctx.at("actions", "toolbar")
    held = dataclasses.replace(at, table_held=True)
    out: list = []
    if table.select:
        count = state.selection_count
        # "3 selected · Clear", as the look draws it: the count in semibold, Clear as a link (named in full for a
        # screen reader).
        out.append(rx.cond(count > 0, rfds.cluster(
            rx.el.span(say("{count, number} selected", count=count), class_name="rfds-bulk-bar-count",
                       custom_attrs={"data-lex-selected": "count"}),
            rx.el.span("·", custom_attrs={"aria-hidden": "true", "data-lex-selected": "dot"}),
            rfds.button(say("Clear"), intent="tertiary", on_click=state.clear_selection,
                        custom_attrs={"aria-label": say("Clear selection"), "data-lex-selected": "clear"}),
            gap="1")))
    first = True
    for one in table.actions:
        if isinstance(one, vocab.Button) and one.needs:
            many = one.needs == "many"
            token = table_actions.hold(ctx, one.handler, state, "keys" if many else "key")
            if many:
                reason = rx.cond(state.selection_count == 0, say("Choose a row in the table first."), "")
            else:
                reason = rx.cond(state.selection_count != 1, say("Choose one row."), "")
            # The first action on the ticked rows is the toolbar's primary one (blue), as the look draws it.
            out.append(dataclasses.replace(one, args=(token,), disabled=reason.to(str),
                                           primary=first and one.tone != "danger").build(held))
            first = False
            continue
        out.append(one.build(at))
    return [*out, *_job_progress(table)]


def _job_progress(table: Any) -> list:
    """The progress of each job the table's toolbar or group rows start -- or the dialog a toolbar button opens --
    while it runs, in the table's toolbar, as a form shows its submit's: a bar named after the job until it reports
    a message, and a Stop named after it when the job can stop (it yields or calls ``self.progress``)."""
    from lex.lex_app.reflex.ui import runs
    from lex.lex_app.reflex.ui.pages import vocab
    from lex.lex_app.reflex.ui.pages.forms import job_progress

    shown: dict[str, Any] = {}
    for one in (*table.actions, *table.group_actions):
        handler = one.runs_handler if isinstance(one, vocab.Button) else None    # a dialog's submit too
        if getattr(getattr(handler, "fn", None), "__ui_kind__", "") == "job":
            shown.setdefault(runs.key_of(handler), handler)
    return [job_progress(handler, named=True) for handler in shown.values()]


def views_bar(ctx: Build, state: Any, views: tuple) -> list:
    """The chips and switches above the table, each sending its value to the table's state: a group of chips with
    its name beside it, as a dropdown's, and a switch with its words after it. The toolbar puts them in its one row
    of filters (:func:`filter_row`)."""
    import rfds

    shown: list = []
    for one in views:
        if isinstance(one, Chips):
            first = one.options[0][0]
            current = state.view_chips.get(one.name, first).to(str)
            items = []
            for value, words in one.options:
                count = one.counts.to(dict).get(value, 0).to(int) if one.counts is not None else None
                items.append(rfds.chip(say(words), selected=current == value, count=count,
                                       on_click=state.set_chip(one.name, value),
                                       custom_attrs={"data-lex-chip": f"{one.name}:{value}"}))
            name = say(one.label) if one.label is not None else say(one.name.replace("_", " ").capitalize())
            group = rx.el.div(*items, role="group", class_name="rfds-filter-chips",
                              custom_attrs={"aria-label": name, "data-lex-chips": one.name})
            # The name shown as RFDS's side label shows a dropdown's: the group itself is named for screen readers.
            shown.append(rx.el.div(rx.el.span(name, class_name="rfds-field-label", custom_attrs={"aria-hidden": "true"}), group,
                                   class_name="rfds-field", custom_attrs={"data-rfds-label-position": "side"}))
        else:
            # A switch draws its words beside itself: RFDS's side label would put it in a second column.
            switch = rfds.switch(checked=state.view_switches.get(one.name, False).to(bool),
                                 on_change=lambda on, name=one.name: state.set_switch(name, on),
                                 name=f"{state.__name__}-{one.name}", label=say(one.label),
                                 width="sm")     # unique on a page of tables
            if one.visible_when:                # shown for its chips' value only; the server reads it so too (G90)
                group, values = one.visible_when
                first = next(chips.options[0][0] for chips in views if isinstance(chips, Chips) and chips.name == group)
                held = state.view_chips.get(group, first).to(str)
                shows = held == values[0]
                for value in values[1:]:
                    shows = shows | (held == value)
                switch = rx.cond(shows, switch)
            shown.append(switch)
    return shown


def filter_row(controls: list) -> rx.Component:
    """A table's filters -- dropdowns, date ranges, chips and switches -- as RFDS's filter bar: one row that wraps,
    every control on the row's centre line with RFDS's inline gap (``lex_rfds.css`` aligns it in the toolbar)."""
    return rx.el.div(*controls, role="group", class_name="rfds-filter-bar", custom_attrs={"aria-label": say("Filters")})


# -- the data table, drawn with the rows' groups and details ----------------------------------------------
def data_table(ctx: Build, table: Any, state: Any, **props: Any) -> rx.Component:
    """RFDS's ``data_table`` for a rows table: as it is, or -- for ``select_if=``, ``group_by=`` and ``expand=`` a
    rows handler -- drawn by RFDS's own builder with lex.ui's group rows, greyed ticks and details read on the
    server."""
    import importlib

    import rfds

    module = importlib.import_module("rfds.components.tables.data_table")
    if table.select:
        props.update(selectable=SELECT[table.select], selection_state=state)
    from lex.lex_app.reflex.ui import rows as rows_mod

    served = table.expand is not None and rows_mod.is_rows(table.expand)
    if table.expand is not None:
        props["expandable"] = _details(ctx, table, state) if served else _parts(ctx, table)
    first = next(iter(table._columns()), None)
    first_tag = first.tag if first is not None else None    # a tag beside the row's name (its link)
    if not (table.select_if or table.group_by or served or first_tag):  # (group cells, labels, ticks: group_by=)
        with _SWAP:             # never while another thread's build has its builder swapped in
            return rfds.data_table(state=state, **props)
    # One builder swapped in at a time, put back whatever happens -- and RFDS's own read under the same lock: read
    # while another thread's build has its builder swapped in, that one would be "put back" for good.
    with _SWAP:
        base = getattr(module, "_Builder", None)
        missing = [name for name in ("select_all", "select_cell", "disclosure_cell", "row", "body_cells", "row_id",
                                     "identity_text", *(("identity_cell",) if first_tag else ()))
                   if base is None or not callable(getattr(base, name, None))]
        code = getattr(getattr(module, "data_table", None), "__code__", None)
        if base is None or code is None or "_Builder" not in code.co_names:
            missing.insert(0, "a `_Builder` that `data_table` uses")
        if missing:
            raise _unread(missing[0])
        module._Builder = _builder(base, ctx, table, state, served, first_tag)
        try:
            return module.data_table(state=state, **props)
        finally:
            module._Builder = base


#: RFDS's data-table builder is swapped for one call at a time (a compile in one thread is the usual case). Re-entrant:
#: a table drawn while another's drawing holds the swap (in the same thread) must not wait on itself.
_SWAP = threading.RLock()


def _unread(what: str) -> RuntimeError:
    return RuntimeError(f"lex.ui: RFDS's data table is not built as lex.ui reads it (no {what}), so a table's groups, "
                        "details or greyed ticks cannot be drawn. lex.ui must be updated for this version of RFDS.")


def _parts(ctx: Build, table: Any) -> Callable[[Any], rx.Component]:
    import rfds

    at = ctx.at("expand")

    def draw(row: Any) -> rx.Component:
        parts = table.expand(row)
        parts = parts if isinstance(parts, (list, tuple)) else [parts]
        from lex.lex_app.reflex.ui.pages import kinds

        here = dataclasses.replace(at, loop=(*at.loop, str(row)))     # drawn once per row, as row_actions
        return rfds.stack(*kinds._stacked(here, list(parts)))

    return draw


def _detail_specs(table: Any) -> list[dict]:
    from rfds.components.tables import column as rfds_column
    from rfds.components.tables.columns import validate_columns

    from lex.lex_app.reflex.ui.pages import tables

    specs = []
    for c in table.expand_columns:
        c = c if isinstance(c, tables.Column) else tables.Column(str(c))
        options: dict[str, Any] = {}
        if c.currency is not None:
            options["ccy" if tables._CODE.fullmatch(c.currency) else "ccy_field"] = c.currency
        if c.digits is not None:
            options["digits"] = c.digits
        kind = tables._RFDS_KIND[c.kind or "text"]
        specs.append(rfds_column(c.key, tables._header(c), kind=kind, **options))
    return validate_columns(specs)


def _details(ctx: Build, table: Any, state: Any) -> Callable[[Any], rx.Component]:
    """A row's detail area: the rows its handler gave for the row's key, read on the server when it opened."""
    import rfds
    from rfds.components.tables.cells import render_value, tr
    from rfds.components.tables.sort_header import header_label

    specs = _detail_specs(table)

    def draw(row: Any) -> rx.Component:
        rid = row["id"].to(str)
        lines = state.details.get(rid, []).to(list[dict])
        error = state.detail_errors.get(rid, "").to(str)
        head = rx.el.thead(tr(*[rx.el.th(header_label(spec), scope="col", class_name="rt-TableColumnHeaderCell")
                                for spec in specs]))
        body = rx.el.tbody(rx.foreach(lines, lambda line: tr(*[render_value(spec, line) for spec in specs])))
        shown = rx.el.table(head, body, class_name="rt-TableRootTable rfds-detail-table",
                            custom_attrs={"data-lex-details": "rows"})
        return rx.cond(error != "", rfds.inline_message(error, tone="danger"),
                       rx.cond(lines.length() > 0, shown, rx.el.p(say("Nothing to show."), class_name="rfds-field-hint")))

    return draw


def _builder(base: type, ctx: Build, table: Any, state: Any, served: bool, first_tag: str | None = None) -> type:
    """RFDS's table builder with lex.ui's group rows, greyed ticks (``select_if=``), details from the server and a
    tag beside the first column's text (``ui.column(tag=)``)."""
    import rfds
    from rfds._vendor.wrappers.tristate_checkbox import TriStateCheckbox
    from rfds.components.layout._util import concat
    from rfds.components.tables._js import js
    from rfds.components.tables.cells import render_value, td, tr

    from lex.lex_app.reflex.ui import table_actions

    select_if = table.select_if
    tokens = [table_actions.hold(ctx, one.handler, state, "group") for one in table.group_actions]
    at = dataclasses.replace(ctx.at("group_actions", "row"), table_held=True)

    ticks = table.group_tick                    # a tick for the whole group (group_tick=True)
    cells_of = dict(table.group_cells)          # the group row's own cells, under their columns

    def group_tick(value: Any, words: Any, row: Any) -> rx.Component:
        """The group's tick: on when every row of it that may be ticked is, half when some are; the server ticks."""
        mark = state.group_ticks.get(value, "").to(str)
        checked = js("(({0}) === 'all' ? true : (({0}) === 'some' ? 'indeterminate' : false))", mark)
        box = TriStateCheckbox.create(checked=checked, on_change=lambda _v: state.tick_group(value), size="2",
                                      variant="surface", class_name="rfds-hit",
                                      disabled=js("(!(({0}) > 0))", row["_tickable"], var_type=bool),
                                      custom_attrs={"aria-label": say("Select every row of {group}", group=words),
                                                    "data-lex-group-tick": "true"})
        return td(box, class_name="rfds-cell rfds-select-cell")

    def label_of(b: Any, row: Any, value: Any, words: Any) -> rx.Component:
        opened = row["_open"].to(bool)
        switch = rfds.button(say("{group} ({count, number})", group=words, count=row["_count"].to(int)),
                             intent="tertiary", on_click=state.toggle_group(value),     # turned while closed
                             icon="chevron_down", custom_attrs={"aria-expanded": rx.cond(opened, "true", "false"),
                                                      "data-lex-group-toggle": "true"})
        acts = [dataclasses.replace(one, args=(rx.Var.create(f"{token}|") + value,)).build(at)
                for one, token in zip(table.group_actions, tokens)]
        line = rfds.cluster(switch, *acts, gap="2")
        if table.group_label is None:
            return line
        second = table.group_label(row["_first"].to(dict)).build(ctx.at("group_label"))
        return rfds.stack(line, rx.el.div(second, class_name="rfds-field-hint",
                                          custom_attrs={"data-lex-group-label": "true"}), gap="1")

    def cell_of(b: Any, spec: Any, row: Any, value: Any, words: Any) -> rx.Component:
        """One column's cell of a group row: the group's name under the first, its own cell where it has one."""
        field = spec["field"]
        if field == b.identity:
            return td(label_of(b, row, value, words), class_name="rfds-cell rfds-group-cell")
        if field not in cells_of:
            return td(class_name="rfds-cell", custom_attrs={"data-rfds-col": field})
        own = row["_cells"].to(dict)
        attrs = {"data-rfds-col": field, "data-lex-group-cell": field}
        if spec.get("render") is not None:
            return td(spec["render"](own), class_name="rfds-cell", custom_attrs=attrs)
        return render_value({k: v for k, v in spec.items() if k != "link_template"}, own, attrs=attrs)

    def group_row(b: Any, row: Any) -> rx.Component:
        value = row["_group"].to(str)
        words = rx.cond(value != "", value, say("Not set"))
        attrs = {"class_name": "rfds-data-table-row rfds-group-row", "custom_attrs": {"data-lex-group": value}}
        lead: list = []
        if ticks:
            lead.append(group_tick(value, words, row))
        if not cells_of:                        # one cell for the group's name (after its tick)
            span = b.span - 1 if ticks else b.span
            return tr(*lead, td(label_of(b, row, value, words), col_span=span,
                                class_name="rfds-cell rfds-group-cell"), **attrs)
        if b.selectable != "none" and not ticks:
            lead.append(td(class_name="rfds-cell rfds-select-cell"))
        if b.expandable is not None:
            lead.append(td(class_name="rfds-cell rfds-disclosure-cell"))
        if b.dynamic:
            middle: list = [rx.foreach(b.shown, lambda cid: rx.match(
                cid, *[(c["field"], cell_of(b, c, row, value, words)) for c in b.cols], rx.fragment()))]
        else:
            middle = [cell_of(b, c, row, value, words) for c in b.cols]
        trail = [td(class_name="rfds-cell rfds-actions-cell")] if b.row_actions_fn is not None else []
        return tr(*lead, *middle, *trail, **attrs)

    def group_card(b: Any, row: Any) -> rx.Component:
        """A group row in the narrow view: a heading card with the group row's parts, in the cards' list."""
        from rfds.components.tables.sort_header import header_label

        value = row["_group"].to(str)
        words = rx.cond(value != "", value, say("Not set"))
        head: list = [group_tick(value, words, row).children[0]] if ticks else []
        head.append(rx.el.div(label_of(b, row, value, words), class_name="rfds-dt-card-title"))
        own = row["_cells"].to(dict)
        facts = [rx.el.div(rx.el.dt(header_label(c)), rx.el.dd(b.card_value(c, own)), class_name="rfds-dt-card-fact",
                           custom_attrs={"data-lex-group-cell": c["field"]})
                 for c in b.cols if c["field"] in cells_of and c["field"] != b.identity]
        parts: list = [rx.el.div(*head, class_name="rfds-dt-card-head")]
        if facts:
            parts.append(rx.el.dl(*facts))
        return rx.el.li(*parts, class_name="rfds-dt-card", key=b.row_id(row),
                        custom_attrs={"data-rfds-row-id": b.row_id(row), "data-lex-group-card": value})

    def more_card(b: Any, row: Any) -> rx.Component:
        """"Show N more" of a group in the narrow view, as a card of its own."""
        value = row["_group"].to(str)
        more = rfds.button(say("Show {count, number} more", count=row["_more"].to(int)), intent="tertiary",
                           on_click=state.show_all(value), custom_attrs={"data-lex-group-more": "true"})
        return rx.el.li(more, class_name="rfds-dt-card", key=b.row_id(row),
                        custom_attrs={"data-rfds-row-id": b.row_id(row), "data-lex-group-more-card": value})

    def more_row(b: Any, row: Any) -> rx.Component:
        value = row["_group"].to(str)
        more = rfds.button(say("Show {count, number} more", count=row["_more"].to(int)), intent="tertiary",
                           on_click=state.show_all(value), custom_attrs={"data-lex-group-more": "true"})
        return tr(td(more, col_span=b.span, class_name="rfds-cell rfds-group-more-cell"),
                  class_name="rfds-data-table-row rfds-group-more-row")

    class Builder(base):  # type: ignore[misc,valid-type]
        def identity_cell(self, spec: Any, row: Any, attrs: Any) -> rx.Component:
            """The row's name -- its link -- and, with ``tag=``, its tag beside it (in the narrow cards too, whose
            title is this cell's content)."""
            cell = super().identity_cell(spec, row, attrs)
            if not first_tag:
                return cell
            from lex.lex_app.reflex.ui.pages.tables import tagged

            children = getattr(cell, "children", None)
            if not isinstance(children, list) or len(children) != 1:
                raise _unread("identity cell holding its name")
            children[0] = rfds.cluster(children[0], tagged(row[first_tag]), gap="2")
            return cell

        def select_all(self) -> rx.Component:
            """The header tick over the page's rows that may be ticked (the server's ``page_tickable``): group rows,
            "Show more" rows and greyed rows are neither sent nor counted, so it shows fully ticked when they are."""
            from rfds.components._base import slot

            if table.select != "many":
                return super().select_all()
            sel, ids = self.sel, state.page_tickable
            checked = js("((ids, sel) => {{ if (!ids.length) return false; const n = ids.filter((i) => sel.includes(i))"
                         ".length; return n === 0 ? false : n === ids.length ? true : 'indeterminate'; }})({0}, {1})",
                         ids, sel.selected_ids)
            return TriStateCheckbox.create(
                checked=checked, on_change=lambda _v: sel.select_page(ids), size="2", variant="surface",
                class_name="rfds-hit", disabled=js("(!({0}) || !({0}).length)", ids, var_type=bool),
                custom_attrs={"aria-label": self.t("table.select_page", "Select all rows on this page"),
                              **slot("data_table", "select-all")})

        def select_cell(self, row: Any) -> rx.Component:
            if not select_if:
                return super().select_cell(row)
            sel = self.sel
            rid = self.row_id(row)
            label = self.t("table.select_row", "Select {row}", row=self.identity_text(row))
            if self.selectable == "multi":
                change: Any = lambda _v: sel.toggle_row(rid)  # noqa: E731
            else:
                change = lambda v: sel.set_selection(js("(({0}) ? [{1}] : [])", v, rid, var_type=list[str]))  # noqa: E731
            box = TriStateCheckbox.create(checked=sel.selected_ids.contains(rid), on_change=change, size="2",
                                          variant="surface", class_name="rfds-hit",
                                          disabled=js("(!({0}))", row[select_if], var_type=bool),
                                          custom_attrs={"aria-label": label})
            return td(box, class_name="rfds-cell rfds-select-cell")

        def disclosure_cell(self, row: Any) -> rx.Component:
            if not served:
                return super().disclosure_cell(row)
            rid = self.row_id(row)
            opened = state.opened.contains(rid)
            button = rx.el.button(
                type="button", class_name="rfds-disclosure", on_click=state.toggle_detail(rid),
                custom_attrs={"aria-expanded": rx.cond(opened, "true", "false"),
                              "aria-controls": concat(f"{self.id}-detail-", rid),
                              "aria-label": self.t("table.show_details", "Details for {row}", row=self.identity_text(row)),
                              "data-rfds-part": "disclosure", "data-lex-detail": "server"})
            return td(button, class_name="rfds-cell rfds-disclosure-cell")

        def row(self, row: Any) -> rx.Component:
            shown = self._served(row) if served else super().row(row)
            if not table.group_by:
                return shown
            kind = row["_row_kind"].to(str)
            return rx.cond(kind == "group", group_row(self, row), rx.cond(kind == "more", more_row(self, row), shown))

        def card(self, row: Any) -> rx.Component:
            """The narrow view's card (a phone): a group row is a compact heading card -- its tick, its toggle with the
            group's name and count, its actions and its own cells -- and "Show N more" a card of its own, so a closed
            group can be opened and its subtotals and actions stay in reach (batch T, m-2)."""
            if not table.group_by:
                return super().card(row)
            kind = row["_row_kind"].to(str)
            return rx.cond(kind == "group", group_card(self, row),
                           rx.cond(kind == "more", more_card(self, row), super().card(row)))

        def _served(self, row: Any) -> rx.Component:
            """RFDS's row and its detail row, open while the server holds the row open (not a browser toggle)."""
            rid = self.row_id(row)
            drawn = super().row(row)
            children = getattr(drawn, "children", None) or []
            if len(children) != 2:              # RFDS's row: its main row, then its detail row
                raise _unread("row followed by its detail row")
            main = children[0]
            detail = tr(td(self.expandable(row), col_span=self.span, class_name="rfds-cell rfds-detail-cell"),
                        id=concat(f"{self.id}-detail-", rid), hidden=js("(!({0}))", state.opened.contains(rid),
                                                                       var_type=bool),
                        class_name="rfds-detail-row", custom_attrs={"data-slot": "rfds-data-table-detail"})
            return rx.fragment(main, detail, key=rid)

    return Builder
