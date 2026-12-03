"""A form's file fields on the server (``ui.field(kind="file")``): what each takes, an upload staged into its area,
the files it holds until the form is sent.

The browser sends a dropped file in chunks (Reflex's chunked upload, :meth:`State.ui_upload`, a background event):
the chunks are written straight into a ``ui.workspace`` area of the tab and the signed-in person -- the form's
``workspace=``, else lex.ui's own area for forms -- never into Reflex's upload folder, which Reflex serves to anyone.
Each file is checked as it arrives (its ending, its size, the field's ``check(name, head)`` on its first bytes) and
the drop is refused as a whole at the first problem, in words at the field.

The files a field holds are kept in this process's memory, by area and field, never in the state: the browser gets
their names and sizes (``ui_uploads``, data, never stored). An upload belongs to the visit it was dropped in: one that
ends after the page was left or opened again leaves nothing behind. A new visit drops the files a field still holds;
a successful submit empties the field (in lex.ui's own area it also deletes what the handler received, once it has
finished); a refused submit leaves them, so the person can send the form again.
"""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import math
import mimetypes
import pathlib
import uuid
from typing import Any, Callable

from lex.lex_app.reflex.ui import results, workspace

logger = logging.getLogger(__name__)

#: How many bytes of a file ``check(name, head)`` reads: enough for a file's signature (a PDF's ``%PDF-``).
HEAD_BYTES = 8192
#: A file field's size limit when ``max_mb=`` is not given, in MB (1,000,000 bytes, as RFDS's hint counts).
DEFAULT_MB = 10
#: The workspace a form's files go to when the form has no ``workspace=``: one area per tab and person.
FORMS = "lex.ui.forms"
#: The prefix of the name an upload is kept under in its area: never a name the project stages under.
STORED = "lex-upload-"


@dataclasses.dataclass(frozen=True)
class FileField:
    """One file field as the server checks it."""

    ident: str                  # "<the handler's module-qualified id>|<the field's key>": what the browser names
    invalid: str                # its key in ``ui_invalid``: "<handler key>|<field key>"
    accept: tuple               # the endings it takes, lower case, with their dot: (".pdf",)
    max_bytes: int
    max_files: int
    #: The project's check; compared by its name (``check_name``): the same function written again -- a module
    #: reloaded, a page built twice -- is the same field.
    check: Callable[[str, bytes], Any] | None = dataclasses.field(default=None, compare=False)
    space: str = ""             # the name of the workspace its files go to
    check_name: str = ""        # the check's module-qualified name
    requires: Any = None        # the receiving handler's requires= (normalised): asked before a drop is read

    #: ``check_file=``: ``fn(file, held)`` once a whole file arrived (G62); compared by its name, as ``check``.
    check_file: Callable[[Any, list], Any] | None = dataclasses.field(default=None, compare=False)
    check_file_name: str = ""
    #: ``max_mb=State.limit_mb`` (G61): (the state's full name, its field) the limit is read from on the server, when
    #: a drop starts and when the form is sent; ``max_bytes`` is then the ceiling (:data:`FOLLOWING_MB`).
    limit: tuple = ()
    #: ``one_by_one=True`` (G63): each file of a drop is the field's as soon as it has arrived, not the drop as a whole.
    one_by_one: bool = False

    def __post_init__(self) -> None:
        for fn, name in ((self.check, "check_name"), (self.check_file, "check_file_name")):
            if fn is not None and not getattr(self, name):
                object.__setattr__(self, name, f"{getattr(fn, '__module__', '')}."
                                               f"{getattr(fn, '__qualname__', repr(fn))}")


#: The most a file field whose limit follows a state value takes, in MB: the ceiling its drop zone and its area are
#: sized for; the state's value is read below it.
FOLLOWING_MB = 200


async def limit_of(state: Any, field: FileField) -> int:
    """The largest file ``field`` takes now, in bytes: its fixed ``max_mb=``, or the state value it follows (read on
    the server; a value that is no positive number takes nothing), never above the ceiling. Hold the tab's lock."""
    if not field.limit:
        return field.max_bytes
    import reflex as rx

    owner_name, name = field.limit
    target = getattr(state, "__wrapped__", state)
    owner = state if type(target).get_full_name() == owner_name else \
        await state.get_state(rx.State.get_class_substate(owner_name))
    return bytes_within(getattr(owner, name, None), field.max_bytes)


