"""ui.table and ui.column: rows from a model or a ``@ui.rows`` handler, paged on the server."""

from __future__ import annotations

import dataclasses
import re
from typing import Any, Callable

import reflex as rx
from reflex_base.components.component import field
from reflex_base.constants.compiler import Hooks
from reflex_base.event import EventHandler, no_args_event_spec
from reflex_base.vars.base import Var, VarData
from reflex_components_core.base.fragment import Fragment

from lex.lex_app.reflex.ui.pages import links
from lex.lex_app.reflex.ui.pages.parts import Build, Part, called, say

#: What a column's kind is called in RFDS's column spec; status, tag and tags are drawn by lex-app.
_RFDS_KIND = {"text": "text", "number": "number", "money": "money", "percent": "percent", "date": "date",
              "datetime": "instant", "status": "text", "tag": "text", "tags": "text", "name": "entity", "code": "id",
              "progress": "number"}
#: A column's kind as an exported cell's type (RFDS's semantic types).
_EXPORT_KIND = {"number": "number", "money": "amount", "percent": "ratio", "date": "date", "datetime": "instant",
                 "progress": "ratio"}
KINDS = tuple(_RFDS_KIND)
_DRAWN = ("status", "tag", "tags", "progress")
_NUMERIC = ("number", "money", "percent")
_TEXTUAL = (None, "text", "status", "tag", "tags", "name", "code")
_CODE = re.compile(r"[A-Z]{3}")
_COMMON_CODES = {"EUR", "USD", "GBP", "CHF", "JPY", "SEK", "NOK", "DKK", "PLN", "CZK", "HUF", "CAD", "AUD", "CNY"}
_FIELD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
#: The kinds that set a column's width, to RFDS's field widths: a code stays narrow.
_KIND_WIDTH = {"code": "var(--rfds-size-field-xs)"}
#: A name has no fixed width (batch S, S7): a fixed one wrapped a long name onto two or three lines while short columns
#: stood wide and empty. The row's name (the first column) has a least width in lex-app's stylesheet instead.
#: What ``totals=`` does with a column: its sum (``totals_of_all=True``: of every row, not the matching ones).
TOTALS = ("sum",)
#: The most rows RFDS lets a table hold in the browser (DA-09): the largest ``page_size=``.
MAX_PAGE = 200
#: The actions RFDS shows in a table's row (``rfds.row_actions``); the others go into the row's menu.
ROW_INLINE = 2


@dataclasses.dataclass(frozen=True)
class Column:
    key: str
    label: str | None = None
    kind: str | None = None
    currency: str | None = None
    tones: tuple = ()
    open: str | None = None
    show: Callable[[Any], Any] | None = None
    #: Set by a page kind, never by ``ui.column()``: the words a status column shows for its values.
    words: tuple = ()
    digits: int | None = None
    #: ``hidden=True``: left out until the person shows it in the table's "Columns" menu (``choose_columns=True``).
    hidden: bool = False
    #: ``visible=State.flag``: shown only while the state value holds.
    visible: Any = None
    #: ``tag="records"``: the row's field drawn as a small tag beside the cell's text, while it holds text.
    tag: str | None = None
    #: ``related="code"`` or a function of the related record: what a model table's foreign key column shows.
    related: Any = None


def _related_labels(ctx: Build, model: Any, known: dict, cols: list[Column]) -> dict:
    """The model table's columns with ``related=``: ``{the row field shown: (the related model, its key, the field
    or the function)}`` (:func:`lex.lex_app.reflex.data.table_state`'s ``related=``), each checked against the model."""
    from lex.lex_app.reflex import data

    out: dict = {}
    for c in cols:
        if c.related is None:
            continue
        field = known[c.key]
        if not (getattr(field, "many_to_one", False) or getattr(field, "one_to_one", False)):
            raise ctx.fail(f"column `{c.key}` has `related=`, and {model.__name__}.{c.key} is no foreign key.",
                           "`related=` says what a foreign key's column shows of the related record; leave it out "
                           "here.")
        target = field.related_model
        if isinstance(c.related, str):
            fields = {one.name: one for one in target._meta.concrete_fields}
            if c.related not in fields:
                raise ctx.fail(f"column `{c.key}` has `related={c.related!r}`, which {target.__name__} does not have.",
                               f"Its fields are: {', '.join(sorted(fields))}; or give a function of the record.")
            if fields[c.related].is_relation:
                raise ctx.fail(f"column `{c.key}` has `related={c.related!r}`, a foreign key of {target.__name__}.",
                               "Name a field that holds the words, or give a function of the record.")
        out[data.shown_field(field)] = (data.model_id(target), target._meta.pk.name, c.related)
    return out


def _header(c: Column) -> Any:
    """A column's header: its label (a sentence, or a state value), else its field in words."""
    return c.label if c.label is not None else c.key.replace("_", " ").capitalize()


def _plain_label(c: Column) -> str:
    """A column's label where only text fits (an exported file's header): a state value's column says its field."""
    return c.label if isinstance(c.label, str) else c.key.replace("_", " ").capitalize()


