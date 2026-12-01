"""Raw Reflex reaching lex.ui's dialogs: ``ui.opens`` and ``ui.asks``, and the build they are placed in.

A raw component (``rfds.button(..., on_click=...)`` in a ``ui.custom_block``, or in a raw ``lex_page``) is made
while lex-app runs a page function. For that run lex-app holds a *raw build* -- a :class:`Build` for the page --
in a context variable: ``ui.opens``/``ui.asks`` build their dialog in it exactly as a ``ui.button`` of the page
would (registered under the same kind of deterministic id, counted in the same registries) and collect its overlay,
which lex-app places beside the page. Outside such a run there is no page to place it on, and they are refused.
"""

from __future__ import annotations

import contextlib
import contextvars
import weakref
from typing import Any, Iterator

from lex.lex_app.reflex.ui.pages.parts import Build, called

_CURRENT: contextvars.ContextVar["Build | None"] = contextvars.ContextVar("lex_ui_raw_build", default=None)

#: Where a raw component of a page is built: the slot its messages name.
SLOT = "custom_block"


def current() -> Build | None:
    """The raw build of the page function lex-app is running now; ``None`` outside one."""
    return _CURRENT.get()


@contextlib.contextmanager
def building(ctx: Build) -> Iterator[Build]:
    """Run a page function with ``ctx`` as its raw build: what ``ui.opens``/``ui.asks`` build goes into it."""
    token = _CURRENT.set(ctx)
    try:
        yield ctx
    finally:
        _CURRENT.reset(token)


def page_body(page_fn: Any, route: str) -> Any:
    """A raw ``lex_page``'s function run as lex-app builds it: under a raw build of its own, its dialogs (``ui.opens``,
    ``ui.asks``) placed after what it returned. The same build each time it runs -- a compile, or a production
    process learning the page on its first open -- so the dialogs are registered wherever the page is served."""
    import reflex as rx

    from lex.lex_app.reflex.ui.pages.parts import with_overlays

    ctx = Build(page=getattr(page_fn, "__name__", "page"), route=route)
    with building(ctx):
        body = page_fn()
    if not ctx.overlays:
        return body
    return with_overlays(ctx, body if isinstance(body, rx.Component) else rx.fragment(body))


#: id -> a ``ui.embed`` holding a table that was made outside any page lex-app builds (module level, a plain Reflex
#: page): it knows no page's ``requires=``, so a ``@ui.page`` refuses to show it (:func:`refuse_loose`). Held weakly:
#: an entry lives only as long as its component (a module's own embed, or a plain page's while it is built).
_LOOSE: "weakref.WeakValueDictionary[int, Any]" = weakref.WeakValueDictionary()


def loose(component: Any) -> None:
    """``component`` is a ``ui.embed`` holding a table, made outside any page lex-app builds."""
    _LOOSE[id(component)] = component


def refuse_loose(ctx: Build, component: Any) -> None:
    """Refuse, on a ``@ui.page`` with ``requires=``, a raw component holding a ``ui.embed`` table made outside the page
    function: that table would read for users the page refuses."""
    if not ctx.requires or not _LOOSE:
        return
    from reflex_base.components.component import BaseComponent, Component

    stack, seen = [component], set()
    while stack:
        node = stack.pop()
        if not isinstance(node, BaseComponent) or id(node) in seen:
            continue
        seen.add(id(node))
        if _LOOSE.get(id(node)) is node:
            raise ctx.fail("a `ui.embed(...)` holding a table was made outside the page function, so it cannot follow "
                           "the page's requires=.",
                           "Call ui.embed inside the page function (or a function it calls), where the raw component "
                           "is made: its table then reads only for users the page grants.")
        stack.extend(node.children or ())
        if isinstance(node, Component):
            for _, value in node._iter_set_props():
                stack.extend(value if isinstance(value, (list, tuple)) else (value,))


def address() -> str | None:
    """The address (route) of the page lex-app is building now, for a part embedded in it; ``None`` outside."""
    ctx = current()
    return ctx.route if ctx is not None else None


