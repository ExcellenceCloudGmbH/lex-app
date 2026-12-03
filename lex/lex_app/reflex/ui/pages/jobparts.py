"""Page parts of a job: its latest outcome (``ui.outcome``) and its review (``confirm=ui.review(...)``)."""

from __future__ import annotations

import dataclasses
import datetime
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
    #: Job key -> ``{"status", "message", "reference", "ended"}`` (``workspace.Ending.as_dict``), and ``items``
    #: when the run returned ``ui.results``.
    endings: dict[str, dict[str, Any]] = {}
    _keys: list[str] = []

    @rx.event
    async def load(self, key: str = ""):
        """Read the latest outcome of each job shown (``key``: one more to show)."""
        from lex.lex_app.reflex.ui import context, handlers, workspace
        from lex.lex_app.reflex.ui.state import State

        # Only a job whose outcome is recorded (``workspace=``): a key from the browser names nothing else, and the
        # kept list never grows with what a script sends.
        if key and key in handlers._JOB_WORKSPACE and key not in self._keys:
            self._keys = [*self._keys, key]
        session = await context.resolve(self)       # the tab and person a job's area is kept for, as the job saw them
        tab, owner = session.tab, session.user.id
        ui_state = await self.get_state(State)
        interrupted = dict(ui_state.ui_interrupted)
        running = dict(ui_state.ui_running)
        shown: dict[str, dict[str, str]] = {}
        fetch: list[str] = []                       # ui.export(stored=) cards with nothing to show: read what is stored
        for one in self._keys:
            name = handlers._JOB_WORKSPACE.get(one)
            area = workspace.find(name, tab=tab, owner=owner) if name else None
            ending = workspace.ending_of(area, one)
            bound = handlers.export_record(one, session)
            if bound is not None and (bound == "" or ui_state._ui_page not in handlers._EXPORT_ROUTES.get(one, ())):
                continue                            # not the card's own page on a record: nothing shown, nothing dropped
            if ending is not None and bound is not None and ending.record != bound:
                workspace.drop_ending(area, one, ending)   # the card on another record: that outcome goes, with its file
                ending = None
            if ending is not None:
                shown[one] = ending.as_dict()
                if ending.file is not None and not workspace.still_staged(area, ending.file):
                    shown[one].pop("file", None)        # removed, or gone with its area: nothing to offer
            elif one in interrupted:
                shown[one] = {"status": "interrupted", "message": interrupted[one], "reference": "", "ended": ""}
            elif one in handlers._EXPORT_STORED and not running.get(one):
                fetch.append(one)
        self.endings = shown
        self._rows_dropped = False
        # an async generator, as RowsNotStored.restore reads it (``async for _ in self.load()``)
        yield [OutcomeView.stored(one) for one in fetch] if fetch else None

    @rx.event(background=True)
    async def stored(self, key: str):
        """A ``ui.export(stored=)`` card with nothing to offer: its method says what was stored earlier, run on the
        server as the person under the job's ``requires=``, on a read-only copy of its state. A file it returns is
        staged in the job's area and kept as the job's outcome (for this record), offered as a prepared one."""
        from lex.lex_app.reflex.ui import handlers

        key = str(key)
        if key not in handlers._EXPORT_STORED:      # only a card declared with stored=: a browser names nothing else
            return
        if await stored_file(self, key):
            yield OutcomeView.load()

    @rx.event
    async def download(self, key: str):
        """Download on a ``ui.export`` card: a fresh link to the file the job ``key`` last prepared, for this tab's
        person only (the route checks again). A file that has gone is refused in words."""
        from lex.lex_app.reflex import session as sessions
        from lex.lex_app.reflex.ui import context, handlers, private, results, workspace

        who = await context.resolve(self)
        name = handlers._JOB_WORKSPACE.get(str(key)) if str(key) in handlers._PREPARED else None
        area = workspace.find(name, tab=who.tab, owner=who.user.id) if name else None
        ending = workspace.ending_of(area, str(key))
        bound = handlers.export_record(str(key), who)
        if ending is not None and bound is not None and ending.record != bound:
            ending = None                           # another record's file: not offered on this one
        handle = ending.file if ending is not None else None
        try:
            if handle is None:
                raise private.Gone()
            path = workspace.issue_link(handle)
        except private.Gone:
            return results.to_events([results.Toast(results.message(
                "lex.ui.export.gone", "The file is no longer there. Prepare it again."), "warning")])
        return results.to_events([results.Download(sessions._backend_origin_of(self) + path, handle.name, None,
                                                   None, handle)])


#: The (area, job) pairs whose stored file is being read now: a second card load does not read it again meanwhile.
_FETCHING: set = set()


