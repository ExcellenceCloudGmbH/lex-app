"""The page kinds: each takes named slots and decides where they sit."""

from __future__ import annotations

import dataclasses
import re
from typing import Any, Callable, ClassVar

import reflex as rx

from lex.lex_app.reflex.ui import runs
from lex.lex_app.reflex.ui.pages import tables, vocab
from lex.lex_app.reflex.ui.pages.parts import Build, NotASentence, Part, called, digest, say, slug, take, with_overlays


def _many(value: Any) -> tuple:
    """A list slot as given: a list, one part, or nothing. The kind checks what is in it."""
    return () if value is None else tuple(value) if isinstance(value, (list, tuple)) else (value,)


def working_line(ctx: Build) -> list:
    """The line under a page's header while an ``exclusive=True`` handler runs on it, one second after it started:
    "Send the plan is running. Try again when it has finished." -- on a page that holds such a handler only
    (``ctx.exclusive``)."""
    if not ctx.exclusive:
        return []
    import rfds

    from lex.lex_app.reflex.ui.state import State

    words = State.ui_exclusive.get("words", "").to(str)
    working = State.ui_exclusive.get("working", "").to(str)
    busy = say("{words} is running. Try again when it has finished.", words=words)
    return [rx.cond(working != "", vocab.notice(busy, tone="info"))]


def try_again(event: Any) -> rx.Component:
    """RFDS's small secondary button that starts a load over: beside a failure, and in a slow notice."""
    import rfds

    return rfds.button(say("Try again"), intent="secondary", size="sm", on_click=event)


def slow_notice(again: Any) -> rx.Component:
    """What a part says while it reads for longer than usual, with Try again (``again``)."""
    import rfds

    return vocab.notice(say("This is taking longer than usual."), tone="info", actions=[try_again(again)])


def states(ctx: Build, load: Any, content: rx.Component, shape: str, live: int | None = None, *,
           page: bool = False) -> rx.Component:
    """``content`` once ``load`` has finished; before that its skeleton -- and after ``ctx.slow_after`` seconds
    "This is taking longer than usual." with Try again -- or its failure in place, with Try again.

    ``live``: seconds between two refreshes of the load while the part is watched (``ui.section(live=)``); the content
    then has "Pause updates" above it, and a failed refresh's line with Try again (the data stays).
    ``page=True``: a whole page -- the content, its skeleton and its failure -- in RFDS's page margins (``rfds.page``),
    inside the part that starts the load on mount."""
    import rfds

    from lex.lex_app.reflex.ui import handlers
    from lex.lex_app.reflex.ui.state import State

    # The page waits as a whole: keeping its header while the body loads would show an empty
    # title and actions that can be clicked before the data they act on has arrived.
    if load is None:
        return rfds.page(content) if page else content
    handlers.wait_before_slow(load, ctx.slow_after)
    # Try again: started by the page's opener on a page (the server checks the load is the page's), else the
    # load itself, as its part's mount starts it.
    again = load if ctx.mounts else State.ui_retry(handlers.load_id(load))
    problem = runs.failed(load)
    slow = rx.cond(State.ui_slow.get(runs.key_of(load), False), slow_notice(again))
    from lex.lex_app.reflex.ui import offers

    # A refusal's own button (ui.Refuse(action=)) beside Try again: the server runs the handler it noted.
    offered = offers.place_button(runs.key_of(load))
    # A refusal (ui.Refuse, a permission) amber, a failure with its reference red -- as look.md says (batch S, S18).
    told = rx.cond(runs.failed_refused(load),
                   vocab.notice(problem, tone="warning", actions=[try_again(again), offered]),
                   vocab.notice(problem, tone="danger", actions=[try_again(again),
                                                                 offers.place_button(runs.key_of(load))]))
    waiting = rx.cond(problem != "", told, rx.fragment(rfds.skeleton(loading=True, variant=shape), slow))
    if live:
        from lex.lex_app.reflex.ui.pages import live as lv

        ident = handlers.load_id(load)
        handlers.watch_live(load, live)
        paused = State.ui_paused.contains(ident)
        bar = lv.bar(paused, lambda on: State.ui_pause(ident, on), problem, State.ui_refresh(ident, True), ident)
        content = rx.box(bar, content, lv.ticker(State.ui_refresh(ident), live, paused, lv.anchor(ident)),
                         id=lv.anchor(ident), width="100%")
    whole = rx.cond(runs.loaded(load), content, waiting)
    if page:
        whole = rfds.page(whole)
    return rx.box(whole, on_mount=load, width="100%") if ctx.mounts else whole


#: The parts that keep their own width in a page: RFDS places buttons and badges in a row (``rfds.cluster``),
#: never stretched across the page as a stack stretches what it holds.
_INLINE = (vocab.Button, vocab.Status, vocab.Menu, vocab.Reveal)


def _stacked(ctx: Build, parts: list) -> list:
    """The parts built in order, for an RFDS stack: facts that follow one another side by side
    (:func:`vocab.facts`), and buttons and badges that follow one another in one row, each as wide as its words."""
    import rfds

    built: list = []
    run: list = []

    def close() -> None:
        if not run:
            return
        if isinstance(run[0], vocab.Fact):
            built.append(vocab.facts(ctx, run))
        elif isinstance(run[0], vocab.Stat):          # key figures that follow one another: one metrics bar
            built.append(vocab.stats_bar(ctx, list(run), "Key figures"))
        else:
            built.append(rfds.cluster(*vocab.build_all(ctx, run), gap="2"))
        run.clear()

    for part in parts:
        for kind in (vocab.Fact, vocab.Stat, _INLINE):
            if isinstance(part, kind):
                if run and not isinstance(run[0], kind):
                    close()
                run.append(part)
                break
        else:
            close()
            built.append(part.build(ctx))
    close()
    return built


