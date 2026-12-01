"""``ui.export``: a card that prepares a file with a job, then offers it -- from the job's outcome and the staged file."""

from __future__ import annotations

import dataclasses
from typing import Any

import reflex as rx

from lex.lex_app.reflex.ui.pages.parts import Build, Part, say


@dataclasses.dataclass(eq=False)
class Export(Part):
    title: str
    about: Any
    prepare: Any
    visible: Any = None

    def _render(self, ctx: Build) -> rx.Component:
        import rfds

        from lex.lex_app.reflex.ui import handlers, runs
        from lex.lex_app.reflex.ui.pages import vocab
        from lex.lex_app.reflex.ui.pages.forms import job_progress
        from lex.lex_app.reflex.ui.pages.jobparts import OutcomeView
        from lex.lex_app.reflex.ui.pages.tables import restorer

        key = runs.key_of(self.prepare)
        at = ctx.at("export")
        if key in handlers._EXPORT_RECORD:          # the page that shows this record's card: learned as it is built
            where = ctx.route or ctx.address
            if not where:
                raise at.fail(
                    f"`ui.export(..., record={handlers._EXPORT_RECORD[key]!r})` is built outside a page lex-app builds "
                    "(a `ui.embed` in a page added with `app.add_page(fn)`), so lex-app cannot know the page that shows "
                    "the record.",
                    "Hand the page over with `app.add_page(ui.raw_build(fn, route=\"/funds/[key]\"), "
                    "route=\"/funds/[key]\")` or write it as a `lex_page`; or leave `record=` out.")
            handlers._EXPORT_ROUTES.setdefault(key, set()).add(where)
        named = handlers._EXPORT_STORED.get(key)
        if named is not None:
            owner, _ = handlers.job_handler(handlers._EXPORT_KEYS[key])
            if not callable(getattr(owner, named, None)):
                raise at.fail(f"`ui.export(stored={named!r})` names no method of {owner.__name__}.",
                              f"Define `def {named}(self):` on {owner.__name__}, returning "
                              "`ui.download(data=..., filename=...)` or `None`.")
        known = OutcomeView.endings.contains(key)
        ending = OutcomeView.endings[key]
        status = ending["status"].to(str)
        message = ending["message"].to(str)
        offered = known & (status == "done") & ending.contains("file")
        held = ending["file"].to(dict[str, Any])
        name = held["name"].to(str)
        size = held["size"].to(int)
        prepare = vocab.button("Prepare", self.prepare).build(at)
        again = vocab.button("Prepare again", self.prepare).build(at)
        download = rfds.button(say("Download"), intent="primary", on_click=OutcomeView.download(key))
        ready = rfds.stack(rx.text(say("{name} is ready ({size, number} bytes).", name=name, size=size)),
                           rfds.cluster(download, again, gap="2"), gap="2")
        ended = rfds.stack(
            rx.match(status,
                     ("failed", rfds.inline_message(message, tone="danger")),
                     ("stopped", rfds.inline_message(message, tone="warning")),
                     ("interrupted", rfds.inline_message(message, tone="warning")),
                     rx.text(message)),
            rfds.cluster(again, gap="2"), gap="2")
        shown = rx.cond(runs.running(self.prepare), job_progress(self.prepare),
                        rx.cond(offered, ready, rx.cond(known, ended, rfds.cluster(prepare, gap="2"))))
        about = rx.el.p(say(self.about), class_name="rfds-field-hint") if self.about is not None else rx.fragment()
        card = rfds.card(rfds.stack(about, shown, gap="3"), title=say(self.title))
        return rx.box(card, restorer(OutcomeView), on_mount=OutcomeView.load(key), width="100%")


