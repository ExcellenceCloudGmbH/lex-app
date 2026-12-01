"""Copies of a state's fields: the snapshot a failed handler returns to, and a job's working copy.

Because a state's fields are copied, a field cannot hold an object that cannot be copied (a lock, a client, a connection); keep those outside the state.
"""

from __future__ import annotations

import copy
import inspect
import pickle
import types
from typing import Any


def raw(state: Any) -> Any:
    """The state itself, behind a background handler's proxy."""
    return getattr(state, "__wrapped__", state)


def fields_of(state_cls: Any) -> tuple[str, ...]:
    """The class's own fields: its vars, its backend vars (not the inherited ones), and its private fields
    -- also those it inherits, which are the declaring state's one value (a load does not reset those)."""
    from lex.lex_app.reflex.ui import private

    inherited = set(getattr(state_cls, "inherited_backend_vars", {}) or {})
    backend = [name for name in state_cls.backend_vars if name not in inherited]
    return (*state_cls.base_vars, *backend, *private.fields(state_cls))


def _value(target: Any, name: str) -> Any:
    """A field's value; a private field's whose value is gone is ``GONE`` instead of a failure."""
    from lex.lex_app.reflex.ui import private

    found = private.fields(type(target)).get(name)
    return getattr(target, name) if found is None else private.peek(target, found)


def _plain(value: Any) -> Any:
    """A deep copy of a field's value, without Reflex's change-tracking wrapper."""
    return copy.deepcopy(getattr(value, "__wrapped__", value))


def _differs(a: Any, b: Any) -> bool:
    """Whether two field values differ, without trusting ``!=`` on array-like or never-equal values."""
    if a is b:
        return False
    try:
        result = a != b
        if isinstance(result, bool):
            return result
    except Exception:
        pass
    try:
        return pickle.dumps(a) != pickle.dumps(b)
    except Exception:
        return True


def snapshot(state: Any) -> dict[str, Any]:
    """Deep copies of the state's own fields."""
    target = raw(state)
    state_cls = type(target)
    snap = {}
    for name in fields_of(state_cls):
        try:
            snap[name] = _plain(_value(target, name))
        except Exception as exc:
            raise TypeError(
                f"{state_cls.__name__}.{name} cannot be copied. lex.ui copies a state's fields (to discard a "
                f"failed handler's changes and for a job's working copy), so objects that cannot be copied - "
                f"locks, clients, connections - belong outside the state, for example in a module-level holder."
            ) from exc
    return snap


def restore(state: Any, snap: dict[str, Any]) -> None:
    """Set every field that differs from ``snap`` back to its snapshot value."""
    target = raw(state)
    for name, value in snap.items():
        if _differs(_plain(_value(target, name)), value):
            setattr(state, name, copy.deepcopy(value))


def reset(state: Any, keep: tuple[str, ...] = ()) -> None:
    """Set the state's own fields to their class defaults, except ``keep`` and the fields the browser stores.

    A private field declared ``keep=True`` (or listed in ``keep``) is kept while its value is; one
    whose value is gone is reset, so the page starts clean instead of failing on it. A field kept in the
    browser (``rx.LocalStorage``, ``rx.SessionStorage``, ``rx.Cookie``) is never reset: Reflex would write
    its default into the browser.
    """
    from lex.lex_app.reflex.ui import private

    state_cls = type(raw(state))
    declared = state_cls.get_fields()
    held = private.fields(state_cls)
    own = private.fields(state_cls, inherited=False)
    stored = getattr(state_cls, "_is_client_storage", None) or (lambda name: False)   # kept in the browser
    for name in fields_of(state_cls):
        if name in held and name not in own:
            continue                        # inherited: the parent's value, reset by the parent's load
        if name in held:
            kept = held[name].keep or name in keep
            if not (kept and private.peek(raw(state), held[name]) is not private.GONE):
                private.put(raw(state), held[name], held[name].empty())
            continue
        if name in keep or (name in state_cls.base_vars and stored(name)):
            continue
        if name in state_cls.backend_vars:
            default = copy.deepcopy(state_cls.backend_vars[name])
        else:
            default = declared[name].default_value()
        setattr(state, name, default)


