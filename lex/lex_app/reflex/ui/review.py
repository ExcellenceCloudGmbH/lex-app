"""``ui.review``: what a person checks before a job that changes something runs, enforced on the server.

Opening the review issues a one-time key held in this process, bound to the tab, the person, the job and its
arguments, for :data:`KEY_SECONDS` or until the dialog is cancelled. Confirm arms it once every box is ticked and
the word typed (checked here, on the server). The job starts only with an armed, unspent key, and spends it; an
armed key not used within :data:`ARMED_SECONDS` is no longer current.
"""

from __future__ import annotations

import collections
import dataclasses
import inspect
import secrets
import threading
import time
from typing import Any, Sequence

#: How long a review's key stays valid after the review opened.
KEY_SECONDS = 15 * 60
#: How long an armed key stays valid: the job (or the guarded handler) it was armed for starts at once, by the event
#: the server hands on -- a client holding that event back cannot use it once the checks may no longer hold.
ARMED_SECONDS = 30


def _now() -> float:
    return time.monotonic()


@dataclasses.dataclass(frozen=True)
class Review:
    title: str
    summary: Any                # the name of a method of the job's state, or a function
    acknowledge: tuple[str, ...] = ()
    type_word: str | None = None
    snapshot: bool = False
    note: Any = None            # a ui.field the person writes a note in, handed to the job as note=
    summary_writes: bool = False    # the summary may write fields of the job's own state (merged as the review opens)


@dataclasses.dataclass(frozen=True)
class Summary:
    facts: tuple                # the parts shown: facts, texts, notes, messages, stats
    value: Any
    skipped: tuple = ()         # ({"label", "reason"}, ...): what the job leaves out, behind a closed fold
    then: tuple = ()            # events handed on once the review is open (summary_writes=True only)
    acknowledge: tuple = ()     # boxes the summary worked out (one per finding), after the review's own


#: The most boxes a review may ask to tick, its own and its summary's together, and the longest sentence of one.
BOXES_MOST = 50
BOX_CHARS = 500


def review(title: str, *, summary: Any, acknowledge: Sequence[str] = (), type_word: str | None = None,
           snapshot: bool = False, note: Any = None, summary_writes: bool = False) -> Review:
    """A review before a job runs: ``@ui.job(confirm=ui.review("Send the plan", summary="_plan_summary"))``.

    ``summary`` is the name of a method of the job's own state (start it with ``_``: it is no handler), or a
    plain function, called with the job's state as ``self``; a handler (``OtherState.method``) is refused. It runs on the server as the person when the review opens, with the job's arguments, and only
    reads. It returns the facts to show (``ui.fact``), or with ``snapshot=True`` ``ui.summary(*facts,
    value=...)``, whose value is what the job then receives as ``reviewed=``. ``acknowledge`` lines are boxes to
    tick; ``type_word`` a word to type. Confirm is enabled when all are done, and the server checks them again.

    The summary may return any parts that show values -- ``ui.fact``, ``ui.text``, ``ui.note``, ``ui.message``,
    ``ui.messages`` (a list), ``ui.stat`` -- as a list or as ``ui.summary(*parts, skipped=[...])``: the facts are
    shown first, as one list, then the other parts in order. ``skipped=`` lists ``{"label", "reason"}`` for what
    the job will leave out, behind a closed "Show the N skipped". ``note=ui.field("note", label="Note for the
    bank")`` asks for a note (a text field; ``required=True`` to insist): the server keeps it with the confirmed
    review and the job receives it as ``note=``, never what the browser sends with the job's event. A reviewed job
    may ``return ui.results(...)``: one line per item in a dialog after the run.

    The summary only reads by default: what it assigns to ``self`` is thrown away. ``summary_writes=True`` lets it
    write fields of the job's own state that the page shows (a plan it worked out, a count): they are written to
    the live state when the review opens, and not at all when it fails or is cancelled while it is worked out.
    To re-plan into another state (a raw ``rx.State`` of a tool page), return ``ui.summary(*facts,
    then=[Tool.replan(key)])``: those events run once the review is open, never when it is refused or cancelled.

    The summary is called the way the job is: a page button's values in order, a table's values by name. A
    reviewed job may be a table's action (``ui.button(..., needs="many")``) or a group's action: the review
    opens with the rows the table's server-side check accepts, the summary receives them by name as the job does
    (``keys=``, ``key=`` or ``group=``, and ``view=`` when the job takes it; never ``note=``), and the job runs with
    the same rows, checked against the table again. The review's key is bound to the values the body receives, by
    name: a type hint or a parameter left to its default never makes it stale.
    """
    if not isinstance(title, str) or not title.strip():
        raise ValueError("ui.review() takes the review's title first: ui.review(\"Send the plan\", summary=...)")
    if summary is None or not (isinstance(summary, str) and summary.strip() or callable(summary)):
        raise ValueError("ui.review(summary=) is the method that returns what the person reviews: its name "
                         "(\"_plan_summary\") or a function")
    if not isinstance(summary, str) and (hasattr(summary, "fn") or hasattr(summary, "__ui_kind__")):
        raise TypeError(f"ui.review(summary=) got the handler {summary!r}: a handler runs as an event, with its "
                        f"own state and requirements. Pass the name of a method of the job's own state "
                        f"(summary=\"_plan_summary\"), or a plain function.")
    lines = tuple(acknowledge)
    if not all(isinstance(line, str) and line.strip() for line in lines):
        raise TypeError("ui.review(acknowledge=) is a list of sentences to tick")
    if type_word is not None and (not isinstance(type_word, str) or not type_word.strip()):
        raise TypeError("ui.review(type_word=) is the word to type, such as \"SEND\"")
    if note is not None:
        from lex.lex_app.reflex.ui.pages.forms import Field

        if not isinstance(note, Field) or note.is_a != "text" or note.options is not None:
            raise TypeError(f"ui.review(note=) is a text field the person writes a note in: "
                            f"note=ui.field(\"note\", label=\"Note for the bank\"); got {note!r}")
    if not isinstance(summary_writes, bool):
        raise TypeError(f"ui.review(summary_writes=) is True or False; got {summary_writes!r}")
    return Review(title, summary, lines, type_word, bool(snapshot), note, summary_writes)