def too_large(name: str, limit: int) -> str:
    """The refusal of a file over ``limit`` bytes: its size limit in MB, or -- a limit of nothing -- that no file is
    taken now."""
    if limit <= 0:
        return _say("none_now", "No file can be added now.")
    return _say("large", "{name} is larger than {mb} MB.", name=name, mb=f"{limit / 1_000_000:g}")


def bytes_within(mb: Any, ceiling: int) -> int:
    """``mb`` megabytes as bytes, at most ``ceiling``; 0 for anything that is no positive number."""
    try:
        wanted = float(mb)
    except (TypeError, ValueError):
        return 0
    if not math.isfinite(wanted) or wanted <= 0:     # NaN, infinite or nothing: no file is taken
        return 0
    return min(int(wanted * 1_000_000), ceiling)


#: File field id -> what it takes. Filled when a page is built; the browser names only the id.
_FIELDS: dict[str, FileField] = {}
#: File field id -> the routes of the pages built with it; ``""`` for a part built without one (``ui.embed`` in a
#: raw page, a dashboard). A drop is taken only while the tab shows one of them.
_ROUTES: dict[str, set] = {}
#: (area id, file field id) -> the files the field holds now, in the order they arrived.
_HELD: dict[tuple[str, str], list] = {}
#: (area id, handler key, run) -> the files that run of the handler received: emptied from the field once it
#: succeeded. ``run`` names a job's start (``""`` for an action): two runs of one handler never release each other's.
_SENT: dict[tuple[str, str, str], list] = {}


def _forget_area(area: Any) -> None:
    for store in (_HELD, _SENT):
        for key in [one for one in store if one[0] == area.ident]:
            del store[key]


workspace._ON_DROP.append(_forget_area)


#: The size of lex.ui's shared area for forms, in MB: a file field needing more has an area of its own.
FORMS_MB = 200.0


def forms_space(mb: float, field: str = "") -> workspace.Workspace:
    """lex.ui's own workspace for a form's file field of ``mb`` MB (``max_mb`` times ``max_files``), declared on first
    use. A field within :data:`FORMS_MB` shares the forms' area; a larger one (``field`` its id) has an area of its
    own, sized for it -- one big field never widens the bound of every other form's files."""
    if float(mb) > FORMS_MB and field:
        from lex.lex_app.reflex.ui.pages.parts import digest

        name = f"{FORMS}.{digest('forms-space', field)}"
        found = workspace.declared().get(name)
        if found is None or found.max_mb != float(mb):
            found = workspace.workspace(name, idle_minutes=30, max_hours=8, max_mb=float(mb))
        return found
    found = workspace.declared().get(FORMS)
    if found is None:
        found = workspace.workspace(FORMS, idle_minutes=30, max_hours=8, max_mb=FORMS_MB)
    return found


def _forms_area(name: str) -> bool:
    """Whether the workspace ``name`` is lex.ui's own for forms (shared, or a big field's)."""
    return name == FORMS or name.startswith(f"{FORMS}.")


def declare(field: FileField, route: str | None = None) -> str:
    """Record a file field built on the page ``route`` (``None``: a part without one). Returns ``""``, or a sentence
    when the id already takes other files."""
    known = _FIELDS.get(field.ident)
    if known is not None and known != field:
        return "it is declared again with other limits"
    _FIELDS[field.ident] = field
    _ROUTES.setdefault(field.ident, set()).add(str(route or ""))
    return ""


def _on_page(ident: str, page: str) -> bool:
    """Whether the page the tab shows (``page``, its route) holds the field: one built on that route; a field of a
    part without a route counts on a page lex.ui did not build (a raw page, a dashboard)."""
    from lex.lex_app.reflex.ui.pages import vocab

    routes = _ROUTES.get(ident, set())
    if page and page in routes:
        return True
    return "" in routes and page not in vocab._SLOTS