@dataclasses.dataclass(eq=False)
class Section(Part):
    nests: ClassVar[bool] = False

    title: Any
    content: tuple = ()
    load: Any = None
    empty: Any = None
    visible: Any = None
    collapsed: bool = False
    actions: tuple = ()
    slow_after: Any = None
    help: Any = None
    hidden: bool = False
    live: Any = None

    def body(self, ctx: Build, help_above: bool = True) -> rx.Component:
        """The section's content, under a heading its page draws (a record page's section, a tab).

        With ``help_above`` its ``help=`` "?" opens the content (a tab: the tab is its heading, and holds words only);
        a record page's section puts it right after its title instead (:func:`help_after_title`).
        """
        import rfds

        content = self._content(ctx, headed=True)[0]
        if self.help is None or not help_above:
            return content
        return rx.fragment(rfds.cluster(vocab.help_tip(self.title, self.help)), content)

    def fixed(self, ctx: Build, where: str, actions: bool = False) -> None:
        """Refuse what a section ``where`` (a record page's, a tab) cannot have: a title from the state, actions
        (``actions=True``: a record page's section holds them in its heading)."""
        if not isinstance(self.title, str):
            raise ctx.fail(f"a section's title is a state value, and {where} names its sections with fixed words.",
                           "Give the section a sentence as its title; put the value inside it, as `ui.text(...)` "
                           "or `ui.fact(...)`.")
        if self.actions and not actions:
            raise ctx.fail(f"the section `{self.title}` has `actions=`, and {where} has no heading of its own "
                           "to hold them.",
                           "Put the buttons inside the section, or give the page `actions=[...]`.")
        if self.hidden:
            raise ctx.fail(f"the section `{self.title}` is hidden until revealed, and {where} always lists its "
                           "sections.",
                           "Put the hidden section in a `ui.form`'s result or a section's place on a page whose "
                           "sections are its own; on a record page, `ui.button(..., opens=ui.dialog(...))` shows "
                           "the panel instead.")

    def titled(self, ctx: Build) -> rx.Component:
        """The section with its heading: RFDS's section, closed at first when ``collapsed``.

        A closed section mounts what it holds when the user first opens it (a chart then fits the
        space it is shown in), except a table, which reads its rows at once for the count in the
        title. Its actions sit in RFDS's section header; a closed section shows them when opened
        (RFDS never puts a control inside the disclosure's summary).
        """
        import rfds
        from lex.lex_app.reflex.ui.pages.held import held_in_browser

        opened = held_in_browser("lexOpened", False) if self.collapsed else None
        content, parts = self._content(ctx, opened, headed=True)
        title: Any = say(self.title)
        if self.collapsed:
            title = self._counted(title, parts)
        extra: dict[str, Any] = {}
        heading_parts: list = []
        if self.help is not None and self.collapsed:      # a closed section's summary holds no control: beside it
            heading_parts.append(vocab.help_tip(self.title, self.help))
        if self.actions:
            at = ctx.at("actions")
            buttons = take(at, list(self.actions), (vocab.Button, vocab.Link, vocab.Menu, vocab.Reveal),
                           "A section's `actions=` holds `ui.button(...)`, `ui.link(...)`, `ui.menu(...)` and "
                           "`ui.reveal(...)`.")
            heading_parts.extend(part.build(at) for part in buttons)
        if self.hidden:                                   # shown by ui.reveal; its Close hides it again
            from lex.lex_app.reflex.ui.state import State

            anchor = section_anchor(self.title)
            heading_parts.append(rfds.button(say("Close"), intent="tertiary", size="sm",
                                             on_click=State.ui_conceal(anchor)))
        if heading_parts:
            extra["actions"] = rfds.cluster(*heading_parts, gap="2")
        if opened is not None:
            # A click on the closed section can only be on its summary: the content mounts from then on.
            extra["on_click"] = opened.set_value(True)
        if isinstance(self.title, str):                   # ui.scroll_to("<title>") brings it into view
            extra["id"] = _section_ids([*ctx.anchors, self.title])[-1]
            ctx.anchors.append(extra["id"])
        shown_section = rfds.section(content, title=title, collapsible=self.collapsed,
                                     default_open=not self.collapsed, **extra)
        if self.help is not None and not self.collapsed:  # the "?" right after the title, on its line (batch S, S15)
            help_after_title(shown_section, vocab.help_tip(self.title, self.help))
        if self.hidden:
            from lex.lex_app.reflex.ui.state import State

            anchor = section_anchor(self.title)
            ctx.asked.setdefault(HIDDEN, {}).setdefault(anchor, self.title)
            # Drawn once revealed: it scrolls itself into view then -- the reveal's update arrives before it exists.
            return rx.cond(State.ui_revealed.contains(anchor),
                           rx.fragment(shown_section, on_mount=rx.scroll_to(anchor)))
        return shown_section

    def _counted(self, title: Any, parts: list) -> Any:
        """A closed section's title, with its table's row count once the table has read its rows."""
        from lex.lex_app.reflex.ui.pages import rows_table

        held = [part for part in parts if isinstance(part, tables.Table)]
        state = rows_table._CACHE_BY_TABLE.get(held[0]) if len(held) == 1 else None
        if state is None:
            return title
        count = state.matching_rows if getattr(state, "group_by", "") else state.total_rows    # rows, not group lines
        return rx.cond(state.loaded_at != "", say("{title} ({count, number})", title=title, count=count), title)

    def _content(self, ctx: Build, opened: Any = None, headed: bool = False) -> tuple[rx.Component, list]:
        """The section's content, and its parts as built (a table may be a copy carrying ``empty=``).

        ``opened``: a client state, true once the user opened the closed section; every part but a
        table mounts only then. ``headed``: the section's title shows as its heading, so a table in it
        is named by the title for screen readers only; drawn without a heading (``ui.embed``), the
        title shows as the table's caption.
        """
        import rfds

        if any(isinstance(part, Section) for part in self.content):
            raise ctx.fail("a section inside a section.",
                           "Sections do not nest: give the page each of them, in `sections=[...]`.")
        from lex.lex_app.reflex.ui.pages.forms import Fields

        parts = take(ctx, list(self.content), (*vocab.CONTENT, tables.Table, Fields),
                     "A section holds `ui.text`, `ui.table`, `ui.message`, `ui.link`, `ui.fields` and the other "
                     "`ui.*` components, or `ui.custom_block(..., reason=\"...\")`.")
        has_table = any(isinstance(part, tables.Table) for part in parts)
        if self.empty is not None:
            if not has_table:
                raise ctx.fail("`empty=` is the sentence for a table without rows, and this section has no table.",
                               "Remove `empty=`, or put a `ui.table(...)` in the section.")
            # A table without its own sentence takes the section's: a copy, never the author's part.
            parts = [dataclasses.replace(part, empty=self.empty)
                     if isinstance(part, tables.Table) and part.empty is None else part for part in parts]
        shape = "table" if has_table and len(parts) == 1 else "rect"
        ctx = dataclasses.replace(ctx, caption=self.title, headed=headed,
                                  under_load=ctx.under_load or self.load is not None,
                                  slow_after=ctx.slow_after if self.slow_after is None else self.slow_after)
        # What its buttons' handlers said (ui.lines), at its top: under its heading and its actions.
        said = vocab.lines_for([*self.actions, *parts], parts)
        if opened is None:
            return states(ctx, self.load, rfds.stack(*_stacked(ctx, [*said, *parts])), shape, self.live), parts
        built: list = [one.build(ctx) for one in said]
        group: list = []

        def close() -> None:
            if group:
                built.append(rx.cond(opened.value, rfds.stack(*_stacked(ctx, list(group)))))
                group.clear()

        for part in parts:
            if isinstance(part, tables.Table):
                close()
                built.append(part.build(ctx))
            else:
                group.append(part)
        close()
        return states(ctx, self.load, rfds.stack(*built), shape, self.live), parts

    def _render(self, ctx: Build) -> rx.Component:
        if self.collapsed or self.actions or self.help is not None or self.hidden:
            return self.titled(ctx)
        return self._content(ctx)[0]


