"""ui.cards: items as cards in a grid -- a kind of ``ui.table`` that reads, pages and keeps its rows the same way."""

from __future__ import annotations

import dataclasses
from typing import Any, Callable, ClassVar

import reflex as rx

from lex.lex_app.reflex.ui.pages import tables
from lex.lex_app.reflex.ui.pages.parts import Build, called, say
from lex.lex_app.reflex.ui.pages.table_parts import Toggle

#: The most facts a card shows; more belong on the page a card opens, or in a table.
MOST_FACTS = 6


@dataclasses.dataclass(eq=False)
class Cards(tables.Table):
    """``ui.cards(...)``: a table drawn as cards. It goes wherever a table goes (a section, a list page's ``table=``)."""

    ui_name: ClassVar[str] = "cards"

    title: str = ""
    facts: tuple = ()
    status: Any = None
    toggle: Any = None
    #: Family I2: an RFDS icon for every card, or (field, {value: icon}); a row field holding a picture's address.
    icon: Any = None
    picture: str | None = None

    def _render(self, ctx: Build) -> rx.Component:
        from lex.lex_app.reflex.ui import rows as rows_mod

        if not rows_mod.is_rows(self.source):
            raise ctx.fail(f"`ui.cards` got {called(self.source)} as its rows.",
                           "Return the rows from a `@ui.rows` handler on the state: `ui.cards(State.items, "
                           "title=\"name\", ...)`.")
        return _draw(ctx, self)


def _status_column(status: Any) -> Any:
    if status is None or isinstance(status, tables.Column):
        return status
    return tables.Column(str(status), kind="status")


def _columns(cards: Cards) -> list:
    """The cards' fields as a table's columns: the title (it names the row), each fact, the status."""
    cols = [tables.Column(cards.title)]
    cols += [c if isinstance(c, tables.Column) else tables.Column(str(c)) for c in cards.facts]
    status = _status_column(cards.status)
    if status is not None:
        cols.append(status)
    return cols


def _text(spec: dict, row: Any) -> Any:
    """A field's value as RFDS formats its kind: the text a table's cell shows."""
    from rfds.components.tables._js import fmt
    from rfds.components.tables.columns import SEMANTIC_OF

    kind = spec.get("kind", "text")
    semantic = SEMANTIC_OF.get(kind)
    if semantic is None or semantic == "identifier":
        return fmt("identifier", row[spec["field"]], {})
    options: dict[str, Any] = {}
    if spec.get("digits") is not None:
        options["digits"] = spec["digits"]
    if kind == "money":
        options["currency"] = row[spec["ccy_field"]] if spec.get("ccy_field") else spec.get("ccy")
    return fmt(semantic, row[spec["field"]], options)


def _icon(given: Any, row: Any) -> rx.Component:
    """A card's icon, decorative (the title names the card): one for every card, or the one its row's value names."""
    from rfds.icons import icon

    if isinstance(given, str):
        return icon(given, size="lg")
    field, icons = given
    return rx.match(row[field].to(str), *[(value, icon(name, size="lg")) for value, name in icons], rx.fragment())