def summary(*parts: Any, value: Any = None, skipped: Sequence[dict] = (), then: Any = (),
            acknowledge: Sequence[str] = ()) -> Summary:
    """What a review shows (``parts``: facts, texts, notes, messages, stats), the value the job receives as
    ``reviewed=`` (``snapshot=True``), and ``skipped=``: ``{"label", "reason"}`` for each thing the job leaves out,
    shown behind a closed "Show the N skipped".

    ``acknowledge=[...]`` are boxes the summary worked out as the review opened -- one per finding (a late payment,
    a missing contact) -- shown after the review's own ``acknowledge=`` boxes: the review's one-time key counts them
    all, so Confirm runs the job only with every one ticked, checked on the server. At most 50 boxes in all, of 500
    characters each; more is the summary's failure (a toast, and no review).

    ``then=[PlanTool.replan(key)]`` hands events on once the review is open, for a summary that must re-plan into
    another state -- a raw ``rx.State``'s handler, an ``@ui.action`` of another state, or one of Reflex's own
    events, as a lex.ui handler hands them on. Only with ``ui.review(summary_writes=True)``; they run after the
    review has opened and never when it fails, is refused or is cancelled while the summary works. A summary
    itself writes only the job's own state; another state is written by the handler it hands on."""
    left = tuple(dict(one) for one in skipped if isinstance(one, dict)) if isinstance(skipped, (list, tuple)) else ()
    if not isinstance(skipped, (list, tuple)) or len(left) != len(skipped) or not all(
            isinstance(one.get("label"), str) and isinstance(one.get("reason"), str) for one in left):
        raise TypeError(f"ui.summary(skipped=) is a list of {{\"label\": ..., \"reason\": ...}}, one for each thing "
                        f"the job leaves out; got {skipped!r}")
    handed = () if then is None else tuple(then) if isinstance(then, (list, tuple)) else (then,)
    from lex.lex_app.reflex.ui import results

    for one in handed:
        if not (results._is_state_handler(one) or results._is_reflex_event(one)):
            raise TypeError(f"ui.summary(then=) hands on a state's handler (`PlanTool.replan(key)`) or one of "
                            f"Reflex's own events; got {one!r}")
        if results._is_state_handler(one):
            results._check_hand_on(one, handler="ui.summary(then=)", state=None)
    boxes = tuple(acknowledge) if isinstance(acknowledge, (list, tuple)) else None
    if boxes is None or not all(isinstance(line, str) and line.strip() and len(line) <= BOX_CHARS for line in boxes):
        raise TypeError(f"ui.summary(acknowledge=) is a list of sentences to tick, one per finding, each at most "
                        f"{BOX_CHARS} characters; got {acknowledge!r}")
    return Summary(tuple(parts), value, left, handed, boxes)


