"""Steps on a page: ``ui.steps``, a page step (``ui.step(title, body=[...])``) and ``ui.next_bar``.

A page that walks the person through a process shows the steps with their marks (done, locked with its reason, the
open one), the open step's body only, and at the page's bottom a bar with what to do next. The open step is the
server's (``State.ui_steps``) and is kept in the address (``?step=<the step's title as an id>``), so a reload or a
link opens it; a locked step is refused on the server, whichever way it is asked for -- a click on the list, a link,
``ui.goto("?step=review")``, Back.
"""

from __future__ import annotations

import dataclasses
from typing import Any, ClassVar
from urllib.parse import parse_qsl, urlencode, urlsplit

import reflex as rx

from lex.lex_app.reflex.ui.pages import kinds, tables, vocab
from lex.lex_app.reflex.ui.pages.parts import Build, Part, called, say, slug, state_field, take

#: RFDS's stepper draws 2 to 25 steps.
MOST_STEPS = 25


@dataclasses.dataclass(frozen=True)
class Spec:
    """The steps of one page as the server knows them."""

    route: str
    query: str
    ids: tuple                      # each step's id (its title, slugged), in order
    titles: tuple
    locked: tuple                   # per step: (state full name, field) of its reason, or None


#: Page route -> its steps. Filled when a page is built; the browser names only a step's index or id.
_STEPS: dict[str, Spec] = {}


def of(route: str) -> Spec | None:
    return _STEPS.get(str(route or ""))


def _source(var: Any, kind: type = str) -> tuple[str, str] | None:
    """(the state's full name, the field) a step's ``locked=`` (``kind`` str) or ``done=`` (bool) is read from on
    the server: only a field or a computed var of that type, which the server reads as the browser shows it."""
    found = state_field(var, kind)
    return None if found is None else (found[0].get_full_name(), found[1])


async def why_locked(state: Any, spec: Spec, index: int) -> str:
    """The reason the step ``index`` is locked for this tab now; ``""`` when it may be opened."""
    source = spec.locked[index]
    if source is None:
        return ""
    name, field = source
    cls = rx.State.get_class_substate(name)
    owner = await state.get_state(cls)
    return str(getattr(owner, field, "") or "")


def _asked(spec: Spec, location: str) -> str | None:
    """The step the address asks for (``None`` when it names none)."""
    found = dict(parse_qsl(urlsplit(location).query)).get(spec.query)
    return None if found is None else str(found)


def _without(location: str, *names: str) -> str:
    """``location`` without its parameters ``names``, its query written one way (a browser's ``%2A`` and ``*``
    alike)."""
    parts = urlsplit(location)
    rest = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key not in names]
    return parts.path + (f"?{urlencode(rest)}" if rest else "")


def _searches(route: str) -> tuple:
    """The address parameters the page's ``ui.find(query=)`` boxes write as the person types: the page's own, never
    a step and never what decides a page. Their text is the server's (``State.ui_found``) during a visit, so they
    never tell one visit from another."""
    from lex.lex_app.reflex.ui.pages import finds

    return finds.params_of(route)


def same_address(route: str, one: str, other: str) -> bool:
    """Whether two addresses of the page ``route`` are the same visit's, however each query was encoded: equal but
    for the search text its ``ui.find(query=)`` boxes write (a reconnect after typing, whenever the box's script
    ran)."""
    ignored = _searches(route)
    return _without(one, *ignored) == _without(other, *ignored)


def only_moved(route: str, before: str, now: str) -> bool:
    """Whether the address went from ``before`` to ``now`` by its step alone (the same page, another step), the
    search text its ``ui.find(query=)`` boxes write aside: a step clicked before the box's script wrote the text to
    the address is the same visit."""
    spec = of(route)
    if spec is None or before == now:
        return False
    ignored = (spec.query, *_searches(route))
    return _without(before, *ignored) == _without(now, *ignored)