def column(key: str, *, label: Any = None, kind: str | None = None, currency: str | None = None,
           tones: dict | None = None, open: str | None = None, show: Callable[[Any], Any] | None = None,
           digits: int | None = None, hidden: bool = False, visible: Any = None, tag: str | None = None,
           related: Any = None) -> Column:
    """A table column that needs more than its name.

    ``kind`` says what the values are, and each kind is drawn the same way on every page: text,
    number, money, percent, date, datetime; ``status`` (a word with a tone), ``tag`` (one label),
    ``tags`` (a list of labels); ``progress`` (a share from 0 to 1, ``0.4``, drawn as RFDS's progress bar, in a
    group row's cell too: ``group_cells={"done": lambda rows: ...}``); ``name`` (a person's or a company's name: given room, RFDS's
    wide field width), ``code`` (a short identifier such as an order number: RFDS's identifier
    type, narrow).

    ``currency`` goes with money: three capitals is a code (``"EUR"``); anything else names the
    row's field that holds the code (``currency="currency"``). ``tones`` goes with status:
    ``{"Open": "info", "Late": "warning"}``. ``open`` names the row's field holding a
    ``ui.address``: the cell becomes a link.

    ``digits=4`` shows a number, money or percent column with that many decimals (0 to 12; RFDS's
    own per kind otherwise). ``label=`` is a sentence, or a state value (``label=ReportState.year_label``):
    the header follows the state.

    ``show`` draws a cell no kind describes: a function of the row returning ``ui.text``,
    ``ui.status``, ``ui.link`` or ``ui.button`` -- a value as the button that changes it,
    ``show=lambda row: ui.button(row["region"], row["id"], opens=CHOOSE)``, one dialog for every row, opened for
    the row pressed: a first value ``row["id"]`` is checked on the server against the rows the table holds for
    this tab and person (the opening and the submit, with or without ``check=``), so a cell's button goes on a
    ``@ui.rows`` table and its handler sits nowhere else. ``row["x"]`` there stands for the value in the browser,
    not the value itself: a Python ``if`` on it cannot work; use ``visible=`` or ``ui.switch``.

    ``tag="records"`` draws the row's field ``records`` as a small tag beside the cell's text while it holds text
    ("3 records" beside a name), the first column's too; a text, name or code column of a ``@ui.rows`` table. The
    field reaches the browser with the row; it is not a column, searched, sorted or exported.

    ``hidden=True`` starts the column hidden: the person shows it in the table's "Columns" menu
    (``ui.table(choose_columns=True)``, which it needs). ``visible=State.show_details`` shows it only while that
    state value holds -- a "Show details" switch adding two columns -- whatever the person chose in the menu. Both
    decide what is shown, never what is read: the column's values still reach the browser with each row, and an
    export holds every column.

    ``related=`` goes with a model table's foreign key: what the column shows of the related record, instead of
    its name (``str(record)``, what lex-app's grid shows). ``related="code"`` shows that field of the related record;
    a function of the record, ``related=lambda customer: f"{customer['code']} {customer['name']}"``, gets it as
    lex-app's API sends it (a dict of its fields) and returns the words. The related records of each page are read
    through lex-app's API as the person, in one request per column: a related record the person may not read keeps
    its name, as does one whose field the person may not see or that the function fails on (logged). The column
    still sorts by the key and the table's search still searches the model's own text columns: neither follows the
    words shown. A ``@ui.rows`` table's rows say their own words instead.

    The first column of a table names the row: it stays in place while the table scrolls
    sideways, with nothing to write; it is always shown.
    """
    from lex.lex_app.reflex.ui.pages.vocab import TONES

    where = f"ui.column({key!r}"
    if not (isinstance(key, str) and _FIELD.fullmatch(key)):
        raise ValueError(f"ui.column() takes a field name such as \"amount\"; got {key!r}")
    if kind is not None and kind not in _RFDS_KIND:
        raise ValueError(f"{where}, kind=) must be one of {', '.join(KINDS)}; got {kind!r}")
    if label is not None and not (isinstance(label, str) and label) and not isinstance(label, rx.Var):
        raise ValueError(f"{where}, label=) takes a sentence, or a state value; got {label!r}")
    if digits is not None:
        if isinstance(digits, bool) or not isinstance(digits, int) or not 0 <= digits <= 12:
            raise ValueError(f"{where}, digits=) takes a whole number of decimals from 0 to 12; got {digits!r}")
        if kind not in _NUMERIC:
            raise ValueError(f"{where}, digits=) goes with kind=\"number\", \"money\" or \"percent\"")
    if currency is not None and kind != "money":
        raise ValueError(f"{where}, currency=) goes with kind=\"money\"")
    if isinstance(currency, str) and re.fullmatch(r"[a-z]{3}", currency) and currency.upper() in _COMMON_CODES:
        raise ValueError(f"{where}, currency=) got {currency!r}: a code is written in capitals, "
                         f"currency=\"{currency.upper()}\"; a field holding the code is named otherwise.")
    if currency is not None and not (isinstance(currency, str) and _FIELD.fullmatch(currency)):
        raise ValueError(f"{where}, currency=) takes a code such as \"EUR\", or the name of the row's field that "
                         f"holds the code; got {currency!r}")
    if tones is not None:
        if kind != "status":
            raise ValueError(f"{where}, tones=) goes with kind=\"status\"")
        wrong = [tone for tone in dict(tones).values() if tone not in TONES]
        if wrong:
            raise ValueError(f"{where}, tones=) takes the tones {', '.join(TONES)}; got {wrong[0]!r}")
    if open is not None and not (isinstance(open, str) and _FIELD.fullmatch(open)):
        raise ValueError(f"{where}, open=) names the row's field that holds a ui.address; got {open!r}. "
                         "To open one page from every row, give the table `open=page`.")
    if show is not None and kind is not None:
        raise ValueError(f"{where}): give kind= or show=, not both. show= draws the cell itself.")
    if show is not None and not callable(show):
        raise TypeError(f"{where}, show=) takes a function of the row: `show=lambda row: ui.text(row[\"x\"])`")
    if not isinstance(hidden, bool):
        raise TypeError(f"{where}, hidden=) is True or False; got {hidden!r}")
    if visible is not None and not isinstance(visible, rx.Var):
        raise TypeError(f"{where}, visible=) takes a state value that is true while the column shows, such as "
                        f"visible=ReportState.show_details; got {visible!r}. A column the person may show is "
                        f"hidden=True with choose_columns=True on the table.")
    if tag is not None:
        if not (isinstance(tag, str) and _FIELD.fullmatch(tag)) or tag == key:
            raise ValueError(f"{where}, tag=) names the row's field whose text is drawn as a tag beside the cell's "
                             f"(tag=\"records\"), another field than the column's own; got {tag!r}")
        if kind not in (None, "text", "name", "code") or show is not None or open is not None:
            given = "show=" if show is not None else "open=" if open is not None else f"kind={kind!r}"
            raise ValueError(f"{where}, tag=) goes beside a text, name or code column's text, and {given} draws the "
                             f"cell otherwise. Give the tag its own column (kind=\"tag\"), or leave {given} out.")
    if related is not None:
        if kind is not None or show is not None:
            raise ValueError(f"{where}, related=) shows a field of the related record as text: give related= alone, "
                             f"not with kind= or show=.")
        if not (callable(related) or isinstance(related, str) and _FIELD.fullmatch(related)):
            raise TypeError(f"{where}, related=) takes the related record's field, related=\"code\", or a function of "
                            f"the record, related=lambda customer: customer[\"code\"]; got {related!r}")
    return Column(key, label, kind, currency, tuple(dict(tones or {}).items()), open, show, digits=digits,
                  hidden=hidden, visible=visible, tag=tag, related=related)


class _Recorder:
    """A row that notes the fields read from it: which fields the browser must receive."""

    def __init__(self, row: Any, seen: set[str]):
        self._row, self._seen = row, seen

    def __getitem__(self, name: str) -> Any:
        self._seen.add(str(name))
        return self._row[name]

    def get(self, name: str, default: Any = None) -> Any:
        return self[name]


def _record(fn: Callable[[Any], Any]) -> tuple[Any, set[str]]:
    seen: set[str] = set()
    return fn(_Recorder(rx.Var("row").to(dict), seen)), seen


#: Column kinds whose filter is a date range instead of a dropdown of the column's values.
_DATE_KINDS = ("date", "datetime")