async def _refusal(state: Any, field: FileField, page: str, owner: str) -> str | None:
    """Why this person may not drop a file on ``field`` now: the receiving handler's ``requires=`` and the page's
    own permission and rules, asked as they are asked when the form is sent. ``None`` when they may; a refusal
    always has words (lex-app's standard sentence when it has none of its own)."""
    from lex.lex_app.reflex.ui import handlers
    from lex.lex_app.reflex.ui import state as ui_state

    session, failure = await handlers._session(state, field.requires, writes=True)  # staged: refused while viewing
    if failure is None:
        entry = handlers.page_of(page) if page else None
        if entry is not None and not await ui_state._page_permitted(state, entry.requires):
            failure = handlers._NotPermitted()
        elif entry is not None and entry.rules:
            said = await ui_state._page_refusal(state, entry.rules)
            if isinstance(said, results.Refuse):        # the rule's own refusal, as a handler's requires= gives it
                failure = said
            elif said is not None:
                failure = results.Refuse(said or results.message(
                    "lex.ui.denied", "You are not permitted to do this."))
    if failure is None:                         # a field of a step's form (ui.fields): the step's gate, as its submit's
        from lex.lex_app.reflex.ui.pages import steps

        receiver = field.ident.rsplit("|", 1)[0]
        if receiver in steps._GATED:
            async with state:
                reason = await steps.gate_of(state, receiver)
            if reason:
                failure = results.Refuse(reason)
    if failure is None:
        return None
    return handlers._classify(field.invalid, failure, user=owner).message


def _in_use(area: Any, file: Any) -> bool:
    """Whether a running handler was handed ``file`` (it reads it now): never deleted then."""
    with workspace._LOCK:
        return any(file in files for (area_id, _, _), files in _SENT.items() if area_id == area.ident)


def accept_map(endings: tuple) -> dict[str, list[str]]:
    """The endings as RFDS's drop zone takes them: media type -> endings."""
    found: dict[str, list[str]] = {}
    for ending in endings:
        kind = mimetypes.guess_type(f"file{ending}")[0] or "application/octet-stream"
        found.setdefault(kind, []).append(ending)
    return found


def size_words(size: int) -> str:
    """A file's size as a person reads it: "820 KB", "1.4 MB" (1,000-based, as RFDS's limit says)."""
    if size >= 1_000_000:
        return f"{size / 1_000_000:.1f} MB"
    return f"{max(1, round(size / 1000))} KB"


def _say(key: str, default: str, **params: Any) -> str:
    return results.message(f"lex.ui.upload.{key}", default, **params)


def _where(state: Any) -> tuple[str, str]:
    """(the tab, the signed-in person) of ``state``: the area an upload goes to."""
    from lex.lex_app.reflex.ui import context

    raw = getattr(state, "__wrapped__", state)
    try:
        tab = str(raw.router.session.client_token or "")
    except Exception:  # noqa: BLE001 - no tab: nowhere to stage
        tab = ""
    if not tab:                                 # the event's own token: the tab it came from
        try:
            from reflex_base.event.context import EventContext

            tab = str(EventContext.get().token or "")
        except Exception:  # noqa: BLE001 - outside an event
            tab = ""
    return tab, context.user_id_of(state)


def _area(field: FileField, state: Any, *, make: bool, where: tuple[str, str] | None = None) -> Any:
    tab, owner = where if where is not None else _where(state)
    space = workspace.declared().get(field.space)
    if not tab or not owner or space is None:
        return None
    if make:
        return workspace.reach_for(space, tab=tab, owner=owner)
    return workspace.find(field.space, tab=tab, owner=owner)


def held(state: Any, ident: str) -> list:
    """The files the field ``ident`` holds for ``state``'s tab and person (none once its area is gone)."""
    field = _FIELDS.get(str(ident))
    area = _area(field, state, make=False) if field is not None else None
    if area is None:
        return []
    with workspace._LOCK:
        return [one for one in _HELD.get((area.ident, field.ident), []) if one.key in area._files]


def _show(state: Any, ident: str, files: list) -> None:
    """What the browser lists under the field: each file's id, name and size."""
    shown = {**dict(state.ui_uploads), ident: [{"id": one.key, "name": one.name, "size": size_words(one.size)}
                                               for one in files]}
    if not files:
        shown.pop(ident, None)
    state.ui_uploads = shown
    fields = [one for one in state._ui_upload_fields if one != ident]
    state._ui_upload_fields = [*fields, ident] if files else fields


def _invalid(state: Any, field: FileField, text: str) -> None:
    kept = {name: one for name, one in dict(state.ui_invalid).items() if name != field.invalid}
    state.ui_invalid = {**kept, field.invalid: text} if text else kept


def _remove(area: Any, files: list) -> None:
    for one in files:
        try:
            area.remove_file(one)
        except Exception:  # noqa: BLE001 - gone with its area, or removed already
            pass


def _ending(name: str) -> str:
    return pathlib.PurePath(name).suffix.lower()


