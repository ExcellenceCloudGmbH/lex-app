"""A form's draft (``ui.form(draft=True)``): what the person typed, kept on the server so a reload loses nothing.

The browser sends what the form holds 800 ms after the person's last change (``State.ui_draft_keep``); the server
keeps only the names the form holds -- never a file field's, a choice searched on the server, or a field marked
``ui.field(..., draft=False)`` -- as a ``ui.private`` value is kept (:mod:`private`'s store): in this process's memory,
never in the state Reflex stores nor in the browser's storage, bound to the tab and the person, gone after an hour
without use or eight hours at most, when the person signs out, and when another person signs in on the tab. One
value per tab holds every draft of it, each under the page's address (its path) and the form: another page, another
record, never sees it. When the form is drawn again (``State.ui_draft_ask``) the server hands the browser the draft of
that address, which draws the form from it; a successful send (:func:`drop`) and the guard's Discard drop it.
"""

from __future__ import annotations

import json
import re
from typing import Any

from lex.lex_app.reflex.ui import private

#: How many forms' drafts one tab keeps; the oldest goes first.
DRAFTS_PER_TAB = 10
#: The most one draft may hold, as JSON text, in bytes; a larger one is not kept (the last one kept stays).
DRAFT_BYTES = 256 * 1024
#: The most names one draft may hold: a repeat at its cap (500 rows) of ten fields; the bytes above bound it too.
DRAFT_NAMES = 5000
#: Each draft goes an hour after it was last kept or asked for, and eight hours after it was first kept.
IDLE_SECONDS = 3600
MOST_SECONDS = 8 * 3600

#: The private value every draft of a tab lives in: kept across visits, an hour idle, eight hours at most.
_FIELD = private.Private(idle_minutes=60, max_hours=8, keep=True)
_FIELD.name = "_ui_drafts"

#: Form key (its handler's) -> (its DOM id, the field keys a draft may hold). Filled when a page is built.
_FORMS: dict[str, tuple[str, frozenset]] = {}

_HEAD = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)")


def declare(key: str, form_id: str, keys: Any) -> None:
    """The form ``key`` keeps a draft of the fields ``keys`` (the ones a draft may hold)."""
    _FORMS[key] = (form_id, frozenset(keys))


def forget() -> None:
    """Forget what pages declared (a rebuild; tests)."""
    _FORMS.clear()


def form_id(key: str) -> str:
    return _FORMS[key][0] if key in _FORMS else ""


def _ui(state: Any) -> Any:
    """lex.ui's own state of the tab (``ui.State`` itself), from it or a state under it: the drafts live there."""
    from lex.lex_app.reflex.ui.state import State

    target = getattr(state, "__wrapped__", state)
    while target is not None and type(target) is not State:
        target = getattr(target, "parent_state", None)
    return target if target is not None else getattr(state, "__wrapped__", state)


def _address(state: Any) -> str:
    """The page's address without its query: the draft belongs to it (another record is another address)."""
    return str(getattr(_ui(state), "_ui_location", "") or "").split("?", 1)[0].split("#", 1)[0]


#: The longest path a draft is filed under, in characters; a longer one is no address.
PATH_MOST = 2048
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def base_path() -> str:
    """The base path the app is served under (Reflex's ``frontend_path``), as ``/app``; ``""`` when none."""
    try:
        import reflex as rx

        given = str(getattr(rx.config.get_config(), "frontend_path", "") or "")
    except Exception:  # noqa: BLE001 - no configuration: no base path
        given = ""
    given = given.strip().strip("/")
    return f"/{given}" if given else ""


def clean_path(path: Any) -> str | None:
    """A path the browser sent, if it can be an address: text starting with "/", at most :data:`PATH_MOST` characters,
    no control character; else ``None``."""
    if not isinstance(path, str) or not path.startswith("/") or len(path) > PATH_MOST or _CONTROL.search(path):
        return None
    return path


