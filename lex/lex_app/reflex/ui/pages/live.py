"""A live part (``live=`` on ``ui.section`` and ``ui.table``): a ticker in the browser, "Pause updates", the failure.

The ticker draws nothing. Every N seconds it sends its event -- while the tab is visible, the part is on screen and
it is not paused -- and nothing else: the server decides what a refresh reads and whether it may.
"""

from __future__ import annotations

from typing import Any

import reflex as rx
from reflex_base.components.component import field
from reflex_base.constants.compiler import Hooks
from reflex_base.event import EventHandler, no_args_event_spec
from reflex_base.vars.base import Var, VarData
from reflex_components_core.base.fragment import Fragment

from lex.lex_app.reflex.ui.pages.parts import say, slug

#: The fewest and the most seconds between two refreshes of a live part.
LIVE_MIN, LIVE_MAX = 2, 3600


def seconds_of(where: str, live: Any) -> int | None:
    """``live=`` checked: whole seconds from :data:`LIVE_MIN` to :data:`LIVE_MAX`, or ``None``."""
    if live is None:
        return None
    if isinstance(live, bool) or not isinstance(live, int) or not LIVE_MIN <= live <= LIVE_MAX:
        raise ValueError(f"{where}live=) is how many seconds pass between two reads while the part is watched: a "
                         f"whole number from {LIVE_MIN} to {LIVE_MAX}, such as live=10; got {live!r}")
    return live


class Ticker(Fragment):
    """Sends ``on_tick`` every ``every`` ms while the tab is visible, ``target`` (an element's id) is on screen -- any
    target when ``target`` is empty -- and ``paused`` is false. Draws nothing."""

    on_tick: EventHandler[no_args_event_spec] = field(doc="Time for the part to read again.")
    every: Var[int] = field(doc="Milliseconds between two ticks.")
    paused: Var[bool] = field(doc="No tick while true.")
    target: Var[str] = field(doc="The id of the element that must be on screen ('' for none).")

    @classmethod
    def create(cls, **props: Any) -> Any:
        from reflex_base.components.memoize_helpers import get_memoized_event_triggers

        made = super().create(**props)
        memo = get_memoized_event_triggers(made)
        if memo:
            made.event_triggers = {**made.event_triggers, **memo}
        return made

    def _exclude_props(self) -> list[str]:
        return [*super()._exclude_props(), *self.event_triggers.keys(), "every", "paused", "target"]

    def add_hooks(self) -> list:
        trigger = self.event_triggers.get("on_tick")
        if trigger is None:
            return []
        paused = Var.create(self.paused)
        target = Var.create(self.target)
        every = Var.create(self.every)
        code = (
            f"useEffect(() => {{ if ({paused}) return undefined; "
            f"const lexTimer = setInterval(() => {{ "
            f"if (document.visibilityState !== \"visible\") return; "
            f"const lexId = {target}; "
            f"if (lexId) {{ const lexNode = document.getElementById(lexId); if (!lexNode) return; "
            f"const lexBox = lexNode.getBoundingClientRect(); "
            f"const lexHigh = window.innerHeight || document.documentElement.clientHeight; "
            f"if ((lexBox.width === 0 && lexBox.height === 0) || lexBox.bottom <= 0 || lexBox.top >= lexHigh) return; }} "
            f"({Var.create(trigger)})(); }}, {every}); "
            f"return () => clearInterval(lexTimer); }}, [{paused}]);")
        return [Var(code, _var_data=VarData.merge(paused._get_all_var_data(), target._get_all_var_data(),
                                                  VarData(position=Hooks.HookPosition.POST_TRIGGER)))]


def ticker(event: Any, seconds: int, paused: Any, target: str = "") -> rx.Component:
    """A :class:`Ticker` sending ``event`` every ``seconds`` while ``target`` is on screen and not ``paused``."""
    return Ticker.create(on_tick=event, every=int(seconds * 1000), paused=paused, target=target)


def anchor(name: str) -> str:
    """The id of a live part's element, checked on screen before each refresh."""
    return "live-" + slug(name.replace(".", "-").replace("_", "-"))


def bar(paused: Any, pause: Any, problem: Any, again: Any, name: str) -> rx.Component:
    """Above a live part: the "Pause updates" switch, and the last refresh's failure with Try again.

    ``pause`` is a function of the switch's new value giving its event; ``problem`` the failure's words ('' when
    none); ``again`` the event of Try again; ``name`` names the switch's field.
    """
    import rfds

    from lex.lex_app.reflex.ui.pages.kinds import try_again

    # The switch's words stand beside it already: RFDS's side label would push it into a second column.
    switch = rfds.switch(checked=paused, on_change=pause, name=f"lex-live-{slug(name)}", label=say("Pause updates"),
                         size="sm", width="full")
    failure = rx.cond(problem != "", rfds.inline_message(problem, tone="danger", actions=[try_again(again)]))
    return rfds.stack(rfds.cluster(switch, gap="2"), failure, gap="2")


def follow_ticker() -> rx.Component:
    """lex-app's frame: ``State.ui_follow_tick`` every two seconds while the tab follows a run (``ui.follow``) and is
    visible; nothing otherwise."""
    from lex.lex_app.reflex.ui.follow import TICK_SECONDS
    from lex.lex_app.reflex.ui.state import State

    return ticker(State.ui_follow_tick, TICK_SECONDS, State.ui_following.length() == 0)