def section(title: Any, *content: Any, load: Any = None, empty: Any = None, visible: Any = None,
            collapsed: bool = False, actions: Any = (), slow_after: Any = None,
            help: Any = None, hidden: bool = False, live: Any = None) -> Section:  # noqa: A002 - the design's word
    """A titled part of the page. With ``load=`` it loads on its own and shows its own skeleton and failure.

    ``title`` is a sentence, or a state value (``ImportState.lines_title``, "Lines (12)") where the
    section has a heading of its own -- not on a record page or a tab, which name their sections
    with fixed words. ``actions=[ui.button(...)]`` puts buttons in the section's heading.

    ``collapsed=True`` closes it until the user opens it (in the browser, no round trip); what it
    holds is mounted when the user first opens it, so a chart fits the space it is shown in. A
    closed section that holds a table reads the rows at once and says in its title how many there
    are, "Fields read (12)". A record page's sections are always open.

    ``slow_after=`` is how many seconds its load, and its tables, read before the section says "This is taking
    longer than usual." with Try again (the page's, else 30). A load that is slow on purpose says so here.

    ``help="Only the funds you manage."`` puts a "?" in the section's heading that opens the sentence (on a
    record page or a tab, whose heading holds words only, at the top of the section).

    ``hidden=True`` keeps it off the page until a ``ui.reveal(title)`` shows it (and scrolls to it); a Close in
    its heading hides it again, and a new visit starts with it hidden. For a panel the user asks for now and then
    (corrections, history). Its title is fixed words; a record page and tabs, which list their sections, refuse it.

    The lines (``ui.lines``) its buttons' handlers said show at its top, under its heading.

    A form belongs in it as ``ui.fields([...], submit=State.handler)``. ``visible=`` follows a ``ui.find`` box
    too, on a record page as anywhere: ``FIND.searching``, or ``FIND.found_in(State.rows)`` once its table has a match.

    ``live=10`` (with ``load=``) reads the section again every 10 seconds while the person watches it -- the tab is
    visible and the section on screen -- without its skeleton and without resetting what the page holds. A
    "Pause updates" switch stops it until the next visit; a failed refresh keeps the last data and says what failed,
    with Try again. For a part that changes while it is open (a status board, counters); a table over a ``@ui.rows``
    handler takes ``live=`` itself.
    """
    if isinstance(title, str) and not title or not isinstance(title, (str, rx.Var)):
        raise TypeError(f"ui.section() takes its title first, a sentence or a state value; got {title!r}")
    if not isinstance(collapsed, bool):
        raise TypeError(f"ui.section(collapsed=) takes True or False; got {collapsed!r}. `collapsed=True` closes "
                        "the section until the user opens it.")
    if not isinstance(hidden, bool):
        raise TypeError(f"ui.section(hidden=) takes True or False; got {hidden!r}. `hidden=True` keeps the section "
                        "off the page until ui.reveal(title) shows it.")
    if hidden and not isinstance(title, str):
        raise TypeError("ui.section(hidden=True) needs a fixed title: ui.reveal(title) finds the section by it.")
    if hidden and collapsed:
        raise TypeError("ui.section(): hidden=True shows the section when it is revealed, open; leave collapsed= out.")
    from lex.lex_app.reflex.ui.pages.live import seconds_of
    from lex.lex_app.reflex.ui.pages.parts import wait_of

    seconds = seconds_of("ui.section(..., ", live)
    if seconds is not None and load is None:
        raise TypeError("ui.section(live=) reads the section's load again while it is watched; give it load=: "
                        "ui.section(\"Status\", ..., load=State.read, live=10). A table reads again with "
                        "ui.table(..., live=10).")
    return Section(title, tuple(content), load, empty, visible, collapsed, _many(actions),
                   wait_of("ui.section(...", slow_after), help, hidden, seconds)


#: An action RFDS treats as a Save: it wants a "last saved" time beside it, which a page header cannot give.
_SAVE = re.compile(r"\b(save|speichern|sichern)\b", re.IGNORECASE)


def _apart(button: rx.Component) -> rx.Component:
    """``button`` in a wrapper RFDS can tell from the primary action.

    RFDS 1.0.0 sorts a page's actions with ``action not in primary``, and Reflex components of one
    type compare equal, so a second button beside a primary one was dropped. A fragment is another
    type; RFDS reads the button's kind and intent from the wrapper.
    """
    return vocab._marked(button, rx.fragment(button))


def _rfds(ctx: Build, build: Callable[[], Any]) -> Any:
    """Call one of RFDS's floorplans; a limit of its own becomes a ``PageError`` naming the page.

    ``build`` calls RFDS and nothing else: whatever it raises is reported as RFDS's refusal.
    """
    try:
        return build()
    except (ValueError, TypeError) as wrong:
        raise ctx.fail(f"RFDS's page layout refuses this page: {wrong}",
                       "The sentence above is RFDS's own: it names the limit the page goes over.") from wrong


