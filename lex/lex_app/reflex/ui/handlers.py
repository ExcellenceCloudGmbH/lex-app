"""The lex.ui decorators: ``load``, ``action``, ``job`` and ``custom``."""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import dataclasses
import datetime
import functools
import inspect
import logging
import os
import threading
import time
import types
import uuid
from typing import Any, AsyncIterator, Callable

import reflex as rx

from lex.lex_app.reflex.ui import context, forms, guard, picks, pools, results, runs, table_actions, workcopy

logger = logging.getLogger(__name__)

#: An action running longer than this logs a warning in development (Reflex's own lock-warning threshold).
SLOW_ACTION_SECONDS = 1.0

#: Tests set this to a list: every failure outcome is then recorded.
OUTCOMES: list | None = None

_FALSY = {"0", "false", "no", "n", "off"}


@dataclasses.dataclass(frozen=True)
class Outcome:
    """How a handler ended, besides success: ``kind`` is refused, missing, denied or error; ``reference`` is an
    error's incident reference (as in ``message`` and the log line), else ''.

    ``message`` is never empty: a refusal without words (``ui.Refuse("")``) says its title, or lex-app's standard
    sentence (:func:`refused_words`). What happened is the kind, never whether there are words.
    """

    kind: str
    title: str
    message: str
    reference: str = ""
    #: The button a refusal offers (``ui.Refuse(action=)``): (its words, the handler, its values), or ``()``.
    action: tuple = ()

    def __post_init__(self) -> None:
        if not str(self.message or "").strip():           # a refusal without words: its title is its sentence
            object.__setattr__(self, "message", self.title if str(self.title or "").strip() else refused_words())
            object.__setattr__(self, "title", "")


def refused_words() -> str:
    """lex-app's standard sentence for a refusal that has no words of its own."""
    return results.message("lex.ui.refused", "This cannot be done.")


def said(refusal: results.Refuse) -> str:
    """What a ``ui.Refuse`` says, in one sentence: its message, else its title, else lex-app's standard sentence."""
    return Outcome("refused", refusal.title, refusal.message).message


#: How the actions a caller runs itself ended (:func:`run_check`), by key: "done", or the kind of their outcome. Set
#: only for that call; an action that ran nothing (a second press ignored, a wizard's step) records nothing.
_ENDINGS: contextvars.ContextVar[dict | None] = contextvars.ContextVar("lex_ui_endings", default=None)


def _ended(key: str, kind: str) -> None:
    endings = _ENDINGS.get()
    if endings is not None and kind:
        endings[key] = kind


def _handed_on(key: str, found: list) -> None:
    """The state handlers the body of ``key`` handed on (its returns, not lex.ui's own table re-reads)."""
    endings = _ENDINGS.get()
    if endings is not None:
        handed = [item for item in found if results._is_state_handler(item)]
        if handed:
            endings.setdefault(("handed", key), []).extend(handed)


#: Set while a dialog's ``check=`` runs as the check (:func:`run_check`): its role is a read of lex.ui's, which runs
#: while the tab views the app as someone. The same action pressed on a page is no read (M-r1-3).
_AS_CHECK: contextvars.ContextVar = contextvars.ContextVar("lex_ui_as_check", default=False)
#: The ``name=`` of the dialog whose check runs (:func:`run_check`): the check's ``self.dialog_name`` (G88).
_CHECK_NAME: contextvars.ContextVar = contextvars.ContextVar("lex_ui_check_name", default="")


def _dialog_name(state: Any, fn: Any) -> str:
    """What ``self.dialog_name`` reads in this run of ``fn`` (G88): the dialog whose check runs, else the dialog the
    server holds open when ``fn`` is one of its handlers; ``""`` otherwise. Never a value of the event. Call holding
    the tab's lock."""
    if _AS_CHECK.get():
        return _CHECK_NAME.get()
    from lex.lex_app.reflex.ui.pages import dialogs

    return dialogs.running_for(state, fn)


def _kept_open(state: Any, fn: Any) -> str:
    """The opening of the ``stays_open=True`` dialog open on the tab whose submit ``fn`` is, else ``""`` (G89)."""
    from lex.lex_app.reflex.ui.pages import dialogs

    return dialogs.kept_open(state, fn)


def _still_open(state: Any, opening: str) -> bool:
    """Whether the dialog opening ``opening`` is still the one open on the tab (G89)."""
    from lex.lex_app.reflex.ui.pages import dialogs

    return dialogs.still_open(state, opening)


async def run_check(state: Any, handler: Any, args: list, *, name: str = "") -> tuple[list, bool]:
    """Run a dialog's check -- an ``@ui.action`` -- as a press runs it, with ``args``: the events it sends, and
    whether it passed. ``name`` is the dialog's ``name=``: what the check reads as ``self.dialog_name`` (G88).

    Passed means its body ran and ended without a refusal, a denial or a failure. That is decided by how the run
    ended, never by its words: a ``ui.Refuse("")`` refuses as any refusal does, and a check that ran nothing (its
    press ignored) has not passed.

    A check decides in its own body. One that hands on to another state's handler (``return Rules.may_edit(key)``)
    has not passed: what that handler decides is known only once it has run, as the next event, after the dialog
    would have opened. Its hand-ons are dropped, the person is told lex-app's standard refusal, and the log says
    which check handed on to what (call a method, ``self._may_edit(key)``, instead).
    """
    owner = await state.get_state(handler.state)
    endings: dict = {}
    token = _ENDINGS.set(endings)
    checking = _AS_CHECK.set(True)
    named = _CHECK_NAME.set(str(name or ""))
    events: list = []
    try:
        async for event in handler.fn(owner, *args):
            if event is not None:
                events.append(event)
    finally:
        _CHECK_NAME.reset(named)
        _AS_CHECK.reset(checking)
        _ENDINGS.reset(token)
    key = runs.key_of(handler)
    handed = endings.get(("handed", key)) or []
    # Its hand-ons are dropped however it ended: one that refused after handing on keeps the dialog closed in its own
    # words, and the handler it handed to never runs afterwards.
    kept = [event for event in events if not any(event is one for one in handed)]   # sent as returned
    if handed and endings.get(key) == "done":
        names = ", ".join(sorted({_handed_name(event) for event in handed}))
        logger.error("lex.ui: the dialog check %s handed on to %s; a check decides in its own body, so the dialog "
                     "stays closed. Call a method of the state (self._...) instead of handing on.", key, names)
        refusal = _classify(key, results.Refuse(refused_words()))
        return [*kept, *results.to_events([_toast(refusal)])], False
    return kept, endings.get(key) == "done"


def _handed_name(event: Any) -> str:
    """A handed-on handler's name, as the log names it: ``Rules.may_edit``."""
    target = getattr(event, "handler", event)
    fn = getattr(target, "fn", None)
    return str(getattr(fn, "__qualname__", None) or target)


class Stopped(GeneratorExit):
    """Raised into a job's body at its next ``yield`` or ``self.progress(...)`` once it was stopped.

    A ``GeneratorExit``: ``except Exception`` does not catch it, and code catching ``GeneratorExit``
    keeps working. Catch it to record what the job did not reach, then return (a text becomes the
    run's message) or re-raise; either way the run ends as stopped. A body that yields again after
    it fails.
    """


def _went_on() -> RuntimeError:
    return RuntimeError(results.message(
        "lex.ui.job.went_on",
        "the job went on after it was stopped: after ui.Stopped, return or re-raise; do not yield again."))


class _NotPermitted(Exception):
    """``requires=`` was not met; ``sentence`` is a rule's own refusal ('' for lex-app's), ``title`` and ``action``
    those of a ``ui.Refuse`` the rule answered with."""

    def __init__(self, sentence: Any = ""):
        refusal = sentence if isinstance(sentence, results.Refuse) else None
        sentence = said(refusal) if refusal is not None else sentence
        super().__init__(sentence)
        self.sentence = sentence
        self.title = refusal.title if refusal is not None else ""
        self.action = refusal.action if refusal is not None else ()


class _Step:
    """One ``yield`` of a body, handed from its thread to the wrapper."""

    def __init__(self, value: Any):
        self.value = value
        self.stop = False
        self.done = threading.Event()


#: Most reports ``self.progress`` sends the page per second; the ones between are folded into the latest.
REPORTS_PER_SECOND = 4

_ENDED = ("self.progress(fraction, message) was called after the job ended: the job has ended, so there is "
          "nothing to show it in. A library that keeps the callback must not call it once the job's body returned.")


class _Reporter:
    """``self.progress`` of one running job: callable from any thread, and it never waits.

    It keeps the latest report and has one sent to the page at a time, at most
    :data:`REPORTS_PER_SECOND` a second: a library that reports on every row is not slowed by the
    page, and the page shows the latest report. Once the job was stopped -- Stop, or leaving a
    ``stop_on_leave`` page -- a call raises :class:`Stopped`, the stop the job's next ``yield``
    would raise; after the job ended it raises a ``RuntimeError`` saying so.
    """

    def __init__(self, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue, cancelled: Callable[[], bool]):
        self.loop, self.queue, self.cancelled = loop, queue, cancelled
        self.lock = threading.Lock()
        self.latest: results.Progress | None = None
        self.pending = False
        self.sent = 0.0
        self.stopped = False
        self.ended = False

    def __call__(self, fraction: float, message: str = "") -> None:
        value = results.progress(fraction, message)
        with self.lock:
            if self.ended:
                raise RuntimeError(_ENDED)
            if self.stopped or self.cancelled():
                self.stopped = True
                raise Stopped
            self.latest = value
            if self.pending:
                return                       # one is on its way: it will carry this one
            self.pending = True
            wait = max(0.0, self.sent + 1 / REPORTS_PER_SECOND - time.monotonic())
        self.loop.call_soon_threadsafe(self._post, wait)

    def _post(self, wait: float) -> None:
        if wait > 0:
            self.loop.call_later(wait, self.queue.put_nowait, _Report(self))
        else:
            self.queue.put_nowait(_Report(self))

    def take(self) -> results.Progress | None:
        """The latest report, for the consumer; the next call may send another."""
        with self.lock:
            self.pending = False
            self.sent = time.monotonic()
            return self.latest


class _Report(_Step):
    """The page's turn to show a job's latest ``self.progress(...)``.

    Only the progress is written: the job's other fields wait for its next yield or its end. A
    report answered with ``stop`` stops the job: its next ``self.progress`` raises.
    """

    def __init__(self, reporter: _Reporter):
        super().__init__(None)
        self.reporter = reporter                # the consumer sets value: the latest when it is its turn

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "stop" and value and getattr(self, "reporter", None) is not None:
            self.reporter.stopped = True
        super().__setattr__(name, value)


@dataclasses.dataclass
class _Return:
    """The body's end: what it returned; ``stopped`` when the run was stopped (its value is then
    what the body returned after catching :class:`Stopped`, else ``None``)."""

    value: Any
    stopped: bool = False


@dataclasses.dataclass
class _StoppedWith:
    """What a stopped body returned, from its thread to :func:`_drive`."""

    value: Any


_END = object()
#: What :func:`_drive` yields once, when its body is still running ``slow_after`` seconds after it began.
_SLOW = object()
#: Load id -> the seconds its page or section lets it read before it says it takes longer than usual
#: (``slow_after=``), set when the part is built; any other load waits ``runs.SLOW_AFTER_SECONDS``.
_SLOW_AFTER: dict[str, float] = {}


def wait_before_slow(handler: Any, seconds: float) -> None:
    """The load ``handler`` says it takes longer than usual after ``seconds`` (its part's ``slow_after=``)."""
    _SLOW_AFTER[load_id(handler)] = float(seconds)


#: Load id -> the load, for the loads a live part reads again (``ui.section(live=)``), set when the part is built:
#: ``ui_refresh`` and ``ui_pause`` take only these.
_LIVE: dict[str, Any] = {}


def watch_live(handler: Any, seconds: int) -> None:
    """The load ``handler`` belongs to a live part: the browser may ask it to read again (``State.ui_refresh``)."""
    _LIVE[load_id(handler)] = handler


async def rerun(state: Any, ident: str, load: Any) -> Any:
    """The event that runs the load ``ident`` (``load``) again as a refresh -- no reset, no skeleton, its data kept
    until the new data is in -- or ``None`` while it still reads, or when the page it belongs to is refused now.

    A load of the page the tab shows is started as its opener starts it (the page's permissions and rules asked
    again); any other (a dashboard's, started on mount) as its mount starts it. Hold the tab's lock.
    """
    if dict(state.ui_running).get(runs.key_of(load)) or ident in state._ui_refreshing:
        return None                                 # the last read has not ended, or not begun: this one is skipped
    entry = page_of(state._ui_page)
    if entry is not None and any(load_id(one) == ident for one in (*entry.required, *entry.optional)):
        from lex.lex_app.reflex.ui.state import _page_permitted, _page_refusal

        if not await _page_permitted(state, entry.requires):
            return None
        if entry.rules and await _page_refusal(state, entry.rules) is not None:
            return None
        state._ui_started = [*state._ui_started, ident]
    state._ui_refreshing = [*state._ui_refreshing, ident]
    return load


def _check_plain(fn: Callable[..., Any], decorator: str) -> None:
    if inspect.iscoroutinefunction(fn) or inspect.isasyncgenfunction(fn):
        raise TypeError(
            f"@ui.{decorator} takes a plain function; {fn.__qualname__} is async. "
            "Write it without async/await, or mark a raw Reflex handler with @ui.custom."
        )


def _is_development() -> bool:
    try:
        from reflex.utils.exec import is_prod_mode

        return not is_prod_mode()
    except Exception:  # noqa: BLE001
        return False


def _log_text() -> bool:
    return (os.getenv("LEX_UI_LOG_ERROR_TEXT") or "true").strip().lower() not in _FALSY


#: Keys of lex-app's refusal body that are for programs, not for the user.
_NOT_FOR_THE_USER = ("code", "error", "traceback")


def _text(value: Any) -> str:
    return ", ".join(str(v) for v in value) if isinstance(value, (list, tuple)) else str(value)


def _detail_text(detail: Any) -> str:
    """An API refusal's body as one line for the user.

    lex-app refuses with ``{code, detail, error, fields}``: its ``detail`` is the message. A body
    without a text ``detail`` (Django REST framework's ``{field: [messages]}``) is shown as
    ``field: message`` pairs, with ``fields`` read the same way and the program-facing keys left out.
    """
    if isinstance(detail, dict):
        if isinstance(detail.get("detail"), str) and detail["detail"].strip():
            return detail["detail"]
        parts = []
        for name, value in detail.items():
            if name in _NOT_FOR_THE_USER:
                continue
            if name == "fields" and isinstance(value, dict):
                parts.extend(f"{field}: {_text(text)}" for field, text in value.items())
            else:
                parts.append(_text(value) if name in ("detail", "non_field_errors") else f"{name}: {_text(value)}")
        return " ".join(parts)
    if isinstance(detail, (list, tuple)):
        return " ".join(str(item) for item in detail)
    return str(detail or "")


