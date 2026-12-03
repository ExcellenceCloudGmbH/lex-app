"""``ui.workspace``: a tool's working data, held in this server process for one browser tab and one person.

A workspace is declared once per tool, at module level::

    SYNC = ui.workspace("sync", idle_minutes=30, max_hours=8, max_mb=200)

and reached from any lex.ui handler with ``self.workspace(SYNC)``: an *area*, one per (tab, signed-in person,
workspace). Its values are plain Python, read and written like a dict; they never enter Reflex state, Redis or
a pickle. An area is dropped after its idle time, at its maximum age, when its person signs out, when another
person signs in on the tab, when the process holds too much for its person (``LEX_UI_PRIVATE_MB_PER_USER``,
shared with ``ui.private``), and on ``area.drop()`` -- never while an operation holds a claim on it.
"""

from __future__ import annotations

import collections
import contextlib
import dataclasses
import datetime
import fcntl
import hashlib
import logging
import os
import pathlib
import shutil
import stat
import sys
import tempfile
import threading
import time
import uuid
from typing import Any

from lex.lex_app.reflex.ui import private

logger = logging.getLogger(__name__)

_NOT_IN_A_HANDLER = ("self.workspace(...) belongs in a lex.ui handler (@ui.load, @ui.action, @ui.job, @ui.rows): "
                     "it finds the area of the tab and the person the handler runs for.")


def _now() -> float:
    return time.monotonic()


def _caller_module() -> str:
    frame = sys._getframe(2)
    return str(frame.f_globals.get("__name__", "?"))


@dataclasses.dataclass(frozen=True)
class Workspace:
    """A tool's declared holding area: its name and limits."""

    name: str
    idle_minutes: float
    max_hours: float
    max_mb: float
    module: str


_DECLARED: dict[str, Workspace] = {}


def workspace(name: str, *, idle_minutes: float = 30, max_hours: float = 8, max_mb: float = 200) -> Workspace:
    """Declare a tool's workspace: working data held on the server for one browser tab and one signed-in person.

    Declare it once, at module level, under a name unique in the app; any lex.ui handler reaches its area with
    ``self.workspace(SYNC)``, which works like a dict (``area["plan"] = plan``, ``area.get("plan", [])``) and stages
    files (``area.stage_file(name, data)``, ``area.files``, ``area.file(name)``)::

        SYNC = ui.workspace("sync", idle_minutes=30, max_hours=8, max_mb=200)

        class SyncState(ui.State):
            @ui.action
            def choose(self, plan_id: int):
                self.workspace(SYNC)["plan"] = load_plan(plan_id)

    Use it for data a tool works on during a visit that is too big, too personal or too short-lived for the page's
    state: values stay plain Python in this process's memory, never in Reflex state, Redis or a pickle. An area is
    dropped after ``idle_minutes`` unused, at ``max_hours``, at sign-out, when another person signs in on the tab,
    when the process holds too much for its person (``LEX_UI_PRIVATE_MB_PER_USER``), and on ``area.drop()`` --
    never while a claim holds it. ``max_mb`` bounds its staged files (mebibytes).

    When not to use it: for one value a single page shows, ``ui.private`` is enough; for data that must outlive the
    visit or be seen by others, write a model through ``self.api``. The way out to raw Reflex: ``ui.area_of(SYNC,
    state)`` in a raw handler and ``await ui.area_for_request(SYNC, request)`` in a raw route reach the same area.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"ui.workspace() takes the tool's name first: ui.workspace(\"sync\"); got {name!r}")
    for option, given in (("idle_minutes", idle_minutes), ("max_hours", max_hours), ("max_mb", max_mb)):
        if isinstance(given, bool) or not isinstance(given, (int, float)) or given <= 0:
            raise ValueError(f"ui.workspace({option}=) is a number above 0; got {given!r}")
    module = _caller_module()
    found = _DECLARED.get(name)
    if found is not None and found.module != module:
        raise ValueError(f"ui.workspace({name!r}) is declared twice: in {found.module} and in {module}. "
                         f"A workspace's name is unique in the app; rename one.")
    made = Workspace(name, float(idle_minutes), float(max_hours), float(max_mb), module)
    _DECLARED[name] = made          # the same module declaring it again (a reload) replaces it
    return made


def declared() -> dict[str, Workspace]:
    return dict(_DECLARED)


CHUNK = 1024 * 1024


def _boot() -> str:
    from lex.lex_app.reflex.ui import runs

    return runs.BOOT


def root() -> pathlib.Path:
    """Where staged files go: ``LEX_UI_WORKSPACE_DIR``, else a folder of this user's in the system temp dir.

    It must be a real directory (not a link) owned by the running user, and is made 0700; anything else is
    refused, since a folder someone else made or can reach would expose people's files.
    """
    return _private_dir(_root_path(), parents=True)


def _root_path() -> pathlib.Path:
    given = (os.getenv("LEX_UI_WORKSPACE_DIR") or "").strip()
    return pathlib.Path(given) if given else pathlib.Path(tempfile.gettempdir()) / f"lex-ui-workspace-{os.getuid()}"


def _private_dir(folder: pathlib.Path, *, parents: bool = False) -> pathlib.Path:
    with contextlib.suppress(FileExistsError):
        folder.mkdir(parents=parents, exist_ok=True, mode=0o700)
    found = os.lstat(folder)
    if not stat.S_ISDIR(found.st_mode) or found.st_uid != os.geteuid():
        raise RuntimeError(
            f"lex.ui: {folder} is not a folder of this user's own (it is a link, a file, or belongs to another "
            f"user), so staged files cannot be kept there. Set LEX_UI_WORKSPACE_DIR to a folder you own, or "
            f"remove it.")
    os.chmod(folder, 0o700)
    return folder


#: process folder -> the fd holding its ``.alive`` lock for the life of this process.
_PROCESS_LOCKS: dict[str, int] = {}


def _process_dir() -> pathlib.Path:
    """This process's folder under the root, with its ``.alive`` lock held: other apps' sweeps see it is live."""
    folder = _private_dir(root() / _boot())
    mark = folder / ".alive"
    key = str(folder)
    if key not in _PROCESS_LOCKS or not mark.exists():
        with contextlib.suppress(OSError):
            os.close(_PROCESS_LOCKS.pop(key, -1))
        fd = os.open(mark, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            pass
        _PROCESS_LOCKS[key] = fd
    return folder


@dataclasses.dataclass(frozen=True)
class StagedFile:
    """A file staged in an area: its name, size in bytes, when it was staged (UTC), and its area's id.

    ``stored``: the file's own name in the area when it is not ``name`` -- a form's upload (``ui.field(kind="file")``)
    is kept under a name of lex.ui's, so it never takes, nor replaces, a file the project staged under that name.
    """

    name: str
    size: int
    staged: datetime.datetime
    area: str
    stored: str = ""
    #: The file's SHA-256 (hex), worked out as its bytes arrived: a duplicate by content is one with the same.
    sha256: str = ""

    @property
    def key(self) -> str:
        """The file's name in its area."""
        return self.stored or self.name

    def open(self):
        """Open the file for reading (binary): ``with values["statement"].open() as data: ...``; close it when done.

        Raises ``private.Gone`` once its area or the file has gone -- and, inside a lex.ui handler, when the area is
        another person's: a handle names a file, it never lends it to whoever holds the handle.
        """
        from lex.lex_app.reflex.ui import context

        with _LOCK:
            area = next((one for one in _AREAS.values() if one.ident == self.area and not one.dropped), None)
        if area is None:
            raise private.Gone()
        inv = context.active()
        if inv is not None and area.owner != inv.session.user.id:
            raise private.Gone()
        return area.file(self)

    def read(self) -> bytes:
        """The file's bytes, read whole: for a small file (a large one is read in parts from :meth:`open`)."""
        with self.open() as data:
            return data.read()


