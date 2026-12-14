"""The table state lex-app generates for each table over a ``@ui.rows`` handler.

The handler returns every row; this state searches, filters, sorts and pages them on the server
(RFDS's ``query_rows``), works out the totals and the filters' choices, and keeps only the visible
page -- cut down to the fields the table uses -- in the state the browser receives.
"""

from __future__ import annotations

import datetime
import decimal
import hashlib
import json
import logging
import re
import weakref
from collections.abc import Mapping, Sequence
from typing import Any, ClassVar

import reflex as rx
from rfds.patterns.exports.state import ExportMixin
from rfds.state.selection import SelectionMixin
from rfds.state.table import DataTableMixin, fold, query_rows

from lex.lex_app.reflex.data import ChosenColumns, ReadAgain, RowsNotStored, _iso_day, rows_read
from lex.lex_app.reflex.ui import rows as rows_mod

#: Most distinct values a filter offers. A column holding more shows no dropdown (its rows still show, a warning is
#: logged): search it instead.
MAX_CHOICES = 50

_LOG = logging.getLogger(__name__)
#: (table state, column) already logged as holding too many values: logged once per process, not on every read.
_CROWDED_LOGGED: set[tuple[str, str]] = set()
#: The value of a filter's "All" (a dropdown has no empty value).
ALL = "__all__"

#: Rows handler key -> the table states that read it; route -> the table states on that page.
_BY_HANDLER: dict[str, list[type]] = {}
_BY_ROUTE: dict[str, list[type]] = {}
#: Route -> every table state on that page, model tables and those under a load too: told to ``restore``.
_SHOWN_ON: dict[str, list[type]] = {}
_BY_OWNER: dict[str, list[type]] = {}
_CACHE: dict[tuple, type] = {}
#: A built ui.table part -> the state class built for it (for ``ui.testing.rows(table=...)``). Weak: a part
#: that is dropped leaves it, and a new part is never taken for an old one that had its address.
_CACHE_BY_TABLE: "weakref.WeakKeyDictionary[Any, type]" = weakref.WeakKeyDictionary()
#: A table state's class name -> the table it was made for (:func:`_class_name`).
_NAMES: dict[str, tuple] = {}

#: The most rows a table shows open with their details at once (``expand=`` a rows handler).
MAX_OPEN = 20
#: The most rows a row's detail area shows (``expand=`` a rows handler).
MAX_DETAIL = 50
#: The most groups a table remembers as closed or shown in full (``group_by=``).
MAX_GROUPS = 200

#: How long a table keeps its rows handler's rows in this process's memory while it is not used, in seconds.
ROWS_IDLE = 600
#: (tab, user, table state, search, view) -> [when last used, the rows as the table shows them, its own total row]. In
#: this process's
#: memory only, like a ``ui.private`` value: never in a state Reflex stores (Redis, disk). A page turn, a
#: sort, a filter or a search the handler does not do itself reads them here, not from the handler.
_KEPT: dict[tuple, list] = {}


def _kept_key(state: Any, query: str) -> tuple:
    from lex.lex_app.reflex.ui import context

    cls = type(state)
    try:
        tab = str(state.router.session.client_token or "")
    except Exception:  # noqa: BLE001 - no tab: nothing is kept for it
        tab = ""
    view = json.dumps(state._view(), sort_keys=True) if cls.takes_view else ""
    return tab, context.user_id_of(state), cls.get_full_name(), query if cls.takes_search else "", view


def forget_rows(state: Any = None, *, tab: str | None = None) -> None:
    """Drop the rows kept for one table of a tab (``state``), or for every table of ``tab`` (a new visit)."""
    if state is not None:
        key = _kept_key(state, "")
        gone = [one for one in _KEPT if one[:3] == key[:3]]
    else:
        gone = [one for one in _KEPT if one[0] == tab]
    for one in gone:
        _KEPT.pop(one, None)


def _prune(now: float) -> None:
    for one in [key for key, entry in _KEPT.items() if now - entry[0] > ROWS_IDLE]:
        _KEPT.pop(one, None)


def handler_key(handler: Any) -> str:
    return f"{handler.state.get_full_name()}.{handler.fn.__name__}"