def _classify(key: str, exc: BaseException, user: str = "") -> Outcome:
    """What to tell the user about ``exc``, and what to log; ``user`` is the user's id, if known."""
    from lex.lex_app.reflex.data import LexApiError

    denied = results.message("lex.ui.denied", "You are not permitted to do this.")
    if isinstance(exc, results.NotFound):           # what the page is about is not there: the not-found page
        outcome = Outcome("missing", exc.title, exc.message, action=exc.action)
    elif isinstance(exc, results.Refuse):
        outcome = Outcome("refused", exc.title, exc.message, action=exc.action)
    elif isinstance(exc, LexApiError) and exc.status == 401:        # the sign-in ended (the token expired)
        logger.warning("lex.ui handler %s: lex-app's API no longer took the sign-in of user %s", key,
                       user or "(unknown)")
        outcome = Outcome("denied", "", results.message(
            "lex.ui.api.signed_out", "Your sign-in has ended. Sign in again, then try once more."))
    elif isinstance(exc, _NotPermitted) or (isinstance(exc, LexApiError) and exc.denied):
        logger.warning("lex.ui handler %s was not permitted for user %s", key, user or "(unknown)")
        outcome = Outcome("denied", getattr(exc, "title", ""), getattr(exc, "sentence", "") or denied,
                          action=getattr(exc, "action", ()))
    elif isinstance(exc, LexApiError) and 400 <= exc.status < 500 and exc.detail is None:
        # Not lex-app's own words (a proxy's page): the status, said for people; the page itself only in the log.
        import http

        logger.warning("lex.ui handler %s: lex-app's API answered %s without its own words: %r", key, exc.status,
                       exc.text)
        try:
            reason = http.HTTPStatus(exc.status).phrase
        except ValueError:
            reason = ""
        outcome = Outcome("refused", "", results.message(
            "lex.ui.api.refused_status", "This request was refused ({status}{reason}). Try again; if it happens "
            "again, tell your administrator.", status=exc.status, reason=f" {reason}" if reason else ""))
    elif isinstance(exc, LexApiError) and 400 <= exc.status < 500:
        outcome = Outcome("refused", "", _detail_text(exc.detail) or denied)
    else:
        try:
            from rfds.platform.errors import new_incident_id

            reference = new_incident_id()
        except Exception:  # noqa: BLE001
            reference = uuid.uuid4().hex[:8].upper()
        if _log_text():
            logger.error("lex.ui handler %s failed [%s]", key, reference, exc_info=exc)
        else:
            logger.error("lex.ui handler %s failed [%s] type=%s", key, reference, type(exc).__name__)
        outcome = Outcome(
            "error",
            results.message("lex.ui.error.title", "Something went wrong"),
            results.message("lex.ui.error.reference", "Something went wrong. Reference: {incident}", incident=reference),
            reference=reference,
        )
    if OUTCOMES is not None:
        OUTCOMES.append(outcome)
    return outcome


def _toast(outcome: Outcome, place: str = "") -> results.Toast:
    """A failure as a toast. A refusal's button (``ui.Refuse(action=)``) is the toast's when the server noted it at
    ``place`` (``offers.toast_place``): the button sends only that place, and the toast's close drops it."""
    action: tuple = ()
    if outcome.action and place:
        from lex.lex_app.reflex.ui.state import State

        action = (outcome.action[0], State.ui_offered, (place,))
    offer = place if action else ""
    if outcome.kind in ("refused", "missing", "denied") and outcome.title:  # the title heads it, the sentence under it
        return results.Toast(outcome.title, "warning", outcome.message, action=action, offer=offer)
    return results.Toast(outcome.message, "warning" if outcome.kind in ("refused", "missing") else "error",
                         action=action, offer=offer)


def _toast_offering(state: Any, outcome: Outcome) -> results.Toast:
    """:func:`_toast`, its button noted for the tab first (``state``: lex.ui's State, its lock held)."""
    from lex.lex_app.reflex.ui import offers

    return _toast(outcome, offers.toast_place(state, outcome.action) if outcome.action else "")


def _in_place(outcome: Outcome, receives: Any, kind: str) -> bool:
    """Whether a refusal is shown in the form the user sent, rather than as a toast.

    A form's or dialog's handler that refused (or was denied); not an unexpected failure. A dialog
    that started a job closed when the job started: there is no form left to show it in. A field's
    ``on_change=`` handler and a button beside the submit (``buttons=``) are not the form's: their refusal is a toast.
    """
    return (receives is not None and receives.marks and outcome.kind != "error"
            and not (kind == "job" and receives.dialog))


async def _refusal(session: context.Session, requirements: tuple | None) -> str | None:
    """``None`` when ``requires=`` is met (or not declared); else the refusal's sentence ('' for lex-app's).

    lex-app's permissions first, then the project's rules (:func:`rule_refusal`).
    """
    if not requirements:
        return None
    asked = [item for item in requirements if isinstance(item, guard.Requirement)]
    if asked and not guard.granted(tuple(asked), await session.permissions()):
        return ""
    return await rule_refusal(session, guard.rules_of(requirements))


def _ask(rule: guard.Rule, user: context.User, params: context.Params) -> Any:
    """One rule's answer: True, or the refusal's sentence ('' for lex-app's), or the ``ui.Refuse`` it returned or
    raised (its words and the button it offers). Anything else raises."""
    try:
        answer = rule.fn(user, params)
    except results.Refuse as refused:               # raised as in a handler: the refusal, not a failure
        return refused
    if answer is True:
        return True
    if answer is False or answer is None:
        return ""
    if isinstance(answer, (str, results.Refuse)):
        return answer
    raise TypeError(f"{rule!r} answered {answer!r}; a rule returns True, False, the sentence the user is refused with, "
                    f"or a ui.Refuse.")


async def rule_refusal(session: context.Session, rules: tuple) -> str | None:
    """Ask the project's ``rules`` for the session's user and page, each at most once per event.

    They run on a worker thread: a rule may query the database. ``None`` when every rule grants;
    else the first refusal's sentence. A rule that raises raises here: the caller refuses.
    """
    user = None
    for one in rules:
        if one not in session.rules:
            user = user or await context.with_permissions(session)
            session.rules[one] = await pools.run("interactive", _ask, one, user, session.params)
        if session.rules[one] is not True:
            return session.rules[one]
    return None


def dialogs_hold(fn: Any) -> bool:
    """Whether a dialog's ``disabled=`` may hold back ``fn``, its submit (G84)."""
    from lex.lex_app.reflex.ui.pages import dialogs

    return dialogs.holds_back(fn)


async def _held_back(state: Any, fn: Any) -> Exception | None:
    """A dialog's ``disabled=`` holding back its submit ``fn`` now: the refusal in the reason's words, else ``None``.
    Read where the submit runs, whatever reached it -- the dialog's send or the handler's event sent straight."""
    from lex.lex_app.reflex.ui.pages import dialogs

    reason = await dialogs.held_back(state, fn)
    return results.Refuse(reason) if reason is not None else None


def _reads_for_dialog(fn: Any) -> bool:
    """Whether ``fn`` is a ``ui.dialog``'s ``check=`` or ``load=``: a read, which runs while viewing as someone."""
    from lex.lex_app.reflex.ui.pages import dialogs

    return dialogs.reads(fn)


async def _session(state: Any, requirements: tuple | None,
                   writes: bool = False) -> tuple[context.Session | None, Exception | None]:
    """Who is acting, and the failure that stops the run (``requires=`` not met, or none).

    ``writes``: the handler is an action or a job not declared ``while_viewing=True``: refused while the tab views the
    app as someone (``ui.view_as``); every handler is refused once the project's rule no longer grants the view.

    Never raises: the wrappers call it before taking the user's lock, and a failure is reported
    like a failure of the body. (Under Reflex's Redis manager a block that raises is not stored.)
    """
    try:
        session = await context.resolve(state)
    except Exception as exc:  # noqa: BLE001 - reported like a failure of the body
        return None, exc
    try:
        refusal = await _refusal(session, requirements)
        if refusal is not None:
            return session, _NotPermitted(refusal)
        from lex.lex_app.reflex.ui import viewing

        return session, await viewing.settle(state, session, writes)
    except Exception as exc:  # noqa: BLE001
        return session, exc


async def check_page_requires(state: Any, requires: tuple) -> None:
    """Refuse a table's read when the user does not meet the ``requires=`` of the page it is on.

    The page shows a refused user no table, but its events can be sent by name: each read asks the
    page's permissions and rules first, as a handler asks its own. Raises RFDS's ``RFDSUserError`` with
    the refusal's sentence (a rule's own, else lex-app's), which the table shows in its error slot.
    """
    session, failure = await _session(state, tuple(requires))
    if failure is not None:
        from rfds.errors import RFDSUserError

        outcome = _classify(type(state).__name__, failure, _user_id(session))
        error = RFDSUserError(outcome.message)
        error.lex_action = outcome.action           # a rule's ui.Refuse(action=): the table offers its button
        error.lex_refused = outcome.kind != "error"     # amber in the table, a failure red (batch S, S18)
        raise error


def _user_id(session: context.Session | None) -> str:
    return session.user.id if session is not None else ""


def _theirs(state: Any, session: context.Session | None) -> bool:
    """Whether the tab is still the person's a run started for. Call inside ``async with self``.

    The tab's states record whom they were filled for (``ui.State._ui_for``, see ``tabs``): once another person signed
    in on the tab, a run of the last one writes, says and marks nothing more there -- also a run in another backend
    process, which ``tabs.forget_tab`` in this one cannot reach.
    """
    held = str(getattr(state, "_ui_for", "") or "")
    return not held or session is None or held == session.user.id


def _keeps_tab(state: Any, session: context.Session | None, run: Any = None) -> bool:
    """The one guard every write, mark, word and hand-on of a run passes before it reaches the tab.

    ``False`` once another person signed in on the tab (:func:`_theirs`), or once ``run`` was forgotten there
    (``tabs.forget_tab`` in this process); a run found so is marked forgotten and superseded from then on, so it
    writes, says, records and hands on nothing more -- in whichever backend process it runs. Call holding the tab's
    lock; :func:`_reaches_tab` takes it.
    """
    if run is not None and run.forgotten:
        return False
    if _theirs(state, session):
        return True
    if run is not None:
        run.forgotten = run.superseded = run.cancel = True
    return False


async def _reaches_tab(state: Any, session: context.Session | None, run: Any = None) -> bool:
    """:func:`_keeps_tab`, taking the tab's lock first: asked right before something leaves for the browser."""
    if run is not None and run.forgotten:
        return False
    async with state:
        return _keeps_tab(state, session, run)


async def _shielded(wind_up: Any) -> Any:
    """Run the coroutine ``wind_up`` to its end even if the caller is cancelled meanwhile.

    A cancellation that arrives while it waits for the user's lock or runs is held back until it
    has finished, then re-raised, so a run is never left marked "running".
    """
    task = asyncio.ensure_future(wind_up)
    cancelled: asyncio.CancelledError | None = None
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError as exc:
            cancelled = exc     # also when the wind-up had just finished: the caller was cancelled all the same
    if cancelled is not None:
        raise cancelled
    return task.result()


#: A running job's working copy (by id) -> (that copy, its ``self.progress``).
_REPORTERS: dict[int, tuple[Any, _Reporter]] = {}
_REPORTERS_LOCK = threading.Lock()

_NOT_IN_A_JOB = ("self.progress(fraction, message) belongs in a @ui.job: call it in the job's body, or in a "
                 "thread the body started, while the job runs. An action or a load shows no progress; make "
                 "long work a @ui.job.")


def reporter(target: Any) -> Callable[..., None]:
    """``self.progress``: show a running job's progress in the page, like ``yield ui.progress(...)``.

    Callable from the job's body and from any thread the body started (a library's callback), and
    it returns at once (see :class:`_Reporter`). It writes only the progress. It is the one part of
    ``self`` that is safe from another thread: a thread the body started reads and writes no other
    field. Once the job was stopped it raises :class:`Stopped`; after the job ended, or anywhere but
    a job, a ``RuntimeError`` that says so.
    """
    with _REPORTERS_LOCK:
        found = _REPORTERS.get(id(target))
    if found is not None and found[0] is target:
        return found[1]

    def progress(fraction: float, message: str = "") -> None:
        raise RuntimeError(_NOT_IN_A_JOB)

    return progress