def _check_name(name: Any) -> str:
    if not isinstance(name, str) or name in ("", ".", "..") or "/" in name or "\\" in name or "\0" in name:
        raise ValueError(f"a staged file's name is a plain file name, without folders: \"plan.zip\"; got {name!r}")
    return name


def _chunks(data: Any):
    if isinstance(data, (bytes, bytearray, memoryview)):
        yield bytes(data)
    elif hasattr(data, "read"):
        while True:
            part = data.read(CHUNK)
            if not part:
                return
            yield part
    else:
        for part in data:
            if not isinstance(part, (bytes, bytearray, memoryview)):
                raise TypeError("stage_file() takes bytes, a binary file or an iterator of bytes; "
                                f"got a part of type {type(part).__name__}")
            yield bytes(part)


class Area:
    """One (tab, person, workspace)'s values. Read and write it like a dict; each call is atomic."""

    def __init__(self, ws: Workspace, tab: str, owner: str):
        self.ws, self.tab, self.owner = ws, tab, owner
        self.ident = uuid.uuid4().hex
        now = _now()
        self.written = self.used = now
        self.pins = 0
        self.dropping = False        # dropped as soon as nothing pins it
        self.dropped = False
        self._values: dict[str, Any] = {}
        self._sizes: dict[str, int] = {}
        self._files: dict[str, StagedFile] = {}
        self._folder: pathlib.Path | None = None     # set at the first staged file
        #: Job key -> how its latest run ended (``@ui.job(workspace=)``). Short texts: not counted toward ``max_mb``.
        self._endings: dict[str, Ending] = {}
        #: The bytes each file being staged has written so far (``Staging`` -> bytes): they count toward ``max_mb``
        #: while they arrive, so files staged at the same time never take more of the disk than the area may hold.
        self._arriving: dict[Staging, int] = {}

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.tab, self.owner, self.ws.name)

    @property
    def size(self) -> int:
        return sum(self._sizes.values())

    def _live(self) -> None:
        """Raise ``Gone`` if the area was dropped or is past its time; else mark it used. Call under _LOCK."""
        if not self.dropped and not self.pins and _expired(self, _now()):
            _drop_locked(self)
        if self.dropped:
            raise private.Gone()
        self.used = _now()
        if _AREAS.get(self.key) is self:
            _AREAS.move_to_end(self.key)

    def stage_file(self, name: str, data: Any) -> StagedFile:
        """Keep a file in this area: bytes, a binary file (read in chunks) or an iterator of bytes.

        The bytes are written outside the lock, to a part file in the area's 0700 directory, and moved into
        place under it; a file over ``max_mb`` or staged into an area dropped meanwhile leaves nothing behind.
        """
        _check_name(name)
        writing = self.begin(name)
        try:
            for part in _chunks(data):
                writing.write(part)
            return writing.commit()
        finally:
            writing.abort()

    def begin(self, name: str, stored: str = "") -> "Staging":
        """Start staging ``name`` (under ``stored`` in the area when given): the bytes come in parts (lex.ui's use:
        a form's upload arrives in chunks)."""
        _check_name(name)
        if stored:
            _check_name(stored)
        key = stored or name
        with _LOCK:
            self._live()
            if self._folder is None:
                self._folder = _private_dir(_process_dir() / self.ident)
            folder = self._folder
        return Staging(self, name, key, folder)

    def _full(self) -> Exception:
        from lex.lex_app.reflex.ui import results

        return results.Refuse(results.message(
            "lex.ui.workspace.full", "This file would take the working area over its limit of {mb} MB.",
            mb=f"{self.ws.max_mb:g}"))

    def _room(self, key: str, writing: "Staging | None" = None) -> int:
        """Bytes left for the file ``key`` (it replaces one of that name), besides what the other files being staged
        (all but ``writing``) have written so far. Call under _LOCK.

        ``max_mb`` counts mebibytes here (1,048,576 bytes); a form's file field's ``max_mb`` counts megabytes."""
        limit = int(self.ws.max_mb * 1024 * 1024)
        arriving = sum(size for other, size in self._arriving.items() if other is not writing)
        return limit - sum(f.size for n, f in self._files.items() if n != key) - arriving

    @property
    def files(self) -> list[StagedFile]:
        """The files staged in this area, in the order they were staged."""
        with _LOCK:
            self._live()
            return list(self._files.values())

    def _name_of(self, handle_or_name: Any) -> str:
        if isinstance(handle_or_name, StagedFile):
            if handle_or_name.area != self.ident:
                raise private.Gone()
            name = handle_or_name.key
        else:
            name = _check_name(handle_or_name)
        if name not in self._files:
            raise private.Gone()
        return name

    def path_of(self, handle_or_name: Any) -> pathlib.Path:
        """Where a staged file is on disk (lex.ui's own use: the download route)."""
        with _LOCK:
            self._live()
            return self._folder / self._name_of(handle_or_name)

    def file(self, handle_or_name: Any):
        """Open a staged file for reading (binary); close it when done."""
        try:
            return open(self.path_of(handle_or_name), "rb")
        except FileNotFoundError:
            raise private.Gone() from None

    def remove_file(self, handle_or_name: Any) -> None:
        """Delete one staged file now."""
        with _LOCK:
            self._live()
            name = self._name_of(handle_or_name)
            self._files.pop(name, None)
            (self._folder / name).unlink(missing_ok=True)

    def __getitem__(self, name: str) -> Any:
        with _LOCK:
            self._live()
            if name not in self._values:
                raise private.Gone()
            return self._values[name]

    def get(self, name: str, default: Any = None) -> Any:
        with _LOCK:
            self._live()
            return self._values.get(name, default)

    def __contains__(self, name: str) -> bool:
        with _LOCK:
            self._live()
            return name in self._values

    def __setitem__(self, name: str, value: Any) -> None:
        size = private._size(value)
        with private._LOCK, _LOCK:
            self._live()
            make_room(self.owner, size - self._sizes.get(name, 0), keep=self, whole=size)
            self._values[name] = value
            self._sizes[name] = size

    def __delitem__(self, name: str) -> None:
        with _LOCK:
            self._live()
            self._values.pop(name, None)
            self._sizes.pop(name, None)

    def clear(self) -> None:
        with _LOCK:
            self._live()
            self._values.clear()
            self._sizes.clear()

    def drop(self) -> None:
        """Drop the area now (the tool is finished with it); when an operation holds a claim, as it ends."""
        with _LOCK:
            _drop_locked(self)

    def pin(self) -> None:
        with _LOCK:
            if self.dropped:
                raise private.Gone()
            self.pins += 1

    def unpin(self) -> None:
        with _LOCK:
            self.pins = max(0, self.pins - 1)
            if not self.pins and self.dropping:
                _drop_locked(self)

    @contextlib.contextmanager
    def claim(self, name: str, *, wait: float = 0, scope: str = "tab"):
        """Hold ``name`` in this area (``scope="user"``: across the person's tabs) while the block runs.

        Waits up to ``wait`` seconds for another operation to release it, then refuses in plain words. The
        operation holding it may claim it again. The area is not dropped while a claim holds it.
        """
        from lex.lex_app.reflex.ui import context, results

        inv = context.active()
        if inv is None:
            raise RuntimeError(_NOT_IN_A_HANDLER)
        holder = inv.operation if inv.operation is not None else inv
        deadline = time.monotonic() + max(0.0, float(wait))
        # _CLAIMED.wait() gives _LOCK up while it waits; no other hold of _LOCK may surround this block
        with _CLAIMED:
            while True:
                taken, other = try_take(self, name, holder, scope)
                if taken:
                    break
                left = deadline - time.monotonic()
                if left <= 0:
                    raise results.Refuse(busy_message(other, tab=self.tab))
                _CLAIMED.wait(left)
        try:
            yield self
        finally:
            release(self, name, holder, scope)


