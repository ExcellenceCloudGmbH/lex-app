"""What a page is made of: parts that describe, and the context they are built in."""

from __future__ import annotations

import dataclasses
import re
import unicodedata
from typing import Any, ClassVar

import reflex as rx

from lex.lex_app.reflex.ui.runs import SLOW_AFTER_SECONDS


class PageError(Exception):
    """A page is declared wrongly. The message names the page and the slot and says what to write."""


@dataclasses.dataclass
class Build:
    """Where a part is being built: which page, which slot, and how things there look."""

    page: str                           # the page function's name
    route: str | None = None            # None on a dashboard
    slot: str = ""                      # the slot being filled, for messages
    place: str = "body"                 # "body", "actions" (a link there is a button), "row" (a table row's actions)
    #                                     or "card" (a card's links: drawn as links)
    mounts: bool = False                # a dashboard: a load starts when its part mounts
    caption: Any = ""                   # the title a table in this part is named by (its section's): words or a state value
    #: A heading on the page already shows ``caption`` (a list page's title, a record page's section, a
    #: titled section): a table there keeps its caption for screen readers only, never shown twice.
    headed: bool = False
    under_load: bool = False            # the part appears only after a load has finished
    page_search: bool = False           # a list page's table: its search is the page's, kept in the address
    #: The page's ``requires=`` (normalised; ``()`` for a page without): what the reads of its tables and
    #: the handlers lex-app writes for it (a calculation's) require too. ``None`` outside a ``@ui.page`` (a
    #: dashboard, ``ui.embed``), where no page's requirements are known.
    requires: tuple | None = None
    #: The dialogs of the page's buttons (``confirm=``, ``ask=``): one list for the whole page,
    #: shared by every copy of this context, and placed beside the page when it is built.
    overlays: list = dataclasses.field(default_factory=list)
    #: What opens each of them, by the button as written: a button built twice (a table draws its
    #: row actions more than once) has one dialog.
    asked: dict = dataclasses.field(default_factory=dict)
    #: The ids the page's sections took, shared by every copy of this context: two sections of one title
    #: get two ids (the second ``-2``); ``ui.scroll_to(title)`` reaches the first.
    anchors: list = dataclasses.field(default_factory=list)
    #: How many seconds a load or a table here reads before it says it takes longer than usual (``slow_after=``).
    slow_after: float = SLOW_AFTER_SECONDS
    #: The page holds a handler declared ``exclusive=True``: its action and job buttons say "... is running" while
    #: another runs, and its header has the working line. ``False``: built as without it.
    exclusive: bool = False
    #: Built inside a page step's body (``ui.steps``): (the page's route, the step's index); ``()`` elsewhere.
    step: tuple = ()
    #: A table's own button (a toolbar action with ``needs=``, a group action): the table holds its handler.
    table_held: bool = False
    #: A part embedded (``ui.embed``) in a page lex-app builds -- a raw ``lex_page``, a ``@ui.page``'s custom block --
    #: the address of that page: its handlers' lines have their place there, its steps keep the open one in it.
    address: str | None = None
    #: The names of the loop variables in scope (``ui.each``'s item, a table row's): a part drawn here is drawn once
    #: per item, and what is drawn once beside the page (a button's dialog) cannot use them.
    loop: tuple = ()
    #: Inside a keyed ``ui.each(items, render, key=)``: (the items' state class, its field, the key's name, the item):
    #: a ``ui.pick`` there sends its handler the item's key, checked on the server against that field.
    each: tuple = ()

    def __lex_stable__(self) -> tuple:
        """What a build context stands for in a key (``data.stable``): where it builds, never what it has collected
        (its dialogs, its asked buttons, which hold addresses and grow as the page is built)."""
        return (self.page, self.route or "", self.slot, self.place, self.step, self.table_held, self.address or "")

    def at(self, slot: str, place: str | None = None) -> "Build":
        return dataclasses.replace(self, slot=slot, place=place or self.place)

    def fail(self, problem: str, instead: str) -> PageError:
        where = f"Page `{self.page}`" + (f", slot `{self.slot}`" if self.slot else "")
        return PageError(f"{where}: {problem}\n{instead}")


