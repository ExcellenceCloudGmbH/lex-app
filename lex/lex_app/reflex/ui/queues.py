"""@ui.queue: one function run for each row of a ``@ui.rows`` source, one row at a time, each row's status kept.

The rows' statuses live in this process's memory, per tab and person (like a ``ui.private`` value): never in a state
Reflex stores. ``ui.queue_table`` (``pages/queueparts.py``) shows them. Another backend process does not see them: a tab
whose socket reaches another process (a reconnect, with several processes) reads its rows anew -- each Waiting -- and
is offered no Start while the tab's stored running mark (seen by every process) says the run goes; a start sent anyway
is refused, so no row runs twice. Rows left idle for :data:`IDLE_SECONDS` leave with the lex.ui clock, a person's rows
when they sign out, the oldest when all of them pass :data:`MAX_MB`; a run's rows stay while it goes.
"""

from __future__ import annotations

import collections
import dataclasses
import inspect
import re
import threading
import time
from typing import Any, Callable

#: The most rows one queue runs: each row's status reaches the browser, so a longer list is refused in words.
MAX_ROWS = 1000
#: The most (tab, queue) entries kept in this process; the oldest go first -- never one whose run is going.
TABS = 2000
#: How long rows no table read and no run touched stay in memory, in seconds (the lex.ui clock sweeps them).
IDLE_SECONDS = 60 * 60
#: About how many megabytes every queue's rows in this process may take together; the oldest idle ones go first.
MAX_MB = 200
#: The shortest time between two updates a run sends its page, in seconds: a fast queue does not flood the browser;
#: the last statuses always arrive with the run's end.
SHOW_EVERY = 0.5
#: A row's status, in the order a row goes through them.
STATUSES = ("waiting", "running", "done", "failed", "stopped")

_FIELD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclasses.dataclass
class Rows:
    """One queue's rows for one tab and person: the rows as the source gave them, and each one's status."""

    owner: str
    key_field: str
    rows: dict[str, dict] = dataclasses.field(default_factory=dict)     # key -> the row, in the source's order
    status: dict[str, list] = dataclasses.field(default_factory=dict)   # key -> [status, words]
    running: bool = False
    touched: float = 0.0                # the lex.ui clock when a table or a run last used them
    size: int = 0                       # about how many bytes the rows take


#: (tab, queue key) -> its rows; the newest last.
_STORE: "collections.OrderedDict[tuple[str, str], Rows]" = collections.OrderedDict()
_LOCK = threading.Lock()


def clear() -> None:
    """Forget every queue's rows (tests)."""
    with _LOCK:
        _STORE.clear()


def forget_tab(tab: str) -> int:
    """Another person signed in on ``tab``: the last person's queues' rows on it go; returns how many."""
    with _LOCK:
        gone = [place for place in _STORE if place[0] == tab]
        for place in gone:
            del _STORE[place]
    return len(gone)


def forget(owner: str) -> int:
    """``owner`` signed out: their rows go, but those of a run still going (it ends on its own); returns how many."""
    with _LOCK:
        gone = [place for place, entry in _STORE.items() if entry.owner == owner and not entry.running]
        for place in gone:
            del _STORE[place]
    return len(gone)


def sweep() -> int:
    """The lex.ui clock: rows idle for :data:`IDLE_SECONDS` go, never a running run's; returns how many."""
    from lex.lex_app.reflex.ui import private

    now = private._now()
    with _LOCK:
        gone = [place for place, entry in _STORE.items() if not entry.running and now - entry.touched > IDLE_SECONDS]
        for place in gone:
            del _STORE[place]
    return len(gone)


def _bounded() -> None:
    """At most :data:`TABS` entries and :data:`MAX_MB` of rows: the oldest go first, never a run's. Hold the lock."""
    limit = MAX_MB * 1024 * 1024
    total = sum(entry.size for entry in _STORE.values())
    while len(_STORE) > TABS or total > limit:
        oldest = next((place for place, one in _STORE.items() if not one.running), None)
        if oldest is None:                    # every entry kept is a run going: none is dropped
            break
        total -= _STORE.pop(oldest).size