async def receive(state: Any, chunks: Any, ident: str, visit: int) -> None:
    """``State.ui_upload``: stage the files of one drop into the field ``ident``'s area, checking each as it comes.

    Stops reading at the first problem -- Reflex then answers the browser's request with an error and reads no
    more -- and leaves none of the drop's files behind. Nothing is staged for a field the server does not know, for
    nobody signed in, for a visit that is not the tab's current one, or from anyone but the person signed in on the
    tab (the upload's own sign-in is compared with the tab's: ``session.upload_sent_by``).
    """
    from lex.lex_app.reflex import session

    field = _FIELDS.get(str(ident))
    async with state:
        tab, owner = _where(state)
        theirs = session.upload_sent_by(getattr(state, "__wrapped__", state), tab)
        current = int(state.ui_visit)
        page = str(state._ui_page or "")
        limit = await limit_of(state, field) if field is not None else 0     # read on the server, as the drop starts
        before = len(held(state, ident)) if field is not None and field.max_files > 1 else 0
    if not theirs:                              # a tab's token in another person's hands: nothing reaches the tab
        logger.warning("lex.ui: an upload for a tab came without that tab's sign-in; refused")
        return
    if field is None or not tab or not owner or int(visit) != current or not _on_page(field.ident, page):
        return                                  # unknown, nobody, a page left, or a field of another page
    refused = await _refusal(state, field, page, owner)
    if refused is not None:                     # not for this person: refused before a byte is read
        async with state:
            _invalid(state, field, refused)
        return
    area = _area(field, state, make=True, where=(tab, owner))
    staged: list = []
    handed = 0                                  # one_by_one=True: files of this drop already the field's
    writing = None
    head = b""
    name = ""
    checked = False
    problem = ""
    committed = False                           # the drop's files reached the field: then they stay

    async def finish_check() -> str | None:
        """The project's ``check(name, head)``: ``None`` when it takes the file, else why not -- never empty.

        ``None`` is the only "yes": a returned sentence, a returned or raised ``ui.Refuse`` (with words or without)
        and anything else it returns refuse the file, said in its words or lex-app's standard sentence.
        """
        from lex.lex_app.reflex.ui import handlers

        if field.check is None:
            return None
        try:
            said = await asyncio.to_thread(field.check, name, head)
        except results.Refuse as exc:             # refused as lex.ui refuses everywhere: in its words
            return handlers.said(exc)
        except Exception:  # noqa: BLE001 - the project's check failed: refused, and logged
            logger.exception("lex.ui: the check of the file field %s failed on a file", field.ident)
            return _say("check_failed", "{name} could not be checked. Try again, or choose another file.", name=name)
        if said is None:
            return None
        if isinstance(said, results.Refuse):
            return handlers.said(said)
        return str(said).strip() or handlers.refused_words()

    async def close() -> str:
        nonlocal writing, checked
        if writing is None:
            return ""
        if writing.written == 0:
            writing.abort()
            writing = None
            return _say("empty", "{name} is empty.", name=name)
        if not checked:
            checked = True
            said = await finish_check()
            if said is not None:
                return said
        handle = writing.commit()
        writing.abort()
        writing = None
        if field.check_file is not None:            # the whole file arrived: the project's check of it (G62)
            try:
                said = await finish_file(handle)
            except BaseException:               # cancelled while checking (the browser went): nothing stays
                _remove(area, [handle])
                raise
            if said is not None:
                _remove(area, [handle])
                return said
        staged.append(handle)
        return ""

    async def hand_on() -> str:
        """``one_by_one=True``: the files staged so far become the field's now -- the browser lists them, and a live
        form's ``on_change=`` runs with them -- while the drop's next file arrives. A later file's problem refuses that
        file only; these stay."""
        nonlocal handed
        async with state:
            if int(state.ui_visit) != int(visit) or _where(state) != (tab, owner):
                return _say("failed", "The file could not be received. Try again.")
            with workspace._LOCK:
                kept = [one for one in _HELD.get((area.ident, field.ident), []) if one.key in area._files]
            files = kept + staged
            if len(files) > field.max_files:
                return _say("many", "Choose at most {count} files.", count=field.max_files)
            with workspace._LOCK:
                _HELD[(area.ident, field.ident)] = files
            _invalid(state, field, "")
            _show(state, field.ident, files)
        handed += len(staged)
        staged.clear()
        return ""

    async def finish_file(handle: Any) -> str | None:
        """The project's ``check_file(file, held)`` on a whole file: ``None`` takes it, anything else refuses it, in
        its words (a failing check: refused, and logged). ``held``: the files the field holds and this drop's before
        it -- each with its ``sha256``, so a duplicate by content is found without reading a file again."""
        from lex.lex_app.reflex.ui import handlers

        with workspace._LOCK:
            kept = [one for one in _HELD.get((area.ident, field.ident), []) if one.key in area._files]
        held_now = (kept if field.max_files > 1 else []) + list(staged)
        try:
            said = await asyncio.to_thread(field.check_file, handle, held_now)
        except results.Refuse as exc:
            return handlers.said(exc)
        except Exception:  # noqa: BLE001 - the project's check failed: refused, and logged
            logger.exception("lex.ui: the check_file of the file field %s failed on a file", field.ident)
            return _say("check_failed", "{name} could not be checked. Try again, or choose another file.",
                        name=handle.name)
        if said is None:
            return None
        if isinstance(said, results.Refuse):
            return handlers.said(said)
        return str(said).strip() or handlers.refused_words()

    try:
        try:
            async for chunk in chunks:
                shown = pathlib.PurePosixPath(str(chunk.filename or "")).name
                if writing is None or shown != name or int(chunk.offset) == 0 and writing.written:
                    problem = await close()
                    if problem:
                        break
                    if field.one_by_one and staged:     # the file before this one is the field's now (G63)
                        problem = await hand_on()
                        if problem:
                            break
                    name, head, checked = shown, b"", False
                    if not name:
                        problem = _say("nameless", "A file without a name was sent.")
                        break
                    if field.accept and _ending(name) not in field.accept:
                        problem = _say("kind", "{name} is not a file this field takes: {endings}.", name=name,
                                       endings=", ".join(field.accept))
                        break
                    if before + handed + len(staged) + 1 > field.max_files:
                        problem = (_say("one", "Choose one file.") if field.max_files == 1 else
                                   _say("many", "Choose at most {count} files.", count=field.max_files))
                        break
                    writing = area.begin(name, stored=f"{STORED}{uuid.uuid4().hex}")
                data = bytes(chunk.data or b"")
                if writing.written + len(data) > limit:      # before the part is written or hashed
                    problem = too_large(name, limit)
                    break
                writing.write(data)
                if not checked and len(head) < HEAD_BYTES:
                    head = (head + data)[:HEAD_BYTES]
                    if len(head) >= HEAD_BYTES:
                        checked = True
                        verdict = await finish_check()
                        if verdict is not None:
                            problem = verdict
                            break
            else:
                problem = await close()
        except results.Refuse as refused:        # the area is full
            from lex.lex_app.reflex.ui import handlers

            problem = handlers.said(refused)
        except Exception:  # noqa: BLE001 - the area went, or the disk refused: nothing is kept
            logger.exception("lex.ui: an upload to the file field %s could not be staged", field.ident)
            problem = _say("failed", "The file could not be received. Try again.")
        finally:
            if writing is not None:
                writing.abort()
        async with state:
            gone = int(state.ui_visit) != int(visit) or _where(state) != (tab, owner)
            if problem or gone or not staged:
                if not gone:
                    _invalid(state, field, problem)
                return
            with workspace._LOCK:
                kept = [one for one in _HELD.get((area.ident, field.ident), []) if one.key in area._files]
            replaced = kept if field.max_files == 1 else []     # one file: a new drop replaces it
            files = [one for one in kept if one not in replaced] + staged
            if len(files) > field.max_files:     # another drop took the room meanwhile
                _invalid(state, field, _say("many", "Choose at most {count} files.", count=field.max_files))
                return
            _remove(area, [one for one in replaced if not _in_use(area, one)])
            with workspace._LOCK:
                _HELD[(area.ident, field.ident)] = files
            committed = True
            _invalid(state, field, "")
            _show(state, field.ident, files)
    finally:                                    # a refusal, a page left, the browser gone, the task cancelled
        if not committed:
            _remove(area, staged)