class LexRowsTableState(DataTableMixin, ExportMixin, ChosenColumns, RowsNotStored, ReadAgain, mixin=True):
    """RFDS's server-paged table over the rows a ``@ui.rows`` handler returns (never stored: ``RowsNotStored``)."""

    rows_not_stored: ClassVar[bool] = True

    owner: ClassVar[Any] = None
    handler_name: ClassVar[str] = ""
    key_field: ClassVar[str] = "id"
    takes_search: ClassVar[bool] = False
    needed: ClassVar[tuple[str, ...]] = ()            # fields every row must have (the columns')
    open_fields: ClassVar[tuple[str, ...]] = ()       # fields that hold a ui.address
    row_open: ClassVar[str] = ""                      # the row's own open= field, if any
    tags_fields: ClassVar[tuple[str, ...]] = ()
    choice_fields: ClassVar[tuple[str, ...]] = ()
    date_fields: ClassVar[tuple[str, ...]] = ()       # date columns among the filters: a range of days
    search_fields: ClassVar[tuple[str, ...]] = ()     # the text columns a search looks in
    totals_spec: ClassVar[tuple[Mapping[str, Any], ...]] = ()
    totals_currency: ClassVar[str] = ""               # the money field whose currency splits the totals
    totals_of_all: ClassVar[bool] = False             # the totals sum every row, not only the matching ones
    export_columns: ClassVar[tuple[tuple[str, str], ...]] = ()
    export_kinds: ClassVar[dict[str, str]] = {}       # an exported column's label -> its semantic kind
    query_param: ClassVar[str] = ""
    searchable: ClassVar[bool] = False                # the table has a search box
    exportable: ClassVar[bool] = False                # the table has an export menu
    #: The ``requires=`` of the ``@ui.page`` the table is on: asked before every read, as the rows
    #: handler's own ``requires=`` is.
    requires: ClassVar[tuple] = ()
    #: ``ui.table(select=)``: "one" or "many" rows can be ticked; ``select_if=``: the row's field saying it can be.
    select: ClassVar[str] = ""
    select_if: ClassVar[str] = ""
    #: ``ui.table(ticked=State.chosen)``: the rows handler's state's ``list[str]`` field the ticks are kept in.
    ticked_field: ClassVar[str] = ""
    #: ``ui.cards(picture=)``: the row field holding an image address, kept only when it is the app's or https.
    picture_field: ClassVar[str] = ""
    #: ``ui.table(search=ui.find(...))``: the feed whose box searches this table (``State.ui_find``).
    search_feed: ClassVar[str] = ""
    #: ``ui.table(group_by=, more_after=)``: the field whose value groups the rows; how many a group shows at first.
    group_by: ClassVar[str] = ""
    more_after: ClassVar[int] = 0
    #: ``ui.table(group_cells=, group_label=)``: a group row's own cells ((column, "sum" | "count" | function), ...),
    #: and the fields of the group's first row its label's second line reads.
    group_cells: ClassVar[tuple] = ()
    group_first: ClassVar[tuple[str, ...]] = ()
    #: ``ui.table(group_tick=True)`` (with ``select="many"``): a tick on each group row.
    group_tick: ClassVar[bool] = False
    #: ``ui.table(expand=State.detail, expand_columns=)``: the owner's rows handler taking a row's key, its fields.
    expand_handler: ClassVar[str] = ""
    expand_fields: ClassVar[tuple[str, ...]] = ()
    #: ``ui.chips`` / ``ui.switch_filter``: ((name, "chips", (values...)) | (name, "switch", ())), in order.
    view_spec: ClassVar[tuple] = ()
    takes_view: ClassVar[bool] = False              # the rows handler takes ``view``
    #: ``ui.switch_filter(visible_when=)``: ((the switch, the chips, (the values that show it)), ...) (G90).
    switch_when: ClassVar[tuple] = ()
    #: ``ui.switch_filter(hidden=)``: the switch whose hidden rows an empty table counts (G90).
    hidden_switch: ClassVar[str] = ""
    remember: ClassVar[bool] = False                # ``remember="browser"``: the filters kept in the browser
    #: ``ui.table(total_row=State.total)``: the owner's rows handler giving the data's own total row.
    total_handler: ClassVar[str] = ""

    shown: bool = False
    totals_rows: list[dict] = []
    choices: dict[str, list[dict[str, str]]] = {}
    #: The filtered columns holding more than MAX_CHOICES values when the rows were last read: no dropdown is drawn.
    crowded: list[str] = []
    chosen: dict[str, str] = {}
    dates: dict[str, dict[str, str]] = {}             # a date filter's range, as its picker shows it
    _row_to: dict[str, str] = {}
    #: The totals of every row (``totals_of_all``), worked out when the table last read its rows: a
    #: search or a filter keeps them, so a handler that searches is not asked for every row each time.
    _totals_all: list[list[dict]] = []
    _totals_all_read: bool = False

    # -- events ----------------------------------------------------------------------------------
    @rx.event
    async def open(self):
        """The table appeared: read the first page (on a list page, with the address's search)."""
        forget_rows(self)                       # what the handler gives now, not what it gave last time
        self.shown = True
        if "live_error" in type(self).base_vars:     # live=: opened again, live again, nothing failed yet
            self.live_error, self.live_paused = "", False
        self.page = 0
        self._totals_all_read = False
        self._new_visit()
        if type(self).remember:
            self._recall()
        name = type(self).query_param
        if name:
            self.query = " ".join(str(self.router.page.params.get(name, "") or "").split())[:200]
        if type(self).search_feed:              # searched by a ui.find box: its text in this visit
            from lex.lex_app.reflex.ui.state import State

            self.query = str(dict((await self.get_state(State)).ui_found).get(type(self).search_feed, ""))
        async for _ in self.load():
            yield

    @rx.event
    def close(self):
        """The table left the screen: it forgets what it showed, so no row stays in the tab's state."""
        self.shown = False
        self.page_rows = []
        self.total_rows = 0
        self.totals_rows = []
        self.choices = {}
        self.crowded = []
        self._row_to = {}
        if type(self).select == "many":
            self.page_tickable = []
        self._new_visit()
        forget_rows(self)

    @rx.event
    async def reread(self):
        """Read again if the table is on screen: after a handler of its state, or ``ui.refresh``."""
        if not self.shown:
            return
        self._new_rows()
        async for _ in self.load():
            yield

    @rx.event
    async def reopen(self):
        """The page opened again (a new record, the same page): the first page, read again."""
        if not self.shown:
            return
        self._new_rows()
        self.page = 0
        self._new_visit()
        async for _ in self.load():
            yield

    @rx.event(supersedes=True)
    async def set_query(self, value: str):
        text = " ".join(str(value or "").split())[:200]
        if text == self.query or not type(self).searchable:      # no search box: no search
            return
        self.query = text
        self.page = 0
        async for _ in self.load():
            yield
        name = type(self).query_param
        if name:
            yield rx.call_script(
                "(() => { const u = new URL(window.location.href); const v = " + json.dumps(text) + "; "
                f"if (v) {{ u.searchParams.set({json.dumps(name)}, v); }} else {{ u.searchParams.delete({json.dumps(name)}); }} "
                "window.history.replaceState(window.history.state, '', u); })()")

    @rx.event
    async def set_choice(self, field: str, value: str):
        """A filter's choice; ``""`` removes the filter. Only a value the column holds is taken, of any length."""
        if field not in type(self).choice_fields:
            return
        value = "" if value is None else str(value)
        if value and value != ALL and not await self._offered(field, value):
            return                              # not a value of the column: nothing the browser makes up is kept
        async for _ in choose(self, field, value):
            yield

    async def _offered(self, field: str, value: str) -> bool:
        """Whether ``value`` is one the dropdown of ``field`` offers: a value of the column among the rows the table
        holds before its filters (as :meth:`_choices` finds them)."""
        try:
            rows = await self._all(self.query)
        except Exception:  # noqa: BLE001 - rows that cannot be read offer nothing; the table says why when it reads
            return False
        for row in rows:
            got = row.get(field)
            if any(item not in (None, "") and str(item) == value for item in (got if isinstance(got, list) else [got])):
                return True
        return False

    @rx.event
    async def set_dates(self, field: str, value: Mapping[str, Any]):
        """A date filter's range, ``{"start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}``; both empty remove it."""
        if field not in type(self).date_fields:
            return
        value = value if isinstance(value, Mapping) else {}
        start, end = (_day(value.get("start")), _day(value.get("end")))
        filters, dates = dict(self.filters), dict(self.dates)
        if start or end:
            filters[field], dates[field] = {"op": "between", "value": [start, end]}, {"start": start, "end": end}
        else:
            filters.pop(field, None)
            dates.pop(field, None)
        self.filters, self.dates, self.page = filters, dates, 0
        async for _ in self.load():
            yield

    def _store_filter(self, key: str, value: Mapping[str, Any]) -> bool:
        # Only the table's own filters: a filter on any other field would let the browser learn,
        # from the count of matching rows, a value the table does not show.
        if key not in type(self).choice_fields:
            raise ValueError(f"{type(self).__name__}: {key!r} is not one of the table's filters")
        return super()._store_filter(key, value)

    @rx.event
    async def clear_filters(self):
        """"Clear filters": every filter, and the dropdowns and ranges that show them."""
        self.chosen, self.dates = {}, {}
        if self.filters:
            self.filters = {}
            await self._after_filter_change()

    @rx.event
    async def remove_filter(self, key: str):
        self.chosen = {k: v for k, v in self.chosen.items() if k != key}
        self.dates = {k: v for k, v in self.dates.items() if k != key}
        if key in self.filters:
            self.filters = {k: v for k, v in self.filters.items() if k != key}
            await self._after_filter_change()

    @rx.event
    async def go(self, key: str):
        """A row whose link is decided per row: open the address its rows handler gave it.

        The addresses of the page shown are not stored with the state; after the state was stored the
        rows are read again to find the row's.
        """
        where = self._row_to.get(str(key), "")
        if not where and type(self).row_open:
            rows = await self._all(self.query)
            found = next((row for row in rows if str(row.get("id")) == str(key)), None)
            where = str((found or {}).get(type(self).row_open, "") or "")
        if where:
            return rx.redirect(where)
        return None

    # -- reading ---------------------------------------------------------------------------------
    async def _all(self, query: str) -> list[dict]:
        """Every row, as the table shows it: read as the user, checked, in wire form.

        The handler is asked when the table appears, after ``reread`` (a handler of its state, ``ui.refresh``),
        ``reopen`` and a new visit, and for each search it does itself; in between -- a page turn, a sort, a
        filter, a search among the rows -- the rows it gave are read from this process's memory
        (:data:`_KEPT`), until :data:`ROWS_IDLE` seconds unused.
        """
        from rfds.errors import RFDSUserError

        try:
            rows = await self._all_checked(query)
            if self.refused_read:           # read: the last refusal's colour goes with it
                self.refused_read = False
            return rows
        except RFDSUserError as refused:    # the table's error: a refusal's button is offered beside Try again
            await self._offer(getattr(refused, "lex_action", ()))
            self.refused_read = bool(getattr(refused, "lex_refused", False))     # amber, or red (batch S, S18)
            raise

    async def _all_checked(self, query: str) -> list[dict]:
        import time

        cls = type(self)
        if cls.requires:                    # the page's: asked before the kept rows are shown too
            from lex.lex_app.reflex.ui.handlers import check_page_requires

            await check_page_requires(self, cls.requires)
        if self.refused_offer:              # read again: the last refusal and its button are gone
            await self._offer(())
        key, now = _kept_key(self, query), time.monotonic()
        _prune(now)
        kept = _KEPT.get(key)
        if kept is not None:
            kept[0] = now
            return kept[1]
        rows = await self._read_all(query)
        total = await self._read_total() if cls.total_handler else None
        hidden = await self._read_hidden(query) if cls.hidden_switch and not rows else 0
        if cls.takes_search and key[3]:
            # A handler that searches for itself: the rows of the search shown and the unsearched ones (what
            # ``totals_of_all`` sums) are kept, never one copy per search typed.
            for one in [k for k in _KEPT if k[:3] == key[:3] and k[4] == key[4] and k[3] not in (key[3], "")]:
                _KEPT.pop(one, None)
        _KEPT[key] = [now, rows, total, hidden]
        return rows

    def _kept_hidden(self, query: str) -> int:
        """How many rows the switch with ``hidden=`` hides, counted when the rows ``query`` gave were read (G90)."""
        kept = _KEPT.get(_kept_key(self, query))
        return int(kept[3]) if kept is not None and len(kept) > 3 else 0

    async def _read_hidden(self, query: str) -> int:
        """The handler gave no rows: how many it gives with the switch that says ``hidden=`` on, while that switch is
        off and shown (G90). Read as the user, as the rows are; only the count is kept. A failure counts nothing."""
        import logging

        cls = type(self)
        name = cls.hidden_switch
        view = self._view()
        if view.get(name) is not False or not self._switch_shown(name, view):
            return 0
        handler = getattr(cls.owner, cls.handler_name)
        try:
            owner = await self.get_state(cls.owner)
            raw = await rows_mod.read(handler, owner, search=query if cls.takes_search else "",
                                      view={**view, name: True})
            return len(raw)
        except Exception:  # noqa: BLE001 - the rows were read; the line about the hidden ones is left out
            logging.getLogger(__name__).info("lex.ui: %s could not count the rows %r hides", handler.fn.__ui_key__,
                                             name, exc_info=True)
            return 0

    def _kept_total(self, query: str) -> list[dict]:
        """The data's own total row (``total_row=``) read with the rows ``query`` gave, as RFDS's total row."""
        kept = _KEPT.get(_kept_key(self, query))
        return [kept[2]] if kept is not None and len(kept) > 2 and kept[2] is not None else []

    async def _read_total(self) -> dict | None:
        """The owner's ``total_row=`` handler's one row, in wire form, as RFDS's total row."""
        from rfds.errors import RFDSUserError

        from lex.lex_app.reflex.data import wire_value

        cls = type(self)
        handler = getattr(cls.owner, cls.total_handler)
        try:
            owner = await self.get_state(cls.owner)
            raw = await rows_mod.read(handler, owner, view=self._view())
            if len(raw) > 1:
                raise rows_mod.RowsError(f"{handler.fn.__ui_key__} returned {len(raw)} rows; the table's total_row= "
                                         "handler returns its one total row.")
        except Exception as exc:  # noqa: BLE001 - the table's error slot, never the exception's text
            raise rows_mod.failure(exc, handler.fn.__ui_key__, "") from None
        if not raw:
            return None
        keep = set(cls.row_fields)
        row = {name: wire_value(value) for name, value in raw[0].items() if name in keep}
        return {**row, "id": "__total__", "_row_kind": "total"}

    async def _read_all(self, query: str) -> list[dict]:
        """Every row from the rows handler, read as the user now."""
        from rfds.errors import RFDSUserError

        cls = type(self)
        handler = getattr(cls.owner, cls.handler_name)
        try:
            owner = await self.get_state(cls.owner)
            raw = await rows_mod.read(handler, owner, search=query if cls.takes_search else "", view=self._view())
            return self._wire(handler.fn.__ui_key__, raw)
        except Exception as exc:  # noqa: BLE001 - the table's error slot, never the exception's text
            raise rows_mod.failure(exc, handler.fn.__ui_key__, "") from None

    @classmethod
    def _wire(cls, key: str, raw: list) -> list[dict]:
        from lex.lex_app.reflex.data import wire_value
        from lex.lex_app.reflex.ui.pages.links import Address

        from lex.lex_app.reflex.data import local_day

        keep = set(cls.row_fields)
        # A date column shows a day: a date-time the API answered is its day in lex-app's time zone (batch S, S3).
        days = {str(spec.get("field")) for spec in cls.table_columns or () if spec.get("kind") == "date"}
        out: list[dict] = []
        seen: set[str] = set()
        for index, row in enumerate(raw):
            missing = [name for name in (cls.key_field, *cls.needed) if name not in row]
            if missing:
                raise rows_mod.RowsError(f"{key}: row {index} has no {', '.join(missing)}; every row needs the "
                                         f"table's key ({cls.key_field!r}) and each column's field.")
            ident = str(row[cls.key_field])
            if ident in seen:
                raise rows_mod.RowsError(f"{key}: two rows have the key {ident!r}; `key=` names a field whose "
                                         "value is different on every row.")
            seen.add(ident)
            wire: dict[str, Any] = {}
            for name, value in row.items():
                if name not in keep:            # a field the table does not use never leaves the server
                    continue
                if name in cls.open_fields:
                    wire[name] = str(value) if isinstance(value, Address) else ""
                elif name == cls.picture_field:
                    wire[name] = picture_address(value)
                elif name in cls.tags_fields:
                    items = value if isinstance(value, (list, tuple, set)) else ([] if value in (None, "") else [value])
                    wire[name] = [str(item) for item in items]
                elif isinstance(value, Address):
                    wire[name] = str(value)
                elif name in days:
                    wire[name] = wire_value(local_day(value))
                else:
                    wire[name] = wire_value(value)
            wire["id"] = ident          # RFDS keys a row by "id"
            out.append(wire)
        return out

    def _choices(self, rows: Sequence[Mapping[str, Any]]) -> dict[str, list[dict[str, str]]]:
        cls = type(self)
        found: dict[str, list[dict[str, str]]] = {}
        for name in cls.choice_fields:
            values: set[str] = set()
            for row in rows:
                value = row.get(name)
                for item in (value if isinstance(value, list) else [value]):
                    if item not in (None, ""):
                        values.add(str(item))
            if len(values) > MAX_CHOICES:       # too many to choose from: no dropdown, the rows still show
                if (cls.get_full_name(), name) not in _CROWDED_LOGGED:
                    _CROWDED_LOGGED.add((cls.get_full_name(), name))
                    key = getattr(cls.owner, cls.handler_name).fn.__ui_key__ if cls.owner is not None else cls.__name__
                    _LOG.warning("%s: the column %r has %d different values, more than a filter offers (%d), so "
                                 "the table shows no dropdown for it; search it instead (`search=True`).",
                                 key, name, len(values), MAX_CHOICES)
                continue
            found[name] = [{"value": ALL, "label": self._t("All")},
                           *({"value": v, "label": v} for v in sorted(values, key=str.casefold))]
        return found

    @classmethod
    def _matching(cls, rows: list[dict], *, sort: list, filters: dict, query: str) -> list[dict]:
        own = (*cls.tags_fields, *cls.date_fields)
        plain = {k: v for k, v in (filters or {}).items() if k not in own}
        for name, spec in (filters or {}).items():
            if name in cls.date_fields:
                start, end = (list(spec.get("value") or []) + ["", ""])[:2]
                rows = [r for r in rows if _within(r.get(name), start, end)]
        for name, spec in (filters or {}).items():
            if name in cls.tags_fields:
                wanted = str(spec.get("value", ""))
                rows = [r for r in rows if wanted in (r.get(name) or [])]
        text = "" if cls.takes_search or not cls.searchable else query
        if text and cls.tags_fields:              # a word may also be found among a row's tags
            words = fold(text).split()            # folded as RFDS's own search: case and accents do not count

            def hit(row: dict) -> bool:
                hay = fold(" ".join([*(str(row.get(n) or "") for n in cls.search_fields),
                                     *(tag for n in cls.tags_fields for tag in (row.get(n) or []))]))
                return all(word in hay for word in words)

            rows, text = [r for r in rows if hit(r)], ""
        found, _ = query_rows(rows, sort=sort, filters=plain, query=text, columns=cls.table_columns,
                              search_fields=list(cls.search_fields), offset=0, limit=max(len(rows), 1))
        return found

    def _totals(self, rows: list[dict], *, narrowed: bool = False) -> list[dict]:
        """The totals rows. While a search or filter narrows the rows, the label says what they sum."""
        cls = type(self)
        if not cls.totals_spec:
            return []
        from rfds.data import compute_totals

        word = self._t("Total")
        if narrowed:
            word = self._t("Total of all rows") if cls.totals_of_all else self._t("Total of matching rows")
        if not cls.totals_currency:
            return compute_totals(rows, cls.totals_spec, label=word)
        groups: dict[str, list[dict]] = {}
        for row in rows:
            groups.setdefault(str(row.get(cls.totals_currency, "") or ""), []).append(row)
        out: list[dict] = []
        for code, members in sorted(groups.items()):
            label = word + (f" ({code})" if code and len(groups) > 1 else "")
            for total in compute_totals(members, cls.totals_spec, label=label):
                total = {**total, "id": f"__total__{code}", cls.totals_currency: code}
                out.append(total)
        return out

    def _t(self, sentence: str) -> str:
        try:
            from rfds.i18n import translate

            return translate(self._ui_locale or "en", sentence, sentence)
        except Exception:  # noqa: BLE001 - English when translation is unavailable
            return sentence

    async def _fetch_page(self, *, offset: int, limit: int, sort: list, filters: dict,
                          query: str) -> tuple[list, int]:
        rows = await self._all(query)
        if type(self).choice_fields:
            self.choices = self._choices(rows)
            crowded = [name for name in type(self).choice_fields if name not in self.choices]
            if crowded != list(self.crowded):
                self.crowded = crowded
            if any(name in self.filters or name in self.chosen for name in crowded):
                # A column without its dropdown filters nothing: no row is hidden by a choice the user cannot see.
                self.filters = {k: v for k, v in self.filters.items() if k not in crowded}
                self.chosen = {k: v for k, v in self.chosen.items() if k not in crowded}
            filters = {k: v for k, v in (filters or {}).items() if k not in crowded}
        found = self._matching(rows, sort=sort, filters=filters, query=query)
        cls = type(self)
        if cls.hidden_switch:                   # the empty table's line: what its switch hides (G90)
            hidden = self._kept_hidden(query)
            if hidden != self.view_hidden:
                self.view_hidden = hidden
        searched = bool(query) and cls.searchable
        if cls.remember:
            self._keep_in_browser()
        if cls.select:                          # a tick stays only on a row the table holds and may tick
            await self._take_ticks()            # ticked=: the ticks are the state's field
            tickable = {str(r["id"]) for r in found if self._tickable_row(r)}
            if any(one not in tickable for one in self.selected_ids):
                self.selected_ids = [one for one in self.selected_ids if one in tickable]
            if cls.group_tick:
                self._ticks_of_groups(found)
            await self._keep_ticks()
        if cls.total_handler:                   # the data's own total row, read with the rows
            self.totals_rows = self._kept_total(query)
        elif cls.totals_spec and cls.totals_of_all:
            # Every row the handler gives, whatever the search and filters leave, totalled when the
            # table reads its rows; a search or a filter keeps that total. A handler that searches for
            # itself is asked for every row once then, not on each keystroke.
            if not self._totals_all_read or not (cls.takes_search and searched):
                every = await self._all("") if cls.takes_search and searched else rows
                # As shown with nothing narrowing the rows ("Total"), and with something ("Total of all rows").
                self._totals_all = [self._totals(every), self._totals(every, narrowed=True)]
                self._totals_all_read = True
            self.totals_rows = self._totals_all[1 if searched or filters else 0]
        else:
            self.totals_rows = self._totals(found, narrowed=searched or bool(filters))
        listed = found
        if cls.group_by:                        # group rows, each followed by its open rows
            self.matching_rows = len(found)
            listed = self._grouped(found)
        page = listed[offset:offset + limit]
        if cls.select == "many":                # the header tick's rows: the page's rows that may be ticked
            here = [str(r["id"]) for r in page if not r.get("_row_kind") and self._tickable_row(r)]
            if here != list(self.page_tickable):
                self.page_tickable = here
        if cls.expand_handler:                  # an open row's details: only rows of this page stay open
            ids = {str(r["id"]) for r in page}
            if any(one not in ids for one in self.opened):
                self.opened = [one for one in self.opened if one in ids]
            await self._details_shown()
        rows_read(self)
        if type(self).row_open:
            self._row_to = {str(r["id"]): str(r.get(type(self).row_open, "") or "") for r in page}
        return page, len(listed)

    # -- the rows the table holds now ---------------------------------------------------------------
    async def current(self) -> list[dict]:
        """The rows the table holds now: every row its search and filters leave (not only the page)."""
        rows = await self._all(self.query)
        return self._matching(rows, sort=[], filters=dict(self.filters), query=self.query)

    def _tickable_row(self, row: Mapping[str, Any]) -> bool:
        field = type(self).select_if
        return not field or bool(row.get(field))

    def _new_visit(self) -> None:
        """A new visit, or the table left the screen: nothing is ticked, no row is open, every group open."""
        cls = type(self)
        if cls.select and (self.selected_ids or self.select_all_matching):
            self.selected_ids, self.select_all_matching = [], False
        if cls.group_tick and self.group_ticks:
            self.group_ticks = {}
        if cls.expand_handler and (self.opened or self.details or self.detail_errors):
            self.opened, self.details, self.detail_errors = [], {}, {}
        if cls.group_by and (self._groups_closed or self._groups_all):
            self._groups_closed, self._groups_all = [], []

    def _new_rows(self) -> None:
        """The rows are read anew (``reread``, ``reopen``, a live refresh, a new view): the handler is asked again, and
        so is the details handler for every row that stays open -- details never outlive the rows they were read with."""
        forget_rows(self)
        self._totals_all_read = False
        if type(self).expand_handler and (self.details or self.detail_errors):
            self.details, self.detail_errors = {}, {}

    def _view(self) -> dict[str, Any]:
        """What the person chose to see (``ui.chips``, ``ui.switch_filter``): what the rows handler's ``view`` gets."""
        cls = type(self)
        if not cls.view_spec:
            return {}
        chips, switches = dict(self.view_chips), dict(self.view_switches)
        out: dict[str, Any] = {}
        for name, kind, values in cls.view_spec:
            if kind == "chips":
                got = str(chips.get(name, ""))
                out[name] = got if got in values else values[0]
        for name, kind, _ in cls.view_spec:
            if kind == "switch":     # a switch for one chip's value is off while the chips hold another (G90)
                out[name] = bool(switches.get(name, False)) and self._switch_shown(name, out)
        return {name: out[name] for name, _, _ in cls.view_spec}

    def _switch_shown(self, name: str, view: dict | None = None) -> bool:
        """Whether the switch ``name`` is shown: always, or while its chips hold a value it is for
        (``ui.switch_filter(visible_when=)``, G90). ``view``: the chips as :meth:`_view` reads them."""
        for switch, group, values in type(self).switch_when:
            if switch == name:
                held = (view if view is not None else self._view()).get(group)
                return held in values
        return True

    # -- selection (``select=``) --------------------------------------------------------------------
    async def _tickable(self, ids: Sequence[str]) -> list[str]:
        """Of ``ids`` (from the browser), those the table holds now and may tick, in order."""
        rows = {str(r["id"]): r for r in await self.current()}
        return [one for one in ids if one in rows and self._tickable_row(rows[one])]

    async def chosen_keys(self, *, one: bool) -> Any:
        """The ticked rows' keys for a toolbar action (``needs="many"``: a list; ``"one"``: the key), checked against
        the rows the table holds now. Refused (``ui.Refuse``) when nothing fits."""
        from lex.lex_app.reflex.ui.table_actions import refuse

        chosen = list(self.selected_ids)
        if not chosen:
            raise refuse("choose_first", "Choose a row in the table first.")
        if one and len(chosen) != 1:
            raise refuse("choose_one", "Choose one row.")
        held = await self._tickable(chosen)
        if len(held) != len(chosen):            # a row went, or may no longer be ticked: the person looks again
            self.selected_ids = held
            await self._keep_ticks()            # ticked=: the field drops the gone rows too
            raise refuse("chosen_gone", "A row you chose is no longer in the table. Check the selection and try again.")
        return held[0] if one else held

    async def row_key(self, key: Any) -> str:
        """``key`` (from the browser) when the table holds that row now; refused otherwise."""
        from lex.lex_app.reflex.ui.table_actions import refuse

        key = str(key)
        if key not in {str(r["id"]) for r in await self.current()}:
            raise refuse("row_gone", "This row is no longer in the table.")
        return key

    # -- groups (``group_by=``) ---------------------------------------------------------------------
    def _grouped(self, found: list[dict]) -> list[dict]:
        """The matching rows as the table lists them: a group row per value (in the order the rows come), then, while
        the group is open, its rows -- the first ``more_after`` and a "Show N more" row, until shown in full."""
        cls = type(self)
        groups: dict[str, list[dict]] = {}
        for row in found:
            groups.setdefault(_text(row.get(cls.group_by)), []).append(row)
        closed, every = set(self._groups_closed), set(self._groups_all)
        out: list[dict] = []
        for value, members in groups.items():
            is_open = value not in closed
            head = {"id": f"__group__{_short(value)}", "_row_kind": "group", "_group": value, "_count": len(members),
                    "_open": is_open, "_more": 0}
            if cls.group_cells:                 # the group row's own cells, worked out here from all its rows
                head["_cells"] = self._group_cells(value, members)
            if cls.group_first:                 # its label's second line reads the group's first row
                head["_first"] = {name: members[0].get(name) for name in cls.group_first}
            if cls.group_tick:                  # how many of its rows may be ticked: its tick is off without any
                head["_tickable"] = sum(1 for row in members if self._tickable_row(row))
            out.append(head)
            if not is_open:
                continue
            cut = cls.more_after if cls.more_after and value not in every else 0
            shown = members[:cut] if cut and len(members) > cut else members
            out.extend(shown)
            if len(shown) < len(members):
                out.append({"id": f"__more__{_short(value)}", "_row_kind": "more", "_group": value, "_count": len(members),
                            "_open": True, "_more": len(members) - len(shown)})
        return out

    def _group_cells(self, value: str, members: list[dict]) -> dict:
        """A group row's own cells (``group_cells=``): each column's sum, count, or the function's value, from every row
        of the group as the table holds it; a money sum carries its currency (none when the rows' differ)."""
        from rfds.errors import RFDSUserError

        from lex.lex_app.reflex.data import wire_value

        cls = type(self)
        specs = {str(spec.get("field")): spec for spec in cls.table_columns}
        cells: dict[str, Any] = {}
        for name, how in cls.group_cells:
            spec = specs.get(name, {})
            if how == "count":
                cells[name] = len(members)
            elif how == "sum":
                cells[name] = _sum(members, name)
                ccy = spec.get("ccy_field")
                if ccy:
                    codes = {str(row.get(ccy) or "") for row in members if row.get(name) not in (None, "")}
                    if len(codes) > 1:
                        cells[name] = None      # amounts in several currencies have no one sum
                    cells[ccy] = codes.pop() if len(codes) == 1 else ""
            else:
                try:
                    cells[name] = wire_value(how(self._typed(members)))
                except Exception as exc:  # noqa: BLE001 - the table's error slot, never the exception's text
                    key = getattr(cls.owner, cls.handler_name).fn.__ui_key__
                    raise RFDSUserError(rows_mod.describe(exc, f"{key} group_cells[{name!r}] of {value!r}",
                                                          "")) from None
        return cells

    @classmethod
    def _typed(cls, rows: list[dict]) -> list[dict]:
        """``rows`` with their values as the server holds them, not as the browser gets them: a number, money or
        percent column's exact text as ``Decimal`` (a number stays as given), a date column's ISO text as a ``date``
        and a datetime column's as a ``datetime`` -- what a ``group_cells=`` function is given."""
        kinds = {str(spec.get("field")): spec.get("kind") for spec in cls.table_columns}
        numeric = [name for name, kind in kinds.items() if kind in ("number", "money", "percent")]
        dated = [name for name, kind in kinds.items() if kind in ("date", "instant")]
        out: list[dict] = []
        for row in rows:
            typed = dict(row)
            for name in numeric:
                value = row.get(name)
                if isinstance(value, str) and value:
                    try:
                        typed[name] = decimal.Decimal(value)
                    except decimal.InvalidOperation:
                        pass                    # text that is no number stays text
            for name in dated:
                value = row.get(name)
                if isinstance(value, str) and value:
                    try:
                        typed[name] = (datetime.date.fromisoformat(value) if len(value) == 10
                                       else datetime.datetime.fromisoformat(value))
                    except ValueError:
                        pass                    # text that is no date stays text
            out.append(typed)
        return out

    def _ticks_of_groups(self, rows: list[dict]) -> None:
        """Each group's tick (``select="many"``): "all" when every row of it that may be ticked is, "some" when some
        are; a group without either is left out. Worked out here from the ticks the server holds."""
        cls = type(self)
        ticked = set(self.selected_ids)
        groups: dict[str, list[str]] = {}
        for row in rows:
            if self._tickable_row(row):
                groups.setdefault(_text(row.get(cls.group_by)), []).append(str(row["id"]))
        marks: dict[str, str] = {}
        for value, ids in groups.items():
            hit = sum(1 for one in ids if one in ticked)
            if hit:
                marks[value] = "all" if hit == len(ids) else "some"
        if marks != dict(self.group_ticks):
            self.group_ticks = marks

    async def _ticks_changed(self) -> None:
        """The ticks changed: the group ticks follow (``group_tick=True``), and a ``ticked=`` field takes them."""
        if type(self).group_tick:
            self._ticks_of_groups(await self.current())
        await self._keep_ticks()

    async def _keep_ticks(self) -> None:
        """``ui.table(ticked=State.chosen)``: the ticks, as checked, written to the rows handler's state's field."""
        field = type(self).ticked_field
        if not field:
            return
        owner = await self.get_state(type(self).owner)
        if list(getattr(owner, field) or []) != list(self.selected_ids):
            setattr(owner, field, list(self.selected_ids))

    async def _take_ticks(self) -> None:
        """``ui.table(ticked=State.chosen)``: the ticks are that field's keys (a handler may set it), at most
        ``max_selected``, each once; which of them the table holds and may tick is checked as the rows are read."""
        field = type(self).ticked_field
        if not field:
            return
        given = getattr(await self.get_state(type(self).owner), field) or []
        kept: list[str] = []
        seen: set[str] = set()
        for one in given[: 2 * type(self).max_selected]:
            key = str(one)
            if key not in seen:
                seen.add(key)
                kept.append(key)
        kept = kept[:1] if type(self).select == "one" else kept[:type(self).max_selected]
        if kept != list(self.selected_ids):
            self.selected_ids = kept

    async def group_value(self, value: Any) -> str:
        """``value`` (from the browser) when it is a group of the rows the table holds now; refused otherwise."""
        from lex.lex_app.reflex.ui.table_actions import refuse

        value = str(value)
        if value not in {_text(r.get(type(self).group_by)) for r in await self.current()}:
            raise refuse("group_gone", "This group is no longer in the table.")
        return value

    # -- details (``expand=`` a rows handler) -------------------------------------------------------
    async def _details_shown(self) -> None:
        """Every open row's details, read for those the state does not hold (just opened, or left out when stored)."""
        from lex.lex_app.reflex.data import wire_value

        cls = type(self)
        details, errors = dict(self.details), dict(self.detail_errors)
        missing = [one for one in self.opened if one not in details and one not in errors]
        if not missing and set(details) | set(errors) <= set(self.opened):
            return
        handler = getattr(cls.owner, cls.expand_handler)
        owner = await self.get_state(cls.owner)
        for one in missing:
            try:
                raw = await rows_mod.read(handler, owner, key=one)
            except Exception as exc:  # noqa: BLE001 - shown in the row's detail area, never the exception's text
                errors[one] = rows_mod.describe(exc, handler.fn.__ui_key__, "")
                continue
            details[one] = [{**{name: wire_value(row.get(name)) for name in cls.expand_fields}, "id": str(index)}
                            for index, row in enumerate(raw[:MAX_DETAIL])]
        self.details = {one: details[one] for one in self.opened if one in details}
        self.detail_errors = {one: errors[one] for one in self.opened if one in errors}

    # -- export ------------------------------------------------------------------------------------
    async def _export_column_kinds(self) -> dict[str, str]:
        return dict(type(self).export_kinds)

    async def _export_rows(self, kind: str) -> tuple[list[str], list[dict], dict[str, str]]:
        cls = type(self)
        if not cls.exportable:                    # no export menu: no export
            from rfds.errors import RFDSUserError

            raise RFDSUserError("This table cannot be exported.")
        rows = await self._all(self.query)
        found = self._matching(rows, sort=list(self.sort), filters=dict(self.filters), query=self.query)
        labels = [label for _, label in cls.export_columns]
        out = []
        for row in found:
            line = {}
            for name, label in cls.export_columns:
                value = row.get(name)
                line[label] = "; ".join(value) if isinstance(value, list) else value
            out.append(line)
        about = {"Search": self.query} if self.query else {}
        if self.filters:
            about["Filters"] = "; ".join(f"{name} = {dict(spec).get('value', '')}"
                                         for name, spec in sorted(dict(self.filters).items()))
        return labels, out, about