def _here(word: str) -> Build:
    ctx = current()
    if ctx is None:
        raise TypeError(f"ui.{word}() is called while lex-app builds a page -- in a @ui.page's ui.custom_block, a "
                        f"raw lex_page or a @ui.dashboard function -- so that the dialog it opens is placed on that "
                        f"page. Make the raw component inside the page function (or a function it calls), not at "
                        f"module level; in a page lex-app does not build, put a ui.button in ui.embed(...) instead.")
    return ctx.at(SLOT)


def _events(clicked: Any) -> list:
    return list(clicked) if isinstance(clicked, (list, tuple)) else [clicked]


def opens(dialog: Any, *args: Any) -> list:
    """The Reflex events that open a ``ui.dialog`` from a raw component: ``on_click=ui.opens(EDIT, row["id"])``.

    What ``ui.button("...", *args, opens=EDIT)`` does on a lex.ui page, for a component written in raw Reflex (an
    ``rfds.button`` in a ``ui.custom_block``, a raw grid's row menu, a raw ``lex_page``): the dialog's check runs on
    the server before it opens, its submit runs only from it, ``args`` are the dialog's values (checked again by the
    check), and the dialog itself is drawn by lex.ui beside the page. Call it while the page is built -- inside the
    page function -- so lex-app knows where to place the dialog.
    """
    from lex.lex_app.reflex.ui.pages import dialogs, vocab

    if not isinstance(dialog, dialogs.Dialog):
        raise TypeError(f"ui.opens() takes a ui.dialog(...) declared once, then the dialog's values: "
                        f"`on_click=ui.opens(EDIT, row[\"id\"])`; got {called(dialog)}")
    ctx = _here("opens")
    button = vocab.button(dialog.title, *args, opens=dialog)
    return _events(button.click(ctx))


def asks(handler: Any, *args: Any, confirm: Any = None, ask: Any = (), label: Any = None,
         tone: str = "neutral") -> list:
    """The Reflex events that ask before a lex.ui handler runs, from a raw component.

    ``on_click=ui.asks(State.close, row["id"], confirm="Close this order?")`` -- what ``ui.button("Close",
    State.close, row["id"], confirm=...)`` does on a lex.ui page: ``confirm=`` (a question, or ``ui.confirm(...)``
    whose boxes the server counts), ``ask=[ui.field(...)]`` (a small dialog whose values the handler receives), or,
    for a reviewed job (``@ui.job(confirm=ui.review(...))``), its review, with nothing else to write. ``label=`` is
    the words of the dialog's button (the handler's name otherwise); ``tone="danger"`` draws it so. The dialog is
    drawn by lex.ui beside the page; the handler's rules are the button's: a guarded handler (``ui.confirm(
    acknowledge=)``, a reviewed job) runs only from its dialog, never from an event sent straight. A handler that
    asks nothing goes in ``on_click`` itself.
    """
    from lex.lex_app.reflex.ui import review
    from lex.lex_app.reflex.ui.pages import vocab

    kind = getattr(getattr(handler, "fn", None), "__ui_kind__", "")
    if kind not in ("action", "job"):
        raise TypeError(f"ui.asks() takes a @ui.action or a @ui.job, then its values: "
                        f"`on_click=ui.asks(State.close, row[\"id\"], confirm=\"Close this order?\")`; got "
                        f"{called(handler)}")
    asked = () if ask is None else tuple(ask) if isinstance(ask, (list, tuple)) else (ask,)
    if confirm is None and not asked and not review.is_reviewed(handler):
        name = handler.fn.__ui_fn__.__qualname__
        raise TypeError(f"ui.asks({name}) has nothing to ask: give confirm= or ask=. A handler that asks nothing "
                        f"goes in on_click itself: `on_click={name}`.")
    if label is None:
        label = handler.fn.__ui_fn__.__name__.replace("_", " ").capitalize()
    ctx = _here("asks")
    button = vocab.button(label, handler, *args, confirm=confirm, ask=asked, tone=tone)
    return _events(button.click(ctx))