def address(location: str, name: str, step: str, route: str = "/") -> str:
    """``location`` with its step parameter ``name`` set to ``step``; on the page's ``route`` instead when the
    browser's path is no safe path of the dashboards (``links.safe_target``: ``/\\host`` is another site)."""
    from lex.lex_app.reflex.ui.pages.links import safe_target

    parts = urlsplit(location)
    rest = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key != name]
    path = parts.path if parts.path.startswith("/") and safe_target(parts.path, outside=False) else route
    return path + "?" + urlencode([*rest, (name, step)])


async def follow(state: Any, route: str, location: str, *, moved: bool) -> list:
    """The page ``route`` opened (``moved``: only its step changed): open the step the address asks for.

    A step that does not exist or is locked is refused: the step open before stays (on a new visit, the
    first), the address is put back to it, and a locked step's reason is a toast. Call holding the tab's lock.
    """
    from lex.lex_app.reflex.ui import results

    spec = of(route)
    if spec is None:
        return []
    shown = dict(state.ui_steps)
    current = shown.get(route) if moved else None
    asked = _asked(spec, location)
    events: list = []
    if asked is not None:
        if asked in spec.ids:
            reason = await why_locked(state, spec, spec.ids.index(asked))
            if not reason:
                current = asked
            else:
                events.extend(results.to_events([results.Toast(reason, "warning")]))
        if current != asked:                    # the address goes back to the step that stays open
            back = address(location, spec.query, current or spec.ids[0], route)
            state._ui_location = back
            events.append(rx.redirect(back, replace=True))
    current = current or spec.ids[0]
    if shown.get(route) != current:
        state.ui_steps = {**shown, route: current}
    return events


async def open_step(state: Any, index: int) -> list:
    """A click on a step of the page this tab shows: a locked one says why; any other asks for its address only.

    The step opens when the address arrives (``ui_open`` -> :func:`follow`), which checks the lock again: one way in.
    """
    from lex.lex_app.reflex.ui import handlers, results
    from lex.lex_app.reflex.ui.pages import finds

    spec = of(state._ui_page)
    if spec is None or not 0 <= int(index) < len(spec.ids):
        return []
    reason = await why_locked(state, spec, int(index))
    if reason:
        return results.to_events([results.Toast(reason, "warning")])
    here = finds.with_texts(state, state._ui_page, handlers._location(state))    # the search as the server holds it
    return [rx.redirect(address(here, spec.query, spec.ids[int(index)], state._ui_page))]


#: A handler's module-qualified id -> the (route, step index) of the page steps whose bodies hold it.
_GATED: dict[str, set] = {}
#: A handler's module-qualified id -> where pages hold it: ``("step", route, index)``, or ``("page", route)`` (a part
#: without a route: ``("page", "part:<name>")``).
_PLACED: dict[str, set] = {}


def forget(route: str) -> None:
    """The page at ``route`` is about to be built (again): drop what its last build recorded -- its steps, and the
    places and gates of the handlers it held -- so the new build records only what it holds now."""
    route = str(route or "")
    _STEPS.pop(route, None)
    for registry, matches in ((_PLACED, lambda place: place[1] == route), (_GATED, lambda place: place[0] == route)):
        for ident in list(registry):
            kept = {place for place in registry[ident] if not matches(place)}
            if kept:
                registry[ident] = kept
            else:
                registry.pop(ident)


