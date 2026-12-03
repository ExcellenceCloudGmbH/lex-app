"""@ui.page and @ui.dashboard: where a page lives."""

from __future__ import annotations

import dataclasses
import os
from typing import Any, Callable

import reflex as rx

from lex.lex_app.reflex.ui.pages import kinds, links
from lex.lex_app.reflex.ui.pages.parts import Build, PageError, called


@dataclasses.dataclass
class Declared:
    fn: Callable[[], Any]
    info: links.PageInfo
    nav: str | None
    icon: str | None
    permission: str | None
    done: bool = False
    badge: Any = None                   # a count beside its entry in the navigation
    kind: Any = None                    # what the function returned when lex-app registered it
    rules: tuple = ()                   # the project's rules (``@ui.rule``) in its requires=
    requires: tuple = ()                # its requires= as written: permissions, ui.signed_in and rules
    keep: bool = False                  # a leave keeps what the page showed
    slow_after: Any = None              # seconds its loads and tables read before they say it takes long
    on_leave: Any = None                # an action run once when the tab leaves the page, before the reset


#: Route -> the page declared for it, until :func:`finalize` hands it to lex-app.
_DECLARED: dict[str, Declared] = {}
#: The app lex-app made (``create_app``), once :func:`install` ran: a page handed over by ``ui.raw_build`` checks
#: that the app added it at its own route.
_APP: Any = None

_PAGES_DIR = os.path.dirname(os.path.abspath(__file__))


def _raised_by_lex(error: BaseException) -> bool:
    """Whether ``error`` comes from a ``ui.*`` component refusing its arguments (its message says what to write)."""
    tb = error.__traceback__
    while tb is not None and tb.tb_next is not None:
        tb = tb.tb_next
    return tb is not None and os.path.dirname(os.path.abspath(tb.tb_frame.f_code.co_filename)) == _PAGES_DIR


def _kind_of(fn: Callable[..., Any], *args: Any) -> kinds.Kind:
    """What the page function returns, checked; an error of its own is given the page's name."""
    try:
        kind = fn(*args)
    except PageError:
        raise
    except (ValueError, TypeError) as wrong:
        if _raised_by_lex(wrong):
            raise PageError(f"Page `{fn.__name__}`: {wrong}") from wrong
        raise _raised(fn, wrong) from wrong
    except Exception as wrong:
        raise _raised(fn, wrong) from wrong
    if kind is None:
        raise PageError(f"Page `{fn.__name__}`: it returned nothing. Did you forget `return`?\n"
                        "Return a page kind: `ui.record(...)`, `ui.list(...)`, `ui.form(...)`.")
    if not isinstance(kind, kinds.Kind):
        raise PageError(f"Page `{fn.__name__}`: it returned {type(kind).__name__}.\n"
                        "Return a page kind: `ui.record(...)`, `ui.list(...)`, `ui.form(...)`.")
    return kind


def _raised(fn: Callable[..., Any], wrong: Exception) -> PageError:
    return PageError(f"Page `{fn.__name__}`: its function raised {type(wrong).__name__}: {wrong}\n"
                     "A page function only describes the page: it returns `ui.record(...)`, "
                     "`ui.list(...)` or `ui.form(...)` and does nothing else.")


def _named(load: Any) -> str:
    """A handler as the author wrote it: `FundState.close`, which is an `@ui.action`."""
    fn = getattr(load, "fn", None)
    if fn is None:
        return called(load)
    name = ".".join(fn.__qualname__.split(".")[-2:])
    kind = getattr(fn, "__ui_kind__", "")
    return f"`{name}`, which is an `@ui.{kind}`" if kind else f"`{name}`, which is not a lex.ui handler"


def _loads(name: str, kind: kinds.Kind) -> tuple[list, list]:
    """The kind's (page loads, part loads), each checked to be a load a page can start."""
    page_loads, part_loads = kind.loads()
    for load in (*page_loads, *part_loads):
        if getattr(getattr(load, "fn", None), "__ui_kind__", "") != "load":
            raise PageError(f"Page `{name}`: `load=` got {_named(load)}.\n"
                            "Pass a handler declared with `@ui.load`, without arguments: `load=FundState.open`. "
                            "It reads the page's values from `self.params`.")
    seen: list = []
    for load in (*page_loads, *part_loads):
        if any(load is other for other in seen):
            raise PageError(f"Page `{name}`: `{load.fn.__qualname__}` is given as a load twice.\n"
                            "A load belongs to the page or to one section.")
        seen.append(load)
    return page_loads, part_loads


def _permission(route: str, requires: Any) -> tuple[tuple[str, ...], tuple]:
    """The page's permission strings and the project's rules; both empty when any signed-in user may see it."""
    from lex.lex_app.reflex.access import permission
    from lex.lex_app.reflex.ui import guard

    try:
        items = guard.normalise(requires) or ()
    except (TypeError, ValueError) as wrong:
        raise TypeError(f"ui.page({route!r}, requires=): {wrong} Leave it out for a page any signed-in user "
                        "may see.") from None
    strings = tuple(permission(item.target, item.scope) for item in items if isinstance(item, guard.Requirement))
    return strings, guard.rules_of(items)