async def stored_file(view: Any, key: str) -> bool:
    """Run the ``stored=`` method of the export job ``key`` for ``view``'s tab and person; record what it returned as
    the job's outcome. ``True`` when the card has something new to show (a file, or a failure)."""
    import asyncio
    import contextlib

    from lex.lex_app.reflex.ui import context, handlers, results, workcopy, workspace

    state_cls, handler = handlers.job_handler(handlers._EXPORT_KEYS.get(key, key))
    options = handler.fn.__ui_options__
    requirements = options.get("requires")
    session, failure = await handlers._session(view, requirements)   # refused as the job would be
    if failure is not None:
        return False
    ws = workspace.declared().get(handlers._JOB_WORKSPACE.get(key, ""))
    if ws is None:
        return False
    try:
        area = workspace.reach_for(ws, tab=session.tab, owner=session.user.id)
    except Exception:  # noqa: BLE001 - the area went as it was reached: nothing to offer
        return False
    held = (area.ident, key)
    if held in _FETCHING or workspace.ending_of(area, key) is not None:
        return False                                # read already, or a run ended meanwhile
    _FETCHING.add(held)
    bound = handlers.export_record(key, session)
    try:
        async with view:
            draft = workcopy.Draft(state_cls, workcopy.snapshot(await view.get_state(state_cls)))
        inv = context.Invocation(handler=f"{key}.stored", kind="load", session=session,
                                 loop=asyncio.get_running_loop(), live=view, orm=requirements is not None)
        inv.drafts[state_cls] = draft               # it reads; what it changes is never written back
        fn = getattr(state_cls, handlers._EXPORT_STORED[key], None)
        fn = getattr(fn, "fn", fn)
        answer = None
        async with contextlib.aclosing(handlers._drive(inv, "interactive", fn, draft, (), {})) as steps:
            async for step in steps:
                if isinstance(step, handlers._Return):
                    answer = step.value
        if answer is None:
            return False                            # nothing stored: the card offers Prepare
        if not isinstance(answer, results.Download) or (answer.data is None and answer.file is None):
            raise TypeError(f"the stored= method of {key} returns ui.download(data=..., filename=...) or None; got "
                            f"{type(answer).__name__}")
        if answer.file is not None:
            if answer.file.area != area.ident:
                raise TypeError(f"the stored= method of {key} returned a file of another area: stage it in the job's "
                                f"own (self.workspace(...)), or return ui.download(data=..., filename=...)")
            staged = answer.file
        else:
            staged = area.stage_file(answer.filename or "file", answer.data)
        ending = workspace.Ending("done", results.message("lex.ui.export.stored", "Stored earlier."), "",
                                  handlers._utcnow(), file=staged, record=bound)
    except Exception as exc:  # noqa: BLE001 - shown on the card as a failed outcome, logged with its reference
        outcome = handlers._classify(f"{key}.stored", exc, user=handlers._user_id(session))
        ending = workspace.Ending("failed", outcome.message, outcome.reference, handlers._utcnow(), record=bound)
    finally:
        _FETCHING.discard(held)
    if workspace.ending_of(area, key) is not None:
        return False                                # a run ended meanwhile: its outcome stands
    workspace.record_ending(area, key, ending)
    return True

    @rx.event
    async def download(self, key: str):
        """Download on a ``ui.export`` card: a fresh link to the file the job ``key`` last prepared, for this tab's
        person only (the route checks again). A file that has gone is refused in words."""
        from lex.lex_app.reflex import session as sessions
        from lex.lex_app.reflex.ui import context, handlers, private, results, workspace

        who = await context.resolve(self)
        name = handlers._JOB_WORKSPACE.get(str(key)) if str(key) in handlers._PREPARED else None
        area = workspace.find(name, tab=who.tab, owner=who.user.id) if name else None
        ending = workspace.ending_of(area, str(key))
        handle = ending.file if ending is not None else None
        try:
            if handle is None:
                raise private.Gone()
            path = workspace.issue_link(handle)
        except private.Gone:
            return results.to_events([results.Toast(results.message(
                "lex.ui.export.gone", "The file is no longer there. Prepare it again."), "warning")])
        return results.to_events([results.Download(sessions._backend_origin_of(self) + path, handle.name, None,
                                                   None, handle)])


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
        items = ending["items"].to(list[dict[str, str]])       # the run's ui.results, recorded with its outcome
        shown = rfds.stack(shown, rx.cond(ending.contains("items"), result_lines(items)), gap="2")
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


@dataclasses.dataclass(eq=False)
class JobProgress(Part):
    ui_name: ClassVar[str] = "job_progress"

    handler: Any
    label: Any = None
    visible: Any = None
    stop: bool = True

    def _render(self, ctx: Build) -> rx.Component:
        from lex.lex_app.reflex.ui import runs
        from lex.lex_app.reflex.ui.pages.forms import job_progress as bar

        if ctx.loop:
            name = getattr(getattr(self.handler.fn, "__ui_fn__", self.handler.fn), "__name__", "the job")
            raise ctx.fail(f"`ui.job_progress({name})` is drawn for every item (`ui.each`, a table's rows or their "
                           "details), and a job's bar is one per job, never one per item.",
                           "Put the bar once beside the items (`ui.section(\"Items\", ui.job_progress(State.job), "
                           "ui.each(...))`); per item, show whether it runs: `ui.status(\"Running\", "
                           "visible=ui.running(State.job, item[\"id\"]))`.")
        return rx.box(bar(self.handler, label=self.label, stop=self.stop), width="100%",
                      custom_attrs={"data-lex-job-progress": runs.key_of(self.handler)})


