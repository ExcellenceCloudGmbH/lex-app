"""``ui.review``: what a person checks before a job that changes something runs, enforced on the server.

Opening the review issues a one-time key held in this process, bound to the tab, the person, the job and its
arguments, for :data:`KEY_SECONDS` or until the dialog is cancelled. Confirm arms it once every box is ticked and
the word typed (checked here, on the server). The job starts only with an armed, unspent key, and spends it.
"""

from __future__ import annotations

import dataclasses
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


@dataclasses.dataclass(frozen=True)
class Summary:
    facts: tuple
    value: Any


def review(title: str, *, summary: Any, acknowledge: Sequence[str] = (), type_word: str | None = None,
           snapshot: bool = False) -> Review:
    """A review before a job runs: ``@ui.job(confirm=ui.review("Send the plan", summary="_plan_summary"))``.

    ``summary`` is the name of a method of the job's own state (start it with ``_``: it is no handler), or a
    plain function, called with the job's state as ``self``; a handler (``OtherState.method``) is refused. It runs on the server as the person when the review opens, with the job's arguments, and only
    reads. It returns the facts to show (``ui.fact``), or with ``snapshot=True`` ``ui.summary(*facts,
    value=...)``, whose value is what the job then receives as ``reviewed=``. ``acknowledge`` lines are boxes to
    tick; ``type_word`` a word to type. Confirm is enabled when all are done, and the server checks them again.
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
    return Review(title, summary, lines, type_word, bool(snapshot))


def summary(*facts: Any, value: Any) -> Summary:
    """What a review shows (``facts``) and the value the job receives as ``reviewed=`` (``snapshot=True``)."""
    return Summary(tuple(facts), value)


@dataclasses.dataclass
class _Key:
    tab: str
    owner: str
    job: str
    call: str
    issued: float
    needs: tuple[int, str | None]       # how many boxes, which word
    state: str = "open"                 # open, armed, spent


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


def arm(key: str, *, tab: str, owner: str, ticked: int, typed: str) -> bool:
    """Confirm arrived: arm the key when every box is ticked and the word matches. False otherwise."""
    with _LOCK:
        held = _KEYS.get(key or "")
        if held is None or held.state != "open" or (held.tab, held.owner) != (tab, owner) \
                or _now() - held.issued > KEY_SECONDS:
            return False
        boxes, word = held.needs
        if ticked < boxes or (word is not None and str(typed).strip() != word):
            return False
        held.state = "armed"
        return True


def live(key: str, *, tab: str, owner: str) -> bool:
    """Whether ``key`` is still open for ``tab`` and ``owner`` (not cancelled, spent or past its time)."""
    with _LOCK:
        held = _KEYS.get(key or "")
        return held is not None and held.state == "open" and (held.tab, held.owner) == (tab, owner) \
            and _now() - held.issued <= KEY_SECONDS


def cancel(key: str) -> None:
    with _LOCK:
        _KEYS.pop(key or "", None)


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
