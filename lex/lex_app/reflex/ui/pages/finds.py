"""``ui.find``: one search box that searches several tables of a page as the person types, each on the server."""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import reflex as rx

from lex.lex_app.reflex.ui.pages.parts import Build, Part, called, digest, say

#: A feed (a digest of the page and the box's words) -> the full names of the table states it searches, as the
#: page's build registered them: ``State.ui_find`` searches these and nothing a browser names.
_FEEDS: dict[str, list[str]] = {}
#: The longest search text taken, as a table's own box takes it.
MOST = 200
#: A page's route -> {feed: the address parameter its box starts from} (``ui.find(query=)``), as its build registered
#: them; and a feed -> its parameter, for writing the text back to the address.
_QUERIES: dict[str, dict[str, str]] = {}
_PARAM: dict[str, str] = {}
#: Keys of a page build's ``asked``: the boxes the page shows (feed -> words), the boxes its parts follow (feed ->
#: words), and per feed the table states its box searches in this build.
SHOWN, FOLLOWED = ("finds shown",), ("finds followed",)


def _searched_here(ctx: Build, feed: str) -> list:
    return ctx.asked.setdefault(("find tables", feed), [])


#: Key of a page build's ``asked``: a searched grid's state's full name -> the slot holding its own "nothing matches"
#: line (:func:`grid_says_nothing_found`), emptied when a part's ``found_in(otherwise=)`` says it for that grid.
GRID_LINES = ("grid lines",)


def grid_says_nothing_found(ctx: Build, state: Any) -> rx.Component:
    """What a searched ``ui.cards`` grid shows when its search found nothing: one quiet line, "Nothing matches
    “zz”.", in place of the grid -- never the empty grid's "Nothing here yet", which says the list itself is empty.

    When a part of the page follows the grid's rows with ``found_in(otherwise=)`` (built after the grid), that
    part's own sentence is the one line shown and the grid's is left out (:meth:`Following.nothing_found`)."""
    line = rx.el.p(say("Nothing matches “{text}”.", text=state.query.to(str)), class_name="rfds-field-hint",
                   custom_attrs={"data-lex-nothing-found": "cards"})
    slot = rx.fragment(line)
    ctx.asked.setdefault(GRID_LINES, {}).setdefault(state.get_full_name(), []).append(slot)
    return slot


@dataclasses.dataclass(eq=False)
class Find(Part):
    label: str
    visible: Any = None
    query: str = ""

    def feed(self, ctx: Build) -> str:
        """The box's id on the page being built: the same in every process (the page and the words)."""
        return "find-" + digest(ctx.route or ctx.page, self.label)

    def searches(self, ctx: Build, table_state: type) -> None:
        """A table of this page is searched by the box (a build, as the app starts, in every process)."""
        feed = self.feed(ctx)
        names = _FEEDS.setdefault(feed, [])
        if table_state.get_full_name() not in names:
            names.append(table_state.get_full_name())
        held = _searched_here(ctx, feed)
        if table_state not in held:
            held.append(table_state)

    @property
    def searching(self) -> "Following":
        """``visible=FIND.searching``: shown while the box holds text."""
        return Following(self)

    def found_in(self, rows: Any, *, otherwise: str | None = None) -> "Following":
        """``visible=FIND.found_in(State.rows)``: shown once the table over that ``@ui.rows`` handler, searched by this
        box on the page, has a match for its text. ``otherwise="No one matches “{text}”."``: while the box holds text
        and the table has read it and found nothing, that quiet line stands in the part's place (``{text}`` the box's
        text; any other brace, ``{0}`` or ``{ text }``, is shown as written)."""
        import re

        if getattr(getattr(rows, "fn", None), "__ui_kind__", "") != "rows":
            raise TypeError(f"FIND.found_in() takes the @ui.rows handler of a table the box searches: "
                            f"`visible=FIND.found_in(Directory.people)`; got {called(rows)}")
        if otherwise is not None:
            if not isinstance(otherwise, str) or not otherwise.strip():
                raise TypeError(f"FIND.found_in(otherwise=) is the sentence shown when nothing was found, such as "
                                f"otherwise=\"No one matches “{{text}}”.\"; got {otherwise!r}")
            # Only ``{text}`` is filled; every other brace (and an apostrophe, the quoting mark) is shown as written.
            pieces = otherwise.strip().split("{text}")
            otherwise = "{text}".join(re.sub(r"([{}])", r"'\1'", piece.replace("'", "''")) for piece in pieces)
        return Following(self, rows, otherwise)

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        from lex.lex_app.reflex.ui.state import State

        feed = self.feed(ctx)
        _FEEDS.setdefault(feed, [])
        ctx.asked.setdefault(SHOWN, {})[feed] = self.label
        route = ctx.route or ctx.address
        if self.query and route:            # the page's opening starts the box from the address
            _QUERIES.setdefault(str(route), {})[feed] = self.query
            _PARAM[feed] = self.query
        from lex.lex_app.reflex.ui.pages import tree

        return rx.box(tree.search_box(State.ui_found.get(feed, "").to(str),
                                        on_change=lambda text: State.ui_find(feed, text), label=say(self.label),
                                        placeholder=say(self.label)),
                      custom_attrs={"data-lex-find": feed}, width="100%")