async def _drive(inv: context.Invocation, pool: str, fn: Callable[..., Any], target: Any,
                 args: tuple, kwargs: dict, *, reports: bool = False,
                 cancelled: Callable[[], bool] = lambda: False, slow_after: float | None = None) -> AsyncIterator[Any]:
    """Run the body on ONE pool thread; yield a ``_Step`` for each of its yields, then a ``_Return``.

    The body's thread waits at each yield until the consumer has handled the step (and may have
    set ``step.stop``, which raises :class:`Stopped` at that yield: the body may catch it and
    return, or let it through; a body that yields again fails with a ``RuntimeError``). When the
    consumer stops early (closes this generator, fails, or is cancelled), the body is told to
    stop at its yield, and this generator returns only once the body's thread has finished, so
    the body's own cleanup never runs after the consumer has moved on.

    With ``reports=True`` (a job), ``self.progress(...)`` on ``target`` -- from the body's thread or
    any other -- keeps the latest report and returns at once; the consumer gets a ``_Report`` with
    it, at most :data:`REPORTS_PER_SECOND` a second, and the one still waiting when the body ends.
    Once a report was answered with ``stop``, or ``cancelled()`` (Stop was pressed), the next call
    raises :class:`Stopped` where it was made; the body ending with it, or returning after catching
    it, is a stopped run. A stopped run ends with ``_Return(value, stopped=True)``.

    With ``slow_after`` (a load), :data:`_SLOW` is yielded once when the body is still running that many seconds
    after it was handed to the pool: the consumer marks the load slow, and the body goes on.
    """
    loop = inv.loop
    queue: asyncio.Queue = asyncio.Queue()
    lock = threading.Lock()
    closed = False
    halted = False                       # a report was answered with stop
    outstanding: set[_Step] = set()      # the steps threads are waiting on

    def emit(value: Any, kind: type = _Step) -> bool:
        nonlocal halted
        step = kind(value)
        with lock:
            if closed:
                halted = halted or kind is _Report
                return True
            outstanding.add(step)
        loop.call_soon_threadsafe(queue.put_nowait, step)
        step.done.wait()
        with lock:
            outstanding.discard(step)
            if step.stop and kind is _Report:
                halted = True
        return step.stop

    reports_to = _Reporter(loop, queue, cancelled) if reports else None

    def was_stopped() -> bool:
        with lock:
            return halted or (reports_to is not None and reports_to.stopped)

    def body() -> Any:
        token = context.enter(inv)
        try:
            access = guard.acting_user(inv.session.user) if inv.orm else guard.block_queries(inv.handler)
            with access:
                try:
                    out = fn(target, *args, **kwargs)
                    if not inspect.isgenerator(out):
                        # self.progress raised the stop and the body caught it: a stopped run all the same
                        return _StoppedWith(out) if was_stopped() else out
                    try:
                        while True:
                            if emit(next(out)):
                                try:
                                    out.throw(Stopped())
                                except GeneratorExit:      # let through or re-raised (ui.Stopped is one)
                                    return _StoppedWith(None)
                                except StopIteration as done:
                                    return _StoppedWith(done.value)
                                try:                       # it yielded again: it is not let go on
                                    out.close()
                                except Exception as exc:  # noqa: BLE001 - the error to report is that it went on
                                    raise _went_on() from exc
                                raise _went_on()
                    except StopIteration as done:
                        # self.progress raised the stop and the body caught it: a stopped run all the same
                        return _StoppedWith(done.value) if was_stopped() else done.value
                except GeneratorExit:
                    if was_stopped():        # self.progress raised the stop, and the body let it through
                        return _StoppedWith(None)
                    raise
        finally:
            context.leave(token)

    if reports_to is not None:
        with _REPORTERS_LOCK:
            _REPORTERS[id(target)] = (target, reports_to)
    task = asyncio.ensure_future(pools.run(pool, body))
    task.add_done_callback(lambda _: queue.put_nowait(_END))
    slow_at = None if slow_after is None else loop.time() + slow_after
    try:
        while True:
            if slow_at is not None:
                try:
                    item = await asyncio.wait_for(queue.get(), max(0.0, slow_at - loop.time()))
                except TimeoutError:
                    slow_at = None
                    yield _SLOW                             # still running: the consumer says so
                    continue
            else:
                item = await queue.get()
            if item is _END:
                if reports_to is not None and reports_to.pending:
                    item = _Report(reports_to)          # the last report still on its way: shown before the end
                    item.value = reports_to.take()
                    yield item
                    item.done.set()
                break
            if isinstance(item, _Report) and not item.reporter.pending:
                continue                                # already shown with the end's report
            if isinstance(item, _Report):
                item.value = item.reporter.take()       # the latest, not the one when it was posted
            yield item
            item.done.set()
    finally:
        try:
            with lock:
                closed = True
                waiting = list(outstanding)
            for step in waiting:                                # stopped early: let the waiting threads go
                if not step.done.is_set():
                    step.stop = True
                    step.done.set()
            if not task.done():
                try:
                    await asyncio.shield(task)                  # the body's cleanup completes first
                except Exception as exc:  # noqa: BLE001 - the consumer is leaving; its own error is what it reports
                    if _log_text():
                        logger.warning("lex.ui handler %s: the body's cleanup failed after the run was stopped",
                                       inv.handler, exc_info=exc)
                    else:
                        logger.warning("lex.ui handler %s: the body's cleanup failed after the run was stopped "
                                       "type=%s", inv.handler, type(exc).__name__)
        finally:
            # Also when the consumer is cancelled while it waits for the body's cleanup: the reporter goes.
            if reports_to is not None:
                with reports_to.lock:
                    reports_to.ended = True
                with _REPORTERS_LOCK:
                    _REPORTERS.pop(id(target), None)
    value = await task
    if isinstance(value, _StoppedWith):
        yield _Return(value.value, stopped=True)
    else:
        yield _Return(value)


def _lines_shown(state: Any, key: str, given: Any) -> list:
    """``ui.lines`` a handler returned: success only is one toast (returned); else they wait in the page's slot
    for the handler (``ui_lines``, never stored), replacing its lines before them. When the page the tab shows
    has no slot for it (a table's row action, another page), each line is a toast in its tone: none is lost.
    Hold the tab's lock."""
    from lex.lex_app.reflex.ui.pages import jobparts, vocab

    if all(one.tone == "success" for one in given.lines):
        return [results.Toast(" ".join(one.text for one in given.lines), "success")]
    if not vocab.has_slot(getattr(state, "_ui_page", ""), key):
        return [results.Toast(one.text, one.tone) for one in given.lines]
    runs.lines_write(state, key, [{"tone": jobparts.inline_tone(one.tone), "text": one.text} for one in given.lines])
    return []


async def _shown(state: Any, key: str, found: list) -> tuple[list, Any]:
    """What a handler returned that lex.ui shows itself -- ``ui.results`` (its dialog) and ``ui.lines`` -- written to
    the page; returns (what is left for :func:`results.to_events`, the last ``ui.results`` or ``None``).

    Call holding the tab's lock (an action's live state, a job's ``async with self``).
    """
    if not any(isinstance(item, (results.Results, results.Lines, results.OpenDialog)) for item in found):
        return found, None
    rest: list = []
    last = None
    for item in found:
        if isinstance(item, results.Results):
            last = item
        elif isinstance(item, results.Lines):
            rest.extend(_lines_shown(state, key, item))
        elif isinstance(item, results.OpenDialog):
            # Kept in the tab's state, never sent to the browser: ui_dialog_next takes it back, once, as the next event.
            from lex.lex_app.reflex.ui.pages import dialogs
            from lex.lex_app.reflex.ui.state import State

            state._ui_dialog_next = [dialogs.name_of(item.dialog), str(item.dialog.title), list(item.values),
                                     context.user_id_of(state)]
            rest.append(State.ui_dialog_next())
        else:
            rest.append(item)
    if last is not None and forms.written_by(state, key):     # a once=True dialog's write: kept in it (G71)
        state.ui_dialog_results = [dict(one) for one in last.items]
    elif last is not None:
        from lex.lex_app.reflex.ui.pages import jobparts

        (await state.get_state(jobparts.ResultsView))._show(last)
    return rest, last


#: What a guarded form's page runs once its "sent" mark arrived: two animation frames -- React has drawn the mark and
#: RFDS's guard has re-taken the form's snapshot -- then it asks for the navigation (``State.ui_go``).
AFTER_SNAPSHOT_JS = "new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done(true))))"


def _held_goto(found: list) -> tuple[list, list]:
    """A form's handler's results: (what reaches the browser at once, the navigations held until the form is sent)."""
    gotos = [one for one in found if isinstance(one, results.Goto)]
    return [one for one in found if not isinstance(one, results.Goto)], gotos


def _sending_on(state: Any, fn: Any, gotos: list) -> list:
    """The events that send the person on once the form ``fn`` receives for was marked sent.

    An unguarded form's navigation goes at once. A guarded form's (``ui.form(guard=True)``) is kept here and the page
    asks for it two frames later (:data:`AFTER_SNAPSHOT_JS`, ``State.ui_go``): the browser applies a navigation in the
    same task it receives it, before React has drawn the form clean, and RFDS's guard would then ask "Leave without
    sending?" -- or drop the navigation -- after a successful send. Call holding the state's lock.
    """
    if not gotos:
        return []
    events = results.to_events(gotos)                    # recorded (``result.goto``), and what an unguarded form sends
    if not forms.guarded(fn):
        return events
    from lex.lex_app.reflex.ui.state import State as UiState

    last = gotos[-1]
    state._ui_going = [str(last.path), bool(last.replace)]
    return [rx.call_script(AFTER_SNAPSHOT_JS, callback=UiState.ui_go)]


def _tables_of(state: Any) -> list:
    """The events that make the tables reading this state's ``@ui.rows`` handlers read again."""
    from lex.lex_app.reflex.ui.pages import rows_table

    return rows_table.reread_events(owner=type(workcopy.raw(state)))


def _mark(wrapper: Callable[..., Any], fn: Callable[..., Any], kind: str, **options: Any) -> None:
    wrapper.__ui_kind__ = kind
    wrapper.__ui_key__ = fn.__qualname__
    wrapper.__ui_fn__ = fn
    wrapper.__ui_options__ = options


def own_handlers(cls: Any) -> None:
    """Give ``cls`` its own copy of each lex.ui handler it took from a state mixin.

    Reflex copies a mixin's handlers into every state that uses it, closure and all, so each copy
    would keep the mixin's key: the states would share one running status, one repeat guard and one
    page-load entry. Each such handler is decorated again here, from its body, under the state's
    own name (``Concrete.export``), as if it had been written on the state.
    """
    for name, handler in list(getattr(cls, "event_handlers", {}).items()):
        fn = getattr(handler, "fn", None)
        again = getattr(fn, "__ui_again__", None)
        if again is None or fn.__ui_key__ == fn.__qualname__:
            continue
        body = fn.__ui_fn__
        copy = types.FunctionType(body.__code__, body.__globals__, body.__name__, body.__defaults__, body.__closure__)
        copy.__kwdefaults__ = body.__kwdefaults__
        copy.__annotations__ = body.__annotations__
        copy.__doc__ = body.__doc__
        copy.__module__ = body.__module__
        copy.__qualname__ = fn.__qualname__                 # Reflex already named the copy after the state
        cls._add_event_handler(name, again(copy))


def _sibling_call(key: str, name: str) -> RuntimeError:
    caller = context.active()
    return RuntimeError(
        f"{caller.handler if caller else 'a handler'} called the handler self.{name}() ({key}). A handler "
        "called from another handler's body does not run. Move the shared work into a method whose name "
        f"starts with '_' (self._{name}()) and call it from both handlers."
    )


#: How long an ``exclusive=True`` run goes before the page's working line appears, in seconds.
WORKING_AFTER_SECONDS = 1.0


def _exclusive_held(state: Any) -> dict:
    """The exclusive run holding the page this tab shows -- ``{"key", "words", "working"}`` -- or ``{}``."""
    holds = dict(getattr(state, "_ui_exclusive", {}) or {})
    return dict(holds.get(state._ui_page) or {})


def _exclusive_refusal(state: Any, key: str) -> results.Refuse | None:
    """"Send the plan is running. Try again when it has finished." while another exclusive run holds this tab's page;
    else ``None``.

    The holder's own handler is not refused here: pressed again, it is ignored (:func:`_exclusive_own`)."""
    held = _exclusive_held(state)
    if not held or held.get("key") == key:
        return None
    return results.Refuse(results.message("lex.ui.exclusive.wait",
                                          "{words} is running. Try again when it has finished.",
                                          words=held.get("words", "")))


def _late_refusal(state: Any, key: str, fn: Callable[..., Any]) -> results.Refuse | None:
    """The hold, checked again as a reviewed job starts after its review's key was spent: refused or a repeat of
    the holder, the review is used up, so the person is told to open it again (a repeat is not ignored silently)."""
    held = _exclusive_held(state)
    if not held:
        return None
    if held.get("key") == key:
        return results.Refuse(results.message("lex.ui.exclusive.again",
                                              "{words} is running. Open the review again when it has finished.",
                                              words=runs.words_of(fn)))
    return results.Refuse(results.message("lex.ui.exclusive.wait.review",
                                          "{words} is running. Open the review again when it has finished.",
                                          words=held.get("words", "")))


def _again_refusal(fn: Callable[..., Any]) -> results.Refuse:
    """A reviewed job confirmed while a run of it with the same values is going: not ignored silently, since the
    person confirmed a review -- told, and the review ends."""
    return results.Refuse(results.message("lex.ui.review.running",
                                          "{words} is running. Open the review again when it has finished.",
                                          words=runs.words_of(fn)))


#: How long a ``stop_on_leave`` job's start in a new visit waits for the last visit's run to stop, in seconds.
STOPPING_WAIT_SECONDS = 10.0


async def _older_visits_stopped(state: Any, token: str, key: str, claimed_as: str, fn: Callable[..., Any],
                                arg: str) -> Any:
    """``None`` once no run of ``key`` claimed in another visit goes in the tab -- each asked to stop now -- or the
    refusal when one is still going after :data:`STOPPING_WAIT_SECONDS`.

    While it waits the job shows as running (its button's spinner) and its progress says "Waiting for the last run to
    stop" (``runs.WAITING``): the person sees why nothing starts yet. Both go when the wait ends."""
    mine = runs.visit_of(claimed_as)
    deadline = time.monotonic() + STOPPING_WAIT_SECONDS
    shown = False
    try:
        while True:
            older = runs.older_visits(token, key, mine)
            if not older:
                return None
            for one in older:
                one.cancel = True                      # it left its visit: it stops at its next yield
            if not shown:
                async with state:
                    running = dict(state.ui_running)
                    running[key] = [*running.get(key, []), arg]
                    state.ui_running = running
                    state.ui_progress_message = {**dict(state.ui_progress_message), key: runs.WAITING}
                shown = True
            if time.monotonic() >= deadline:
                return results.Refuse(results.message(
                    "lex.ui.job.stopping", "{words} is still stopping on the page you left. Try again in a moment.",
                    words=runs.words_of(fn)))
            await asyncio.sleep(0.05)
    finally:
        if shown:
            async with state:
                running = dict(state.ui_running)
                left = list(running.get(key, []))
                if arg in left:
                    left.remove(arg)
                if left:
                    running[key] = left
                else:
                    running.pop(key, None)
                state.ui_running = running
                said = dict(state.ui_progress_message)
                if said.get(key) == runs.WAITING:
                    said.pop(key)
                    state.ui_progress_message = said


def _queue_going(fn: Callable[..., Any]) -> results.Refuse:
    """A queue's start while the tab's stored mark says its run goes where this process cannot see its rows."""
    return results.Refuse(results.message("lex.ui.queue.going",
                                          "{words} is running. Its rows show here when it has finished.",
                                          words=fn.__name__.replace("_", " ").strip().capitalize()))


def _same_start(token: str, key: str, claimed_as: str, review_key: str) -> bool:
    """Whether the run going for this call was started with this very review key: the same job event sent again
    (a replay) while the first start runs -- ignored, so it never ends the key the first start is about to spend."""
    going = runs.active(token, key, claimed_as)
    return going is not None and bool(review_key) and going.review == review_key


def _claimed_as(fn: Callable[..., Any], args: tuple, kwargs: dict, latest: bool, queued: bool,
                visit: int | None = None) -> str:
    """What a start claims in the tab (``runs.claim``): its call -- every argument, a table's rows once given -- so
    the same call again is a repeat; ``latest=True`` makes every start its own, a queue's job is one run per tab.
    ``visit``: a ``stop_on_leave`` job's claim is the visit's -- a start in a new visit is never a repeat of the last
    visit's run, which stops at its next yield."""
    if queued:
        return "queue"
    call = runs.call_key(fn, args, kwargs)
    if visit is not None:
        call = f"{call}|visit {visit}"
    return f"{call}|{uuid.uuid4().hex}" if latest else call


def _review_call(fn: Callable[..., Any], args: tuple, kwargs: dict, sent_from: str) -> str:
    """The call a job's review key is bound to, from the values the body receives (a table's rows once given): the
    same helper the review used as it opened (``jobparts.review_call``)."""
    from lex.lex_app.reflex.ui.pages import jobparts

    return jobparts.review_call(fn, args, kwargs, sent_from)


def _exclusive_own(state: Any, key: str) -> bool:
    """Whether the exclusive run holding this tab's page is ``key`` itself: pressed again, it is ignored."""
    return _exclusive_held(state).get("key") == key


def _exclusive_take(state: Any, key: str, fn: Callable[..., Any]) -> str:
    """An exclusive run starts on the page this tab shows: its other buttons wait. Returns that page; hold the
    tab's lock. Each page has its own hold: a run on another page of the tab keeps its own."""
    page = state._ui_page
    held = {"key": key, "words": runs.words_of(fn), "working": ""}
    state._ui_exclusive = {**dict(state._ui_exclusive), page: held}
    state.ui_exclusive = dict(held)
    return page


