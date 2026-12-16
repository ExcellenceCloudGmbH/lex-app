"""``ui.State``: the base class of every page state."""

from __future__ import annotations

import secrets
from typing import Any

import reflex as rx

from lex.lex_app.reflex.ui import context
from lex.lex_app.reflex.ui.context import RESERVED
from lex.lex_app.reflex.ui.workspace import reach as _reach_workspace

#: The page a failed required load sends the browser to.
ERROR_ROUTE = "/ui-error"
#: What a guarded handler says when started without the key its dialog arms (``ui.dialog(check=)``, ``ui.confirm``).
DIALOG_STALE = ("lex.ui.dialog.stale", "This dialog is no longer current. Open it again.")
#: A dialog sent while what it reaches is still being read (``ui.dialog(load=)``, G71).
DIALOG_READING = ("lex.ui.dialog.reading", "Still checking.")
DIALOG_RUNNING = ("lex.ui.dialog.running", "{words} is running. Send it again when it has finished.")

#: The shortest time between two decisions of the frame for one tab and user, in seconds: the frame's
#: decision runs the project's rules and functions on the shared ``interactive`` pool, and its event can
#: be sent in a loop. A page opened sooner keeps the answers just decided (they are the same user's).
FRAME_INTERVAL = 1.0
#: (tab, user) -> when its last decision ended; the (tab, user)s whose decision is running now.
_FRAME_DECIDED: dict[tuple[str, str], float] = {}
_FRAME_DECIDING: set[tuple[str, str]] = set()


def _frame_turn(key: tuple[str, str]) -> bool:
    """Whether the frame may be decided now for ``key`` (tab, user): none running, none just ended."""
    import time

    now = time.monotonic()
    for old in [one for one, ended in _FRAME_DECIDED.items() if now - ended > FRAME_INTERVAL]:
        _FRAME_DECIDED.pop(old, None)                 # kept only while it still counts
    if key in _FRAME_DECIDING or key in _FRAME_DECIDED:
        return False
    _FRAME_DECIDING.add(key)
    return True


def _frame_done(key: tuple[str, str]) -> None:
    import time

    _FRAME_DECIDING.discard(key)
    _FRAME_DECIDED[key] = time.monotonic()


def check_route(route: str) -> None:
    """Refuse a route whose dynamic argument is named like a ``ui.State`` helper (``ValueError``)."""
    from reflex.route import get_route_args

    for name in sorted(set(get_route_args(route)) & set(RESERVED)):
        raise ValueError(
            f"route {route!r}: the dynamic argument [{name}] has the name of the ui.State helper "
            f"self.{name}. Reflex makes a route argument a field of every state, which hides the helper "
            f"in every handler. Rename the argument, e.g. [{name}_id]."
        )


def check_route_fields(routes: list[str]) -> None:
    """Refuse a route whose dynamic argument has the name of a state's field (``ValueError``).

    Reflex makes every dynamic route argument a computed var of its root state, and refuses to add
    the page while any state -- a ``ui.State`` or a plain Reflex one -- has a field or a computed
    var of that name (``BaseState._check_overwritten_dynamic_args``). It finds out only when it
    adds the pages declared with a decorator, which is when it builds the frontend: this finds the
    same collisions at start-up, among the states defined by then -- the states of the tables of
    every ``@ui.page`` included, since ``ui.install`` builds those pages first (a ``ui.embed`` in a
    raw Reflex page is built only when Reflex compiles the page: Reflex finds those). A backend field
    (``_name``) or an event handler of that name is not refused by Reflex, nor here. The sentence
    says to rename the route argument, and the field only when it is the project's own.
    """
    from reflex.route import get_route_args
    from reflex.state import DynamicRouteVar
    from reflex.state import State as Root

    def every(cls: Any) -> list:
        found = [cls]
        for sub in sorted(cls.get_substates(), key=lambda one: one.get_full_name()):
            found += every(sub)
        return found

    states = every(Root)
    for route in routes:
        for name in get_route_args(route):
            for cls in states:
                computed = cls.computed_vars.get(name)
                if name in cls.base_vars or (computed is not None and not isinstance(computed, DynamicRouteVar)):
                    what = "field" if name in cls.base_vars else "computed var"
                    shown = '/' + route.lstrip('/')
                    instead = f"Rename the route argument, e.g. {shown.replace(f'[{name}]', f'[{name}_key]')}"
                    whose = _maker(cls.__module__)
                    instead += (f". {cls.__name__} belongs to {whose} (a table's or a component's own state), and "
                                f"its fields keep their names." if whose else f", or the field, e.g. {name}_value.")
                    raise ValueError(
                        f"route {shown!r}: its dynamic argument [{name}] has the name of the "
                        f"{what} {cls.__name__}.{name} (in {cls.__module__}). Reflex makes a route argument a value "
                        f"of every state, and does not build the app's pages while a state has a field of that "
                        f"name. {instead}"
                    )


def _maker(module: str) -> str:
    """Who wrote a state of ``module`` when it is not the project: lex-app, RFDS or Reflex ('' for the project)."""
    for prefix, name in (("lex.lex_app.", "lex-app"), ("rfds", "RFDS"), ("reflex", "Reflex")):
        if module == prefix.rstrip(".") or module.startswith(prefix):
            return name
    return ""


def check_app_routes(app: Any) -> None:
    """Refuse an app that has a page route with a dynamic argument named like a ``ui.State`` helper,
    or like a field of any state.

    ``create_app`` calls it once the project's pages are registered: it sees the pages added to
    the app and those declared with ``@rx.page`` or ``@lex_page`` that the app adds when it compiles.
    """
    from reflex_base.registry import RegistrationContext

    routes = list(getattr(app, "_unevaluated_pages", {}) or {})
    routes += [kwargs["route"] for _, kwargs in RegistrationContext.ensure_context().decorated_pages
               if kwargs.get("route")]
    for route in routes:
        check_route(route)
    check_route_fields(routes)          # Reflex would refuse them only when it builds the frontend
    from lex.lex_app.reflex.ui.pages import links

    links.check_reflex_pages(routes)   # a link to a raw page leads to a page the app has


def _progress(state: Any) -> Any:
    """``self.progress``: report a running job's progress (see :func:`handlers.reporter`)."""
    from lex.lex_app.reflex.ui import handlers

    return handlers.reporter(state)


async def _page_permitted(state: Any, requires: Any) -> bool:
    """Whether the signed-in user holds the page's permission strings ('' or () = no requirement).

    The same source as the frame's decision and every handler's ``requires=``: Keycloak's grants for the
    user's token (``Session.permissions``, fetched once per token -- the fetch ``LexAccessState.load``
    made for this page). A failure to read them refuses the page.
    """
    needed = (requires,) if isinstance(requires, str) else tuple(requires or ())
    needed = tuple(one for one in needed if one)
    if not needed:
        return True
    from lex.lex_app.reflex.access import permission_strings

    try:
        held = permission_strings(await (await context.resolve(state)).permissions())
    except Exception:  # noqa: BLE001 - refused, and logged
        from lex.lex_app.reflex.ui import handlers

        handlers.logger.exception("lex.ui: the permissions for page %s could not be read; it is refused",
                                  getattr(state, "_ui_page", ""))
        return False
    return all(one in held for one in needed)


async def _page_refusal(state: Any, rules: tuple) -> str | None:
    """The page's rules asked for this user and page: ``None`` granted, else the refusal's sentence.

    A rule that raises refuses with lex-app's sentence, and is logged: the page never opens by accident.
    """
    from lex.lex_app.reflex.ui import handlers

    try:
        return await handlers.rule_refusal(await context.resolve(state), rules)
    except Exception:  # noqa: BLE001 - refused, and logged
        handlers.logger.exception("lex.ui: a rule of page %s failed; the page is refused", state._ui_page)
        return ""



def _guarded_call(handler: Any, held: Any) -> str:
    """The call the one-time key of a dialog's guarded ``handler`` is bound to: the values held for the dialog, by
    name (``review.call_of``), as the handler's start computes it; values that do not fit the handler bind a call no
    start can match."""
    from lex.lex_app.reflex.ui import review

    try:
        return review.call_of(handler.fn.__ui_fn__, list(held or ()), convert=True, leave_out=("values",))
    except TypeError:
        return "(values that do not fit the handler)"


def _answers_for(state: Any) -> str:
    """The id of the user signed in on ``state``'s tab; what the tab holds for another user is dropped first.

    Reflex keys a tab's states by its client token, which outlives a sign-in: what was decided for the
    last user of the tab -- the frame's entries, counts, links and words, the pages' rules' answers, a
    kept form's result and refusal, the last failures -- is not this user's, and neither is anything this
    process keeps for the tab (``tabs.forget_tab``: its runs stop and write nothing more). lex-app's session
    middleware has normally started the whole tree over already (``tabs.hand_over``); this covers a resolver of
    the project's own. Call holding the tab's lock.
    """
    user = context.user_id_of(state)
    if _another_person(state, user):
        state.ui_frame_shown, state.ui_frame_counts, state.ui_frame_links, state.ui_frame_values = [], {}, {}, {}
        state.ui_frame_decided = False
        state.ui_access, state.ui_done, state.ui_refused, state.ui_failed = {}, {}, {}, {}
        state.ui_offers, state._ui_offers = {}, {}
        if state.ui_uploads or state._ui_upload_fields:     # the last user's files: in their own areas, not shown
            state.ui_uploads, state._ui_upload_fields = {}, []
        from lex.lex_app.reflex.ui import tabs

        tabs.forget_tab(_tab_token(state))
    state._ui_for = user
    return user