#: A picture's address a card may show: a path of the app (never ``//host``) or an ``https://`` address, without
#: whitespace, quotes, a backslash or angle brackets, at most 2,000 characters. Other control or invisible characters
#: may remain: harmless, since the browser percent-encodes them and the address stays the app's own or https.
_PICTURE = re.compile(r"(?:/(?!/)|https://)[^\s\"'<>\\]{0,1990}")


def picture_address(value: Any) -> str:
    """``value`` when it is an address a card's picture may load (:data:`_PICTURE`); ``""`` otherwise."""
    return value if isinstance(value, str) and _PICTURE.fullmatch(value) else ""


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _short(value: str) -> str:
    """A group's mark in its row's id: a digest of its value, so the id stays short (RFDS keeps an id to 128
    characters) however long the group's name is. The value itself travels in the row's ``_group``."""
    return hashlib.sha1(value.encode("utf-8", "surrogatepass")).hexdigest()[:16]


#: The most characters of row ids one event may name, all ids together (an id of any length is ticked as the data has
#: it; together they are bounded, as is the work of looking at them).
IDS_TEXT_MOST = 1_000_000


def _ids(ids: Any, *, limit: int) -> list[str]:
    """Row ids from the browser: a list of text (numbers become text), each once, at most ``limit``. No length cap
    per id: every id is then checked against the rows the table holds, so a key of any length is ticked as the data
    has it. The work is bounded by the list: a list longer than twice ``limit`` is refused before any id is looked
    at, the ids are told apart with a set (time in the list's length, never its square), and the count and the
    characters (:data:`IDS_TEXT_MOST`) are checked as each id is taken.

    Raises:
        ValueError: not a list, an id that is not text or a number, more than ``limit`` ids, or more than
        :data:`IDS_TEXT_MOST` characters of ids.
    """
    if isinstance(ids, str) or not isinstance(ids, Sequence):
        raise ValueError("ids must be a list")
    if len(ids) > 2 * limit:                        # a browser names each id once: no list is this long
        raise ValueError(f"at most {limit} ids")
    out: list[str] = []
    seen: set[str] = set()
    text = 0
    for raw in ids:
        if isinstance(raw, bool) or not isinstance(raw, (str, int)):
            raise ValueError(f"invalid row id {raw!r}")
        rid = str(raw)
        text += len(rid)
        if text > IDS_TEXT_MOST:
            raise ValueError(f"at most {IDS_TEXT_MOST} characters of ids")
        if rid and rid not in seen:
            seen.add(rid)
            out.append(rid)
            if len(out) > limit:
                raise ValueError(f"at most {limit} ids")
    return out