def page(route: str, *, nav: str | None = None, icon: str | None = None, requires: Any = None,
         params: Any = (), badge: Any = None, keep: bool = False, on_leave: Any = None,
         slow_after: Any = None) -> Callable[[Callable[[], Any]], Callable[[], Any]]:
    """Declare a page: its address, its place in the navigation, who may see it.

    ``nav`` names the page's area in the navigation (``nav="Orders"``); the page is listed there, by
    its title, after the pages declared before it. ``ui.frame(nav={...})`` gives the areas' order.
    A page with route arguments (``/orders/[key]``) is in its area -- its breadcrumbs say so -- but
    not listed: it opens from the page that leads to it. Without ``nav`` a page is reached by links
    only.

    The function returns a page kind and does nothing else: lex-app calls it when it registers
    the pages -- after the whole module is loaded, so it may name pages declared further down --
    and again when the page is built. A page that is declared wrongly stops the app from starting,
    with an error that names it.

    ``requires=`` takes what a handler's does -- a permission, ``ui.signed_in``, a project's rule
    (``@ui.rule``), or a list of them. A rule is asked on the server when the page opens: refused,
    the page shows the no-access notice with the rule's sentence and starts no load. The page's entry in
    the navigation is drawn only for users who may open it, decided on the server (permissions and rules).

    ``badge=`` is a count beside the page's entry in the navigation ("Approvals  3"): a function of the
    user, ``def waiting(user): ...``, which lex-app calls on the server when a page opens.

    When the tab opens another page, what this page showed goes back to its defaults: the fields of the states
    its parts use, so the data no longer sits in the stored state. A state the next page uses too stays, and so
    do a state declared ``class S(ui.State, keep=True)``, a ``ui.private(keep=True)`` value, the fields a load
    keeps and a running job's state (reset when the job ends). ``keep=True`` keeps all of this page's.
    ``on_leave=State.handler`` names a ``@ui.action`` without arguments that runs once on the leave, before the
    reset: to cancel something or clear a store of the project's. One taking ``to`` is given the address the tab
    went to (its path and query, as the browser reports it: decide what to keep on it, never what is allowed):
    ``def leave(self, to): if not to.startswith("/tools/import"): drop_held_entry(...)``. A reload is no leave.

    Every load and table of the page shows its skeleton; after 30 seconds "This is taking longer than
    usual." with Try again, which starts that load over; a failure in its place has Try again too.
    ``slow_after=120`` changes the wait for the whole page (a section's ``slow_after=`` for that section).

    ``visible=`` decides what is shown, never what is allowed: a value a page shows reaches the
    browser. What a user may read or change is enforced by each handler's own ``requires=`` and by
    lex-app's API, which acts as the user. What lex-app reads or runs for the page itself follows the
    page's ``requires=``: its tables read only for users it grants (their events can be sent by
    name), and a page kind whose handlers are lex-app's (``ui.calculation``) gives them the page's
    ``requires=``.
    """
    if not route.startswith("/"):
        raise ValueError(f"ui.page() routes start with '/', got {route!r}")
    if isinstance(params, str):
        raise TypeError(f"ui.page({route!r}, params=) takes a list of names: params=[{params!r}]")
    from lex.lex_app.reflex.ui import guard

    if not isinstance(keep, bool):
        raise TypeError(f"ui.page({route!r}, keep=) is True or False; got {keep!r}. keep=True keeps what the page "
                        "showed when the user leaves it.")
    _check_on_leave(route, on_leave)
    if on_leave is not None:
        from lex.lex_app.reflex.ui import leave

        leave.seen(on_leave)                        # run on a leave: shown by the page as it is declared
    from lex.lex_app.reflex.ui.pages.parts import wait_of

    slow_after = wait_of(f"ui.page({route!r}", slow_after)
    permissions, rules = _permission(route, requires)
    permission = permissions[0] if len(permissions) == 1 else (permissions or None)
    _badge(f"ui.page({route!r})", nav, badge)
    if "[" in route and (badge is not None or icon is not None):
        given = "badge=" if badge is not None else "icon="
        raise ValueError(f"ui.page({route!r}): {given} belongs to the page's entry in the navigation, and a page "
                         "with route arguments is never listed -- it opens from the page that leads to it (nav= "
                         f"only places its breadcrumbs). Put {given} on that page: @ui.page(\"/orders\", "
                         f"nav=..., {given}...).")

    def decorator(fn: Callable[[], Any]) -> Callable[[], Any]:
        known = _DECLARED.get(route)
        if known is not None and (known.fn.__module__, known.fn.__qualname__) != (fn.__module__, fn.__qualname__):
            raise ValueError(f"ui.page({route!r}): `{known.fn.__name__}` already is the page at this route; "
                             f"`{fn.__name__}` needs a route of its own.")
        fn.__ui_page__ = links.info_of(route, fn.__name__, params)
        _DECLARED[route] = Declared(fn, fn.__ui_page__, nav, icon, permission, rules=rules,
                                    requires=tuple(guard.normalise(requires) or ()), badge=badge, keep=keep,
                                    on_leave=on_leave, slow_after=slow_after)
        if nav and not fn.__ui_page__.arguments:      # a page with route arguments is in its area, not listed
            from lex.lex_app.reflex.shell import NavEntry, list_in_nav

            # Its place in the area is where it is declared, among raw pages too; its title, from the
            # kind, replaces the name when lex-app registers the page.
            list_in_nav(NavEntry(route=route, label=fn.__name__.replace("_", " ").capitalize(), section=nav,
                                 icon=icon, permission=permissions[0] if permissions else None, badge=badge))
        return fn

    return decorator