def job_progress(job: Any, *, label: Any = None, visible: Any = None, stop: bool = True) -> JobProgress:
    """A job's progress where the page places it: RFDS's bar with the job's latest message, and Stop when the job
    can stop, while this tab's run of ``job`` goes; nothing otherwise.

    For a job that another handler starts -- a load handing on (``return State.prepare``), a field's
    ``on_change=``, a job handing on to a follower -- which has no button, form or card of its own to show it::

        class Desk(ui.State):
            @ui.load
            def open(self):
                ...                                 # read what the page shows
                return Desk.prepare                 # then prepare the rest, in the background

            @ui.job
            def prepare(self):
                for done, part in enumerate(PARTS, start=1):
                    build(part)
                    yield ui.progress(done / len(PARTS), f"{done} of {len(PARTS)} parts")

        ui.section("Today", ui.job_progress(Desk.prepare, label="Preparing"), ...)

    ``label`` is what the bar says until the job says something (``yield ui.progress(...)``), "Working" without it,
    and the job Stop names. ``stop=False`` draws no Stop: for a job that only watches other work (runs going
    elsewhere), whose stopping would stop nothing the person started. The bar is the one a form's submit shows: it follows the tab's run (stored with the
    tab's state, so a reload of the tab draws it again while the run goes); Stop asks this tab's run to stop at its
    next ``yield`` and is offered only for a job that can stop. A run of the person's in another tab is shown with
    ``ui.follow``. A ``@ui.queue`` shows its rows in ``ui.queue_table``; a job run per item shows per item with
    ``ui.running(State.job, item["id"])`` -- this part is one per job, refused inside ``ui.each`` or a table's rows.
    The way out: ``ui.running``, ``ui.progress_of`` and ``ui.cancel`` in raw components.
    """
    from lex.lex_app.reflex.ui import queues
    from lex.lex_app.reflex.ui.pages.parts import called

    fn = getattr(job, "fn", None)
    if getattr(fn, "__ui_kind__", "") != "job" or getattr(job, "state", None) is None:
        raise TypeError(f"ui.job_progress() takes a @ui.job of a state, whose run it shows: "
                        f"`ui.job_progress(Desk.prepare)`; got {called(job)}. An action has no progress: its button "
                        f"spins while it runs.")
    if queues.is_queue(job):
        raise TypeError(f"ui.job_progress() got the @ui.queue {called(job)}: its rows' statuses are shown by "
                        f"`ui.queue_table(...)`, a row each.")
    if label is not None and not (isinstance(label, str) and label.strip()):
        raise TypeError(f"ui.job_progress(label=) is the words the bar says until the job says something: "
                        f"label=\"Preparing\"; got {label!r}")
    if not isinstance(stop, bool):
        raise TypeError(f"ui.job_progress(stop=) is True or False; got {stop!r}")
    return JobProgress(job, label.strip() if label is not None else None, visible, stop)


#: A handler's tone (``ui.toast``'s, ``ui.line``'s, ``ui.results``') as RFDS's inline message takes it.
_INLINE_TONE = {"info": "info", "success": "success", "warning": "warning", "error": "danger"}


def inline_tone(tone: Any) -> Any:
    """A handler's tone (info, success, warning, error) as RFDS's (``error`` is ``danger``); a state value too."""
    if isinstance(tone, rx.Var):
        return rx.match(tone.to(str), ("error", "danger"), tone.to(str))
    return _INLINE_TONE.get(tone, "info")


def result_lines(items: Any) -> rx.Component:
    """``ui.results``' items, one RFDS inline message each: the item's label, then what happened to it."""
    import rfds

    from lex.lex_app.reflex.ui.pages.vocab import toned_message

    def one(item: Any) -> rx.Component:
        body = rx.fragment(rx.el.strong(item["label"].to(str)), " ", item["text"].to(str))
        return toned_message(body, inline_tone(item["tone"]))

    return rfds.stack(rx.foreach(items, one), gap="2")


class ResultsView(RowsNotStored, rx.State):
    """The dialog of a run's ``ui.results``: what happened to each item, shown once the run is over.

    The items are personal: they reach the browser and are never stored with the state. A reconnect that finds
    them left out closes the dialog (``restore``); a ``@ui.job(workspace=)`` keeps them with its outcome.
    """

    rows_not_stored: ClassVar[bool] = True
    _NOT_STORED: ClassVar[dict] = {"items": list}
    asking: bool = False
    title: str = ""
    items: list[dict[str, str]] = []

    def _show(self, given: Any) -> None:
        """Open the dialog on ``given`` (a ``results.Results``). Call holding the tab's lock."""
        self.title, self.items, self.asking = given.title, [dict(one) for one in given.items], True
        self._rows_dropped = False

    @rx.event
    def close(self, open: bool = False):  # noqa: A002 - the name Radix gives the value
        if not open:
            self.asking, self.title, self.items = False, "", []

    @rx.event
    def restore(self):
        """The page was hydrated again and the stored state left the items out: the dialog closes."""
        if self._rows_dropped and self.asking:
            self.asking, self.title, self.items = False, "", []
        self._rows_dropped = False