def remove(state: Any, ident: str, key: str) -> None:
    """The field's Remove: the file ``key`` (its name in the area) is deleted now. Call holding the tab's lock."""
    field = _FIELDS.get(str(ident))
    area = _area(field, state, make=False) if field is not None else None
    if area is None:
        if field is not None:
            _show(state, field.ident, [])
        return
    with workspace._LOCK:
        files = list(_HELD.get((area.ident, field.ident), []))
        going = [one for one in files if one.key == str(key)]
        files = [one for one in files if one not in going and one.key in area._files]
        _HELD[(area.ident, field.ident)] = files
    _remove(area, [one for one in going if not _in_use(area, one)])     # a running handler's file stays
    _show(state, field.ident, files)


def taken(state: Any, ident: str) -> list:
    """What a submit of the form sends for the file field ``ident``: the files it holds, never what the browser
    names."""
    return held(state, ident) if state is not None else []


def sending(state: Any, handler_key: str, files: list, run: str = "") -> None:
    """The handler ``handler_key`` (its start ``run``) is about to receive ``files``: emptied from their fields once it
    succeeded."""
    tab, owner = _where(state)
    with workspace._LOCK:
        for one in files:
            area = next((found for found in workspace._AREAS.values() if found.ident == one.area), None)
            if area is not None and (area.tab, area.owner) == (tab, owner):
                known = [f for f in _SENT.get((area.ident, handler_key, run), []) if f != one]
                _SENT[(area.ident, handler_key, run)] = [*known, one]


