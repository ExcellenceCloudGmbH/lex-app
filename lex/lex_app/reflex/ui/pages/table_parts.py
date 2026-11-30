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


def switch_filter(name: str, label: str) -> SwitchFilter:
    """On or off above a table: ``ui.switch_filter("closed", "Show closed")``.

    It goes in ``ui.table(filters=[...])``. It starts off; the table's ``@ui.rows`` handler takes ``view`` and
    reads ``view["closed"]`` (``True`` or ``False``), and is asked again when it changes. Use it for one choice that
    widens or narrows what the handler returns. The way out: ``rfds.switch`` in a ``ui.custom_block``.
    """
    name = _name("ui.switch_filter(", name)
    if not (isinstance(label, str) and label.strip()):
        raise TypeError(f"ui.switch_filter({name!r}, label) takes the words beside the switch: \"Show closed\"")
    return SwitchFilter(name, label)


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


# -- ui.table(...)'s new options, checked where they are written --------------------------------------------
def checked(*, select: Any, select_if: Any, actions: Any, group_by: Any, group_actions: Any, more_after: Any,
            expand: Any, expand_columns: Any, remember: Any, total_row: Any, sticky_header: Any,
            views: tuple) -> dict:
    """``ui.table``'s family C options, each checked on its own; how they fit the table is checked when it is built."""
    from lex.lex_app.reflex.ui import review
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
        review.refuse_unreviewed(one.handler, f"ui.table(group_actions=[ui.button({one.label!r}, ...)])",
                                 "A group's action gives its handler the group's rows; ask before it runs with the "
                                 "button's `confirm=`.")
    if more_after is not None and (isinstance(more_after, bool) or not isinstance(more_after, int)
                                   or not 1 <= more_after <= MOST_AFTER):
        raise ValueError(f"ui.table(more_after=) is how many rows a group shows before \"Show N more\": 1 to "
                         f"{MOST_AFTER}; got {more_after!r}")
    if remember is not None and remember != "browser":
        raise ValueError(f"ui.table(remember=) is \"browser\": the filters, chips and switches kept in this "
                         f"browser; got {remember!r}")
    if not isinstance(sticky_header, bool):
        raise TypeError(f"ui.table(sticky_header=) is True or False; got {sticky_header!r}")
    cols = tuple(expand_columns) if isinstance(expand_columns, (list, tuple)) else (expand_columns,)
    names = [one.name for one in views]
    if len(set(names)) != len(names):
        raise ValueError(f"ui.table(filters=): two chips or switches are called {names[0]!r}; give each its own name")
    return {"select": select, "select_if": select_if, "actions": acts, "group_by": group_by,
            "group_actions": grouped, "more_after": more_after, "expand": expand, "expand_columns": cols,
            "views": tuple(views), "remember": remember, "total_row": total_row, "sticky_header": sticky_header}


