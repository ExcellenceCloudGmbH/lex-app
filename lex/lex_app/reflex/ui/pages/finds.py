"""``ui.find``: one search box that searches several tables of a page as the person types, each on the server."""

from __future__ import annotations

import dataclasses
from typing import Any

import reflex as rx

from lex.lex_app.reflex.ui.pages.parts import Build, Part, digest, say

#: A feed (a digest of the page and the box's words) -> the full names of the table states it searches, as the
#: page's build registered them: ``State.ui_find`` searches these and nothing a browser names.
_FEEDS: dict[str, list[str]] = {}
#: The longest search text taken, as a table's own box takes it.
MOST = 200


@dataclasses.dataclass(eq=False)
class Find(Part):
    label: str
    visible: Any = None

    def feed(self, ctx: Build) -> str:
        """The box's id on the page being built: the same in every process (the page and the words)."""
        return "find-" + digest(ctx.route or ctx.page, self.label)

    def searches(self, ctx: Build, table_state: type) -> None:
        """A table of this page is searched by the box (a build, as the app starts, in every process)."""
        names = _FEEDS.setdefault(self.feed(ctx), [])
        if table_state.get_full_name() not in names:
            names.append(table_state.get_full_name())

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        from lex.lex_app.reflex.ui.state import State

        feed = self.feed(ctx)
        _FEEDS.setdefault(feed, [])
        return rx.box(rfds.search_input(value=State.ui_found.get(feed, "").to(str),
                                        on_change=lambda text: State.ui_find(feed, text), label=say(self.label),
                                        placeholder=say(self.label)),
                      custom_attrs={"data-lex-find": feed}, width="100%")


def find(label: str, *, visible: Any = None) -> Find:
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
    For one table, give it its own ``search=True``. The way out: an ``rfds.search_input`` in a ``ui.custom_block``
    whose handler returns ``ui.refresh(...)`` of tables that read a state field.
    """
    if not isinstance(label, str) or not label.strip():
        raise TypeError(f"ui.find() takes the box's words first (ui.find(\"Search people and orders\")); got {label!r}")
    return Find(label.strip(), visible)


def tables_of(feed: str) -> list[type]:
    """The table states a feed searches (``State.ui_find``): none for a feed no build registered."""
    found = []
    for name in _FEEDS.get(str(feed), ()):
        try:
            found.append(rx.State.get_class_substate(name))
        except Exception:  # noqa: BLE001 - a state not in this app's tree: searched nowhere
            continue
    return found