def _draw(ctx: Build, cards: Cards) -> rx.Component:
    """RFDS cards in a grid that wraps with the width, over the same server-paged state as a table."""
    import rfds
    from rfds.components.tables.columns import validate_columns

    from lex.lex_app.reflex.ui import table_actions
    from lex.lex_app.reflex.ui.pages import kinds, rows_table

    from lex.lex_app.reflex.ui.pages.table_parts import unasked

    unasked(ctx, cards.source, views=False)
    cols = _columns(cards)
    cards._check(ctx, cols)
    specs = validate_columns(cards._specs(ctx, cols, {}))
    key = cards.key or "id"
    fields: set[str] = {key, *(c.key for c in cols)}
    fields |= {c.currency for c in cols if c.currency and not tables._CODE.fullmatch(c.currency)}
    if cards.row_actions is not None:
        fields |= tables._record(cards.row_actions)[1]
    if cards.toggle is not None:
        fields.add(cards.toggle.field)
    opens = cards.open if isinstance(cards.open, str) else ""
    icon_field = cards.icon[0] if isinstance(cards.icon, tuple) else ""
    fields |= {one for one in (opens, icon_field, cards.picture or "") if one}
    extra: dict[str, Any] = {}
    if opens:
        extra["open_fields"] = (opens,)          # an address only: anything else reaches the browser as ""
    if cards.picture:
        extra["picture_field"] = cards.picture   # an app path or https only, checked as the rows are wired
    if cards.finder is not None:
        extra["search_feed"] = cards.finder.feed(ctx)
    state = rows_table.state_for(
        cards.source, columns=specs, row_fields=sorted(fields), key_field=key, needed=tuple(c.key for c in cols),
        search_fields=tuple(c.key for c in cols if c.kind in (None, "text", "status", "tag", "name", "code")),
        page_size=cards.page_size, searchable=bool(cards.search), entity=cards.source.fn.__name__.replace("_", " "),
        requires=tuple(ctx.requires or ()),
        query_param="q" if (cards.search and cards.finder is None and ctx.page_search and ctx.route) else "", **extra)
    if cards.finder is not None:
        cards.finder.searches(ctx, state)
    rows_table._CACHE_BY_TABLE[cards] = state
    if not ctx.under_load:
        rows_table.on_route(ctx.route, state)
    rows_table.shown_on(ctx.route, state)
    by_field = {spec["field"]: spec for spec in specs}
    # The status column of `cols` itself (the last), so a card's facts leave it out: a column made again here is
    # another object, and the status showed twice -- beside the title and again as the last fact.
    status = cols[-1] if cards.status is not None else None
    token = table_actions.hold(ctx, cards.toggle.handler, state, "toggle") if cards.toggle is not None else ""
    actions = cards._row_actions(ctx, links="card")     # a card's link reads as a link: RFDS's, in the text's colour
    caption, _ = tables._caption(ctx, say(tables._handler_words(cards.source)))

    def card(row: Any) -> rx.Component:
        named = _text(by_field[cards.title], row)
        if opens:                                   # the title is the card's one link; the stylesheet stretches it
            address = row[opens].to(str)
            named = rx.cond(address != "", rx.link(named, href=address, custom_attrs={"data-lex-card-link": "true"}),
                            named)
        title = rx.el.h3(named, class_name="rfds-card-title")
        if cards.icon is not None:                  # decorative, before the title
            title = rfds.cluster(_icon(cards.icon, row), title, gap="2")
        head: list = []                     # beside the title, on the right: the status, then the switch
        if status is not None:
            head.append(tables._renderer(ctx, status)(row))
        if cards.toggle is not None:
            switch = cards.toggle
            head.append(rx.el.label(
                rx.switch(checked=row[switch.field].to(bool), size="2", variant="surface", class_name="rfds-switch",
                          custom_attrs={"data-slot": "rfds-switch", "data-lex-toggle": switch.field,
                                        "aria-label": say("{label}: {row}", label=say(switch.label if switch.label is not None else "On"),
                                                          row=_text(by_field[cards.title], row))},
                          on_change=lambda on: switch.handler(rx.Var.create(f"{token}|") + row["id"].to(str), on)),
                rx.el.span(say(switch.label) if switch.label is not None else say("On")),
                style={"display": "inline-flex", "gap": "var(--rfds-space-2)", "alignItems": "center"}))
        facts = [rx.el.div(rx.el.dt(say(tables._header(c))), rx.el.dd(_text(by_field[c.key], row)),
                           class_name="rfds-dt-card-fact") for c in cols[1:] if c is not status]
        # The title and, at the top right, its status and switch -- on one line however long the title (batch S, S14).
        top = rfds.cluster(title, rfds.cluster(*head, gap="3"), gap="2", justify="between",
                           custom_attrs={"data-lex-card-top": "true"}) if head else title
        parts: list = [top, rx.el.dl(*facts)]
        if cards.picture:                           # decorative: the title names the card
            shown = row[cards.picture].to(str)
            parts.insert(0, rx.cond(shown != "", rx.el.img(src=shown, alt="", loading="lazy",
                                                           custom_attrs={"data-lex-card-picture": "true"})))
        if actions is not None:
            parts.append(rfds.cluster(*actions(row), gap="2", custom_attrs={"data-lex-card-actions": "true"}))
        marks = {"data-rfds-row-id": row["id"].to(str), "data-lex-card": "true"}
        if opens:
            marks["data-lex-card-open"] = rx.cond(row[opens].to(str) != "", "true", "false")
        return rx.el.li(rfds.card(*parts, as_="div"), key=row["id"].to(str), custom_attrs=marks)

    listed = rx.el.ul(rx.foreach(state.page_rows, card), role="list",
                      custom_attrs={"aria-label": caption, "data-lex-cards": "true"},
                      style={"display": "grid", "gap": "var(--rfds-space-4)", "listStyle": "none", "padding": "0",
                             "margin": "0", "gridTemplateColumns": "repeat(auto-fill, minmax(min(100%, 16rem), 1fr))"})
    empty = cards._empty() if cards.empty is not None else rfds.empty_state(
        kind="no_data", title=say("Nothing here yet"), description=say("Nothing has been added here yet."))
    if cards.search:            # searched (its own box, or a ui.find box): nothing matched is no empty grid
        from lex.lex_app.reflex.ui.pages import finds

        empty = rx.cond(state.query != "", finds.grid_says_nothing_found(ctx, state), empty)
    from lex.lex_app.reflex.ui import offers

    def told(tone: str) -> rx.Component:                          # a refusal's button (ui.Refuse(action=)) beside it
        return rfds.inline_message(state.error, tone=tone, actions=[offers.button(state.refused_offer, state.run_offer)])

    failed = rx.cond(state.refused_read, told("warning"), told("danger"))     # amber, or red (batch S, S18)
    body = rx.cond(state.error != "", failed,
                   rx.cond((state.page_rows.length() == 0) & (state.loaded_at != ""), empty, listed))
    top: list = []
    if cards.search and cards.finder is None:
        from lex.lex_app.reflex.ui.pages import tree

        top.append(tree.search_box(state.query, on_change=state.set_query.debounce(250), label=say("Search")))
    pager = rx.cond(state.total_rows > state.page_size, rfds.pagination(
        page=state.page, page_count=state.page_count, on_page_change=state.set_page, page_size=state.page_size,
        page_size_options=tuple(state.page_size_options), on_page_size_change=state.set_page_size,
        total=state.total_rows))
    return rx.box(tables.slow_notice(ctx, state), rfds.stack(*top, body, pager, gap="3"), tables.restorer(state),
                  on_mount=state.open, on_unmount=state.close, width="100%", id=kinds.table_id(ctx, cards.source),
                  custom_attrs={"aria-busy": rx.cond(state.loading, "true", "false")})