def _gone() -> Any:
    from lex.lex_app.reflex.ui import private

    return private.GONE


def _not_own(state_cls: Any, name: str) -> str:
    return (
        f"{state_cls.__name__}.{name} is not one of this state's own fields. A load or job sees only its own "
        f"state's fields; read a parent's or another state's field with self.state(Parent).{name}."
    )


class Draft:
    """What a load or job body sees as ``self``: the state's fields, as a working copy."""

    __slots__ = ("_cls", "_values", "_base")

    def __init__(self, state_cls: Any, values: dict[str, Any]):
        object.__setattr__(self, "_cls", state_cls)
        object.__setattr__(self, "_values", values)
        object.__setattr__(self, "_base", copy.deepcopy(values))

    def __getattr__(self, name: str) -> Any:
        values = object.__getattribute__(self, "_values")
        if name in values:
            value = values[name]
            if value is _gone():
                from lex.lex_app.reflex.ui import private

                raise private.Gone()
            return value
        state_cls = object.__getattribute__(self, "_cls")
        inherited = set(getattr(state_cls, "inherited_vars", {}) or {}) | set(
            getattr(state_cls, "inherited_backend_vars", {}) or {}
        )
        if name in inherited:
            raise AttributeError(_not_own(state_cls, name))
        try:
            static = inspect.getattr_static(state_cls, name)
        except AttributeError:
            raise AttributeError(f"{state_cls.__name__} has no attribute {name!r}") from None
        from reflex.event import EventHandler

        if isinstance(static, property):
            return static.fget(self)
        if isinstance(static, EventHandler):
            raise AttributeError(
                f"{state_cls.__name__}.{name} is an event handler. Put shared logic in a helper method "
                f"whose name starts with '_' and call that instead."
            )
        computed = getattr(static, "fget", None)
        if computed is not None:
            return computed(self)
        if inspect.isfunction(static):
            return types.MethodType(static, self)
        found = getattr(state_cls, name)
        from reflex.vars.base import Var

        if isinstance(found, Var):
            raise AttributeError(_not_own(state_cls, name))
        return found

    def __setattr__(self, name: str, value: Any) -> None:
        values = object.__getattribute__(self, "_values")
        if name not in values:
            state_cls = object.__getattribute__(self, "_cls")
            raise AttributeError(f"{state_cls.__name__} has no field {name!r}; declare it on the state to assign it")
        values[name] = value

    def changed(self) -> dict[str, Any]:
        """The fields whose value differs from the last merge (assignments and in-place changes)."""
        values = object.__getattribute__(self, "_values")
        base = object.__getattribute__(self, "_base")
        return {name: value for name, value in values.items() if _differs(value, base.get(name))}

    def rebase(self, values: dict[str, Any]) -> None:
        """Start again from ``values`` (the live state's fields after a merge)."""
        object.__setattr__(self, "_values", values)
        object.__setattr__(self, "_base", copy.deepcopy(values))


def merge(state: Any, draft: Draft) -> list[str]:
    """Write the draft's changed fields to ``state``, then refresh the draft from it -- all of them or none.

    Every value is copied first, and a private value is checked against what a person may keep, before any field is
    written; a field that still cannot be written puts the ones written before it back. So a step whose writes fail
    part way writes nothing, and its draft is not rebased."""
    from lex.lex_app.reflex.ui import private

    changed = draft.changed()
    copies = {name: copy.deepcopy(value) for name, value in changed.items()}
    held = private.fields(type(raw(state)))
    for name, value in copies.items():
        if name in held:
            private.check_room(raw(state), held[name], value)
    before: dict[str, Any] = {}
    try:
        for name, value in copies.items():
            before[name] = _value(raw(state), name)
            setattr(state, name, value)
    except BaseException:
        for name, value in reversed(list(before.items())):
            try:
                setattr(state, name, value)
            except Exception:  # noqa: BLE001 - putting back what was there: the first failure is the one told
                pass
        raise
    draft.rebase(snapshot(state))
    return list(changed)
