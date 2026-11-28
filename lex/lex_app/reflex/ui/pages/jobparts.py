"""Page parts of a job: its latest outcome (``ui.outcome``) and its review (``confirm=ui.review(...)``)."""

from __future__ import annotations

import dataclasses
from typing import Any, ClassVar

import reflex as rx

from lex.lex_app.reflex.data import RowsNotStored
from lex.lex_app.reflex.ui.pages.parts import Build, Part


class OutcomeView(RowsNotStored, rx.State):
    """The outcomes shown on the page: personal words, sent to the browser, never stored with the state.

    The jobs shown (``_keys``) are kept; their endings are read again from the person's area when the
    stored state left them out (``restore``, sent by ``tables.restorer`` when the page is hydrated).
    """

    rows_not_stored: ClassVar[bool] = True
    _NOT_STORED: ClassVar[dict] = {"endings": dict}
    #: Job key -> ``{"status", "message", "reference", "ended"}`` (``workspace.Ending.as_dict``).
    endings: dict[str, dict[str, str]] = {}
    _keys: list[str] = []

    @rx.event
    async def load(self, key: str = ""):
        """Read the latest outcome of each job shown (``key``: one more to show)."""
        from lex.lex_app.reflex.ui import context, handlers, workspace
        from lex.lex_app.reflex.ui.state import State

        if key and key not in self._keys:
            self._keys = [*self._keys, key]
        session = await context.resolve(self)       # the tab and person a job's area is kept for, as the job saw them
        tab, owner = session.tab, session.user.id
        interrupted = dict((await self.get_state(State)).ui_interrupted)
        shown: dict[str, dict[str, str]] = {}
        for one in self._keys:
            name = handlers._JOB_WORKSPACE.get(one)
            ending = workspace.ending_of(workspace.find(name, tab=tab, owner=owner) if name else None, one)
            if ending is not None:
                shown[one] = ending.as_dict()
            elif one in interrupted:
                shown[one] = {"status": "interrupted", "message": interrupted[one], "reference": "", "ended": ""}
        self.endings = shown
        self._rows_dropped = False
        yield          # an async generator, as RowsNotStored.restore reads it (``async for _ in self.load()``)


_TONE = {"done": "success", "failed": "danger", "stopped": "warning", "interrupted": "warning"}
_WORD = {"done": "Done", "failed": "Failed", "stopped": "Stopped", "interrupted": "Interrupted"}


@dataclasses.dataclass(eq=False)
class Outcome(Part):
    key: str
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        from lex.lex_app.reflex.ui.pages.parts import say
        from lex.lex_app.reflex.ui.pages.tables import restorer

        ending = OutcomeView.endings[self.key]
        status = ending["status"].to(str)
        # The reference is inside the message ("Something went wrong. Reference: X"): not shown twice.
        shown = rfds.cluster(
            rx.match(status, *[(word, rfds.lozenge(say(_WORD[word]), tone=_TONE[word])) for word in _WORD],
                     rx.fragment()),
            rx.text(ending["message"].to(str)),
            gap="2",
        )
        return rx.box(
            rx.cond(OutcomeView.endings.contains(self.key), shown, rx.fragment()),
            restorer(OutcomeView),
            on_mount=OutcomeView.load(self.key),
            width="100%",
        )


def outcome(job: Any, *, visible: Any = None) -> Outcome:
    """The latest outcome of ``job`` (a ``@ui.job`` declared with ``workspace=``): a status badge and its message.

    Done, failed (with its incident reference), stopped (with the job's own words) or interrupted by a
    server restart. It reaches the browser and is never stored with the state.
    """
    from lex.lex_app.reflex.ui import handlers, runs

    fn = getattr(job, "fn", job)
    if getattr(fn, "__ui_kind__", "") != "job":
        raise TypeError(f"ui.outcome() takes a @ui.job; got {job!r}")
    key = runs.key_of(job)
    if key not in handlers._JOB_WORKSPACE:
        raise TypeError(f"ui.outcome({key}): the job is declared without workspace=, so no outcome is recorded. "
                        f"Declare @ui.job(workspace=...), or show ui.failed({key}) and ui.running({key}).")
    return Outcome(key, visible)