def results_dialog() -> rx.Component:
    """The page's one dialog for a run's ``ui.results`` (in lex-app's chrome, as the calculation-log dialog)."""
    import rfds
    from lex.lex_app.reflex.ui.pages.forms import footer

    from lex.lex_app.reflex.ui.pages.parts import say
    from lex.lex_app.reflex.ui.pages.tables import restorer

    close = rfds.button(say("Close"), intent="primary", on_click=ResultsView.close(False))
    body = rfds.stack(result_lines(ResultsView.items), footer(close, dialog=True))
    return rx.fragment(rfds.dialog(body, open=ResultsView.asking, on_open_change=ResultsView.close,
                                   title=ResultsView.title),
                       rx.cond(ResultsView.asking, restorer(ResultsView)))   # only while a result is shown


_STALE = ("lex.ui.review.stale", "This review is no longer current. Open it again.")
#: The name of a review's note in its form (``ui.review(note=)``).
NOTE_FIELD = "lex_review_note"


def _as_text(value: Any, kind: str) -> str:
    """A reviewed value as text, for a kind the browser shows as it is."""
    return "" if value is None else str(value)


def _shaped(value: Any, kind: str, currency: Any = None) -> dict[str, str]:
    """A reviewed fact's or figure's value as the dialog draws it: ``{"value", "shape", "currency"}``, data the
    browser formats as every other fact of its kind (:func:`_drawn_value`) -- money in its currency with its digits,
    a number grouped, a share as a percent, a day as a date -- for the person's locale.

    ``shape`` is the kind the browser formats (``"whole"``: a number without decimals), or ``"text"`` for a value
    the kind does not describe (text in a money fact is shown as written). ``currency`` is the money's code, ``""``
    for the home currency (a state value cannot be read in a summary: the home currency).
    """
    import decimal
    import math

    plain = {"value": _as_text(value, kind), "shape": "text", "currency": ""}
    numeric = isinstance(value, (int, float, decimal.Decimal)) and not isinstance(value, bool)
    if kind in ("number", "money", "percent") and numeric:
        if isinstance(value, float) and not math.isfinite(value) or \
                isinstance(value, decimal.Decimal) and not value.is_finite():
            return {**plain, "value": ""}
        shape = "whole" if kind == "number" and isinstance(value, int) else kind
        code = str(currency) if kind == "money" and isinstance(currency, str) else ""
        return {"value": str(value), "shape": shape, "currency": code}
    if kind == "bool" and isinstance(value, bool):
        return {"value": "true" if value else "false", "shape": "bool", "currency": ""}
    if kind == "date" and isinstance(value, datetime.date):
        day = value.date() if isinstance(value, datetime.datetime) else value
        return {"value": day.isoformat(), "shape": "date", "currency": ""}
    if kind == "datetime" and isinstance(value, datetime.datetime):
        return {"value": value.isoformat(), "shape": "datetime", "currency": ""}
    if kind == "choices" and isinstance(value, (list, tuple)):
        return {**plain, "value": ", ".join(str(one) for one in value)}
    return plain


def _drawn_value(item: Any) -> Any:
    """A reviewed value (:func:`_shaped`) drawn in the browser as :func:`vocab.shape` draws its kind on a page."""
    import rfds

    from lex.lex_app.reflex.ui.pages.vocab import shape

    value, currency = item["value"].to(str), item["currency"].to(str)

    def part(drawn: Any) -> rx.Component:     # a date's text, a yes or no: the cases of one match are components
        return drawn if isinstance(drawn, rx.Component) else rx.fragment(drawn)

    return rx.match(
        item["shape"].to(str),
        ("money", rx.cond(currency != "", shape(value, "money", currency), shape(value, "money"))),
        ("whole", rfds.number(value, digits=0)),
        ("number", rfds.number(value, digits=2)),
        ("percent", part(shape(value, "percent"))),
        ("date", part(shape(value, "date"))),
        ("datetime", part(shape(value, "datetime"))),
        ("bool", part(shape(value == "true", "bool"))),
        part(value),
    )


def _filled(sentence: Any, values: dict) -> str:
    """A part's sentence with its ``{name}`` values filled, as the browser would show it (``str.format``)."""
    try:
        return str(sentence).format(**values) if values else str(sentence)
    except (KeyError, IndexError, ValueError):
        return str(sentence)