@dataclasses.dataclass(eq=False)
class Table(Part):
    source: Any
    columns: tuple = ()
    open: Any = None
    empty: Any = None
    visible: Any = None
    key: str | None = None
    where: dict | None = None
    search: bool = False
    filters: tuple = ()
    export: bool = False
    totals: dict | None = None
    row_actions: Callable[[Any], Any] | None = None
    page_size: int = 25
    choose_columns: bool = False
    totals_of_all: bool = False
    #: Set by a page kind, never by ``ui.table()``: where each row of a model table leads (an address
    #: template with ``{<key>}``), and the order of its rows until the user sorts (``"-id"``).
    row_link: str | None = None
    ordering: str = ""
    #: Family C (``ui.table(select=..., group_by=..., expand=..., total_row=...)``); a table without them is as before.
    select: str | None = None
    select_if: str | None = None
    actions: tuple = ()
    group_by: str | None = None
    group_actions: tuple = ()
    more_after: int | None = None
    #: Family F: a group row's own cells (column -> "sum", "count" or a function of the group's rows), and the second
    #: line of its label (a function of the group's first row).
    group_cells: tuple = ()
    group_label: Any = None
    group_tick: bool = False
    expand: Any = None
    expand_columns: tuple = ()
    views: tuple = ()
    remember: str | None = None
    total_row: Any = None
    sticky_header: bool = True
    #: Family E: seconds between two reads while the table is watched (``live=``); ``None``: not live.
    live: int | None = None
    #: Family I2: ``ticked=State.chosen``, the ticks kept in a field of the rows state; ``search=ui.find(...)``, the
    #: search box that searches this table with others (the table draws none of its own).
    ticked: Any = None
    finder: Any = None
    #: Batch S (S11): ``filters=`` as written -- column names and chips/switches in the author's order, which the
    #: toolbar keeps (``filters`` and ``views`` hold them split by kind).
    filter_order: tuple = ()

    def __post_init__(self) -> None:
        # The handlers this table will hold once built: a start that fails before it is built refuses them.
        from lex.lex_app.reflex.ui import table_actions

        toggle = getattr(self, "toggle", None)
        table_actions.expect(*(getattr(one, "handler", None) for one in self.actions if getattr(one, "needs", None)),
                             *(getattr(one, "handler", None) for one in self.group_actions),
                             getattr(toggle, "handler", None))

    def build(self, ctx: Build) -> rx.Component:
        # A model table reads through the API as the user; without the grant it could only show an error.
        from lex.lex_app.reflex.ui import guard

        if self.visible is None and _is_model(self.source):
            from lex.lex_app.reflex.ui.pages import rows_table

            copy = dataclasses.replace(self, visible=guard.read(self.source))
            component = copy.build(ctx)
            rows_table._CACHE_BY_TABLE[self] = rows_table._CACHE_BY_TABLE[copy]   # the table as written
            return component
        return super().build(ctx)

    # -- shared checks -------------------------------------------------------------------------------
    def _columns(self) -> list[Column]:
        return [c if isinstance(c, Column) else Column(str(c)) for c in self.columns]

    def _check(self, ctx: Build, cols: list[Column], first_kind: str | None = None) -> None:
        keys = [c.key for c in cols]
        if not cols:
            raise ctx.fail("the table has no columns.", "Name them: `columns=[\"name\", ui.column(\"amount\", kind=\"money\")]`.")
        first = cols[0]
        if first.hidden or first.visible is not None:
            raise ctx.fail(f"the first column, `{first.key}`, has `{'hidden=True' if first.hidden else 'visible='}`.",
                           "The first column names the row and is always shown: hide another column.")
        if any(c.hidden for c in cols) and not self.choose_columns:
            hidden = next(c.key for c in cols if c.hidden)
            raise ctx.fail(f"the column `{hidden}` has `hidden=True`, and the table has no \"Columns\" menu to "
                           "show it.",
                           "Give the table `choose_columns=True`, or follow a state value with `visible=State.flag`.")
        if first.kind in _DRAWN or first.show is not None or first.open is not None or first_kind in ("status",):
            what = ("a `show=` column" if first.show else "an `open=` column" if first.open
                    else f"a `{first.kind or first_kind}` column")
            raise ctx.fail(f"the first column, `{first.key}`, is {what}.",
                           "The first column names the row and is the row's link, so it is shown as plain text. "
                           "Put a plain column first, such as the name.")
        unknown = [name for name in self.filters if name not in keys]
        if unknown:
            raise ctx.fail(f"`filters=` names {', '.join(unknown)}, which is not a column.",
                           f"Filter on columns of the table: {', '.join(keys)}.")
        for name, how in dict(self.totals or {}).items():
            col = next((c for c in cols if c.key == name), None)
            if col is None:
                raise ctx.fail(f"`totals=` names {name}, which is not a column.",
                               f"Total columns of the table: {', '.join(keys)}.")
            if how == "sum of all rows":
                raise ctx.fail(f"`totals=` asks for the sum of all rows of {name}.",
                               f"Whether the totals cover every row is one choice for the table: write "
                               f"`totals={{\"{name}\": \"sum\"}}, totals_of_all=True`.")
            if how not in TOTALS:
                raise ctx.fail(f"`totals=` asks for {how!r} of {name}.",
                               "A total is the \"sum\" of a number, money or percent column, of the rows the "
                               "search and filters leave: `totals={\"amount\": \"sum\"}`; add `totals_of_all=True` "
                               "to sum every row instead.")
            if col.kind not in _NUMERIC:
                raise ctx.fail(f"`totals=` sums {name}, which is not a number.",
                               "Give it kind=\"number\", \"money\" or \"percent\".")
        if self.totals_of_all and not self.totals:
            raise ctx.fail("`totals_of_all=True` and no `totals=`.",
                           "Name the columns to total: `totals={\"amount\": \"sum\"}, totals_of_all=True`.")
        if self.search and not any(c.kind in _TEXTUAL and c.show is None for c in cols):
            raise ctx.fail("`search=True`, and the table has no text column to search.",
                           "Add a text column, or leave search out.")
        from lex.lex_app.reflex.ui.pages import table_parts, vocab

        for c in cols:
            if c.show is not None:
                part, _ = _record(c.show)
                if not isinstance(part, (vocab.Text, vocab.Status, vocab.Link, vocab.Button)):
                    raise ctx.fail(f"`show=` of column `{c.key}` returned {called(part)}.",
                                   "Return one of `ui.text(...)`, `ui.status(...)`, `ui.link(...)`. A value as the "
                                   "button that changes it is `ui.button(row[\"region\"], row[\"id\"], opens=CHOOSE)`.")
                if isinstance(part, vocab.Button):
                    table_parts.view_only_when_held(ctx, part, "a cell's button")
        if self.row_actions is not None:
            items, _ = _record(self.row_actions)
            items = items if isinstance(items, (list, tuple)) else [items]
            for item in items:
                if not isinstance(item, (vocab.Button, vocab.Link)):
                    raise ctx.fail(f"`row_actions=` returned {called(item)}.",
                                   "Return a list of `ui.button(...)` / `ui.link(...)`: "
                                   "`row_actions=lambda row: [ui.button(\"Approve\", State.approve, row[\"id\"])]`.")
                if isinstance(item, vocab.Button):
                    table_parts.view_only_when_held(ctx, item, "a row's button")
        for one in self.actions:
            if isinstance(one, vocab.Button) and not one.needs:
                table_parts.view_only_when_held(ctx, one, "a toolbar button without `needs=`")

    def _specs(self, ctx: Build, cols: list[Column], base: dict[str, dict]) -> list[dict]:
        from rfds.components.tables import column as rfds_column

        specs = []
        for index, c in enumerate(cols):
            given = base.get(c.key)
            layout: dict[str, Any] = {}
            if c.kind in _KIND_WIDTH:
                layout["width"] = _KIND_WIDTH[c.kind]
            if index == 0:                      # it names the row: in place while the table scrolls sideways
                layout["sticky"] = "start"
            if given is not None and c.kind is None and c.show is None and c.open is None and c.currency is None:
                spec = dict(given)                       # a model's field: its own kind and label
                if isinstance(c.label, rx.Var):
                    spec.pop("header_id", None)
                    spec.update(header=c.label)
                elif c.label is not None:
                    spec.update(header=c.label, header_id=c.label)
                specs.append({**spec, **layout})
                continue
            header = c.label if c.label is not None else (given or {}).get("header") or _header(c)
            # A state value is shown as it is (RFDS translates a header by its id: words only).
            options: dict[str, Any] = {**({} if isinstance(header, rx.Var) else {"header_id": header}), **layout}
            if c.digits is not None:
                options["digits"] = c.digits
            if c.currency is not None:
                if _CODE.fullmatch(c.currency):
                    options["ccy"] = c.currency
                else:
                    options["ccy_field"] = c.currency
            render = _renderer(ctx, c, self)
            if render is not None:
                options["render"] = render
            if c.kind in _DRAWN or c.show is not None:
                options["sortable"] = c.kind in ("status", "tag", "progress")
            field = (given or {}).get("field", c.key)       # a model's foreign key: its related record's name
            specs.append(rfds_column(field, header, kind=_RFDS_KIND[c.kind or "text"], **options))
        return specs

    def _toolbar(self, ctx: Build, state: Any, cols: list[Column], specs: list[dict], *,
                 choices: Any, dated: set | None = None, actions: list | None = None,
                 chosen: Any = None) -> rx.Component | None:
        import rfds

        from lex.lex_app.reflex.ui.pages import rows_table, table_parts, tree

        search = tree.search_box(state.query, on_change=state.set_query.debounce(250),
                                   label=say("Search")) if self.search and self.finder is None else None
        # The filters are one row: each control with its name beside it (a dropdown's "All" then reads
        # "Status: All", never a second bare "All" next to a chip's), centred on the toolbar's line with RFDS's gap.
        by_name: dict = {}                      # each column filter by its column, placed in the written order below
        if self.filters:
            labels = {c.key: _header(c) for c in cols}
            dated = dated if dated is not None else {c.key for c in cols if c.kind in _DATE_KINDS}
            for name in self.filters:
                label = say(labels[name])
                if name in dated:           # a date column is filtered by a range of days, not a list of every day
                    by_name[name] = (rfds.date_range_picker(
                        value=state.dates.get(name, {"start": "", "end": ""}).to(dict),
                        on_change=lambda value, name=name: state.set_dates(name, value),
                        label=label, name=f"filter_{name}", width="sm", recent_key=None, label_position="side"))
                    continue
                options = state.choices.get(name, []).to(list[dict]) if choices is True else choices[name]
                box = rfds.select(options=options, value=state.chosen.get(name, rows_table.ALL).to(str),
                                  on_change=lambda value, name=name: state.set_choice(name, value),
                                  label=label, name=f"filter_{name}", width="sm", label_position="side")
                if choices is True:     # a rows table: a column holding too many values shows no dropdown
                    box = rx.cond(state.crowded.contains(name), rx.fragment(), box)
                by_name[name] = box
        # chips and switches: what the rows handler is asked for
        viewed = list(table_parts.views_bar(ctx, state, self.views)) if self.views else []
        boxes: list = []
        # In the order filters= was written (batch S, S11): a chip group first stays first.
        for one in self.filter_order or (*self.filters, *self.views):
            if isinstance(one, str):
                if one in by_name:
                    boxes.append(by_name.pop(one))
            elif viewed:
                boxes.append(viewed.pop(0))
        boxes.extend([*by_name.values(), *viewed])      # anything the order did not name (a table built by hand)
        filters = table_parts.filter_row(boxes) if boxes else None
        export = _export_split(state) if self.export else None
        chooser = None
        if self.choose_columns:
            chooser = rfds.column_chooser(columns=specs, visible=state.view_columns if chosen is None else chosen,
                                          on_change=state.set_view_columns,
                                          order=state.column_order, on_reorder=state.set_column_order,
                                          widths=state.column_widths, on_width_change=state.set_column_widths)
        if search is None and filters is None and export is None and chooser is None and not actions:
            return None
        count = state.matching_rows if self.group_by else state.total_rows     # grouped: the rows, not the lines
        bar = rfds.table_toolbar(search=search, filters=filters, export=export, column_chooser=chooser,
                                 density_toggle=False, result_count=count, actions=list(actions or ()),
                                 custom_attrs={"data-lex-toolbar": "true"})     # one centred line (lex_rfds.css)
        return until_read(bar, state, "rfds-table-toolbar-count", "a table toolbar's row count")

    def _shown(self, state: Any, cols: list[Column], specs: list[dict]) -> tuple[Any, Any]:
        """(the columns the table shows, the columns the "Columns" menu shows ticked) as state values, for columns
        declared ``hidden=True`` or ``visible=``; ``(None, None)`` for a table without them (as before).

        The menu shows the person's choice -- until they make one, every column but the hidden ones; the table shows
        that choice less the columns whose ``visible=`` value is false now. RFDS keeps the first column always."""
        if not any(c.hidden or c.visible is not None for c in cols):
            return None, None
        fields = [str(spec["field"]) for spec in specs]
        default = rx.Var.create([field for field, c in zip(fields, cols) if not c.hidden])
        chosen = rx.cond(state.view_columns.length() > 0, state.view_columns, default).to(list[str]) \
            if self.choose_columns else default
        follows = [(field, c.visible) for field, c in zip(fields, cols) if c.visible is not None]
        if not follows:
            return chosen, chosen
        import json

        test = " && ".join(f"(x !== {json.dumps(field)} || !!({flag}))" for field, flag in follows)
        data = rx.vars.VarData.merge(chosen._get_all_var_data(), *[flag._get_all_var_data() for _, flag in follows])
        shown = rx.Var(_js_expr=f"((({chosen}) || []).filter((x) => {test}))", _var_type=list[str], _var_data=data)
        return shown, chosen

    def _paging(self, state: Any, shown: Any = None) -> dict[str, Any]:
        """The data table's paging and column choice.

        RFDS's pagination, with its rows-per-page choice, only while the rows do not fit one page:
        a table whose rows all fit shows no pager and no choice that would change nothing. ``shown``: the columns
        shown, for columns declared ``hidden=`` or ``visible=`` (:meth:`_shown`).
        """
        import rfds

        props: dict[str, Any] = {}
        if self.choose_columns:
            props.update(visible_columns=state.view_columns, column_order=state.column_order,
                         column_widths=state.column_widths)
        if shown is not None:
            props["visible_columns"] = shown
        if not self.sticky_header:              # grows with the page: no scroll region of its own
            props.update(sticky_header=False, max_height=None)
        props["pager"] = False
        props["footer"] = rx.cond(state.total_rows > state.page_size, rfds.pagination(
            page=state.page, page_count=state.page_count, on_page_change=state.set_page,
            page_size=state.page_size, page_size_options=tuple(state.page_size_options),
            on_page_size_change=state.set_page_size, total=state.total_rows))
        return props

    def _row_actions(self, ctx: Build, *, links: str = "row") -> Any:
        """The rows' actions, drawn per row. ``links="card"``: a link among them is drawn as a link (a card's), not
        as the small ghost button a table's row has."""
        if self.row_actions is None:
            return None

        from lex.lex_app.reflex.ui.pages import vocab

        at = ctx.at("row_actions", "row")

        def draw(row: Any) -> list:
            """A row's actions as RFDS's ``row_actions`` takes them: at most two small buttons in the row, the
            rest -- and every dangerous one -- in the row's "More actions" menu, a danger entry there."""
            items = self.row_actions(row)
            items = items if isinstance(items, (list, tuple)) else [items]
            inline: list = []
            menu: list = []
            here = dataclasses.replace(at, loop=(*at.loop, str(row)))     # drawn once per row
            for item in items:
                dangerous = isinstance(item, vocab.Button) and item.tone == "danger"
                if dangerous or len(inline) == ROW_INLINE:
                    menu.append(item.menu_entry(here))
                elif isinstance(item, vocab.Link) and links != "row":
                    inline.append(item.build(dataclasses.replace(here, place=links)))
                else:
                    inline.append(item.build(here))
            return [*inline, *menu]

        return draw

    def _empty(self, state: Any = None) -> Any:
        """The empty state (``empty=``): its title, and under it the rows a switch hides while it is off (G90) --
        the switch's ``hidden=`` words with the server's count -- else that nothing has been added yet."""
        import rfds

        from lex.lex_app.reflex.ui.pages import table_parts

        if self.empty is None:
            return None
        line = say("Nothing has been added here yet.")
        counted = next((one for one in self.views if isinstance(one, table_parts.SwitchFilter) and one.hidden), None)
        if counted is not None and state is not None:
            line = rx.cond(state.view_hidden > 0, say(counted.hidden, count=state.view_hidden), line)
        return rfds.empty_state(kind="no_data", title=say(self.empty), description=line)

    def _render(self, ctx: Build) -> rx.Component:
        from lex.lex_app.reflex.ui import rows as rows_mod

        if _is_model(self.source):
            return self._model(ctx)
        if rows_mod.is_rows(self.source):
            return self._rows(ctx)
        raise ctx.fail(f"`ui.table` got {called(self.source)} as its rows.",
                       "Return the rows from a `@ui.rows` handler on the state: `ui.table(State.rows, ...)`, "
                       "or pass a model: `ui.table(Fund, ...)`.")

    # -- a model ---------------------------------------------------------------------------------
    def _model(self, ctx: Build) -> rx.Component:
        import rfds

        from lex.lex_app.reflex import data
        from lex.lex_app.reflex.ui.pages import rows_table

        model = self.source
        from lex.lex_app.reflex.ui.pages import table_parts

        if self.finder is not None or self.ticked is not None:
            what = "search=ui.find(...)" if self.finder is not None else "ticked="
            raise ctx.fail(f"a model table cannot take `{what}`: it reads one page at a time, through lex-app's API.",
                           f"Read the rows in a `@ui.rows` handler and table that: `ui.table(State.rows, ..., {what})`.")

        table_parts.model_refusals(ctx, self)
        cols = self._columns()
        known = {field.name: field for field in model._meta.concrete_fields}
        unknown = [c.key for c in cols if c.key not in known]
        if unknown:
            raise ctx.fail(f"{model.__name__} has no column {', '.join(unknown)}.",
                           f"Its columns are: {', '.join(sorted(known))}. A many-to-many field cannot be a column.")
        for name in dict(self.where or {}):
            if name.split("__")[0] not in known and name.split("__")[0] not in {f.name for f in model._meta.get_fields()}:
                raise ctx.fail(f"`where=` names {name}, which {model.__name__} does not have.",
                               f"Narrow by its fields: {', '.join(sorted(known))}.")
        if self.export or self.totals or self.totals_of_all:
            what = "export=" if self.export else "totals="
            raise ctx.fail(f"a model table cannot export or total (`{what}`): it reads one page at a time.",
                           f"Read every row in a `@ui.rows` handler and table that: `@ui.rows def "
                           f"{model._meta.model_name}s(self): return self.api.all({model.__name__}, filters={{...}})`, "
                           f"then `ui.table(State.{model._meta.model_name}s, columns=[...], {what}...)`.")
        related = _related_labels(ctx, model, known, cols)
        linked = [c.key for c in cols if c.open is not None]
        if linked:
            raise ctx.fail(f"column `{linked[0]}` has `open=`, which only a `@ui.rows` table's rows can carry.",
                           "A model's field is data and never becomes a link. Read the rows in a `@ui.rows` "
                           "handler that builds each address with `ui.address(...)`.")
        dated: dict[str, str] = {}
        for name in self.filters:
            field = known.get(name)
            kind = field.get_internal_type() if field is not None else ""
            if kind in ("DateField", "DateTimeField"):        # a range of days, read as the API's lookups
                dated[name] = f"{name}__date" if kind == "DateTimeField" else name
                continue
            if field is not None and not (field.choices or kind == "BooleanField"):
                raise ctx.fail(f"`filters=` names {name}, whose values are not a fixed set.",
                               "A model table filters on fields with choices, yes/no fields, or dates (a range of "
                               "days); search the others.")
        # By the name the author wrote: a foreign key's spec shows the related record's name (`<fk>__short_description`).
        base = {c.key: dict(spec) for c, spec in zip(cols, data.lex_columns(model, [c.key for c in cols]))}
        self._check(ctx, cols, first_kind=base.get(cols[0].key, {}).get("kind") if cols else None)
        from lex.lex_app.reflex.ui.pages import vocab

        pressed = next((c for c in cols if c.show is not None and isinstance(_record(c.show)[0], vocab.Button)), None)
        if pressed is not None:
            raise ctx.fail(f"the column `{pressed.key}` draws a button in each cell, and the table's rows are "
                           f"{model.__name__}'s, read through lex-app's API.",
                           "A cell's button goes on a `@ui.rows` table, whose rows the server checks the pressed row "
                           "against; on a model table, use `row_actions=`.")
        tagged = next((c for c in cols if c.tag is not None), None)
        if tagged is not None:
            raise ctx.fail(f"the column `{tagged.key}` has `tag=\"{tagged.tag}\"`, and the table's rows are "
                           f"{model.__name__}'s fields, read through lex-app's API.",
                           "Draw the tag from a `@ui.rows` handler, whose rows carry the field: "
                           f"`ui.table(State.rows, columns=[ui.column(\"{tagged.key}\", tag=\"{tagged.tag}\")])`.")
        specs = self._specs(ctx, cols, base)
        key = model._meta.pk.name
        props: dict[str, Any] = {"row_key": key, "row_fields": (key,)}     # the key stays in each row, shown or not
        if self.open is not None:
            if isinstance(self.open, str):
                raise ctx.fail("`open=` names a field, which only a `@ui.rows` table's rows can carry.",
                               "Give a page: `open=fund`.")
            props["row_href"] = links.row_href(ctx, self.open, key)
        if self.row_link is not None:
            props["row_href"] = self.row_link
        empty = self._empty()
        if empty is not None:
            props["empty"] = empty
        actions = self._row_actions(ctx)
        if actions is not None:
            props["row_actions"] = actions
        texts = [c.key for c in cols if c.kind in (None, "text", "name", "code") and c.show is None
                 and known[c.key].get_internal_type() in ("CharField", "TextField") and not known[c.key].choices]
        if self.search and not texts:
            raise ctx.fail("`search=True`, and the table has no text column to search.",
                           "Add a text column, or leave search out.")
        # A shown column (the browser never searches a hidden one); the model's own before lex-app's created_by.
        inherited = data._framework_fields(model)
        texts = [name for name in texts if name not in inherited] + [name for name in texts if name in inherited]
        search_field = texts[0] if self.search else ""
        used: set[str] = {key}
        for c in cols:
            if c.show is not None:
                used |= _record(c.show)[1]
        if self.row_actions is not None:
            used |= _record(self.row_actions)[1]
        state = data.table_state(model, columns=specs, search_field=search_field, filters=self.where,
                                 page_size=self.page_size,
                                 row_fields=tuple(sorted(used)),
                                 choice_fields=tuple(name for name in self.filters if name not in dated),
                                 scope_fields=tuple(dict(self.where or {})), ordering=self.ordering,
                                 not_stored=True, date_lookups=dated, requires=tuple(ctx.requires or ()),
                                 related=related)
        rows_table._CACHE_BY_TABLE[self] = state
        rows_table.shown_on(ctx.route, state)
        options = {}
        for name in self.filters:
            if name in dated:
                continue
            field = known[name]
            pairs = field.choices or [(True, "Yes"), (False, "No")]
            options[name] = [{"value": rows_table.ALL, "label": "All"},
                             *({"value": str(v).lower() if isinstance(v, bool) else str(v), "label": str(label)}
                               for v, label in pairs if not isinstance(label, (list, tuple)))]
        shown, chosen = self._shown(state, cols, specs)
        toolbar = self._toolbar(ctx, state, cols, specs, choices=options, dated=set(dated), chosen=chosen)
        if toolbar is not None:
            props["toolbar"] = toolbar
        props.update(self._paging(state, shown))
        caption, shown_caption = _caption(ctx, str(model._meta.verbose_name_plural).capitalize())
        props["error"] = read_failed(state)
        table = rfds.data_table(state=state, columns=specs, caption=caption,
                                **{k: v for k, v in props.items() if k != "row_fields"})
        until_read(table, state, "rfds-data-table-footnote", "a table's rounding note", at_least=0)
        if not shown_caption:
            _caption_unseen(table)
        # Keyed by its where= values: when one of them changes (another record of the same page), the
        # table is a new one to React, so it appears again and reads with the new values.
        values = [v for v in dict(self.where or {}).values() if isinstance(v, rx.Var)]
        extra: dict[str, Any] = {}
        if values:
            joined = values[0].to(str)
            for v in values[1:]:
                joined = joined + "|" + v.to(str)
            extra = {"key": joined}
        return rx.box(slow_notice(ctx, state), table, restorer(state), headers_level(),
                      on_mount=state.open(dict(self.where or {})), width="100%", **extra)

    # -- a @ui.rows handler -------------------------------------------------------------------------
    def _rows(self, ctx: Build) -> rx.Component:
        import rfds

        from lex.lex_app.reflex.ui.pages import rows_table

        if self.where is not None:
            raise ctx.fail("`where=` narrows a model; this table's rows come from a `@ui.rows` handler.",
                           "Filter inside the handler.")
        cols = self._columns()
        related = [c.key for c in cols if c.related is not None]
        if related:
            raise ctx.fail(f"column `{related[0]}` has `related=`, which only a model table's foreign key takes.",
                           "A `@ui.rows` handler's rows say their own words: put the related record's label in the "
                           "row (`\"customer\": order.customer.code`).")
        self._check(ctx, cols)
        specs = self._specs(ctx, cols, {})
        key = self.key or "id"
        if key != "id" and "id" in [c.key for c in cols]:
            raise ctx.fail("a column is called `id`, and the table's key is another field.",
                           "Rename the column's field, or leave `key=` out so `id` is the key.")
        needed = tuple([c.key for c in cols] + [c.currency for c in cols if c.currency and not _CODE.fullmatch(c.currency)])
        fields: set[str] = {key, *needed}
        open_fields = [c.open for c in cols if c.open]
        row_open = ""
        if isinstance(self.open, str):
            row_open = self.open
            open_fields.append(self.open)
        for c in cols:
            if c.currency and not _CODE.fullmatch(c.currency):
                fields.add(c.currency)
            if c.show is not None:
                fields |= _record(c.show)[1]
            if c.tag is not None:               # sent with the row, beside its column's text
                fields.add(c.tag)
        if self.row_actions is not None:
            fields |= _record(self.row_actions)[1]
        fields |= set(open_fields)
        from lex.lex_app.reflex.ui.pages import table_parts

        more = table_parts.rows_options(ctx, self, cols)           # select=, group_by=, expand=, chips, total_row=
        fields |= set(more.pop("fields"))
        if more.get("total_handler"):           # RFDS draws a total row's number columns that say they add up
            specs = [{**spec, "aggregate": "sum"} if spec.get("kind") in ("number", "money", "percent") else spec
                     for spec in specs]
        money = [c for c in cols if c.kind == "money" and c.currency and not _CODE.fullmatch(c.currency)]
        kinds_by_key = {c.key: c.kind for c in cols}
        totals_spec = tuple({**spec, "aggregate": "sum" if spec["field"] in dict(self.totals or {}) else "none"}
                            for spec in specs) if self.totals else ()
        state = rows_table.state_for(
            self.source, columns=specs, row_fields=sorted(fields),
            key_field=key, needed=needed, open_fields=tuple(open_fields), row_open=row_open,
            tags_fields=tuple(c.key for c in cols if c.kind == "tags"),
            choice_fields=tuple(name for name in self.filters if kinds_by_key.get(name) not in _DATE_KINDS),
            date_fields=tuple(name for name in self.filters if kinds_by_key.get(name) in _DATE_KINDS),
            search_fields=tuple(c.key for c in cols if c.kind in ("text", None, "status", "tag", "name", "code")
                                and c.show is None),
            totals_spec=totals_spec, totals_currency=money[0].currency if money and self.totals else "",
            totals_of_all=bool(self.totals_of_all),
            page_size=self.page_size,
            export_columns=_export_columns(cols),
            export_kinds={label: _EXPORT_KIND[kinds_by_key[field]] for field, label in _export_columns(cols)
                          if kinds_by_key.get(field) in _EXPORT_KIND},
            query_param="q" if (self.search and self.finder is None and ctx.page_search and ctx.route) else "",
            searchable=bool(self.search), exportable=bool(self.export),
            entity=self.source.fn.__name__.replace("_", " "), requires=tuple(ctx.requires or ()), **more,
            **({"live_seconds": self.live} if self.live else {}),
            **({"search_feed": self.finder.feed(ctx)} if self.finder is not None else {}))
        if self.finder is not None:
            self.finder.searches(ctx, state)    # the page's box searches this table, as the build says
        rows_table._CACHE_BY_TABLE[self] = state
        self._shown_by = state                  # a cell's button: its row's key checked against these rows
        if not ctx.under_load:          # under a load the table appears again after it, and reads then
            rows_table.on_route(ctx.route, state)
        rows_table.shown_on(ctx.route, state)
        props: dict[str, Any] = {"row_key": "id"}
        if self.open is not None and not isinstance(self.open, str):
            props["row_href"] = links.row_href(ctx, self.open, "id")
        elif row_open:
            props["on_row_click"] = state.go
        empty = self._empty(state)
        if empty is not None:
            props["empty"] = empty
        actions = self._row_actions(ctx)
        if actions is not None:
            props["row_actions"] = actions
        if self.totals or self.total_row is not None:
            props["totals"] = state.totals_rows
        shown, chosen = self._shown(state, cols, specs)
        toolbar = self._toolbar(ctx, state, cols, specs, choices=True,
                                actions=table_parts.toolbar_actions(ctx, self, state), chosen=chosen)
        if toolbar is not None:
            props["toolbar"] = toolbar
        props.update(self._paging(state, shown))
        caption, shown_caption = _caption(ctx, say(_handler_words(self.source)))
        props["error"] = read_failed(state)
        table = table_parts.data_table(ctx, self, state, columns=specs, caption=caption, **props)
        until_read(table, state, "rfds-data-table-footnote", "a table's rounding note",
                   at_least=1 if "totals" in props else 0)
        if not shown_caption:
            _caption_unseen(table)
        from lex.lex_app.reflex.ui.pages.kinds import table_id

        anchor = table_id(ctx, self.source)       # its own, beside another table over the same handler
        watched: list = []
        if self.live:                   # live=: read again while watched; "Pause updates"; a failed refresh said
            from lex.lex_app.reflex.ui.pages import live as lv

            watched = [lv.bar(state.live_paused, state.set_live_paused, state.live_error, state.live_refresh(True),
                              state.get_full_name()),
                       lv.ticker(state.live_refresh(False), self.live, state.live_paused, anchor)]
        return rx.box(slow_notice(ctx, state), *watched, table, restorer(state), headers_level(), on_mount=state.open,
                      on_unmount=state.close, width="100%", id=anchor)   # ui.scroll_to(State.rows): the first


