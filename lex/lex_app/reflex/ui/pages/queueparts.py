"""The table of a ``@ui.queue``: its rows with their status, the progress, Start, Stop and Retry."""

from __future__ import annotations

import dataclasses
from typing import Any, ClassVar

import reflex as rx
from reflex_base.vars.base import VarData

from lex.lex_app.reflex.data import RowsNotStored
from lex.lex_app.reflex.ui.pages.parts import Build, Part, say

#: Queue key -> what its tables show: ``{"handler", "fields", "requires"}`` -- ``requires`` per page route (``""``: a
#: part built without one) -- recorded when a ``ui.queue_table`` is built. The browser names a queue by its key; only
#: a queue a table was built for is read, under the requirements of the page the tab shows.
_TABLES: dict[str, dict] = {}


class QueueView(RowsNotStored, rx.State):
    """The rows of the queues shown on the page, with their statuses: data, sent to the browser, never stored.

    The queues shown (``_keys``) are kept; their rows are read again from the server's memory when the stored state
    left them out (``restore``, sent once the page is hydrated again).
    """

    rows_not_stored: ClassVar[bool] = True
    _NOT_STORED: ClassVar[dict] = {"queues": dict}
    #: Queue key -> ``{"rows": [{"_key", "_status", "_words", <the table's fields>}], "total", "waiting", "running",
    #: "done", "failed", "stopped", "error"}``.
    queues: dict[str, dict[str, Any]] = {}
    _keys: list[str] = []

    async def _show(self) -> None:
        from lex.lex_app.reflex.ui import context, queues

        session = await context.resolve(self)
        shown: dict[str, dict] = {}
        for key in self._keys:
            table = _TABLES.get(key)
            entry = queues.view(session.tab, session.user.id, key, table["fields"]) if table else None
            previous = dict(self.queues).get(key) or {}
            if entry is None and previous.get("error"):
                entry = dict(previous)            # a failed read stays said until the rows are read
            if entry is not None:
                shown[key] = entry
        self.queues = shown
        self._rows_dropped = False

    @rx.event
    async def open(self, key: str):
        """A queue's table appeared: its rows are read now, as the person, with the statuses its last run left (while
        a run goes, the rows that run holds)."""
        from lex.lex_app.reflex.ui import context, handlers, queues, rows

        table = _TABLES.get(key)
        if table is None:
            return
        if key not in self._keys:
            self._keys = [*self._keys, key]
        session = await context.resolve(self)
        if not queues.running(session.tab, session.user.id, key):
            handler = table["handler"]
            try:
                requires = await _requires_here(self, table["requires"])
                if requires:                                  # the page's: asked before its rows are read
                    session_failure = (await handlers._session(self, requires))[1]
                    if session_failure is not None:
                        raise session_failure
                options = handler.fn.__ui_options__["queue"]
                source = queues.source_of(handler.state, options["source"])
                owner = await self.get_state(source.state)
                read = await rows.read(source, owner, draft=rows.copy_of(owner))
                queues.put(session.tab, session.user.id, key, read, options["key"], fields=table["fields"])
            except Exception as exc:  # noqa: BLE001 - said in the table's place, with a reference when unexpected
                message = handlers._classify(key, exc, user=session.user.id).message
                self.queues = {**dict(self.queues), key: {"rows": [], "total": 0, "error": message}}
                return
        await self._show()

    @rx.event
    async def load(self, key: str = ""):
        """Show the queues' rows as the server holds them now (``key``: one more to show)."""
        if key and key in _TABLES and key not in self._keys:
            self._keys = [*self._keys, key]
        await self._show()
        yield          # an async generator, as RowsNotStored.restore reads it (``async for _ in self.load()``)


async def _requires_here(state: Any, by_route: dict) -> tuple:
    """The requirements of the queue's table on the page the tab shows; on a page lex.ui did not build it for, every
    page's requirements together (the strictest reading)."""
    from lex.lex_app.reflex.ui.state import State

    page = (await state.get_state(State))._ui_page
    if page in by_route:
        return tuple(by_route[page])
    return tuple(dict.fromkeys(one for found in by_route.values() for one in found))


_TONE = {"waiting": "neutral", "running": "info", "done": "success", "failed": "danger", "stopped": "warning"}
_WORD = {"waiting": "Waiting", "running": "Running", "done": "Done", "failed": "Failed", "stopped": "Stopped"}