def without_section_nav(ctx: Build, component: Any) -> Any:
    """RFDS's object page without its "On this page" list: a record of one section has nowhere else to go, and the
    list's column (200 px beside the section from 1024 px) would only narrow the section and its tables.

    Reads how RFDS builds the page (the list is a ``nav`` of class ``rfds-object-nav`` in ``rfds-object-main``), as
    :func:`hide_tabs` does; when RFDS builds it otherwise the build stops with a sentence."""

    def classes(node: Any) -> str:
        return str(getattr(node, "class_name", "") or "").strip('"')

    def walk(node: Any) -> bool:
        children = getattr(node, "children", None)
        if not isinstance(children, list):
            return False
        for index, child in enumerate(children):
            if "rfds-object-nav" in classes(child).split():
                del children[index]
                return True
            if walk(child):
                return True
        return False

    if not walk(component):
        raise ctx.fail("RFDS's record page no longer draws its \"On this page\" list where lex.ui looks for it.",
                       "Update lex.ui's `without_section_nav` to the RFDS version in use.")
    return component


def hide_tabs(component: Any, shown: dict) -> Any:
    """``component`` (RFDS's tabs, or a page holding them) with each tab of ``shown`` drawn only while its
    state value is true: the tab's trigger and its panel, found by the tab's value. While the open tab's
    value turns false, the first tab shows instead (its panel would be gone, and nothing shown).

    RFDS's ``TabSpec`` hides a tab by a permission only; a tab shown by state (a chart tab only when the
    result has figures) is the same tab under ``rx.cond``. This reads how RFDS builds its tabs (a trigger
    marked ``data-rfds-tab-value``, a ``TabsContent`` panel, a ``TabsRoot`` holding the open tab's value);
    when RFDS builds them otherwise it stops with a sentence, never silently showing a tab.
    """
    if not shown:
        return component
    found: dict = {ident: [] for ident in shown}
    order: list = []                    # every tab's value, in the order of its trigger
    roots: list = []

    def tab_of(node: Any) -> str | None:
        attrs = getattr(node, "custom_attrs", None) or {}
        value = attrs.get("data-rfds-tab-value")
        if isinstance(value, str):
            order.append(value)
            if value in shown:
                found[value].append("trigger")
                return value
        if type(node).__name__ == "TabsContent":
            text = str(getattr(node, "value", "")).strip('"')
            if text in shown:
                found[text].append("panel")
                return text
        return None

    def walk(node: Any) -> None:
        if type(node).__name__ == "TabsRoot":
            roots.append(node)
        children = getattr(node, "children", None)
        if not isinstance(children, list):
            return
        for index, child in enumerate(children):
            ident = tab_of(child)
            if ident is not None:
                children[index] = rx.cond(shown[ident], child)
            else:
                walk(child)

    walk(component)
    wrong = {ident: parts for ident, parts in found.items() if sorted(parts) != ["panel", "trigger"]}
    if wrong or len(roots) != 1 or not order:
        raise RuntimeError(f"lex.ui: RFDS's tabs are not built as lex.ui reads them (tab parts found: {found}, "
                           f"tab roots: {len(roots)}), so a tab shown by state cannot be hidden. lex.ui must be "
                           "updated for this version of RFDS.")
    root, first = roots[0], order[0]
    value = getattr(root, "value", None)
    if isinstance(value, rx.Var):
        effective = value
        for ident, condition in shown.items():
            effective = rx.cond((value == ident) & ~condition, first, effective)
        root.value = effective
    return component


def help_after_title(component: Any, tip: Any, ident: str | None = None) -> Any:
    """A section's ``help=`` "?" right after its title, on the title's line (batch S, S15): RFDS's section puts
    anything else in its heading on a line of its own or at the far end. ``ident``: the section of a record page with
    that id. Reads how RFDS builds a section (its heading of class ``rfds-section-title``); when RFDS builds it
    otherwise the build stops with a sentence."""
    import rfds

    from lex.lex_app.reflex.ui.pages import tree

    def beside(heading: Any) -> Any:
        return rfds.cluster(heading, tip, gap="1", align="center", custom_attrs={"data-lex-titled": "true"})

    if ident is None:
        tree.replace(component, tree.has_class("rfds-section-title"), beside, what="a section's title")
        return component

    def section(node: Any) -> Any:
        tree.replace(node, tree.has_class("rfds-section-title"), beside, what="a section's title")
        return node

    tree.replace(component, lambda node: tree.attrs(node).get("data-slot") == "rfds-section"
                 and str(getattr(node, "id", "") or "").strip('"') == ident, section, what="a record's section")
    return component


#: RFDS's page title (``rfds.a11y.page_heading``: ``h1#rfds-page-title``), which names a section drawn under it.
PAGE_TITLE_ID = "rfds-page-title"


def under_page_title(component: Any, ident: str) -> Any:
    """The record's section ``ident`` without a heading of its own, named by the page's title (batch P, P6): its
    first section is named as the page ("Investors" over "Investors"), so the title says it once. The section keeps
    its name for screen readers (``aria-labelledby`` the page's h1) and its "On this page" entry, which RFDS builds
    apart. Reads how RFDS builds a section (``data-slot="rfds-section"``, its heading box ``rfds-section-heading`` in
    its header ``rfds-section-header``); when RFDS builds it otherwise the build stops with a sentence."""
    from lex.lex_app.reflex.ui.pages import tree

    def untitled(node: Any) -> Any:
        def walk(part: Any) -> bool:
            children = getattr(part, "children", None)
            if not isinstance(children, list):
                return False
            for index, child in enumerate(children):
                if "rfds-section-header" in tree.classes(child):
                    rest = [one for one in child.children if "rfds-section-heading" not in tree.classes(one)]
                    if len(rest) == len(child.children):
                        return False
                    if rest:                        # the section's own buttons stay, at the header's end
                        child.children = rest
                    else:
                        del children[index]
                    return True
                if walk(child):
                    return True
            return False

        if not walk(node):
            raise RuntimeError("lex.ui: RFDS no longer draws a section's heading where lex.ui looks for it, so lex.ui "
                               "cannot leave it to the page's title. lex.ui must be updated for this version of RFDS.")
        attrs = tree.attrs(node)
        attrs["aria-labelledby"] = PAGE_TITLE_ID
        node.custom_attrs = attrs
        return node

    tree.replace(component, lambda node: tree.attrs(node).get("data-slot") == "rfds-section"
                 and str(getattr(node, "id", "") or "").strip('"') == ident, untitled, what="a record's section")
    return component