_STALE = ("lex.ui.review.stale", "This review is no longer current. Open it again.")


def _as_text(value: Any, kind: str) -> str:
    """A reviewed fact's value as the dialog shows it: as it is, a number with thousands separators."""
    if kind in ("number", "money") and isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{value:,}"
    return "" if value is None else str(value)


def _call_of(handler: Any, args: list) -> str:
    """The call key of ``handler(*args)`` as the job will see it: Reflex converts each value to its hint first."""
    import inspect

    from lex.lex_app.reflex.ui import runs

    fn = handler.fn.__ui_fn__
    names = [name for name in inspect.signature(fn).parameters][1:]
    payload = dict(zip(names, args))
    try:
        from reflex_base.event.processor.base_state_processor import _transform_event_payload
        from reflex_base.utils import types

        payload = _transform_event_payload(payload, types.get_type_hints(handler.fn))
    except Exception:  # noqa: BLE001 - Reflex passes the values as they are when it cannot convert them
        pass
    return runs.call_key(fn, (), payload)


def _drop_key(session: Any, key: str, job: str) -> None:
    """End a review's key and remove its snapshot from the job's area."""
    from lex.lex_app.reflex.ui import handlers, results, workspace
    from lex.lex_app.reflex.ui import review as reviews

    reviews.cancel(key)
    name = handlers._JOB_WORKSPACE.get(job)
    area = workspace.find(name, tab=session.tab, owner=session.user.id) if name else None
    if area is not None:
        try:
            del area[("review", key)]
        except results.Refuse:            # the area went meanwhile: so did the snapshot
            pass


