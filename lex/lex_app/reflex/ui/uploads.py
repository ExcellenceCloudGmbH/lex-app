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
    check: Callable[[str, bytes], Any] | None
    space: str                  # the name of the workspace its files go to


#: File field id -> what it takes. Filled when a page is built; the browser names only the id.
_FIELDS: dict[str, FileField] = {}
#: (area id, file field id) -> the files the field holds now, in the order they arrived.
_HELD: dict[tuple[str, str], list] = {}
#: (area id, handler key) -> the files the handler's latest run received: emptied from the field once it succeeded.
_SENT: dict[tuple[str, str], list] = {}


def _forget_area(area: Any) -> None:
    for store in (_HELD, _SENT):
        for key in [one for one in store if one[0] == area.ident]:
            del store[key]


workspace._ON_DROP.append(_forget_area)


def forms_space(mb: float) -> workspace.Workspace:
    """lex.ui's own workspace for forms, declared on first use, large enough for a field of ``mb`` MB."""
    found = workspace.declared().get(FORMS)
    wanted = max(200.0, float(mb), found.max_mb if found is not None else 0.0)
    if found is None or found.max_mb < wanted:
        found = workspace.workspace(FORMS, idle_minutes=30, max_hours=8, max_mb=wanted)
    return found


def declare(field: FileField) -> str:
    """Record a file field. Returns ``""``, or a sentence when the id already takes other files."""
    known = _FIELDS.get(field.ident)
    if known is not None and known != field:
        return "it is declared again with other limits"
    _FIELDS[field.ident] = field
    return ""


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
    nobody signed in, or for a visit that is not the tab's current one.
    """
    field = _FIELDS.get(str(ident))
    async with state:
        tab, owner = _where(state)
        current = int(state.ui_visit)
        before = len(held(state, ident)) if field is not None and field.max_files > 1 else 0
    if field is None or not tab or not owner or int(visit) != current:
        return                                  # unknown, nobody, or a page left: read nothing more
    area = _area(field, state, make=True, where=(tab, owner))
    staged: list = []
    writing = None
    head = b""
    name = ""
    checked = False
    problem = ""

    async def finish_check() -> str:
        if field.check is None:
            return ""
        try:
            said = await asyncio.to_thread(field.check, name, head)
        except Exception:  # noqa: BLE001 - the project's check failed: refused, and logged
            logger.exception("lex.ui: the check of the file field %s failed on a file", field.ident)
            return _say("check_failed", "{name} could not be checked. Try again, or choose another file.", name=name)
        return str(said) if said else ""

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
            if said:
                return said
        staged.append(writing.commit())
        writing.abort()
        writing = None
        return ""

    try:
        async for chunk in chunks:
            shown = pathlib.PurePosixPath(str(chunk.filename or "")).name
            if writing is None or shown != name or int(chunk.offset) == 0 and writing.written:
                problem = await close()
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
                if before + len(staged) + 1 > field.max_files:
                    problem = (_say("one", "Choose one file.") if field.max_files == 1 else
                               _say("many", "Choose at most {count} files.", count=field.max_files))
                    break
                writing = area.begin(name, stored=f"{STORED}{uuid.uuid4().hex}")
            data = bytes(chunk.data or b"")
            if writing.written + len(data) > field.max_bytes:
                problem = _say("large", "{name} is larger than {mb} MB.", name=name,
                               mb=f"{field.max_bytes / 1_000_000:g}")
                break
            writing.write(data)
            if not checked and len(head) < HEAD_BYTES:
                head = (head + data)[:HEAD_BYTES]
                if len(head) >= HEAD_BYTES:
                    checked = True
                    problem = await finish_check()
                    if problem:
                        break
        else:
            problem = await close()
    except results.Refuse as refused:            # the area is full
        problem = refused.message
    except Exception:  # noqa: BLE001 - the area went, or the disk refused: nothing is kept
        logger.exception("lex.ui: an upload to the file field %s could not be staged", field.ident)
        problem = _say("failed", "The file could not be received. Try again.")
    finally:
        if writing is not None:
            writing.abort()
    async with state:
        gone = int(state.ui_visit) != int(visit) or _where(state) != (tab, owner)
        if problem or gone or not staged:
            _remove(area, staged)
            if not gone:
                _invalid(state, field, problem)
            return
        with workspace._LOCK:
            kept = [one for one in _HELD.get((area.ident, field.ident), []) if one.key in area._files]
        replaced = kept if field.max_files == 1 else []     # one file: a new drop replaces it
        files = [one for one in kept if one not in replaced] + staged
        if len(files) > field.max_files:         # another drop took the room meanwhile
            _remove(area, staged)
            _invalid(state, field, _say("many", "Choose at most {count} files.", count=field.max_files))
            return
        _remove(area, replaced)
        with workspace._LOCK:
            _HELD[(area.ident, field.ident)] = files
        _invalid(state, field, "")
        _show(state, field.ident, files)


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
    _remove(area, going)
    _show(state, field.ident, files)


def taken(state: Any, ident: str) -> list:
    """What a submit of the form sends for the file field ``ident``: the files it holds, never what the browser
    names."""
    return held(state, ident) if state is not None else []


def sending(state: Any, handler_key: str, files: list) -> None:
    """The handler ``handler_key`` is about to receive ``files``: emptied from their fields once it succeeded."""
    tab, owner = _where(state)
    with workspace._LOCK:
        for one in files:
            area = next((found for found in workspace._AREAS.values() if found.ident == one.area), None)
            if area is not None and (area.tab, area.owner) == (tab, owner):
                known = [f for f in _SENT.get((area.ident, handler_key), []) if f != one]
                _SENT[(area.ident, handler_key)] = [*known, one]


def sent(state: Any, handler_key: str) -> None:
    """The handler ``handler_key`` succeeded: the files it received leave their fields; in lex.ui's own area for
    forms they are deleted (the handler has finished with them). Call holding the tab's lock."""
    tab, owner = _where(state)
    with workspace._LOCK:
        mine = [one for one in workspace._AREAS.values() if (one.tab, one.owner) == (tab, owner)]
    for area in mine:
        with workspace._LOCK:
            files = _SENT.pop((area.ident, handler_key), [])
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
        if area.ws.name == FORMS:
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
        _remove(area, files)
    state.ui_uploads, state._ui_upload_fields = {}, []


def clear() -> None:
    """Forget every file field and what they hold (tests)."""
    _FIELDS.clear()
    _HELD.clear()
    _SENT.clear()