def _sum(rows: list[dict], name: str) -> Any:
    """The sum of ``name`` over ``rows`` in wire form: exact decimal text when any value is text (a Decimal's wire
    form), else a number; ``None`` when no row has a value."""
    import decimal

    values = [row.get(name) for row in rows if row.get(name) not in (None, "") and not isinstance(row.get(name), bool)]
    if not values:
        return None
    if any(isinstance(one, str) for one in values):
        try:
            return format(sum((decimal.Decimal(str(one)) for one in values), decimal.Decimal(0)), "f")
        except decimal.InvalidOperation:
            return None
    return sum(values)


class SelectRows(SelectionMixin, mixin=True):
    """RFDS's selection, every tick checked on the server: only rows the table holds now and may tick (``select_if``),
    one at most for ``select="one"``. The ticks are keys, kept with the state; they belong to the visit. A key of any
    length is ticked: the ids from the browser are checked against the table's rows, not cut or refused by length."""

    #: The page's rows that may be ticked (``select="many"``): what the header tick ticks and counts -- never a group
    #: row, a "Show more" row or a row ``select_if=`` greys. Not stored: read with the page.
    page_tickable: list[str] = []

    @rx.event
    async def toggle_row(self, row_id: str):
        try:
            (rid,) = _ids([row_id], limit=1)
        except ValueError:
            return
        if rid in self.selected_ids:
            self.selected_ids = [one for one in self.selected_ids if one != rid]
            await self._ticks_changed()
            return
        if not await self._tickable([rid]):
            return
        if type(self).select == "one":
            self.selected_ids = [rid]
        elif len(self.selected_ids) < type(self).max_selected:
            self.selected_ids = [*self.selected_ids, rid]
        await self._ticks_changed()

    @rx.event
    async def set_selection(self, ids: list[str]):
        try:
            wanted = _ids(ids, limit=type(self).max_selected)
        except ValueError:
            return
        held = await self._tickable(wanted)
        self.selected_ids = held[:1] if type(self).select == "one" else held
        self.select_all_matching = False
        await self._ticks_changed()

    @rx.event
    async def select_page(self, ids: list[str]):
        if type(self).select != "many":
            return
        try:
            # Ids that are no row the table may tick (a group row, a "Show more" row) are dropped, not fatal.
            page = await self._tickable(_ids(ids, limit=type(self).max_selected))
        except ValueError:
            return
        if page and all(one in self.selected_ids for one in page):
            self.selected_ids = [one for one in self.selected_ids if one not in page]
            await self._ticks_changed()
            return
        merged = [*self.selected_ids, *[one for one in page if one not in self.selected_ids]]
        self.selected_ids = merged[:type(self).max_selected]
        await self._ticks_changed()

    @rx.event
    def set_select_all_matching(self, value: bool):
        """Not offered: a table's action gets the rows ticked, never "every matching row"."""
        self.select_all_matching = False

    @rx.event
    async def clear_selection(self):
        """Nothing ticked; no group either."""
        self.selected_ids, self.select_all_matching = [], False
        if type(self).group_tick and self.group_ticks:
            self.group_ticks = {}
        await self._keep_ticks()