def until_read(component: Any, state: Any, part: str, what: str, *, at_least: int = 1) -> Any:
    """``component`` with RFDS's part of class ``part`` shown only once the table's rows have arrived (batch S, S5):
    while they load, the toolbar says no "0 results" and no rounding note stands under the skeleton."""
    from lex.lex_app.reflex.ui.pages import tree

    tree.replace(component, tree.has_class(part), lambda node: rx.cond(state.loaded_at != "", node), what=what,
                 at_least=at_least)
    return component


def read_failed(state: Any) -> rx.Component:
    """What a table shows when its read failed: RFDS's message with its Try again, and beside it the button a refusal
    offers (``ui.Refuse(action=)``: ``state.refused_offer``), which the server runs (``state.run_offer``)."""
    import rfds

    from lex.lex_app.reflex.ui import offers

    def told(tone: str) -> rx.Component:
        retry = rfds.button(say("Try again"), icon="refresh_cw", on_click=state.refresh,
                            custom_attrs={"data-rfds-part": "data-table-retry"})
        return rfds.inline_message(state.error, tone=tone, title=say("The data could not be loaded"),
                                   actions=[retry, offers.button(state.refused_offer, state.run_offer)], role="alert")

    # A refusal (ui.Refuse, a permission) amber, a failure with its reference red, as look.md says (batch S, S18).
    return rx.cond(state.refused_read, told("warning"), told("danger"))