def _check_on_leave(route: str, on_leave: Any) -> None:
    """Refuse an ``on_leave=`` that is not a ``@ui.action`` lex-app can run without arguments."""
    if on_leave is None:
        return
    import inspect

    fn = getattr(on_leave, "fn", None)
    body = getattr(fn, "__ui_fn__", None)
    if getattr(fn, "__ui_kind__", "") != "action" or body is None:
        raise TypeError(f"ui.page({route!r}, on_leave=) takes a @ui.action of a state, such as "
                        f"on_leave=ToolState.cancel_draft; got {called(on_leave)}. It runs once when the user "
                        "leaves the page, before what the page showed is reset.")
    needed = [one for one in list(inspect.signature(body).parameters.values())[1:]
              if one.default is inspect.Parameter.empty and one.kind not in (one.VAR_POSITIONAL, one.VAR_KEYWORD)
              and one.name != "to"]
    if needed:
        raise TypeError(f"ui.page({route!r}, on_leave={body.__qualname__}): it takes {needed[0].name}, and a leave "
                        "gives only `to`, the address the tab went to. Read what else it needs from the state.")


def _badge(where: str, nav: Any, badge: Any) -> None:
    """Refuse a ``badge=`` without an entry to stand beside, or one that is not a count."""
    if badge is None:
        return
    if not nav:
        raise ValueError(f"{where}: badge= is a count beside the page's entry in the navigation, and it has none. "
                         "Give its area too: nav=\"Requests\".")
    from lex.lex_app.reflex.ui.pages.frame import fixed_or_of_user, of_user

    fixed_or_of_user(badge, f"{where}, badge=,")
    of_user(badge, f"{where}, badge=,")


def finalize() -> None:
    """Hand every declared page to lex-app: chrome, navigation, permission and its loads.

    Called once the project's module is loaded, before the app is compiled.
    """
    import reflex as rx

    from lex.lex_app.reflex.shell import lex_page
    from lex.lex_app.reflex.ui import handlers

    compiling = will_compile()
    for route, declared in list(_DECLARED.items()):
        if declared.done:
            continue
        name = declared.fn.__name__
        kind, ctx = _page_kind(declared, route)
        declared.kind = kind
        title = kind.title
        listed = declared.nav if not declared.info.arguments else None
        if listed and not isinstance(title, str):
            raise PageError(f"Page `{name}`: a page listed in the navigation needs a fixed title.\n"
                            "Give the kind `title=\"...\"`, or leave `nav=` out.")
        # Built first: every slot checked now (a wrong page stops the start), and what is bound to the page
        # when it is built -- its requires= on lex-app's own handlers -- is there before its loads are read.
        # That build is the page the app compiles first: a page function runs once per start, as a raw
        # Reflex page's does (half the work, and page code that registers something for the process -
        # RFDS's hotkeys - is not run twice). A later compile in the same process builds it again.
        first = [_build(kind, ctx)]
        required, optional = _loads(name, kind)
        from lex.lex_app.reflex.ui import leave

        # What the page uses, from what was just built: a leave resets it (leave.py).
        leave.learn(route, first[0], kind, keep=declared.keep, on_leave=declared.on_leave)
        if not compiling:
            first.clear()                 # a backend never compiles it: the tree is not kept for nothing

        def body(fn: Callable[[], Any] = declared.fn, route: str = route, declared: Declared = declared,
                 first: list = first) -> rx.Component:
            if first:
                return first.pop()
            again, at = _page_kind(declared, route)
            return _build(again, at)

        body.__name__ = name
        body.__qualname__ = declared.fn.__qualname__
        lex_page(route, title=title if isinstance(title, str) else name.replace("_", " ").capitalize(),
                 nav=listed, icon=declared.icon, requires=declared.permission, _rules=declared.rules,
                 _badge=declared.badge)(body)
        handlers.register_page(route, required, optional, declared.permission or "", declared.rules, title)
        declared.done = True
    from lex.lex_app.reflex.shell import check_area, check_nav

    check_nav({route: declared.fn.__name__ for route, declared in _DECLARED.items()})
    for route, declared in _DECLARED.items():
        if declared.nav and declared.info.arguments:
            check_area(route, declared.nav, declared.fn.__name__)
    _place_pages()