def wait_of(where: str, seconds: Any) -> float | None:
    """``slow_after=`` checked: a number of seconds above 0, or ``None`` (the part around it decides)."""
    if seconds is None:
        return None
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or seconds <= 0:
        raise ValueError(f"{where}, slow_after=) is how many seconds a load may take before the part says it is "
                         f"taking longer than usual: a number above 0, such as slow_after=120; got {seconds!r}")
    return float(seconds)


class NotASentence(TypeError):
    """A text argument is not a sentence. :meth:`Part.build` turns it into a :class:`PageError` for its page."""

    def __init__(self, value: Any):
        super().__init__(f"expected a sentence, got {value!r}")
        self.value = value


class Part:
    """Something a slot accepts. A part only describes; :meth:`build` makes the component."""

    #: The public name, when it is not the class name in lower case (``custom_block``).
    ui_name: ClassVar[str] = ""
    #: Whether the part may sit inside a section. A section may not: sections do not nest.
    nests: ClassVar[bool] = True
    visible: Any = None

    def build(self, ctx: Build) -> rx.Component:
        try:
            component = self._render(ctx)
        except NotASentence as wrong:
            raise ctx.fail(f"{called(self)} got {called(wrong.value)} where its words belong.",
                           "Write the sentence the user reads, in English: `ui.text(\"3 open requests\")`. "
                           "A state value is shown as it is.") from None
        return self._wrap(ctx, component)

    def _render(self, ctx: Build) -> rx.Component:
        raise NotImplementedError

    def _wrap(self, ctx: Build, component: rx.Component) -> rx.Component:
        """``component`` as the page shows it: only to whom, and when, ``visible`` says."""
        return shown(ctx, component, self.visible)


def with_overlays(ctx: Build, component: rx.Component) -> rx.Component:
    """``component`` with the dialogs its buttons open; they are taken from ``ctx``, so placed once."""
    if not ctx.overlays:
        return component
    dialogs = list(ctx.overlays)
    ctx.overlays.clear()
    ctx.asked.clear()
    return rx.fragment(component, *dialogs)


def shown(ctx: Build, component: rx.Component, visible: Any) -> rx.Component:
    """``component``, shown only when ``visible`` holds.

    ``visible`` is a permission (what ``requires=`` takes: ``ui.read(Model)``...), a list of
    them (all must hold), a state value, or a plain ``True``/``False``. It decides what is
    shown, never what is allowed: the handler still enforces.
    """
    from lex.lex_app.reflex.ui import guard

    if visible is None or visible is guard.signed_in:      # every user of the dashboards is signed in
        return component
    if hasattr(visible, "__lex_visible__"):                 # a part that follows a ui.find box
        return visible.__lex_visible__(ctx, component)
    if isinstance(visible, guard.Requirement):
        from rfds.auth import can

        from lex.lex_app.reflex.access import permission

        return can(permission(visible.target, visible.scope), component)
    if isinstance(visible, guard.Rule):
        raise ctx.fail(f"`visible=` got {visible!r}, a project's rule; it is asked on the server, and `visible=` "
                       "is decided in the browser.",
                       "Set a state field in the page's load -- `self.may_see = region_team(self.user, "
                       "self.params)` -- and write `visible=State.may_see`.")
    if isinstance(visible, (list, tuple)):
        if not visible:
            raise ctx.fail("`visible=` got an empty list.", "List at least one permission: `visible=[ui.read(Model)]`.")
        for one in visible:
            component = shown(ctx, component, one)
        return component
    if isinstance(visible, (bool, rx.Var)):
        return rx.cond(visible, component)
    raise ctx.fail(f"`visible=` got {called(visible)}.",
                   "Give a permission -- `visible=ui.edit(Model)` -- or a state value: `visible=State.is_open`.")


def say(sentence: Any, **values: Any) -> Any:
    """A sentence the user reads, translated in the browser. A state value is shown as it is.

    The sentence is the message: it is passed to RFDS's translation as the id and as the English
    text. ``{name}`` in it is filled from ``values``; a literal brace is written ``'{'``.
    """
    if isinstance(sentence, rx.Var):
        return sentence
    if not isinstance(sentence, str) or not sentence:
        raise NotASentence(sentence)
    import rfds

    return rfds.t(sentence, sentence, **values)