def is_reviewed(handler: Any) -> bool:
    """Whether ``handler`` is a reviewed job (``@ui.job(confirm=ui.review(...))``)."""
    options = getattr(getattr(handler, "fn", None), "__ui_options__", None) or {}
    return isinstance(options.get("confirm"), Review)


def no_review_here(handler: Any, where: str, instead: str) -> tuple[str, str] | None:
    """What is wrong with placing the reviewed job ``handler`` at ``where``, where its review cannot open, and what to
    write ``instead``; ``None`` when ``handler`` is no reviewed job. Only a ``ui.button`` (or a menu entry) of a page
    opens a review; every other place that runs a handler (a dialog's or a form's submit, a toast's button, a card's
    toggle) runs it straight, so a reviewed job is refused there. A table's ticked-rows or group action opens it."""
    if not is_reviewed(handler):
        return None
    return (f"{where} runs a reviewed job (`@ui.job(confirm=ui.review(...))`), and its review cannot open there.",
            instead)


def refuse_unreviewed(handler: Any, where: str, instead: str) -> None:
    """:func:`no_review_here` as a ``TypeError``, for a place checked where it is written."""
    found = no_review_here(handler, where, instead)
    if found is not None:
        raise TypeError(" ".join(found))


@dataclasses.dataclass
class _Key:
    tab: str
    owner: str
    job: str
    call: str
    issued: float
    needs: tuple[int, str | None]       # how many boxes, which word
    state: str = "open"                 # open, armed, spent
    note: str = ""                      # the note confirmed with the review (``note=``)
    armed: float = 0.0                  # when it was armed: an armed key lives :data:`ARMED_SECONDS`
    value: bytes = b""                  # the reviewed value, pickled (``snapshot=True`` without ``workspace=``, G74)


#: The largest reviewed value a key keeps itself (``ui.review(snapshot=True)`` without ``workspace=``), pickled.
SNAPSHOT_BYTES = 64 * 1024
#: The most reviewed-value bytes one person's keys hold together, and the whole process's: past either, the oldest
#: kept values go first (the person's own first), and their reviews are no longer current.
SNAPSHOT_PERSON_BYTES = 4 * 1024 * 1024
SNAPSHOT_PROCESS_BYTES = 64 * 1024 * 1024


#: The most keys this process keeps; past it the oldest go first (each is small, but a page sending reviews in a
#: loop must not fill the memory).
MOST_KEYS = 20000
#: The most keys one person holds, over all their tabs; past it their own oldest go first, before the process-wide
#: cap is reached: one person opening dialogs in a loop never pushes out another person's keys.
MOST_KEYS_PER_PERSON = 500

#: Key -> what it is for, the oldest first.
_KEYS: "collections.OrderedDict[str, _Key]" = collections.OrderedDict()
#: (tab, person) -> their keys: what :func:`spend_bound` and :func:`arm_for` look through.
_BY_TAB: dict[tuple[str, str], set[str]] = {}
#: Person -> their keys, on every tab: what :data:`MOST_KEYS_PER_PERSON` counts.
_BY_OWNER: dict[str, set[str]] = {}
_LOCK = threading.Lock()


#: Bytes of reviewed values held: by person, and the process's total under ``""``.
_VALUE_BYTES: dict[str, int] = {}


def _drop(key: str) -> None:
    held = _KEYS.pop(key, None)
    if held is not None and held.value:
        for at in (held.owner, ""):
            _VALUE_BYTES[at] = _VALUE_BYTES.get(at, 0) - len(held.value)
            if _VALUE_BYTES[at] <= 0:
                _VALUE_BYTES.pop(at, None)
    if held is not None:
        for index, at in ((_BY_TAB, (held.tab, held.owner)), (_BY_OWNER, held.owner)):
            mine = index.get(at)
            if mine is not None:
                mine.discard(key)
                if not mine:
                    index.pop(at, None)


def _prune(now: float) -> None:
    """The keys past their time go (they were issued in order: the oldest are first), then the oldest past
    :data:`MOST_KEYS`."""
    while _KEYS:
        key, held = next(iter(_KEYS.items()))
        if now - held.issued <= KEY_SECONDS and len(_KEYS) < MOST_KEYS:
            break
        _drop(key)