def slow_notice(ctx: Build, state: Any) -> rx.Component:
    """Above a table: "This is taking longer than usual." with Try again, once it has read for ``ctx.slow_after``
    seconds. RFDS's deferred region times it in the browser; Try again (``retry``) restarts the read and the wait.
    A failed read shows RFDS's own message with its Try again."""
    import rfds

    from lex.lex_app.reflex.ui.pages.kinds import slow_notice as notice

    waiting = rfds.deferred_loading(rx.fragment(), loading=state.loading, fallback=notice(state.retry),
                                    delay_ms=int(ctx.slow_after * 1000), min_visible_ms=0)
    return rx.fragment(waiting, key=state.retries.to(str))


#: RFDS sets a header cell's sort button inline, on the cell's text line; a number column reverses its button and
#: isolates its digits, which lifts that line - its label stood 6 px above the text columns' labels.
HEADERS_LEVEL = "th .rfds-sort-button { vertical-align: bottom; }"


def headers_level() -> rx.Component:
    """The rule that sets every header label on one line, carried by the table itself so it holds in any app."""
    import reflex as rx

    return rx.el.style(HEADERS_LEVEL)


def restorer(state: Any) -> rx.Component:
    """What makes a table read its rows again when the stored state left them out (``RowsNotStored``).

    Reflex sends the whole state again after a reconnect (``hydrate``) -- with the rows the store left
    out -- and mounts nothing anew, so a mount cannot tell. Reflex's ``is_hydrated`` turns off when the
    page is hydrated and on once its loads are done: each time it turns on, this sends the table's
    ``restore``, on every page that shows the table -- a ``@ui.page``, a ``@ui.dashboard`` or ``ui.embed``
    in a raw page alike. ``restore`` reads only when the rows were left out.
    """
    return _Rehydrated.create(on_hydrated=state.restore)