def _another_person(state: Any, user: str) -> bool:
    """Whether ``state``'s tab holds what was decided for someone other than ``user`` ('' until known: nobody)."""
    return bool(state._ui_for) and str(state._ui_for) != user


def _tab_token(state: Any) -> str:
    from reflex_base.event.context import EventContext

    try:
        return str(EventContext.get().token or "")
    except Exception:  # noqa: BLE001 - outside an event: the router's
        try:
            return str(state.router.session.client_token or "")
        except Exception:  # noqa: BLE001
            return ""


class _StateMeta(type(rx.State)):
    """``ui.State``'s class maker: it takes ``keep=`` (``class Draft(ui.State, keep=True)``); Reflex's does not."""

    def __new__(mcs, name: str, bases: tuple, namespace: dict, keep: bool = False, **kwargs: Any):
        if not isinstance(keep, bool):
            raise TypeError(f"class {name}(ui.State, keep=): True or False; got {keep!r}. keep=True keeps the state "
                            f"as it is when the user leaves a page that shows it.")
        cls = super().__new__(mcs, name, bases, namespace, **kwargs)
        if keep:
            from lex.lex_app.reflex.ui import leave

            leave.keep_state(cls)           # a leave never resets it, nor a subclass
        return cls


class State(rx.State, metaclass=_StateMeta):
    """The base class of a page state: handler status for views, and the body's helpers.

    Inside a handler body: ``self.user``, ``self.api``, ``self.params``, ``self.can(Model, scope)``,
    ``self.state(Other)``, ``self.tab_id`` (the browser tab, for a project's per-tab store) and
    ``self.dialog_name`` (the ``ui.dialog(name=)`` it runs for, from the server); in a job,
``self.progress(fraction, message)`` -- the only one that is safe from another thread (a
    library's callback): such a thread reads and writes no other part of ``self``. They are
    properties, so the browser cannot call them. Their names are reserved: a subclass declaring a
    field, computed var or method with one of them is refused when the class is defined.
    """

    def __init_subclass__(cls, **kwargs: Any):
        own = {*cls.__dict__, *cls.__dict__.get("__annotations__", {})}
        for name in sorted(own & set(RESERVED)):
            raise TypeError(
                f"{cls.__name__}.{name}: '{name}' is reserved on a ui.State -- self.{name} is the "
                f"handler's helper, and a field, computed var or method of that name would hide it. "
                f"Rename it, e.g. {name}_value or _{name}."
            )
        from lex.lex_app.reflex.ui import handlers, private

        handlers.check_on_end(cls)          # before Reflex registers it: a misspelt on_end name stops start-up
        super().__init_subclass__(**kwargs)

        private.check_computed(cls)         # a computed var never reads a private field
        handlers.own_handlers(cls)          # a handler from a mixin keeps its status under this state's name

    #: Handler key -> the first argument of each run in flight ('' without arguments).
    ui_running: dict[str, list[str]] = {}
    #: Handler key -> the failure message of its last run.
    ui_failed: dict[str, str] = {}
    #: The handler keys whose last failure was a refusal (``ui.Refuse``, a permission, a missing record), not an error:
    #: a part shows it amber in place, a failure with its reference red (batch S, S18).
    ui_failed_refused: list[str] = []
    #: Job key -> the restart notice of a ``@ui.job(workspace=)`` run cut short by a server restart
    #: (``runs.sweep``), shown by ``ui.outcome``. lex.ui's standard words only, nothing personal: it is stored.
    ui_interrupted: dict[str, str] = {}
    #: The handlers whose last failure was a press refused for ``limit=``: about that moment only,
    #: it leaves ``ui_failed`` with the visit.
    _ui_busy: list[str] = []
    ui_progress: dict[str, float] = {}
    #: Load key -> whether its last run finished; a page shows its skeleton until then.
    ui_loaded: dict[str, bool] = {}
    #: Load key -> true while its run has read for longer than its ``slow_after=``: its part says so.
    ui_slow: dict[str, bool] = {}
    ui_progress_message: dict[str, str] = {}
    #: Counts page openings in this tab; loads and jobs compare it with the visit they started in.
    ui_visit: int = 0
    #: What ``/ui-error`` shows: kind, title, message, path.
    ui_error: dict[str, str] = {}
    #: "Handler key|field key" -> what is wrong with the value last sent for that field.
    ui_invalid: dict[str, str] = {}
    #: Handler key -> the step a wizard shows (0 is the first).
    ui_step: dict[str, int] = {}
    #: Handler key -> whether its form's last submit succeeded: the form's result shows while it is true.
    ui_done: dict[str, bool] = {}
    #: Handler key -> its form's last refusal, ``{"title", "message"}``: shown above the submit button
    #: until the form is sent again.
    ui_refused: dict[str, dict[str, str]] = {}
    #: The dialog of a button with ``confirm=`` or ``ask=`` that is open ('' when none is), and the
    #: values that button passes to its handler.
    ui_asking: str = ""
    ui_asking_args: list = []
    #: The open dialog's one-time key (a ``ui.dialog`` with ``check=``, a ``ui.confirm(acknowledge=)``): its guarded
    #: handler starts only by spending a key armed when the dialog is sent and checked again.
    _ui_asking_key: str = ""
    #: The open ``ui.dialog``'s boxes (``acknowledge=`` a state value): the list its check worked out, copied by the
    #: server as the dialog opened. The browser draws them; the submit counts the ticks against this copy.
    ui_asking_ticks: list[str] = []
    #: The values held for the open ``ui.dialog`` (its button's, or those a handler gave ``ui.open_dialog``): its check
    #: and its submit receive them. Kept here, on the server: the browser never receives them.
    _ui_dialog_args: list = []
    #: The person the open ``ui.dialog`` was opened for (its live handlers run only for them).
    _ui_dialog_for: str = ""
    #: This opening of the open ``ui.dialog``: a random mark, new at each opening, never sent. A ``stays_open=True``
    #: dialog's job takes it as it starts; its refusal stands in, and its success closes, only that opening (G89).
    _ui_dialog_opening: str = ""
    #: The open ``ui.dialog(once=True)`` whose submit has started for this opening ('' while it has not): a second
    #: send and its buttons run nothing; it shows what happened instead of its fields (G71).
    ui_dialog_written: str = ""
    #: What the written dialog's submit said happened to each item (its ``ui.results``): ``{"label", "tone", "text"}``.
    #: Data: it reaches the browser and is never stored with the state (:meth:`__getstate__`).
    ui_dialog_results: list[dict[str, str]] = []
    #: The open ``ui.dialog`` whose ``load=`` the server has handed on and that has not ended ('' when none): set as
    #: the load is dispatched, before it starts, so a send in between is refused and the submit is greyed (O-2).
    ui_dialog_reading: str = ""
    #: The dialog a handler opens as its follow-up (``ui.open_dialog``): ``[its name, its values, the person's id]``
    #: until ``ui_dialog_next`` takes them back, once, for that person. Kept here, so the values never cross the
    #: browser.
    _ui_dialog_next: list = []
    #: Receiving handler key -> the keys of the required fields its live form (``ui.form(missing=True)``) shows that
    #: hold nothing, as the server worked them out (``ui_form_live``).
    ui_missing: dict[str, list[str]] = {}
    #: The name of the person the tab views the app as (``ui.view_as``), for the browser; ``""`` when not viewing. Only
    #: lex.ui sets it, from the acting person kept on the server; it decides nothing.
    ui_viewing: str = ""
    #: The tab's view record (``ui.view_as``): who it views the app as, for which signed-in person and sign-in, since
    #: when -- or a view that ended and is still to be told. Stored with the state, never sent to the browser.
    _ui_view: dict = {}
    #: Live form id -> a digest of each field's value the last time the tab sent the form: what changed is decided here.
    _ui_live_seen: dict[str, dict[str, str]] = {}
    #: Searched field id -> the matches the user may choose from now: ``{"value", "label"}``, a page of them.
    #: Data (a label may come from a ``ui.private`` value): it reaches the browser and is never stored with
    #: the state (:meth:`__getstate__`); ``_ui_offered``, the ids only, is what a form is checked against.
    ui_matches: dict[str, list[dict[str, str]]] = {}
    #: Searched field id -> what its rows handler said about the list it searched (``ui.matches(rows, note=)``), shown
    #: under the field until its next search. Data, never stored with the state.
    ui_matches_said: dict[str, str] = {}
    #: Page route -> what its rules (``@ui.rule``) answered at its last opening: ``{"granted": "yes"|"no",
    #: "message": the refusal's sentence}``. A page with rules shows its content only on "yes".
    ui_access: dict[str, dict[str, str]] = {}
    #: Place -> the words of the button a refusal shown there offers (``ui.Refuse(action=)``): a load's key (its part's
    #: failure), ``page:<route>`` (a page's rule). The handler and its values stay on the server (``_ui_offers``).
    ui_offers: dict[str, str] = {}
    #: Place -> [the offered handler's id, its values, the page, the person]: what the button runs, never named by the
    #: browser; taken by the press (``offers.take``).
    _ui_offers: dict[str, list] = {}
    #: Counts the refusals shown as a toast with a button: each one's place is ``toast:<n>`` (``offers.toast_place``).
    _ui_toast_seq: int = 0

    #: The keys of the frame's guarded entries this user may open, decided on the server when a page
    #: opened (``ui.frame``): a guarded entry is drawn only once its key is here.
    ui_frame_shown: list[str] = []
    #: Entry key -> its count (``badge=`` a function of the user), as the server answered it.
    ui_frame_counts: dict[str, int] = {}
    #: Per-user section key -> its links for this user: ``{"label", "href", "outside", "initial"}``.
    ui_frame_links: dict[str, list[dict[str, str]]] = {}
    #: Part key -> its words (a status's, a text's, the banner's), as the server answered them.
    ui_frame_values: dict[str, str] = {}
    #: Whether the server has decided the frame for this user yet: until then a guarded area of the navigation shows
    #: a quiet placeholder, not "Overview" alone (batch S, S1).
    ui_frame_decided: bool = False
    #: The connection (``router.session.session_id``) the guarded page's answer in ``ui_access`` was given on: the
    #: browser shows the page only on an answer of its own connection, so a reload waits for a fresh one (review m-1).
    ui_access_for: str = ""

    _ui_boots: dict[str, str] = {}
    _ui_pending_loads: list[str] = []
    _ui_optional_loads: list[str] = []
    #: The route of this visit, and the states a load of this visit has already reset.
    _ui_page: str = ""
    #: The address and the socket connection the visit's page last opened on: the same address on a
    #: new connection is Reflex reconnecting, not a new visit.
    _ui_location: str = ""
    _ui_connection: str = ""
    #: The visit (``ui_visit``) the project's ``ui.frame(opened=)`` was last called for: a reconnect of
    #: the same visit runs its loads again but does not open the page again.
    _ui_opened: int = 0
    _ui_reset: list[str] = []
    #: The leaves not reset yet, in order: ``[number, the page left, the page opened]``; ``ui_left(number)``
    #: resets each (``leave``). ``_ui_leave_seq`` numbers them.
    _ui_leaving: list[list] = []
    _ui_leave_seq: int = 0
    #: A lex.ui page left for a page lex.ui does not know (a raw page): its on_leave ran then; its reset is owed until
    #: the tab opens a page lex.ui knows (``leave.on_open``). "" when nothing is owed.
    _ui_leave_owed: str = ""
    #: The full names of the states of a left page whose reset waits for a running job of theirs.
    _ui_leave_pending: list[str] = []
    #: The states a running job of this tab holds a working copy of (``self.state(Other)``), once per copy: a leave's
    #: reset of one waits for the job's end, as for the job's own state. Each entry is ``runs.held``'s (the state's
    #: full name, this process, the time): the entry of a process that ended is cleared at the next page open.
    _ui_drafting: list[str] = []
    #: The states whose reset waits for the ``on_end`` a job's end sent (``ui_after_job`` resets them after it); entries
    #: as ``_ui_drafting``'s, and one older than ``runs.HOLDING_SECONDS`` is cleared at the next page open.
    _ui_holding: list[str] = []
    #: The ids of the loads the opener started that have not begun yet: a load not listed here
    #: was started on mount.
    _ui_started: list[str] = []
    #: Load id -> the token of its latest run in this tab; an older run on mount is stale.
    _ui_load_runs: dict[str, str] = {}
    #: The signed-in user the tab's answers are for -- the frame's, the pages' rules', a kept form's
    #: result and refusal: Reflex keeps a tab's states as long as the tab, so another user signing in
    #: on it starts without them (:func:`_answers_for`).
    _ui_for: str = ""
    #: Searched field id -> every value offered to this tab (as text) -> the row's id: what a form accepts.
    _ui_offered: dict[str, dict] = {}
    #: The signed-in user the offers and the matches were for: another user of the tab starts without them.
    _ui_offered_to: str = ""
    #: Searched field id -> digests of the values and labels of the options offered disabled (a row's
    #: ``"disabled"``): never accepted, also typed as text. Digests only: no row data is stored (O-4).
    _ui_unpickable: dict[str, list] = {}
    #: Searched field id -> digest -> the reason a form sending it is refused with. Data: never stored with the state
    #: (:meth:`__getstate__`); without it the refusal is lex-app's sentence.
    _ui_unpickable_why: dict[str, dict] = {}
    #: Where a guarded form's successful submit sends the person, ``[path, replace]``, until the browser has re-taken
    #: the form's snapshot and asks for it (:meth:`ui_go`); ``[]`` when nothing waits.
    _ui_going: list = []
    #: Searched field id -> [the number of its latest search, what was typed]: an older search's
    #: matches, arriving later, are dropped.
    _ui_searching: dict[str, list] = {}
    #: "State.field" -> the stamp of the value a ``ui.private`` field holds in the server's memory.
    #: Only the stamp is part of the state: the value itself is never stored with it.
    _ui_private: dict[str, str] = {}

    #: The ``exclusive=True`` handler running on the page this tab shows: ``{"key", "words", "working"}`` (``working``
    #: is "yes" once it has run a second); ``{}`` when none does. The page's other buttons say "... is running" from it.
    ui_exclusive: dict[str, str] = {}
    #: Page -> the exclusive run holding it in this tab, ``{"key", "words", "working"}``; each page has its own.
    #: ``ui_open`` shows the opened page's as ``ui_exclusive``; the handlers refuse other presses on that page.
    _ui_exclusive: dict[str, dict[str, str]] = {}
    #: The ids of the hidden sections (``ui.section(hidden=True)``) shown in this visit by ``ui.reveal``.
    ui_revealed: list[str] = []

    #: Handler key -> the ``ui.lines`` its last run said (``{"tone", "text"}``, RFDS's tones), shown by
    #: ``ui.lines_of``. Data: it reaches the browser and is never stored with the state (:meth:`__getstate__`);
    #: a new run of the handler and a new visit drop it.
    ui_lines: dict[str, list[dict[str, str]]] = {}
    #: The keys of the handlers whose lines the browser shows: stored (keys only, no text), so a clear after the
    #: state was stored still reaches the browser.
    _ui_lines_keys: list[str] = []
    #: File field id -> the files it holds, ``{"id", "name", "size"}`` (``ui.field(kind="file")``). Data: it reaches
    #: the browser and is never stored with the state; the files themselves are in a workspace area (``uploads``).
    ui_uploads: dict[str, list[dict[str, str]]] = {}
    #: The ids of the file fields holding files in this tab: stored (ids only), so a new visit empties them.
    _ui_upload_fields: list[str] = []
    #: Page route -> the id of the step of its ``ui.steps`` that is open (the address's ``?step=``, checked here).
    ui_steps: dict[str, str] = {}
    #: Handler key -> how many times its form was sent with success: a guarded form is clean again after each.
    ui_sent: dict[str, int] = {}
    #: The live parts (their load's id) the person paused in this visit (``ui.section(live=)``, "Pause updates").
    ui_paused: list[str] = []
    #: The loads ``ui_refresh`` (or a followed run's end) asked to read again as a refresh: no reset, no skeleton.
    _ui_refreshing: list[str] = []
    #: The jobs this tab follows (``ui.follow``), each running in another tab of the person; lex-app's frame ticks
    #: while any is. ``_ui_following``: job key -> the id of the load that followed it (it runs again at the end).
    ui_following: list[str] = []
    _ui_following: dict[str, str] = {}
    #: ``ui.find``: feed -> the text its box searches with in this visit (a table shown later starts with it).
    ui_found: dict[str, str] = {}

    def __getstate__(self):
        """The state as Reflex stores it (Redis, disk): without the matches a searched field shows, nor the lines a
        handler said."""
        stored = super().__getstate__()
        for name in ("ui_matches", "ui_lines", "ui_uploads", "ui_matches_said"):
            if stored.get(name):
                stored[name] = {}
        if stored.get("ui_dialog_results"):
            stored["ui_dialog_results"] = []
        backend = stored.get("_backend_vars")
        if isinstance(backend, dict) and backend.get("_ui_unpickable_why"):
            stored["_backend_vars"] = {**backend, "_ui_unpickable_why": {}}     # a reason may hold row data (O-4)
        return stored

    user = property(lambda self: context.current().session.user)
    api = property(lambda self: context.api_of(context.current()))
    params = property(lambda self: context.current().session.params)
    can = property(lambda self: context.current().can)
    state = property(lambda self: context.current().state_of)
    #: The browser tab the handler runs for (Reflex's client token): for a project's own per-tab store.
    tab_id = property(lambda self: context.current().session.tab)
    #: A running job's progress, shown in the page: from its body or a thread it started (``@ui.job``).
    progress = property(_progress)
    #: The tool's holding area for this tab and person: ``self.workspace(SYNC)`` (``ui.workspace``).
    workspace = property(lambda self: _reach_workspace)
    #: The ``name=`` of the ``ui.dialog`` the handler runs for (its check, submit, load or a button), from the server;
    #: ``""`` otherwise (G88).
    dialog_name = property(lambda self: context.current().dialog)

    @rx.event
    def ui_find(self, feed: str, text: str):
        """A ``ui.find`` box's text: the tables the page's build gave that box search with it, each on the server.

        The feed names only what a build registered (an unknown one does nothing); the text is cut as a table's own
        search cuts it. Each table's ``set_query`` reads its rows again. A box declared ``query=`` writes its text back
        to the address (``replaceState``); the next step moved, or a reconnect, sets that parameter aside and is the
        same visit, whenever the script ran.
        """
        from lex.lex_app.reflex.ui.pages import finds

        tables = finds.tables_of(feed) if isinstance(feed, str) else []
        if not tables:
            return None
        text = " ".join(str(text if isinstance(text, str) else "").split())[:finds.MOST]
        if dict(self.ui_found).get(feed) != text:
            self.ui_found = {**dict(self.ui_found), feed: text}
        return [one.set_query(text) for one in tables] + finds.written_back(feed, text)    # query=: the address too

    @rx.event
    async def ui_open(self, page: str):
        """A page opened: a new visit, then the loads registered for ``page``.

        ``lex_page`` puts this last in ``on_load``, after the user's grants are loaded. Reflex
        starts background handlers at once, so the loads are started from here, not listed in
        ``on_load`` themselves. Only the route comes from the browser: the loads and the
        permission they need are looked up in the server's page registry. Optional loads start
        when the required ones have succeeded.

        Reflex sends ``on_load`` again whenever the socket reconnects (a laptop waking, a network
        blip): the same address on a new connection is the same visit. Its loads run again, as
        Reflex intends, but nothing of the visit is dropped or started over -- unless another person
        is signed in on the tab now: theirs is always a new visit.
        """
        from lex.lex_app.reflex.ui import forms, handlers, private, runs

        changed = _another_person(self, context.user_id_of(self))
        _answers_for(self)                          # another user on this tab: nothing decided for the last one
        from lex.lex_app.reflex.ui import viewing

        named = viewing.name_of(self)               # the acting person kept for this tab and this signed-in person
        if self.ui_viewing != named:
            self.ui_viewing = named
        # Runs of a process that is gone (also after a reconnect): a left page's reset that waited on one of them
        # happens once the tab's page is known -- never for a page the person has come back to (``leave.on_open``).
        swept = await runs.sweep(self)
        from lex.lex_app.reflex.ui import leave

        location = handlers._location(self)
        from lex.lex_app.reflex.ui.pages import steps

        from lex.lex_app.reflex.ui.pages import finds

        if not changed and page == self._ui_page and steps.only_moved(page, self._ui_location, location):
            self._ui_location = location            # another step of the same page: not a new visit
            if self.ui_access_for != str(self.router.session.session_id or ""):
                await self._ui_decide(page, handlers.page_of(page))     # a new connection: its answer is new too
            if swept:
                await leave.after_job(self)
            searched = finds.adopted(self, page, location)      # a link's other search: the box follows the address
            return [*searched, *await steps.follow(self, page, location, moved=True)]
        connection = str(self.router.session.session_id or "")
        # Another person on the tab is never a reconnect of the last one's visit: theirs starts here.
        again = not changed and bool(connection) and connection != self._ui_connection and page == self._ui_page \
            and steps.same_address(page, location, self._ui_location)
        self._ui_connection, self._ui_location = connection, location
        if again:
            from lex.lex_app.reflex.ui.pages import declare

            await declare.learn_again()             # anything not learned at the start yet (each part once per process)
            if swept:
                await leave.after_job(self)
            started = await self._ui_start(page, again=True)
            moved = [*finds.adopted(self, page, location), *await steps.follow(self, page, location, moved=True)]
            return [*(started or []), *moved] if moved else started
        self.ui_visit += 1
        if self._ui_busy:                           # a press refused for limit= was about that moment
            self.ui_failed = {key: one for key, one in dict(self.ui_failed).items() if key not in self._ui_busy}
            self._ui_busy = []
        forms.forget_offers(self, visit=True)       # the matches shown leave; another user's offers too
        forms.forget_live(self, keep=forms.live_on(page))   # the last visit's live forms; this page's are its own
        self._ui_dialog_next = []
        from lex.lex_app.reflex.ui import uploads

        uploads.forget_visit(self)                  # the files a form's fields hold were for the last visit
        private.leave(str(self.router.session.client_token or ""))   # private values not kept across visits
        from lex.lex_app.reflex.ui.pages import rows_table

        rows_table.forget_rows(tab=str(self.router.session.client_token or ""))   # tables read anew
        kept = forms.kept()
        # A form starts over on a new visit: its field messages, its step, its result and its refusal leave.
        # One declared keep=True keeps its result while what it shows is kept, and its refusal: shown above its
        # submit button, as when the user stayed (the user may have been away when it came).
        done = {key: True for key, value in dict(self.ui_done).items() if value and key in kept}
        for key in list(done):
            if private.gone_in(await self.get_state(kept[key])):
                done.pop(key)
                self.ui_failed = {**dict(self.ui_failed), key: forms.gone_message()}
        refused = {key: one for key, one in dict(self.ui_refused).items() if key in kept}
        self.ui_invalid, self.ui_step, self.ui_done, self.ui_refused = {}, {}, done, refused
        from lex.lex_app.reflex.ui import offers

        offers.keep_only(self, refused)             # a refusal's button lives while it is shown: a kept form's only
        dismissed = self._ui_dismissed()            # a dialog open on the page left is dismissed (G86)
        self._ui_drop_key()
        self._ui_close_asking()
        from lex.lex_app.reflex.ui.pages.jobparts import ReviewView

        reviewing = await self.get_state(ReviewView)    # a review open (or opening) belonged to the last visit
        if reviewing.asking or reviewing._key or reviewing._opening:
            reviewing._close(await context.resolve(self))
        runs.lines_clear_all(self)                 # the lines a handler said belong to the visit that pressed
        if self.ui_revealed:                        # a hidden section is hidden again on a new visit
            self.ui_revealed = []
        if self.ui_found:                           # a ui.find box starts empty on a new visit
            self.ui_found = {}
        found = finds.opening(self, page, location)     # ... or from the address (ui.find(query=))
        if self.ui_paused:                          # a live part is live again on a new visit
            self.ui_paused = []
        # A refresh that never began, and the runs followed, belonged to the last visit: this one starts clean. A
        # followed run's marks (running, its progress) go with it, unless this tab runs that job itself.
        from lex.lex_app.reflex.ui import follow

        follow.leave_all(self, str(self.router.session.client_token or ""))
        self._ui_refreshing, self._ui_following = [], {}
        if self.ui_following:
            self.ui_following = []
        if self.ui_slow:                            # an earlier page's loads are no longer shown
            self.ui_slow = {}
        leaving = leave.on_open(self, self._ui_page, page, location)   # another page: the left one's is reset
        self._ui_page = page
        if swept:                                   # judged against the page opened now, after on_open kept its states
            await leave.after_job(self)
        shown = {name: value for name, value in dict(dict(self._ui_exclusive).get(page) or {}).items()
                 if name != "boot"}                 # each page shows its own hold only; its process stays here
        if shown != dict(self.ui_exclusive):
            self.ui_exclusive = shown
        self._ui_reset = []
        started = await self._ui_start(page)
        opened = [*found, *await steps.follow(self, page, location, moved=False)]   # the step the address asks for
        if not leaving and not opened and not dismissed:
            return started
        return [*dismissed, *leaving, *(started or []), *opened]

    async def _ui_start(self, page: str, again: bool = False) -> Any:
        """The loads of ``page`` to start, and its tables' reads; ``again``: the same visit reconnected."""
        from lex.lex_app.reflex.ui import handlers

        entry = handlers.page_of(page)
        from lex.lex_app.reflex.ui.pages import rows_table

        tables = [] if again else rows_table.reopen_events(page)    # a table on screen: the new record's rows
        if not again and handlers._EXPORT_RECORD:
            from lex.lex_app.reflex.ui.pages.jobparts import OutcomeView

            shown = await self.get_state(OutcomeView)               # an export bound to the record: the new one's
            if set(shown._keys) & set(handlers._EXPORT_RECORD):
                tables.append(OutcomeView.load())
        # A table whose rows the stored state left out (a reconnect sent the browser the whole state again).
        tables += [one for one in rows_table.restore_events(page) if one not in tables]
        refused = await self._ui_decide(page, entry)
        if refused:
            self._ui_pending_loads, self._ui_optional_loads, self._ui_started = [], [], []
            return None
        from lex.lex_app.reflex.ui import runs as ui_runs

        # A page shows its skeleton until its loads have finished in this visit.
        self.ui_loaded = {**dict(self.ui_loaded),
                          **{ui_runs.key_of(h): False for h in (*entry.required, *entry.optional)}}
        self._ui_pending_loads = [handlers.load_id(h) for h in entry.required]
        self._ui_optional_loads = [handlers.load_id(h) for h in entry.optional] if entry.required else []
        starting = list(entry.required or entry.optional)
        self._ui_started = [handlers.load_id(h) for h in starting]
        if not entry.required:                          # shown now: the project's opened(), not awaited
            from lex.lex_app.reflex.ui.pages import frame

            await frame.page_opened(self, page, handlers._location(self))
        return [*starting, *tables]

    async def _ui_decide(self, page: str, entry: Any) -> bool:
        """Decide on the server whether the person may see ``page`` (its registry ``entry``); True when refused.

        Every guarded page -- permissions, rules or both -- gets its answer in ``ui_access``, for this connection
        (``ui_access_for``, batch S review m-1/m-2): the browser shows a guarded page only on an answer given on its own
        connection, so a reload (a new connection holding the stored "yes") waits for a fresh one, and no guarded page
        is ever left without an answer.
        """
        from lex.lex_app.reflex.ui import handlers

        refused = entry is None or not await _page_permitted(self, entry.requires)
        from lex.lex_app.reflex.ui.pages import frame

        # What was decided for another page is not this visit's: a guarded page shown again waits for its answer
        # (batch S, S1), never showing itself -- or its refusal -- on an answer of an earlier visit.
        if any(route != page for route in dict(self.ui_access)):
            self.ui_access = {route: one for route, one in dict(self.ui_access).items() if route == page}
        guarded = entry is not None and bool(entry.rules or entry.requires)
        connection = str(self.router.session.session_id or "")
        if guarded and self.ui_access_for != connection:
            self.ui_access_for = connection
        # A page shown as missing when refused (ui.frame(denied_as_missing=True)) is decided here for its
        # permissions too: the browser is told only yes or no.
        concealed = guarded and frame.current().denied_as_missing
        if guarded and not concealed and not (not refused and entry.rules):
            # A page guarded by permissions (or refused by them before its rules are asked): the browser waits for
            # this answer, decided with the person's grants, and shows nothing of the page until it is yes.
            self.ui_access = {**dict(self.ui_access), page: {"granted": "no" if refused else "yes", "message": ""}}
        if concealed or (not refused and entry.rules):  # the project's rules, asked on the server
            refusal = "" if refused else (await _page_refusal(self, entry.rules) if entry.rules else None)
            from lex.lex_app.reflex.ui import offers, results

            rule_said = isinstance(refusal, results.Refuse)
            self.ui_access = {**dict(self.ui_access),
                              page: {"granted": "yes" if refusal is None else "no",
                                     "message": "" if concealed else
                                     (handlers.said(refusal) if rule_said else refusal or "")}}
            # A rule's ui.Refuse(action=): its button on the notice; never on a page shown as missing.
            offers.note(self, offers.page_place(page), refusal.action if rule_said and not concealed else ())
            refused = refusal is not None
        return refused

    @rx.event
    async def ui_retry(self, load: str):
        """Try again: the load ``load`` (its id) of the page this tab shows starts over.

        Only a load the server registered for this page, and only while the user may open it: the browser
        names the load, the server decides. The run it starts replaces the one before: what that one reads
        later is discarded.
        """
        from lex.lex_app.reflex.ui import handlers

        entry = handlers.page_of(self._ui_page)
        found = [one for one in ((*entry.required, *entry.optional) if entry else ())
                 if handlers.load_id(one) == load]
        if not found or not await _page_permitted(self, entry.requires):
            return None
        if entry.rules and await _page_refusal(self, entry.rules) is not None:
            return None
        self._ui_started = [*self._ui_started, load]      # started by the page, as its opener does
        return found[0]

    @rx.event
    async def ui_offered(self, place: str):
        """The button a refusal shown at ``place`` offers was pressed: its handler runs, as its button would.

        The browser names only the place; the handler and its values are the ones the server noted with the refusal
        (``offers.note``), and only while that refusal is still the one shown there -- on the page the tab shows, for
        the person it was offered to, once (``offers.take``). The handler then asks its own ``requires=`` and refuses
        as it would on any button.
        """
        from lex.lex_app.reflex.ui import offers

        return offers.take(self, place)

    @rx.event
    def ui_offer_drop(self, place: str):
        """A toast that offered a button closed: its offer goes (only a toast's place, ``toast:<n>``)."""
        from lex.lex_app.reflex.ui import offers

        place = str(place)
        if place.startswith(offers.TOAST):
            offers.note(self, place, ())

    @rx.event
    async def ui_left(self, number: int = 0):
        """The tab left a lex.ui page for another: what the left page showed goes back to its defaults.

        Sent by ``ui_open`` after the left page's ``on_leave``, with the number the server gave that leave; the
        page is the one the server noted, never one named by the browser (see :mod:`lex.lex_app.reflex.ui.leave`).
        """
        from lex.lex_app.reflex.ui import forms, leave

        number = forms.whole(number)                # a made-up number is no leave this tab noted
        if number is not None:
            await leave.reset_left(self, number)

    @rx.event
    async def ui_after_job(self, name: str = ""):
        """Sent after a job's ``on_end``: the reset of the left page's state ``name`` that waited for it happens now.
        Only a state this tab holds for that is reset, and only as a leave's reset would (``leave.after_job``)."""
        from lex.lex_app.reflex.ui import leave

        from lex.lex_app.reflex.ui import runs

        holding = runs.drop_held(self._ui_holding, str(name))
        if holding != list(self._ui_holding):
            self._ui_holding = holding
            await leave.after_job(self)

    @rx.event(background=True)
    async def ui_frame_open(self):
        """A page in lex-app's frame opened: decide on the server what the frame shows this user.

        Sent by the shell's mount, in the background: the page does not wait, and only the answers
        reach the browser. A failure is logged; the frame keeps what it showed. The answers are written
        only while the user they were decided for is still the one signed in on the tab. One decision
        runs at a time for a tab and user, and not again within :data:`FRAME_INTERVAL` of the last: the
        event can be sent in a loop, and each decision takes the shared pool's workers.
        """
        from lex.lex_app.reflex.ui.pages import frame

        key = (str(self.router.session.client_token or ""), context.user_id_of(self))
        if not _frame_turn(key):
            return
        try:
            answers = await frame.decide(self)
        except Exception:  # noqa: BLE001 - the page is shown; the project reads the log
            frame.logger.exception("lex.ui: the frame could not be decided for this page")
            return
        finally:
            _frame_done(key)
        async with self:
            if _answers_for(self) != answers.user:
                return                              # decided for a user who has left the tab
            self.ui_frame_shown = answers.shown
            self.ui_frame_counts = answers.counts
            self.ui_frame_links = answers.links
            self.ui_frame_values = answers.values
            self.ui_frame_decided = True

    @rx.event
    def ui_frame_search(self, form_data: dict | None = None):
        """Enter in the header's search box: the project's search page, with what was typed.

        The page and its parameter are the server's (``ui.frame(search=)``); only the text comes from
        the browser, sent with the Enter alone and encoded into the one value.
        """
        from urllib.parse import quote

        from lex.lex_app.reflex.shell import SEARCH_FIELD
        from lex.lex_app.reflex.ui.pages import frame

        search = frame.current().search
        if search is None:
            return None
        route, name = search
        text = " ".join(str(dict(form_data or {}).get(SEARCH_FIELD) or "").split())[:500]
        return rx.redirect(f"{route}?{name}={quote(text, safe='')}" if text else route)

    @rx.event
    def ui_go(self, done: Any = None):
        """A guarded form was sent and its page has re-taken the form's snapshot (two frames after the "sent" mark
        arrived): the browser asks for the navigation its submit returned, which is handed out once. The browser
        names nothing: where it goes was kept here, so a tab cannot send itself anywhere this way."""
        from lex.lex_app.reflex.ui import results

        going, self._ui_going = list(self._ui_going or []), []
        if not going:
            return None
        return results.to_events([results.Goto(str(going[0]), replace=bool(going[1]))])

    @rx.event
    def ui_cancel(self, key: str):
        """A Cancel button: ask the handler's runs in this tab to stop at their next yield -- and the person's run in
        another tab that this tab follows (``ui.follow``)."""
        from reflex_base.event.context import EventContext

        from lex.lex_app.reflex.ui import follow, runs

        runs.request_cancel(EventContext.get().token, key)
        follow.cancel(self, key)

    @rx.event
    async def ui_refresh(self, load: str, asked: bool = False):
        """A live part's ticker (or its Try again, ``asked``): its load (by id) reads again, as a refresh.

        Only a load of a live part (``ui.section(live=)``) the server built; not while it is paused (unless asked),
        nor while its last read goes. A load of the page the tab shows is checked as Try again checks it.
        """
        from lex.lex_app.reflex.ui import handlers

        found = handlers._LIVE.get(str(load))
        if found is None or (str(load) in self.ui_paused and not asked):
            return None
        return await handlers.rerun(self, str(load), found)

    @rx.event
    def ui_pause(self, key: str, on: bool):
        """"Pause updates" of the live part ``key`` (its load's id): no refresh until it is switched off, or the next
        visit."""
        from lex.lex_app.reflex.ui import handlers

        if str(key) not in handlers._LIVE:
            return
        paused = [one for one in self.ui_paused if one != key]
        self.ui_paused = [*paused, str(key)] if on else paused

    @rx.event
    async def ui_follow_tick(self):
        """lex-app's frame, every two seconds while this tab follows a run (``ui.follow``): its progress again; once
        it has ended, the load that followed it reads again."""
        from lex.lex_app.reflex.ui import follow

        return await follow.tick(self) or None

    @rx.event
    async def ui_ask(self, dialog: str, args: list):
        """A button with ``confirm=`` or ``ask=`` was pressed: its dialog opens, holding the button's values.

        A ``ui.dialog`` opens through :meth:`ui_dialog` only (its check runs first): its id is refused here. A
        ``ui.confirm(acknowledge=)`` dialog gets the one-time key its confirmation is checked against.
        """
        from lex.lex_app.reflex.ui.pages import dialogs
        from lex.lex_app.reflex.ui.pages import forms as page_forms

        if dialogs.registered(dialog) is not None:
            return
        self._ui_drop_key()
        self.ui_asking, self.ui_asking_args = dialog, list(args)
        self.ui_invalid, self.ui_refused = {}, {}
        held = page_forms.acknowledged(dialog)
        if held is not None:
            await self._ui_issue_key(held[0])

    async def _ui_issue_key(self, handler: Any, values: list | None = None) -> None:
        """The open dialog's one-time key, for its guarded ``handler`` with the values held for it (``values``; the
        button's, ``ui_asking_args``, when not given)."""
        from lex.lex_app.reflex.ui import handlers, review

        session = await context.resolve(self)
        held = self.ui_asking_args if values is None else values
        self._ui_asking_key = review.issue(tab=session.tab, owner=session.user.id, job=handlers.load_id(handler),
                                           call=_guarded_call(handler, held))

    async def _ui_arm_run(self, handler: Any, values: list | None = None, sending: bool = False) -> bool:
        """The open dialog was sent and the server's checks passed: arm a key the guarded ``handler`` spends as it
        starts, for the values held for the dialog (``values``; ``ui_asking_args`` when not given). ``False`` when
        the dialog's own key is no longer current (cancelled, another opened, too old).

        ``sending``: a ``ui.dialog``'s submit, sent now. A ``@ui.job`` submit is marked as sending, for this tab and
        person, before its key can be spent; the mark holds until the job ends, and a dismissal meanwhile skips
        ``on_dismiss=`` (M-r2-1). An action submit needs no mark: it runs under the tab's lock."""
        from lex.lex_app.reflex.ui import handlers, review

        session = await context.resolve(self)
        if not review.live(self._ui_asking_key, tab=session.tab, owner=session.user.id):
            return False
        held = self.ui_asking_args if values is None else values
        job = handlers.load_id(handler)
        if sending and getattr(getattr(handler, "fn", handler), "__ui_kind__", "") == "job":
            review.mark_sending(tab=session.tab, owner=session.user.id, job=job)
        review.arm_for(tab=session.tab, owner=session.user.id, job=job, call=_guarded_call(handler, held))
        return True

    def _ui_close_asking(self) -> None:
        """No dialog is open: what was held for the last one -- its values, its boxes -- goes."""
        self.ui_asking, self.ui_asking_args = "", []
        if self._ui_dialog_args:
            self._ui_dialog_args = []
        if self._ui_dialog_for:
            self._ui_dialog_for = ""
        if self._ui_dialog_opening:
            self._ui_dialog_opening = ""
        if self.ui_asking_ticks:
            self.ui_asking_ticks = []
        if self.ui_dialog_written or self.ui_dialog_results:
            self.ui_dialog_written, self.ui_dialog_results = "", []
        if self.ui_dialog_reading:
            self.ui_dialog_reading = ""

    def _ui_drop_key(self) -> None:
        from lex.lex_app.reflex.ui import review

        if self._ui_asking_key:
            review.cancel(self._ui_asking_key)
            self._ui_asking_key = ""

    def _ui_no_longer_current(self) -> list:
        """The open dialog's key went: it closes, saying so."""
        from lex.lex_app.reflex.ui import results

        self._ui_drop_key()
        self._ui_close_asking()
        return results.to_events([results.Toast(results.message(*DIALOG_STALE), "warning")])

    @rx.event
    async def ui_dialog(self, dialog: str, args: list):
        """A button with ``opens=`` was pressed: the dialog's check runs on the server, then the dialog opens.

        Only the dialog's id comes from the browser, with the button's values: the check and the submit are the
        ones the page built under that id. The check is the project's ``@ui.action``, run as it runs when pressed
        (its ``requires=``, its refusal as a toast); unless its body ran and ended without a refusal -- told by how it
        ended, never by its words: ``ui.Refuse("")`` refuses too -- the dialog stays closed. A dialog with a check
        gets a one-time key: its submit runs only through :meth:`ui_dialog_submit`, which checks again.
        """
        from lex.lex_app.reflex.ui.pages import dialogs

        declared = dialogs.registered(dialog)
        if declared is None or dialogs.follow_only(dialog):    # a follow-up opens only from its handler's run
            return
        if declared.check is None and dialogs.keyed(declared) and not dialogs.pinned(dialog, args):
            return          # a follow-up's dialog a button opens: only with the values that button holds in the page
        item = dialogs.item_list(dialog)
        if item is not None:                    # a keyed item's button: only for an item the list holds now
            from lex.lex_app.reflex.ui import picks, results

            values = list(args or []) if isinstance(args, (list, tuple)) else []
            refused = await picks.key_refusal(self, item, values[0], f"the dialog {declared.title!r}") if values \
                else picks.GONE
            if refused is not None:
                for event in results.to_events([results.Toast(results.message(*refused), "warning")]):
                    yield event
                return
        async for event in self._ui_opening(dialog, declared, list(args or [])):
            yield event

    async def _ui_opening(self, dialog: str, declared: Any, values: list):
        """Open the declared dialog ``dialog`` with ``values``, as its button does: its check first (unless the check's
        body ran and ended without a refusal, the dialog stays closed), then the boxes it worked out (``acknowledge=``,
        copied here), the open dialog and its one-time key."""
        from lex.lex_app.reflex.ui import handlers, results
        from lex.lex_app.reflex.ui.pages import dialogs

        if declared.check is not None:
            events, passed = await handlers.run_check(self, declared.check, values, name=declared.name)
            for event in events:
                yield event
            if not passed:                       # refused (with words or without), denied, failed, or ran nothing
                return
        ticks: list = []
        if declared.acknowledge is not None:
            ticks = await dialogs.ticks_of(self, declared)
            if ticks is None:                    # not a list of sentences, or too long: the project's mistake
                for event in results.to_events([results.Toast(handlers.refused_words(), "warning")]):
                    yield event
                return
        self._ui_drop_key()
        self.ui_asking, self.ui_asking_args = dialog, []        # the values stay here: the browser never needs them
        self._ui_dialog_args = values
        self._ui_dialog_for = context.user_id_of(self)
        self._ui_dialog_opening = secrets.token_urlsafe(12)     # this opening's own mark (G89)
        self.ui_asking_ticks = ticks
        self.ui_invalid, self.ui_refused = {}, {}
        self.ui_dialog_written, self.ui_dialog_results, self.ui_dialog_reading = "", [], ""
        if dialogs.keyed(declared):
            await self._ui_issue_key(declared.submit, values)
        if declared.load is not None and await self._ui_arm_guarded(declared.load, values, dialogs.keyed(declared)):
            self.ui_dialog_reading = dialog         # from now until the load ends: no send (O-2)
            yield declared.load(*values)            # what the dialog is about, read now it is open (G71)

    async def _ui_arm_guarded(self, handler: Any, values: list, keyed: bool) -> bool:
        """Arm a key for a handler the open dialog guards (its load, a button of it) with the dialog's values: through
        the dialog's own key when it has one (``False`` when that is no longer current), else at once."""
        from lex.lex_app.reflex.ui import handlers, review

        if keyed:
            return await self._ui_arm_run(handler, values)
        session = await context.resolve(self)
        review.arm_for(tab=session.tab, owner=session.user.id, job=handlers.load_id(handler),
                       call=_guarded_call(handler, values))
        return True

    @rx.event
    async def ui_dialog_press(self, dialog: str, number: int):
        """A button inside the open ``ui.dialog`` was pressed (G73): its handler runs with the dialog's values.

        Only the dialog's id and the button's place come from the browser: the handler is the one the dialog was
        declared with, the values those the server holds for the open dialog. It runs only while that dialog is open,
        for the person it was opened for, and not once a ``once=True`` dialog was written; the dialog's check runs
        again first (a refusal closes it, as a send's does), and the handler starts only by spending the key armed
        here -- its event sent straight runs nothing. The dialog stays open: nothing is sent.
        """
        from lex.lex_app.reflex.ui import forms, handlers
        from lex.lex_app.reflex.ui.pages import dialogs

        declared = dialogs.registered(dialog)
        place = forms.whole(number, 1000)
        if declared is None or self.ui_asking != dialog or place is None or place >= len(declared.buttons):
            return
        if str(self._ui_dialog_for or "") != context.user_id_of(self) or self.ui_dialog_written == dialog:
            return
        args = list(self._ui_dialog_args)
        if declared.check is not None:
            events, passed = await handlers.run_check(self, declared.check, args, name=declared.name)
            for event in events:
                yield event
            if not passed:
                self._ui_drop_key()
                self._ui_close_asking()
                return
        handler = declared.buttons[place].handler
        if not await self._ui_arm_guarded(handler, args, dialogs.keyed(declared)):
            for event in self._ui_no_longer_current():
                yield event
            return
        yield handler(*args)

    @rx.event
    async def ui_dialog_next(self):
        """A handler of this tab returned ``ui.open_dialog(DIALOG, *values)``: that dialog opens now, as its button
        would open it -- its check first, its key -- on the page this tab shows.

        Nothing comes from the browser: the dialog and its values were kept in this tab's state by the handler's run
        and are taken back here once, for the person it ran for; sent straight, this event opens nothing. A dialog
        the page does not hold (no button opens it, it is not in the page's ``overlays=``) opens nothing: the person
        reads lex-app's standard sentence and the log names the dialog.
        """
        import logging

        from lex.lex_app.reflex.ui import handlers, results
        from lex.lex_app.reflex.ui.pages import dialogs

        pending, self._ui_dialog_next = list(self._ui_dialog_next), []
        if len(pending) != 4 or str(pending[3]) != context.user_id_of(self):
            return                                  # nothing left, or left for another person of the tab
        name, title, values = str(pending[0]), pending[1], pending[2]
        found = dialogs.on_page(name, str(self._ui_page or ""))
        if found is None:
            logging.getLogger(__name__).error(
                "lex.ui: a handler opened the dialog %r with ui.open_dialog, and the page %r does not hold it. "
                "Give the page a button that opens it, or list it in the page's overlays=[...].", title,
                self._ui_page)
            for event in results.to_events([results.Toast(handlers.refused_words(), "warning")]):
                yield event
            return
        ident, declared = found
        async for event in self._ui_opening(ident, declared, list(values or [])):
            yield event

    @rx.event
    async def ui_form_live(self, form: str, values: dict | None = None, start: bool = False):
        """A live form (a field's ``on_change=``, ``ui.form(missing=True)``) holds ``values`` now: sent by the page
        when it mounts (``start``) and 300 ms after the person last changed it.

        Only the form's id and its values come from the browser: the server finds the form, works out what is still
        missing, and which fields changed since the tab last sent it, and hands on those fields' handlers, which read
        the values by their fields' rules.
        """
        from lex.lex_app.reflex.ui import forms

        found = forms._LIVE.get(str(form or "")) if isinstance(form, str) else None
        owner = await self.get_state(found.receiver.state) if found is not None else None   # its rows and options
        return forms.live_event(self, form, values, start is True, owner) or None

    @rx.event
    async def ui_dialog_submit(self, dialog: str, values: dict | None = None):
        """A ``ui.dialog`` was sent: only the open one, with the values held for it, after its check passed again.

        The browser sends the dialog's id and what was entered; the submit, its leading values and the check are
        the server's. With a check, the submit runs only by spending the key armed here: an event sent straight to
        it, or one whose check now refuses, runs nothing. With ``acknowledge=``, every box of the list the server
        copied when the dialog opened must be ticked, and that list must be what the check works out again.
        """
        from lex.lex_app.reflex.ui import forms, handlers, runs
        from lex.lex_app.reflex.ui.pages import dialogs

        declared = dialogs.registered(dialog)
        if declared is None or declared.submit is None or self.ui_asking != dialog:
            return
        if declared.once and self.ui_dialog_written == dialog:
            return                                  # written once for this opening: a second send runs nothing
        if declared.stays_open and dict(self.ui_running).get(runs.key_of(declared.submit)):
            from lex.lex_app.reflex.ui import results

            # Its job runs (for this dialog, or another sharing it): one send at a time (G89), and the toast says why
            # nothing happened (R-2).
            for event in results.to_events([results.Toast(results.message(
                    *DIALOG_RUNNING, words=runs.words_of(declared.submit.fn)), "warning")]):
                yield event
            return
        if declared.load is not None and (self.ui_dialog_reading == dialog or
                                          dict(self.ui_running).get(runs.key_of(declared.load))):
            from lex.lex_app.reflex.ui import results

            for event in results.to_events([results.Toast(results.message(*DIALOG_READING), "warning")]):
                yield event                         # what it reaches is still being read: nothing is sent
            return
        if declared.disabled is not None:           # the submit waits while the state says so (G84): read here
            from lex.lex_app.reflex.ui import results
            from lex.lex_app.reflex.ui.pages.parts import state_field

            holder_cls, name = state_field(declared.disabled[0])
            if getattr(await self.get_state(holder_cls), name, False):
                for event in results.to_events([results.Toast(declared.disabled[1], "warning")]):
                    yield event
                return
        args = list(self._ui_dialog_args)
        given = dict(values or {}) if isinstance(values, dict) else {}
        if declared.acknowledge is not None:     # lex.ui's own box group: a name no field of the project's can take
            name = f"{runs.key_of(declared.submit)}|{dialogs.TICKS}"
            kept = {one: text for one, text in dict(self.ui_invalid).items() if one != name}
            if not dialogs.all_ticked(given.pop(dialogs.TICKS, None), len(self.ui_asking_ticks)):
                self.ui_invalid = {**kept, name: forms._say("ticks", "Tick each box to continue.")}
                return
            self.ui_invalid = kept
        if declared.check is not None:
            events, passed = await handlers.run_check(self, declared.check, args, name=declared.name)
            for event in events:
                yield event
            if not passed:
                self._ui_drop_key()
                self._ui_close_asking()
                return
            if declared.acknowledge is not None and await dialogs.ticks_of(self, declared) != list(
                    self.ui_asking_ticks):        # a finding came or went: what was ticked is not what holds now
                for event in self._ui_no_longer_current():
                    yield event
                return
        if dialogs.keyed(declared) and not await self._ui_arm_run(declared.submit, args, sending=True):
            for event in self._ui_no_longer_current():
                yield event
            return
        yield declared.submit(*args, given)

    @rx.event
    async def ui_confirm(self, dialog: str, values: dict | None = None):
        """A ``ui.confirm(acknowledge=)`` dialog was confirmed: count its ticks here, then hand the handler on.

        Only while that dialog is the open one; the handler and the number of boxes are the server's (as the page
        was built), the values passed on those held for the open dialog. A box missing: its message, and the
        dialog stays open. The handler runs only by spending the key armed here: an event sent straight to it
        runs nothing.
        """
        from lex.lex_app.reflex.ui import forms, runs
        from lex.lex_app.reflex.ui.pages import forms as page_forms

        held = page_forms.acknowledged(dialog)
        if held is None or self.ui_asking != dialog:
            return None
        handler, boxes = held
        given = dict(values or {}) if isinstance(values, dict) else {}
        key = runs.key_of(handler)
        missing = [index for index in range(boxes) if given.get(f"ack_{index}") not in forms._YES]
        kept = {name: text for name, text in dict(self.ui_invalid).items() if not name.startswith(f"{key}|ack_")}
        if missing:
            words = forms._say("tick", "Tick this box to continue.")
            self.ui_invalid = {**kept, **{f"{key}|ack_{index}": words for index in missing}}
            return None
        if not await self._ui_arm_run(handler):
            return self._ui_no_longer_current()
        args = list(self.ui_asking_args)
        self.ui_invalid = kept
        self._ui_drop_key()
        self.ui_asking, self.ui_asking_args = "", []
        return handler(*args)

    @rx.event
    def ui_reveal(self, section: str):
        """``ui.reveal``: the hidden section ``section`` (its id) shows, and is scrolled into view -- by the section
        itself as it is drawn (this update arrives before it exists); one already shown is scrolled to from here."""
        anchor = str(section or "")[:200]
        if not anchor:
            return None
        if anchor in self.ui_revealed:
            return rx.scroll_to(anchor)
        self.ui_revealed = [*self.ui_revealed, anchor][-50:]       # what a page can hold, not what is sent
        return None

    @rx.event
    def ui_conceal(self, section: str):
        """A revealed section's Close: it is hidden again."""
        self.ui_revealed = [one for one in self.ui_revealed if one != section]

    @rx.event
    def ui_row_removed(self, key: str, form: str, rows: str, number: int):
        """A ``ui.repeat`` row was removed in the browser (M-r1-2): what the server holds for its number -- its
        fields' problems (``ui_invalid``) and the live form's last digests of it -- goes, so a row given that number
        again starts clean. It only forgets this tab's own marks for that row."""
        from lex.lex_app.reflex.ui import forms

        place = forms.whole(number, 1000)
        if place is None or not all(isinstance(one, str) and one for one in (key, form, rows)):
            return
        prefix = f"{rows}.{place}."
        invalid = {name: text for name, text in dict(self.ui_invalid).items()
                   if not name.startswith(f"{key}|{prefix}")}
        if invalid != dict(self.ui_invalid):
            self.ui_invalid = invalid
        seen = dict(self._ui_live_seen)
        mine = seen.get(form)
        if isinstance(mine, dict) and any(str(name).startswith(prefix) for name in mine):
            seen[form] = {name: digest for name, digest in mine.items() if not str(name).startswith(prefix)}
            self._ui_live_seen = seen

    @rx.event
    def ui_ask_close(self, open: bool = False):  # noqa: A002 - the name Radix gives the value
        """The open dialog was answered or dismissed: its ``on_dismiss=`` runs when it was dismissed unsent (G86)."""
        if not open:
            dismissed = self._ui_dismissed()
            self._ui_drop_key()
            self._ui_close_asking()
            return dismissed or None

    def _ui_dismissed(self) -> list:
        """The open dialog's ``on_dismiss=`` handler as an event, when it closes unsent; ``[]`` otherwise (none open,
        none declared, or a ``once=True`` dialog already written)."""
        from lex.lex_app.reflex.ui.pages import dialogs

        asking = str(self.ui_asking or "")
        declared = dialogs.registered(asking) if asking else None
        if declared is None or declared.on_dismiss is None:
            return []
        if declared.once and str(self.ui_dialog_written or "") == asking:
            return []
        if declared.submit is not None:
            from lex.lex_app.reflex.ui import handlers, review, runs

            if dict(self.ui_running).get(runs.key_of(declared.submit)):
                return []                           # its send is running: a dismiss never follows a write (I-r1-2)
            # A send not started yet ends here: its armed start runs nothing, so the dismissal is the one outcome.
            tab, owner, job = (str(self.router.session.client_token or ""), context.user_id_of(self),
                               handlers.load_id(declared.submit))
            review.cancel_armed(tab=tab, owner=owner, job=job)
            if review.sending(tab=tab, owner=owner, job=job):
                return []                           # a job's start took the send, not yet running: it ends first (M-r2-1)
        return [declared.on_dismiss()]


    @rx.event
    def ui_search(self, field: str, text: str = "", values: dict | None = None):
        """A searched choice opened (``text`` is ``""``), or the user typed into it: offer the matches.

        Only the field's id comes from the browser: the rows handler that searches is looked up in
        the server's registry, and runs as the user. This records the search, in order with the
        tab's other events; :meth:`ui_search_run` runs it without holding the tab.
        """
        from lex.lex_app.reflex.ui import forms

        return forms.ask(self, field, text, values)

    @rx.event(background=True)
    async def ui_search_run(self, field: str, number: int):
        """Run the search ``number`` of ``field``; its matches count only while it is the field's latest."""
        from lex.lex_app.reflex.ui import forms

        number = forms.whole(number)
        if number is not None:                      # a made-up number is no search this tab asked
            await forms.search(self, str(field), number)

    @rx.event(background=True)
    async def ui_upload(self, chunks: rx.UploadChunkIterator, field: str = "", visit: int = 0):
        """A file field's drop: the files arrive in chunks (Reflex's chunked upload) and are staged in the field's
        workspace area, never in Reflex's upload folder. Only the field's id and the visit come from the browser;
        what the field takes is the server's (``uploads``)."""
        from lex.lex_app.reflex.ui import forms, uploads

        # A visit that is no number is no visit: -1 matches none, so nothing is staged (and nothing fails).
        visit = forms.whole(visit)
        await uploads.receive(self, chunks, str(field or ""), -1 if visit is None else visit)

    @rx.event
    def ui_upload_remove(self, field: str, file: str):
        """A file field's Remove: the file goes now."""
        from lex.lex_app.reflex.ui import uploads

        uploads.remove(self, str(field or ""), str(file or ""))

    @rx.event
    def ui_draft_keep(self, form: str, values: dict, sent: Any = None, path: Any = None):
        """A form with ``draft=True`` holds this now: kept as its draft for this tab, person and address -- only the
        names of its draft fields, bounded (:mod:`drafts`), bound to whoever is signed in on the tab (as a
        ``ui.private`` value: another person never reads it). ``sent`` and ``path`` are the form's sends and the
        address when the browser took the values: a keep older than the last send, or of another address, is
        ignored."""
        from lex.lex_app.reflex.ui import drafts

        drafts.keep(self, str(form or ""), values, sent, path)

    @rx.event
    def ui_draft_ask(self, form: str, path: str = ""):
        """A form with ``draft=True`` was drawn, or its page moved to another address: always answered -- the
        draft of this tab, person and address, from which the browser draws the form, or none (``null``), and the
        browser forgets any draft it held for that form at that address."""
        from lex.lex_app.reflex.ui import drafts

        key = str(form or "")
        found = drafts.of(self, key, path or None)      # the address the browser asked for, never the last opened
        return rx.call_script(drafts.fill_script(key, found, drafts.clean_path(path) or drafts._address(self)))

    @rx.event
    def ui_draft_drop(self, form: str):
        """The guard's Discard: the form's draft goes."""
        from lex.lex_app.reflex.ui import drafts

        drafts.drop(self, str(form or ""))

    @rx.event
    async def ui_step_open(self, step: int):
        """A click on a step of the page's ``ui.steps``: opened unless it is locked (its reason is a toast)."""
        from lex.lex_app.reflex.ui import forms
        from lex.lex_app.reflex.ui.pages import steps

        index = forms.whole(step, 1000)
        return [] if index is None else await steps.open_step(self, index)

    @rx.event
    def ui_step_back(self, key: str):
        """A wizard's Back button: the step before, with what was entered kept."""
        self.ui_step = {**dict(self.ui_step), key: max(int(dict(self.ui_step).get(key, 0)) - 1, 0)}