def _same_title(one: Any, other: Any) -> bool:
    """Whether a section's title and the page's are the same words (case and spaces aside); a state value never."""
    from lex.lex_app.reflex.shell import _same_words

    return _same_words(one, other)


def _drawn(shown: Any, child: Any) -> Any:
    """A section while ``shown`` holds: a state value, or (mounted, shown) for one following a ``ui.find`` box --
    mounted while the box holds text, so its table searches, and drawn once the table has a match; with
    ``found_in(otherwise=)`` its "nothing found" line in the section's place once the table found nothing."""
    if not isinstance(shown, tuple):
        return rx.cond(shown, child)
    mounted, drawn, line = (*shown, None)[:3]
    if drawn is None:
        return rx.cond(mounted, child)
    placed = rx.el.div(child, style={"display": rx.cond(drawn, "contents", "none")})
    return rx.cond(mounted, placed if line is None else rx.fragment(placed, line))


def _entry(shown: Any) -> Any:
    """When a section's "On this page" entry shows: while the section is drawn."""
    if not isinstance(shown, tuple):
        return shown
    mounted, drawn = shown[:2]
    return mounted if drawn is None else mounted & drawn


def placed_sections(component: Any, shown: dict, actions: dict) -> Any:
    """RFDS's object page (anchor navigation) with each section of ``shown`` -- and its "On this page" entry -- drawn
    only while its state value is true, and each section of ``actions`` holding those buttons in its heading.

    RFDS's ``ObjectSection`` takes a permission only and no heading actions; this reads how RFDS builds the page (a
    ``section`` marked ``data-slot="rfds-section"`` with the section's id, its header ``rfds-section-header``, a nav
    link marked ``data-rfds-target``), as :func:`hide_tabs` does for tabs. When RFDS builds them otherwise the build
    stops with a sentence: a section is never silently shown, nor its buttons dropped.
    """
    if not shown and not actions:
        return component
    wanted = {*shown, *actions}
    found: dict = {ident: [] for ident in wanted}

    def attrs(node: Any) -> dict:
        return getattr(node, "custom_attrs", None) or {}

    def text(value: Any) -> str:
        return str(value or "").strip('"')

    def section_of(node: Any) -> str | None:
        if attrs(node).get("data-slot") == "rfds-section" and text(getattr(node, "id", "")) in wanted:
            return text(node.id)
        return None

    def entry_of(node: Any) -> str | None:              # the nav's <li> whose link targets the section
        for child in getattr(node, "children", None) or []:
            target = attrs(child).get("data-rfds-target")
            if isinstance(target, str) and target in shown:
                return target
        return None

    def walk(node: Any) -> None:
        children = getattr(node, "children", None)
        if not isinstance(children, list):
            return
        for index, child in enumerate(children):
            ident = section_of(child)
            if ident is not None:
                found[ident].append("section")
                if ident in actions:
                    header = next((one for one in child.children
                                   if attrs(one).get("data-slot") == "rfds-section-header"), None)
                    if header is not None:
                        header.children.append(rx.el.div(actions[ident], class_name="rfds-section-actions",
                                                         custom_attrs={"data-slot": "rfds-section-actions"}))
                        found[ident].append("actions")
                if ident in shown:
                    children[index] = _drawn(shown[ident], child)
                continue
            ident = entry_of(child)
            if ident is not None:
                found[ident].append("entry")
                children[index] = rx.cond(_entry(shown[ident]), child)
                continue
            walk(child)

    walk(component)
    wrong = {ident: parts for ident, parts in found.items()
             if "section" not in parts or (ident in shown and "entry" not in parts)
             or (ident in actions and "actions" not in parts)}
    if wrong:
        raise RuntimeError(f"lex.ui: RFDS's record page is not built as lex.ui reads it (section parts found: {wrong}), "
                           "so a section shown by state or with heading actions cannot be drawn. lex.ui must be "
                           "updated for this version of RFDS.")
    return component


def tab_visible(at: Build, part: "Section", first: bool) -> tuple[Any, Any]:
    """A tab's ``visible=``: (RFDS's permission string, or the state value that shows the tab)."""
    from lex.lex_app.reflex.access import permission
    from lex.lex_app.reflex.ui import guard

    if isinstance(part.visible, guard.Requirement):
        return permission(part.visible.target, part.visible.scope), None       # RFDS's tab permission
    if part.visible is None or part.visible is guard.signed_in:
        return None, None
    if isinstance(part.visible, rx.Var):
        if first:
            raise at.fail("`visible=` on the first tab is a state value, and the page opens on the first tab.",
                          "Put a tab that is always there first.")
        return None, part.visible.bool()
    raise at.fail("`visible=` on a tab takes a permission or a state value.",
                  "Write `visible=ui.read(Model)` to hide the tab from some users, or `visible=State.has_chart` to "
                  "show it only while the state says so.")


#: What a table repeated by ``ui.each`` counts as: any number of tables, more than any limit.
MANY = 10**6


def tables_in(content: Any) -> int:
    """How many tables ``content`` holds as RFDS counts them: those inside other parts too, every case of a
    ``ui.switch`` (each is on the page, shown or not), and :data:`MANY` for a table ``ui.each`` repeats. A
    ``ui.cards`` part is no data table (RFDS counts none for it)."""
    seen: set[int] = set()

    def count(part: Any) -> int:
        if isinstance(part, (list, tuple)):
            return sum(count(one) for one in part)
        if isinstance(part, tables.Table):
            from lex.lex_app.reflex.ui.pages.cards import Cards

            return 0 if isinstance(part, Cards) else 1      # RFDS counts data grids; cards draw none
        if isinstance(part, vocab.Switch):
            return sum(count(one) for one in part.cases.values())
        if isinstance(part, vocab.Each):
            try:
                made = part.render(rx.Var("lexItem", _var_type=dict))
            except Exception:  # noqa: BLE001 - not a table it can make here: counted when built
                return 0
            return MANY if count(made) else 0
        if (not dataclasses.is_dataclass(part) or isinstance(part, (type, rx.Var, rx.Component))
                or id(part) in seen):
            return 0
        seen.add(id(part))
        return sum(count(getattr(part, field.name)) for field in dataclasses.fields(part))

    return count(content)