def _summary_items(job: str, parts: list) -> list[dict[str, str]]:
    """A review summary's parts other than facts, as the dialog draws them: data, worked out on the server."""
    from lex.lex_app.reflex.ui.pages import vocab

    items: list[dict[str, str]] = []
    for one in parts:
        if isinstance(one, vocab.Text):
            items.append({"kind": "text", "text": _filled(one.sentence, one.values)})
        elif isinstance(one, vocab.Note):
            items.append({"kind": "note", "text": _filled(one.sentence, one.values)})
        elif isinstance(one, vocab.Message) and isinstance(one.tone, str):
            items.append({"kind": "message", "tone": one.tone, "text": _filled(one.sentence, one.values)})
        elif isinstance(one, vocab.Messages) and isinstance(one.lines, tuple):
            items.extend({"kind": "message", "tone": line["tone"], "text": line["text"]} for line in one.lines)
        elif isinstance(one, vocab.Stat) and not isinstance(one.value, rx.Var):
            items.append({"kind": "stat", "label": str(one.label), **_shaped(one.value, one.kind, one.currency)})
        else:
            raise TypeError(f"{job}'s summary returns parts that show values -- ui.fact, ui.text, ui.note, "
                            f"ui.message, ui.messages (a list), ui.stat -- worked out when it runs, not state "
                            f"values; got {one!r}")
    return items


def review_call(fn: Any, args: Any, kwargs: dict, sent_from: str = "", *, convert: bool = False) -> str:
    """The call a review's key is bound to: the job ``fn`` (its body) with the values its body receives, by name
    (``review.call_of``), and for a table's action the table the rows are from.

    The review computes it as it opens, the job as it starts, from the same values: a table's action from what the
    table gives (its rows and ``view``, as they are); any other job from the button's values, which ``convert``
    converts as Reflex will convert them on the way to the job.
    """
    from lex.lex_app.reflex.ui import review as reviews

    return reviews.call_of(fn, args, kwargs, convert=convert) + ("@" + sent_from if sent_from else "")


