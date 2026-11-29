"""``ui.review``: what a person checks before a job that changes something runs, enforced on the server.

Opening the review issues a one-time key held in this process, bound to the tab, the person, the job and its
arguments, for :data:`KEY_SECONDS` or until the dialog is cancelled. Confirm arms it once every box is ticked and
the word typed (checked here, on the server). The job starts only with an armed, unspent key, and spends it.
"""

from __future__ import annotations

import dataclasses
import inspect
import secrets
import threading
import time
from typing import Any, Sequence

#: How long a review's key stays valid after the review opened.
KEY_SECONDS = 15 * 60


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


@dataclasses.dataclass(frozen=True)
class Summary:
    facts: tuple                # the parts shown: facts, texts, notes, messages, stats
    value: Any
    skipped: tuple = ()         # ({"label", "reason"}, ...): what the job leaves out, behind a closed fold


def review(title: str, *, summary: Any, acknowledge: Sequence[str] = (), type_word: str | None = None,
           snapshot: bool = False, note: Any = None) -> Review:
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
    return Review(title, summary, lines, type_word, bool(snapshot), note)


def summary(*parts: Any, value: Any = None, skipped: Sequence[dict] = ()) -> Summary:
    """What a review shows (``parts``: facts, texts, notes, messages, stats), the value the job receives as
    ``reviewed=`` (``snapshot=True``), and ``skipped=``: ``{"label", "reason"}`` for each thing the job leaves out,
    shown behind a closed "Show the N skipped"."""
    left = tuple(dict(one) for one in skipped if isinstance(one, dict)) if isinstance(skipped, (list, tuple)) else ()
    if not isinstance(skipped, (list, tuple)) or len(left) != len(skipped) or not all(
            isinstance(one.get("label"), str) and isinstance(one.get("reason"), str) for one in left):
        raise TypeError(f"ui.summary(skipped=) is a list of {{\"label\": ..., \"reason\": ...}}, one for each thing "
                        f"the job leaves out; got {skipped!r}")
    return Summary(tuple(parts), value, left)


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


_KEYS: dict[str, _Key] = {}
_LOCK = threading.Lock()


def _prune(now: float) -> None:
    for key, held in list(_KEYS.items()):
        if now - held.issued > KEY_SECONDS:
            del _KEYS[key]


def issue(*, tab: str, owner: str, job: str, call: str, boxes: int = 0, word: str | None = None) -> str:
    """A new key for the review of ``job`` called with ``call`` (``runs.call_key``), on ``tab``, for ``owner``."""
    key = secrets.token_urlsafe(32)
    with _LOCK:
        now = _now()
        _prune(now)
        _KEYS[key] = _Key(tab, owner, job, call, now, (boxes, word))
    return key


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


def cancel(key: str) -> None:
    with _LOCK:
        _KEYS.pop(key or "", None)


# -- handlers a dialog or a confirmation guards (ui.dialog(check=), ui.confirm(acknowledge=)) ----------------
#
# The same one-time keys guard them: the server issues a key when the dialog opens, and when the dialog is sent it
# checks again (the dialog's check, the ticks), then arms a key bound to the tab, the person, the handler and the
# values held for the dialog. The handler starts only by spending such a key: an event sent straight runs nothing.

#: Handler id (module and qualified name) -> what guards it: "dialog" or "confirm".
_GUARDED: dict[str, str] = {}


def guard(handler: Any, by: str) -> None:
    """``handler`` runs only from the dialog or the confirmation that guards it (``by``: "dialog" or "confirm")."""
    fn = getattr(handler, "fn", handler)
    body = getattr(fn, "__ui_fn__", fn)
    _GUARDED[f"{body.__module__}.{body.__qualname__}"] = by


def guarded(fn: Any) -> str:
    """What guards the handler whose body is ``fn`` ('' for none)."""
    return _GUARDED.get(f"{fn.__module__}.{fn.__qualname__}", "")


def bound_call(fn: Any, named: dict) -> str:
    """The values a guarded handler is called with (its ``values`` left out), as the handler will see them: each
    converted to its type hint first, as Reflex converts an event's values."""
    payload = {name: value for name, value in dict(named).items() if name not in ("self", "values")}
    try:
        from reflex_base.event.processor.base_state_processor import _transform_event_payload
        from reflex_base.utils import types

        payload = _transform_event_payload(payload, types.get_type_hints(fn))
    except Exception:  # noqa: BLE001 - Reflex passes the values as they are when it cannot convert them
        pass
    return repr(sorted((name, repr(value)) for name, value in payload.items()))


def named_args(fn: Any, args: Any) -> dict:
    """``args`` (the values held for a dialog) by the names of ``fn``'s parameters after ``self``."""
    names = [name for name in inspect.signature(fn).parameters][1:]
    return dict(zip(names, list(args)))


def arm_for(*, tab: str, owner: str, job: str, call: str) -> str:
    """A key armed at once for ``job`` called with ``call``: the server's checks have just passed."""
    key = issue(tab=tab, owner=owner, job=job, call=call)
    arm(key, tab=tab, owner=owner, ticked=0, typed="")
    return key


def spend_bound(*, tab: str, owner: str, job: str, call: str) -> str:
    """Spend the armed key for ``job`` called with ``call``: ``"ok"``; ``"spent"`` when only a spent one is there (a
    second press: ignore it); ``"stale"`` without one (refuse)."""
    with _LOCK:
        now = _now()
        found = [held for held in _KEYS.values() if (held.tab, held.owner, held.job, held.call) == (tab, owner, job, call)
                 and now - held.issued <= KEY_SECONDS]
        for held in found:
            if held.state == "armed":
                held.state = "spent"
                return "ok"
        return "spent" if any(held.state == "spent" for held in found) else "stale"


def _verdict(key: str | None, tab: str, owner: str, job: str, call: str) -> tuple[str, _Key | None]:
    held = _KEYS.get(key or "") if isinstance(key, str) else None
    if held is None or (held.tab, held.owner, held.job, held.call) != (tab, owner, job, call) \
            or _now() - held.issued > KEY_SECONDS:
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
    """``"ok"`` (armed and now spent), ``"spent"`` (a second press: ignore it), or ``"stale"`` (refuse)."""
    with _LOCK:
        verdict, held = _verdict(key, tab, owner, job, call)
        if held is not None:
            held.state = "spent"
        return verdict


def clear() -> None:
    with _LOCK:
        _KEYS.clear()