def _page_kind(declared: Declared, route: str) -> tuple[Any, Build]:
    """The page at ``route``'s kind, from its function, and the build it is built in: what an earlier build of it
    recorded (its steps, the places of the handlers it held, its dialogs) is forgotten first -- before the function
    runs, since its raw parts register their dialogs as it runs (``ui.opens``, ``ui.asks``) -- so a page compiled
    again in the same process records only what it holds."""
    from lex.lex_app.reflex.ui.pages import raw

    forget_built(route)
    ctx = _built(declared, route)
    with raw.building(ctx):
        kind = _kind_of(declared.fn)
    return kind, ctx


def _build(kind: Any, ctx: Build) -> Any:
    """``kind`` built in ``ctx``, as its page's raw build: a raw part the build itself makes (``ui.each``'s function, a
    ``ui.switch`` case) may use ``ui.opens`` and ``ui.asks``, as one the page function made does."""
    from lex.lex_app.reflex.ui.pages import raw

    with raw.building(ctx):
        return kind.build(ctx)


def forget_built(where: str) -> None:
    """The page at the route ``where``, or the part ``part:<name>`` (the project's ``main()`` dashboard), is about
    to be built (again): what its last build recorded -- its steps, the places of the handlers it held, its dialogs,
    confirmations and live forms -- goes, so the new build records only what it holds now."""
    from lex.lex_app.reflex.ui import forms as rules
    from lex.lex_app.reflex.ui import picks, table_actions
    from lex.lex_app.reflex.ui.pages import dialogs, finds, steps
    from lex.lex_app.reflex.ui.pages import forms as page_forms

    steps.forget(where)
    finds.forget(where)                             # its query= boxes
    table_actions.forget(where)
    picks.forget(where)                             # its keyed lists' handlers
    dialogs.forget(where)
    page_forms.forget(where)
    rules.forget_built(where)                       # its live forms


def _built(declared: Declared, route: str) -> Build:
    """Where the page at ``route`` is built: its name, its requirements, its loads' wait."""
    extra = {} if declared.slow_after is None else {"slow_after": declared.slow_after}
    return Build(page=declared.fn.__name__, route=route, requires=declared.requires, **extra)


def leads_to(kind: Any) -> tuple[list, list]:
    """The pages ``kind`` leads to: (those a table opens, those a button or link leads to)."""
    from lex.lex_app.reflex.ui.pages import tables, vocab

    opens: list = []
    led: list = []
    seen: set[int] = set()

    def walk(part: Any) -> None:
        if isinstance(part, (list, tuple)):
            for one in part:
                walk(one)
            return
        if (not dataclasses.is_dataclass(part) or isinstance(part, (type, rx.Var, rx.Component))
                or id(part) in seen):
            return
        seen.add(id(part))
        if isinstance(part, tables.Table) and links.page_info(part.open) is not None:
            opens.append(part.open)
        if isinstance(part, (vocab.Button, vocab.Link)) and links.page_info(part.to) is not None:
            led.append(part.to)
        for field in dataclasses.fields(part):
            walk(getattr(part, field.name))

    walk(kind)
    return opens, led


def _route_parent(route: str, listed: list) -> Any:
    """The listed page whose route this one's extends (``/portfolio`` for ``/portfolio/[key]``), the longest such
    route; ``None`` when none does. A record opened from a list by the address its rows carry (``open="page"``,
    ``ui.cards(open=)``) is reached from no part lex.ui can see while it builds: its address says where it sits
    (batch S, S6)."""
    found = [d for d in listed if d.info.route not in ("", "/") and route.startswith(d.info.route.rstrip("/") + "/")]
    return max(found, key=lambda d: len(d.info.route), default=None)


def _place_pages() -> None:
    """Where each declared page sits, for its breadcrumbs: a listed page in its area; any other page
    under the first listed page whose table opens it, else whose button or link leads to it."""
    from lex.lex_app.reflex.shell import Place, set_place

    listed = [d for d in _DECLARED.values() if d.nav and not d.info.arguments and d.kind is not None]
    led = {id(d): leads_to(d.kind) for d in listed}
    for route, declared in _DECLARED.items():
        if declared.kind is None:
            continue
        title = declared.kind.title
        view = declared.kind.view_crumb() if hasattr(declared.kind, "view_crumb") else None
        if any(d is declared for d in listed):
            set_place(route, Place(declared.nav, title, view=view))
            continue
        parent = (next((d for d in listed if any(t is declared.fn for t in led[id(d)][0])), None)
                  or next((d for d in listed if any(t is declared.fn for t in led[id(d)][1])), None)
                  or _route_parent(route, listed))
        area = declared.nav or (parent.nav if parent is not None else None)
        if area:
            set_place(route, Place(area, title, parent.info.route if parent else None,
                                   parent.kind.title if parent else None, view=view))


