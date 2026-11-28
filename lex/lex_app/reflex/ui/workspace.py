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
import sys
import threading
import time
import uuid
from typing import Any

from lex.lex_app.reflex.ui import private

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
    """Declare a tool's workspace, once, at module level. See the module docstring."""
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
    if _AREAS.get(area.key) is area:
        del _AREAS[area.key]
    for hook in _ON_DROP:
        hook(area)


#: Called with each area as it is dropped (staged files and download links, Tasks 4-5).
_ON_DROP: list = []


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
    return reach_for(ws, tab=inv.session.tab, owner=inv.session.user.id)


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
                               "{name} is running in this tab. Try again when it has finished." if here else
                               "{name} is running in another of your tabs. Try again when it has finished.",
                               name=label)
    return results.message("lex.ui.workspace.busy.tab" if here else "lex.ui.workspace.busy.user",
                           "Another operation is running in this tab. Try again when it has finished." if here else
                           "Another operation is running in another of your tabs. Try again when it has finished.")