def _keys_of(qid: str, rows: list, key_field: str) -> list[str]:
    from lex.lex_app.reflex.ui import results
    from lex.lex_app.reflex.ui.rows import RowsError

    if len(rows) > MAX_ROWS:
        raise results.Refuse(results.message(
            "lex.ui.queue.too_many", "There are {count} rows; a queue runs at most {limit} at a time. Narrow them "
            "down first.", count=f"{len(rows):,}", limit=f"{MAX_ROWS:,}"))
    keys: list[str] = []
    for index, row in enumerate(rows):
        if key_field not in row:
            raise RowsError(f"{qid}: row {index} has no {key_field!r}. Each row of a queue has its key: "
                            f"@ui.queue(rows=..., key=\"<field>\") names it (\"id\" by default).")
        key = str(row[key_field])
        if key in keys:
            raise RowsError(f"{qid}: two rows have the key {key!r} in {key_field!r}; a queue tells its rows apart by it.")
        keys.append(key)
    return keys


def _trimmed(row: dict, key_field: str, fields: Any) -> dict:
    """``row`` with only its key and ``fields`` (what a table shows); the whole row when ``fields`` is ``None``."""
    if fields is None:
        return dict(row)
    return {name: row[name] for name in (key_field, *fields) if name in row}


def put(tab: str, owner: str, qid: str, rows: list, key_field: str, *, fields: Any = None, run: bool = False) -> Rows:
    """The rows the source gives now, each with the status the last run left it (a new row: waiting).

    ``fields``: keep only the key and these of each row (a table's open; a run keeps whole rows while it goes). A run
    going for the same tab and person keeps its rows: a table's late read never replaces them. ``run``: a run's rows,
    made running at once, under the lock, so a table's read in between never puts other rows in their place.
    """
    from lex.lex_app.reflex.ui import private

    keys = _keys_of(qid, rows, key_field)
    held = {key: _trimmed(row, key_field, fields) for key, row in zip(keys, rows)}
    size = private._size(held)
    with _LOCK:
        old = _STORE.get((tab, qid))
        if old is not None and old.owner == owner and old.running:
            old.touched = private._now()
            return old
        kept = old.status if old is not None and old.owner == owner else {}
        entry = Rows(owner, key_field, held, {key: list(kept.get(key) or ["waiting", ""]) for key in keys},
                     running=run, touched=private._now(), size=size)
        _STORE[(tab, qid)] = entry
        _STORE.move_to_end((tab, qid))
        _bounded()
        return entry


def found(tab: str, owner: str, qid: str) -> Rows | None:
    """The queue's rows for this tab and person; ``None`` without them (or kept for another person)."""
    from lex.lex_app.reflex.ui import private

    with _LOCK:
        entry = _STORE.get((tab, qid))
        if entry is None or entry.owner != owner:
            return None
        entry.touched = private._now()
        return entry


def running(tab: str, owner: str, qid: str) -> bool:
    entry = found(tab, owner, qid)
    return bool(entry and entry.running)


def mark(entry: Rows, key: str, status: str, words: str = "") -> None:
    with _LOCK:
        entry.status[key] = [status, str(words or "")]


def ended(entry: Rows, qid: str, chosen: list, broke: bool, in_hand: str | None = None) -> None:
    """A run ended: when it broke off (a failure), its row in hand (``in_hand``; any row running when not given)
    failed and the rows it did not finish are stopped; then each row keeps only its key and its tables' fields (the
    whole rows were for the run)."""
    from lex.lex_app.reflex.ui import results
    from lex.lex_app.reflex.ui.pages.queueparts import _TABLES

    with _LOCK:
        if broke:
            for key in chosen:
                status = entry.status[key][0]
                if status == "running" and (in_hand is None or key == in_hand):
                    entry.status[key] = ["failed", results.message("lex.ui.queue.broke",
                                                                   "The run failed on this row.")]
                elif status in ("waiting", "running"):
                    entry.status[key] = ["stopped", ""]
        fields = (_TABLES.get(qid) or {}).get("fields", ())
        entry.rows = {key: _trimmed(row, entry.key_field, fields) for key, row in entry.rows.items()}
        entry.running = False


