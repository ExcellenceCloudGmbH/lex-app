"""A calculation's page at run time: the state ``ui.calculation`` makes, and what its handlers do.

Every read and write goes through lex-app's API as the signed-in user (``self.api``): the record is
created and its run started as the user, and the run is followed by reading the record until its
status settles. The page never talks to the process that runs the calculation, so it follows a run
the same way whether lex-app runs it in its own process or on a Celery worker. The reading is the
browser's: the run's view is a live part, whose ticker asks the view's own read (``watch``) to read
the record again every :data:`TICK_SECONDS` while the tab is visible and the run goes
(``State.ui_refresh``); no server loop waits on a run, so a view left open, or closed, holds no
thread of the server's. A reading that fails stays in the view, with the last values; the next tick
reads again.
Design: ``docs/superpowers/specs/2026-11-23-reflex-ui-pages-design.md`` (6.20).
"""

from __future__ import annotations

import dataclasses
import datetime
import decimal
from typing import Any
from urllib.parse import quote

from lex.lex_app.reflex.ui import handlers, results
from lex.lex_app.reflex.ui.state import State

#: Seconds between two readings of a running calculation: the run view's ticker, while the tab is visible.
TICK_SECONDS = 2
#: The run's log is read every this many readings of a running record, for the line the progress shows.
LOG_EVERY = 3

IN_PROGRESS, SUCCESS, ERROR = "IN_PROGRESS", "SUCCESS", "ERROR"
CANCELLED, ABORTED, NOT_CALCULATED = "CANCELLED", "ABORTED", "NOT_CALCULATED"

#: The query parameter that names a run on the calculation's page.
RUN = "run"


@dataclasses.dataclass(frozen=True)
class Plan:
    """What one calculation page's state needs to know: the model, the keys its form writes, and the
    page's ``requires=`` -- which its handlers require too, a project's ``@ui.rule`` among them."""

    model: Any
    keys: tuple[str, ...]
    requires: tuple = ()
    route: str = "/"                    # the page's route, as declared: where a run's address is built


def payload(values: dict) -> dict:
    """The form's values in the shapes lex-app's API takes: a decimal as text, a day or an instant as ISO."""
    out: dict = {}
    for name, value in values.items():
        if isinstance(value, decimal.Decimal):
            value = str(value)
        elif isinstance(value, (datetime.date, datetime.datetime)):
            value = value.isoformat()
        out[name] = value
    return out


def error_words(text: Any) -> str:
    """A calculation's error in its own words: what lex-app stored, without the traceback after it."""
    found = str(text or "").strip()
    if not found:
        return ""
    head = found.split("\n\nTraceback", 1)[0].split("\n\n", 1)[0].strip()
    return head or found.splitlines()[0].strip()


def newest_line(log: list) -> str:
    """The last line a run logged, as a sentence: Markdown's marks at its start taken off."""
    for entry in reversed(list(log or ())):
        for line in reversed(str(entry).splitlines()):
            line = line.strip().lstrip("#>-*").strip()
            if line:
                return line
    return ""


def _here(state: Any, route: str) -> str:
    """The page's own address: its route, with its route values from the page's parameters -- never the
    browser's path, which the browser could have changed."""
    import re

    return re.sub(r"\[([A-Za-z_][A-Za-z0-9_]*)\]",
                  lambda found: quote(str(state.params.get(found.group(1), "")), safe=""), route) or "/"


def _fill(state: Any, plan: Plan, record: dict) -> None:
    """The run's view fields from the record as lex-app's API answered it."""
    state.run = {name: record.get(name) for name in record if not str(name).startswith("lex_reserved")}
    state.run_status = str(record.get("is_calculated") or NOT_CALCULATED)
    state.run_name = str(record.get("short_description") or "")
    message = record.get("calculation_error_message", record.get("error_message", ""))
    state.run_error = error_words(message)


def _read(state: Any, plan: Plan, key: Any) -> dict:
    """The run ``key``, read as the user; a key that is no run is refused in words."""
    from lex.lex_app.reflex.data import LexApiError

    try:
        return state.api.get(plan.model, key)
    except LexApiError as exc:
        if exc.status == 404:
            raise results.Refuse(results.message("lex.ui.calculation.missing", "There is no run {run}.",
                                                 run=key)) from None
        raise


def state_name(plan: Plan, identity: tuple) -> str:
    """The state's class name, from what the page is (its model, title, fields and requires=), never from
    the order pages are built in: Reflex finds a stored state's class by its name in every process."""
    import hashlib

    from lex.lex_app.reflex.data import stable

    digest = hashlib.sha256(repr(stable((plan.model._meta.label_lower, plan.keys, plan.route, identity)))
                            .encode()).hexdigest()[:12]
    return f"Calculation_{plan.model._meta.model_name}_{digest}"