class _Rehydrated(Fragment):
    """Sends ``on_hydrated`` each time the page has been hydrated: its first load, and every reconnect."""

    on_hydrated: EventHandler[no_args_event_spec] = field(doc="The page has been hydrated (again).")

    @classmethod
    def create(cls, **props: Any) -> Any:
        from reflex_base.components.memoize_helpers import get_memoized_event_triggers

        made = super().create(**props)
        memo = get_memoized_event_triggers(made)
        if memo:
            made.event_triggers = {**made.event_triggers, **memo}
        return made

    def _exclude_props(self) -> list[str]:
        return [*super()._exclude_props(), *self.event_triggers.keys()]

    def add_hooks(self) -> list:
        trigger = self.event_triggers.get("on_hydrated")
        if trigger is None:
            return []
        hydrated = rx.State.is_hydrated
        return [Var(f"useEffect(() => {{ if (!{hydrated}) return; ({Var.create(trigger)})(); }}, [{hydrated}]);",
                    _var_data=VarData.merge(hydrated._get_all_var_data(),
                                            VarData(position=Hooks.HookPosition.POST_TRIGGER)))]


def _export_split(state: Any) -> rx.Component:
    """The table's Export: RFDS's split button - "Export" (CSV) and the menu of every format - as one control.

    Built from the same RFDS parts, words and marks as ``rfds.export_menu`` (an attached ``button_group``,
    ``data-slot="rfds-export-menu"``), with one difference: the menu's half is the same secondary button
    as "Export". RFDS's own leaves it a bare ghost icon pressed against the filled "Export", which reads
    as two buttons overlapping rather than one.
    """
    from rfds.components.actions import button, button_group, icon_button, menu, menu_item
    from rfds.i18n import t

    names = {"csv": t("exports.kind.csv", "CSV"), "xlsx": t("exports.kind.xlsx", "Excel (XLSX)")}
    busy = state.exporting
    trigger = icon_button("chevron_down", label=t("exports.more_formats", "More export formats"), intent="secondary",
                          disabled=busy, tooltip=False, class_name="rfds-split-button-trigger")
    group = button_group(
        button(t("exports.export", "Export"), icon="export", loading=busy, disabled=busy,
               on_click=state.export("csv")),
        menu(trigger, *(menu_item(label, on_select=state.export(kind)) for kind, label in names.items()), align="end"),
        attached=True, class_name="rfds-split-button rfds-export-menu")
    group.custom_attrs["data-slot"] = "rfds-export-menu"
    return group