def _taken_back(area: Any, handler_key: str, run: str | None) -> list:
    """The files handed to ``handler_key`` in ``area`` -- to its start ``run``, or to every start (``None``) --
    forgotten as handed over; hold ``workspace._LOCK``."""
    found: list = []
    for entry in [one for one in _SENT if one[:2] == (area.ident, handler_key) and run in (None, one[2])]:
        found.extend(one for one in _SENT.pop(entry) if one not in found)
    return found


def sent(state: Any, handler_key: str, run: str | None = None) -> None:
    """The handler ``handler_key`` succeeded (its start ``run``; every start when ``None``): the files it received
    leave their fields; in lex.ui's own area for forms they are deleted (the handler has finished with them). Call
    holding the tab's lock."""
    if not _SENT:
        return
    tab, owner = _where(state)
    with workspace._LOCK:
        mine = [one for one in workspace._AREAS.values() if (one.tab, one.owner) == (tab, owner)]
    for area in mine:
        with workspace._LOCK:
            files = _taken_back(area, handler_key, run)
        if not files:
            continue
        for (area_id, ident), kept in list(_HELD.items()):
            if area_id != area.ident:
                continue
            left = [one for one in kept if one not in files]
            if left != kept:
                with workspace._LOCK:
                    _HELD[(area_id, ident)] = left
                _show(state, ident, [one for one in left if one.key in area._files])
        if _forms_area(area.ws.name):
            _remove(area, files)


def forget_visit(state: Any) -> None:
    """A new visit: every file a field of this tab still holds is deleted, and the fields are empty. Call holding the
    tab's lock."""
    idents = list(state._ui_upload_fields)
    if not idents and not state.ui_uploads:
        return
    for ident in idents:
        field = _FIELDS.get(ident)
        area = _area(field, state, make=False) if field is not None else None
        if area is None:
            continue
        with workspace._LOCK:
            files = _HELD.pop((area.ident, field.ident), [])
        _remove(area, [one for one in files if not _in_use(area, one)])     # a running handler's file stays
    state.ui_uploads, state._ui_upload_fields = {}, []


def ended(state: Any, handler_key: str, run: str | None = None) -> None:
    """A run of ``handler_key`` in this tab ended (done, refused -- also before it started --, failed, stopped): the
    files handed to it (to its start ``run``; ``None``: to every start, the last run having ended) are no longer in
    use. A success has already emptied their fields (:func:`sent`); otherwise they stay in them, and Remove or a
    new visit deletes them -- and one no field holds any more (the page was opened again while it ran) is deleted,
    in lex.ui's own area."""
    if not _SENT:
        return
    tab, owner = _where(state)
    with workspace._LOCK:
        mine = [one for one in workspace._AREAS.values() if (one.tab, one.owner) == (tab, owner)]
    for area in mine:
        with workspace._LOCK:
            files = _taken_back(area, handler_key, run)
            held = {one for (area_id, _), kept in _HELD.items() if area_id == area.ident for one in kept}
        if _forms_area(area.ws.name):           # handed over, no field holds it any more: nobody will use it again
            _remove(area, [one for one in files if one not in held and not _in_use(area, one)])


def clear() -> None:
    """Forget every file field and what they hold (tests)."""
    _FIELDS.clear()
    _ROUTES.clear()
    _HELD.clear()
    _SENT.clear()