def install(app: Any) -> None:
    """lex.ui's part of lex-app's app (``create_app``): the declared ``@ui.page`` pages, the page a
    failed load goes to (``/ui-error``), the clock that ends abandoned jobs (once), and the route check.

    Called by ``create_app`` once the project's module is loaded; a project does not call it. It also learns
    everything else lex-app builds (:func:`learn_all`), in every process.
    """
    import rfds

    from lex.lex_app.reflex import shell
    from lex.lex_app.reflex.access import LexAccessState
    from lex.lex_app.reflex.ui import runs
    from lex.lex_app.reflex.ui.state import ERROR_ROUTE, check_app_routes, error_page, error_title

    global _APP
    _APP = app
    rfds.toast  # noqa: B018 - defines states on first use; imported mid-event they would register too late
    if not getattr(app, "_lex_ui_installed", False):
        app.register_lifespan_task(runs.heartbeat)
        _learn_when_served(app)
        app._lex_ui_installed = True
    finalize()                                     # the project's @ui.page pages
    learn_all(app_pages=False)                     # raw pages, main(), the hooks, the header: every process
    shell.decide_titles()                          # the raw pages' tabs, by the frame as it is now
    app.add_page(error_page, route=ERROR_ROUTE, title=error_title(), on_load=[LexAccessState.load])
    check_app_routes(app)


def learn_all(app_pages: bool = True) -> None:
    """Learn everything lex-app builds, in this process, now: what each build guards (a dialog's check, a
    confirmation's ticks), gates by a step, hands to a table, and the dialogs its buttons open.

    A production backend never compiles the pages: it evaluates only the routes the compile marked as stateful -- often
    not ``/``. So nothing waits for Reflex to build a page: as the app starts (:func:`install`), when the server makes
    the app (``app()``, after the project's module added its pages) and again on a tab's reconnect, lex-app builds
    each raw ``lex_page`` and ``ui.raw_build`` page, the project's ``main()``, every model's dashboard hook, the
    frame's header and every page of the app's own (``app.add_page(fn)``, ``@rx.page``) -- each once per process
    (``@ui.page`` pages are built by :func:`finalize`). One that cannot be built does not stop the start: it is
    logged, and fails closed -- the handlers it had guarded, gated or handed to a table run nowhere in this process
    (``leave.unlearned``), nor does any lex.ui action or job no completed build has shown (``leave.unstarted``).
    Building them reads no database of lex-app's: it runs the project's page functions, as the compile does.
    ``app_pages=False`` (:func:`install`) leaves the app's own pages for when the server makes the app: they are
    complete only then, and their functions may declare what the route check at the start would see too early.
    """
    from lex.lex_app.reflex import dashboards, shell
    from lex.lex_app.reflex.ui import leave
    from lex.lex_app.reflex.ui.pages import frame

    leave.learn_all_raw()                          # raw lex_page and ui.raw_build pages
    try:
        structure = dashboards.load_structure()    # imported already by create_app: no second import
    except Exception:  # noqa: BLE001 - create_app has raised on it already; learn what can be learned
        structure = None
    dashboards.learn_dashboards(structure)         # main() and every model's dashboard hook
    # The header as ui.frame() configured it (its id: a frame holds lists, so it has no hash).
    leave.learn_part(("frame", id(frame._FRAME)), "The frame's header (ui.frame(actions=))", shell.header_actions)
    if app_pages:
        _learn_app_pages()                         # the app's own pages: app.add_page, @rx.page


def _learn_app_pages() -> None:
    """Build, once each, every page the app holds that lex-app does not build itself -- a page added with
    ``app.add_page(fn)`` or ``@rx.page`` -- as Reflex evaluates it: what a ``ui.embed`` in it guards (a confirmation's
    ticks, a dialog declared in the function) and hands to a table is known in this process too. A page Reflex has
    evaluated here already is known; one that cannot be built is logged and fails closed (``leave.learn_part``)."""
    from lex.lex_app.reflex.ui import leave

    pages = getattr(_APP, "_unevaluated_pages", None)
    if not isinstance(pages, dict):
        return
    opens_raw_pages(_APP)
    evaluated = set(getattr(_APP, "_evaluated_pages", ()) or ())
    for route, unevaluated in list(pages.items()):
        fn = getattr(unevaluated, "component", None)
        if route in evaluated or not callable(fn) or getattr(fn, "__lex_built__", False):
            continue
        name = f"The page /{str(route).strip('/')} ({getattr(fn, '__name__', 'page')})"
        leave.learn_part(("page", str(route), fn), name, fn)