class Staging:
    """One file being staged in parts: :meth:`write` each part, then :meth:`commit`; :meth:`abort` leaves nothing.

    The bytes go to a part file in the area's directory outside the lock; past the area's room the write is
    refused (``ui.Refuse``) and the part file removed. Each part is counted toward the room under the lock before it
    is written, with what the area's other files being staged have written so far: files dropped at the same time
    never take more of the disk than ``max_mb`` (the one that would is refused). Committed, the file takes its place
    under the lock.
    """

    def __init__(self, area: Area, name: str, key: str, folder: pathlib.Path):
        self.area, self.name, self.key, self.folder = area, name, key, folder
        self.partial = folder / f".{uuid.uuid4().hex}.part"
        self.written = 0
        self._hash = hashlib.sha256()           # worked out as the parts arrive: the file is never read again for it
        try:
            self._out = os.fdopen(os.open(self.partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb")
        except FileNotFoundError:
            with _LOCK:
                area._live()            # the directory went with a dropped area: refuse as gone
            raise

    def write(self, part: bytes) -> None:
        with _LOCK:
            if self.written + len(part) > self.area._room(self.key, self):
                self.written += len(part)
                raise self.area._full()
            self.written += len(part)
            self.area._arriving[self] = self.written     # counted before it reaches the disk
        self._out.write(part)
        self._hash.update(part)

    def commit(self) -> StagedFile:
        self._out.close()
        with _LOCK:
            self.area._arriving.pop(self, None)
            self.area._live()
            if self.written > self.area._room(self.key):
                raise self.area._full()    # another write took the room meanwhile
            os.replace(self.partial, self.folder / self.key)
            handle = StagedFile(self.name, self.written, datetime.datetime.now(datetime.timezone.utc),
                                self.area.ident, "" if self.key == self.name else self.key, self._hash.hexdigest())
            self.area._files[self.key] = handle
            return handle

    def abort(self) -> None:
        """Close and remove the part file (nothing once committed); then its bytes no longer count toward the room."""
        with contextlib.suppress(Exception):
            self._out.close()
        with contextlib.suppress(OSError):
            self.partial.unlink()
        with _LOCK:
            self.area._arriving.pop(self, None)


_AREAS: "collections.OrderedDict[tuple[str, str, str], Area]" = collections.OrderedDict()
#: Taken after ``private._LOCK`` when both are needed, never before it.
_LOCK = threading.RLock()


def _expired(area: Area, now: float) -> bool:
    return now - area.used > area.ws.idle_minutes * 60 or now - area.written > area.ws.max_hours * 3600


def _drop_locked(area: Area) -> None:
    if area.dropped:
        return
    if area.pins:
        area.dropping = True
        return
    area.dropped = True
    area._values.clear()
    area._sizes.clear()
    area._endings.clear()
    if _AREAS.get(area.key) is area:
        del _AREAS[area.key]
    for hook in _ON_DROP:
        hook(area)


#: Called with each area as it is dropped (staged files and download links). They run under ``_LOCK`` and
#: possibly ``private._LOCK``: quick, and never taking ``private._LOCK``.
_ON_DROP: list = []


def _delete_folder(folder: pathlib.Path) -> None:
    try:
        shutil.rmtree(folder)
    except FileNotFoundError:
        pass
    except Exception:  # noqa: BLE001 - left for the sweep of a later start; the area is gone either way
        logger.warning("lex.ui: could not delete the staged files in %s", folder, exc_info=True)


def _delete_files(area: Area) -> None:
    """The dropped area's folder leaves its place at once (a rename, under the lock), and is deleted on a thread of
    its own: a large staged archive never holds up the other areas' work, nor the event loop a sweep runs on."""
    area._files.clear()
    folder = area._folder               # the folder this area made, never one worked out again now
    if folder is None:
        return
    leaving = folder.with_name(f".{folder.name}.{uuid.uuid4().hex[:8]}.deleting")
    try:
        os.rename(folder, leaving)
    except FileNotFoundError:
        return
    except Exception:  # noqa: BLE001 - a drop must finish: deleted where it is, still off the lock
        logger.warning("lex.ui: could not move the staged files in %s aside", folder, exc_info=True)
        leaving = folder
    threading.Thread(target=_delete_folder, args=(leaving,), name="lex-ui-workspace-delete", daemon=True).start()


_ON_DROP.append(_delete_files)


@dataclasses.dataclass(frozen=True)
class Ending:
    """How a job's latest run ended: ``status`` is done, failed, stopped or interrupted; ``ended`` is UTC."""

    status: str
    message: str
    reference: str
    ended: datetime.datetime
    #: What the run's ``ui.results`` said of each item: ``({"label", "tone", "text"}, ...)``; ``()`` without it.
    items: tuple = ()
    #: The file a job a ``ui.export`` prepares staged (``ui.download(file=)``): offered by the card; ``None`` without.
    file: Any = None
    #: ``ui.export(record=)``: the record the run was for (the page parameter's value at its start); ``None`` unbound.
    record: str | None = None

    def as_dict(self) -> dict:
        """The ending as ``on_end`` and the page get it: ``ended`` in ISO 8601, UTC; ``items`` when the run returned
        ``ui.results``; ``file`` (its name and size) when it prepared a file for a ``ui.export``."""
        shown: dict = {"status": self.status, "message": self.message, "reference": self.reference,
                       "ended": self.ended.isoformat()}
        if self.items:
            shown["items"] = [dict(one) for one in self.items]
        if self.file is not None:
            shown["file"] = {"name": self.file.name, "size": int(self.file.size)}
        return shown


def still_staged(area: "Area | None", handle: Any) -> bool:
    """Whether ``handle`` (a ``StagedFile``) is still in ``area``: neither removed nor gone with the area."""
    if area is None or handle is None:
        return False
    with _LOCK:
        return not area.dropped and area.ident == handle.area and handle.key in area._files


def record_ending(area: Area, job_key: str, ending: Ending) -> None:
    """Keep ``ending`` as the latest of ``job_key`` in ``area`` (nothing once the area is dropped)."""
    with _LOCK:
        if not area.dropped:
            area._endings[job_key] = ending


def ending_of(area: Area | None, job_key: str) -> Ending | None:
    """The latest ending of ``job_key`` in ``area``; ``None`` without one, or without the area."""
    if area is None:
        return None
    with _LOCK:
        return None if area.dropped else area._endings.get(job_key)


def drop_ending(area: Area | None, job_key: str, ending: Ending) -> None:
    """Forget ``ending`` as the latest of ``job_key`` in ``area`` -- and remove the file it holds -- unless a newer
    one took its place meanwhile (``ui.export(record=)``: the card opened on another record)."""
    if area is None:
        return
    with _LOCK:
        if area.dropped or area._endings.get(job_key) is not ending:
            return
        del area._endings[job_key]
        if ending.file is not None and still_staged(area, ending.file):
            area.remove_file(ending.file)


def reach_for(ws: Workspace, *, tab: str, owner: str) -> Area:
    """The area of ``tab`` and ``owner`` in ``ws``, made when there is none. Another person's areas on the tab go."""
    with _LOCK:
        for key, other in list(_AREAS.items()):
            if key[0] == tab and key[1] != owner:
                _drop_locked(other)
        area = _AREAS.get((tab, owner, ws.name))
        if area is not None and not area.pins and _expired(area, _now()):
            _drop_locked(area)
            area = None
        # a dropping area (pinned, its drop waiting) is doomed: it stays with its pin, a fresh one takes its key
        if area is None or area.dropped or area.dropping:
            area = _AREAS[(tab, owner, ws.name)] = Area(ws, tab, owner)
        area.used = _now()
        _AREAS.move_to_end(area.key)
        return area


def reach(ws: Workspace) -> Area:
    """``self.workspace(ws)``: the area of the running handler's tab and person."""
    from lex.lex_app.reflex.ui import context

    inv = context.active()
    if inv is None:
        raise RuntimeError(_NOT_IN_A_HANDLER)
    if not isinstance(ws, Workspace):
        raise TypeError(f"self.workspace() takes a ui.workspace declared at module level; got {ws!r}")
    pinned = inv.areas.get(ws.name)
    if pinned is not None and not pinned.dropped:
        # a job's own area, even once a sign-out marked it dropping: what the job reads and writes stays there
        return pinned
    return reach_for(ws, tab=inv.session.tab, owner=inv.session.user.id)


def _nobody() -> Exception:
    from lex.lex_app.reflex.ui import results

    return results.Refuse(results.message("lex.ui.workspace.nobody",
                                          "Nobody is signed in on this tab. Sign in again to continue."))


def area_of(ws: Workspace, state: Any) -> Area:
    """The area of ``ws`` for a raw Reflex state's tab and signed-in person: what ``self.workspace(ws)`` is in a
    lex.ui handler, for a raw ``@rx.event`` handler (or a ``@ui.custom`` one)::

        @rx.event
        def pick(self, folder: str):
            area = ui.area_of(SYNC, self)
            area["folder"] = folder

    The tab is the state's (Reflex's client token) and the person the one lex-app signed in on it -- both the
    server's, never a value the browser names. Nobody signed in: ``ui.Refuse``. Made when there is none, under the
    workspace's rules (idle time, maximum age, size); another person's areas on the tab go, as for a handler.
    """
    from lex.lex_app.reflex.ui import context

    if not isinstance(ws, Workspace):
        raise TypeError(f"ui.area_of() takes a ui.workspace declared at module level, then the state: "
                        f"ui.area_of(SYNC, self); got {ws!r}")
    if context.active() is not None:          # inside a lex.ui handler: its tab and person's (a job's pinned) area
        return reach(ws)
    target = _raw(state)
    try:
        tab = str(target.router.session.client_token or "")
    except Exception:  # noqa: BLE001 - a state without router data comes from no tab
        tab = ""
    owner = context.user_id_of(target)
    if not tab or not owner:
        raise _nobody()
    return reach_for(ws, tab=tab, owner=owner)


def _raw(state: Any) -> Any:
    return getattr(state, "__wrapped__", state)


#: The header RFDS's server-side grids send the tab's token in (``rfds.grids.routes.TOKEN_HEADER``), and the query
#: parameter a page may pass it in instead.
TAB_HEADER = "X-Reflex-Client-Token"
TAB_PARAM = "lex_tab"


async def area_for_request(ws: Workspace, request: Any, *, _principal: Any = None) -> Area | None:
    """The area of ``ws`` for a request to a raw route of the backend -- an RFDS grid's block route, an API route the
    page calls -- or ``None``::

        async def folder_rows(request, token):
            area = await ui.area_for_request(SYNC, request)
            return list(area.get("rows", [])) if area is not None else []

    The person is the one lex-app's session cookie signs in (as a staged file's download checks it), the tab the
    one the page names: the ``X-Reflex-Client-Token`` header RFDS's grids send, or ``?lex_tab=``. The tab only
    chooses among that person's own areas: a tab named by anyone else reaches nothing of theirs. Only an area that
    exists is returned (a request never makes one); nobody signed in, no tab, or no area: ``None`` -- the same for
    each, so a request learns nothing.
    """
    from lex.lex_app.reflex import session

    if not isinstance(ws, Workspace):
        raise TypeError(f"ui.area_for_request() takes a ui.workspace declared at module level, then the request; "
                        f"got {ws!r}")
    try:
        who = str(await (_principal or session._request_principal)(request) or "")
    except Exception:  # noqa: BLE001 - nobody known
        return None
    headers = getattr(request, "headers", {}) or {}
    tab = str(headers.get(TAB_HEADER) or getattr(request, "query_params", {}).get(TAB_PARAM) or "")[:200]
    if not who or not tab:
        return None
    with _LOCK:
        area = _AREAS.get((tab, who, ws.name))
        if area is None or area.dropped:
            return None
        if not area.pins and _expired(area, _now()):
            _drop_locked(area)
            return None
        area.used = _now()
        _AREAS.move_to_end(area.key)
        return area


def find(ws_name: str, *, tab: str, owner: str) -> Area | None:
    with _LOCK:
        area = _AREAS.get((tab, owner, ws_name))
        return area if area is not None and not area.dropped else None


def _over_budget(size: float, room: float) -> ValueError:
    return ValueError(
        f"about {size / 1048576:.1f} MB is more than one user may keep in this process "
        f"({room / 1048576:g} MB, the setting LEX_UI_PRIVATE_MB_PER_USER). Keep less, or raise "
        f"LEX_UI_PRIVATE_MB_PER_USER.")


def make_room(owner: str, size: int, *, keep: Any = None, whole: int | None = None) -> None:
    """Make room for ``size`` more bytes of ``owner``'s values; call holding ``private._LOCK`` and ``_LOCK``.

    The person's ``ui.private`` values and unpinned areas count together; the least recently used go first
    (never ``keep``). ``whole`` is the full size of the value being written (``size`` is the growth, when it
    replaces one): a value larger than the budget alone is refused, and so is a write that would still not
    fit once everything evictable is gone -- then nothing is evicted and nothing written (``ValueError``).
    """
    room = private.per_user()
    if (size if whole is None else whole) > room:
        raise _over_budget(size if whole is None else whole, room)
    held: list[tuple[float, int, Any]] = []
    for name, entry in private._STORE.items():
        if entry.owner == owner and entry is not keep:
            held.append((entry.used, entry.size, ("private", name)))
    pinned = 0
    for area in _AREAS.values():
        if area.owner == owner and area is not keep:
            if area.pins:
                pinned += area.size
            else:
                held.append((area.used, area.size, area))
    kept = keep.size if isinstance(keep, Area) else 0
    if kept + pinned + size > room:
        raise _over_budget(kept + pinned + size, room)
    total = sum(item[1] for item in held) + kept + pinned
    for _, used_size, what in sorted(held, key=lambda item: item[0]):
        if total + size <= room:
            break
        if isinstance(what, Area):
            _drop_locked(what)
        else:
            private._STORE.pop(what[1], None)
        total -= used_size


def sweep() -> int:
    """Drop every unpinned area past its idle time or age (the lex.ui clock); returns how many."""
    now, gone = _now(), 0
    with _LOCK:
        for area in list(_AREAS.values()):
            if (area.dropping or _expired(area, now)) and not area.pins:
                _drop_locked(area)
                gone += 1
    return gone


def forget(owner: str) -> int:
    """``owner`` signed out: drop their areas (a pinned one as soon as it is released); returns how many."""
    if not owner:
        return 0
    with _LOCK:
        mine = [area for area in _AREAS.values() if area.owner == owner]
        for area in mine:
            _drop_locked(area)
    return len(mine)


def forget_tab(tab: str) -> int:
    """Another person signed in on ``tab``: drop its areas (a pinned one as soon as it is released); returns how many."""
    if not tab:
        return 0
    with _LOCK:
        mine = [area for area in _AREAS.values() if area.tab == tab]
        for area in mine:
            _drop_locked(area)
    return len(mine)


def clear() -> None:
    """Forget every area and claim (tests)."""
    with _LOCK:
        _CLAIMS.clear()
        for area in list(_AREAS.values()):
            area.pins = 0
            _drop_locked(area)
        _AREAS.clear()


@dataclasses.dataclass(eq=False)
class Operation:
    """Who holds a claim: one run of a handler. ``label`` names it in refusals (a job's button words)."""

    label: str = ""
    tab: str = ""


#: (scope key, claim name) -> [holder, depth, area]. Scope key: the area's key ("tab") or (owner, workspace) ("user").
_CLAIMS: dict[tuple, list] = {}
_CLAIMED = threading.Condition(_LOCK)


def _scope_key(area: Area, scope: str) -> tuple:
    if scope == "tab":
        return ("tab", *area.key)
    if scope == "user":
        return ("user", area.owner, area.ws.name)
    raise ValueError(f"a claim's scope is \"tab\" or \"user\"; got {scope!r}")


def try_take(area: Area, name: str, holder: Any, scope: str = "tab") -> tuple[bool, Any]:
    """Take ``name`` for ``holder`` at once, or say who holds it. Re-entrant for the same holder."""
    with _LOCK:
        if area.dropped:
            raise private.Gone()
        slot = (_scope_key(area, scope), name)
        held = _CLAIMS.get(slot)
        if held is not None and held[0] is not holder:
            return False, held[0]
        if held is None:
            # a new claim never revives an area that is doomed (dropping) or past its time
            if area.dropping or (not area.pins and _expired(area, _now())):
                _drop_locked(area)
                raise private.Gone()
            _CLAIMS[slot] = [holder, 1, area]
            area.pins += 1
        else:
            held[1] += 1
        return True, None


def release(area: Area, name: str, holder: Any, scope: str = "tab") -> None:
    """Give ``name`` back; the last release of a re-entered claim frees it and unpins the area that holds it."""
    with _LOCK:
        slot = (_scope_key(area, scope), name)
        held = _CLAIMS.get(slot)
        if held is None or held[0] is not holder:
            return
        held[1] -= 1
        if held[1] <= 0:
            del _CLAIMS[slot]
            pinned = held[2]
            pinned.pins = max(0, pinned.pins - 1)
            if not pinned.pins and pinned.dropping:
                _drop_locked(pinned)
        _CLAIMED.notify_all()


def busy_message(holder: Any, *, tab: str) -> str:
    """The refusal for a claim ``holder`` has: named after its job when it has a label, in this tab or another."""
    from lex.lex_app.reflex.ui import results

    holder_tab = getattr(holder, "tab", None)
    if holder_tab is None:
        holder_tab = getattr(getattr(holder, "session", None), "tab", tab)
    here = holder_tab == tab
    label = getattr(holder, "label", "")
    if label:
        return results.message("lex.ui.job.busy.tab" if here else "lex.ui.job.busy.user",
                               "{name} is running. Try again when it has finished." if here else
                               "{name} is running in another of your tabs. Try again when it has finished.",
                               name=label)
    return results.message("lex.ui.workspace.busy.tab" if here else "lex.ui.workspace.busy.user",
                           "Another operation is running. Try again when it has finished." if here else
                           "Another operation is running in another of your tabs. Try again when it has finished.")


def _hold_if_unlocked(mark: pathlib.Path):
    """``False`` without a lock file; ``None`` when a running process holds it; else an fd holding it."""
    try:
        fd = os.open(mark, os.O_RDWR)
    except FileNotFoundError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    return fd


async def sweep_dirs(alive: Any = None) -> int:
    """Remove the staged files of backend processes that are no longer running; returns how many directories.

    A directory younger than the heartbeat's lifetime is left: its process may not have beaten yet. It runs at
    start-up and again every :data:`runs.SWEEP_DIRS_SECONDS` from the heartbeat, so the folder of a process that
    ended just before this one started is swept once it is old enough, not only at the next start.
    """
    import asyncio

    from lex.lex_app.reflex.ui import runs

    if not _DECLARED:
        return 0
    check = alive or runs.alive
    removed = 0
    try:
        base = _root_path()         # never made by a sweep: no staged file, nothing to sweep
        found = os.lstat(base)
        if not stat.S_ISDIR(found.st_mode) or found.st_uid != os.geteuid():
            return 0
        folders = [one for one in base.iterdir() if one.is_dir() and not one.is_symlink()]
    except OSError:
        return 0
    for folder in folders:
        if folder.name == runs.BOOT:
            continue
        try:
            if time.time() - folder.stat().st_mtime < runs.HEARTBEAT_TTL_SECONDS:
                continue
            held = _hold_if_unlocked(folder / ".alive")
            if held is None:
                continue            # a process holds its lock: it runs, whatever Redis says
            try:
                # no lock file: an older process, or another kind: ask the heartbeat
                if held is False and await check(folder.name):
                    continue
                # on a thread: a large staged archive never holds up the event loop the sweep runs on
                await asyncio.to_thread(shutil.rmtree, folder, ignore_errors=True)
                removed += 1
            finally:
                if held:
                    os.close(held)
        except Exception:  # noqa: BLE001 - unknown: leave it for the next start
            continue
    return removed


def warn_if_many_processes(workers: Any = None) -> bool:
    """Log one warning when Reflex runs several backend processes and the app keeps something in one process's memory:
    a workspace's areas, a queue's rows, the one-time keys of a review, a dialog or a confirmation."""
    from lex.lex_app.reflex.ui import handlers, queues, review

    held = [what for what, declared in (
        ("ui.workspace areas (a reload that reaches another process finds its area gone, and a staged file's "
         "download there is not found)", bool(_DECLARED)),
        ("a @ui.queue's rows (another process shows them Waiting and offers no Start while the run goes; the "
         "statuses show again once the run has ended and the page is opened again)", bool(queues._DECLARED_IN)),
        ("the one-time keys of reviews, dialogs and confirmations (one sent to another process is no longer "
         "current: the person opens it again)", bool(handlers._REVIEWED or review._GUARDED)),
    ) if declared]
    if not held:
        return False
    try:
        if workers is None:
            from reflex.utils.processes import get_num_workers as workers
        count = int(workers())
    except (Exception, SystemExit):  # get_num_workers exits when Redis cannot be reached
        return False
    if count <= 1:
        return False
    logger.warning(
        "lex.ui: %s backend processes run this app, and lex.ui keeps these in one process's memory: %s. Stop cannot "
        "reach a job running in another process. Route a tab to one process, or run one backend process, where that "
        "matters.", count, "; ".join(held))
    return True


# -- download links: a staged file reaches its area's person only --------------------------------

FILES_PREFIX = "/_lex/ui/files/"
LINK_SECONDS = 15 * 60


@dataclasses.dataclass(frozen=True)
class _Link:
    area: Area
    name: str               # the file's name in the area
    expires: float
    shown: str = ""         # the name the person gets, when it is not ``name``


_LINKS: dict[str, _Link] = {}


def issue_link(handle: StagedFile) -> str:
    """A link to a staged file, valid for :data:`LINK_SECONDS` or until its area is dropped: the route's path."""
    import secrets

    with _LOCK:
        area = next((one for one in _AREAS.values() if one.ident == handle.area and not one.dropped), None)
        if area is None or handle.key not in area._files:
            raise private.Gone()
        now = _now()
        for ident, link in list(_LINKS.items()):
            if link.expires < now or link.area.dropped:
                del _LINKS[ident]
        ident = secrets.token_urlsafe(32)
        _LINKS[ident] = _Link(area, handle.key, now + LINK_SECONDS, handle.name)
        return FILES_PREFIX + ident


def _forget_links(area: Area) -> None:
    for ident, link in list(_LINKS.items()):
        if link.area is area:
            del _LINKS[ident]


_ON_DROP.append(_forget_links)


async def serve(scope: Any, principal: Any = None) -> Any:
    """``GET /_lex/ui/files/<id>``: the file, streamed, to its area's person only.

    Everything else -- an unknown id, an expired link, a dropped area, another person, nobody signed in, a
    removed file -- is the same 404 with an empty body, so nobody learns whether a file exists.
    """
    import hmac

    from starlette.requests import Request
    from starlette.responses import Response

    from lex.lex_app.reflex import session

    def missing() -> Any:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})

    ident = str(scope.get("path") or "")[len(FILES_PREFIX):]
    with _LOCK:
        link = _LINKS.get(ident)
        if link is None or link.expires < _now() or link.area.dropped:
            return missing()
        area, name, shown = link.area, link.name, link.shown or link.name
    try:
        who = await (principal or session._request_principal)(Request(scope))
    except Exception:  # noqa: BLE001 - nobody known
        return missing()
    if not who or not hmac.compare_digest(str(who).encode(), str(area.owner).encode()):
        return missing()
    try:
        path = area.path_of(name)                    # from the area, never from the request
        if not stat.S_ISREG(os.lstat(path).st_mode):  # a regular file, not a link planted in its place
            return missing()
    except (private.Gone, OSError):
        return missing()
    return _staged_response(path, filename=shown, content_disposition_type="attachment",
                            headers={"Cache-Control": "no-store"})