def same_address(path: str, address: str) -> bool:
    """Whether the browser's ``path`` is the tab's ``address``: the same once the app's known base path is taken off
    its start (``/app/funds/1`` under ``/app`` is ``/funds/1``; ``/app`` itself is ``/``)."""
    path = clean_path(path) or ""
    if not path or not address:
        return False
    base = base_path()
    if base and (path == base or path.startswith(base + "/")):
        path = path[len(base):] or "/"
    return path == address


def _where(state: Any, path: Any) -> str | None:
    """The address a draft is filed and found under: the browser's own path when it names one (the address it typed
    at, or asks for -- one source with the browser's slots, base path included), else the tab's address; ``None``
    for a path that can be no address. The store is the tab's and the person's own, so a path only chooses among
    their drafts."""
    if path:
        return clean_path(path)
    return _address(state)


def _all(state: Any) -> dict:
    kept = private.peek(_ui(state), _FIELD)
    return dict(kept) if isinstance(kept, dict) else {}


def _store(state: Any, drafts: dict) -> None:
    private.put(_ui(state), _FIELD, drafts if drafts else None)


def cleaned(key: str, values: Any) -> dict | None:
    """``values`` (what the browser says the form holds) as a draft may keep them: only the names of the form's
    draft fields (a field's key, a row's ``key.n.field``, a field's ``key__new``), each a text or a list of texts;
    ``None`` when the form keeps no draft or what was sent is too large."""
    if key not in _FORMS or not isinstance(values, dict):
        return None
    allowed = _FORMS[key][1]
    kept: dict[str, Any] = {}
    for name, value in values.items():
        name = str(name)
        head = _HEAD.match(name)
        if head is None or head.group(1) not in allowed or name.endswith("__files"):
            continue
        if isinstance(value, (list, tuple)):
            value = [str(one) for one in value if isinstance(one, (str, int, float))]
        elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
            value = str(value)
        else:
            continue
        kept[name] = value
        if len(kept) > DRAFT_NAMES:
            return None
    if len(json.dumps(kept)) > DRAFT_BYTES:
        return None
    return kept


def _fresh(state: Any) -> dict:
    """The tab's drafts still within their own times: each goes an hour after it was last kept or asked for, and
    eight hours after it was first kept (the private value holding them all has the same limits besides)."""
    now = _now()
    drafts = _all(state)
    fresh = {name: one for name, one in drafts.items() if isinstance(one, dict)
             and now - float(one.get("used", 0)) <= IDLE_SECONDS and now - float(one.get("written", 0)) <= MOST_SECONDS}
    if fresh != drafts:
        _store(state, fresh)
    return fresh


def _now() -> float:
    import time

    return time.time()


def keep(state: Any, key: str, values: Any, sent: Any = None, path: Any = None) -> bool:
    """Keep what the form ``key`` holds as its draft for this tab, person and address; whether it was kept.

    ``sent``: how often the form had been sent with success when the browser took these values; older than the
    server's count (a keep that left after a send), it is ignored. ``path``: the address they were typed at; another
    address than the tab's now (a move between two records of one route), it is ignored."""
    found = cleaned(key, values)
    address = _address(state)
    if found is None or not address or (path is not None and not same_address(str(path), address)):
        return False
    done = int(dict(_ui(state).ui_sent).get(key, 0))
    try:
        given = int(sent) if sent is not None else done
    except (TypeError, ValueError):
        return False
    if given < done:
        return False
    drafts = _fresh(state)
    named = f"{_where(state, path)}|{key}"
    now = _now()
    first = drafts.pop(named, None)
    drafts[named] = {"values": found, "written": float(first["written"]) if first else now, "used": now}
    while len(drafts) > DRAFTS_PER_TAB:
        drafts.pop(next(iter(drafts)))
    _store(state, drafts)
    return True


def of(state: Any, key: str, path: Any = None) -> dict | None:
    """The draft of the form ``key`` at this address for this tab and person, or ``None``."""
    where = _where(state, path)
    if not where:
        return None
    drafts = _fresh(state)
    named = f"{where}|{key}"
    found = drafts.get(named)
    if not isinstance(found, dict) or not found.get("values"):
        return None
    drafts[named] = {**found, "used": _now()}
    _store(state, drafts)
    return dict(found["values"])