def opens_raw_pages(app: Any) -> None:
    """Every page the app holds sends lex-app's opener (``ui.State.ui_open(route)``) when it opens, in the backend's
    load events: a page added with ``app.add_page`` or ``@rx.page`` that does not send it already gets it last, so a
    tab leaving a lex.ui page for it is a leave -- that page's ``on_leave=`` runs, and what it showed is reset once the tab
    opens a page lex.ui knows (``leave.on_open``). The page's code is unchanged and nothing is compiled again: Reflex asks the backend for a page's
    load events each time it opens. lex-app's own pages (the error page, signing out, not found) are left as they
    are: /logout signs out, and no page's on_leave runs beside it."""
    from lex.lex_app.reflex.ui.state import ERROR_ROUTE, State

    events = getattr(app, "_load_events", None)
    pages = getattr(app, "_unevaluated_pages", None)
    if not isinstance(events, dict) or not isinstance(pages, dict):
        return
    error = ERROR_ROUTE.strip("/")
    for route, unevaluated in list(pages.items()):
        key = str(route)
        if key.strip("/") in (error, "404") or key.startswith("_"):
            continue
        fn = getattr(unevaluated, "component", None)
        if getattr(fn, "__lex_own_page__", False):
            # lex-app's own pages (signing out, not found), marked where they are defined -- never a project's page,
            # ui.raw_build's wrapper included: left as lex-app made them
            continue
        given = list(events.get(route) or [])
        if any(getattr(getattr(getattr(one, "handler", one), "fn", None), "__name__", "") == "ui_open"
               for one in given):
            continue
        address = "/" if key in ("index", "", "/") else "/" + key.strip("/")
        events[route] = [*given, State.ui_open(address)]


def _learn_when_served(app: Any) -> None:
    """Learn again when the server makes the app (``app()``, in every worker, after the project's module has added its
    pages and before the first request): the pages added after ``create_app`` are known before anyone opens them.
    Reflex calls each of ``app.api_transformer`` then; this one changes nothing and learns."""
    if not hasattr(app, "api_transformer"):
        return

    def learn_then_serve(asgi: Any) -> Any:
        learn_off_loop()
        return asgi

    given = app.api_transformer
    given = [] if given is None else list(given) if isinstance(given, (list, tuple)) else [given]
    # After the first (RFDS's routes stay mounted first) and before the sign-in layer (outermost, last): it only learns.
    app.api_transformer = [*given[:1], learn_then_serve, *given[1:]]


#: Whether this process learned the app's own pages once it was complete: when the server made the app, or at the
#: first event (:func:`ensure_learned`).
_SERVED = False
_SERVING: Any = None        # the lock the first events share while one of them learns


def _learn_closing() -> None:
    """:func:`learn_all` on this thread, then its database connections closed (a worker thread's own)."""
    try:
        learn_all()
    finally:
        from django.db import connections

        connections.close_all()


def learn_off_loop() -> None:
    """:func:`learn_all`, never on an event loop's thread: a page function may read the database, which Django refuses
    there (uvicorn makes the app inside its running loop). Waits for it; the app is served only then."""
    import asyncio

    global _SERVED
    try:
        asyncio.get_running_loop()
    except RuntimeError:                           # no loop here (granian, gunicorn --preload): this thread will do
        learn_all()
    else:
        import concurrent.futures
        import contextvars

        context = contextvars.copy_context()
        with concurrent.futures.ThreadPoolExecutor(1, thread_name_prefix="lex-ui-learn") as pool:
            pool.submit(context.run, _learn_closing).result()
    _SERVED = True


async def ensure_learned() -> None:
    """The first event of a process learns the app's own pages when the server did not (a project that replaced
    ``app.api_transformer``): on Django's thread for synchronous work, off the event loop; once."""
    global _SERVED, _SERVING
    if _SERVED:
        return
    import asyncio

    from lex.lex_app.reflex.django_orm import run_orm

    if _SERVING is None:
        _SERVING = asyncio.Lock()
    async with _SERVING:
        if not _SERVED:
            await run_orm(learn_all)
            _SERVED = True


async def learn_again() -> None:
    """A tab's reconnect: anything added since, learned off the event loop (:func:`learn_all`, each part once)."""
    from lex.lex_app.reflex.django_orm import run_orm

    await run_orm(learn_all)


def will_compile() -> bool:
    """Whether this process will compile the app's pages: not a backend (``REFLEX_SKIP_COMPILE``, or the dev
    backend's ``nocompile`` marker). A build kept for the compile is dropped where none comes."""
    try:
        from reflex.utils import prerequisites
        from reflex_base import constants
        from reflex_base.environment import environment

        if environment.REFLEX_SKIP_COMPILE.get():
            return False
        return not (prerequisites.get_web_dir() / constants.NOCOMPILE_FILE).exists()
    except Exception:  # noqa: BLE001 - unknown: keep it, as before
        return True