def _drop_key(session: Any, key: str, job: str) -> None:
    """End a review's key and remove its snapshot from the job's area."""
    from lex.lex_app.reflex.ui import handlers, results, workspace
    from lex.lex_app.reflex.ui import review as reviews

    reviews.cancel(key, tab=session.tab, owner=session.user.id)
    try:
        space = handlers.job_handler(job)[1].fn.__ui_options__.get("workspace")
    except LookupError:
        space = None
    area = workspace.find(space.name, tab=session.tab, owner=session.user.id) if space is not None else None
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
    _NOT_STORED: ClassVar[dict] = {"facts": list, "items": list, "skipped": list}
    asking: str = ""                        # the dialog shown, by its id; "" when none is
    title: str = ""
    facts: list[dict[str, str]] = []
    #: The summary's other parts, in order: ``{"kind": text|note|message|stat, "label", "value", "tone", "text"}``.
    items: list[dict[str, str]] = []
    #: What the job leaves out: ``{"label", "reason"}``, behind a closed "Show the N skipped".
    skipped: list[dict[str, str]] = []
    #: What is wrong with the note sent ('' when nothing is).
    note_error: str = ""
    acknowledge: list[str] = []
    ticked: list[bool] = []
    type_word: str = ""
    typed: str = ""
    _key: str = ""
    _job: str = ""
    _args: list = []
    _opening: str = ""                      # the opening under way (its summary runs); "" once shown or cancelled
    #: The boxes the summary worked out when the review opened (``ui.summary(acknowledge=)``): Confirm runs the summary
    #: again and starts the job only while it works out the same ones -- a finding is never confirmed unseen.
    _found: list = []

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
        self.items, self.skipped, self.note_error, self._found = [], [], "", []
        self._opening = ""
        self.acknowledge, self.ticked, self.type_word, self.typed = [], [], "", ""

    @rx.event(background=True)
    async def open(self, dialog: str, job: str, args: list):
        """Run the job's summary on the server, as the person, and issue the review's key."""
        import asyncio
        import contextlib
        import uuid

        from lex.lex_app.reflex.ui import context, handlers, results, table_actions, workcopy, workspace
        from lex.lex_app.reflex.ui import review as reviews
        from lex.lex_app.reflex.ui.pages.vocab import Fact

        args = list(args or [])
        session = None
        key = ""                                      # the review's key, once issued
        try:
            state_cls, handler = handlers.job_handler(job)
            options = handler.fn.__ui_options__
            wanted = options.get("confirm")
            if not isinstance(wanted, reviews.Review):
                raise LookupError(f"@ui.job {job} has no confirm=ui.review(...)")
            requirements = options.get("requires")
            body = handler.fn.__ui_fn__
            session, failure = await handlers._session(self, requirements)    # refused now, as the job would be
            if failure is not None:
                raise failure
            async with self:
                self._close(session)                      # one review open at a time: an earlier key ends
                self._opening = opening = uuid.uuid4().hex   # cleared by a cancel while the summary runs
            ran = await self._summarize(job, args, session)
            draft, answer = ran.draft, ran.answer
            given_args, given_kwargs, sent_from, held = ran.given_args, ran.given_kwargs, ran.sent_from, ran.held
            if wanted.snapshot and not isinstance(answer, reviews.Summary):
                raise TypeError(f"{job}'s summary returns ui.summary(*facts, value=...) with snapshot=True; "
                                f"got {type(answer).__name__}")
            if wanted.summary_writes:                 # only the project's own fields: lex.ui's (ui_*) are its own
                own = sorted(name for name in draft.changed() if name.lstrip("_").startswith("ui_"))
                if own:
                    raise TypeError(f"{job}'s summary writes {own[0]}, a field of lex.ui itself: with "
                                    f"summary_writes=True it may write the fields the state declares.")
            then = list(answer.then) if isinstance(answer, reviews.Summary) else []
            # the boxes: the review's own, then those the summary worked out (one per finding), counted by the key
            boxes = [*wanted.acknowledge, *(answer.acknowledge if isinstance(answer, reviews.Summary) else ())]
            if len(boxes) > reviews.BOXES_MOST:
                raise ValueError(f"{job}'s review asks to tick {len(boxes)} boxes; at most {reviews.BOXES_MOST}.")
            if then and not wanted.summary_writes:
                raise TypeError(f"{job}'s summary hands on events (ui.summary(then=)); that needs "
                                f"ui.review(..., summary_writes=True).")
            parts = answer.facts if isinstance(answer, reviews.Summary) else tuple(answer or ())
            skipped = [dict(one) for one in answer.skipped] if isinstance(answer, reviews.Summary) else []
            shown = [{"label": str(one.label), **_shaped(one.value, one.kind, one.currency)} for one in parts
                     if isinstance(one, Fact)]
            items = _summary_items(job, [one for one in parts if not isinstance(one, Fact)])
            call = review_call(body, given_args, given_kwargs, sent_from, convert=not held)
            # Without workspace= the key keeps the reviewed value itself, bounded (G74).
            kept = {"value": answer.value} if wanted.snapshot and options.get("workspace") is None else {}
            key = reviews.issue(tab=session.tab, owner=session.user.id, job=job, call=call,
                                boxes=len(boxes), word=wanted.type_word, **kept)
            if wanted.snapshot and not kept:
                area = workspace.reach_for(options["workspace"], tab=session.tab, owner=session.user.id)
                area[("review", key)] = answer.value
        except Exception as exc:  # noqa: BLE001 - told as a toast; the dialog stays closed
            if key:                                   # issued, then a later step failed: the key ends with it
                _drop_key(session, key, job)
            outcome = handlers._classify(f"{job}.review", exc, user=handlers._user_id(session))
            if not await handlers._reaches_tab(self, session):
                return                                # another person signed in on the tab meanwhile: nothing
            toast = handlers._toast(outcome)
            if outcome.action:                        # its button: noted for the tab, under the tab's lock
                from lex.lex_app.reflex.ui.state import State as UiState

                async with self:
                    toast = handlers._toast_offering(await self.get_state(UiState), outcome)
            for event in results.to_events([toast]):
                yield event
            return
        async with self:
            # cancelled (or opened again) while the summary ran, or another person signed in on the tab
            if self._opening != opening or not handlers._keeps_tab(self, session):
                _drop_key(session, key, job)
                return
            self._opening = ""
            self.asking, self.title, self.facts = dialog, wanted.title, shown
            self.items, self.skipped, self.note_error = items, skipped, ""
            self.acknowledge, self.ticked = list(boxes), [False] * len(boxes)
            self.type_word, self.typed = wanted.type_word or "", ""
            self._key, self._job, self._args = key, job, args
            self._found = list(boxes[len(wanted.acknowledge):])
            self._rows_dropped = False
            if wanted.summary_writes:                 # what the summary wrote to its own state, now the review shows
                workcopy.merge(await self.get_state(state_cls), draft)
        if then:                                      # handed on by a review that was allowed to open: never refused
            from lex.lex_app.reflex.ui import leave

            leave.seen(*(getattr(one, "handler", one) for one in then))
        for event in results.to_events(then):         # the raw events it handed on, only now the review is open
            yield event

    async def _summarize(self, job: str, args: list, session: Any) -> Any:
        """Run the job's summary on the server, as the person, on a working copy of its state (what it changes is
        never written back here): returns the working copy, the summary's answer, and the values the summary and the
        key's call see. Called without holding the tab."""
        import asyncio
        import contextlib
        from types import SimpleNamespace

        from lex.lex_app.reflex.ui import context, handlers, table_actions, workcopy

        state_cls, handler = handlers.job_handler(job)
        options = handler.fn.__ui_options__
        wanted = options.get("confirm")
        body = handler.fn.__ui_fn__
        async with self:
            draft = workcopy.Draft(state_cls, workcopy.snapshot(await self.get_state(state_cls)))
        inv = context.Invocation(handler=f"{job}.review", kind="load", session=session,
                                 loop=asyncio.get_running_loop(), live=self, orm=options.get("requires") is not None)
        inv.drafts[state_cls] = draft             # the summary reads; what it changes is never written back
        given_args, given_kwargs = tuple(args), {}    # what the summary and the key's call see
        sent_from = ""
        held = table_actions.holds(body)
        if held:                                  # a table's action: its rows in place of the table's token
            async with self:                      # checked now against the rows the table holds
                given_args, given_kwargs = await table_actions.given(self, body, tuple(args), {})
            sent_from = table_actions.sent_table(body, tuple(args), {})
        named = wanted.summary                    # a method of the job's own state, or a plain function
        fn = getattr(state_cls, named, None) if isinstance(named, str) else named
        fn = getattr(fn, "fn", fn)                # a public method's name: Reflex made it an event handler
        if not callable(fn):
            raise TypeError(f"@ui.job {job}: ui.review(summary={named!r}) names no method of {state_cls.__name__}")
        answer = None
        # called as the job is: a page button's values in order, a table's (keys / key / group, view) by name
        async with contextlib.aclosing(handlers._drive(inv, "interactive", fn, draft, given_args,
                                                       given_kwargs)) as steps:
            async for step in steps:
                if isinstance(step, handlers._Return):
                    answer = step.value
        return SimpleNamespace(draft=draft, answer=answer, given_args=given_args, given_kwargs=given_kwargs,
                               sent_from=sent_from, held=held)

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
    async def confirm(self, values: dict | None = None):
        """Confirm: the server checks the boxes, the word and the note, arms the key, and starts the job with it.

        ``values`` is the review's form as sent: only its note (``lex_review_note``) is read from it.
        """
        from lex.lex_app.reflex.ui import context, handlers, results
        from lex.lex_app.reflex.ui import review as reviews

        if not self._key:
            return None                           # a second Confirm queued behind the first: already on its way
        session = await context.resolve(self)
        tab, owner = session.tab, session.user.id
        wanted = handlers.job_handler(self._job)[1].fn.__ui_options__.get("confirm")
        note = ""
        if wanted is not None and wanted.note is not None:
            raw = dict(values or {}).get(NOTE_FIELD) if isinstance(values, dict) else None
            note = str(raw or "").strip()[:4000]
            if wanted.note.required and not note:
                self.note_error = results.message("lex.ui.field.required", "Enter a value.")
                return None                       # the review stays open, saying what is missing
            self.note_error = ""
        if self._found:                         # boxes the summary worked out: it runs again, and must agree
            if not reviews.live(self._key, tab=tab, owner=owner):
                self._close(session)
                return results.to_events([results.Toast(results.message(*_STALE), "warning")])
            if not self.ready:
                return None                       # a box or the word is missing: the review stays open
            return ReviewView.recheck(note)
        return self._start(session, note)

    def _start(self, session: Any, note: str) -> Any:
        """Arm the review's key with what was ticked, typed and noted, and start the job with it; the review stays open
        when a box or the word is missing, and closes, saying so, when its key is no longer current."""
        from lex.lex_app.reflex.ui import handlers, results
        from lex.lex_app.reflex.ui import review as reviews

        tab, owner = session.tab, session.user.id
        if not reviews.arm(self._key, tab=tab, owner=owner, ticked=sum(1 for one in self.ticked if one),
                           typed=self.typed, note=note):
            if reviews.live(self._key, tab=tab, owner=owner):
                return None                       # a box or the word is missing: the review stays open
            self._close(session)
            return results.to_events([results.Toast(results.message(*_STALE), "warning")])
        _, handler = handlers.job_handler(self._job)
        key, args = self._key, list(self._args)
        self._close(session, spent=True)
        return handler(*args, ui_review=key)

    @rx.event(background=True)
    async def recheck(self, note: str = ""):
        """Confirm of a review whose summary worked out boxes: the summary runs again, as the person, and the job
        starts only while it works out the same boxes; a finding that came or went makes the review no longer
        current (it closes, saying so: opened again, it shows what holds now)."""
        from lex.lex_app.reflex.ui import context, handlers, results
        from lex.lex_app.reflex.ui import review as reviews

        async with self:
            key, job, args, found = self._key, self._job, list(self._args), list(self._found)
        if not key:
            return
        session = await context.resolve(self)
        try:
            answer = (await self._summarize(job, args, session)).answer
            now = list(answer.acknowledge) if isinstance(answer, reviews.Summary) else []
        except Exception:  # noqa: BLE001 - a summary that fails now confirms nothing
            now = None
        async with self:
            if self._key != key:                  # cancelled, closed or opened again meanwhile
                return
            if now != found:
                self._close(session)
                events = results.to_events([results.Toast(results.message(*_STALE), "warning")])
            else:
                started = self._start(session, str(note or "")[:4000])
                events = started if isinstance(started, list) else [started] if started is not None else []
        for event in events:
            yield event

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