def _add(key: str, held: _Key) -> None:
    _prune(held.issued)
    theirs = _BY_OWNER.get(held.owner)
    while theirs and len(theirs) >= MOST_KEYS_PER_PERSON:     # their own oldest first, never another person's
        _drop(min(theirs, key=lambda one: _KEYS[one].issued))
        theirs = _BY_OWNER.get(held.owner)
    if held.value:                                            # bounded: the person's oldest first, then anyone's
        size = len(held.value)
        while _VALUE_BYTES.get(held.owner, 0) + size > SNAPSHOT_PERSON_BYTES:
            valued = [one for one in _BY_OWNER.get(held.owner, ()) if _KEYS[one].value]
            if not valued:
                break
            _drop(min(valued, key=lambda one: _KEYS[one].issued))
        while _VALUE_BYTES.get("", 0) + size > SNAPSHOT_PROCESS_BYTES:
            oldest = next((one for one, kept in _KEYS.items() if kept.value), None)
            if oldest is None:
                break
            _drop(oldest)
        for at in (held.owner, ""):
            _VALUE_BYTES[at] = _VALUE_BYTES.get(at, 0) + size
    _KEYS[key] = held
    _BY_TAB.setdefault((held.tab, held.owner), set()).add(key)
    _BY_OWNER.setdefault(held.owner, set()).add(key)


_NOTHING = object()


def _pickled(value: Any) -> bytes:
    """``value`` as the bytes a key keeps (G74): a ``TypeError`` or ``ValueError`` in words when it cannot be kept."""
    import pickle

    class _Capped:
        """Where the pickling writes: it stops the pickling once the value is past the limit (O-7), so a large value
        is never pickled whole -- the pickler writes in frames of at most 64 KB."""

        def __init__(self) -> None:
            self.parts: list[bytes] = []
            self.size = 0

        def write(self, data: bytes) -> int:
            self.size += len(data)
            if self.size > SNAPSHOT_BYTES:
                raise _TooLarge
            self.parts.append(bytes(data))
            return len(data)

    out = _Capped()
    try:
        pickle.Pickler(out, protocol=pickle.HIGHEST_PROTOCOL).dump(value)
    except _TooLarge:
        raise ValueError(f"ui.review(snapshot=True): the reviewed value is larger than {SNAPSHOT_BYTES // 1024} KB, "
                         f"the most a review keeps without workspace=. Give the job @ui.job(workspace=...) to keep "
                         f"a larger one in its area.") from None
    except Exception as exc:  # noqa: BLE001 - said in words: the summary's failure
        raise TypeError(f"ui.review(snapshot=True): the reviewed value cannot be kept without workspace= "
                        f"({type(exc).__name__}). Give the job @ui.job(workspace=...) to keep it in its area.") from None
    return b"".join(out.parts)


class _TooLarge(Exception):
    """The reviewed value passed :data:`SNAPSHOT_BYTES` while it was pickled."""


def issue(*, tab: str, owner: str, job: str, call: str, boxes: int = 0, word: str | None = None,
          value: Any = _NOTHING) -> str:
    """A new key for the review of ``job`` called with ``call`` (``runs.call_key``), on ``tab``, for ``owner``.

    ``value``: the reviewed value the key keeps itself (``snapshot=True`` without ``workspace=``), pickled, at most
    :data:`SNAPSHOT_BYTES`; the job receives a copy of it once the key is spent (:func:`reviewed_of`)."""
    kept = b"" if value is _NOTHING else _pickled(value)
    key = secrets.token_urlsafe(32)
    with _LOCK:
        _add(key, _Key(tab, owner, job, call, _now(), (boxes, word), value=kept))
    return key


def reviewed_of(key: str | None, *, tab: str, owner: str) -> Any:
    """The reviewed value the key ``key`` of ``tab`` and ``owner`` kept, as a fresh copy, taken once (the key keeps
    no more of it); ``LookupError`` when it holds none (gone, another tab's or person's, already taken)."""
    import pickle

    with _LOCK:
        held = _KEYS.get(key or "") if isinstance(key, str) else None
        if held is None or (held.tab, held.owner) != (tab, owner) or not held.value:
            raise LookupError("no reviewed value is kept for this review")
        kept, size = held.value, len(held.value)
        held.value = b""
        for at in (held.owner, ""):
            _VALUE_BYTES[at] = _VALUE_BYTES.get(at, 0) - size
            if _VALUE_BYTES[at] <= 0:
                _VALUE_BYTES.pop(at, None)
    return pickle.loads(kept)  # noqa: S301 - bytes this process pickled itself from the job's own summary


def arm(key: str, *, tab: str, owner: str, ticked: int, typed: str, note: str = "") -> bool:
    """Confirm arrived: arm the key when every box is ticked and the word matches. False otherwise.

    ``note`` is the review's note as confirmed: the job receives it (:func:`note_of`).
    """
    with _LOCK:
        held = _KEYS.get(key or "")
        if held is None or held.state != "open" or (held.tab, held.owner) != (tab, owner) \
                or _now() - held.issued > KEY_SECONDS:
            return False
        boxes, word = held.needs
        if ticked < boxes or (word is not None and str(typed).strip() != word):
            return False
        held.state = "armed"
        held.armed = _now()
        held.note = str(note or "")
        return True