def view(tab: str, owner: str, qid: str, fields: tuple) -> dict | None:
    """What the queue's table shows: its rows (the key, the status, its words and the table's fields only) and the
    counts; ``None`` when the tab has no rows of it for this person."""
    from lex.lex_app.reflex.data import wire_value

    entry = found(tab, owner, qid)
    if entry is None:
        return None
    with _LOCK:
        shown = []
        counts = dict.fromkeys(STATUSES, 0)
        for key, row in entry.rows.items():
            status, words = entry.status.get(key) or ["waiting", ""]
            counts[status] = counts.get(status, 0) + 1
            shown.append({**{name: wire_value(row.get(name)) for name in fields if name in row},
                          "_key": key, "_status": status, "_words": words})
        return {"rows": shown, "total": len(shown), **counts, "running": entry.running, "error": ""}


def targets(entry: Rows, only: str) -> list[str]:
    """The rows a run takes, by ``only``: ``""`` every row; ``"rest"`` every row not done; ``"failed"`` every failed
    row; ``"row:<key>"`` that failed row. Each target is waiting again; the rest keep their status. Refuses a row that
    cannot be retried."""
    from lex.lex_app.reflex.ui import results

    with _LOCK:
        if only == "":
            chosen = list(entry.rows)
        elif only == "rest":
            chosen = [key for key in entry.rows if entry.status[key][0] != "done"]
        elif only == "failed":
            chosen = [key for key in entry.rows if entry.status[key][0] == "failed"]
        elif only.startswith("row:") and entry.status.get(only[4:], [""])[0] == "failed":
            chosen = [only[4:]]
        else:
            raise results.Refuse(results.message("lex.ui.queue.not_failed",
                                                 "This row has not failed: there is nothing to retry."))
        for key in chosen:
            entry.status[key] = ["waiting", ""]
        return chosen


def source_of(state_cls: Any, source: Any) -> Any:
    """The ``@ui.rows`` handler ``rows=`` names, as found on the queue's state (its name, the function in the class
    body) or given as another state's handler."""
    from lex.lex_app.reflex.ui import rows

    if isinstance(source, str):
        handler = getattr(state_cls, source, None)
    elif getattr(source, "state", None) is not None and hasattr(source, "fn"):
        handler = source                                    # Other.files: a handler of a state
    else:
        handler = getattr(state_cls, getattr(source, "__name__", ""), None)
    if not rows.is_rows(handler):
        raise TypeError(f"@ui.queue(rows={source!r}) names no @ui.rows handler of {state_cls.__name__}: give the rows "
                        f"handler, or its name on the queue's state: @ui.queue(rows=\"files\").")
    return handler


async def read(live: Any, source: Any) -> list:
    """The source's rows, read as the person (its own ``requires=`` too), from a copy taken under the tab's lock."""
    from lex.lex_app.reflex.ui import rows, workcopy

    async with live:
        owner = live if isinstance(workcopy.raw(live), source.state) else await live.get_state(source.state)
        draft = rows.copy_of(owner)
    return await rows.read(source, owner, draft=draft)


def _one(fn: Callable[..., Any], target: Any, row: dict, qid: str, user: str) -> tuple[str, str]:
    """Run ``fn`` for one row: ("done", its sentence) or ("failed", why, in words). A refusal is in its own words;
    another failure is logged with a reference and said with it, as every lex.ui failure is."""
    from lex.lex_app.reflex.ui import handlers, results

    try:
        out = fn(target, dict(row))
    except results.Refuse as exc:
        return "failed", handlers.said(exc)           # a refusal without words: lex-app's standard sentence
    except Exception as exc:  # noqa: BLE001 - this row failed; the others go on
        return "failed", handlers._classify(qid, exc, user=user).message
    if isinstance(out, results.Refuse):
        return "failed", handlers.said(out)
    if out is None or isinstance(out, str):
        return "done", out or ""
    wrong = TypeError(f"{qid} returned {type(out).__name__} for a row; a queue's function returns a sentence (the "
                      f"row's result), ui.Refuse(...) (why it failed) or None.")
    return "failed", handlers._classify(qid, wrong, user=user).message     # this row failed; the others go on


def _counted(done: int, total: int) -> str:
    from lex.lex_app.reflex.ui import results

    return results.message("lex.ui.queue.counted", "{done} of {total}", done=f"{done:,}", total=f"{total:,}")