@dataclasses.dataclass(frozen=True, eq=False)
class Following:
    """What ``visible=`` takes to follow a ``ui.find`` box: while it holds text, or once a table it searches has a
    match. Resolved where the part is built: the box's text is the tab's (``State.ui_found``) on that page."""

    find: Find
    rows: Any = None
    otherwise: str | None = None

    def condition(self, ctx: Build) -> tuple[rx.Var, rx.Var | None]:
        """(mounted: the box holds text; shown: the table has a match, ``None`` without ``found_in``), refusing a
        table the box does not search on this page, or one built after the part."""
        from lex.lex_app.reflex.ui.state import State

        feed = self.find.feed(ctx)
        ctx.asked.setdefault(FOLLOWED, {})[feed] = self.find.label
        searching = State.ui_found.get(feed, "").to(str) != ""
        if self.rows is None:
            return searching, None
        held = self._held(ctx, feed)
        counted = [(one.matching_rows if getattr(one, "group_by", "") else one.total_rows) > 0 for one in held]
        shown = counted[0]
        for one in counted[1:]:
            shown = shown | one
        return searching, shown

    def placed(self, ctx: Build) -> tuple:
        """(mounted, shown, the "nothing found" line or ``None``): how a record page's section follows the box."""
        mounted, shown = self.condition(ctx)
        return mounted, shown, self.nothing_found(ctx)

    def nothing_found(self, ctx: Build) -> rx.Component | None:
        """``otherwise=``'s quiet line, drawn while every table followed has read the box's text and holds no row
        (read, not reading, without an error); ``None`` without ``otherwise=``."""
        from lex.lex_app.reflex.ui.state import State

        if self.otherwise is None:
            return None
        feed = self.find.feed(ctx)
        found: list = []
        for one in self._held(ctx, feed):
            for slot in ctx.asked.get(GRID_LINES, {}).get(one.get_full_name(), ()):
                slot.children = []          # the part's sentence is the one line: the grid says nothing of its own
            count = one.matching_rows if getattr(one, "group_by", "") else one.total_rows
            parts = (one.loading, one.error, one.loaded_at, one.query, count)
            found.append(rx.Var(
                _js_expr=f"(!({one.loading}) && (({one.error}) ?? '') === '' && (({one.loaded_at}) ?? '') !== '' "
                         f"&& (({one.query}) ?? '') !== '' && Number({count}) === 0)",
                _var_type=bool, _var_data=rx.vars.VarData.merge(*[part._get_all_var_data() for part in parts])))
        nothing = found[0]
        for one in found[1:]:
            nothing = nothing & one
        text = State.ui_found.get(feed, "").to(str)
        return rx.cond(nothing, rx.el.p(say(self.otherwise, text=text), class_name="rfds-field-hint",
                                        custom_attrs={"data-lex-nothing-found": self.find.label}))

    def _held(self, ctx: Build, feed: str) -> list:
        name = self.rows.fn.__name__
        held = [one for one in _searched_here(ctx, feed)
                if getattr(one, "owner", None) is self.rows.state and getattr(one, "handler_name", "") == name]
        if not held:
            raise ctx.fail(f"`visible=` follows `{self.rows.state.__name__}.{name}` found by the box "
                           f"`{self.find.label}`, and no table over it that the box searches is built before this "
                           "part.",
                           "Give the table `search=` that box and put it before the part, or inside it: "
                           f"`ui.section(\"Results\", ui.table({self.rows.state.__name__}.{name}, ..., search=FIND), "
                           f"visible=FIND.found_in({self.rows.state.__name__}.{name}))`.")
        return held

    def __lex_visible__(self, ctx: Build, component: rx.Component) -> rx.Component:
        """``component`` while the box holds text; with ``found_in``, mounted then (its table searches) and drawn
        once the table counts rows; with ``otherwise=``, its line in the part's place once nothing was found."""
        mounted, shown = self.condition(ctx)
        if shown is None:
            return rx.cond(mounted, component)
        drawn = rx.el.div(component, style={"display": rx.cond(shown, "contents", "none")},
                          custom_attrs={"data-lex-found": self.find.label})
        line = self.nothing_found(ctx)
        return rx.cond(mounted, drawn if line is None else rx.fragment(drawn, line))