def drop(state: Any, key: str) -> None:
    """The form ``key`` was sent with success, or its input discarded: its drafts go (every address)."""
    drafts = _all(state)
    left = {name: one for name, one in drafts.items() if not name.endswith(f"|{key}")}
    if left != drafts:
        _store(state, left)


def fill_script(key: str, values: dict | None, path: str) -> str:
    """The script that answers an ask (``_js/lex_forms.jsx``): the address's draft, from which the form is drawn
    again, or ``null`` -- the browser then forgets any draft it holds for that form at that address."""
    return (f"window.lexDraftFill && window.lexDraftFill({json.dumps(form_id(key))}, "
            f"{json.dumps(values) if values else 'null'}, {json.dumps(str(path))})")


def _held(form: str) -> str:
    """The browser's draft of the form ``form`` for the page's address now (``lexDraftSlot``), or null."""
    return (f"((typeof window !== 'undefined' && window.__lexDraft) ? "
            f"window.__lexDraft[{json.dumps(form + '|')} + window.location.pathname] : null)")


def rows_started(form: str, key: str, first: Any, count: Any, most: int) -> tuple[Any, Any]:
    """A ``ui.repeat``'s rows in a form that keeps a draft: (the rows shown, the next row's number) -- the numbers the
    draft names (``key.<n>.<field>``, below ``most``) once the browser holds one, else ``first`` and ``count``."""
    import reflex as rx

    data = rx.vars.VarData.merge(*[one._get_all_var_data() for one in (first, count) if isinstance(one, rx.Var)])
    given = str(first) if isinstance(first, rx.Var) else json.dumps(first)
    counted = str(count) if isinstance(count, rx.Var) else json.dumps(count)
    prefix = json.dumps(f"{key}.")
    numbers = (f"((d) => {{ if (!d) return null; const n = [...new Set(Object.keys(d).filter((k) => k.startsWith("
               f"{prefix})).map((k) => k.slice({len(key) + 1}).split('.')[0]).filter((x) => /^[0-9]{{1,3}}$/.test(x))"
               f".map(Number).filter((x) => x < {int(most)}))].sort((a, b) => a - b); return n.length ? n : null; }})"
               f"({_held(form)})")
    shown = rx.Var(_js_expr=f"(({numbers}) ?? ({given}))", _var_type=list[int], _var_data=data)
    after = rx.Var(_js_expr=f"((n) => n ? Math.min({int(most)}, n[n.length - 1] + 1) : ({counted}))({numbers})",
                   _var_type=int, _var_data=data)
    return shown, after


def started(form: str, name: str, start: Any, kind: str, row_key: str = "") -> Any:
    """A field's start value in a form that keeps a draft: the draft's value for ``name`` once the browser holds one
    (handed over by :func:`fill_script`), else ``start``. ``kind``: how the input takes it -- ``"text"`` (a text),
    ``"bool"`` (a box: ticked when the draft holds its name), ``"list"`` (several choices). ``row_key``: a JS
    expression of a ``ui.field_rows`` slot's row key -- the draft counts only when it was kept for that row."""
    import reflex as rx

    data = start._get_all_var_data() if isinstance(start, rx.Var) else None
    given = str(start) if isinstance(start, rx.Var) else json.dumps(start)
    held = _held(form)
    if row_key:
        held = f"((d) => (d && String(d[{json.dumps(name + '.__key')}] ?? '') === String({row_key})) ? d : null)({held})"
    named = json.dumps(name)
    if kind == "bool":
        expr = f"((d) => d ? Object.prototype.hasOwnProperty.call(d, {named}) : ({given}))({held})"
        var_type: Any = bool
    elif kind == "list":
        expr = (f"((d) => d ? (Object.prototype.hasOwnProperty.call(d, {named}) ? [].concat(d[{named}]).map(String) "
                f": []) : ({given}))({held})")
        var_type = list[str]
    else:
        expr = (f"((d) => (d && Object.prototype.hasOwnProperty.call(d, {named})) ? String([].concat(d[{named}])[0] "
                f"?? '') : ({given}))({held})")
        var_type = str
    return rx.Var(_js_expr=expr, _var_type=var_type, _var_data=data)