def model_refusals(ctx: Build, table: Any) -> None:
    """A model table reads one page at a time through the API: the options that need every row are refused."""
    used = [word for word, value in (("select=", table.select), ("group_by=", table.group_by),
                                     ("expand=", table.expand), ("total_row=", table.total_row),
                                     ("remember=", table.remember), ("actions=", table.actions),
                                     ("live=", table.live))
            if value not in (None, ())]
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
    from lex.lex_app.reflex.ui import review
    from lex.lex_app.reflex.ui import rows as rows_mod
    from lex.lex_app.reflex.ui.pages import tables, vocab

    handler = table.source
    owner = handler.state
    unasked(ctx, handler, views=bool(table.views))
    fields: set[str] = set()
    out: dict[str, Any] = {}
    needing = [one for one in table.actions if isinstance(one, vocab.Button) and one.needs]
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
        refused = review.no_review_here(one.handler, f"the button `{one.label}` with `needs=`",
                                        "A table's action gives its handler the ticked rows; ask before it runs with "
                                        "the button's `confirm=`.")
        if refused is not None:
            raise ctx.fail(*refused)
    if table.group_by:
        out["group_by"] = table.group_by
        out["more_after"] = int(table.more_after or 0)
        fields |= {table.group_by, "_group", "_count", "_open", "_more"}
    elif table.group_actions or table.more_after:
        raise ctx.fail("`group_actions=` or `more_after=` without `group_by=`.",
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
        out.append(rx.cond(count > 0, rfds.cluster(
            rx.el.span(say("{count, number} selected", count=count), class_name="rfds-bulk-bar-count",
                       custom_attrs={"data-lex-selected": "count"}),
            rfds.button(say("Clear selection"), intent="tertiary", icon="x", on_click=state.clear_selection),
            gap="2")))
    for one in table.actions:
        if isinstance(one, vocab.Button) and one.needs:
            many = one.needs == "many"
            token = table_actions.hold(ctx, one.handler, state, "keys" if many else "key")
            if many:
                reason = rx.cond(state.selection_count == 0, say("Choose a row in the table first."), "")
            else:
                reason = rx.cond(state.selection_count != 1, say("Choose one row."), "")
            out.append(dataclasses.replace(one, args=(token,), disabled=reason.to(str)).build(held))
            continue
        out.append(one.build(at))
    return out


def views_bar(ctx: Build, state: Any, views: tuple) -> rx.Component:
    """The chips and switches above the table, each sending its value to the table's state."""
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
            shown.append(rx.el.div(*items, role="group", class_name="rfds-cluster",
                                   custom_attrs={"aria-label": name, "data-lex-chips": one.name},
                                   style={"display": "flex", "gap": "var(--rfds-space-2)", "flexWrap": "wrap"}))
        else:
            shown.append(rfds.switch(checked=state.view_switches.get(one.name, False).to(bool),
                                     on_change=lambda on, name=one.name: state.set_switch(name, on),
                                     name=f"{state.__name__}-{one.name}", label=say(one.label),
                                     label_position="side", width="sm"))     # unique on a page of tables
    return rfds.cluster(*shown, gap="3")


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
    if not (table.select_if or table.group_by or served):
        return rfds.data_table(state=state, **props)
    base = getattr(module, "_Builder", None)
    missing = [name for name in ("select_cell", "disclosure_cell", "row", "body_cells", "row_id", "identity_text")
               if base is None or not callable(getattr(base, name, None))]
    code = getattr(getattr(module, "data_table", None), "__code__", None)
    if base is None or code is None or "_Builder" not in code.co_names:
        missing.insert(0, "a `_Builder` that `data_table` uses")
    if missing:
        raise _unread(missing[0])
    with _SWAP:                                 # one builder swapped in at a time, put back whatever happens
        module._Builder = _builder(base, ctx, table, state, served)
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

        return rfds.stack(*kinds._stacked(at, list(parts)))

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


def _builder(base: type, ctx: Build, table: Any, state: Any, served: bool) -> type:
    """RFDS's table builder with lex.ui's group rows, greyed ticks (``select_if=``) and details from the server."""
    import rfds
    from rfds._vendor.wrappers.tristate_checkbox import TriStateCheckbox
    from rfds.components.layout._util import concat
    from rfds.components.tables._js import js
    from rfds.components.tables.cells import td, tr

    from lex.lex_app.reflex.ui import table_actions

    select_if = table.select_if
    tokens = [table_actions.hold(ctx, one.handler, state, "group") for one in table.group_actions]
    at = dataclasses.replace(ctx.at("group_actions", "row"), table_held=True)

    def group_row(b: Any, row: Any) -> rx.Component:
        value = row["_group"].to(str)
        words = rx.cond(value != "", value, say("Not set"))
        opened = row["_open"].to(bool)
        switch = rfds.button(say("{group} ({count, number})", group=words, count=row["_count"].to(int)),
                             intent="tertiary", on_click=state.toggle_group(value),
                             icon=None, custom_attrs={"aria-expanded": rx.cond(opened, "true", "false"),
                                                      "data-lex-group-toggle": "true"})
        acts = [dataclasses.replace(one, args=(rx.Var.create(f"{token}|") + value,)).build(at)
                for one, token in zip(table.group_actions, tokens)]
        return tr(td(rfds.cluster(switch, *acts, gap="2"), col_span=b.span, class_name="rfds-cell rfds-group-cell"),
                  class_name="rfds-data-table-row rfds-group-row", custom_attrs={"data-lex-group": value})

    def more_row(b: Any, row: Any) -> rx.Component:
        value = row["_group"].to(str)
        more = rfds.button(say("Show {count, number} more", count=row["_more"].to(int)), intent="tertiary",
                           on_click=state.show_all(value), custom_attrs={"data-lex-group-more": "true"})
        return tr(td(more, col_span=b.span, class_name="rfds-cell rfds-group-more-cell"),
                  class_name="rfds-data-table-row rfds-group-more-row")

    class Builder(base):  # type: ignore[misc,valid-type]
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