def check_followed(ctx: Build) -> None:
    """Refuse, once the page is built, a part that follows a ``ui.find`` box the page does not show: it would never
    be shown."""
    shown, followed = ctx.asked.get(SHOWN, {}), ctx.asked.get(FOLLOWED, {})
    for feed, label in followed.items():
        if feed not in shown:
            raise ctx.fail(f"a part's `visible=` follows the search box `{label}`, which this page does not show.",
                           f"Put the box on the page (`ui.section(\"Search\", FIND)`), or leave `visible=` out.")


def find(label: str, *, visible: Any = None, query: str | None = None) -> Find:
    """One search box for several tables of a page: each is searched on the server as the person types.

    For a page that finds one thing across several lists -- people, orders and documents under one box::

        FIND = ui.find("Search people and orders")

        ui.list(title="Directory", table=...)      # or a record, a dashboard
        ui.section("Search", FIND)
        ui.section("People", ui.table(Directory.people, columns=["name"], search=FIND))
        ui.section("Orders", ui.table(Directory.orders, columns=["number"], search=FIND))

    Each table given ``search=FIND`` (``ui.table`` and ``ui.cards`` over a ``@ui.rows`` handler) draws no box of its
    own: the box's text reaches it as its own search would -- a handler taking ``search`` is asked for that text, any
    other table matches its text columns -- with its own loading state, error and "No rows match". The box sends its
    text to the server once the person pauses (250 ms); the server searches exactly the tables this page's build gave
    the box, never one the browser names, and keeps the text for the tab, so a table shown later starts with it.
    For one table, give it its own ``search=True``.

    ``query="q"`` starts the box from the page's address: opened at ``/directory?q=Ada`` (a link from another page,
    ``ui.link(..., to=directory, q=...)`` on a page declared ``params=["q"]``), the box holds "Ada" and its tables
    search with it; typing writes the text back to the address, so a reload or a copied link keeps it.

    A part follows the box with ``visible=FIND.searching`` (shown while the box holds text) or
    ``visible=FIND.found_in(Directory.people)`` (shown once that table, searched by the box and built before the
    part or inside it, has a match): a page that is the box alone until something is typed.
    ``FIND.found_in(Directory.people, otherwise="No one matches “{text}”.")`` puts a quiet line in the part's place
    while the box holds text and the table has read it and found nothing (``{text}`` is the box's text). They decide
    what is shown, never what is allowed. A part following a box the page does not show is refused when it is built.

    The way out: an ``rfds.search_input`` in a ``ui.custom_block`` whose handler returns ``ui.refresh(...)`` of tables
    that read a state field.
    """
    if not isinstance(label, str) or not label.strip():
        raise TypeError(f"ui.find() takes the box's words first (ui.find(\"Search people and orders\")); got {label!r}")
    if query is not None and (not isinstance(query, str) or not query.isidentifier()):
        raise TypeError(f"ui.find(query=) is the address's parameter the box starts from, such as \"q\"; got {query!r}")
    return Find(label.strip(), visible, query or "")