@dataclasses.dataclass(eq=False)
class QueueTable(Part):
    handler: Any
    columns: tuple = ()
    start: Any = "Start"
    empty: Any = None
    visible: Any = None
    confirm: Any = None                 # the question asked before Start, Continue and each Retry

    def _render(self, ctx: Build) -> rx.Component:
        import rfds
        from rfds.components.tables.cells import render_value, td, tr
        from rfds.components.tables.sort_header import header_label

        from lex.lex_app.reflex.ui import runs
        from lex.lex_app.reflex.ui.pages import table_parts, tables, vocab
        from lex.lex_app.reflex.ui.pages.tables import restorer

        key = runs.key_of(self.handler)
        cols = [c if isinstance(c, tables.Column) else tables.Column(str(c)) for c in self.columns]
        if not cols:
            raise ctx.fail(f"`ui.queue_table({key})` has no columns.",
                           "Name the fields of a row to show: `columns=[\"name\"]`; the status comes with it.")
        for c in cols:
            if c.show is not None or c.open or c.kind == "status":
                raise ctx.fail(f"the column `{c.key}` of `ui.queue_table({key})` is drawn by a function, opens a "
                               "page or is a status: a queue's table shows its rows' values and its own status.",
                               "Show the field's value: `ui.column(\"name\")`; the row's status is the table's.")
        specs = table_parts._detail_specs(dataclasses.replace(tables.Table(None), expand_columns=tuple(cols)))
        fields = tuple(dict.fromkeys([c.key for c in cols] + [c.currency for c in cols
                                                                if c.currency and not tables._CODE.fullmatch(c.currency)]))
        previous = _TABLES.get(key) or {"fields": (), "requires": {}}
        _TABLES[key] = {"handler": self.handler, "fields": tuple(dict.fromkeys([*previous["fields"], *fields])),
                        "requires": {**previous["requires"], ctx.route or "": tuple(ctx.requires or ())}}
        entry = QueueView.queues.get(key, {})
        rows = entry["rows"].to(list[dict])
        total, done = entry["total"].to(int), entry["done"].to(int)
        failed, stopped = entry["failed"].to(int), entry["stopped"].to(int)
        error = entry["error"].to(str)
        going = runs.running(self.handler)
        handled = done + failed
        percent = rx.Var(_js_expr=f"(({total!s}) > 0 ? Math.round(({handled!s}) * 100 / ({total!s})) : 0)",
                         _var_type=int, _var_data=VarData.merge(total._get_all_var_data(), handled._get_all_var_data()))
        counted = say("{done, number} of {total, number} done", done=done, total=total)
        at = ctx.at("queue")
        asks = self.confirm
        # Start, Continue and each Retry only while the tab's stored mark says no run goes: the mark is the tab's,
        # seen by every backend process, so a reconnect to a process that does not hold the run never offers a
        # second run of the same rows (the server refuses one sent anyway).
        start = vocab.button(self.start, self.handler, "", confirm=asks, visible=~going).build(at)   # "": every row
        stop = rfds.button(say("Stop"), intent="secondary", on_click=runs.cancel(self.handler))
        rest = vocab.button("Retry all failed", self.handler, "failed", visible=~going & (failed > 0), confirm=asks)
        again = vocab.button("Continue", self.handler, "rest", visible=~going & (stopped > 0), confirm=asks)
        # One line, as a table's toolbar: how far the run is on the left, the buttons on the right.
        head = rfds.cluster(
            rfds.cluster(rx.el.span(counted, custom_attrs={"data-lex-queue-count": "true"}),
                         rx.cond(failed > 0, vocab.badge(say("{failed, number} failed", failed=failed),
                                                          tone="danger")), gap="2"),
            rfds.cluster(start, rx.cond(going, stop), rest.build(at), again.build(at), gap="2"),
            gap="2", justify="between")
        bar = rx.cond(going, rfds.progress_bar(percent, label=say("{done, number} of {total, number}",
                                                                  done=handled, total=total)))
        row_at = ctx.at("queue", "row")
        retry = vocab.Button

        def line(row: Any) -> rx.Component:
            status = row["_status"].to(str)
            badge = rx.match(status, *[(word, vocab.badge(say(_WORD[word]), tone=_TONE[word])) for word in _WORD],
                             rx.fragment())
            again_row = retry("Retry", self.handler, args=(rx.Var.create("row:") + row["_key"].to(str),),
                              visible=(status == "failed") & ~going, confirm=asks).build(row_at)
            return tr(*[render_value(spec, row) for spec in specs], td(badge), td(rx.text(row["_words"].to(str))),
                      td(again_row))

        head_cells = [rx.el.th(header_label(spec), scope="col", class_name="rt-TableCell rt-TableColumnHeaderCell"
                               + (" rfds-num" if spec.get("align") == "end" else ""))     # a number's, on the right
                      for spec in specs]
        head_cells += [rx.el.th(say("Status"), scope="col", class_name="rt-TableCell rt-TableColumnHeaderCell"),
                       rx.el.th(say("Result"), scope="col", class_name="rt-TableCell rt-TableColumnHeaderCell"),
                       rx.el.th(rx.el.span(say("Actions"), class_name="rfds-sr-only"), scope="col",
                                class_name="rt-TableCell rt-TableColumnHeaderCell")]
        caption = ctx.caption if (isinstance(ctx.caption, rx.Var) or ctx.caption) else say(_words_of(self.handler))
        table = rx.el.table(rx.el.caption(say(caption) if isinstance(caption, str) else caption,
                                          class_name="rfds-sr-only"),
                            rx.el.thead(tr(*head_cells), class_name="rt-TableHeader"),
                            rx.el.tbody(rx.foreach(rows, line), class_name="rt-TableBody"),
                            class_name="rt-TableRootTable", custom_attrs={"data-lex-queue": key})
        # Drawn as RFDS's data table is: its frame, header band, row height and cell padding.
        table = rx.el.div(rx.el.div(rx.el.div(table, class_name="rt-TableRoot rt-r-size-1 rt-variant-surface"),
                                    class_name="rfds-data-table-scroll"), class_name="rfds-data-table")
        nothing = rx.el.p(say(self.empty if self.empty is not None else "There are no rows to run."),
                          class_name="rfds-field-hint")
        body = rx.cond(QueueView.queues.contains(key),
                       rx.cond(error != "", vocab.notice(error, tone="danger"), rx.cond(total > 0, table, nothing)),
                       rfds.skeleton(loading=True, variant="table"))
        return rx.box(rfds.stack(head, bar, body, gap="3"), restorer(QueueView), on_mount=QueueView.open(key),
                      width="100%")