def export(title: str, *, prepare: Any, about: Any = None, record: str | None = None, stored: str | None = None,
           visible: Any = None) -> Export:
    """A file prepared on request, then downloaded: a card with Prepare, its progress, Download and Prepare again.

    For a file that takes a while to make -- every signed PDF in one ZIP, a year's statements -- so the person starts
    it, keeps working, and takes it when it is ready. ``prepare=`` is a ``@ui.job(workspace=...)`` that stages the
    file and returns ``ui.download(file=area.stage_file(...))``::

        EXPORTS = ui.workspace("exports")

        class Signed(ui.State):
            @ui.job(workspace=EXPORTS)
            def build_zip(self):
                data = zip_of(signed_pdfs(self.user))             # your own code
                return ui.download(file=self.workspace(EXPORTS).stage_file("signed.zip", data))

        ui.export("Signed documents", about="All signed PDFs in one ZIP.", prepare=Signed.build_zip)

    The card shows Prepare; while the job runs, its progress and Stop; then the file's name with Download and Prepare
    again; a failure or a stop in its words, with Prepare again. Its state is the job's latest outcome and the staged
    file, nothing else: a file that was removed, or went with its area (idle, sign-out, a restart), is no longer
    offered. The file is not sent when the job ends; Download asks the server for a fresh link to the person's own
    file (anyone else gets "not found"). For a file made in a moment, return ``ui.download(...)`` from a button's
    handler instead. The way out: ``ui.outcome(job)`` and your own buttons in a ``ui.custom_block``.

    ``record="key"`` binds the file to the record the page shows -- ``key`` names the page's parameter
    (``/funds/[key]``): the outcome is kept with that parameter's value as the server read the address when the
    job started, offered only while the page shows that record, and dropped (its file removed) when the card opens on
    another one. ``stored="_stored_report"`` names a method of the job's own state (start it with ``_``: it is no
    handler) that offers a file stored earlier -- a report made yesterday -- without running the job: called on the
    server as the person, under the job's ``requires=``, when the card opens with nothing to offer; it returns
    ``ui.download(data=..., filename=...)`` or ``None`` (nothing stored: Prepare shows). What it assigns to ``self``
    is dropped. The file it returns is staged in the job's area and offered as a prepared one, with Prepare again::

        @ui.page("/funds/[key]", requires=ui.read(Fund))
        def fund():
            return ui.record(title=FundState.name, load=FundState.open, sections=[ui.section(
                "Report", ui.export("Report", prepare=FundState.make_report, record="key", stored="_stored_report"))])
    """
    from lex.lex_app.reflex.ui import handlers, runs

    if not isinstance(title, str) or not title.strip():
        raise TypeError(f"ui.export() takes its title first, the file's name in words: ui.export(\"Signed documents\", "
                        f"prepare=...); got {title!r}")
    fn = getattr(prepare, "fn", prepare)
    if getattr(fn, "__ui_kind__", "") != "job":
        raise TypeError(f"ui.export(prepare=) takes the @ui.job that stages the file; got {prepare!r}")
    key = runs.key_of(prepare)
    if key not in handlers._JOB_WORKSPACE:
        raise TypeError(f"ui.export(prepare={key}): the job is declared without workspace=, so its file and outcome "
                        f"are kept nowhere. Declare @ui.job(workspace=...), stage the file in that area and return "
                        f"ui.download(file=...).")
    if record is not None:
        if not (isinstance(record, str) and record.isidentifier()):
            raise TypeError(f"ui.export(record=) names the page parameter that says which record the page shows "
                            f"(record=\"key\" for /funds/[key]); got {record!r}")
        if handlers._EXPORT_RECORD.get(key, record) != record:
            raise ValueError(f"ui.export(prepare={key}) is bound to the page parameter "
                             f"{handlers._EXPORT_RECORD[key]!r} already; one job's outcome belongs to one record kind.")
    if stored is not None:
        if callable(stored) or not (isinstance(stored, str) and stored.isidentifier()):
            raise TypeError(f"ui.export(stored=) is the name of a method of the job's state that offers a file stored "
                            f"earlier (stored=\"_stored_report\"), never a handler; got {stored!r}")
        if not stored.startswith("_"):
            raise TypeError(f"ui.export(stored={stored!r}): start the method's name with _ -- a public method of a "
                            f"state is an event handler the browser could call.")
        if handlers._EXPORT_STORED.get(key, stored) != stored:
            raise ValueError(f"ui.export(prepare={key}) offers a stored file through "
                             f"{handlers._EXPORT_STORED[key]!r} already.")
    handlers._PREPARED.add(key)
    if record is not None:
        handlers._EXPORT_RECORD[key] = record
    if stored is not None:
        handlers._EXPORT_STORED[key] = stored
        handlers._EXPORT_KEYS[key] = handlers.load_id(prepare)
    return Export(title, about, prepare, visible)