def placed(ctx: Any, handler: Any, keyed: Any = None) -> None:
    """A page being built holds ``handler`` (a button's, a form's, a dialog's) where ``ctx`` is.

    A handler a step that can lock (``locked=``) holds is gated by it everywhere: so it may sit only in the steps of
    that page. Placed anywhere else too -- another page, outside the steps (the bar) -- the page is refused, in
    whichever order the two are built. ``keyed``: the list (``picks.Held``) whose item's key a keyed item's button
    hands the handler first; such a handler sits nowhere else either (:func:`picks.place_key`).
    """
    from lex.lex_app.reflex.ui import handlers

    if handler is None or getattr(getattr(handler, "fn", None), "__ui_kind__", "") not in ("action", "job"):
        return
    if not ctx.table_held:                    # a handler a table holds is used nowhere else (table_actions)
        from lex.lex_app.reflex.ui import picks, table_actions

        table_actions.placed(ctx, handler)
        if keyed is not None:                 # a keyed list's handler is used nowhere else (picks)
            picks.place_key(ctx, handler, keyed)
        else:
            picks.place_plain(ctx, handler)
    ident = handlers.load_id(handler)
    where = ("step", *ctx.step) if ctx.step else ("page", ctx.route or f"part:{ctx.page}")
    places = _PLACED.setdefault(ident, set())
    places.add(where)
    if ctx.step:
        _GATED.setdefault(ident, set()).add(tuple(ctx.step))
    lockable = sorted((place[1], place[2]) for place in places if place[0] == "step" and of(place[1]) is not None
                      and place[2] < len(of(place[1]).locked) and of(place[1]).locked[place[2]] is not None)
    if not lockable:
        return
    routes = {route for route, _ in lockable}
    elsewhere = sorted(str(place[1]) for place in places if not (place[0] == "step" and place[1] in routes))
    if elsewhere:
        route, index = lockable[0]
        places.discard(where)
        raise ctx.fail(f"`{handler.fn.__ui_key__}` is held by the step `{of(route).titles[index]}` of `{route}`, "
                       f"which can be locked, and also by {elsewhere[0]}.",
                       "A locked step's handlers are refused on the server wherever they are used: give the step "
                       "its own handler (a method of a few lines calling the shared one).")


def handlers_in(part: Any) -> list:
    """The lex.ui actions and jobs ``part`` holds: its buttons', their dialogs' (check and submit), its menus', its
    tables' row actions (asked for one row)."""
    from reflex.event import EventHandler, EventSpec

    found: list = []
    seen: set[int] = set()

    def walk(one: Any) -> None:
        if isinstance(one, (list, tuple)):
            for item in one:
                walk(item)
            return
        if isinstance(one, EventSpec):
            one = one.handler
        if isinstance(one, EventHandler):
            if getattr(one.fn, "__ui_kind__", "") in ("action", "job"):
                found.append(one)
            return
        if not dataclasses.is_dataclass(one) or isinstance(one, (type, rx.Var, rx.Component)) or id(one) in seen:
            return
        seen.add(id(one))
        for field in dataclasses.fields(one):
            value = getattr(one, field.name)
            if field.name == "row_actions" and callable(value):
                try:
                    value = value(rx.Var("lexRow", _var_type=dict))
                except Exception:  # noqa: BLE001 - not a row it can answer here
                    continue
            walk(value)

    walk(part)
    return found


async def gate(state: Any, fn: Any) -> str:
    """Why the handler whose body is ``fn`` may not run now: every page step whose body holds it is locked (the
    reason of the first). ``""`` when one of them is open, or no step holds it."""
    return await gate_of(state, f"{fn.__module__}.{fn.__qualname__}")


async def gate_of(state: Any, ident: str) -> str:
    """:func:`gate` for the handler whose module-qualified id is ``ident`` (a file field's receiving handler)."""
    places = _GATED.get(str(ident))
    if not places:
        return ""
    first = ""
    for route, index in sorted(places):
        spec = of(route)
        if spec is None:
            return ""
        reason = await why_locked(state, spec, index)
        if not reason:
            return ""
        first = first or reason
    return first