#: Keys of a page build's ``asked``: the hidden sections built (id -> title) and the reveals built (id -> title).
HIDDEN, REVEALS = ("hidden sections",), ("reveals",)


def pairs(ctx: Build) -> None:
    """Refuse, once the page is built, a ``ui.reveal`` naming no hidden section of the page (a dead button) and a
    hidden section no ``ui.reveal`` of the page shows (never seen)."""
    from lex.lex_app.reflex.ui.pages import finds

    finds.check_followed(ctx)               # every part following a search box follows one the page shows
    hidden, reveals = ctx.asked.get(HIDDEN, {}), ctx.asked.get(REVEALS, {})
    for anchor, title in reveals.items():
        if anchor not in hidden:
            named = ", ".join(f"`{one}`" for one in hidden.values()) or "none"
            raise ctx.fail(f"`ui.reveal(\"{title}\")` names no hidden section of this page (hidden sections: "
                           f"{named}).",
                           "Give it the title of a `ui.section(title, ..., hidden=True)` on the same page, as written "
                           "there.")
    for anchor, title in hidden.items():
        if anchor not in reveals:
            raise ctx.fail(f"the hidden section `{title}` is never shown: nothing on the page reveals it.",
                           f"Add `ui.reveal(\"{title}\")` to the page's or a section's `actions=` or a `ui.menu`, "
                           f"or leave `hidden=True` out.")


def section_anchor(title: str) -> str:
    """The id of the section titled ``title`` on its page (``ui.scroll_to("Lines")`` scrolls to it)."""
    return _section_ids([title])[0]


def table_anchor(handler: Any) -> str:
    """The id of the (first) table over the ``@ui.rows`` ``handler`` on its page: ``ui.scroll_to(handler)``'s."""
    from lex.lex_app.reflex.ui.pages import rows_table

    return "table-" + slug(rows_table.handler_key(handler).replace(".", "-").replace("_", "-"))


def table_id(ctx: Build, handler: Any) -> str:
    """The id a table (or cards) over ``handler`` takes on the page being built: :func:`table_anchor`, then ``-2``,
    ``-3`` for further ones over the same handler, so each table -- and its live ticker -- is found as itself."""
    base = table_anchor(handler)
    ident, number = base, 2
    while ident in ctx.anchors:
        ident, number = f"{base}-{number}", number + 1
    ctx.anchors.append(ident)
    return ident


def _section_ids(titles: list) -> list:
    """An id for each section: an anchor in the page's address, so letter-led and unlike the others. A title with no
    letter or digit that has an ASCII form ("История") takes one from a digest of its words, never its position:
    ``ui.reveal`` and ``ui.scroll_to`` find it by its title alone."""
    ids: list = []
    for title in titles:
        base = slug(title)
        if base == "part":
            base = f"section-{digest(str(title))[:8]}"
        elif not base[0].isalpha():
            base = f"section-{base}"
        candidate, number = base, 2
        while candidate in ids:
            candidate, number = f"{base}-{number}", number + 1
        ids.append(candidate)
    return ids


def overlaid(kind: Any, overlays: Any) -> Any:
    """``kind`` with its ``overlays=`` (raw components drawn beside the page) checked and set; returns ``kind``."""
    from lex.lex_app.reflex.ui.pages import dialogs

    items = _many(overlays)
    for item in items:
        if not isinstance(item, (rx.Component, dialogs.Dialog)):
            raise TypeError(f"overlays= holds what is drawn beside the page: raw Reflex components -- a dialog "
                            f"(`rfds.dialog(...)`) with a grid or a PDF frame in it -- and the `ui.dialog(...)`s a "
                            f"handler opens with `ui.open_dialog`; got {called(item)}. A part of the page belongs in "
                            f"`sections=`.")
    kind.overlays = items
    return kind


class Kind:
    """A filled page: what `@ui.page` and `@ui.dashboard` functions return."""

    title: Any
    load: Any = None
    actions: tuple = ()
    #: Raw components drawn beside the page (``overlays=``): dialogs, never counted as the page's tables.
    overlays: tuple = ()

    def loads(self) -> tuple[list, list]:
        """(the page's load, the loads of its parts)."""
        return ([self.load] if self.load is not None else []), []

    def build(self, ctx: Build) -> rx.Component:
        """The page, and beside it the dialogs its buttons open."""
        vocab.page_built(ctx)                       # a page lex.ui knows: lines without a place there are toasts
        if not ctx.exclusive and vocab.holds_exclusive(self):   # its buttons wait while such a run goes
            ctx = dataclasses.replace(ctx, exclusive=True)
        from lex.lex_app.reflex.ui.pages import dialogs, raw

        built = self._page(ctx)
        drawn = [one for one in self.overlays if not isinstance(one, dialogs.Dialog)]
        for one in self.overlays:                   # a dialog a handler opens as its follow-up (ui.open_dialog)
            if isinstance(one, dialogs.Dialog):
                dialogs.follow_up(ctx, one)
        pairs(ctx)              # every reveal shows a hidden section, every one is revealed (before the dialogs, which
        page = with_overlays(ctx, built)            # clear what the page's parts noted)
        for one in drawn:                           # an embedded table made outside the page function
            raw.refuse_loose(ctx, one)
        return rx.fragment(page, *drawn) if drawn else page

    def _page(self, ctx: Build) -> rx.Component:
        raise NotImplementedError

    def _buttons(self, ctx: Build, lead: bool = True) -> list:
        """The page's actions as RFDS places them: one primary button (the first, unless it is dangerous or a link);
        a single action besides it as a button, two or more besides it in a menu -- RFDS's page header shows one
        button beside the primary and folds two or more into "More actions" itself.

        ``lead=False`` when the page has its primary action elsewhere (a form's submit button).
        """
        ctx = ctx.at("actions", "actions")
        for part in self.actions:
            if isinstance(part, vocab.Menu):
                part.build(ctx)                 # refused, saying to give the page its entries directly
        parts = take(ctx, list(self.actions), (vocab.Button, vocab.Link, vocab.Reveal),
                     "`actions=` holds `ui.button(...)` (or `ui.link(...)`, shown as a button), and `ui.reveal(...)`.")
        for part in parts:
            if isinstance(part.label, str) and _SAVE.search(part.label):
                raise ctx.fail(f"an action is called `{part.label}`.",
                               "RFDS shows a last-saved time beside a Save action, which a page header cannot give "
                               "yet. Name the action for what it does (`\"Apply changes\"`); saving belongs to a form.")
        first = (parts[0] if lead and parts and isinstance(parts[0], vocab.Button) and parts[0].tone != "danger"
                 else None)
        rest = [part for part in parts if part is not first]
        built: list = []
        if first is not None:
            built.append(dataclasses.replace(first, primary=True).build(ctx))     # a copy: the part is the author's
        if len(rest) == 1:
            single = rest[0]
            if first is not None and isinstance(single, vocab.Button) and single.tone == "danger":
                single = dataclasses.replace(single, quiet=True)    # beside the primary: outlined, not filled
            built.append(_apart(single.build(ctx)))
        else:
            built.extend(part.menu_entry(ctx) for part in rest)
        return built

    def _notices(self, ctx: Build, also: Any = (), working: bool = True) -> list:
        """What the page says under its header: the working line of an exclusive run (``working``), and the lines
        (``ui.lines``) its actions' handlers -- and ``also``, the form's submit -- said. Nothing on a page without."""
        said = vocab.lines_for(list(self.actions))
        for key in [runs.key_of(one) for one in also]:
            if key not in {one.key for one in said}:
                said.append(vocab.LinesOf(key))
        return [*(working_line(ctx) if working else []), *(one.build(ctx.at("lines")) for one in said)]

    def _title(self, ctx: Build) -> Any:
        title = self.title
        if title is None or (isinstance(title, str) and not title.strip()):
            raise ctx.fail("the page has no title.", "Give the kind `title=\"...\"`, or a state value.")
        try:
            return say(title)
        except NotASentence:
            raise ctx.fail(f"the page's title is {called(title)}.",
                           "Give the kind `title=\"...\"`, or a state value.") from None