def embed(part: Any, *, name: str = "embedded") -> Any:
    """Any one lex.ui part as a Reflex component, for a page that is not (yet) written with ``@ui.page``.

    For moving a project a part at a time: ``ui.embed(ui.table(State.rows, columns=[...]))``,
    ``ui.embed(ui.stats([...]))``, ``ui.embed(ui.button("Send", State.send, confirm="Send it?"))``,
    ``ui.embed(ui.form(...))`` sit in a page built with raw Reflex and RFDS. Every part is taken -- buttons and
    menus, sections, tables and cards, stats, messages, notes, outcomes, queue tables, exports, steps -- and a
    ``ui.form``; the other page kinds belong on a ``@ui.page`` or a ``@ui.dashboard``. What the part needs is placed
    inside the embed: the dialogs its buttons open, and the working line while an ``exclusive=True`` handler of it
    runs. Its loads and its rows start when it appears.

    In a raw ``lex_page`` (or a ``@ui.page``'s custom block) the embed knows the page's address: its handlers'
    ``ui.lines`` show where it has a place for them (a section's top), and ``ui.steps`` keep the open step in the
    address. Elsewhere its lines are toasts and steps are refused. On a ``@ui.page`` (a custom block, the page's
    ``overlays=``) it also takes the page's ``requires=``: its tables read only for users the page grants, as a
    section's table does. ``name`` names it in an error and is a table's
    caption, shown above it; give every embed of a page its own. Without ``name`` a table shows no caption: it is
    named for screen readers by its model or its ``@ui.rows`` handler, and the raw page's own heading says what it
    is. A ``ui.dialog`` is opened from a raw component with ``ui.opens(DIALOG, ...)``, not embedded. Call it inside
    the page function: a table embedded at module level knows no page's ``requires=``, and a ``@ui.page`` with
    ``requires=`` refuses to show it.
    """
    from lex.lex_app.reflex.ui.pages import dialogs, raw
    from lex.lex_app.reflex.ui.pages.forms import Form
    from lex.lex_app.reflex.ui.pages.parts import Part, with_overlays
    from lex.lex_app.reflex.ui.pages.vocab import holds_exclusive

    if isinstance(part, dialogs.Dialog):
        raise TypeError("ui.embed() takes a part a page shows; a ui.dialog opens from one: a lex.ui button "
                        "(`ui.embed(ui.button(\"Edit\", opens=EDIT))`) or a raw component "
                        "(`rfds.button(\"Edit\", on_click=ui.opens(EDIT))`).")
    if isinstance(part, kinds.Kind) and not isinstance(part, Form):
        raise TypeError("ui.embed() takes one part such as ui.table(...), ui.section(...) or a ui.form(...); a whole "
                        "page kind goes on a @ui.page or a @ui.dashboard (ui.record, ui.list, ui.calculation).")
    if not isinstance(part, (Part, Form)):
        raise TypeError(f"ui.embed() takes a lex.ui part such as ui.table(...); got {called(part)}")
    caption = "" if name == "embedded" else str(name)       # a table's caption: the name it is given
    outer = raw.current()           # the page it is built in: its tables read only for users that page grants
    ctx = Build(page=str(name), mounts=True, caption=caption, exclusive=holds_exclusive(part), address=raw.address(),
                requires=outer.requires if outer is not None else None)
    built = part.build(ctx)
    if ctx.exclusive and not isinstance(part, Form):         # a form says it under its own header
        built = rx.fragment(*kinds.working_line(ctx), built)
    done = with_overlays(ctx, built)
    if outer is None and _holds_table(part):    # made outside any page: a @ui.page with requires= refuses it
        raw.loose(done)
    return done


def _holds_table(part: Any) -> bool:
    """Whether the lex.ui ``part`` holds a table (or cards), anywhere inside it."""
    from lex.lex_app.reflex.ui.pages import tables

    stack, seen = [part], set()
    while stack:
        one = stack.pop()
        if isinstance(one, (list, tuple)):
            stack.extend(one)
            continue
        if isinstance(one, tables.Table):
            return True
        if not dataclasses.is_dataclass(one) or isinstance(one, type) or id(one) in seen:
            continue
        seen.add(id(one))
        stack.extend(getattr(one, field.name) for field in dataclasses.fields(one))
    return False