def _lead_button(parts: list, leads: bool) -> list:
    """A step's parts with its main action drawn as the primary (blue) button: the first button of the body that is
    not a danger -- one primary per step (batch S, S9). Not when the step's form leads (``ui.fields``: its submit is
    the primary) or the steps' next bar does (``ui.steps(bar=)``: its button is). A copy: the parts are the author's."""
    from lex.lex_app.reflex.ui.pages.forms import Fields

    if not leads or any(isinstance(part, Fields) for part in parts):
        return parts
    first = next((part for part in parts if isinstance(part, vocab.Button) and part.tone != "danger"
                  and part.to is None), None)
    if first is None or first.primary:
        return parts
    return [dataclasses.replace(part, primary=True) if part is first else part for part in parts]


@dataclasses.dataclass(eq=False)
class NextBar(Part):
    ui_name: ClassVar[str] = "next_bar"

    sentence: Any
    button: Any
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        from rfds.components.inputs import form_actions

        if not isinstance(self.button, vocab.Button):
            raise ctx.fail(f"`ui.next_bar` got {called(self.button)} as its button.",
                           "Give it one `ui.button(\"Continue\", State.handler)`: the step's next action.")
        if self.button.tone == "danger":
            raise ctx.fail("`ui.next_bar`'s button has the tone danger.",
                           "The bar's button is the step's next action, never a destructive one: put that in the body, "
                           "with `confirm=`.")
        button = dataclasses.replace(self.button, primary=True).build(ctx)
        return form_actions(rx.text(say(self.sentence), custom_attrs={"data-lex-next": "sentence"}), button,
                            sticky=True, custom_attrs={"data-lex-next-bar": "true"})


def next_bar(sentence: Any, button: Any, *, visible: Any = None) -> NextBar:
    """The bar at the page's bottom that says what to do next, with its one button:
    ``ui.next_bar(State.next_words, ui.button("Send the plan", State.send))``.

    RFDS's sticky action bar: it stays in view while the page scrolls. ``sentence`` is a sentence or a state
    value (what the step is waiting for, "3 of 5 reviewed"); the button is the step's next action, drawn as
    the page's primary button -- its handler may move on with ``return ui.goto("?step=review")``. Use it under
    ``ui.steps(bar=)``; for several actions, put them in the step's body. The way out:
    ``rfds.form_actions(..., sticky=True)`` in a ``ui.custom_block``.
    """
    return NextBar(sentence, button, visible)