class TickGroups(rx.State, mixin=True):
    """A tick on each group row (``group_tick=True``, with ``group_by=`` and ``select="many"``): it ticks every row of
    the group the table holds and may tick, or unticks them all -- the browser names only the group's value, the rows
    are the server's."""

    #: Group value -> "all" or "some" of its tickable rows ticked (none: left out); what each group's tick shows.
    group_ticks: dict[str, str] = {}

    @rx.event
    async def tick_group(self, value: str):
        value = _text(value)                    # checked against the rows: a group's name of any length
        rows = await self.current()
        members = [str(r["id"]) for r in rows if _text(r.get(type(self).group_by)) == value and self._tickable_row(r)]
        if not members:
            return                              # no such group now, or none of its rows may be ticked
        if all(one in self.selected_ids for one in members):
            self.selected_ids = [one for one in self.selected_ids if one not in members]
        else:
            merged = [*self.selected_ids, *[one for one in members if one not in self.selected_ids]]
            self.selected_ids = merged[:type(self).max_selected]
        self.select_all_matching = False
        self._ticks_of_groups(rows)
        await self._keep_ticks()


class GroupRows(rx.State, mixin=True):
    """Groups shown closed or in full (``group_by=``, ``more_after=``): per visit, the browser names only a value."""

    matching_rows: int = 0
    _groups_closed: list[str] = []
    _groups_all: list[str] = []

    @rx.event
    async def toggle_group(self, value: str):
        value = _text(value)
        closed = list(self._groups_closed)
        if value in closed:
            self._groups_closed = [one for one in closed if one != value]
        elif await self._is_group(value):       # a group the table holds, its name of any length
            self._groups_closed = [*closed, value][-MAX_GROUPS:]
        else:
            return
        async for _ in self.load():
            yield

    @rx.event
    async def show_all(self, value: str):
        value = _text(value)
        if value in self._groups_all or not await self._is_group(value):
            return
        self._groups_all = [*self._groups_all, value][-MAX_GROUPS:]
        async for _ in self.load():
            yield

    async def _is_group(self, value: str) -> bool:
        """Whether ``value`` (from the browser) names a group of the rows the table holds now."""
        try:
            rows = await self.current()
        except Exception:  # noqa: BLE001 - rows that cannot be read hold no group; the table says why when it reads
            return False
        return any(_text(row.get(type(self).group_by)) == value for row in rows)