def _exclusive_working(state: Any, key: str, page: str) -> None:
    """The exclusive run ``key`` on ``page`` has gone on for a second: its working line appears. Hold the lock."""
    holds = dict(state._ui_exclusive)
    held = dict(holds.get(page) or {})
    if held.get("key") != key:
        return
    held["working"] = "yes"
    state._ui_exclusive = {**holds, page: held}
    if state._ui_page == page:
        state.ui_exclusive = dict(held)


def _exclusive_release(state: Any, key: str, page: str) -> None:
    """The exclusive run ``key`` on ``page`` ended: that page's buttons are free again. Hold the tab's lock."""
    holds = dict(state._ui_exclusive)
    if dict(holds.get(page) or {}).get("key") == key:
        holds.pop(page, None)
        state._ui_exclusive = holds
    if state._ui_page == page and dict(state.ui_exclusive).get("key") == key:
        state.ui_exclusive = {}


#: The key a raw hold is noted under (``ui.hold``): never a lex.ui handler's key; a uuid follows, the ticket's own.
_RAW_HOLD = "raw|"


class _Hold:
    """``ui.hold``: raw code takes, sees and gives back lex.ui's per-page hold -- the one an ``exclusive=True`` run
    takes -- so a page half raw and half lex.ui runs one operation at a time (G64).

    In a raw background handler (``@ui.custom(background=True)``), around work done outside the tab's lock::

        async with ui.hold(self, "Saving the plan") as ticket:
            if not ticket:
                return                                # something else holds the page
            await save_the_plan()                     # lex.ui's buttons on the page wait, in these words

    The context manager takes the hold under the tab's lock (``async with self``) and gives it back under it however
    the block ends. The two halves, for a hold that spans several events: ``ticket = await ui.hold.take(self,
    words)`` (a ticket, or ``None`` while anything holds the page) and ``await ui.hold.release(self, ticket)`` -- in a
    background handler each inside ``async with self``, the release in a ``finally``. A ticket names the page the
    hold was taken on and the hold itself: a release frees that one only, never another raw hold or a lex.ui run.
    Leaving the page does not free it: one at a time holds across navigation, as for lex.ui's own runs. A hold
    ends by its ticket (the context manager's ``finally`` gives it back whatever happens), by the tab's end, or by
    lex.ui's sweep when the process that took it is gone.
    ``await ui.hold.words(self)`` says what holds the page shown now ("" when nothing): a lex.ui run's words too.
    ``ui.hold.shown`` is the same words as a browser value, for a raw component (``disabled=ui.hold.shown != ""``).
    ``self`` is any state of the tab. While a hold is on, every lex.ui handler pressed on its page is refused in
    its words ("Saving the plan is running. Try again when it has finished.").
    """

    @staticmethod
    async def _ui(state: Any) -> Any:
        from lex.lex_app.reflex.ui.state import State

        target = getattr(state, "__wrapped__", state)
        return state if isinstance(target, State) else await state.get_state(State)

    async def take(self, state: Any, words: str) -> dict | None:
        if not isinstance(words, str) or not words.strip():
            raise TypeError(f"ui.hold.take(state, words) takes the words of what runs, such as \"Saving the plan\"; "
                            f"got {words!r}")
        ui_state = await self._ui(state)
        if _exclusive_held(ui_state):
            return None
        page = ui_state._ui_page
        # The process that took it: the sweep frees it once that process is gone, and only then (runs.sweep).
        held = {"key": f"{_RAW_HOLD}{uuid.uuid4().hex}", "words": words, "working": "yes", "boot": runs.BOOT}
        ui_state._ui_exclusive = {**dict(ui_state._ui_exclusive), page: held}
        ui_state.ui_exclusive = {name: value for name, value in held.items() if name != "boot"}   # the browser's
        return {"page": page, "key": held["key"]}

    async def release(self, state: Any, ticket: Any) -> None:
        if not (isinstance(ticket, dict) and str(ticket.get("key", "")).startswith(_RAW_HOLD)):
            if ticket is None:
                return
            raise TypeError(f"ui.hold.release(state, ticket) takes the ticket ui.hold.take returned; got {ticket!r}")
        ui_state = await self._ui(state)
        _exclusive_release(ui_state, ticket["key"], ticket.get("page", ""))

    async def words(self, state: Any) -> str:
        return str(_exclusive_held(await self._ui(state)).get("words", ""))

    @property
    def shown(self) -> Any:
        from lex.lex_app.reflex.ui.state import State

        return State.ui_exclusive.get("words", "").to(str)

    def __call__(self, state: Any, words: str) -> Any:
        hold = self

        @contextlib.asynccontextmanager
        async def held():
            async with _locked(state):
                ticket = await hold.take(state, words)
            try:
                yield ticket
            finally:
                if ticket is not None:
                    async with _locked(state):
                        await hold.release(state, ticket)

        return held()


def _locked(state: Any) -> Any:
    """The tab's lock for a background handler's state (``async with self``); nothing for a handler holding it."""
    if type(state).__name__ == "StateProxy" or hasattr(state, "_self_actx"):
        return state
    return contextlib.nullcontext()


hold = _Hold()


def _guard_stale() -> results.Refuse:
    from lex.lex_app.reflex.ui.state import DIALOG_STALE

    return results.Refuse(results.message(*DIALOG_STALE))


def _gated() -> dict:
    from lex.lex_app.reflex.ui.pages import steps

    return steps._GATED


async def _step_refusal(state: Any, fn: Callable[..., Any]) -> results.Refuse | None:
    """The refusal of a handler held by a page step that is locked now (``ui.step(locked=)``); ``None`` otherwise."""
    from lex.lex_app.reflex.ui.pages import steps

    if f"{fn.__module__}.{fn.__qualname__}" not in steps._GATED:
        return None
    reason = await steps.gate(state, fn)
    return results.Refuse(reason) if reason else None


#: A part of the app could not be built as it started, and no page shows this handler: it may be one that part guards.
UNSTARTED = ("lex.ui.unstarted", "A page of this app could not be started, so this action is not available. Try again "
             "later, or tell the people who run the app.")


def _unstarted() -> results.Refuse:
    return results.Refuse(results.message(*UNSTARTED))


def _spend_guard(fn: Callable[..., Any], key: str, session: Any, args: tuple, kwargs: dict) -> str:
    """A handler a dialog or a confirmation guards (``ui.dialog(check=)``, ``ui.confirm(acknowledge=)``) spends
    the key armed for its values: ``"ok"``, ``"spent"`` (a second press: ignore it), ``"stale"`` (refuse),
    ``"unstarted"`` (refuse: a part failed as the app started and no page shows the handler); ``"ok"`` for a handler
    nothing guards."""
    from lex.lex_app.reflex.ui import leave, review

    if leave.unlearned(fn):                   # a page that could not be built held it: refuse, run nothing
        return "stale"
    if leave.unstarted(fn):                   # a part failed at the start, and no page shows it: it may guard it
        return "unstarted"
    if not review.guarded(fn):
        return "ok"
    try:
        call = review.call_of(fn, args, kwargs, convert=True, leave_out=("values",))
    except TypeError:
        return "stale"
    return review.spend_bound(tab=session.tab, owner=session.user.id, job=f"{fn.__module__}.{fn.__qualname__}",
                              call=call)


#: The longest ``words=`` a handler takes, in characters: a short phrase, said in sentences.
WORDS_MOST = 120


def _check_words(kind: str, words: Any) -> None:
    """``@ui.job(words=)`` / ``@ui.action(words=)``: a short phrase of text, or nothing."""
    if words is not None and (not isinstance(words, str) or not words.strip() or len(words.strip()) > WORDS_MOST
                              or any(ord(one) < 32 for one in words)):
        raise TypeError(f"@ui.{kind}(words=) is what the {kind} is called while it runs, a short phrase on one line "
                        f"(at most {WORDS_MOST} characters) such as \"Sending the plan\"; got {words!r}")


def action(fn: Callable[..., Any] | None = None, *, requires: Any = None, exclusive: bool = False,
           words: str | None = None, while_viewing: bool = False) -> Any:
    """A short handler (under about a second), written as a plain function.

    Its body runs off the event loop on the live state while Reflex holds the user's lock, so
    the same user's other clicks wait. Changes reach the browser at each ``yield`` and at the
    end. On failure, what the browser was not yet shown is discarded and the user is told.

    A body cannot run another handler of the state. Calling another action (``self.reload()``)
    fails this one with an error that says so; calling a load or a job does nothing at all, and
    only ``lex reflex check`` reports it. Move the shared work into a method whose name starts
    with ``_`` (``self._reload()``) and call it from both handlers.

    ``exclusive=True``: while it runs, the page's other buttons wait, as for ``@ui.job(exclusive=True)``.
    ``words="Saving the plan"`` is what the hold, the page's working line and the refusals say it is, as for
    ``@ui.job(words=)``. ``while_viewing=True``: it runs while the tab views the app as someone (``ui.view_as``),
    which refuses every other action and job that is no read of lex.ui's -- the way back (``ui.view_as.end(self)``).
    Its body may change state and the database: only ``self.api`` writes are refused there. Mark only handlers that
    change nothing.
    """
    if not isinstance(exclusive, bool):
        raise TypeError(f"@ui.action(exclusive=) is True or False; got {exclusive!r}")
    if not isinstance(while_viewing, bool):
        raise TypeError(f"@ui.action(while_viewing=) is True or False; got {while_viewing!r}")
    _check_words("action", words)

    def decorate(fn: Callable[..., Any]) -> Any:
        _check_plain(fn, "action")
        if words is not None:
            runs.declare_words(fn, words)
        key = fn.__qualname__
        requirements = guard.normalise(requires)

        async def run(self, *args: Any, **kwargs: Any):
            receives = forms.of(fn)                  # a form's or a dialog's handler: its values are checked first
            arg = runs.arg_key(args, kwargs) if receives is None else ""
            # While viewing as someone, lex.ui's reads run (a dialog's check or load, a field's on_change=); every
            # other action is a write, refused unless declared while_viewing=True.
            reads = (receives is not None and receives.live) or _AS_CHECK.get() or _reads_for_dialog(fn)
            session, failure = await _session(self, requirements, writes=not (while_viewing or reads))
            busy = None                              # refused about the press, not what was entered: a toast
            if failure is None:                      # guarded by a dialog or a confirmation: its key, spent now
                verdict = _spend_guard(fn, key, session, args, kwargs)
                if verdict == "spent":
                    return                           # a second press of what was confirmed once: ignored
                if verdict == "stale":
                    failure = busy = _guard_stale()
                if verdict == "unstarted":
                    failure = busy = _unstarted()
            if failure is None:                      # held by a page step that is locked (``ui.steps``)
                failure = busy = await _step_refusal(self, fn)
            if failure is None and dialogs_hold(fn):  # a dialog's disabled= holds its submit back, however reached
                failure = busy = await _held_back(self, fn)
            if failure is None:                      # another runs exclusively on the page (checked under the lock)
                failure = busy = _exclusive_refusal(self, key)
            if failure is None and picks.holds(fn):  # a ui.pick's item key and value: checked against the state now
                try:
                    args, kwargs = await picks.checked(self, fn, args, kwargs)
                except results.Refuse as exc:
                    failure = busy = exc
            if failure is None and picks.keyed(fn):  # a keyed item's button: its key, checked against the state now
                try:
                    await picks.key_checked(self, fn, args, kwargs)
                except results.Refuse as exc:
                    failure = busy = exc
            held_by_table = table_actions.holds(fn)  # a table's rows: taken from the table, checked now
            pressed = runs.arg_key(args, kwargs)     # what the button sent (its table's token): its spinner's key
            if failure is None and held_by_table:
                try:
                    args, kwargs = await table_actions.given(self, fn, args, kwargs)
                except results.Refuse as exc:
                    failure = busy = exc
                except Exception as exc:  # noqa: BLE001 - reading the table's rows failed: reported like the body
                    failure = exc
            if failure is None and receives is not None:
                try:
                    owner = await forms.owner_of(self, receives)    # the submit's state: its rows and options
                    args, arg, go = forms.receive(self, key, fn, receives, args, kwargs, kind="action", owner=owner)
                    kwargs = {}
                    if held_by_table:
                        arg = pressed
                except Exception as exc:  # noqa: BLE001 - reported below, like a failure of the body
                    failure = exc
                else:
                    if not go:
                        return                       # a field has a problem, or a wizard has steps left
            if failure is None:
                try:                                 # the state to return to
                    inv = context.Invocation(handler=key, kind="action", session=session,
                                             loop=asyncio.get_running_loop(), live=self, orm=requirements is not None,
                                             dialog=_dialog_name(self, fn))
                    inv.saved[id(self)] = (self, workcopy.snapshot(self))
                except Exception as exc:  # noqa: BLE001 - reported below, like a failure of the body
                    failure = exc
            outcome: Outcome | None = None           # how it failed (a refusal included), whatever its words
            ended = ""                               # how it ended, for a caller that runs it itself (a dialog's check)
            held = None                              # exclusive=True: the page this run holds
            # A form's or a dialog's handler: the navigations its body returns (ui.goto) go after the form is marked
            # sent -- a guarded form's once the page has re-taken its snapshot (_sending_on); everything else at once.
            after_sent: list | None = [] if receives is not None and receives.marks else None
            try:
                if failure is None:
                    if exclusive:                    # an action holds the tab's lock: checked and taken at once
                        held = _exclusive_take(self, key, fn)
                    runs.mark_started(self, key, arg)
                    yield                            # the browser sees "running" before the body starts
                    started = time.monotonic()
                    try:
                        async with contextlib.aclosing(_drive(inv, "interactive", fn, self, args, kwargs,
                                                              slow_after=WORKING_AFTER_SECONDS if exclusive
                                                              else None)) as steps:
                            async for step in steps:
                                if step is _SLOW:    # exclusive: going on a second, the page's working line shows
                                    _exclusive_working(self, key, held)
                                    yield
                                    continue
                                found, report = results.split(None if getattr(step, "stopped", False) else step.value,
                                                              handler=key, state=self.get_full_name())
                                if report is not None:
                                    runs.mark_progress(self, key, report)
                                found, _ = await _shown(self, key, found)     # ui.results, ui.lines: in the page
                                _handed_on(key, found)
                                if after_sent is not None:
                                    found, gotos = _held_goto(found)
                                    after_sent.extend(gotos)
                                for event in results.to_events(found):
                                    yield event
                                if isinstance(step, _Step):
                                    inv.saved = {ident: (state, workcopy.snapshot(state))
                                                 for ident, (state, _) in inv.saved.items()}
                                    yield            # flush what the body changed so far
                    except BaseException as exc:     # the body has finished here: aclosing closed the driver
                        for state, snap in inv.saved.values():
                            workcopy.restore(state, snap)
                        if not isinstance(exc, Exception):
                            raise                    # cancelled or closed: no toast
                        failure = exc
                    elapsed = time.monotonic() - started
                    if elapsed > SLOW_ACTION_SECONDS and _is_development():
                        logger.warning("%s took %.1f s as @ui.action; the user's other clicks waited. "
                                       "Make it a @ui.job.", key, elapsed)
                if failure is not None:
                    outcome = _classify(key, failure, user=_user_id(session))
                    ended = outcome.kind
                    for event in results.to_events(after_sent or []):  # its navigation: the form was not sent
                        yield event
                    if (receives is not None and failure is not busy and isinstance(failure, results.Refuse)
                            and failure.fields):
                        # ui.Refuse(fields=): the server's findings drawn at their fields (a side button: the submit's)
                        forms.mark_fields(self, receives.aside or key, receives, failure.fields,
                                          await forms.owner_of(self, receives))
                    if _in_place(outcome, receives, "action") and failure is not busy:
                        forms.refused(self, key, outcome.title, outcome.message)
                    else:
                        for event in results.to_events([_toast_offering(self, outcome)]):
                            yield event
                else:
                    ended = "done"
                    if receives is not None and receives.marks:      # a live handler or a form's button marks nothing
                        forms.done(self, key, close=receives.dialog)
                    for event in _sending_on(self, fn, after_sent or []):   # with the form marked sent
                        yield event
                    for event in _tables_of(self):        # its state's tables read again
                        yield event
            finally:
                if held is not None:
                    _exclusive_release(self, key, held)
                runs.mark_finished(self, key, arg, error=outcome)
                forms.read_ended(self, key)          # a dialog's load= ended: it is no longer reading (O-2)
                _ended(key, ended)

        @functools.wraps(fn)
        def wrapper(self, *args: Any, **kwargs: Any):
            # Reflex calls this and runs the async generator it returns. Called from a handler's
            # body (self.<name>()), the generator would be dropped unrun: say so instead.
            if context.active() is not None:
                raise _sibling_call(key, fn.__name__)
            return run(self, *args, **kwargs)

        _mark(wrapper, fn, "action", requires=requirements, exclusive=exclusive, while_viewing=while_viewing)
        wrapper.__ui_again__ = functools.partial(action, requires=requires, exclusive=exclusive)
        return rx.event(wrapper)

    return decorate(fn) if fn is not None else decorate