def _body(fn: Callable[..., Any], source: Any, key_field: str) -> Callable[..., Any]:
    """The job body of a queue: read the rows, then each target row in order, a yield between rows (Stop ends the run
    there; the rows not reached are stopped)."""

    def body(self, only: str = ""):
        from lex.lex_app.reflex.ui import context, handlers, results, workcopy
        from lex.lex_app.reflex.ui.pages.queueparts import QueueView

        inv = context.active()
        qid, tab, owner = inv.handler, inv.session.tab, inv.session.user.id
        handler = source_of(type(workcopy.raw(inv.live)), source)
        entry = put(tab, owner, qid, inv.on_loop(read(inv.live, handler)), key_field, run=True)   # running at once
        chosen: list = []
        broke = True                                      # until it ends as it should (done, or stopped)
        in_hand = ""                                      # the row its function runs for now
        finished = failed = total = 0
        try:
            chosen = targets(entry, str(only or ""))
            if not chosen:
                broke = False
                return results.toast(results.message("lex.ui.queue.none", "There are no rows to run."))
            total = len(chosen)
            # The row about to run is marked before each update the page is sent: a row that takes long is shown
            # Running, never Waiting (a row's own mark sends no update of its own).
            mark(entry, chosen[0], "running")
            yield [results.progress(0, _counted(0, total)), QueueView.load(qid)]
            shown_at = time.monotonic()
            for index, key in enumerate(chosen):
                in_hand = key
                mark(entry, key, "running")
                status, words = _one(fn, self, entry.rows[key], qid, owner)
                mark(entry, key, status, words)
                in_hand = ""
                finished += 1
                failed += status == "failed"
                step: list = [results.progress(finished / total, _counted(finished, total))]
                if index + 1 < total:
                    mark(entry, chosen[index + 1], "running")
                if time.monotonic() - shown_at >= SHOW_EVERY:   # at most two a second; the end shows the rest
                    step.append(QueueView.load(qid))
                    shown_at = time.monotonic()
                yield step                                # Stop takes effect here, between rows
            broke = False
        except handlers.Stopped:
            broke = False
            for key in chosen:
                if entry.status[key][0] in ("waiting", "running"):
                    mark(entry, key, "stopped")
            return results.message("lex.ui.queue.stopped", "Stopped after {done} of {total}.", done=f"{finished:,}",
                                   total=f"{total:,}")
        finally:
            ended(entry, qid, chosen, broke, in_hand)
        if failed:
            return results.toast(results.message("lex.ui.queue.failed", "{done} of {total} done, {failed} failed.",
                                                 done=f"{total - failed:,}", total=f"{total:,}",
                                                 failed=f"{failed:,}"), tone="warning")
        return results.toast(results.message("lex.ui.queue.done", "{total} of {total} done.", total=f"{total:,}"),
                             tone="success")

    body.__name__, body.__qualname__, body.__module__ = fn.__name__, fn.__qualname__, fn.__module__
    body.__doc__ = fn.__doc__
    body.__ui_queue__ = {"source": source, "key": key_field}
    return body


#: Queue key (its qualified name) -> the module that declared it: its rows are found again by that key alone.
_DECLARED_IN: dict[str, str] = {}