def _caption(ctx: Build, made_up: Any) -> tuple[Any, bool]:
    """The words RFDS's caption names the table by, and whether the caption is shown.

    RFDS's table must have a caption: it names the table and its scroll region for a screen reader. It
    is the title of the table's section or page, or the name ``ui.embed`` was given. Shown, it is the
    only heading the table has; where a heading on the page already says it (``ctx.headed``) it is kept
    for screen readers only, never shown twice. Where the author wrote no words for the table,
    ``made_up`` names it -- the model's plural name, or the ``@ui.rows`` handler's -- and is never shown.
    """
    if isinstance(ctx.caption, rx.Var) or ctx.caption:
        return say(ctx.caption), not ctx.headed
    return made_up, False


def _caption_unseen(table: rx.Component) -> None:
    """``table``'s caption (and its narrow card view's) for screen readers only: RFDS's ``rfds-sr-only``.

    RFDS's own patterns caption a table under a heading that way. ``rfds.data_table`` takes no word for
    it, so its caption is found by its class; when RFDS builds it otherwise this stops with a sentence,
    never silently showing the caption twice.
    """
    found: list = []

    def walk(node: Any) -> None:
        names = getattr(node, "class_name", None)
        if isinstance(names, str) and {"rfds-data-table-caption", "rfds-dt-cards-caption"} & set(names.split()):
            node.class_name = f"{names} rfds-sr-only"
            found.append(node)
        for child in getattr(node, "children", None) or ():
            walk(child)

    walk(table)
    if len(found) != 2:
        raise RuntimeError(f"lex.ui: RFDS's data table is not built as lex.ui reads it ({len(found)} captions found, "
                           "2 expected), so its caption cannot be kept for screen readers only. lex.ui must be "
                           "updated for this version of RFDS.")


def _handler_words(handler: Any) -> str:
    """What a ``@ui.rows`` handler's rows are, in words: its state's name and its own (``FundState.holdings``:
    "Fund holdings"; a handler called ``rows`` is its state's: ``Commitments.rows``, "Commitments")."""
    state = re.sub(r"State$", "", handler.state.__name__) or handler.state.__name__
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", state).split()
    if handler.fn.__name__ != "rows":
        words += handler.fn.__name__.split("_")
    return " ".join(words).lower().capitalize()


def _export_columns(cols: list[Column]) -> tuple[tuple[str, str], ...]:
    """The exported columns: each column's field and its header, and a money column's currency field beside it.

    An exported row holds one value per header, so every header is its own: a currency column is "Currency", or
    "Currency (Commit)" after its amount when the table exports more than one; a label two columns share gets
    " (2)", " (3)" on its repeats. No column is lost to another one's header.
    """
    out: list[tuple[str, str, str]] = []            # (field, label, the amount a currency belongs to)
    for c in cols:
        out.append((c.key, _plain_label(c), ""))
        if c.currency and not _CODE.fullmatch(c.currency) and c.currency not in [k for k, _, _ in out] \
                and c.currency not in [col.key for col in cols]:
            out.append((c.currency, "Currency", _plain_label(c)))
    currencies = [one for one in out if one[2]]
    plain = [label for _, label, of in out if not of]
    if len(currencies) > 1 or (currencies and "Currency" in plain):
        out = [(field, f"Currency ({of})" if of else label, of) for field, label, of in out]
    named: list[tuple[str, str]] = []
    taken = {label for _, label, _ in out}            # a repeat's header never takes another column's own label
    used: set[str] = set()
    for field, label, _ in out:
        header, count = label, 1
        while header in used or (header != label and header in taken):
            count += 1
            header = f"{label} ({count})"
        used.add(header)
        named.append((field, header))
    return tuple(named)


def _is_model(source: Any) -> bool:
    return isinstance(source, type) and hasattr(source, "_meta")


def _share_bar(share: Any, label: Any) -> rx.Component:
    """RFDS's progress bar for a share from 0 to 1 (a value outside is cut to it); an empty cell, or one holding no
    number ("n/a", "50%"), shows RFDS's mark."""
    import rfds

    data = share._get_all_var_data()
    given = rx.Var(_js_expr=f"(({share!s}) !== null && ({share!s}) !== undefined && ({share!s}) !== '' "
                            f"&& !isNaN(Number({share!s})))", _var_type=bool, _var_data=data)
    percent = rx.Var(_js_expr=f"Math.max(0, Math.min(100, Math.round((Number({share!s}) || 0) * 100)))",
                     _var_type=int, _var_data=data)
    bar = rfds.progress_bar(percent, label=label)
    from lex.lex_app.reflex.ui.pages import tree

    # The column's header names the bar: its label is the bar's name for a screen reader only, never repeated in
    # every cell (batch S, S15).
    tree.drop(bar, tree.has_class("rfds-progress-bar-label"), what="a progress bar's label")
    return rx.cond(given, bar, rfds.empty_value())


def tagged(value: Any) -> rx.Component:
    """A cell's tag (``ui.column(tag=)``): RFDS's small tag while the row's field holds text, else nothing."""
    import rfds

    held = rx.Var(_js_expr=f"((({value}) ?? '') !== '')", _var_type=bool, _var_data=value._get_all_var_data())
    return rx.cond(held, rx.el.span(rfds.tag(value.to(str)), custom_attrs={"data-lex-tag": "true"}), rx.fragment())


def _renderer(ctx: Build, c: Column, table: Any = None) -> Callable[[Any], rx.Component] | None:
    """How lex-app draws a cell RFDS has no kind for: a toned status, tags, a link, or ``show=``."""
    import rfds

    field = c.key
    if c.show is not None:
        def drawn(row: Any) -> rx.Component:
            # Drawn once per row: a button's dialog, drawn once beside the page, cannot use the row's words. A button
            # whose first value is the row's key (``row["id"]``) acts only on a row the table holds now, for this
            # tab and person (``rows_table.row_key``, as a table's held actions): its handler, or the dialog it
            # opens -- the opening and the submit -- refuse any other key (``picks``, a list with no field).
            at = ctx.at(f"columns[{field}]", "cell")
            shown_by = getattr(table, "_shown_by", None)
            each = (shown_by, "", table.key or "id", row) if shown_by is not None else ()    # the table's own key
            return c.show(row).build(dataclasses.replace(at, loop=(*at.loop, str(row)), each=each))

        return drawn
    if c.tag is not None:
        tag = c.tag
        return lambda row: rfds.cluster(rx.el.span(row[field].to(str), class_name="rfds-cell-text"),
                                        tagged(row[tag]), gap="2")
    if c.open is not None:
        target = c.open
        return lambda row: rx.cond(row[target].to(str) != "", rfds.link(row[field].to(str), href=row[target].to(str)),
                                   rx.el.span(row[field].to(str)))
    if c.kind == "status":
        from lex.lex_app.reflex.ui.pages.vocab import toned

        tones, words = dict(c.tones), dict(c.words)
        # The one rule of a status from a value, as ui.status(tones=) has it; an empty cell shows RFDS's empty mark.
        return lambda row: toned(row[field].to(str), tones, words, empty=rfds.empty_value())
    if c.kind == "progress":
        return lambda row: _share_bar(row[field], say(_plain_label(c)))
    if c.kind == "number" and c.digits is None:
        from lex.lex_app.reflex.ui.pages.vocab import digits_of

        # A whole number shows no decimals ("4", never "4.00"), as a fact and a stat show it (batch S, S8).
        return lambda row: rfds.number(row[field], digits=digits_of(row[field]))
    if c.kind == "tag":
        return lambda row: rx.cond(row[field].to(str) != "", rfds.tag(row[field].to(str)), rx.fragment())
    if c.kind == "tags":
        return lambda row: rfds.cluster(rx.foreach(row[field].to(list[str]), lambda tag: rfds.tag(tag)), gap="1")
    return None