class OpenRows(rx.State, mixin=True):
    """Rows opened with their details from a rows handler (``expand=State.detail``): the keys kept, the details not."""

    opened: list[str] = []
    details: dict[str, list[dict[str, Any]]] = {}
    detail_errors: dict[str, str] = {}

    @rx.event
    async def toggle_detail(self, key: str):
        key = _text(key)
        if key in self.opened:
            self.opened = [one for one in self.opened if one != key]
        else:
            if key not in {str(r["id"]) for r in await self.current()}:
                return                          # a row the table does not hold: nothing opens
            self.opened = [*self.opened, key][-MAX_OPEN:]
        await self._details_shown()


class ViewRows(rx.State, mixin=True):
    """What the person chose to see with chips and switches (``ui.chips``, ``ui.switch_filter``)."""

    view_chips: dict[str, str] = {}
    view_switches: dict[str, bool] = {}
    #: How many rows the switch with ``hidden=`` hides while the handler gives none: the server's count (G90).
    view_hidden: int = 0

    @rx.event
    async def set_chip(self, name: str, value: str):
        spec = next((one for one in type(self).view_spec if one[0] == name and one[1] == "chips"), None)
        if spec is None or str(value) not in spec[2]:
            return
        self.view_chips = {**self.view_chips, name: str(value)}
        await self._view_changed()

    @rx.event
    async def set_switch(self, name: str, on: bool):
        if not any(one[0] == name and one[1] == "switch" for one in type(self).view_spec):
            return
        if not self._switch_shown(name):
            return                              # not shown for the chips' value now: nothing to switch (G90)
        self.view_switches = {**self.view_switches, name: bool(on)}
        await self._view_changed()

    async def _view_changed(self) -> None:
        self._new_rows()                        # the handler is asked for what the person now chose
        self.page = 0
        if "select_all_matching" in type(self).base_vars:
            self.select_all_matching = False
        async for _ in self.load():
            pass