@dataclasses.dataclass(eq=False)
class Record(Kind):
    title: Any
    load: Any = None
    status: Any = None
    facts: tuple = ()
    sections: tuple = ()
    tabs: bool = False
    actions: tuple = ()

    def loads(self) -> tuple[list, list]:
        parts = [s for s in self.sections if isinstance(s, Section)]     # anything else is refused when built
        return ([self.load] if self.load is not None else []), [s.load for s in parts if s.load is not None]

    def _sections(self, ctx: Build) -> list:
        """The sections as RFDS's object page takes them, each checked first."""
        import rfds
        from rfds import templates

        from lex.lex_app.reflex.access import permission
        from lex.lex_app.reflex.ui import guard

        parts = take(ctx.at("sections"), list(self.sections), (Section,), "`sections=` holds `ui.section(title, ...)`.")
        if not parts:
            raise ctx.at("sections").fail("a record page needs at least one section.",
                                          "Add `sections=[ui.section(\"Details\", ...)]`.")
        self._shown_tabs = {}                       # a tab's id -> the state value that shows it
        self._shown_sections = {}                   # anchor navigation: a section's id -> the state value showing it
        self._section_actions = {}                  # anchor navigation: a section's id -> its heading's buttons
        self._section_helps = {}                    # anchor navigation: a section's id -> its "?" (help=)
        self._untitled = None                       # the first section's id when the page's title says its name
        tabbed = self.tabs and len(parts) > 1
        for index, part in enumerate(parts):
            part.fixed(ctx.at(f"sections[{index}]"), "a record page", actions=True)
        self._at_most_tables(ctx, parts)
        titles = [part.title for part in parts]
        twice = sorted({title for title in titles if titles.count(title) > 1})
        if twice:
            raise ctx.at("sections").fail(f"two sections are both called `{twice[0]}`.",
                                          "Give each section its own title.")
        built: list = []
        for index, (part, ident) in enumerate(zip(parts, _section_ids(titles))):
            at = ctx.at(f"sections[{index}]")
            if part.collapsed:
                raise at.fail(f"the section `{part.title}` is collapsed, and a record page's sections are always open.",
                              "RFDS lists them under \"On this page\". To show one section at a time, give the "
                              "record `tabs=True`.")
            needs = None
            if tabbed:
                needs, by_state = tab_visible(at, part, index == 0)
                if by_state is not None:
                    self._shown_tabs[ident] = by_state
            elif isinstance(part.visible, guard.Requirement):
                needs = permission(part.visible.target, part.visible.scope)     # RFDS keeps the heading and says why
            elif isinstance(part.visible, rx.Var):
                self._shown_sections[ident] = part.visible.bool()   # the section and its entry, while it is true
            elif not (part.visible is None or part.visible is guard.signed_in or hasattr(part.visible,
                                                                                         "__lex_visible__")):
                raise at.fail("`visible=` on a section of a record page takes a permission or a state value.",
                              "Write `visible=ui.read(Model)` to hide the section from some users, or "
                              "`visible=OrderState.open` to show it only while the record is open.")
            content = part.body(at, help_above=tabbed)
            if part.help is not None and not tabbed:        # its "?" right after its heading (batch S, S15)
                self._section_helps[ident] = vocab.help_tip(part.title, part.help)
            if hasattr(part.visible, "__lex_visible__"):    # follows a ui.find box: its tables are built by now
                self._shown_sections[ident] = part.visible.placed(at)
            if part.actions:                        # in the section's heading; a tab is the heading: at its top
                place = at.at("actions")
                buttons = take(place, list(part.actions), (vocab.Button, vocab.Link, vocab.Menu, vocab.Reveal),
                               "A section's `actions=` holds `ui.button(...)`, `ui.link(...)`, `ui.menu(...)` and "
                               "`ui.reveal(...)`.")
                cluster = rfds.cluster(*[one.build(place) for one in buttons], gap="2")
                if tabbed:
                    content = rfds.stack(cluster, content, gap="3")
                else:
                    self._section_actions[ident] = cluster
            if index == 0 and not tabbed and part.help is None and _same_title(part.title, self.title):
                self._untitled = ident              # "Investors" under "Investors": the title says it (batch P, P6)
            built.append(_rfds(at, lambda part=part, ident=ident, content=content, needs=needs: templates.ObjectSection(
                id=ident, title_id=part.title, title_default=part.title, content=content, permission=needs)))
        return built

    @staticmethod
    def _at_most_tables(ctx: Build, parts: list) -> None:
        """RFDS's limit of tables on one record page, said in lex.ui's words, with what to do instead."""
        from rfds.templates import MAX_GRID_TABLES

        holding = [(part.title, tables_in(part.content)) for part in parts]
        count = sum(n for _, n in holding)
        if count <= MAX_GRID_TABLES:
            return
        where = ", ".join(f"`{title}`" + (" (one for each item of ui.each)" if n >= MANY else f" ({n})" if n > 1
                                          else "") for title, n in holding if n)
        many = "any number of" if count >= MANY else str(count)
        raise ctx.at("sections").fail(
            f"the page has {many} tables (in {where}), and a record page shows at most {MAX_GRID_TABLES} "
            f"-- RFDS's rule for one page, with tabs=True too.",
            "Give the further tables a page of their own -- a `@ui.page(\"/orders/[key]/invoices\")` whose "
            "tables' `where=` name this record -- and lead there from a section of this one: "
            "`ui.section(\"Invoices\", ui.link(\"All invoices\", to=order_invoices, key=OrderState.key))`.")

    def _page(self, ctx: Build) -> rx.Component:
        import rfds
        from rfds import templates

        head: list = []
        if self.status is not None:
            given = take(ctx.at("status"), self.status, (vocab.Status,), "`status=` holds one `ui.status(word, tone=)`.")
            if len(given) != 1:
                raise ctx.at("status").fail(f"got {len(given)} badges.", "`status=` holds one `ui.status(word, tone=)`.")
            (badge,) = given
            head.append(rfds.cluster(badge.build(ctx.at("status"))))      # the badge as wide as its word
        facts = take(ctx.at("facts"), list(self.facts), (vocab.Fact,), "Use `ui.fact(label, value)`.")
        if facts:
            head.append(vocab.facts(ctx.at("facts"), facts))
        head.extend(self._notices(ctx))             # an exclusive run's working line, its actions' lines
        if self.load is not None:
            ctx = dataclasses.replace(ctx, under_load=True)
        title, actions, sections = self._title(ctx), self._buttons(ctx), self._sections(ctx)   # lex's checks first
        # The header's parts, marked: when none of them shows (no status, no facts, no notice now), lex-app's
        # stylesheet drops RFDS's header slot, so no empty band stands between the title and the page (batch P).
        header = rfds.stack(*head, custom_attrs={"data-lex-head": "true"}) if head else rx.fragment()
        page = _rfds(ctx, lambda: templates.object_page(
            title=title, path=ctx.route or "/", header=header, sections=sections,
            navigation="tabs" if self.tabs and len(sections) > 1 else "anchor", actions=actions))
        page = hide_tabs(page, self._shown_tabs)
        page = placed_sections(page, self._shown_sections, self._section_actions)
        for ident, tip in self._section_helps.items():  # a section's "?" right after its title (batch S, S15)
            help_after_title(page, tip, ident)
        if self._untitled is not None:              # its first section named as the page: no heading of its own
            page = under_page_title(page, self._untitled)
        if len(sections) == 1:                      # "On this page" with one entry: no column, the section is wide
            page = without_section_nav(ctx, page)
        # In RFDS's page margins, as a form and a calculation are: the title, the facts and the sections stand off the
        # navigation and the window's edge, in line with the breadcrumbs above them.
        return states(ctx, self.load, page, "rect", page=True)