@dataclasses.dataclass(eq=False)
class Steps(Part):
    nests: ClassVar[bool] = True

    steps: tuple
    query: str = "step"
    bar: Any = None
    label: Any = None
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        import rfds
        from rfds.components.navigation import StepSpec, stepper

        from lex.lex_app.reflex.ui.pages.forms import Fields, Step
        from lex.lex_app.reflex.ui.state import State

        route = ctx.route or ctx.address    # a @ui.page's, or the page holding an embedded part (ui.embed)
        if not route:
            raise ctx.fail("`ui.steps` stands where there is no address (a dashboard, a part embedded in a page "
                           "lex-app does not build).",
                           "Steps keep the open one in the address: put them on a `@ui.page`, or embed them in a "
                           "raw `lex_page`.")
        given = take(ctx, list(self.steps), (Step,), "`ui.steps([...])` holds `ui.step(title, body=[...])`s.")
        if not 2 <= len(given) <= MOST_STEPS:
            raise ctx.fail(f"`ui.steps` has {len(given)} step(s).",
                           f"Give it 2 to {MOST_STEPS} `ui.step(title, body=[...])`s; one step is a section.")
        for one in given:
            if one.fields:
                raise ctx.fail(f"the step `{one.title}` has `fields=`, a wizard's step, in `ui.steps`.",
                               "A page step shows a body: `ui.step(title, body=[...])`; a wizard is "
                               "`ui.form(steps=[ui.step(title, fields=[...])])`.")
        ids = [slug(one.title) for one in given]
        twice = sorted({ident for ident in ids if ids.count(ident) > 1})
        if twice:
            raise ctx.fail(f"two steps are both called `{twice[0]}`.", "Give each step its own title.")
        for one in given:                   # read on the server as the browser shows them: a field or computed var
            for name, value, kind, words in (("done", one.done, bool, "yes/no"), ("locked", one.locked, str, "text")):
                if value is not None and _source(value, kind) is None:
                    example = "chosen" if name == "done" else "why_review_waits"
                    raise ctx.fail(f"the step `{one.title}` has `{name}=` {called(value)}.",
                                   f"`{name}=` is a field or a computed var of a state, of {words} "
                                   f"(`{name}=PlanState.{example}`): the server reads it as the browser shows it. "
                                   f"For a value worked out from others (an `rx.cond`, a comparison, an item of a "
                                   f"dict), write a computed var: `@rx.var def {example}(self) -> "
                                   f"{kind.__name__}: ...`.")
        known = of(route)
        spec = Spec(route, self.query, tuple(ids), tuple(one.title for one in given),
                    tuple(_source(one.locked) for one in given))
        if known is not None and known != spec:
            raise ctx.fail("the page has a second `ui.steps`.", "A page walks through one set of steps: put the other "
                                                                "process on a page of its own.")
        _STEPS[route] = spec
        for number, one in enumerate(given):       # every step holding a handler counts for its gate
            for handler in handlers_in(list(one.body)):
                placed(dataclasses.replace(ctx, step=(route, number)), handler)
        open_id = State.ui_steps.get(route, ids[0]).to(str)
        listed = rx.Var.create(ids)
        index = rx.Var(_js_expr=f"Math.max(0, ({listed}).indexOf({open_id}))", _var_type=int,
                       _var_data=rx.vars.VarData.merge(open_id._get_all_var_data(), listed._get_all_var_data()))
        marks: list = []
        for number, one in enumerate(given):
            locked = one.locked.to(str) if one.locked is not None else rx.Var.create("")
            done = one.done.to(bool) if one.done is not None else rx.Var.create(False)
            data = rx.vars.VarData.merge(locked._get_all_var_data(), done._get_all_var_data(),
                                         index._get_all_var_data())
            marks.append(rx.Var(_js_expr=f"(({index}) === {number} ? 'current' : (({locked}) ? 'locked' : "
                                         f"(({done}) ? 'complete' : 'upcoming')))", _var_type=str, _var_data=data))
        statuses = rx.Var(_js_expr="[" + ", ".join(str(one) for one in marks) + "]", _var_type=list[str],
                          _var_data=rx.vars.VarData.merge(*[one._get_all_var_data() for one in marks]))
        listing = kinds._rfds(ctx, lambda: stepper(
            [StepSpec(id=f"step-{ident}", label_id=one.title, label_default=one.title)
             for ident, one in zip(ids, given)], current=index, statuses=statuses,
            on_step_click=State.ui_step_open, label=say(self.label) if self.label is not None else say("Steps")))
        # One quiet line under the list: why the next locked step after the open one waits -- where the person goes
        # next. The stepper marks every locked step "Locked"; a click on one says its own reason.
        reasons: list = []
        ahead: Any = None                           # the words of the first locked step after the open one, or ""
        shows: Any = None
        for number in reversed(range(len(given))):
            one = given[number]
            if one.locked is None:
                continue
            why = one.locked.to(str)
            waits = rx.Var(_js_expr=f"((({index}) < {number}) && !!({why}))", _var_type=bool,
                           _var_data=rx.vars.VarData.merge(index._get_all_var_data(), why._get_all_var_data()))
            words = say("{step}: {why}", step=one.title, why=why)
            ahead = words if ahead is None else rx.cond(waits, words, ahead)
            shows = waits if shows is None else rx.Var(
                _js_expr=f"(({waits}) || ({shows}))", _var_type=bool,
                _var_data=rx.vars.VarData.merge(waits._get_all_var_data(), shows._get_all_var_data()))
        if ahead is not None:
            reasons.append(rx.cond(shows, rx.el.p(ahead, class_name="rfds-field-hint",
                                                  custom_attrs={"data-lex-step-locked": "next"})))
        bodies: list = []
        for number, one in enumerate(given):
            at = dataclasses.replace(ctx.at(f"{ctx.slot}.steps[{number}].body" if ctx.slot
                                            else f"steps[{number}].body"), step=(route, number))
            parts = take(at, list(one.body), (*vocab.CONTENT, tables.Table, Fields),
                         "A step's `body=` holds what a section holds: `ui.text`, `ui.table`, `ui.button`, "
                         "`ui.fields`...")
            parts = _lead_button(parts, self.bar is None)
            shown = rfds.stack(*kinds._stacked(at, parts), custom_attrs={"data-lex-step": ids[number]})
            if one.locked is not None:      # opened before it locked (or from an old address): its reason instead
                shown = rx.cond(one.locked.to(str) != "", rfds.inline_message(one.locked.to(str), tone="info"), shown)
            bodies.append(rx.cond(open_id == ids[number], shown))
        whole: list = [listing, *reasons, *bodies]
        if self.bar is not None:
            if not isinstance(self.bar, NextBar):
                raise ctx.fail(f"`ui.steps(bar=)` got {called(self.bar)}.",
                               "Give it `ui.next_bar(sentence, ui.button(...))`.")
            whole.append(self.bar.build(ctx.at(f"{ctx.slot}.bar" if ctx.slot else "bar")))
        return rfds.stack(*whole, custom_attrs={"data-lex-steps": self.query})