class LiveRows(rx.State, mixin=True):
    """``ui.table(live=)``: the rows read again while the table is watched, a failure said beside rows that stay.

    ``live_refresh`` is sent by the table's ticker (``pages/live.py``); it reads as ``reread`` does but without the
    loading state, and a failed read keeps the page of rows shown, saying what failed in ``live_error`` (the table's
    own ``error`` would replace the rows). ``live_paused``: "Pause updates", until the table is opened again.
    """

    live_error: str = ""
    live_paused: bool = False

    @rx.event
    async def live_refresh(self, asked: bool = False):
        """Read the rows again (``asked``: Try again, also while paused); skipped while a read goes."""
        from rfds.errors import RFDSUserError
        from rfds.state.loading import now_iso

        if not self.shown or self.loading or (self.live_paused and not asked):
            return
        self._new_rows()                        # the rows and the open rows' details, read anew
        try:
            await self._load()
        except RFDSUserError as exc:
            self.live_error = str(exc)
        except Exception as exc:  # noqa: BLE001 - logged with a reference the person sees, never the exception's text
            key = getattr(type(self).owner, type(self).handler_name).fn.__ui_key__
            self.live_error = rows_mod.describe(exc, key, "")
        else:
            self.live_error, self.error, self.loaded_at = "", "", now_iso()

    @rx.event
    def set_live_paused(self, value: bool):
        """"Pause updates"."""
        self.live_paused = bool(value)


class RememberRows(rx.State, mixin=True):
    """``remember="browser"``: the table's dropdowns, ranges, chips and switches kept in the browser (its local
    storage, one entry per table), and checked like any value from the browser when the table opens again."""

    def _keep_in_browser(self) -> None:
        kept: dict[str, Any] = {"chosen": dict(self.chosen), "dates": dict(self.dates), "who": self._who()}
        if type(self).view_spec:
            kept.update(chips=dict(self.view_chips), switches=dict(self.view_switches))
        text = json.dumps(kept, sort_keys=True)
        if self.remembered != text:
            self.remembered = text

    def _who(self) -> str:
        """A short keyed digest of the signed-in person: kept filters apply only to whom they were kept for.

        Django's ``salted_hmac("lex.ui.remember", user id)``, keyed with the server's secret (:func:`_secret`), so only
        the server can make it; entries kept under the earlier bare SHA-256 digest no longer match and stop applying.
        """
        from django.utils.crypto import salted_hmac

        from lex.lex_app.reflex.ui import context

        return salted_hmac("lex.ui.remember", str(context.user_id_of(self)), secret=_secret(),
                           algorithm="sha256").hexdigest()[:12]

    def _recall(self) -> None:
        cls = type(self)
        text = str(self.remembered or "")
        if len(text) > REMEMBERED_MOST:             # the browser's storage, anyone's to write: far more than kept
            return
        try:
            kept = json.loads(text or "{}")
        except (ValueError, RecursionError, TypeError):  # not what was kept (nested past Python's depth, too)
            return
        if not isinstance(kept, dict) or not kept or kept.get("who") != self._who():
            return                              # nothing kept, or kept for another person: it does not apply


        def part(name: str) -> dict:
            got = kept.get(name)
            return got if isinstance(got, dict) else {}

        filters: dict[str, Any] = {}
        chosen: dict[str, str] = {}
        dates: dict[str, dict[str, str]] = {}
        for name, value in part("chosen").items():
            # Any length (a long folder path is a value too): the whole entry is bounded by REMEMBERED_MOST, and a
            # value the column does not hold matches no row.
            if name in cls.choice_fields and isinstance(value, str) and value and value != ALL:
                filters[name], chosen[name] = {"op": "eq", "value": value}, value
        for name, value in part("dates").items():
            if name in cls.date_fields and isinstance(value, dict):
                start, end = _day(value.get("start")), _day(value.get("end"))
                if start or end:
                    filters[name], dates[name] = {"op": "between", "value": [start, end]}, {"start": start, "end": end}
        self.filters, self.chosen, self.dates = filters, chosen, dates
        if cls.view_spec:
            given = part("chips")
            self.view_chips = {name: str(given[name]) for name, kind, values in cls.view_spec
                               if kind == "chips" and str(given.get(name, "")) in values}
            given = part("switches")
            self.view_switches = {name: given[name] for name, kind, _ in cls.view_spec
                                  if kind == "switch" and isinstance(given.get(name), bool)}