class ReviewView(RowsNotStored, rx.State):
    """The open review of a job (``@ui.job(confirm=ui.review(...))``): its facts, boxes, typed word and key.

    The facts are personal: they reach the browser and are never stored with the state. The key and the
    job's arguments are kept on the server (backend fields); the key itself is checked in :mod:`review`.
    """

    rows_not_stored: ClassVar[bool] = True
    _NOT_STORED: ClassVar[dict] = {"facts": list}
    asking: str = ""                        # the dialog shown, by its id; "" when none is
    title: str = ""
    facts: list[dict[str, str]] = []
    acknowledge: list[str] = []
    ticked: list[bool] = []
    type_word: str = ""
    typed: str = ""
    _key: str = ""
    _job: str = ""
    _args: list = []
    _opening: str = ""                      # the opening under way (its summary runs); "" once shown or cancelled

    @rx.var
    def ready(self) -> bool:
        """Every box ticked and the word typed: Confirm can be pressed (the server checks again)."""
        return len(self.ticked) == len(self.acknowledge) and all(self.ticked) and \
            (not self.type_word or self.typed.strip() == self.type_word)

    def _close(self, session: Any, *, spent: bool = False) -> None:
        """Close the review; unless the job is about to spend it, its key ends and its snapshot goes."""
        if self._key and not spent:
            _drop_key(session, self._key, self._job)
        self.asking, self.title, self.facts, self._key, self._job, self._args = "", "", [], "", "", []
        self._opening = ""
        self.acknowledge, self.ticked, self.type_word, self.typed = [], [], "", ""

    @rx.event(background=True)
    async def open(self, dialog: str, job: str, args: list):
        """Run the job's summary on the server, as the person, and issue the review's key."""
        import asyncio
        import contextlib
        import uuid

        from lex.lex_app.reflex.ui import context, handlers, results, workcopy, workspace
        from lex.lex_app.reflex.ui import review as reviews
        from lex.lex_app.reflex.ui.pages.vocab import Fact

        args = list(args or [])
        session = None
        try:
            state_cls, handler = handlers.job_handler(job)
            options = handler.fn.__ui_options__
            wanted = options.get("confirm")
            if not isinstance(wanted, reviews.Review):
                raise LookupError(f"@ui.job {job} has no confirm=ui.review(...)")
            requirements = options.get("requires")
            session, failure = await handlers._session(self, requirements)    # refused now, as the job would be
            if failure is not None:
                raise failure
            async with self:
                self._close(session)                      # one review open at a time: an earlier key ends
                self._opening = opening = uuid.uuid4().hex   # cleared by a cancel while the summary runs
                draft = workcopy.Draft(state_cls, workcopy.snapshot(await self.get_state(state_cls)))
            inv = context.Invocation(handler=f"{job}.review", kind="load", session=session,
                                     loop=asyncio.get_running_loop(), live=self, orm=requirements is not None)
            inv.drafts[state_cls] = draft             # the summary reads; what it changes is never written back
            named = wanted.summary                    # a method of the job's own state, or a plain function
            fn = getattr(state_cls, named, None) if isinstance(named, str) else named
            fn = getattr(fn, "fn", fn)                # a public method's name: Reflex made it an event handler
            if not callable(fn):
                raise TypeError(f"@ui.job {job}: ui.review(summary={named!r}) names no method of {state_cls.__name__}")
            answer = None
            async with contextlib.aclosing(handlers._drive(inv, "interactive", fn, draft, tuple(args), {})) as steps:
                async for step in steps:
                    if isinstance(step, handlers._Return):
                        answer = step.value
            if wanted.snapshot and not isinstance(answer, reviews.Summary):
                raise TypeError(f"{job}'s summary returns ui.summary(*facts, value=...) with snapshot=True; "
                                f"got {type(answer).__name__}")
            facts = answer.facts if isinstance(answer, reviews.Summary) else tuple(answer or ())
            if not all(isinstance(one, Fact) for one in facts):
                raise TypeError(f"{job}'s summary returns ui.fact(label, value) facts; got {facts!r}")
            shown = [{"label": str(one.label), "value": _as_text(one.value, one.kind)} for one in facts]
            key = reviews.issue(tab=session.tab, owner=session.user.id, job=job, call=_call_of(handler, args),
                                boxes=len(wanted.acknowledge), word=wanted.type_word)
            if wanted.snapshot:
                area = workspace.reach_for(options["workspace"], tab=session.tab, owner=session.user.id)
                area[("review", key)] = answer.value
        except Exception as exc:  # noqa: BLE001 - told as a toast; the dialog stays closed
            outcome = handlers._classify(f"{job}.review", exc, user=handlers._user_id(session))
            for event in results.to_events([handlers._toast(outcome)]):
                yield event
            return
        async with self:
            if self._opening != opening:              # cancelled (or opened again) while the summary ran
                _drop_key(session, key, job)
                return
            self._opening = ""
            self.asking, self.title, self.facts = dialog, wanted.title, shown
            self.acknowledge, self.ticked = list(wanted.acknowledge), [False] * len(wanted.acknowledge)
            self.type_word, self.typed = wanted.type_word or "", ""
            self._key, self._job, self._args = key, job, args
            self._rows_dropped = False

    @rx.event
    def tick(self, index: int, value: bool):
        ticked = list(self.ticked)
        if 0 <= index < len(ticked):
            ticked[index] = bool(value)
        self.ticked = ticked

    @rx.event
    def set_typed(self, value: str):
        self.typed = str(value)[:200]

    @rx.event
    async def confirm(self):
        """Confirm: the server checks the boxes and the word, arms the key, and starts the job with it."""
        from lex.lex_app.reflex.ui import context, handlers, results
        from lex.lex_app.reflex.ui import review as reviews

        if not self._key:
            return None                           # a second Confirm queued behind the first: already on its way
        session = await context.resolve(self)
        tab, owner = session.tab, session.user.id
        if not reviews.arm(self._key, tab=tab, owner=owner, ticked=sum(1 for one in self.ticked if one),
                           typed=self.typed):
            if reviews.live(self._key, tab=tab, owner=owner):
                return None                       # a box or the word is missing: the review stays open
            self._close(session)
            return results.to_events([results.Toast(results.message(*_STALE), "warning")])
        _, handler = handlers.job_handler(self._job)
        key, args = self._key, list(self._args)
        self._close(session, spent=True)
        return handler(*args, ui_review=key)

    @rx.event
    async def cancel(self, open: bool = False):  # noqa: A002 - the name Radix gives the value
        """The dialog closed without Confirm: its key ends."""
        from lex.lex_app.reflex.ui import context

        if not open:
            self._close(await context.resolve(self))

    @rx.event
    async def restore(self):
        """The page was hydrated again and the stored state left the facts out: the review must be opened again."""
        from lex.lex_app.reflex.ui import context

        if self._rows_dropped and self.asking:
            self._close(await context.resolve(self))
        self._rows_dropped = False