def error_title() -> Any:
    """The browser tab's title of ``/ui-error``: a missing page's (Reflex's not-found title) when the page is told it
    is missing -- a load's ``ui.NotFound``, or a refusal with ``ui.frame(denied_as_missing=True)`` -- else "This page
    could not be opened"."""
    from lex.lex_app.reflex.shell import not_found_title

    return rx.cond(State.ui_error.get("kind", "error") == "missing", not_found_title(),
                   "This page could not be opened")


def error_page() -> rx.Component:
    """What ``/ui-error`` shows: why the page could not be opened, a reference, and a way back.

    A page told it is missing (kind ``"missing"``) shows what lex-app's not-found page shows: "Page not found", and
    the load's ``ui.NotFound`` sentence or, without one, the not-found page's own.
    """
    import rfds

    from lex.lex_app.reflex.shell import denied_notice, lex_chrome, not_found_notice
    from lex.lex_app.reflex.ui.pages import frame
    from lex.lex_app.reflex.ui.pages.parts import say

    retry = rfds.link("Try again", href=State.ui_error.get("path", "/"))
    title = State.ui_error.get("title", "This page could not be opened")
    message = State.ui_error.get("message", "Try again.")
    kind = State.ui_error.get("kind", "error")
    return lex_chrome(rfds.page(
        rfds.page_header(title=rx.cond(kind == "missing", say("Page not found"), say("This page could not be opened")),
                         path=ERROR_ROUTE),
        rx.cond(
            kind == "missing",                      # ui.NotFound in the page's load, or a refusal shown as missing
            rx.cond(message.to(str) != "", not_found_notice(description=message.to(str)), not_found_notice()),
            rx.cond(
                kind == "denied",
                # the refusal's sentence and the project's way out; or, refused as missing, what a missing page says
                not_found_notice() if frame.current().denied_as_missing else denied_notice(message=message.to(str)),
                rfds.empty_state(kind="error", title=title, description=message, primary_action=retry),
            ),
        ),
    ))


error_page.__lex_built__ = True       # lex-app's own page, not learned as an app page


#: lex-app's own page: the opener of ``declare.opens_raw_pages`` is never added to it.
error_page.__lex_own_page__ = True