async def _merge(inv: context.Invocation, live: Any) -> None:
    """Write every working copy's changes to its state. Call inside ``async with live``."""
    own = type(workcopy.raw(live))
    for state_cls, draft in list(inv.drafts.items()):
        target = live if state_cls is own else await live.get_state(state_cls)
        workcopy.merge(target, draft)


def _limit_message(fn: Callable[..., Any], limit: int) -> str:
    """The refusal of a run over ``limit=``, naming the job as its button does ("Export to CSV")."""
    name = runs.words_of(fn)
    if limit == 1:
        return results.message("lex.ui.job.limit.one", "{name} is running. Try again when it has finished.",
                               name=name)
    return results.message("lex.ui.job.limit", "{name} is running {limit} times. Try again when one has finished.",
                           name=name, limit=limit)


#: Job key (its qualified name) -> the name of its ``workspace=``, for the jobs that have one.
_JOB_WORKSPACE: dict[str, str] = {}
#: Job key -> the module that declared it, for the jobs with ``workspace=``: its outcome is found again by that key
#: alone (the area's name), so two modules may not share one. A review finds its job by the module-qualified id.
_JOB_MODULE: dict[str, str] = {}
#: The keys of the jobs a ``ui.export`` prepares: the file they hand over (``ui.download(file=)``) is kept with their
#: outcome and offered by the card, not sent to the browser as the run ends.
_PREPARED: set[str] = set()
#: ``ui.export(record=)``: job key -> the page parameter naming the record its outcome belongs to.
_EXPORT_RECORD: dict[str, str] = {}
#: ``ui.export(stored=)``: job key -> the name of the method of the job's state that offers a file stored earlier.
_EXPORT_STORED: dict[str, str] = {}
#: ``ui.export(record=)``: job key -> the routes its card is built on; only there does another record drop the file.
_EXPORT_ROUTES: dict[str, set] = {}
#: ``ui.export(stored=)``: job key -> its module-qualified id (:func:`load_id`), by which its state is found.
_EXPORT_KEYS: dict[str, str] = {}


def export_record(key: str, session: Any) -> str | None:
    """The record a run of the export job ``key`` is for: its page parameter's value as the server read the page's
    address (``ui.export(record=)``); ``None`` for a job whose outcome is bound to no record."""
    name = _EXPORT_RECORD.get(key)
    if name is None:
        return None
    try:
        value = session.params.get(name)
    except Exception:  # noqa: BLE001 - no parameters: no record
        value = None
    return "" if value is None else str(value)[:1000]


#: The jobs reviewed before they run (``confirm=``): their one-time keys live in this process's memory.
_REVIEWED: set[str] = set()


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


_ON_END = ("@ui.job(on_end={given!r}) is a @ui.action, a @ui.custom handler or a raw state's @rx.event handler, "
           "given itself or by the name of one of the job's state: it runs after the job ends, with the outcome "
           "({{\"status\", \"message\", \"reference\", \"ended\"}}).")


def _follows_up(found: Any) -> bool:
    """Whether ``found`` may follow a job's end (``on_end=``): a ``@ui.action``, a ``@ui.custom`` handler, or a raw
    state's handler (``@rx.event``) taking the outcome -- not a load, a table's rows, a job or a queue."""
    from reflex.event import EventHandler

    if not isinstance(found, EventHandler) or not found.state_full_name:
        return False
    kind = getattr(found.fn, "__ui_kind__", "")
    if kind == "action":
        return True
    if kind not in ("custom", ""):
        return False
    return _takes_outcome(found.fn)


def _takes_outcome(fn: Any) -> bool:
    """Whether the raw handler ``fn`` (``self`` first) takes a value after ``self``: the job's outcome."""
    try:
        params = list(inspect.signature(fn).parameters.values())[1:]
    except (TypeError, ValueError):
        return True
    return any(one.kind in (one.POSITIONAL_ONLY, one.POSITIONAL_OR_KEYWORD, one.VAR_POSITIONAL) for one in params)


def _on_end_handler(state_cls: Any, on_end: Any) -> Any:
    """``on_end=``: a lex.ui action, a ``@ui.custom`` handler or a raw state's handler, given as itself or as the name
    of a method of the job's state (R1; F-4)."""
    if on_end is None:
        return None
    found = getattr(state_cls, on_end, None) if isinstance(on_end, str) else on_end
    if not _follows_up(found):
        raise TypeError(_ON_END.format(given=on_end))
    return found


def check_on_end(cls: Any) -> None:
    """Refuse, as ``cls`` is created, a job of it whose ``on_end="name"`` names no ``@ui.action`` of ``cls``.

    Called before Reflex sets the class up, so a refused class is never registered. The name is resolved again
    when a run ends; this only makes a misspelling fail at start-up instead of after a real run.
    """
    sources = [cls, *(base for base in cls.__mro__[1:] if base.__dict__.get("_mixin"))]
    for source in sources:
        for name, value in list(source.__dict__.items()):
            fn = getattr(value, "fn", value)
            if getattr(fn, "__ui_kind__", "") != "job":
                continue
            on_end = getattr(fn, "__ui_options__", {}).get("on_end")
            if not isinstance(on_end, str):
                continue
            found = cls.__dict__.get(on_end) or getattr(cls, on_end, None)
            fn = getattr(found, "fn", found)
            kind = getattr(fn, "__ui_kind__", "")
            if kind not in ("action", "custom") or (kind == "custom" and not _takes_outcome(fn)):
                raise TypeError(f"{cls.__name__}.{name}: @ui.job(on_end={on_end!r}) names no @ui.action or "
                                f"@ui.custom handler of {cls.__name__} taking the outcome. on_end is a @ui.action, a "
                                f"@ui.custom handler or a raw state's handler (or the name of one of the job's state): "
                                f"it runs after the job ends, with the outcome.")


def _done_words(value: Any) -> str:
    """A done run's message: the text of the toast the job returned, else lex.ui's standard words."""
    items = list(value) if isinstance(value, (list, tuple)) else [value]
    for item in items:
        if isinstance(item, results.Toast):
            return item.message
    return results.message("lex.ui.job.done", "Done.")


def _stale_review() -> str:
    return results.message("lex.ui.review.stale", "This review is no longer current. Open it again.")