def record(*, title: Any, load: Any = None, status: Any = None, facts: Any = (), sections: Any = (),
           tabs: bool = False, actions: Any = (), overlays: Any = ()) -> Record:
    """One thing: its key facts, then its parts.

    ``title`` is a sentence or a state value. ``load=`` is the ``@ui.load`` that fills the page;
    until it has finished the page shows a skeleton. If it fails on a ``@ui.page``, the person is taken
    to the error page that says why; on a dashboard the failure shows in place. ``status=`` is one
    ``ui.status``; ``facts=`` a list of ``ui.fact``; ``sections=`` a list of ``ui.section``.

    The first of ``actions`` is the primary one, unless it is dangerous or a link. RFDS's header
    has room for one button besides the primary one: a single action besides the primary one is
    that button, and two or more go into a "More actions" menu -- so a dangerous (or link) first
    action and one more are two actions besides the primary one, both in the menu. To open a
    page from ``actions=``, use ``ui.button(label, to=page)``. ``tabs=True`` shows one section at
    a time.

    ``overlays=[...]`` are raw components drawn beside the page, outside every section: a raw dialog
    (``rfds.dialog(...)``) holding a grid or a PDF frame, opened by a ``ui.opens`` or a raw button. They are
    not part of any section, so their grids are not counted among the page's tables (RFDS allows four). A lex.ui
    table placed there with ``ui.embed`` follows the page's ``requires=``, as a section's table does.
    """
    return overlaid(Record(title, load, status, _many(facts), _many(sections), bool(tabs), _many(actions)), overlays)


@dataclasses.dataclass(eq=False)
class List(Kind):
    title: Any
    load: Any = None
    table: Any = None
    actions: tuple = ()

    def _page(self, ctx: Build) -> rx.Component:
        import rfds
        from rfds import templates

        if not isinstance(self.table, tables.Table):
            raise ctx.at("table").fail(f"got {called(self.table)}.",
                                       "`table=` holds one `ui.table(Model, columns=[...])`.")
        title, actions = self._title(ctx), self._buttons(ctx)
        # The page's title names its table; the page's heading shows it, so the table's caption does not again.
        named = dataclasses.replace(ctx.at("table"), caption=self.title, headed=True,
                                    under_load=ctx.under_load or self.load is not None, page_search=True)
        table = self.table.build(named)
        notices = self._notices(ctx)                # an exclusive run's working line, its actions' lines
        if notices:
            table = rx.fragment(*notices, table)
        page = _rfds(ctx, lambda: templates.list_report(title=title, path=ctx.route or "/", table=table, actions=actions))
        return states(ctx, self.load, page, "table", page=True)      # in RFDS's page margins, as a record


def list_(*, title: Any, load: Any = None, table: Any = None, actions: Any = (), overlays: Any = ()) -> List:
    """Finding things: a table to search, sort and open from. ``actions`` are placed as on a record page.

    ``overlays=[...]`` are raw components drawn beside the page (a raw dialog), as on ``ui.record``."""
    return overlaid(List(title, load, table, _many(actions)), overlays)