def cards(source: Any, *, title: str, facts: Any = (), status: Any = None, actions: Callable[[Any], Any] | None = None,
          toggle: Any = None, key: str | None = None, search: Any = False, empty: Any = None, visible: Any = None,
          page_size: int = 24, icon: Any = None, picture: str | None = None, open: str | None = None) -> Cards:  # noqa: A002
    """Items as cards in a grid: a title, a few facts, a status, actions and a switch on each.

    ::

        ui.cards(RuleState.rules, title="name", facts=["owner", ui.column("due", kind="date")], status="state",
                 actions=lambda row: [ui.button("Edit", RuleState.edit, row["id"])],
                 toggle=ui.toggle("enabled", RuleState.set_enabled, label="On"))

    The rows come from a ``@ui.rows`` handler and are read, paged (24 a page), searched (``search=True``) and kept
    on the server as a table's are, never stored with the state: the browser gets the page it shows. ``title``
    names the row's field shown as the card's heading; ``facts`` are up to six fields or ``ui.column(...)``s (their
    kind formats them); ``status`` a field (or ``ui.column(field, kind="status", tones={...})``) shown as a toned
    word; ``actions`` a function of the row returning ``ui.button``/``ui.link``s, as a table's ``row_actions`` (a
    ``ui.link`` is drawn as a link, in the link's colour, where a table's row draws a small button);
    ``toggle`` a switch on each card (``ui.toggle``). The grid takes as many columns as the width allows.

    Use cards for a few dozen items a person scans and switches on or off (rules, schedules, subscriptions); for
    many rows to compare, sort and export use ``ui.table``. Cards go wherever a table goes: a section, a list
    page's ``table=``. The way out: ``rfds.card`` under ``rx.foreach`` in a ``ui.custom_block``.

    A catalogue of tiles that each open a page::

        ui.cards(Tools.tools, title="name", facts=["about"], icon=("kind", {"report": "file-text", "tool": "wrench"}),
                 open="page")

    ``icon=`` is an RFDS icon for every card, or ``(field, {value: icon})`` by the row's value (another value: none);
    ``picture=`` names a row field holding an image's address -- an address of the app (``/static/...``) or an
    ``https://`` one; any other is dropped on the server -- shown at the card's top. Both are decorative: the title
    names the card. ``open=`` names a row field holding a ``ui.address(...)``: the card's title is its one link, and
    the whole card opens it (one tab stop, read as the title); its buttons and switch keep their own place and keys.
    ``search=FIND`` (a ``ui.find`` box) searches the cards with other tables of the page.
    """
    from lex.lex_app.reflex.ui.pages.finds import Find

    finder = search if isinstance(search, Find) else None
    if icon is not None:
        from rfds.icons import icon as rfds_icon

        pairs = icon if isinstance(icon, tuple) and len(icon) == 2 and isinstance(icon[1], dict) else None
        if not (isinstance(icon, str) or (pairs and isinstance(pairs[0], str) and tables._FIELD.fullmatch(pairs[0]))):
            raise TypeError(f"ui.cards(icon=) is an RFDS icon's name for every card (icon=\"folder\"), or a row "
                            f"field and an icon per value (icon=(\"kind\", {{\"report\": \"file-text\"}})); got {icon!r}")
        for name in [icon] if isinstance(icon, str) else list(pairs[1].values()):
            rfds_icon(str(name))                     # an unknown icon is refused now, with RFDS's suggestion
        if pairs:
            icon = (pairs[0], tuple((str(k), str(v)) for k, v in pairs[1].items()))
    for word, given in (("picture", picture), ("open", open)):
        if given is not None and not (isinstance(given, str) and tables._FIELD.fullmatch(given)):
            raise ValueError(f"ui.cards({word}=) names the row's field holding the "
                             f"{'picture' if word == 'picture' else 'address the card opens'}; got {given!r}")
    if not (isinstance(title, str) and tables._FIELD.fullmatch(title)):
        raise ValueError(f"ui.cards(title=) names the row's field shown as each card's heading; got {title!r}")
    given = tuple(facts) if isinstance(facts, (list, tuple)) else (facts,)
    if len(given) > MOST_FACTS:
        raise ValueError(f"ui.cards(facts=) shows up to {MOST_FACTS} facts on a card; got {len(given)}. Put the rest "
                         "on a page the card opens, or use ui.table.")
    for one in given:
        if not (isinstance(one, tables.Column) or (isinstance(one, str) and tables._FIELD.fullmatch(one))):
            raise TypeError(f"ui.cards(facts=) holds field names and ui.column(...)s; got {one!r}")
    if status is not None and not ((isinstance(status, str) and tables._FIELD.fullmatch(status))
                                   or (isinstance(status, tables.Column) and status.kind == "status")):
        raise TypeError("ui.cards(status=) names the row's field holding the status, or is "
                        "ui.column(field, kind=\"status\", tones={...})")
    if toggle is not None and not isinstance(toggle, Toggle):
        raise TypeError(f"ui.cards(toggle=) takes ui.toggle(field, State.handler); got {called(toggle)}")
    if actions is not None and not callable(actions):
        raise TypeError("ui.cards(actions=) takes a function of the row: "
                        "actions=lambda row: [ui.button(\"Edit\", State.edit, row[\"id\"])]")
    if isinstance(page_size, bool) or not isinstance(page_size, int) or not 1 <= page_size <= tables.MAX_PAGE:
        raise ValueError(f"ui.cards(page_size=) takes a number of cards from 1 to {tables.MAX_PAGE}; got {page_size!r}")
    if key is not None and not (isinstance(key, str) and tables._FIELD.fullmatch(key)):
        raise ValueError(f"ui.cards(key=) names the field that tells rows apart; got {key!r}")
    return Cards(source, (), open, empty, visible, key, None, bool(search), (), False, None, actions, page_size,
                 title=title, facts=given, status=status, toggle=toggle, icon=icon, picture=picture, finder=finder)