def job(fn: Callable[..., Any] | None = None, *, requires: Any = None, stop_on_leave: bool = False,
        limit: int | None = None, workspace: Any = None, claim: str | None = None, one_at_a_time: str = "tab",
        wait: float = 0, confirm: Any = None, on_end: Any = None, exclusive: bool = False,
        latest: bool = False, opens_after: Any = None, words: str | None = None) -> Any:
    """Long work, written as a plain function; the user keeps working while it runs.

    ``words="Sending the plan"``: what the job is called while it runs -- the hold an ``exclusive=True`` run takes
    (``ui.hold.words``, ``ui.hold.shown``), the line under the page's header, the greyed buttons' reason, its
    refusals ("Sending the plan is running. Try again when it has finished.") and its bar while it has said nothing.
    Without it, the words of the first button that runs it (else its name).

    ``opens_after=NEXT`` (a ``ui.dialog``, or a list of them): the dialog the job opens after it with
    ``ui.open_dialog(NEXT, ...)``. Every page that runs the job -- a button or menu entry, a form's or a dialog's
    submit, a dialog's button or load -- builds the dialog beside it, as a page's ``overlays=[NEXT]`` would: it opens
    only from the job's run, with values only the server holds.

    The body works on a copy of the state. Only what it changed is written back, at each
    ``yield`` and at the end; after a ``yield`` it sees what the user changed meanwhile. One run
    per tab and set of arguments at a time; a repeat is ignored. ``yield ui.progress(...)``
    reports progress; a cancel, or leaving the page with ``stop_on_leave=True``, takes effect at
    a yield: the body gets ``ui.Stopped`` raised there, so the unit in flight completes. It may
    catch it to record what it did not reach, then return (a sentence is shown to the user) or
    re-raise; either way the run ends as stopped. ``except Exception`` does not catch it, and a
    body that yields again after it fails.

    A library that reports progress through a callback gets ``self.progress``, which shows the
    progress as ``yield ui.progress(fraction, message)`` would, also when the library calls it from
    a thread of its own::

        @ui.job
        def build(self, values):
            report = reports.build(values["year"], on_progress=self.progress)
            return ui.download(data=report, filename="report.pdf")

    ``self.progress`` writes only the progress: the job's other fields are written at its next
    ``yield`` and at its end. It never waits: the page gets the latest report, at most four a
    second, and always the last. It is the only part of ``self`` that is safe from another thread:
    a thread the body started reads and writes no other field. Once the job is stopped, the next ``self.progress(...)`` raises the
    stop its next ``yield`` would (``ui.Stopped``), so the library stops too. In an action or a
    load it raises an error saying it belongs in a job; after the job ended, one saying so.

    ``limit=2`` lets at most two runs of the job go at once in each server process, for all users
    together (an expensive read of another system); one user may hold every place. A press beyond that is refused at once, not
    queued: "Export is running 2 times. Try again when one has finished." -- a toast, and
    ``ui.failed``. A form's job is told so in a toast too, not above its submit button: it is about
    the press, not about what was entered, and it no longer holds once a run ends.

    ``workspace=SYNC`` pins the job's area (``self.workspace(SYNC)``) while it runs, so it is not
    dropped mid-run, sign-out included. ``claim="write"`` makes each start take that claim in the
    area: jobs and handlers naming the same claim exclude each other, in the tab or, with
    ``one_at_a_time="user"``, across the person's tabs. A start waits up to ``wait=`` seconds
    (default 0) for the claim, then is refused in words naming what runs: "Send the plan is running.
    Try again when it has finished." (another tab's: "... in another of your tabs") -- a toast and ``ui.failed``,
    as for ``limit=``.
    A start waiting for its claim is not shown as running until it has the claim. ``claim=`` needs
    ``workspace=``. ``self.workspace(SYNC)`` in the body is the pinned area for the whole run. A body
    that claims the job's own claim again with ``area.claim(...)`` under ``one_at_a_time="user"``
    passes ``scope="user"``: ``area.claim`` defaults to ``"tab"``, a different claim.

    With ``workspace=``, each run that started is recorded in the area as it ends: done (with the
    words of the toast it returned), failed (with the incident reference the person was shown) or
    stopped (with the sentence the body returned). ``ui.outcome(Job)`` shows the latest; a run cut
    short by a server restart shows as interrupted. ``on_end="after"`` names a ``@ui.action`` of the
    job's state (or give another state's action itself): it runs after each end of a run that started --
    recorded or, without ``workspace=``, not -- with
    ``{"status", "message", "reference", "ended"}`` (``ended`` in ISO 8601, UTC). It runs while the tab
    is open (the page sends it back; a closed tab never runs it), and its argument is the browser's
    copy of the outcome: decide nothing that matters on it, read the area or other server-side data
    instead. A misspelled name is refused when the state class is created. A start refused
    before it ran (``claim=``, ``limit=``, ``requires=``) records nothing.

    ``confirm=ui.review("Send the plan", summary="_plan_summary", acknowledge=[...], type_word="SEND")``
    makes every button of the job open a review: the summary runs on the server, as the person, and its
    facts are shown with the boxes to tick and the word to type. Confirm (checked again on the server)
    starts the job once, with a one-time key bound to the tab, the person, the job and its arguments.
    The job never starts without that key, not even from an event sent straight to the server: a stale,
    another person's or a made-up key is refused, "This review is no longer current. Open it again.", and
    a second start with a spent key is ignored. A start refused after Confirm (busy, ``limit=``, the area
    gone, a locked step, a form's problem) ends the review: its key and snapshot are dropped. So does a Confirm
    for a run of the job already going with the same values, or while an exclusive run holds the page; the person
    is told "Send the plan is running. Open the review again when it has finished." The key Confirm arms is
    good for 30 seconds: the job's start arrives at once. With ``snapshot=True``
    (and ``workspace=``) the summary returns ``ui.summary(*facts, value=...)``, and the body receives
    that value as ``reviewed=``.

    ``exclusive=True`` makes it one operation at a time on its page, in the tab: while it runs, every other
    lex.ui button and menu entry of that page that runs an action or a job is greyed with "Send the plan is
    running. Try again when it has finished." (its button's words), and such a press sent anyway is refused on
    the server in those words, a toast. After a second a line under the page's header says so too. Tables,
    loads and links stay usable; another page of the tab is not held. ``claim=``/``one_at_a_time=`` stay the
    tool across tabs.

    ``latest=True``: starting the job again in the tab, with any arguments, stops the run going (at its next
    yield, as Stop does) and discards what it would still write -- its fields, toasts, lines and outcome --
    so only the newest run writes. Without it a repeat with the same arguments is ignored.
    """
    from lex.lex_app.reflex.ui import workspace as workspaces

    for name, given in (("exclusive", exclusive), ("latest", latest)):
        if not isinstance(given, bool):
            raise TypeError(f"@ui.job({name}=) is True or False; got {given!r}")
    if latest and exclusive:
        raise TypeError("@ui.job(latest=True, exclusive=True): the page's hold ignores a new start of the running "
                        "job, so the newer run could never take over. Choose one: exclusive=True for one run at a "
                        "time, latest=True for the newest run winning.")
    if latest and limit == 1:
        raise TypeError("@ui.job(latest=True, limit=1): the one place is held by the running run, so a new start is "
                        "refused before it could take over. Leave limit= out, or give it room for the newer run.")
    if latest and claim is not None:
        raise TypeError("@ui.job(latest=True, claim=...): the running run holds the claim, so a new start is refused "
                        "(or waits) before it could take over. Leave claim= out of a job whose newest run wins.")

    if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit < 1):
        raise ValueError(f"@ui.job(limit=) is how many runs of the job may go at once: a whole number, 1 or "
                         f"more; got {limit!r}")
    if workspace is not None and not isinstance(workspace, workspaces.Workspace):
        raise TypeError(f"@ui.job(workspace=) takes a ui.workspace declared at module level; got {workspace!r}")
    if claim is not None and workspace is None:
        raise TypeError("@ui.job(claim=) needs workspace=: a claim is held in the job's area. "
                        "Write @ui.job(workspace=SYNC, claim=\"write\").")
    if claim is not None and (not isinstance(claim, str) or not claim.strip()):
        raise TypeError(f"@ui.job(claim=) is the claim's name, a word such as \"write\"; got {claim!r}")
    if one_at_a_time not in ("tab", "user"):
        raise ValueError(f"@ui.job(one_at_a_time=) is \"tab\" or \"user\"; got {one_at_a_time!r}")
    if isinstance(wait, bool) or not isinstance(wait, (int, float)) or wait < 0:
        raise ValueError(f"@ui.job(wait=) is how many seconds a start waits for the claim: 0 or more; got {wait!r}")
    if on_end is not None and not isinstance(on_end, str):
        _on_end_handler(None, on_end)                  # a handler given as itself is checked now; a name at the end
    from lex.lex_app.reflex.ui import review as reviews

    if confirm is not None and not isinstance(confirm, reviews.Review):
        raise TypeError("@ui.job(confirm=) takes ui.review(...): a job's review is enforced on the server. "
                        "A plain question belongs on its button: ui.button(..., confirm=\"Send it?\").")
    after = _opens_after(opens_after)
    job_workspace = workspace

    _check_words("job", words)

    def decorate(fn: Callable[..., Any]) -> Any:
        _check_plain(fn, "job")
        if words is not None:
            runs.declare_words(fn, words)
        key = fn.__qualname__
        place = f"{fn.__module__}.{fn.__qualname__}"       # limit=: two modules may both have Exports.run
        requirements = guard.normalise(requires)
        if job_workspace is not None:
            first = _JOB_MODULE.setdefault(key, fn.__module__)
            if first != fn.__module__:              # the same module again is a reload: allowed
                raise ValueError(f"@ui.job {key} is declared in {first} and in {fn.__module__}: a job with "
                                 f"workspace= is found by its class and name, so two modules may not "
                                 f"both have it. Rename the state class in one of them.")
        if job_workspace is not None:
            _JOB_WORKSPACE[key] = job_workspace.name
            from lex.lex_app.reflex.ui.pages import jobparts  # noqa: F401 - OutcomeView exists before the app
        if confirm is not None:
            _REVIEWED.add(place)
        #: A ``@ui.queue``'s job: one run per tab whatever was pressed (Start, Retry); its rows' view reads at its end.
        queued = getattr(fn, "__ui_queue__", None) is not None
        if queued:
            from lex.lex_app.reflex.ui.pages import queueparts  # noqa: F401 - QueueView exists before the app

        @functools.wraps(fn)
        async def wrapper(self, *args: Any, **kwargs: Any):
            from reflex_base.event.context import EventContext

            # confirm=: the review's key is no argument of the body; the call is what was reviewed without it
            review_key = kwargs.pop("ui_review", None) if confirm is not None else None
            if confirm is not None and confirm.note is not None:
                kwargs.pop("note", None)                   # the note is the one confirmed with the key, never sent
            receives = forms.of(fn)                        # a form's or a dialog's handler: its values are checked first
            arg = runs.arg_key(args, kwargs) if receives is None else ""   # what the view sees: the first argument
            pressed = runs.arg_key(args, kwargs)           # a table's button: the token it sent, its spinner's key
            token = EventContext.get().token
            # A table's action is claimed once the table gave its rows: another selection is another run.
            held_by_table = table_actions.holds(fn)
            run: runs.Run | None = None                    # this start's claim of its run in the tab, once taken
            claimed_as = ""
            again = False                                  # a reviewed start of a run already going: told, not ignored
            about_own = False                              # refused because this job's own run goes: a toast only
            claim_visit: int | None = None                 # stop_on_leave: the visit the start belongs to
            if stop_on_leave:
                async with self:
                    claim_visit = int(self.ui_visit)
            if not held_by_table:
                claimed_as = _claimed_as(fn, args, kwargs, latest, queued, claim_visit)
                run = runs.claim(token, key, claimed_as)
                if run is None:
                    if not review_key or _same_start(token, key, claimed_as, review_key):
                        return                            # already running: a repeat (or the same start again)
                    again = about_own = True
                else:
                    run.review = review_key or ""
            run_ident = uuid.uuid4().hex                   # this start: the files a form handed it are its own
            review_call = ""                               # what the review's key is bound to (a table's rows, once given)
            held: str | None = None                        # exclusive=True: the page this run holds
            started = False
            stopped = False
            stopped_with = ""                              # what a stopped body returned: its sentence
            final_events: list = []                        # a form's job: its navigations (ui.goto), after it is sent
            returned: Any = None                           # what the body returned (a done run's words)
            shown_items: tuple = ()                        # the run's ui.results, recorded with its outcome
            ended_outcome: Outcome | None = None           # how it failed, refused before the start too: told
            placed = False                                 # holds one of the job's places under limit=
            busy: Exception | None = None                  # refused for limit=/claim=: a toast, also for a form's job
            area: Any = None                               # workspace=: the job's area, pinned while it runs
            op: Any = None                                 # workspace=: this run, as the holder of its claim
            pinned = False
            claimed = False
            review_pending = False                         # confirm=: checked, not yet spent; a refusal ends it
            sent_taken: bool | None = None                 # a dialog's submit: whether its start took the send (M-r2-1)
            dialog_named = ""                              # self.dialog_name: the dialog it runs for, the server's (G88)
            opening = ""                                   # stays_open=True: the dialog opening it runs for (G89)
            review_spent = False                           # confirm=: its key was spent for this start
            follow_up: list = []                           # workspace=: what runs once the run is wound up
            ends_with_on_end = False                       # an on_end follows the run: a reset waiting goes after it
            inv: context.Invocation | None = None
            prepared: Any = None                           # ui.export: the staged file the run handed over
            session: context.Session | None = None

            async def wind_up() -> None:
                """The one place a run is wound up; runs to its end even when the job is cancelled."""
                try:
                    async with self:
                        from lex.lex_app.reflex.ui import follow as follows

                        if not _keeps_tab(self, session, run):
                            # Another person signed in on the tab: the run leaves no mark there (the tab started over).
                            if started:
                                follows.ended(_user_id(session), key, token)
                            return
                        forms.read_ended(self, key)       # a dialog's load= ended, started or not (O-2)
                        if held is not None:
                            _exclusive_release(self, key, held)
                        if started:
                            runs.mark_finished(self, key, arg, error=ended_outcome)
                            from lex.lex_app.reflex.ui import leave

                            follows.ended(_user_id(session), key, token)   # another tab following it sees it end
                            own_name = type(workcopy.raw(self)).get_full_name()
                            drafting = list(self._ui_drafting)
                            for other in (inv.drafts if inv is not None else ()):
                                if other.get_full_name() != own_name:     # its working copy is done with
                                    drafting = runs.drop_held(drafting, other.get_full_name())
                            if drafting != list(self._ui_drafting):
                                self._ui_drafting = drafting
                            if ends_with_on_end and own_name in self._ui_leave_pending:
                                # its on_end writes into it: the reset waits for that (``ui_after_job``)
                                from lex.lex_app.reflex.ui.state import State

                                self._ui_holding = [*self._ui_holding, runs.held(own_name)]
                                follow_up.append(State.ui_after_job(own_name))
                            await leave.after_job(self)   # the resets that waited for the job
                        elif ended_outcome is not None and not about_own:   # refused before it started: it stays
                            # (not when this job's own run goes: "... is running" would outlive that run's success)
                            self.ui_failed = {**dict(self.ui_failed), key: ended_outcome.message}
                            if busy is not None:          # about this press only: it leaves with the visit
                                self._ui_busy = sorted({*self._ui_busy, key})
                        if not started and receives is not None:
                            # Refused after its form handed it files: they are no longer in use (Remove deletes them).
                            from lex.lex_app.reflex.ui import uploads

                            uploads.ended(self, key, run=run_ident)
                finally:
                    try:
                        if review_pending and session is not None:   # refused, not started: the review ends
                            from lex.lex_app.reflex.ui.pages import jobparts

                            jobparts._drop_key(session, review_key, place)
                        if claimed:
                            workspaces.release(area, claim, op, one_at_a_time)
                        if pinned:
                            area.unpin()
                    finally:
                        if placed:
                            runs.give_place(place)
                        if run is not None:          # its own claim only: a repeat's run is another start's
                            runs.release(token, key, claimed_as)

            try:
                try:
                    # Resolved before the user's lock is taken: nothing inside a block below raises.
                    session, failure = await _session(self, requirements, writes=not _reads_for_dialog(fn))
                    # confirm=: from here on, any refusal before the start ends the review (its key and snapshot)
                    review_pending = bool(review_key)
                    if failure is None and again:         # Confirm for a run already going with these values
                        review_call = _review_call(fn, args, kwargs, "")
                        if reviews.check(review_key, tab=session.tab, owner=session.user.id, job=place,
                                         call=review_call) == "spent":
                            review_pending = False
                            return                        # its own key again, already spent: a second press, ignored
                        failure = busy = _again_refusal(fn)
                    if failure is None:                   # guarded by a dialog or a confirmation: its key, spent now
                        verdict = _spend_guard(fn, key, session, args, kwargs)
                        sent_taken = verdict == "ok"      # spent: the dialog's send is this start's until it ends
                        if verdict == "spent":
                            return                        # a second press of what was confirmed once: ignored
                        if verdict == "stale":
                            failure = busy = _guard_stale()
                        if verdict == "unstarted":
                            failure = busy = _unstarted()
                    if failure is None and f"{fn.__module__}.{fn.__qualname__}" in _gated():
                        async with self:                  # held by a page step that is locked (``ui.steps``)
                            failure = busy = await _step_refusal(self, fn)
                    if failure is None and dialogs_hold(fn):
                        async with self:                  # a dialog's disabled= holds its submit back (I-r1-1)
                            failure = busy = await _held_back(self, fn)
                    if failure is None and picks.keyed(fn):
                        async with self:                  # a keyed item's button: its key, an item held now
                            try:
                                await picks.key_checked(self, fn, args, kwargs)
                            except results.Refuse as exc:
                                failure = busy = exc
                    if failure is None:                   # a quick look first; checked again as the run starts
                        async with self:
                            dialog_named = _dialog_name(self, fn)     # before its dialog closes (G88)
                            if review_key:                # a reviewed start is told, whoever holds the page
                                about_own = about_own or _exclusive_own(self, key)
                                failure = busy = _late_refusal(self, key, fn)
                            elif _exclusive_own(self, key):
                                return                    # the holder pressed again: ignored, as a repeat is
                            else:
                                failure = busy = _exclusive_refusal(self, key)
                    sent_from = table_actions.sent_table(fn, args, kwargs) if held_by_table else ""
                    if failure is None and held_by_table:
                        # A table's rows in place of the token its button sent, checked now under the state's lock;
                        # a refusal is a toast about the press, a failed read is reported like the body's failure.
                        async with self:
                            try:
                                args, kwargs = await table_actions.given(self, fn, args, kwargs)
                            except results.Refuse as exc:
                                failure = busy = exc
                            except Exception as exc:  # noqa: BLE001 - reported below, classified with a reference
                                failure = exc
                        if failure is None:
                            # Claimed for these rows: the same rows again are a repeat, other rows another run.
                            claimed_as = _claimed_as(fn, args, kwargs, latest, queued, claim_visit)
                            run = runs.claim(token, key, claimed_as)
                            if run is None:
                                if not review_key or _same_start(token, key, claimed_as, review_key):
                                    return                # the same rows again while they run: ignored
                                again = about_own = True
                            else:
                                run.review = review_key or ""
                        if failure is None and confirm is not None:
                            # the review was of these very rows of this very table
                            review_call = _review_call(fn, args, kwargs, sent_from)
                            if again:
                                if reviews.check(review_key, tab=session.tab, owner=session.user.id, job=place,
                                                 call=review_call) == "spent":
                                    review_pending = False
                                    return                # its own key again, already spent: ignored
                                failure = busy = _again_refusal(fn)
                    if failure is None and stop_on_leave and run is not None and not again:
                        # One run of a stop_on_leave job per tab: a start in a new visit waits for the last visits'
                        # runs to reach their next yield and stop; one that does not stop in time refuses it.
                        failure = busy = await _older_visits_stopped(self, token, key, claimed_as, fn, arg)
                    if failure is None and confirm is not None:
                        if not held_by_table:
                            review_call = _review_call(fn, args, kwargs, "")
                        # The review's key, asked first (nothing is taken without one) and spent as the run starts.
                        verdict = reviews.check(review_key, tab=session.tab, owner=session.user.id, job=place,
                                                call=review_call)
                        if verdict == "spent":
                            review_pending = False
                            return                        # a second press of a confirmed review: ignored
                        if verdict == "stale":
                            failure = results.Refuse(_stale_review())
                    if failure is None and limit is not None:
                        placed = runs.take_place(place, limit)
                        if not placed:                    # refused at once, before the values: nothing else changes
                            failure = busy = results.Refuse(_limit_message(fn, limit))
                    if failure is None and job_workspace is not None:
                        tab = session.tab
                        try:
                            area = workspaces.reach_for(job_workspace, tab=tab, owner=session.user.id)
                            area.pin()
                            pinned = True
                            op = workspaces.Operation(label=runs.words_of(fn), tab=tab)
                            if claim is not None:
                                # polled, not waited on: the claims' condition would block the event loop
                                deadline = time.monotonic() + float(wait)
                                while True:
                                    taken, other = workspaces.try_take(area, claim, op, one_at_a_time)
                                    if taken:
                                        claimed = True
                                        break
                                    if time.monotonic() >= deadline:
                                        failure = busy = results.Refuse(workspaces.busy_message(other, tab=tab))
                                        break
                                    await asyncio.sleep(0.05)
                        except results.Refuse as exc:     # private.Gone: the area went as the run started
                            failure = exc
                    if failure is None and receives is not None:
                        async with self:
                            try:
                                owner = await forms.owner_of(self, receives)    # the submit's state
                                opening = _kept_open(self, fn)    # its dialog stays open for it (G89)
                                args, arg, go = forms.receive(self, key, fn, receives, args, kwargs, kind="job",
                                                              run=run_ident, owner=owner)
                                kwargs = {}
                                if held_by_table:   # its button's spinner is keyed by the token it sent
                                    arg = pressed
                            except Exception as exc:  # noqa: BLE001 - reported below, outside the block
                                failure, go = exc, True
                        if not go:
                            return                        # a field has a problem, or a wizard has steps left
                    if failure is None and confirm is not None:
                        # Spent once the run has its place and claim; a start refused before this ends the review.
                        verdict = reviews.spend(review_key, tab=session.tab, owner=session.user.id, job=place,
                                                call=review_call)
                        review_pending = verdict == "stale"   # spent: nothing left to end; stale: its snapshot
                        review_spent = verdict == "ok"        # this review is used up: a late refusal says so
                        if verdict == "spent":
                            return                        # another press spent it meanwhile: ignored
                        if verdict == "stale":
                            failure = results.Refuse(_stale_review())
                        elif confirm.snapshot and job_workspace is None:    # kept in the review's own key (G74)
                            try:
                                kwargs = {**kwargs, "reviewed": reviews.reviewed_of(review_key, tab=session.tab,
                                                                                    owner=session.user.id)}
                            except LookupError:
                                failure = results.Refuse(_stale_review())
                        elif confirm.snapshot:            # what was reviewed is what runs
                            try:
                                kwargs = {**kwargs, "reviewed": area[("review", review_key)]}
                                del area[("review", review_key)]
                            except results.Refuse as exc:     # private.Gone: the area went meanwhile
                                failure = exc
                        if failure is None and confirm.note is not None:   # the note confirmed with the review
                            kwargs = {**kwargs, "note": reviews.note_of(review_key)}
                    if failure is None:
                        async with self:                  # the first copy, and the "running" mark
                            own = type(workcopy.raw(self))
                            visit = self.ui_visit
                            # The page's hold, checked again where it is taken: two quick presses cannot both start.
                            if _exclusive_own(self, key) and not review_spent:
                                return                    # the holder pressed again: ignored, as a repeat is
                            about_own = about_own or (review_spent and _exclusive_own(self, key))
                            failure = busy = _late_refusal(self, key, fn) if review_spent else \
                                _exclusive_refusal(self, key)
                            if failure is None and queued and dict(self.ui_running).get(key):
                                # The tab's stored mark says its run goes -- in another backend process (a reconnect
                                # reached this one) or followed from another tab: its rows are never run twice.
                                about_own = True
                                failure = busy = _queue_going(fn)
                            try:
                                draft = None if failure is not None else workcopy.Draft(own, workcopy.snapshot(self))
                            except Exception as exc:  # noqa: BLE001 - reported below, outside the block
                                failure, busy = exc, None
                            if failure is None:
                                if latest:                # the runs before this one stop and write nothing more
                                    runs.supersede(token, key, run)
                                if exclusive:             # the page's other buttons wait for this run
                                    held = _exclusive_take(self, key, fn)
                                runs.mark_started(self, key, arg)
                                started = True
                                from lex.lex_app.reflex.ui import follow as follows

                                follows.began(_user_id(session), key, token)   # the person's other tabs may follow it
                                if receives is not None and not stop_on_leave and not opening:
                                    # Running now, past the last refusals, and leaving will not stop it: the
                                    # form's input is taken (a guarded form is clean again). A dialog kept open for
                                    # it takes its input only once it is done (G89).
                                    forms.accepted(self, key)
                    if failure is not None:
                        raise failure
                    inv = context.Invocation(handler=key, kind="job", session=session,
                                             loop=asyncio.get_running_loop(), live=self,
                                             orm=requirements is not None, operation=op, dialog=dialog_named)
                    if area is not None:
                        inv.areas[job_workspace.name] = area      # self.workspace(WS) in the body: this area
                    inv.drafts[own] = draft
                    async with contextlib.aclosing(_drive(inv, "jobs", fn, draft, args, kwargs, reports=True,
                                                          cancelled=lambda: run.cancel,
                                                          slow_after=WORKING_AFTER_SECONDS if exclusive
                                                          else None)) as steps:
                        async for step in steps:
                            if step is _SLOW:              # exclusive: going on a second, the working line shows
                                async with self:
                                    _exclusive_working(self, key, held)
                                continue
                            final = isinstance(step, _Return)
                            only_progress = isinstance(step, _Report)     # self.progress(): the other fields wait
                            if final:
                                returned = step.value
                            if final and step.stopped:     # a stopped run: its changes since the last merge are discarded
                                stopped = True
                                stopped_with = step.value if isinstance(step.value, str) else ""
                                found, report = [], None
                            else:
                                found, report = ([], step.value) if only_progress else results.split(
                                    step.value, handler=key, state=self.get_full_name())
                            if key in _PREPARED and any(isinstance(item, results.Download) and item.file is not None
                                                        for item in found):
                                # A ui.export's job: its file waits on the card, kept with the outcome.
                                prepared = next(item.file for item in found
                                                if isinstance(item, results.Download) and item.file is not None)
                                found = [item for item in found
                                         if not (isinstance(item, results.Download) and item.file is not None)]
                            async with self:
                                left = self.ui_visit != visit
                                _keeps_tab(self, session, run)    # another person on the tab: superseded
                                # Once stopped, what the body changed since its last merge is discarded for good.
                                # A superseded run (latest=True) writes nothing more, its end included.
                                discard = stopped or run.superseded or (run.cancel and not final) or \
                                    (stop_on_leave and left)
                                if discard:
                                    if not final:
                                        step.stop = True
                                        stopped = True
                                else:
                                    if not only_progress:
                                        await _merge(inv, self)
                                    if report is not None:
                                        runs.mark_progress(self, key, report)
                                        from lex.lex_app.reflex.ui import follow as follows

                                        follows.progressed(_user_id(session), key, token, report)
                                    found, shown = await _shown(self, key, found)   # ui.results, ui.lines
                                    if shown is not None:
                                        shown_items = shown.items
                            # Results, lines' toasts, hand-ons: only while the tab is still the starter's.
                            if not discard and found and await _reaches_tab(self, session, run):
                                if receives is not None:
                                    # a form's job sending the person on: after the form is marked sent (below)
                                    found, gotos = _held_goto(found)
                                    final_events.extend(gotos)
                                for event in results.to_events(found):
                                    yield event
                    if run.superseded or not await _reaches_tab(self, session, run):
                        return                            # a newer run took over, or the tab is another person's
                    if stopped and stopped_with and job_workspace is None:   # the stopped body's own sentence
                        for event in results.to_events([results.toast(stopped_with)]):
                            yield event
                    if receives is not None and not stopped:
                        async with self:
                            # A dialog kept open for the job closes now, when it is the same opening (G89).
                            forms.done(self, key, run=run_ident, close=_still_open(self, opening))
                            leaving = _sending_on(self, fn, final_events)   # a guarded form is clean before it is left
                    else:
                        leaving = results.to_events(final_events)
                    for event in leaving:
                        yield event
                    for event in _tables_of(self):            # its state's tables read again
                        yield event
                except Exception as exc:  # noqa: BLE001 - the body has finished here; reported to the user
                    outcome = _classify(key, exc, user=_user_id(session))   # logged, also for a superseded run
                    if run is not None and run.superseded:
                        return
                    ended_outcome = outcome               # recorded by the wind-up, which runs even if cancelled
                    if not await _reaches_tab(self, session, run):
                        return                            # no toast, no refusal, no ending, no on_end for the tab
                    if receives is not None and exc is not busy and isinstance(exc, results.Refuse) and exc.fields:
                        async with self:                  # ui.Refuse(fields=): drawn at their fields
                            if _keeps_tab(self, session, run):
                                forms.mark_fields(self, receives.aside or key, receives, exc.fields,
                                                  await forms.owner_of(self, receives))
                    # A once=True dialog's write keeps what happened in the dialog: its refusal too (BUG-O1).
                    written = False
                    if (receives is not None and receives.dialog and receives.marks and outcome.kind != "error"
                            and exc is not busy):
                        async with self:
                            # ... and a dialog kept open for the job, the same opening still open (G89)
                            written = forms.written_by(self, key) or _still_open(self, opening)
                    if (_in_place(outcome, receives, "job") or written) and exc is not busy:
                        async with self:
                            if _keeps_tab(self, session, run):
                                forms.refused(self, key, outcome.title, outcome.message)
                    else:
                        toast = _toast(outcome)
                        if outcome.action:                # its button: noted for the tab, under the tab's lock
                            async with self:
                                toast = _toast_offering(self, outcome)
                        for event in results.to_events([toast]):
                            yield event
                # A refusal before the start is not a run: no ending. With workspace= the ending is recorded in the
                # area (ui.outcome); on_end= follows every ending, with or without one (batch S, S17).
                if started and (job_workspace is not None or on_end is not None):
                    if ended_outcome is not None:
                        ending = workspaces.Ending("failed", ended_outcome.message, ended_outcome.reference, _utcnow())
                    elif stopped:
                        words = stopped_with or results.message("lex.ui.job.stopped", "Stopped.")
                        ending = workspaces.Ending("stopped", words, "", _utcnow())
                    else:
                        ending = workspaces.Ending("done", _done_words(returned), "", _utcnow(), items=shown_items,
                                                   file=prepared)
                    if job_workspace is not None:
                        bound = export_record(key, session)    # ui.export(record=): the record the run started for
                        if bound is not None:
                            ending = dataclasses.replace(ending, record=bound)
                        if prepared is not None and ending.status != "done":
                            # A ui.export's file handed over before the run failed or stopped is never offered.
                            with contextlib.suppress(Exception):
                                if prepared.area == area.ident:
                                    area.remove_file(prepared)
                        workspaces.record_ending(area, key, ending)
                        from lex.lex_app.reflex.ui.pages import jobparts

                        follow_up.append(jobparts.OutcomeView.load(key))   # a page showing ui.outcome(job) reads it
                    follow = _on_end_handler(type(workcopy.raw(self)), on_end)
                    if follow is not None:
                        from lex.lex_app.reflex.ui import leave

                        leave.seen(follow)                # the follow-up of a run that was allowed: never refused
                        follow_up.append(follow(ending.as_dict()))
                        ends_with_on_end = True
                if started and queued:                    # a queue's rows as the run left them (stopped, failed)
                    from lex.lex_app.reflex.ui.pages import queueparts

                    follow_up.insert(0, queueparts.QueueView.load(key))
            finally:                                      # also on cancellation: nothing is left running
                await _shielded(wind_up())
                if sent_taken is not None and session is not None and reviews.guarded(fn) == "dialog":
                    # The dialog's send ends with the start, however it ended: a dismissal runs on_dismiss= again,
                    # after the running mark went (wind_up) -- never in between (M-r2-1).
                    reviews.end_sending(tab=session.tab, owner=session.user.id, job=place, taken=sent_taken)
            if follow_up and not await _reaches_tab(self, session, run):
                return                                    # the outcome's card and on_end are the starter's only
            for event in follow_up:                       # after the wind-up: a follow-up finds the claim released
                yield event

        if confirm is not None:                           # the review's key arrives as the event's ui_review
            signature = inspect.signature(fn)
            params = list(signature.parameters.values())
            if confirm.snapshot and "reviewed" not in signature.parameters and \
                    not any(one.kind is inspect.Parameter.VAR_KEYWORD for one in params):
                raise TypeError(f"@ui.job(confirm=ui.review(..., snapshot=True)) {key}: the body receives what was "
                                f"reviewed as reviewed=; give it the parameter: def {fn.__name__}(self, ..., "
                                f"reviewed=None).")
            if confirm.note is not None and "note" not in signature.parameters and \
                    not any(one.kind is inspect.Parameter.VAR_KEYWORD for one in params):
                raise TypeError(f"@ui.job(confirm=ui.review(..., note=...)) {key}: the body receives the person's note "
                                f"as note=; give it the parameter: def {fn.__name__}(self, ..., note=\"\").")
            at = next((i for i, one in enumerate(params) if one.kind is inspect.Parameter.VAR_KEYWORD), len(params))
            params.insert(at, inspect.Parameter("ui_review", inspect.Parameter.KEYWORD_ONLY, default=None))
            wrapper.__signature__ = signature.replace(parameters=params)
        _mark(wrapper, fn, "job", requires=requirements, stop_on_leave=stop_on_leave, limit=limit,
              workspace=job_workspace, claim=claim, one_at_a_time=one_at_a_time, wait=wait, confirm=confirm,
              on_end=on_end, exclusive=exclusive, latest=latest, opens_after=after)
        wrapper.__ui_again__ = functools.partial(job, requires=requires, stop_on_leave=stop_on_leave, limit=limit,
                                                 workspace=job_workspace, claim=claim, one_at_a_time=one_at_a_time,
                                                 wait=wait, confirm=confirm, on_end=on_end, exclusive=exclusive,
                                                 latest=latest, opens_after=opens_after)
        return rx.event(wrapper, background=True)

    return decorate(fn) if fn is not None else decorate


