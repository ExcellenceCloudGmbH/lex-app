"""What the browser holds while a person edits: RFDS's client state, made safe to start from a state value.

Every client state lex.ui draws is made here (:func:`held_in_browser`), never with ``client_state`` directly, so a
start taken from the state can never lose its declaration again.
"""

from __future__ import annotations

from typing import Any

import reflex as rx


def _whole(value: Any) -> Any:
    """``value``, a state value carrying all its var data on itself (a converted one, ``State.x.to(str)``, carries
    none of its own: what it is built from does)."""
    if isinstance(value, rx.Var):
        return rx.Var(_js_expr=str(value), _var_type=value._var_type, _var_data=value._get_all_var_data())
    return value


def held_in_browser(prefix: str, start: Any) -> Any:
    """RFDS's client state (``useState`` where it is read or set) starting from ``start``, which may be a state value.

    Reflex's client state carries only its start's *own* var data, not what the start is built from: a state value
    converted for its input (``State.when.to(str)``) left the state's ``useContext`` out of the hook, so the hook read
    the state before the page declared it -- and a component Reflex memoizes on its own (a date's, a percent's input)
    never declared it at all ("ReferenceError: ... is not defined" in the browser). The start is handed over with its
    whole var data. (A setter bound to a state value, ``set_value(State.x)``, already carries the value's.)
    """
    from rfds.components.inputs._shared import client_state

    return client_state(prefix, _whole(start))