#: The longest kept filters a table reads back from the browser (``remember="browser"``), in characters: what it
#: keeps -- its choices (each a value its column holds), dates, chips -- is far shorter; anything longer is ignored.
REMEMBERED_MOST = 64_000

#: The key when the server has no secret of its own: random per process, so kept filters then last for the process.
_PROCESS_SECRET = __import__("secrets").token_bytes(32)


def _secret() -> bytes:
    """The server's secret: Django's ``SECRET_KEY`` (lex-app's), else a random key of this process."""
    try:
        from django.conf import settings

        key = str(getattr(settings, "SECRET_KEY", "") or "")
    except Exception:  # noqa: BLE001 - Django not configured: this process's own key
        key = ""
    return key.encode() if key else _PROCESS_SECRET


#: ``value`` as an ISO day (``YYYY-MM-DD``, ASCII digits), or ``""``: one rule with a model table's date filter.
_day = _iso_day


def _within(value: Any, start: str, end: str) -> bool:
    """Whether a row's date (a date, a datetime, or their ISO text) falls on a day from ``start`` to ``end``."""
    if hasattr(value, "isoformat"):
        value = value.isoformat()
    day = _day(value)
    if not day:
        return False
    return (not start or day >= start) and (not end or day <= end)


async def choose(state: Any, field: str, value: str):
    """Set or remove one filter (``""`` or "All" removes it), then read the first page again."""
    filters, chosen = dict(state.filters), dict(state.chosen)
    if value and value != ALL:
        filters[field], chosen[field] = {"op": "eq", "value": str(value)}, str(value)
    else:
        filters.pop(field, None)
        chosen.pop(field, None)
    state.filters, state.chosen, state.page = filters, chosen, 0
    async for _ in state.load():
        yield


def state_for(handler: Any, *, columns: Sequence[Mapping[str, Any]], row_fields: Sequence[str], **config: Any) -> type:
    """One table state class per distinct table: the same rows handler and the same configuration."""
    from lex.lex_app.reflex.data import stable

    key = (handler_key(handler), stable(config), stable(tuple(columns)), tuple(row_fields))
    cls = _CACHE.get(key)
    if cls is not None:
        return cls
    owner = handler.state
    name = _class_name(owner, handler, key)
    page_size = int(config.pop("page_size", 25))
    classvars = {"owner": owner, "handler_name": handler.fn.__name__, "table_columns": tuple(columns),
                 "page_size_options": tuple(sorted({25, 50, 100, 200, page_size})),
                 "row_fields": tuple(row_fields), "takes_search": rows_mod.takes_search(handler),
                 "export_entity": str(config.pop("entity", handler.fn.__name__)), **config}
    mixins: list[type] = []
    stored_not: dict[str, Any] = {}
    if classvars.get("select"):
        mixins.append(SelectRows)
        stored_not.update(page_tickable=list)               # read with the page, as the page's rows are
    if classvars.get("group_by"):
        mixins.append(GroupRows)
        if classvars.get("group_tick"):
            mixins.append(TickGroups)
    if classvars.get("expand_handler"):
        mixins.append(OpenRows)
        stored_not.update(details=dict, detail_errors=dict)      # the details are data: never stored
    if classvars.get("view_spec"):
        mixins.append(ViewRows)
    fields: dict[str, Any] = {}
    if classvars.get("live_seconds"):
        mixins.append(LiveRows)
    if classvars.get("remember"):
        mixins.append(RememberRows)
        fields["remembered"] = rx.LocalStorage("", name=remembered_name(handler, columns, classvars), sync=False)
    if stored_not:
        classvars["_NOT_STORED"] = {**RowsNotStored._NOT_STORED, **stored_not}
    annotations = {k: ClassVar[Any] for k in classvars}
    annotations["page_size"] = int
    if fields:
        annotations["remembered"] = str
    cls = type(name, (LexRowsTableState, *mixins, rx.State), {"__module__": __name__, "__annotations__": annotations,
                                                                "page_size": page_size, **classvars, **fields})
    globals()[name] = cls          # reachable by name, for Reflex's state managers (see data._state_for)
    _CACHE[key] = cls
    _BY_HANDLER.setdefault(handler_key(handler), []).append(cls)
    _BY_OWNER.setdefault(owner.get_full_name(), []).append(cls)
    return cls


def _class_name(owner: type, handler: Any, key: tuple) -> str:
    """A table state's class name: the rows handler and a digest of the table as declared -- the same in every
    process, whatever order its pages are built in (Reflex finds a state by its name; the browser names it)."""
    from lex.lex_app.reflex.ui.pages.parts import digest

    base = f"RowsTable_{owner.__name__}_{handler.fn.__name__}_{digest(*key)}"
    name, count = base, 1
    while name in _NAMES and _NAMES[name] != key:      # two tables with one digest: told apart in build order
        count += 1
        name = f"{base}_{count}"
    _NAMES[name] = key
    return name


def remembered_name(handler: Any, columns: Sequence[Mapping[str, Any]], config: Mapping[str, Any]) -> str:
    """The browser's name for a table's kept filters: the rows handler and a digest of what the table declares --
    its columns' fields and kinds, its filters, its chips and switches -- never code objects or paths, so the same
    table has the same name in every process and start."""
    import hashlib

    declared = (tuple((str(c.get("field")), str(c.get("kind"))) for c in columns),
                tuple(config.get("choice_fields", ())), tuple(config.get("date_fields", ())),
                tuple(config.get("view_spec", ())))
    digest = hashlib.sha1(repr(declared).encode()).hexdigest()[:10]
    return f"lex.ui.table.{handler_key(handler)}.{digest}"


def on_route(route: str, cls: type) -> None:
    """``cls`` is a table on the page at ``route``: the page's opener tells it to read again."""
    if route:
        listed = _BY_ROUTE.setdefault(route, [])
        if cls not in listed:
            listed.append(cls)


def reopen_events(route: str) -> list:
    return [cls.reopen for cls in _BY_ROUTE.get(route, ())]


def shown_on(route: str, cls: type) -> None:
    """``cls`` is a table on the page at ``route`` whose rows are not stored: the opener tells it to ``restore``."""
    if route:
        listed = _SHOWN_ON.setdefault(route, [])
        if cls not in listed:
            listed.append(cls)


def restore_events(route: str) -> list:
    """The tables of ``route`` that read their rows again when the stored state left them out."""
    return [cls.restore for cls in _SHOWN_ON.get(route, ())]


def reread_events(*, handlers: Sequence[Any] = (), owner: Any = None) -> list:
    """The events that make the tables reading ``handlers`` (or any rows handler of ``owner``) read again."""
    classes: list[type] = []
    for handler in handlers:
        classes.extend(_BY_HANDLER.get(handler_key(handler), ()))
    if owner is not None:
        classes.extend(_BY_OWNER.get(owner.get_full_name(), ()))
    return [cls.reread for cls in dict.fromkeys(classes)]