def note_of(key: str | None) -> str:
    """The note confirmed with the review ``key`` ('' without one)."""
    with _LOCK:
        held = _KEYS.get(key or "") if isinstance(key, str) else None
        return held.note if held is not None else ""


def live(key: str, *, tab: str, owner: str) -> bool:
    """Whether ``key`` is still open for ``tab`` and ``owner`` (not cancelled, spent or past its time)."""
    with _LOCK:
        held = _KEYS.get(key or "")
        return held is not None and held.state == "open" and (held.tab, held.owner) == (tab, owner) \
            and _now() - held.issued <= KEY_SECONDS


def cancel(key: str, *, tab: str | None = None, owner: str | None = None) -> None:
    """End ``key``; with ``tab`` and ``owner``, only when the key is that tab's and person's."""
    with _LOCK:
        held = _KEYS.get(key or "")
        if held is not None and (tab is None or (held.tab, held.owner) == (tab, owner)):
            _drop(key)


# -- handlers a dialog or a confirmation guards (ui.dialog(check=), ui.confirm(acknowledge=)) ----------------
#
# The same one-time keys guard them: the server issues a key when the dialog opens, and when the dialog is sent it
# checks again (the dialog's check, the ticks), then arms a key bound to the tab, the person, the handler and the
# values held for the dialog. The handler starts only by spending such a key: an event sent straight runs nothing.

#: Handler id (module and qualified name) -> what guards it: ("dialog", the check's id) or ("confirm", "").
_GUARDED: dict[str, tuple] = {}
#: Handler id -> where it is used plainly (a button, a form's submit, ask=, a toast's action): it is not guarded.
_PLAIN: dict[str, str] = {}
#: Handler id -> every plain use noted (``_PLAIN`` keeps the first, for its message): a follow-up's submit may have
#: none but its own dialog's (:func:`guard_follow_up`).
_USES: dict[str, set[str]] = {}


def _ident(handler: Any) -> tuple[str, str]:
    """A handler's id and its name as written (``State.handler``)."""
    fn = getattr(handler, "fn", handler)
    body = getattr(fn, "__ui_fn__", fn)
    return f"{body.__module__}.{body.__qualname__}", ".".join(body.__qualname__.split(".")[-2:])


def guard(handler: Any, by: str, check: Any = None) -> None:
    """``handler`` runs only from the dialog (``by="dialog"``, with its ``check``) or the confirmation
    (``by="confirm"``) that guards it. Called when the dialog or the button is declared; refused when the handler is
    already used plainly, or guarded by a dialog with another check."""
    ident, name = _ident(handler)
    wanted = (by, _ident(check)[0] if check is not None else "")
    own = f"self._{name.split('.')[-1]}(...)"
    if ident in _PLAIN:
        what = "this dialog's check=" if by == "dialog" else "this button's ui.confirm(acknowledge=...)"
        same = "dialog there: ui.button(..., opens=...)" if by == "dialog" else \
            "confirmation there: the same ui.button(..., confirm=ui.confirm(...))"
        raise TypeError(f"{name} already runs from {_PLAIN[ident]}, and {what} would make it run only from here: a "
                        f"guarded handler is never shared. Give this one a handler of its own (both may call a "
                        f"method of the state, {own}), or open the same {same}.")
    known = _GUARDED.get(ident)
    if known is not None and known != wanted:
        before = "a dialog with another check=" if known[0] == "dialog" else "a ui.confirm(acknowledge=...)"
        raise TypeError(f"{name} is already guarded by {before}: a guarded handler is guarded one way. Give each "
                        f"its own handler (both may call {own}), or open the same dialog from both places: "
                        f"ui.button(..., opens=...).")
    _GUARDED[ident] = wanted
    from lex.lex_app.reflex.ui import leave

    leave.seen(handler, *(() if check is None else (check,)))