def table(source: Any, *, columns: Any = (), key: str | None = None, where: dict | None = None, open: Any = None,
          search: bool = False, filters: Any = (), export: bool = False, totals: dict | None = None,
          row_actions: Callable[[Any], Any] | None = None, empty: Any = None, visible: Any = None,
          page_size: int = 25, choose_columns: bool = False, totals_of_all: bool = False,
          select: str | None = None, select_if: str | None = None, actions: Any = (), group_by: str | None = None,
          group_actions: Any = (), more_after: int | None = None, expand: Any = None, expand_columns: Any = (),
          remember: str | None = None, total_row: Any = None, sticky_header: bool = True, live: Any = None,
          group_cells: dict | None = None, group_label: Any = None, group_tick: bool = False,
          ticked: Any = None) -> Table:
    """Rows from a model, or from a ``@ui.rows`` handler, paged on the server and read as the user.

    Where the rows come from:
      ``ui.table(Holding, where={"fund": FundState.id}, ...)`` -- a model, read through lex-app's
      API. ``where=`` chooses which rows to show; who may see them is decided by the model's
      ``permission_list`` / ``permission_read``, never by ``where=``.
      ``ui.table(FundState.holdings, ...)`` -- a ``@ui.rows`` handler's list of dicts.

    What the user can do:
      ``search=True`` a search box (``search=FIND``, a ``ui.find`` box the page shows, searches several tables at
      once); ``filters=["kind", "created"]`` a filter per column - a dropdown of its values (a rows table's
      column holding more than 50 shows none; search it), or a range of days for a ``date`` or ``datetime``
      column; ``export=True``
      CSV and Excel of every matching row, every column under its own header ("Currency (Commit)"
      when two amounts carry currencies, "Value (2)" for a repeated label); ``open=`` a page (the row's key goes into its one
      argument, a real link), or the name of a field holding each row's ``ui.address`` (the row is
      a button that opens it); ``row_actions=lambda row: [ui.button(...)]``; ``choose_columns=True``
      RFDS's "Columns" menu, where the user hides, orders and sizes the columns (a width typed in;
      the first column always shows and stays first; kept until the tab is closed).

    What lex-app does by itself:
      25 rows a page (``page_size=50`` another number, up to 200, RFDS's limit for a table in the
      browser: ``page_size=200`` for every row of a file in one scroll), a pager with a choice of
      rows per page only while the rows do not fit one page, sorting by column, loading rows, the error in place, ``empty=`` when there are no
      rows, "No rows match" with a way to clear the search; ``totals={"amount": "sum"}`` adds a
      totals row over every matching row (``totals_of_all=True``: over every row, whatever the
      search and filters leave), one per currency; while a search or filter is on, its label says
      which ("Total of matching rows", "Total of all rows").

    Rows the user picks and acts on (a ``@ui.rows`` table):
      ``select="many"`` (a tick per row and one for the page) or ``"one"``; ``select_if="can_send"``
      the row's field saying it can be ticked; ``actions=[ui.button("Send", State.send, needs="many")]``
      in the toolbar, greyed until the ticks fit ("Choose a row in the table first.", "Choose one
      row."). The handler takes ``keys`` (``needs="one"``: ``key``): the ticked rows' keys, as text,
      checked on the server against the rows the table holds now. The ticks belong to the visit, unless
      ``ticked=State.chosen`` (a ``list[str]`` field of the rows handler's state) keeps them: each read takes the
      ticks from that field (a handler may set it: rows ticked by a rule) and each tick is written back to it, only
      keys of rows the table holds and may tick.
      ``group_by="folder"`` a group row per value, with its count, opened and closed;
      ``group_actions=[ui.button("Approve all", State.approve)]`` on each group row, the handler
      taking ``group`` (the value as text, checked likewise; it acts on the whole group, so a handler
      narrows as the table does -- ``view`` gives the chips; a handler a table holds -- a toolbar or group
      action, a card's switch -- runs only from that table: used elsewhere too, the page is refused when
      built); ``more_after=5`` the first rows of a group and "Show N more".
      ``group_cells={"amount": "sum", "files": "count", "due": first_due}`` the group row's own
      cells under those columns -- a sum, a count of rows, or a function of the group's rows returning
      the value, given the rows as the server holds them (the fields the table uses; amounts as
      ``Decimal``, dates as ``date``/``datetime``) -- worked out on the server;
      ``group_label=lambda row: ui.text(row["path"])`` a second line under the group's name, from the
      group's first row; ``group_tick=True`` (with ``select="many"``) a tick on each group row for
      every row of the group the person may tick (checked on the server).
      ``expand=lambda row: [ui.fact(...)]`` a detail area under a row, or
      ``expand=State.lines`` (a ``@ui.rows`` taking ``key``) with ``expand_columns=[...]``: read on
      the server when the row opens, and again whenever the rows are. ``filters=`` may also hold ``ui.chips`` and
      ``ui.switch_filter``, whose values the rows handler takes as ``view``; ``remember="browser"``
      keeps the dropdowns, ranges, chips and switches in the browser, per table.
      ``total_row=State.total`` the data's own total row (a ``@ui.rows`` giving one row), instead
      of ``totals=``. ``sticky_header=False`` lets a long table grow with the page instead of
      scrolling in its own region under a header that stays.

    A table that changes while it is open (a status board, an inbox), over a ``@ui.rows`` handler:
      ``live=10`` reads the rows again every 10 seconds while the person watches it -- the tab visible, the table
      on screen -- without the loading state; a "Pause updates" switch stops it, and a failed read keeps the rows
      shown and says what failed, with Try again.

    ``columns`` are field names or ``ui.column(...)``s; the first names the row and is plain text.
    ``key`` names the field that tells rows apart (a model: its primary key; rows: ``"id"``). Only
    the fields the table uses reach the browser. A model table is shown only to users who may read
    the model; ``visible=True`` shows it to everyone, and the rows are still read as the user.
    """
    if isinstance(columns, str):
        raise TypeError(f"ui.table(columns=) takes a list of names: columns=[{columns!r}]")
    if isinstance(filters, str):
        raise TypeError(f"ui.table(filters=) takes a list of column names: filters=[{filters!r}]")
    if totals is not None and not isinstance(totals, dict):
        raise TypeError("ui.table(totals=) takes {column: \"sum\"}: totals={\"amount\": \"sum\"}")
    if where is not None and not isinstance(where, dict):
        raise TypeError("ui.table(where=) takes {field: value}: where={\"fund\": FundState.id}")
    if row_actions is not None and not callable(row_actions):
        raise TypeError("ui.table(row_actions=) takes a function of the row: "
                        "row_actions=lambda row: [ui.button(\"Approve\", State.approve, row[\"id\"])]")
    if key is not None and not (isinstance(key, str) and _FIELD.fullmatch(key)):
        raise ValueError(f"ui.table(key=) names the field that tells rows apart; got {key!r}")
    if isinstance(page_size, bool) or not isinstance(page_size, int) or not 1 <= page_size <= MAX_PAGE:
        raise ValueError(f"ui.table(page_size=) takes a number of rows from 1 to {MAX_PAGE}; got {page_size!r}. For "
                         f"every row on one page write page_size={MAX_PAGE}, RFDS's limit for a table in the browser.")
    if not isinstance(totals_of_all, bool):
        raise TypeError(f"ui.table(totals_of_all=) takes True or False; got {totals_of_all!r}. "
                        "`totals_of_all=True` sums every row, whatever the search and filters leave.")
    cols = tuple(columns) if isinstance(columns, (list, tuple)) else (columns,)
    from lex.lex_app.reflex.ui.pages import table_parts

    given = tuple(filters)
    names = tuple(one for one in given if not isinstance(one, table_parts.VIEW_PARTS))
    views = tuple(one for one in given if isinstance(one, table_parts.VIEW_PARTS))
    if empty is None and any(isinstance(one, table_parts.SwitchFilter) and one.hidden for one in views):
        raise ValueError("ui.switch_filter(hidden=) says its line under the table's empty state: give the table "
                         "empty=, such as empty=\"No open requests\".")
    more = table_parts.checked(select=select, select_if=select_if, actions=actions, group_by=group_by,
                               group_actions=group_actions, more_after=more_after, expand=expand,
                               expand_columns=expand_columns, remember=remember, total_row=total_row,
                               sticky_header=sticky_header, views=views, group_cells=group_cells,
                               group_label=group_label, group_tick=group_tick)
    from lex.lex_app.reflex.ui.pages.finds import Find
    from lex.lex_app.reflex.ui.pages.live import seconds_of

    if ticked is not None and not isinstance(ticked, rx.Var):
        raise TypeError(f"ui.table(ticked=) is a list[str] field of the rows handler's state (ticked=State.chosen); "
                        f"got {ticked!r}")
    if isinstance(search, (Part, rx.Var)) and not isinstance(search, Find):
        raise TypeError(f"ui.table(search=) is True (a box of its own) or a ui.find(...) box the page shows; "
                        f"got {search!r}")
    return Table(source, cols, open, empty, visible, key, where, bool(search), names, bool(export),
                 totals, row_actions, page_size, bool(choose_columns), totals_of_all, **more,
                 live=seconds_of("ui.table(", live), ticked=ticked,
                 finder=search if isinstance(search, Find) else None, filter_order=given)