def slug(text: str) -> str:
    """``text`` as an id: its letters without accents, in lower case, joined by dashes."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^0-9a-z]+", "-", plain.lower()).strip("-") or "part"


def _as_text(written: tuple) -> str:
    """``written`` as text that is the same in every process: each value encoded by ``data.stable`` (a set's members
    in a fixed order, a function by its code), with no memory address and nothing of Python's string hashing."""
    from lex.lex_app.reflex.data import stable

    return repr(stable(tuple(written)))


def digest(*written: Any) -> str:
    """A short digest of ``written`` as text: the same in every process (no addresses, no Python ``hash``)."""
    import hashlib

    return hashlib.sha1(_as_text(written).encode()).hexdigest()[:10]


def dialog_id(ctx: Build, kind: str, *written: Any, owner: Any = None) -> str:
    """The id of a dialog a page builds (``kind``: "dialog", "ask", "review"): the page's (or the part's) name, then a
    digest of its route, the slot it is built in and what it is as written (its button's words and values, its
    title, its handler). The same in every process, whatever order its pages are built in: the browser names the
    dialog by it, and the server finds the dialog's registration by it. Two different dialogs of one page that
    would share one -- the same text, or another declared dialog (``owner``, a ``ui.dialog``) behind the same words --
    get ``-2``, ``-3`` in the order the page builds them, which is the same in every process."""
    text = _as_text((ctx.route or "", ctx.page, ctx.slot, kind, *written))
    ident = f"{slug(ctx.page)}-{kind}-{digest(text)}"
    taken = ctx.asked.setdefault(("ids",), {})
    mine = (text, id(owner) if owner is not None else None)     # within this one build only: never digested
    base, count = ident, 1
    while taken.get(ident, mine) != mine:
        count += 1
        ident = f"{base}-{count}"
    taken[ident] = mine
    return ident


def called(value: Any) -> str:
    """How an unexpected value is named in a message."""
    if isinstance(value, rx.Component):
        return f"a raw component (`{type(value).__name__}`)"
    if isinstance(value, Part):
        return f"`ui.{type(value).ui_name or type(value).__name__.lower()}`"
    if value is None:
        return "nothing (`None`)"
    text = repr(value)
    return f"`{text[:60]}...`" if len(text) > 60 else f"`{text}`"


def state_field(var: Any, *types: type) -> tuple[type, str] | None:
    """(the state class, the field's name) when ``var`` is exactly one field or computed var of a state -- what the
    server reads with ``getattr`` is then what the browser shows; ``None`` for anything else.

    An expression over a field (``rx.cond(State.rows > 0, ...)``, ``State.rows > 0``, ``State.reasons["send"]``,
    ``State.items[:3]``) carries that field's name too, but its value is not the field's: read on the server it
    would be another value than the browser shows. ``types``: the value's types accepted (``str`` also accepts
    ``str | None``); none given, any.
    """
    import types as python_types
    import typing

    data = var._get_all_var_data() if isinstance(var, rx.Var) else None
    if data is None or not data.state or not data.field_name:
        return None
    try:
        cls = rx.State.get_class_substate(data.state)
    except Exception:  # noqa: BLE001 - not a state of this app's tree
        return None
    name = data.field_name.removesuffix("_rx_state_")
    own = getattr(cls, name, None)
    if not isinstance(own, rx.Var) or str(own) != str(var):
        return None
    if types:
        given = own._var_type
        if typing.get_origin(given) in (typing.Union, python_types.UnionType):      # str | None: a str
            given = tuple(one for one in typing.get_args(given) if one is not type(None))
            given = given[0] if len(given) == 1 else None
        if given not in types:
            return None
    return cls, name


def take(ctx: Build, value: Any, kinds: tuple[type, ...], instead: str) -> list:
    """The parts given for a list slot, checked: each must be one of ``kinds``."""
    items = [] if value is None else list(value) if isinstance(value, (list, tuple)) else [value]
    for item in items:
        if not isinstance(item, kinds):
            raise ctx.fail(f"got {called(item)}.", instead)
    return items