def plain(handler: Any, where: str) -> None:
    """``handler`` is used plainly (``where``: "a ui.button", "a ui.form's submit=", ...); refused when a dialog's
    check or a confirmation's ticks guard it."""
    ident, name = _ident(handler)
    known = _GUARDED.get(ident)
    if known is not None and where == BUTTON_USE and ident in _DIALOG_BUTTONS:
        return              # a dialog's button (G73) as ui.button makes it; one placed on a page is refused there
    if known is not None:
        dialog = known[0] == "dialog"
        guarded_by = "its dialog (ui.dialog(check=...))" if dialog else "its confirmation (ui.confirm(acknowledge=...))"
        same = "dialog: ui.button(..., opens=...)" if dialog else \
            "confirmation: the same ui.button(..., confirm=ui.confirm(...))"
        raise TypeError(f"{name} runs only from {guarded_by}, and {where} would run it without that check. Open the "
                        f"same {same}, or give {where} a handler of its own (both may call a method of the state, "
                        f"self._{name.split('.')[-1]}(...)).")
    _PLAIN.setdefault(ident, where)
    _USES.setdefault(ident, set()).add(where)
    from lex.lex_app.reflex.ui import leave

    leave.seen(handler)


#: What a plain ``ui.button`` notes as its use (:func:`plain`). A dialog's own button (G73) is made by ``ui.button``
#: too, before the dialog takes it: that use is the dialog's (:func:`guard_dialog_button`), and a ``ui.button`` of
#: such a handler placed on a page is refused when the page is built (:func:`dialog_button`).
BUTTON_USE = "a ui.button"
#: The handlers a dialog's button or ``load=`` runs: guarded by their dialog.
_DIALOG_BUTTONS: set[str] = set()


def guard_dialog_button(handler: Any, check: Any = None) -> None:
    """``handler`` runs from a dialog's button or is its ``load=`` (G71, G73): it runs only from that dialog, with
    the values the server holds for it. The plain use its ``ui.button`` noted is the dialog's; any other plain use (a
    form's submit, a toast's action) is refused."""
    ident, name = _ident(handler)
    others = sorted(_USES.get(ident, set()) - {BUTTON_USE})
    if others:
        raise TypeError(f"{name} runs from a dialog's button or load=, and also from {others[0]}: a dialog's handler "
                        f"runs only from its dialog, with the values the server holds for it. Give the other use a "
                        f"handler of its own (both may call a method of the state, self._{name.split('.')[-1]}(...)).")
    if _PLAIN.get(ident) == BUTTON_USE:
        _PLAIN.pop(ident, None)
    _USES.pop(ident, None)
    guard(handler, "dialog", check)
    _DIALOG_BUTTONS.add(ident)


def dialog_button(handler: Any) -> bool:
    """Whether ``handler`` runs only from a dialog's button or load= (a page's ``ui.button`` of it is refused)."""
    if getattr(getattr(handler, "fn", None), "__ui_fn__", None) is None:
        return False                    # not a lex.ui handler as written (a call with its values, a raw event)
    return _ident(handler)[0] in _DIALOG_BUTTONS


#: What guards the submit of a dialog without ``check=`` that a page lists in ``overlays=`` for ``ui.open_dialog``.
FOLLOW_UP = ("dialog", "")


def plain_dialog(handler: Any, where: str) -> None:
    """The submit of a ``ui.dialog`` without ``check=``, declared: used plainly, unless a page already made it a
    follow-up's (:func:`guard_follow_up`) -- then it stays guarded (a page function declaring its dialog anew)."""
    if _GUARDED.get(_ident(handler)[0]) != FOLLOW_UP:
        plain(handler, where)


def guard_follow_up(handler: Any, own: str) -> None:
    """A dialog without ``check=`` is built for ``ui.open_dialog`` (a page's ``overlays=``): its submit receives the
    values the handler gave, which only the server holds, so it runs only from that dialog, spending the one-time key
    its opening issued. ``own`` is the use its declaration noted (:func:`plain_dialog`); any other plain use of the
    submit (a button, a form) is refused when the page is built."""
    ident, name = _ident(handler)
    others = sorted(_USES.get(ident, set()) - {own})
    if others:
        raise TypeError(f"{name} is the submit of a dialog a handler opens with ui.open_dialog, and it also runs from "
                        f"{others[0]}: a follow-up's submit runs only from its dialog, with the values the "
                        f"handler gave. Give the other use a handler of its own (both may call a method of the state, "
                        f"self._{name.split('.')[-1]}(...)).")
    _PLAIN.pop(ident, None)
    _USES.pop(ident, None)
    guard(handler, FOLLOW_UP[0])


def guarded(fn: Any) -> str:
    """What guards the handler whose body is ``fn`` ('' for none): "dialog" or "confirm"."""
    return (_GUARDED.get(f"{fn.__module__}.{fn.__qualname__}") or ("",))[0]