# -- previews: a staged PDF or image shown inline, to its area's person only --------------------------

PREVIEW_PREFIX = "/_lex/ui/preview/"
#: What a preview shows inline, by the file's ending: a PDF and images a browser draws without running anything.
#: Anything else (an SVG, HTML, a spreadsheet) is never shown inline: the preview route answers 404.
PREVIEWED = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
             ".gif": "image/gif", ".webp": "image/webp"}


def previewed(name: str) -> str:
    """The media type a preview of ``name`` is shown as; ``""`` when it is not shown inline."""
    return PREVIEWED.get(pathlib.PurePath(str(name)).suffix.lower(), "")


async def serve_preview(scope: Any, principal: Any = None) -> Any:
    """``GET /_lex/ui/preview/<area>/<file>``: a staged PDF or image, inline, to its area's person only.

    The address names the area's id and the file's name in it (both lex.ui's, never guessed): ``ui.preview`` draws
    it from the staged file's handle. Everything else -- an unknown or dropped area, another person, nobody signed
    in, a removed file, a kind not shown inline -- is the same 404 with an empty body. An image is sandboxed
    (``Content-Security-Policy: sandbox``); a PDF is not (the browser's viewer does not open in a sandbox): its type
    is the server's and ``nosniff`` keeps the browser from taking it for anything else.
    """
    import hmac

    from starlette.requests import Request
    from starlette.responses import Response

    from lex.lex_app.reflex import session

    def missing() -> Any:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})

    ident, _, key = str(scope.get("path") or "")[len(PREVIEW_PREFIX):].partition("/")
    with _LOCK:
        area = next((one for one in _AREAS.values() if one.ident == ident and not one.dropped), None)
        handle = area._files.get(key) if area is not None and key else None
    if handle is None or not previewed(handle.name):
        return missing()
    try:
        who = await (principal or session._request_principal)(Request(scope))
    except Exception:  # noqa: BLE001 - nobody known
        return missing()
    if not who or not hmac.compare_digest(str(who).encode(), str(area.owner).encode()):
        return missing()
    try:
        path = area.path_of(handle)
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return missing()
    except (private.Gone, OSError):
        return missing()
    headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    if previewed(handle.name).startswith("image/"):      # a PDF's viewer does not run sandboxed; an image does
        headers["Content-Security-Policy"] = "sandbox"
    return _staged_response(path, filename=handle.name, media_type=previewed(handle.name),
                            content_disposition_type="inline", headers=headers)


_STAGED_RESPONSE: list = []


def _staged_response(path: pathlib.Path, **options: Any) -> Any:
    """Starlette's ``FileResponse`` for a staged file, which answers the same empty 404 when the file goes between
    the route's checks and the answer (removed, or its area dropped) -- never a server error."""
    if not _STAGED_RESPONSE:
        from starlette.responses import FileResponse, Response

        class StagedFileResponse(FileResponse):
            async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
                started = False

                async def sending(message: Any) -> None:
                    nonlocal started
                    if message.get("type") == "http.response.start":
                        started = True
                    await send(message)

                try:
                    await super().__call__(scope, receive, sending)
                except (RuntimeError, OSError):
                    if started:                     # the file went while it was sent: the connection ends
                        raise
                    await Response(status_code=404, headers={"Cache-Control": "no-store"})(scope, receive, send)

        _STAGED_RESPONSE.append(StagedFileResponse)
    return _STAGED_RESPONSE[0](path, **options)