def _summary_item(item: Any) -> rx.Component:
    """One of a review summary's other parts, drawn from its data: a text, a note, a message or a figure."""
    import rfds

    from lex.lex_app.reflex.ui.pages.vocab import toned_message

    text = item["text"].to(str)
    return rx.match(
        item["kind"].to(str),
        ("note", rx.el.p(text, class_name="rfds-field-hint")),
        ("message", toned_message(text, item["tone"].to(str))),
        ("stat", rfds.key_value(rfds.kv_item(item["label"].to(str), _drawn_value(item)))),
        rx.text(text),
    )


def _skipped_fold() -> rx.Component:
    """What the job leaves out, behind a closed "Show the N skipped": each thing and why."""
    import rfds

    from lex.lex_app.reflex.ui.pages.parts import say

    listed = rfds.key_value(rx.foreach(ReviewView.skipped, lambda one: rfds.kv_item(one["label"].to(str),
                                                                                       one["reason"].to(str))))
    title = say("Show the {count} skipped", count=ReviewView.skipped.length())
    return rx.cond(ReviewView.skipped.length() > 0,
                   rfds.section(listed, title=title, collapsible=True, default_open=False, heading_level=3))


def review_dialog(ctx: Build, button: Any) -> list:
    """The review dialog of a button whose job has ``confirm=ui.review(...)``; returns the events that open it.

    One dialog per button as written, as :func:`forms.dialog` builds a button's question.
    """
    import rfds
    from lex.lex_app.reflex.ui.pages.forms import footer

    from lex.lex_app.reflex.ui import handlers, runs
    from lex.lex_app.reflex.ui.pages import kinds
    from lex.lex_app.reflex.ui.pages.parts import dialog_id, say
    from lex.lex_app.reflex.ui.pages.tables import restorer

    handler = button.handler
    job = runs.key_of(handler)
    ident_of_job = handlers.load_id(handler)        # what the review names: two modules may share a class name
    written = ("review", ident_of_job, str(button.label), tuple(str(one) for one in button.args))
    if written in ctx.asked:
        return ctx.asked[written]
    wanted = handler.fn.__ui_options__["confirm"]
    if isinstance(wanted.summary, str):
        try:
            state_cls, _ = handlers.job_handler(ident_of_job)
        except LookupError:
            state_cls = None
        if state_cls is not None and not callable(getattr(state_cls, wanted.summary, None)):
            raise ctx.fail(f"the job `{job}` of the button `{button.label}` is reviewed with "
                           f"`summary=\"{wanted.summary}\"`, which is no method of `{state_cls.__name__}`.",
                           "Name the method that returns the facts to review: `ui.review(\"...\", "
                           "summary=\"_plan_summary\")`, a method whose name starts with `_`.")
    ident = dialog_id(ctx, "review", *written[1:])
    facts = rfds.key_value(rx.foreach(ReviewView.facts, lambda fact: rfds.kv_item(fact["label"], _drawn_value(fact))))
    boxes = rx.foreach(ReviewView.acknowledge, lambda line, index: rfds.checkbox(
        checked=ReviewView.ticked[index], on_change=lambda value: ReviewView.tick(index, value),
        name="lex_review_ack", label=line))
    word = rx.cond(ReviewView.type_word != "", rfds.text_input(
        value=ReviewView.typed, on_change=ReviewView.set_typed, name="lex_review_word",
        label=say("Type {word} to confirm", word=ReviewView.type_word), autocomplete="off"))
    send = rfds.button(say(button.label), type="submit", disabled=~ReviewView.ready,
                       loading=runs.running(handler, *button.args[:1]),
                       intent="danger" if button.tone == "danger" else "primary")
    more: list = [rx.foreach(ReviewView.items, _summary_item), _skipped_fold()]
    if wanted.note is not None:                   # the person's note, sent with Confirm and kept with the key
        note = wanted.note
        more.append(rfds.textarea(name=NOTE_FIELD, label=note.words(), rows=note.lines or 3, width="full",
                                  required=bool(note.required), error=ReviewView.note_error,
                                  hint=say(note.help) if note.help is not None else None))
    body = rfds.form(facts, *more, boxes, word,
                     footer(send, rfds.button(say("Cancel"), on_click=ReviewView.cancel(False)), dialog=True),
                     id=ident, on_submit=lambda values: ReviewView.confirm(values))
    shown = kinds._rfds(ctx, lambda: rfds.dialog(body, open=ReviewView.asking == ident,
                                                 on_open_change=ReviewView.cancel, title=ReviewView.title))
    from lex.lex_app.reflex.ui.pages.forms import own_words

    own_words(ctx, button, shown)
    ctx.overlays.append(shown)
    if ("review", "restorer") not in ctx.asked:   # once a page: a reconnect closes a review whose facts went
        ctx.asked[("review", "restorer")] = []
        ctx.overlays.append(restorer(ReviewView))
    ctx.asked[written] = [ReviewView.open(ident, ident_of_job, list(button.args))]
    return ctx.asked[written]