def _opens_after(given: Any) -> tuple:
    """``@ui.job(opens_after=)`` as the dialogs it names (G75); a ``TypeError`` for anything else."""
    from lex.lex_app.reflex.ui.pages import dialogs

    if given is None:
        return ()
    listed = tuple(given) if isinstance(given, (list, tuple)) else (given,)
    if not listed or not all(isinstance(one, dialogs.Dialog) for one in listed):
        raise TypeError(f"@ui.job(opens_after=) is the ui.dialog(...) the job opens after it with ui.open_dialog, or "
                        f"a list of them: `@ui.job(opens_after=NEXT)`; got {given!r}")
    return listed


def opens_after(handler: Any) -> tuple:
    """The dialogs a job opens after it (``@ui.job(opens_after=)``): a page building its button builds them too."""
    return tuple((getattr(getattr(handler, "fn", None), "__ui_options__", None) or {}).get("opens_after") or ())


def job_handler(key: str) -> tuple[Any, Any]:
    """The state class and Reflex's handler of the lex.ui job ``key`` -- its module-qualified id (:func:`load_id`),
    so two modules' states of one name each find their own; ``LookupError`` if none.

    Found among the states, not kept from the decorator: the decorator sees the function before its class exists.
    """
    return declared_handler(key, kinds=("job",))


def declared_handler(key: str, kinds: tuple = ("action", "job")) -> tuple[Any, Any]:
    """The state class and Reflex's handler of the lex.ui handler ``key`` (its :func:`load_id`) of one of ``kinds``
    -- an ``@ui.action`` or ``@ui.job`` by default; ``LookupError`` if none."""
    from lex.lex_app.reflex.ui.state import State

    stack, seen = [State], set()
    while stack:
        cls = stack.pop()
        if cls in seen:
            continue
        seen.add(cls)
        stack.extend(cls.get_substates())
        for handler in getattr(cls, "event_handlers", {}).values():
            fn = getattr(handler, "fn", None)
            if getattr(fn, "__ui_kind__", "") in kinds and load_id(handler) == key:
                return cls, handler
    raise LookupError(f"no @ui.{'/'.join(kinds)} {key}")


