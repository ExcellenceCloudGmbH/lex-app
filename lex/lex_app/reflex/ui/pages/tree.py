"""Reading and changing a component RFDS built, by the marks RFDS gives its parts (batch S).

lex.ui draws RFDS's components as RFDS builds them; where lex.ui's rules need one of their parts shown otherwise --
a count kept back until the rows arrived, a label RFDS repeats in every cell, a clear button with nothing to clear --
the part is found by the class or ``data-slot`` RFDS marks it with, as :func:`kinds.without_section_nav` finds the
section list. When RFDS builds the part otherwise, the build stops with a sentence: never a rule silently dropped.
"""

from __future__ import annotations

from typing import Any, Callable


def classes(node: Any) -> list[str]:
    """The classes ``node`` carries (``class_name``, written as text; a class worked out in the browser counts by its
    fixed words)."""
    value = getattr(node, "class_name", None)
    if value is None:
        return []
    return str(value).strip('"').split()


def attrs(node: Any) -> dict:
    """The custom attributes ``node`` carries."""
    return getattr(node, "custom_attrs", None) or {}


def has_class(name: str) -> Callable[[Any], bool]:
    """A test for :func:`replace`: the node carries the class ``name``."""
    return lambda node: name in classes(node)


def has_slot(name: str) -> Callable[[Any], bool]:
    """A test for :func:`replace`: the node is RFDS's part ``data-slot=name``."""
    return lambda node: attrs(node).get("data-slot") == name


def replace(component: Any, test: Callable[[Any], bool], make: Callable[[Any], Any], *, what: str,
            at_least: int = 1) -> int:
    """Replace every node of ``component`` that ``test`` finds by ``make(node)`` (not looking inside it again).

    Returns how many were replaced; fewer than ``at_least`` stops the build, naming ``what`` was looked for.
    """
    count = 0

    def walk(node: Any) -> None:
        nonlocal count
        children = getattr(node, "children", None)
        if not isinstance(children, list):
            return
        for index, child in enumerate(children):
            if test(child):
                children[index] = make(child)
                count += 1
                continue
            walk(child)

    walk(component)
    if count < at_least:
        raise RuntimeError(f"lex.ui: RFDS no longer draws {what} where lex.ui looks for it, so lex.ui cannot draw it "
                           "as its rules say. lex.ui must be updated for this version of RFDS.")
    return count


def search_box(value: Any, **props: Any) -> Any:
    """RFDS's search box whose clear button ("x") shows only while the box holds text (batch S, S16): an empty box
    offered to clear nothing. ``value`` is what the box holds (a state value or the browser's own)."""
    import reflex as rx
    import rfds

    box = rfds.search_input(value=value, **props)
    replace(box, lambda node: type(node).__name__ == "TextFieldSlot" and "right" in str(getattr(node, "side", "")),
            lambda node: rx.cond(rx.Var.create(value).to(str) != "", node), what="a search box's clear button")
    return box


def drop(component: Any, test: Callable[[Any], bool], *, what: str, at_least: int = 1) -> int:
    """Remove every node of ``component`` that ``test`` finds; fewer than ``at_least`` stops the build."""
    import reflex as rx

    return replace(component, test, lambda node: rx.fragment(), what=what, at_least=at_least)
