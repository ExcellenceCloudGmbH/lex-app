"""Page parts of a job: its latest outcome (``ui.outcome``)."""

from __future__ import annotations

import dataclasses
from typing import Any, ClassVar

import reflex as rx

from lex.lex_app.reflex.data import RowsNotStored
from lex.lex_app.reflex.ui.pages.parts import Build, Part


class OutcomeView(RowsNotStored, rx.State):
    """The outcomes shown on the page: personal words, sent to the browser, never stored with the state.

    The jobs shown (``_keys``) are kept; their endings are read again from the person's area when the
    stored state left them out (``restore``, sent by ``tables.restorer`` when the page is hydrated).
    """

    rows_not_stored: ClassVar[bool] = True
    _NOT_STORED: ClassVar[dict] = {"endings": dict}
    #: Job key -> ``{"status", "message", "reference", "ended"}`` (``workspace.Ending.as_dict``).
    endings: dict[str, dict[str, str]] = {}
    _keys: list[str] = []

    @rx.event
    async def load(self, key: str = ""):
        """Read the latest outcome of each job shown (``key``: one more to show)."""
        from lex.lex_app.reflex.ui import context, handlers, workspace
        from lex.lex_app.reflex.ui.state import State

        if key and key not in self._keys:
            self._keys = [*self._keys, key]
        session = await context.resolve(self)       # the tab and person a job's area is kept for, as the job saw them
        tab, owner = session.tab, session.user.id
        interrupted = dict((await self.get_state(State)).ui_interrupted)
        shown: dict[str, dict[str, str]] = {}
        for one in self._keys:
            name = handlers._JOB_WORKSPACE.get(one)
            ending = workspace.ending_of(workspace.find(name, tab=tab, owner=owner) if name else None, one)
            if ending is not None:
                shown[one] = ending.as_dict()
            elif one in interrupted:
                shown[one] = {"status": "interrupted", "message": interrupted[one], "reference": "", "ended": ""}
        self.endings = shown
        self._rows_dropped = False
        yield          # an async generator, as RowsNotStored.restore reads it (``async for _ in self.load()``)


_TONE = {"done": "success", "failed": "danger", "stopped": "warning", "interrupted": "warning"}
_WORD = {"done": "Done", "failed": "Failed", "stopped": "Stopped", "interrupted": "Interrupted"}


@dataclasses.dataclass(eq=False)
class Outcome(Part):
    key: str
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        from lex.lex_app.reflex.ui.pages.parts import say
        from lex.lex_app.reflex.ui.pages.tables import restorer

        ending = OutcomeView.endings[self.key]
        status = ending["status"].to(str)
        # The reference is inside the message ("Something went wrong. Reference: X"): not shown twice.
        shown = rfds.cluster(
            rx.match(status, *[(word, rfds.lozenge(say(_WORD[word]), tone=_TONE[word])) for word in _WORD],
                     rx.fragment()),
            rx.text(ending["message"].to(str)),
            gap="2",
        )
        return rx.box(
            rx.cond(OutcomeView.endings.contains(self.key), shown, rx.fragment()),
            restorer(OutcomeView),
            on_mount=OutcomeView.load(self.key),
            width="100%",
        )


def outcome(job: Any, *, visible: Any = None) -> Outcome:
    """The latest outcome of ``job`` (a ``@ui.job`` declared with ``workspace=``): a status badge and its message.

    Done, failed (with its incident reference), stopped (with the job's own words) or interrupted by a
    server restart. It reaches the browser and is never stored with the state.
    """
    from lex.lex_app.reflex.ui import handlers, runs

    fn = getattr(job, "fn", job)
    if getattr(fn, "__ui_kind__", "") != "job":
        raise TypeError(f"ui.outcome() takes a @ui.job; got {job!r}")
    key = runs.key_of(job)
    if key not in handlers._JOB_WORKSPACE:
        raise TypeError(f"ui.outcome({key}): the job is declared without workspace=, so no outcome is recorded. "
                        f"Declare @ui.job(workspace=...), or show ui.failed({key}) and ui.running({key}).")
    return Outcome(key, visible)
