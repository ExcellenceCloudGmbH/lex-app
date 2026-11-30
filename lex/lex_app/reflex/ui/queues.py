"""@ui.queue: one function run for each row of a ``@ui.rows`` source, one row at a time, each row's status kept.

The rows' statuses live in this process's memory, per tab and person (like a ``ui.private`` value): never in a state
Reflex stores. ``ui.queue_table`` (``pages/queueparts.py``) shows them.
"""

from __future__ import annotations

import collections
import dataclasses
import inspect
import re
import threading
from typing import Any, Callable

#: The most rows one queue runs: each row's status reaches the browser, so a longer list is refused in words.
MAX_ROWS = 1000
#: The most (tab, queue) entries kept in this process; the oldest go first.
TABS = 2000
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


#: (tab, queue key) -> its rows; the newest last.
_STORE: "collections.OrderedDict[tuple[str, str], Rows]" = collections.OrderedDict()
_LOCK = threading.Lock()


def clear() -> None:
    """Forget every queue's rows (tests)."""
    with _LOCK:
        _STORE.clear()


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


def put(tab: str, owner: str, qid: str, rows: list, key_field: str) -> Rows:
    """The rows the source gives now, each with the status the last run left it (a new row: waiting)."""
    keys = _keys_of(qid, rows, key_field)
    with _LOCK:
        old = _STORE.get((tab, qid))
        kept = old.status if old is not None and old.owner == owner else {}
        entry = Rows(owner, key_field, {key: dict(row) for key, row in zip(keys, rows)},
                     {key: list(kept.get(key) or ["waiting", ""]) for key in keys},
                     running=bool(old is not None and old.owner == owner and old.running))
        _STORE[(tab, qid)] = entry
        _STORE.move_to_end((tab, qid))
        while len(_STORE) > TABS:
            _STORE.popitem(last=False)
        return entry


def found(tab: str, owner: str, qid: str) -> Rows | None:
    """The queue's rows for this tab and person; ``None`` without them (or kept for another person)."""
    with _LOCK:
        entry = _STORE.get((tab, qid))
        return entry if entry is not None and entry.owner == owner else None


def running(tab: str, owner: str, qid: str) -> bool:
    entry = found(tab, owner, qid)
    return bool(entry and entry.running)


def mark(entry: Rows, key: str, status: str, words: str = "") -> None:
    with _LOCK:
        entry.status[key] = [status, str(words or "")]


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
    """The rows a run takes, by ``only``: ``""`` every row; ``"rest"`` every row not done; ``"row:<key>"`` that failed
    row. Each target is waiting again; the rest keep their status. Refuses a row that cannot be retried."""
    from lex.lex_app.reflex.ui import results

    with _LOCK:
        if only == "":
            chosen = list(entry.rows)
        elif only == "rest":
            chosen = [key for key in entry.rows if entry.status[key][0] != "done"]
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
        return "failed", exc.message
    except Exception as exc:  # noqa: BLE001 - this row failed; the others go on
        return "failed", handlers._classify(qid, exc, user=user).message
    if isinstance(out, results.Refuse):
        return "failed", out.message
    if out is None or isinstance(out, str):
        return "done", out or ""
    raise TypeError(f"{qid} returned {type(out).__name__} for a row; a queue's function returns a sentence (the "
                    f"row's result), ui.Refuse(...) (why it failed) or None.")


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
        entry = put(tab, owner, qid, inv.on_loop(read(inv.live, handler)), key_field)
        chosen = targets(entry, str(only or ""))
        if not chosen:
            return results.toast(results.message("lex.ui.queue.none", "There are no rows to run."))
        total, finished, failed = len(chosen), 0, 0
        entry.running = True
        try:
            yield [results.progress(0, _counted(0, total)), QueueView.load(qid)]
            for key in chosen:
                mark(entry, key, "running")
                yield QueueView.load(qid)
                status, words = _one(fn, self, entry.rows[key], qid, owner)
                mark(entry, key, status, words)
                finished += 1
                failed += status == "failed"
                yield [results.progress(finished / total, _counted(finished, total)), QueueView.load(qid)]
        except handlers.Stopped:
            for key in chosen:
                if entry.status[key][0] in ("waiting", "running"):
                    mark(entry, key, "stopped")
            return results.message("lex.ui.queue.stopped", "Stopped after {done} of {total}.", done=f"{finished:,}",
                                   total=f"{total:,}")
        finally:
            entry.running = False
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
          requires: Any = None, stop_on_leave: bool = False, exclusive: bool = False, on_end: Any = None) -> Any:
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
    tab and person, never in the stored state; at most 1,000 rows run at once.

    ``rows=`` is the rows handler: its name on the queue's state (``rows="files"``), or another state's
    (``rows=Uploads.files``). ``key=`` the field that tells rows apart (``"id"``). ``workspace=`` pins the area while
    it runs and records the end as an outcome (``ui.outcome(Reader.read_one)``); ``stop_on_leave=``, ``exclusive=``
    and ``on_end=`` are ``@ui.job``'s. The way out: a ``@ui.job`` that loops over the rows itself and keeps their
    statuses in a field, shown by a ``ui.table``.
    """
    from lex.lex_app.reflex.ui import handlers
    from lex.lex_app.reflex.ui import rows as rows_mod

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