def call_of(fn: Any, args: Any = (), kwargs: dict | None = None, *, convert: bool = False,
            leave_out: tuple = ()) -> str:
    """The call a one-time key is bound to: ``fn`` called with ``args`` and ``kwargs``, every argument by its name.

    The one way both sides of a key compute it: the side that issues or arms the key (a review opening, a dialog
    sent) and the side that spends it (the job or the guarded handler starting). The values are bound to ``fn``'s
    parameters by name, its first parameter (``self``, whatever it is called) left out by position, and the
    parameters not given take their defaults, so ``send(keys, view=v)`` and ``send(keys, "", v)`` are one call.
    ``convert`` converts each given value to its type hint first, as Reflex converts an event's values (``"2"`` for
    ``key: int`` becomes ``2``): for values that will still pass through Reflex. A table's rows, which lex-app puts
    in place of the table's token after Reflex has converted the event, are bound as they are. ``leave_out`` names
    parameters that are no part of the call (a form's ``values``, checked on their own). Raises ``TypeError`` when
    the values do not fit ``fn``.
    """
    signature = inspect.signature(fn)
    names = list(signature.parameters)
    first = names[0] if names else None
    given = signature.bind_partial(None, *tuple(args or ()), **dict(kwargs or {})).arguments
    named = {name: value for name, value in given.items() if name != first and name not in leave_out}
    if convert:
        try:
            from reflex_base.event.processor.base_state_processor import _transform_event_payload
            from reflex_base.utils import types

            named = _transform_event_payload(named, types.get_type_hints(fn))
        except Exception:  # noqa: BLE001 - Reflex passes the values as they are when it cannot convert them
            pass
    bound = signature.bind_partial(None, **named)
    bound.apply_defaults()
    return repr([(name, value) for name, value in bound.arguments.items() if name != first and name not in leave_out])


def _in_time(held: _Key, now: float) -> bool:
    """Whether ``held`` is still in its time: :data:`KEY_SECONDS` since it was issued, and an armed key
    :data:`ARMED_SECONDS` since it was armed."""
    return now - held.issued <= KEY_SECONDS and (held.state != "armed" or now - held.armed <= ARMED_SECONDS)


def _bound(tab: str, owner: str, job: str, call: str, now: float) -> list[tuple[str, _Key]]:
    """The tab's and person's keys for ``job`` called with ``call``, still in their time. Hold the lock."""
    found = []
    for key in _BY_TAB.get((tab, owner), ()):
        held = _KEYS[key]
        if (held.job, held.call) == (job, call) and _in_time(held, now):
            found.append((key, held))
    return found


def arm_for(*, tab: str, owner: str, job: str, call: str) -> str:
    """A key armed at once for ``job`` called with ``call``: the server's checks have just passed. It replaces an
    armed key for the same call not yet spent: a dialog sent twice before its handler started runs it once."""
    key = secrets.token_urlsafe(32)
    with _LOCK:
        now = _now()
        for old, held in _bound(tab, owner, job, call, now):
            if held.state == "armed":
                _drop(old)
        _add(key, _Key(tab, owner, job, call, now, (0, None), state="armed", armed=now))
    return key


def cancel_armed(*, tab: str, owner: str, job: str) -> int:
    """Every armed, unspent key of ``tab`` and ``owner`` for ``job`` (any call) ends: the write they were armed for was
    recorded already (``ui.dialog(once=True)``, O-1), or the dialog was dismissed. The sends marked for them
    (:func:`mark_sending`) that no start took end too: none of them can start now. Returns how many keys."""
    with _LOCK:
        gone = [key for key in _BY_TAB.get((tab, owner), ()) if _KEYS[key].job == job and _KEYS[key].state == "armed"]
        for key in gone:
            _drop(key)
        marks = _SENDING.get((tab, owner, job))
        if marks is not None:
            _keep_sending((tab, owner, job), [one for one in marks if one[1]])
    return len(gone)


def spend_bound(*, tab: str, owner: str, job: str, call: str) -> str:
    """Spend the armed key for ``job`` called with ``call``: ``"ok"``; ``"spent"`` when only a spent one is there (a
    second press: ignore it); ``"stale"`` without one (refuse). Spent, a dialog's send marked for the job is taken by
    this start in the same step (:func:`mark_sending`): it holds until the job ends (:func:`end_sending`)."""
    with _LOCK:
        found = [held for _, held in _bound(tab, owner, job, call, _now())]
        for held in found:
            if held.state == "armed":
                held.state = "spent"
                marks = _SENDING.get((tab, owner, job)) or []
                waiting = next((one for one in marks if not one[1]), None)
                if waiting is not None:
                    waiting[1] = True
                return "ok"
        return "spent" if any(held.state == "spent" for held in found) else "stale"