def steps(items: Any, *, query: str = "step", bar: Any = None, label: Any = None, visible: Any = None) -> Steps:
    """A process walked through on one page, a step at a time: ``ui.steps([ui.step("Choose the plan",
    body=[...], done=PlanState.chosen), ui.step("Review", body=[...], locked=PlanState.why_review_waits)],
    bar=ui.next_bar(PlanState.next_words, ui.button("Continue", PlanState.go_on)))``.

    The step list (RFDS's stepper) marks each step done (``done=`` a state value that is true), locked
    (``locked=`` a state value holding the reason, ``""`` when open) or open. One quiet line under the list says
    why the next locked step after the open one waits; a click on a locked step says its own reason.
    Each is a field or a computed var -- ``done=`` of yes/no, ``locked=`` of text -- which the server reads as
    the browser shows it; a value worked out from others (``rx.cond``, ``State.rows > 0``, ``State.reasons["x"]``)
    is refused when the page is built: write a computed var (``@rx.var def why_review_waits(self) -> str``).
    Only the open step's body is shown. The open step is in the address -- ``?step=review`` (``query=`` names
    the parameter; the step's id is its title in lower case, joined by dashes) -- so a reload or a link opens
    it, and the server refuses a locked one however it is asked for, with its reason. A person opens a step by
    clicking a done or the open one in the list; a handler moves on with ``return ui.goto("?step=review")``.
    ``bar=`` is RFDS's sticky bar at the page's bottom: one sentence and one button. One ``ui.steps`` per
    page, on a ``@ui.page`` or embedded in a raw ``lex_page`` (``ui.embed``): the address holds the open step,
    so a dashboard or a plain ``rx.page`` refuses them.

    A step's body may hold a form, ``ui.fields([...], submit=...)``: its submit, its buttons and its fields'
    ``on_change=`` handlers are the step's, refused while it is locked, and so is a file dropped on its fields.

    Use it for a tool whose work comes in stages the person returns to. For input entered once in steps, use a
    wizard (``ui.form(steps=[ui.step(title, fields=[...])])``). The way out: ``rfds.stepper`` in a
    ``ui.custom_block`` with an ``@ui.custom`` handler.
    """
    if not isinstance(query, str) or not query.isidentifier():
        raise TypeError(f"ui.steps(query=) is the address's parameter name, such as \"step\"; got {query!r}")
    return Steps(kinds._many(items), query, bar, label, visible)