def queue(fn: Callable[..., Any] | None = None, *, rows: Any, key: str = "id", workspace: Any = None,
          requires: Any = None, stop_on_leave: bool = False, exclusive: bool = False, on_end: Any = None,
          latest: Any = None, limit: Any = None, claim: Any = None, confirm: Any = None) -> Any:
    """One function run for each row of a ``@ui.rows`` source, in order, one row at a time; each row's status shown.

    Use it for work over many rows where each row can succeed or fail on its own -- read each uploaded file, send
    each letter, check each record -- and the person should see which ones are done, which failed and why, and retry
    the failed ones. For one long run whose parts do not matter one by one, use ``@ui.job``::

        FILES = ui.workspace("files")

        class Reader(ui.State):
            @ui.rows
            def files(self):
                return [{"id": f.name, "name": f.name} for f in self.workspace(FILES).files()]

            @ui.queue(rows="files", workspace=FILES)
            def read_one(self, row):
                pages = read_pdf(self.workspace(FILES).file(row["id"]))
                return f"{pages} pages"            # the row is done, with these words

    ``ui.queue_table(Reader.read_one, columns=["name"])`` shows the rows with their status (Waiting, Running, Done,
    Failed with its words, Stopped), the progress ("3 of 12"), Start, Stop, Retry on a failed row and Retry all
    failed. The function takes ``row`` (the row as the source gave it) and returns the row's result as a sentence,
    ``None``, or ``ui.Refuse("Not a PDF.")`` (raised or returned) when the row failed in words; any other failure is
    logged with a reference and the row says so. It runs as an ``@ui.job`` on the jobs pool, as the person, with the
    queue's ``requires=``; the rows are read when a run starts, through the rows handler (its own ``requires=``
    too). One run per tab at a time: a press while it runs is ignored. Stop ends the run between rows -- the row in
    hand finishes, the rest are Stopped (Continue runs them). The statuses are kept in the server's memory for the
    tab and person, never in the stored state; at most 1,000 rows run at once. With several backend processes, a tab
    that reconnects to another process sees its rows Waiting and no Start while the run goes (the running mark is
    stored with the state): no row runs twice.

    ``rows=`` is the rows handler: its name on the queue's state (``rows="files"``), or another state's
    (``rows=Uploads.files``). ``key=`` the field that tells rows apart (``"id"``). ``workspace=`` pins the area while
    it runs and records the end as an outcome (``ui.outcome(Reader.read_one)``); ``stop_on_leave=``, ``exclusive=``
    and ``on_end=`` are ``@ui.job``'s. The way out: a ``@ui.job`` that loops over the rows itself and keeps their
    statuses in a field, shown by a ``ui.table``.
    """
    from lex.lex_app.reflex.ui import handlers
    from lex.lex_app.reflex.ui import rows as rows_mod

    for name, given in (("latest", latest), ("limit", limit), ("claim", claim), ("confirm", confirm)):
        if given is not None:
            raise TypeError(f"@ui.queue({name}=...): a queue runs one run per tab, its rows one at a time, and takes "
                            f"none of @ui.job's {name}=. Leave it out; to ask before it runs, give its table the "
                            f"question: ui.queue_table(..., confirm=\"Read every file?\").")
    if not isinstance(rows, str) and not rows_mod.is_rows(rows) and \
            getattr(rows, "__ui_kind__", "") != "rows":
        raise TypeError(f"@ui.queue(rows=) takes a @ui.rows handler, or its name on the queue's state: "
                        f"@ui.queue(rows=\"files\"); got {rows!r}")
    if not isinstance(key, str) or not _FIELD.fullmatch(key):
        raise ValueError(f"@ui.queue(key=) names the field that tells rows apart, such as \"id\"; got {key!r}")

    def decorate(fn: Callable[..., Any]) -> Any:
        handlers._check_plain(fn, "queue")
        if inspect.isgeneratorfunction(fn):
            raise TypeError(f"@ui.queue {fn.__qualname__} handles one row and returns its result; it does not yield. "
                            f"Return a sentence, ui.Refuse(...) or None.")
        names = list(inspect.signature(fn).parameters)[1:]
        if len(names) != 1:
            raise TypeError(f"@ui.queue {fn.__qualname__} takes the row, one argument after self: "
                            f"def {fn.__name__}(self, row); got ({', '.join(names)}).")
        first = _DECLARED_IN.setdefault(fn.__qualname__, fn.__module__)
        if first != fn.__module__:
            raise ValueError(f"@ui.queue {fn.__qualname__} is declared in {first} and in {fn.__module__}: a queue's rows "
                             f"are kept by its class and name, so two modules may not both have it. Rename the state "
                             f"class in one of them.")
        options = dict(workspace=workspace, requires=requires, stop_on_leave=stop_on_leave, exclusive=exclusive,
                       on_end=on_end)

        def made(body: Callable[..., Any]) -> Any:
            wrapper = handlers.job(body, **options)
            wrapper.__ui_options__["queue"] = dict(body.__ui_queue__)
            wrapper.__ui_again__ = again
            return wrapper

        def again(copy: Callable[..., Any]) -> Any:
            # A mixin's queue, copied for the state using it: the copy keeps the body's closure, and its mark.
            copy.__ui_queue__ = {"source": rows, "key": key}
            return made(copy)

        return made(_body(fn, rows, key))

    return decorate(fn) if fn is not None else decorate


def is_queue(handler: Any) -> bool:
    """Whether ``handler`` (``State.name``) is a ``@ui.queue``."""
    fn = getattr(handler, "fn", handler)
    return getattr(fn, "__ui_kind__", "") == "job" and "queue" in (getattr(fn, "__ui_options__", None) or {})