def tables_of(feed: str) -> list[type]:
    """The table states a feed searches (``State.ui_find``): none for a feed no build registered."""
    found = []
    for name in _FEEDS.get(str(feed), ()):
        try:
            found.append(rx.State.get_class_substate(name))
        except Exception:  # noqa: BLE001 - a state not in this app's tree: searched nowhere
            continue
    return found


def opening(state: Any, page: str, location: str) -> list:
    """A new visit of ``page`` opened at ``location``: each box of the page declared ``query=`` starts from that
    parameter of the address (cut as the box cuts it), kept for the tab, and its tables search with it. Returns their
    events. Call holding the tab's lock."""
    asked = _QUERIES.get(str(page or ""))
    if not asked:
        return []
    params = dict(parse_qsl(urlsplit(str(location or "")).query))
    found = dict(state.ui_found)
    events: list = []
    for feed, name in asked.items():
        text = " ".join(str(params.get(name) or "").split())[:MOST]
        if not text:
            continue
        found[feed] = text
        events.extend(one.set_query(text) for one in tables_of(feed))
    if found != dict(state.ui_found):
        state.ui_found = found
    return events


def forget(route: str) -> None:
    """The page at ``route`` is about to be built (again): the ``query=`` boxes its last build registered go, so a box
    built without ``query=`` neither starts from the address nor writes to it."""
    for feed in _QUERIES.pop(str(route or ""), {}):
        _PARAM.pop(feed, None)


def written_back(feed: str, text: str) -> list:
    """The script that writes a ``query=`` box's text back to the tab's address (none for another box). The visit's
    address on the server never follows it: a step move and a reconnect set such a parameter aside
    (``steps.only_moved``, ``steps.same_address``)."""
    name = _PARAM.get(str(feed))
    if not name:
        return []
    return [rx.call_script(
        "(() => { const u = new URL(window.location.href); const v = " + json.dumps(text) + "; "
        f"if (v) {{ u.searchParams.set({json.dumps(name)}, v); }} "
        f"else {{ u.searchParams.delete({json.dumps(name)}); }} "
        "window.history.replaceState(window.history.state, '', u); })()")]



def params_of(route: str) -> tuple:
    """The address parameters the ``query=`` boxes of the page at ``route`` start from and write back, as its build
    registered them."""
    return tuple(sorted(set(_QUERIES.get(str(route or ""), {}).values())))


def with_texts(state: Any, route: str, location: str) -> str:
    """``location`` with the ``query=`` parameters of the page at ``route`` set to the boxes' text the server holds
    (``State.ui_found``; in its place, once, added last when absent; gone when the box is empty), whatever the
    browser's address held: a step move carries the search as it stands, never one the box's script has not written
    yet."""
    from urllib.parse import urlencode

    asked = _QUERIES.get(str(route or ""))
    if not asked:
        return location
    found = dict(state.ui_found)
    texts = {name: str(found.get(feed) or "") for feed, name in asked.items()}
    parts = urlsplit(str(location or ""))
    kept: list = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        if key not in texts:
            kept.append((key, value))
        elif texts[key] and all(one != key for one, _ in kept):
            kept.append((key, texts[key]))
    kept.extend((name, text) for name, text in texts.items() if text and all(one != name for one, _ in kept))
    return parts.path + (f"?{urlencode(kept)}" if kept else "")


def adopted(state: Any, page: str, location: str) -> list:
    """The same visit of ``page`` goes on at ``location`` (a step moved, a reconnect): a box's ``query=`` parameter
    the address holds, and that differs from the box's text (cut as the box cuts it), is the box's text now -- a link
    to the same page with another search -- and its tables search with it. An absent parameter keeps the box's text.
    Returns their events. Call holding the tab's lock."""
    asked = _QUERIES.get(str(page or ""))
    if not asked:
        return []
    params = dict(parse_qsl(urlsplit(str(location or "")).query, keep_blank_values=True))
    found = dict(state.ui_found)
    events: list = []
    for feed, name in asked.items():
        if name not in params:
            continue
        text = " ".join(str(params[name]).split())[:MOST]
        if text == str(found.get(feed) or ""):
            continue
        found[feed] = text
        events.extend(one.set_query(text) for one in tables_of(feed))
    if found != dict(state.ui_found):
        state.ui_found = found
    return events