def load_id(handler: Any) -> str:
    """A load's module-qualified id, as the page bookkeeping counts it (two states may share a name)."""
    fn = getattr(handler, "fn", handler)
    body = getattr(fn, "__ui_fn__", fn)
    return f"{body.__module__}.{body.__qualname__}"


@dataclasses.dataclass(frozen=True)
class PageLoads:
    """What the opener starts for one page: its required loads, its optional ones, its permission."""

    required: tuple = ()
    optional: tuple = ()
    requires: Any = ""                  # a permission string, or a tuple of them
    rules: tuple = ()                   # the project's rules (``@ui.rule``) the page requires
    #: The page's title (a sentence, or a state value), for ``ui.frame(opened=)``; not part of what is started.
    title: Any = dataclasses.field(default=None, compare=False)


#: Route -> the page's loads and permission, filled by ``lex_page`` on the server. The opener
#: receives only the route from the browser and looks everything else up here.
_PAGES: dict[str, PageLoads] = {}


def register_page(route: str, required: Any, optional: Any, requires: Any, rules: Any = (), title: Any = None) -> None:
    """Record which loads ``route`` starts, and the permissions and rules its user must meet for them to start."""
    _PAGES[route] = PageLoads(tuple(required), tuple(optional), requires or "", tuple(rules), title)


def page_of(route: str) -> PageLoads | None:
    """The loads registered for ``route``; ``None`` for an unknown or empty route."""
    return _PAGES.get(route) if route else None


def page_loads(on_load: Any) -> tuple[list, list, list]:
    """Split a page's ``on_load`` into (required loads, optional loads, other handlers)."""
    items = [] if on_load is None else list(on_load) if isinstance(on_load, (list, tuple)) else [on_load]
    required: list = []
    optional: list = []
    others: list = []
    for item in items:
        fn = getattr(item, "fn", None)
        called = getattr(getattr(item, "handler", None), "fn", None)    # State.open(arg): an event with arguments
        if getattr(called, "__ui_kind__", "") == "load":
            raise TypeError(
                f"on_load={called.__qualname__}(...): a load declared on a page takes no arguments. "
                f"Pass {called.__qualname__} itself and read the page's values from self.params."
            )
        if getattr(fn, "__ui_kind__", "") != "load":
            others.append(item)
            continue
        (optional if fn.__ui_options__.get("optional") else required).append(item)
    return required, optional, others


def _location(state: Any) -> str:
    """The browser's page for ``state``'s tab: the path with its query string."""
    url = workcopy.raw(state).router.url
    path = str(getattr(url, "path", "") or "")
    query = str(getattr(url, "query", "") or "")
    return f"{path}?{query}" if query else path


def _return_path(location: str) -> str:
    """Where "Try again" goes: the page the load started on, never the error page or another site.

    Only a path of this site is kept (``links.safe_target``): one starting with exactly one ``/``,
    holding no backslash and no control character (``//host``, ``/\\host`` and ``/<tab>/host`` are
    other sites to a browser). Anything else is ``/``.
    """
    from lex.lex_app.reflex.ui.pages.links import safe_target
    from lex.lex_app.reflex.ui.state import ERROR_ROUTE

    if not location.startswith("/") or safe_target(location, outside=False) is None:
        return "/"
    if location.split("?", 1)[0].rstrip("/") == ERROR_ROUTE:
        return "/"
    return location


def load(fn: Callable[..., Any] | None = None, *, requires: Any = None, optional: bool = False,
         keep: tuple[str, ...] = ()) -> Any:
    """Fill the page when it opens, written as a plain function.

    Pass it to ``lex_page(on_load=...)``; lex-app starts it after sign-in, when the user holds
    the page's permission. That permission only decides whether the load is *started*: what the
    load may read is enforced by its own ``requires=`` and by lex-app's API. A load declared on a
    page takes no arguments: it reads the page's route and query values from ``self.params``.
    The first load of a
    state in a visit resets the state's own fields (except that load's ``keep``). A required
    load that fails shows the error page and ends the visit; one with ``optional=True`` fails
    only its own region (read ``ui.failed(State.handler)``). A result or a failure that arrives
    after the user left is discarded. A load still reading after its part's ``slow_after=`` (30
    seconds unless the page or section says otherwise) is marked slow: its part says "This is taking
    longer than usual." with Try again, which starts that load over; whatever the older run reads
    later is discarded.

    A page without ``lex_page`` (a dashboard) starts its load with a component's
    ``on_mount=State.handler`` instead. Reflex sends mount events before the page's ``on_load``
    (and, on a navigation, with the address of the page the browser left), so such a load belongs
    to its component, not to the page view:

    - it is replaced by a newer run of the same load, and by nothing else: the same load mounted
      twice, even with different arguments, keeps only the newer run's data;
    - it resets its state's own fields (except ``keep``) every time it starts, so loads started on
      mount that share one state reset it each time either starts -- a state filled by several
      loads declares them on the page (``lex_page(on_load=[...])``) or uses one load;
    - it reports a failure in place (``ui.failed(State.handler)``): the error page is only for
      loads the page declared, and ``optional=`` has no effect on a load started on mount;
    - it starts no optional load of the page;
    - it reads query parameters (``self.params.get("w")``), not route arguments: after a
      navigation in the browser, its event carries the previous page's route arguments.
    """

    def decorate(fn: Callable[..., Any]) -> Any:
        _check_plain(fn, "load")
        key = fn.__qualname__
        ident = f"{fn.__module__}.{fn.__qualname__}"
        requirements = guard.normalise(requires)
        kept = tuple(keep)

        @functools.wraps(fn)
        async def wrapper(self, *args: Any, **kwargs: Any):
            from lex.lex_app.reflex.ui.state import ERROR_ROUTE

            arg = runs.arg_key(args, kwargs)
            run_token = uuid.uuid4().hex                  # this run; the latest run of each load is kept
            entered = False                               # the first block ran: this run is recorded
            visit = 0
            by_opener = False                             # started by the page's opener, not on mount
            page_bound = False                            # opener-started and required: owns the error page
            opened_on = ""                                # opener-started runs only: the page they started on
            started = False
            succeeded = False                             # the body ran to its end: no error, no cancellation
            outcome: Outcome | None = None
            refreshing = False                            # a live part's refresh (``ui_refresh``): no reset, no skeleton
            following: list = []                          # what the body returned ui.follow for

            def is_current() -> bool:
                """Whether this run's results still belong on the page. Call inside ``async with self``."""
                if not entered or not _keeps_tab(self, session):   # another person on the tab: never theirs
                    return False
                if by_opener:                             # this visit's, and not replaced by a Try again
                    return self.ui_visit == visit and self._ui_load_runs.get(ident) == run_token
                # On mount: tied to its component, not to the page view. The visit may change after it
                # started (the opener arrives later), and on a navigation the router it started with is
                # the page the browser left; only a newer run of the same load makes it stale.
                return self._ui_load_runs.get(ident) == run_token

            async def wind_up() -> list:
                """The one place a run is wound up; runs to its end even when the load is cancelled.

                Returns what to send once it is wound up.
                """
                follow: list = []
                async with self:
                    current = is_current()
                    told = outcome if current else None     # how it failed (a refusal too), for this view
                    if started and _keeps_tab(self, session):    # the tab started over for another person: no mark
                        runs.mark_finished(self, key, arg, error=told, in_place=True)   # its part shows it
                    if current and key in self.ui_slow:   # it ended: no longer "taking longer than usual"
                        self.ui_slow = {name: one for name, one in dict(self.ui_slow).items() if name != key}
                    if current and succeeded:
                        self.ui_loaded = {**dict(self.ui_loaded), key: True}
                        if refreshing and key in self.ui_failed:     # a refresh that read: its failure line goes
                            self.ui_failed = {name: one for name, one in dict(self.ui_failed).items() if name != key}
                        if following:                    # ui.follow: this tab shows the person's run going elsewhere
                            from lex.lex_app.reflex.ui import follow as follows

                            for one in following:
                                follows.start(self, one, ident, session, getattr(own, fn.__name__, None))
                    elif told is not None:
                        runs.note_failed(self, key, told)
                    # Started on mount, or optional: the failure stays in place, in ui_failed.
                    if current and outcome is not None and page_bound:
                        if _location(self) == opened_on:  # the browser is still on the page it failed for
                            from lex.lex_app.reflex.ui.pages import frame

                            if outcome.kind == "denied" and frame.current().denied_as_missing:
                                # shown as a missing page: the browser is told nothing of the refusal
                                self.ui_error = {"kind": "missing", "title": "", "message": "",
                                                 "path": _return_path(opened_on)}
                            else:
                                self.ui_error = {"kind": outcome.kind if outcome.kind in ("denied", "missing")
                                                 else "error", "title": outcome.title, "message": outcome.message,
                                                 "path": _return_path(opened_on)}
                            self.ui_visit += 1            # the visit is over: its later outcomes are stale
                            follow = [results.Goto(ERROR_ROUTE, True)]
                    elif current and succeeded and page_bound:
                        pending = [other for other in self._ui_pending_loads if other != ident]
                        self._ui_pending_loads = pending
                        if not pending and not refreshing:    # the page is shown: the project's opened()
                            from lex.lex_app.reflex.ui.pages import frame

                            await frame.page_opened(self, self._ui_page, opened_on, session)
                        if not pending and self._ui_optional_loads:
                            entry = page_of(self._ui_page)
                            waiting = set(self._ui_optional_loads)
                            follow = [h for h in (entry.optional if entry else ()) if load_id(h) in waiting]
                            self._ui_optional_loads = []
                            self._ui_started = [*self._ui_started, *(load_id(h) for h in follow)]
                return follow

            follow: list = []
            session: context.Session | None = None
            try:
                try:
                    # Resolved before the user's lock is taken: nothing inside a block below raises.
                    session, failure = await _session(self, requirements)
                    async with self:                      # the bookkeeping and a clean state, then the first copy
                        entered = True
                        visit = self.ui_visit
                        # Opener-started if the opener listed this load, else started on mount. One known
                        # mix-up: a load both declared on the page and mounted in a component can have its
                        # mount run take the opener's listing; the data still lands, at the cost of a
                        # second run.
                        listed = list(self._ui_started)
                        by_opener = ident in listed
                        if by_opener:
                            listed.remove(ident)
                            self._ui_started = listed
                            opened_on = _location(self)
                        refreshing = ident in self._ui_refreshing          # asked by ui_refresh: a live part's
                        if refreshing:
                            self._ui_refreshing = [one for one in self._ui_refreshing if one != ident]
                        self._ui_load_runs = {**dict(self._ui_load_runs), ident: run_token}
                        own = type(workcopy.raw(self))
                        name = own.get_full_name()
                        done = list(self._ui_reset)
                        # A kept form's result lives in this state: the load keeps all of it.
                        keeping = workcopy.fields_of(own) if forms.keeps(own) else kept
                        if refreshing:                    # the part keeps what it shows until the new data is in
                            pass
                        elif not by_opener:               # on mount: every run starts from a clean state
                            workcopy.reset(self, keep=keeping)
                        elif name not in done:            # once per visit: a sibling load's data stays
                            workcopy.reset(self, keep=keeping)
                            self._ui_reset = [*done, name]
                        said = dict(self.ui_failed).get(key, "")   # a refresh keeps the last failure until it ends
                        if failure is None:
                            try:
                                draft = workcopy.Draft(own, workcopy.snapshot(self))
                            except Exception as exc:  # noqa: BLE001 - reported below, outside the block
                                failure = exc
                            else:
                                runs.mark_started(self, key, arg, press=False)     # a load is no press
                                started = True
                        if refreshing and said:
                            self.ui_failed = {**dict(self.ui_failed), key: said}
                        if not refreshing:
                            self.ui_loaded = {**dict(self.ui_loaded), key: False}
                        if key in self.ui_slow:           # a new run starts its wait anew
                            self.ui_slow = {name: one for name, one in dict(self.ui_slow).items() if name != key}
                        entry = page_of(self._ui_page) if by_opener else None
                        required_here = ident in {load_id(h) for h in (entry.required if entry else ())}
                    # A live part's refresh keeps its last data and says its failure in place, never the error page.
                    page_bound = by_opener and required_here and not refreshing
                    if failure is not None:
                        raise failure
                    inv = context.Invocation(handler=key, kind="load", session=session,
                                             loop=asyncio.get_running_loop(), live=self,
                                             orm=requirements is not None)
                    inv.drafts[own] = draft
                    wait = _SLOW_AFTER.get(ident, runs.SLOW_AFTER_SECONDS)
                    async with contextlib.aclosing(_drive(inv, "interactive", fn, draft, args, kwargs,
                                                          slow_after=wait)) as steps:
                        async for step in steps:
                            if step is _SLOW:                 # still reading: its part says so, with Try again
                                async with self:
                                    if is_current():
                                        self.ui_slow = {**dict(self.ui_slow), key: True}
                                continue
                            found, report = results.split(None if getattr(step, "stopped", False) else step.value,
                                                          handler=key, state=self.get_full_name())
                            if any(isinstance(item, results.Follow) for item in found):
                                following = [*following, *(item for item in found if isinstance(item, results.Follow))]
                                found = [item for item in found if not isinstance(item, results.Follow)]
                            async with self:
                                current = is_current()
                                if current:
                                    await _merge(inv, self)
                                    if report is not None:
                                        runs.mark_progress(self, key, report)
                                elif isinstance(step, _Step):
                                    step.stop = True      # stale (the user left, or a newer run): the rest is discarded
                            if current:
                                for event in results.to_events(found):
                                    yield event
                    succeeded = True
                except Exception as exc:  # noqa: BLE001 - the body has finished here; reported below
                    outcome = _classify(key, exc, user=_user_id(session))   # logged even when the user has moved on
            finally:
                follow = await _shielded(wind_up())
            for item in follow:                           # not reached when cancelled: nothing is shown
                if isinstance(item, results.Goto):
                    for event in results.to_events([item]):
                        yield event
                else:
                    yield item

        _mark(wrapper, fn, "load", requires=requirements, optional=optional, keep=kept)
        wrapper.__ui_again__ = functools.partial(load, requires=requires, optional=optional, keep=keep)
        return rx.event(wrapper, background=True)

    return decorate(fn) if fn is not None else decorate


def custom(fn: Callable[..., Any] | None = None, **event_kwargs: Any) -> Any:
    """A raw Reflex handler on a ``ui.State``: the custom region, marked so reviews can see it.

    It behaves exactly like ``@rx.event`` (``background=True`` and the rest are passed on).
    ``lex reflex check`` lists every one; an unmarked ``@rx.event`` on a ``ui.State`` fails it.
    """

    def decorate(fn: Callable[..., Any]) -> Any:
        _mark(fn, fn, "custom", **event_kwargs)
        return rx.event(fn, **event_kwargs) if event_kwargs else rx.event(fn)

    return decorate(fn) if fn is not None else decorate