def make_state(plan: Plan, identity: tuple) -> type:
    """A ``ui.State`` for one calculation page, with its handlers: ``calculate``, ``open`` (the page's load),
    ``watch`` (the run view's read, sent by its ticker while the run goes), ``download`` (a file of the run) and
    ``stop``."""
    import reflex as rx  # noqa: F401 - Reflex builds the class's vars from its annotations

    name = state_name(plan, identity)
    pk = plan.model._meta.pk.name

    def calculate(self, values):
        record = self.api.create(plan.model, payload(values))
        key = record.get(pk)
        # A calculate_on_create model was started by its create: the answer is IN_PROGRESS, or -- a fast
        # run -- already SUCCESS or ERROR. Only a record nothing started is started here.
        if record.get("is_calculated") in (None, "", NOT_CALCULATED):
            self.api.calculate(plan.model, key)
        return results.goto(f"{_here(self, plan.route)}?{RUN}={quote(str(key), safe='')}")

    def _settle(self, record: dict) -> None:
        """The run's fields from ``record``; its whole log once it has settled, else its newest line now and
        then (every :data:`LOG_EVERY` readings)."""
        _fill(self, plan, record)
        if self.run_status != IN_PROGRESS:
            self.run_log = list(self.api.log(plan.model, self.run_id))
            return
        if self._run_reads % LOG_EVERY == 0:             # the log, for its newest line: every few readings
            self.run_note = newest_line(self.api.log(plan.model, self.run_id)) or self.run_note
        self._run_reads += 1

    def open(self):  # noqa: A001 - the page's load, named as every page's
        """The run the address names, as it stands (the page's load: a failure is the page's)."""
        key = self.params.get(RUN)
        if not key:
            return
        record = _read(self, plan, key)
        found = str(record.get(pk, key))
        if found != self.run_id:                        # another run: its own readings, its own line
            self._run_reads, self.run_note = 0, ""
        self.run_id = found
        _settle(self, record)

    def watch(self):
        """The run view's own read, which its ticker sends while the run goes: the record again, and its log
        once it settles. A run that has settled, or no run, reads nothing. A failure stays in the view."""
        if not self.run_id or self.run_status != IN_PROGRESS:
            return
        _settle(self, _read(self, plan, self.run_id))

    def download(self, field: str):
        from django.db import models

        found = next((one for one in plan.model._meta.concrete_fields if one.name == field), None)
        if not isinstance(found, models.FileField):
            raise results.Refuse(f"{field} is not a file of {plan.model.__name__}.")
        stored = str(_read(self, plan, self.run_id).get(field) or "")
        if not stored:
            raise results.Refuse(results.message("lex.ui.calculation.no_file", "This run has no file here."))
        got = self.api.file(plan.model, self.run_id, field)
        if got.get("url"):
            return results.download(url=got["url"])
        return results.download(data=got["data"], filename=stored.rstrip("/").rsplit("/", 1)[-1])

    def stop(self):
        from lex.lex_app.reflex.data import LexApiError

        try:
            report = self.api.update(plan.model, self.run_id, {"cancel": "true"})
        except LexApiError as exc:
            if exc.status != 409:
                raise
            reason = exc.detail.get("reason", "") if isinstance(exc.detail, dict) else ""
            if reason == "not_in_progress":
                raise results.Refuse(results.message("lex.ui.calculation.ended", "The run has already ended.")) from None
            raise results.Refuse(results.message(
                "lex.ui.calculation.unstoppable",
                "This run cannot be stopped: lex-app runs it in its own process, where a run goes on to its "
                "end. A run on a worker can be stopped.")) from None
        self.run_status = str((report or {}).get("status") or CANCELLED)

    namespace: dict[str, Any] = {
        "__module__": __name__,
        "__qualname__": name,
        "__annotations__": {"run_id": str, "run": dict[str, Any], "run_status": str, "run_name": str,
                            "run_error": str, "run_log": list[str], "run_note": str, "_run_reads": int},
        "run_id": "", "run": {}, "run_status": "", "run_name": "", "run_error": "", "run_log": [], "run_note": "",
        "_run_reads": 0,
    }
    # Each handler requires what the page does: a user the page refuses cannot send its events either.
    requires = tuple(plan.requires) or None
    made = {"calculate": (lambda fn: handlers.action(fn, requires=requires), calculate),
            "open": (lambda fn: handlers.load(fn, requires=requires), open),
            "watch": (lambda fn: handlers.load(fn, requires=requires), watch),
            "download": (lambda fn: handlers.action(fn, requires=requires), download),
            "stop": (lambda fn: handlers.action(fn, requires=requires), stop)}
    for handler, (decorate, fn) in made.items():
        fn.__name__ = handler
        fn.__qualname__ = f"{name}.{handler}"
        fn.__module__ = __name__
        namespace[handler] = decorate(fn)
    cls = type(name, (State,), namespace)
    # Reachable by name, as a class written in this module would be: Reflex pickles state, and pickle
    # finds a class by its module and name. Every worker builds the same pages in the same order.
    globals()[name] = cls
    cls.__ui_plan__ = plan
    return cls


_STATES: dict[tuple, type] = {}


def state_for(plan: Plan, identity: tuple) -> type:
    """The state of the calculation page ``identity`` names (its model, title and fields); one per page."""
    key = (plan.model._meta.label_lower, plan.keys, plan.route, identity)
    found = _STATES.get(key)
    if found is None:
        found = _STATES[key] = make_state(plan, identity)
    return found