def review_dialog(ctx: Build, button: Any) -> list:
    """The review dialog of a button whose job has ``confirm=ui.review(...)``; returns the events that open it.

    One dialog per button as written, as :func:`forms.dialog` builds a button's question.
    """
    import rfds
    from rfds.components.inputs import form_actions

    from lex.lex_app.reflex.ui import handlers, runs
    from lex.lex_app.reflex.ui.pages import kinds
    from lex.lex_app.reflex.ui.pages.forms import _DIALOGS
    from lex.lex_app.reflex.ui.pages.parts import say, slug
    from lex.lex_app.reflex.ui.pages.tables import restorer

    handler = button.handler
    job = runs.key_of(handler)
    written = ("review", job, str(button.label), tuple(str(one) for one in button.args))
    if written in ctx.asked:
        return ctx.asked[written]
    wanted = handler.fn.__ui_options__["confirm"]
    if isinstance(wanted.summary, str):
        try:
            state_cls, _ = handlers.job_handler(job)
        except LookupError:
            state_cls = None
        if state_cls is not None and not callable(getattr(state_cls, wanted.summary, None)):
            raise ctx.fail(f"the job `{job}` of the button `{button.label}` is reviewed with "
                           f"`summary=\"{wanted.summary}\"`, which is no method of `{state_cls.__name__}`.",
                           "Name the method that returns the facts to review: `ui.review(\"...\", "
                           "summary=\"_plan_summary\")`, a method whose name starts with `_`.")
    ident = f"{slug(ctx.page)}-review-{next(_DIALOGS)}"
    facts = rfds.key_value(rx.foreach(ReviewView.facts, lambda fact: rfds.kv_item(fact["label"], fact["value"])))
    boxes = rx.foreach(ReviewView.acknowledge, lambda line, index: rfds.checkbox(
        checked=ReviewView.ticked[index], on_change=lambda value: ReviewView.tick(index, value),
        name="lex_review_ack", label=line))
    word = rx.cond(ReviewView.type_word != "", rfds.text_input(
        value=ReviewView.typed, on_change=ReviewView.set_typed, name="lex_review_word",
        label=say("Type {word} to confirm", word=ReviewView.type_word), autocomplete="off"))
    send = rfds.button(say(button.label), type="submit", disabled=~ReviewView.ready,
                       loading=runs.running(handler, *button.args[:1]),
                       intent="danger" if button.tone == "danger" else "primary")
    body = rfds.form(facts, boxes, word,
                     form_actions(send, rfds.button(say("Cancel"), on_click=ReviewView.cancel(False))),
                     id=ident, on_submit=lambda _values: ReviewView.confirm())
    shown = kinds._rfds(ctx, lambda: rfds.dialog(body, open=ReviewView.asking == ident,
                                                 on_open_change=ReviewView.cancel, title=ReviewView.title))
    ctx.overlays.append(shown)
    if ("review", "restorer") not in ctx.asked:   # once a page: a reconnect closes a review whose facts went
        ctx.asked[("review", "restorer")] = []
        ctx.overlays.append(restorer(ReviewView))
    ctx.asked[written] = [ReviewView.open(ident, job, list(button.args))]
    return ctx.asked[written]