def _words_of(handler: Any) -> str:
    """A queue named in words for screen readers: its function's name ("Read one")."""
    return handler.fn.__name__.replace("_", " ").strip().capitalize()


def queue_table(queue: Any, *, columns: Any, start: str = "Start", empty: Any = None, visible: Any = None,
                confirm: Any = None) -> QueueTable:
    """The rows of a ``@ui.queue`` with each one's status, the progress, Start, Stop and Retry.

    One row per row of the queue's source, with ``columns=`` (field names or ``ui.column(...)``, as a table's), then
    its status -- Waiting, Running, Done, Failed, Stopped -- and its result in words (the sentence the function
    returned, or why it failed), drawn as any table's rows are. Above them, on one line as a table's toolbar: "3 of
    12 done" and how many failed, then ``start=`` (the words of the button that runs every row, "Start" by default),
    Stop while it runs, Retry all failed (the failed rows run again) and Continue after a stop (every row not done);
    a progress bar under them while it runs. A failed row has its own Retry. The
    rows are read when the table appears and when a run starts, as the person; they reach the browser and are never
    stored with the state. ``confirm=`` asks before Start, Continue and each Retry, as a button's ``confirm=`` does: a
    question (``confirm="Send every letter?"``) or ``ui.confirm(...)``.

    ::

        ui.section("Files", ui.queue_table(Reader.read_one, columns=["name", ui.column("size", kind="number")],
                                           start="Read all"))

    Use it with ``@ui.queue`` only; a plain list of rows is a ``ui.table``. The table has no search, filters or
    paging: a queue holds at most 1,000 rows. The way out: a ``ui.table`` over a ``@ui.rows`` of your own that reads
    the statuses your job keeps in a field.
    """
    from lex.lex_app.reflex.ui import queues

    if not queues.is_queue(queue):
        raise TypeError(f"ui.queue_table() takes a @ui.queue handler: ui.queue_table(Reader.read_one, columns=[...]); "
                        f"got {queue!r}")
    if isinstance(columns, str):
        raise TypeError(f"ui.queue_table(columns=) takes a list of names: columns=[{columns!r}]")
    if not isinstance(start, str) or not start.strip():
        raise TypeError(f"ui.queue_table(start=) is the words of the button that runs every row; got {start!r}")
    if confirm is not None:
        from lex.lex_app.reflex.ui.pages import vocab

        if not isinstance(confirm, vocab.Confirm) and not (isinstance(confirm, str) and confirm.strip()):
            raise TypeError(f"ui.queue_table(confirm=) is the question asked before a run starts, "
                            f"confirm=\"Send every letter?\", or ui.confirm(...); got {confirm!r}")
        vocab.button(start, queue, confirm=confirm)       # checked as the buttons it asks before are
    cols = tuple(columns) if isinstance(columns, (list, tuple)) else (columns,)
    return QueueTable(queue, cols, start, empty, visible, confirm)