def raw_build(fn: Callable[[], Any], *, route: str) -> Callable[[], Any]:
    """A raw page registered by hand, built as lex-app builds a raw ``lex_page``, so ``ui.asks`` and ``ui.opens`` work.

    ``app.add_page(fn, route="/tools")`` is Reflex's own: lex-app does not build ``fn``, and a ``ui.asks`` or
    ``ui.opens`` in it has no page to place its dialog on. Hand ``add_page`` the page through this instead, and
    ``fn`` stays as it was::

        app.add_page(ui.raw_build(tools_page, route="/tools"), route="/tools")

    lex-app runs ``fn`` under a raw build -- the dialogs its ``ui.asks`` / ``ui.opens`` make are placed after what it
    returns -- every time the page is built, and learns the page at once, in every process (what it guards, gates or
    hands to a table): a production server never builds it, and ``app`` exists only once the app has started. A page
    that cannot be built is logged, and what it guarded runs nowhere. The page's access, chrome and navigation stay
    yours: only the building is lex-app's. ``route=`` is ``add_page``'s route: a page added at another one is refused
    when the app compiles it. Give it lex.ui's visit too, as a ``lex_page`` has it -- a new visit drops what the last
    page showed, and its lines and steps find their place: ``on_load=ui.State.ui_open("/tools")``.
    A page that is not hand-registered is a ``@ui.page`` with a ``ui.custom_block`` or a ``lex_page``.
    """
    if not callable(fn):
        raise TypeError(f"ui.raw_build() takes the page function, then route=: "
                        f"`app.add_page(ui.raw_build(tools_page, route=\"/tools\"), route=\"/tools\")`; got {fn!r}")
    if not (isinstance(route, str) and route.startswith("/")):
        raise ValueError(f"ui.raw_build(route=) is the page's route, starting with '/', as add_page's; got {route!r}")
    from lex.lex_app.reflex.ui import handlers, leave
    from lex.lex_app.reflex.ui.pages import raw
    from lex.lex_app.reflex.ui.state import check_route

    check_route(route)              # a route argument named like a ui.State helper would hide it

    def page() -> Any:
        _added_at(page, route)
        body = raw.page_body(fn, route)
        leave.learn_raw(route, body)            # a state it shares with a lex.ui page is kept on a leave
        return body

    page.__name__ = getattr(fn, "__name__", "page")
    page.__qualname__ = getattr(fn, "__qualname__", page.__name__)
    page.__doc__ = getattr(fn, "__doc__", None)
    page.__lex_built__ = True                   # learned here, not as an app page
    if handlers.page_of(route) is None:         # ui_open's visit for it: no loads, no requirements of lex-app's
        handlers.register_page(route, [], [], "")
    leave.raw_page(route, lambda: raw.page_body(fn, route))
    leave.page(route, starting=True)            # learned now, in every process: nothing else builds it there
    return page


def _added_at(page: Any, route: str) -> None:
    """Refuse a ``ui.raw_build`` page that lex-app's app added at another route than its own: it would be learned (and
    its lines and steps placed) under the wrong one."""
    pages = getattr(_APP, "_unevaluated_pages", None)
    if not isinstance(pages, dict):
        return
    from reflex_base.utils.format import format_route

    # Reflex keys its pages by the route without its slashes ("tools"; "/" is "index"): both sides compared so.
    at = sorted(str(key) for key, one in pages.items() if getattr(one, "component", None) is page)
    if at and format_route(route) not in {format_route(one) for one in at}:
        shown = "/" if at[0] == "index" else "/" + at[0].strip("/")
        raise ValueError(f"ui.raw_build(route={route!r}) is added with app.add_page(..., route={shown!r}): give both "
                         f"the same route, `app.add_page(ui.raw_build({page.__name__}, route={shown!r}), "
                         f"route={shown!r})`.")


def dashboard(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Mark a page that is not a route: the project's ``main()``, or a model's dashboard hook.

    On a model the hook is a class method; ``@classmethod`` goes above ``@ui.dashboard``. A
    dashboard has no opener, so its loads start when their part of the page mounts, and each
    clears its state's fields as it starts: the loads of one dashboard each fill a state of their
    own.
    """

    def built(*args: Any) -> Any:
        from lex.lex_app.reflex.ui.pages import raw

        if not args:          # main() built again: what its last build recorded goes. A model's hook may share
            forget_built(f"part:{fn.__name__}")     # its name with another model's, and a ui.embed's name another
                                                    # embed's (each raw page may use one): they forget nothing.
        ctx = Build(page=fn.__name__, mounts=True)
        with raw.building(ctx):                     # its raw parts' dialogs (ui.opens, ui.asks) go beside it
            kind = _kind_of(fn, *args)
        component = _build(kind, ctx)
        page_loads, part_loads = _loads(fn.__name__, kind)
        owners: dict[str, str] = {}
        for load in (*page_loads, *part_loads):
            state, _, handler = load.fn.__qualname__.rpartition(".")
            short = state.rpartition(".")[2]
            if state in owners:
                raise PageError(f"Page `{fn.__name__}`: `{short}.{owners[state]}` and `{short}.{handler}` both load "
                                f"into `{short}`.\nOn a dashboard each load clears its state when its part of the "
                                "page appears, so one would clear what the other read. Give each load a state of "
                                "its own, or read everything in one load.")
            owners[state] = handler
        return component

    built.__name__ = fn.__name__
    built.__qualname__ = fn.__qualname__
    built.__doc__ = fn.__doc__
    built.__ui_dashboard__ = fn
    return built