#: (tab, person, job) -> a ``ui.dialog``'s sends of a ``@ui.job`` submit not yet ended, each ``[marked at, taken]``
#: (M-r2-1). A job spends its key outside the tab's lock and marks itself running a few steps later; a dismissal
#: in between finds neither an armed key nor a running mark -- this mark is what it finds then.
_SENDING: dict[tuple[str, str, str], list[list]] = {}
#: The most sends one tab's person keeps marked for one job, not yet taken (a dialog sent in a loop).
MOST_SENDING = 20


def _keep_sending(at: tuple[str, str, str], marks: list[list]) -> None:
    """Keep ``marks`` for ``at``: a send no start took goes after :data:`ARMED_SECONDS` (its key no longer starts
    anything), and past :data:`MOST_SENDING` the oldest of those go. Hold the lock."""
    now = _now()
    marks = [one for one in marks if one[1] or now - one[0] <= ARMED_SECONDS]
    waiting = [one for one in marks if not one[1]]
    for one in waiting[:max(0, len(waiting) - MOST_SENDING)]:
        marks.remove(one)
    if marks:
        _SENDING[at] = marks
    else:
        _SENDING.pop(at, None)


def mark_sending(*, tab: str, owner: str, job: str) -> None:
    """A ``ui.dialog`` armed its ``@ui.job`` submit's key and sends it (``State.ui_dialog_submit``): from now until
    the job ends -- refused, failed, stopped or done -- a dismissal of the dialog does not run its ``on_dismiss=``."""
    with _LOCK:
        at = (tab, owner, job)
        _keep_sending(at, [*_SENDING.get(at, []), [_now(), False]])


def sending(*, tab: str, owner: str, job: str) -> bool:
    """Whether a send of ``job`` marked for ``tab`` and ``owner`` has not ended: taken by its start, or not yet
    reached by one (ask after :func:`cancel_armed`, which ends the sends that can no longer start)."""
    with _LOCK:
        at = (tab, owner, job)
        _keep_sending(at, list(_SENDING.get(at, [])))
        return bool(_SENDING.get(at))


def end_sending(*, tab: str, owner: str, job: str, taken: bool) -> None:
    """A ``@ui.job`` start ended, however: the send it took ends (``taken``), or -- it took none, refused before or
    at its key -- one that no start took, so no mark outlives the start it was for."""
    with _LOCK:
        at = (tab, owner, job)
        marks = list(_SENDING.get(at, []))
        mine = next((one for one in marks if bool(one[1]) == taken), None)
        if mine is not None:
            marks.remove(mine)
        _keep_sending(at, marks)


def _verdict(key: str | None, tab: str, owner: str, job: str, call: str, *,
             fresh: bool = True) -> tuple[str, _Key | None]:
    """``fresh``: an armed key must also be within :data:`ARMED_SECONDS` (the job's first look at it); the spend
    that follows in the same start only asks :data:`KEY_SECONDS` (the start may have waited for its claim)."""
    held = _KEYS.get(key or "") if isinstance(key, str) else None
    now = _now()
    if held is None or (held.tab, held.owner, held.job, held.call) != (tab, owner, job, call) \
            or now - held.issued > KEY_SECONDS or (fresh and not _in_time(held, now)):
        return "stale", None
    if held.state == "spent":
        return "spent", None
    if held.state != "armed":
        return "stale", None
    return "ok", held


def check(key: str | None, *, tab: str, owner: str, job: str, call: str) -> str:
    """What :func:`spend` would answer now, without spending: the job asks first, before it takes anything."""
    with _LOCK:
        return _verdict(key, tab, owner, job, call)[0]


def spend(key: str | None, *, tab: str, owner: str, job: str, call: str) -> str:
    """``"ok"`` (armed and now spent), ``"spent"`` (a second press: ignore it), or ``"stale"`` (refuse).

    Asked after :func:`check` in the same start: an armed key's own short life was asked there."""
    with _LOCK:
        verdict, held = _verdict(key, tab, owner, job, call, fresh=False)
        if held is not None:
            held.state = "spent"
        return verdict


def forget_tab(tab: str) -> int:
    """Another person signed in on ``tab``: every review key issued on it ends; returns how many."""
    with _LOCK:
        gone = [key for key, held in _KEYS.items() if held.tab == tab]
        for key in gone:
            _drop(key)
    return len(gone)


def clear() -> None:
    with _LOCK:
        _SENDING.clear()
        _VALUE_BYTES.clear()
        _KEYS.clear()
        _BY_TAB.clear()
        _BY_OWNER.clear()
