"""What a lex.ui handler returns or yields, and the refusal it may raise."""

from __future__ import annotations

import dataclasses
from typing import Any

TONES = ("info", "success", "warning", "error")

#: Tests set this to a list: :func:`to_events` then also records the values it converts.
RECORDER: list | None = None


class Refuse(Exception):
    """An expected refusal: ``message`` is shown to the user as written, and nothing is logged.

    ``title`` is an optional short heading above it: ``ui.Refuse("No order in this region has an
    invoice.", title="Nothing to export")``. A form's handler's refusal is shown in the form, above
    its submit button, until the form is sent again; elsewhere it is a toast, headed by the title.
    It refuses whatever its words: without a message its title is the sentence, and without either
    (``ui.Refuse(self.reason)`` with an empty reason) lex-app's standard sentence, "This cannot be done.".

    ``action=`` offers one button with the refusal, written as a toast's is:
    ``ui.Refuse("Your session has ended.", action=ui.button("Reload page", Desk.reload))``. It is drawn wherever the
    refusal shows -- in the toast of a press, in a table whose read it refused, in a section or part whose load it
    refused, and on a page a rule refused (a ``@ui.rule`` may return or raise it) -- and runs as its button would:
    the handler's own ``requires=`` and refusals, on the server. It asks nothing first (no ``confirm=``, ``ask=``,
    ``opens=``), and its values are plain (text, numbers, true/false).

    ``fields=`` draws a check the server made -- or another system's finding -- at the field it is about, as the
    field's own problem: ``ui.Refuse("", fields={"email": "This address is taken.", "steps.valuation": "After the
    period."})`` from a form's submit, a dialog's or a button beside the submit. A name is a field's key, or a
    ``ui.field_rows`` row as ``"<rows key>.<row key>"``; one the form does not hold is logged and marks nothing.
    Without words of its own, "Check the marked fields." stands above the submit.
    """

    def __init__(self, message: str, *, title: str = "", action: Any = None, fields: Any = None):
        if not isinstance(title, str):
            raise TypeError(f"ui.Refuse(title=) is a short text, such as title=\"Nothing to export\"; got {title!r}")
        if fields is not None and not (isinstance(fields, dict) and all(
                isinstance(name, str) and isinstance(text, str) for name, text in fields.items())):
            raise TypeError(f"ui.Refuse(fields=) is {{field key: its words}}, a ui.field_rows row as "
                            f"\"<rows key>.<row key>\": fields={{\"email\": \"This address is taken.\"}}; got {fields!r}")
        #: ``fields=``: each named field's own problem, drawn at it in the form that was sent.
        self.fields = dict(fields or {})
        if not str(message or "").strip() and not title and self.fields:
            message = globals()["message"]("lex.ui.refuse.fields", "Check the marked fields.")
        super().__init__(message)
        self.message = str(message)
        self.title = title
        #: (its words, the handler, the values passed to it), or ``()``: the button the refusal offers.
        self.action = _toast_action(action, "ui.Refuse(action=)", plain=True) if action is not None else ()


class NotFound(Refuse):
    """What a load raises when the thing its page is about does not exist: lex-app's not-found page.

    ``raise ui.NotFound()`` in a page's load shows lex-app's not-found page for that address, as a page that does
    not exist does; ``ui.NotFound("This report no longer exists.")`` says why in its own words. Raised in a
    section's load the sentence shows in the section's place; in an action or a job it is a toast. Use it instead
    of sending the browser to ``/404`` by hand; ``ui.Refuse`` stays "refused, in these words". A record lex-app's
    API does not find (``ui.ApiError`` with ``status == 404``) is a refusal until the load raises this for it.
    """

    def __init__(self, message: str = "", *, title: str = ""):
        super().__init__(message or _not_found_words(), title=title)


def _not_found_words() -> str:
    return message("lex.ui.not_found", "This does not exist, or no longer does.")


@dataclasses.dataclass(frozen=True)
class Goto:
    path: str
    replace: bool = False


@dataclasses.dataclass(frozen=True)
class Toast:
    message: str
    tone: str = "info"
    description: str = ""
    link: tuple = ()                    # (its words, the address, whether it leaves the dashboards)
    action: tuple = ()                  # (its words, the handler, the values passed to it): ``action=ui.button``
    #: A refusal's button kept on the server (``ui.Refuse(action=)``): its place, ``toast:<n>``; the toast's close
    #: drops it (``State.ui_offer_drop``).
    offer: str = ""


@dataclasses.dataclass(frozen=True)
class Download:
    url: str | None = None
    filename: str | None = None
    data: Any = None
    media_type: str | None = None
    #: ``ui.download(file=)``: the staged file's handle (a job a ``ui.export`` prepares keeps it with its outcome).
    file: Any = None


class Refresh(list):
    """What ``ui.refresh`` returns: the Reflex events that make those tables read again.

    A list of events, so a handler written in raw Reflex can return it as it is.
    """

    handlers: tuple = ()


@dataclasses.dataclass(frozen=True)
class ScrollTo:
    """What ``ui.scroll_to`` returns: the page's element to bring into view."""

    target: str


@dataclasses.dataclass(frozen=True)
class Progress:
    fraction: float
    message: str = ""


@dataclasses.dataclass(frozen=True)
class Script:
    """What ``ui.script`` returns: a script the browser runs, and the handler its result goes to."""

    code: str
    callback: Any = None


def script(code: str, callback: Any = None) -> Script:
    """A script the browser runs after the handler: ``return ui.script("window.print()")``.

    For what only the browser can do -- print, copy to the clipboard, focus a field, read the window's size. With
    ``callback=State.got_size`` the script's value is handed to that handler of a state (a raw ``@rx.event``, a
    ``@ui.custom``, or a lex.ui ``@ui.action`` taking it): ``ui.script("window.innerWidth", callback=Layout.width)``.
    The value comes back from the browser: the handler checks it. It is Reflex's ``rx.call_script``, which a lex.ui
    handler may also return as it is; a script never decides what is allowed. The text is code the browser runs: never
    put a person's value or one from the database into it by joining text (``f"alert('{name}')"`` runs what the value
    says). Write a value in with ``json.dumps``: ``ui.script(f"navigator.clipboard.writeText({json.dumps(text)})")``.
    """
    if not isinstance(code, str) or not code.strip():
        raise TypeError(f"ui.script() takes the script to run, as text: ui.script(\"window.print()\"); got {code!r}")
    if callback is not None:
        from reflex.event import EventHandler

        if not isinstance(callback, EventHandler) or not callback.state_full_name:
            raise TypeError(f"ui.script(callback=) is a handler of a state, given itself (callback=Layout.width), "
                            f"which receives the script's value; got {callback!r}")
        if getattr(callback.fn, "__ui_kind__", "") in ("rows", "load"):
            raise TypeError(f"ui.script(callback=) got the @ui.{callback.fn.__ui_kind__} handler "
                            f"{callback.fn.__ui_key__}: a table or a page reads it. Give a @ui.action or a raw handler "
                            f"that takes the script's value.")
    return Script(code, callback)


@dataclasses.dataclass(frozen=True)
class Follow:
    """What ``ui.follow`` returns: the job whose run, going in another tab, the page shows."""

    key: str


def follow(job: Any) -> Follow:
    """What a ``@ui.load`` returns to show the person's run of ``job`` going in another tab, until it ends.

    ``return ui.follow(Exports.build)``: when the person has a run of that ``@ui.job`` going in another tab of the
    dashboards (this server process), this page shows it as its own -- the job's button spinning, a form's progress,
    ``ui.running``/``ui.progress_of`` -- and Stop here stops it. lex-app's frame asks every two seconds; when the run
    has ended the follow ends and the load runs again, so the page shows what the run produced. With no such run it
    does nothing. Another person's runs are never shown. The way out: a ``@ui.custom`` that reads your own record of
    the run.
    """
    fn = getattr(job, "fn", job)
    if getattr(fn, "__ui_kind__", "") != "job":
        raise TypeError(f"ui.follow() takes a @ui.job: return ui.follow(Exports.build) from a @ui.load; got {job!r}")
    from lex.lex_app.reflex.ui import runs

    return Follow(runs.key_of(job))


@dataclasses.dataclass(frozen=True)
class OpenDialog:
    """What ``ui.open_dialog`` returns: the declared dialog to open after the handler, and its values."""

    dialog: Any
    values: tuple = ()


def open_dialog(dialog: Any, *values: Any) -> OpenDialog:
    """What an action or a job returns to open a ``ui.dialog`` after it, as a follow-up question:
    ``return ui.open_dialog(NOTIFY, order_id)``.

    The dialog opens as its button's ``opens=`` would open it, on the page the person is on: its ``check=`` runs
    first with ``values`` (a refusal is a toast, and nothing opens), it gets its one-time key, its submit receives
    ``values`` then what was entered, by spending that key (also without ``check=``: its event sent straight runs
    nothing). The values stay on the server -- they never cross the browser -- and a dialog listed in ``overlays=``
    opens only this way: a browser's event naming it opens nothing (another page's ``opens=`` button may open the
    same dialog only with values written in the page, unless the dialog has ``check=``). The page must
    hold the dialog: a button with ``opens=`` it, or ``overlays=[NOTIFY]`` on the page (``ui.record``, ``ui.list``,
    ``ui.form``, ``ui.calculation``); a dialog the page does not hold opens nothing, the person reads lex-app's
    standard sentence and the log says which. Use it for a question that only makes sense after the work (notify
    the customer of the order just added); for a question before it, give the button ``confirm=`` or ``opens=``.
    The way out: a raw ``rfds.dialog`` opened by a flag an ``@ui.custom`` handler sets.
    """
    from lex.lex_app.reflex.ui.pages import dialogs

    if not isinstance(dialog, dialogs.Dialog):
        raise TypeError(f"ui.open_dialog() takes a ui.dialog(...) declared once, then the dialog's values: "
                        f"`return ui.open_dialog(NOTIFY, order_id)`; got {dialog!r}")
    return OpenDialog(dialog, tuple(values))


def goto(path: str, *, replace: bool = False) -> Goto:
    """Send the browser to ``path``: a page of the dashboards (``"/tickets/1"``, ``"?step=2"``) or an
    ``http(s)://`` address.

    Anything else is refused here, before it reaches a browser: ``javascript:``, ``mailto:``, ``//host``,
    ``/\\host``, an address with a tab or a newline -- so ``ui.goto(row["website"])`` never runs what the
    data holds. A path stays a page change; an outside address loads the whole page. ``replace=True`` replaces
    the current entry of the browser's history instead of adding one, so Back skips the page left.
    """
    from lex.lex_app.reflex.ui.pages.links import safe_target

    if safe_target(path) is None:
        raise ValueError(f"ui.goto() takes a path of the dashboards such as '/tickets/1' (or '?step=2'), or an "
                         f"http:// or https:// address; got {path!r}. Check an address from data before going to it.")
    return Goto(path, bool(replace))


@dataclasses.dataclass(frozen=True)
class Results:
    """What ``ui.results`` returns: one line per item, shown in a dialog after the run."""

    title: str
    items: tuple                        # ({"label", "tone", "text"}, ...)


def _items(items: Any, where: str, label: bool) -> tuple:
    """``items`` checked: dicts with a ``tone`` of :data:`TONES` and a ``text`` (and a ``label``), as plain dicts."""
    given = list(items) if isinstance(items, (list, tuple)) else None
    keys = ("label", "tone", "text") if label else ("tone", "text")
    shape = "{" + ", ".join(f'"{key}": ...' for key in keys) + "}"
    if given is None:
        raise TypeError(f"{where} takes a list of {shape}; got {items!r}")
    out = []
    for one in given:
        if not (isinstance(one, dict) and all(isinstance(one.get(key), str) for key in keys)
                and one["tone"] in TONES):
            raise ValueError(f"{where}: each item is {shape} with a tone of {', '.join(TONES)}; got {one!r}")
        out.append({key: str(one[key]) for key in keys})
    return tuple(out)


def results(items: Any, *, title: str = "Results") -> Results:
    """What happened to each item of a run, one line each: ``return ui.results(items, title="Plan sent")``.

    ``items`` is a list of ``{"label": ..., "tone": ..., "text": ...}`` -- the thing, how it went (info, success,
    warning, error), what happened to it. An action or a job returns it at its end: lex.ui shows the lines in a
    dialog once the run is over (in lex-app's frame), and a ``@ui.job(workspace=)`` records them with its outcome,
    so ``ui.outcome`` lists them later. The lines reach the browser and are never stored with the state. For a
    sentence or two about the whole run, return ``ui.toast`` or ``ui.lines``. A result list drawn otherwise (a
    table, a download): keep the items in a field of your state (``ui.private`` for personal ones) and show them
    with ``ui.table`` over a ``@ui.rows`` handler, or ``rfds.dialog(...)`` in a ``ui.custom_block``.
    """
    if not isinstance(title, str) or not title.strip():
        raise TypeError(f"ui.results(title=) is the dialog's title, a sentence; got {title!r}")
    return Results(title, _items(items, "ui.results()", label=True))


@dataclasses.dataclass(frozen=True)
class Line:
    """One result line: what ``ui.line`` returns."""

    text: str
    tone: str = "info"


@dataclasses.dataclass(frozen=True)
class Lines:
    """What ``ui.lines`` returns: the lines a handler has to say about its run."""

    lines: tuple


def line(text: str, *, tone: str = "info") -> Line:
    """One sentence about a run, in a tone: info, success, warning or error. Goes in ``ui.lines(...)``:
    ``ui.lines(ui.line("2 had no address.", tone="warning"))``. Use it for what the run says once; a notice that
    stays is ``ui.message``. For a line drawn otherwise, keep it in a field of your state and draw it with RFDS's
    ``inline_message`` in a ``ui.custom_block``."""
    if not isinstance(text, str) or not text.strip():
        raise TypeError(f"ui.line() takes the sentence first; got {text!r}")
    if tone not in TONES:
        raise ValueError(f"ui.line() tone must be one of {', '.join(TONES)}; got {tone!r}")
    return Line(text, tone)


def lines(*given: Line) -> Lines:
    """What a run has to say, a line each: ``return ui.lines(ui.line("3 reminders sent.", tone="success"),
    ui.line("2 had no address.", tone="warning"))``.

    An action or a job returns it, or a job yields it as a step. Lines that are all success are one toast. Any
    other lines are shown in the page: at the top of the section holding the button that ran the handler, under
    the page's header for its actions, under a form for its submit (``ui.lines_of`` places them anywhere else).
    When the page the tab shows has no place for the handler (a table's row action, a part in a raw page or a
    ``@ui.dashboard``, whose page lex.ui does not know), each line is a toast in its tone: none is lost. They
    replace the handler's lines before them, and leave with a new visit or the handler's next run. They reach the
    browser and are never stored with the state: the text is held in the backend process's memory, so a
    reconnect to another process can drop older lines (a clear always arrives). For a list of what happened to each
    item, return ``ui.results``. Lines drawn otherwise: a field of your state, shown with ``ui.messages`` or raw
    Reflex in a ``ui.custom_block``.
    """
    if not given or not all(isinstance(one, Line) for one in given):
        raise TypeError(f"ui.lines() takes ui.line(...)s: ui.lines(ui.line(\"3 sent.\", tone=\"success\")); "
                        f"got {given!r}")
    return Lines(tuple(given))


def toast(message: str, *, tone: str = "info", description: str = "", link: Any = None,
          action: Any = None) -> Toast:
    """Show a short message; ``tone`` is one of info, success, warning, error.

    ``link=`` puts one button in the toast, written as every link is: ``link=ui.link("Open",
    to=history_page, key=report_id)`` -- a page, a ``ui.reflex_page``, ``record=(Model, pk)`` or
    ``href=`` an outside address. RFDS keeps a success or info toast with a button open for 10
    seconds; what the button opens must also be reachable on the page, as RFDS asks.

    ``action=`` puts a button in the toast that runs a handler, written as a button is:
    ``ui.toast("Moved to the archive.", action=ui.button("Undo", ArchiveState.restore, row_id))``. It runs as its
    button would -- its ``requires=`` and its refusals; the values come back from the browser, so the handler
    checks them. An Undo is the opposite of what just happened, so it asks nothing first: ``confirm=``, ``ask=``
    and ``opens=`` are refused here. One of ``link=`` and ``action=``.
    """
    if tone not in TONES:
        raise ValueError(f"ui.toast() tone must be one of {', '.join(TONES)}; got {tone!r}")
    if link is not None and action is not None:
        raise ValueError("ui.toast() takes link= or action=, one button: a toast has room for one.")
    return Toast(str(message), tone, str(description), _toast_link(link) if link is not None else (),
                 _toast_action(action) if action is not None else ())


def _toast_action(button: Any, where: str = "ui.toast(action=)", *, plain: bool = False) -> tuple:
    """A ``ui.button`` as (its words, its handler, its values), checked now: a handler it runs, asking nothing.

    ``where`` names the argument in a refusal (``ui.toast(action=)``, ``ui.Refuse(action=)``); ``plain``: its values
    are kept on the server for the press (a refusal's), so each is text, a number, true/false or nothing."""
    from lex.lex_app.reflex.ui.pages import vocab

    if not isinstance(button, vocab.Button):
        got = f"a ui.{type(button).__name__.lower()}" if isinstance(button, vocab.Part) else repr(button)
        raise TypeError(f"{where} takes a ui.button: `action=ui.button(\"Undo\", State.undo, key)`; got "
                        f"{got}." + (" To open a page, write link=ui.link(...)." if not plain else ""))
    if button.handler is None or button.opens is not None:
        raise ValueError(f"{where}: the button runs a handler there" + (
            "; to open a page write link=ui.link(...), and a dialog opens from the page." if not plain else
            ", an @ui.action or @ui.job; a dialog opens from the page."))
    if button.confirm is not None or button.ask:
        raise ValueError(f"{where}: the button runs at once, so it asks nothing first: leave confirm= "
                         "and ask= out. A step that needs a question belongs on the page.")
    if getattr(getattr(button.handler, "fn", None), "__ui_kind__", "") not in ("action", "job"):
        raise TypeError(f"{where}: the button runs an @ui.action or @ui.job.")
    if button.visible is not None or button.disabled is not None:
        raise ValueError(f"{where}: the button is always shown and can be pressed; leave visible= and "
                         "disabled= out.")
    if not isinstance(button.label, str) or not button.label.strip():
        raise TypeError(f"{where}: the button's words are a sentence; got {button.label!r}")
    if plain:
        odd = [one for one in button.args if not (one is None or isinstance(one, (str, int, float, bool)))]
        if odd:
            raise TypeError(f"{where}: the button's values are kept on the server until it is pressed, so each is "
                            f"text, a number, true/false or None; got {odd[0]!r}.")
    from lex.lex_app.reflex.ui import review

    review.refuse_unreviewed(button.handler, f"{where.split('(')[0]}(action=ui.button({button.label!r}, ...))",
                             "Its button runs at once; put the job on a ui.button of the page, where its review "
                             "asks before it runs.")
    review.plain(button.handler, f"{where.split('(')[0].replace('ui.toast', 'a toast')}'s action=")
    return (button.label, button.handler, tuple(button.args))


def _toast_link(link: Any) -> tuple:
    """A ``ui.link`` as (its words, the address, whether it leaves the dashboards), checked now."""
    from lex.lex_app.reflex.ui.pages import vocab
    from lex.lex_app.reflex.ui.pages.parts import Build, PageError

    if not isinstance(link, vocab.Link):
        got = f"a ui.{type(link).__name__.lower()}" if isinstance(link, vocab.Part) else repr(link)
        raise TypeError(f"ui.toast(link=) takes a ui.link: `link=ui.link(\"Open\", to=history_page)`; got {got}.")
    if link.visible is not None:
        raise ValueError("ui.toast(link=): a toast's link is always shown; leave `visible=` out.")
    try:
        where, outside = link.target(Build(page="toast"))
    except PageError as wrong:              # "Page `toast`: <problem>\n<what to write>"
        raise ValueError("ui.toast(link=): " + str(wrong).split(": ", 1)[1].replace("\n", " ")) from None
    return (str(link.label), str(where), bool(outside))


def download(*, url: str | None = None, filename: str | None = None, data: Any = None, file: Any = None) -> Download:
    """Hand the user a file: by ``url`` (a path of the dashboards or an ``http(s)://`` address; anything else
    is refused), ``data`` with a ``filename``, or ``file`` -- a staged file of a ``ui.workspace`` area, streamed
    by lex-app to its owner only. The browser is told what the file is from its name (``report.pdf`` is a PDF)."""
    if file is not None:
        from lex.lex_app.reflex import session
        from lex.lex_app.reflex.ui import context, workcopy, workspace

        if not isinstance(file, workspace.StagedFile):
            raise TypeError(f"ui.download(file=) takes a staged file's handle (area.stage_file(...)); got {file!r}")
        if url is not None or data is not None:
            raise ValueError("ui.download() takes one of url=, data= or file=")
        if filename is not None:
            raise ValueError("ui.download(file=) sends the staged file under its own name: leave filename= out, "
                             "or stage the file under the name the person should get")
        path = workspace.issue_link(file)
        inv = context.active()
        live = getattr(inv, "live", None)
        origin = session._backend_origin_of(workcopy.raw(live)) if live is not None else ""
        return Download(origin + path, file.name, None, None, file)
    if url is None and data is None:
        raise ValueError("ui.download() needs url=, data= or file=")
    if url is not None:
        from lex.lex_app.reflex.ui.pages.links import safe_target

        if safe_target(url) is None:
            raise ValueError(f"ui.download(url=) takes a path of the dashboards or an http:// or https:// address; "
                             f"got {url!r}. For bytes you have, pass data= and filename=.")
    import mimetypes

    kind = mimetypes.guess_type(filename)[0] if (data is not None and filename) else None
    return Download(url, filename, data, kind)


def refresh(*handlers: Any) -> Refresh:
    """Make the tables that read these ``@ui.rows`` handlers read again: ``return ui.refresh(State.rows)``.

    A table already reads again after a handler of its own state; this is for a handler of another state.
    """
    from lex.lex_app.reflex.ui import rows

    if not handlers or not all(rows.is_rows(h) for h in handlers):
        raise TypeError("ui.refresh() takes @ui.rows handlers: `return ui.refresh(FundState.holdings)`")
    from lex.lex_app.reflex.ui.pages import rows_table

    out = Refresh(rows_table.reread_events(handlers=handlers))
    out.handlers = tuple(handlers)
    return out


def scroll_to(part: Any) -> ScrollTo:
    """Bring a part of the page into view: a section, named by its title (``ui.scroll_to("Lines")``),
    or the table over a ``@ui.rows`` handler (``ui.scroll_to(OrdersState.lines)``).

    ``return ui.scroll_to("Errors")`` after a check found problems shows the section that lists them.
    A part that is not on the page is not scrolled to, and nothing fails. Two sections of one title, or two tables
    over one handler, on a page: the first is scrolled to.
    """
    from lex.lex_app.reflex.ui import rows
    from lex.lex_app.reflex.ui.pages.kinds import section_anchor, table_anchor

    if isinstance(part, str) and part.strip():
        return ScrollTo(section_anchor(part))
    if rows.is_rows(part):
        return ScrollTo(table_anchor(part))
    raise TypeError("ui.scroll_to() takes a section's title, `ui.scroll_to(\"Errors\")`, or a table's @ui.rows "
                    f"handler, `ui.scroll_to(OrdersState.lines)`; got {part!r}. A section with a title from the "
                    "state is reached through the table it holds.")


def progress(fraction: float, message: str = "") -> Progress:
    """What a job yields to report progress: a fraction from 0 to 1 and a message."""
    return Progress(min(1.0, max(0.0, float(fraction))), str(message))


def split(value: Any, *, handler: str, state: str | None = None) -> tuple[list, Progress | None]:
    """A handler's returned or yielded value as (results, progress report).

    ``state`` is the full name of the running handler's state: a handler of that same state is
    refused, since one handler does not start another.
    """
    items = ([] if value is None else [value] if isinstance(value, Refresh)
             else list(value) if isinstance(value, (list, tuple)) else [value])
    out: list = []
    report: Progress | None = None
    for item in items:
        if item is None:        # a helper that had nothing to say: `return [ui.toast("Saved"), self._read()]`
            continue
        if isinstance(item, Progress):
            report = item
        elif isinstance(item, (Goto, Toast, Download, Refresh, ScrollTo, Results, Lines, Follow, Script, OpenDialog)):
            out.append(item)
        elif _is_state_handler(item):
            _check_hand_on(item, handler=handler, state=state)
            out.append(item)
        elif _is_reflex_event(item):          # Reflex's own (rx.call_script, rx.redirect...): handed on as it is
            out.append(item)
        else:
            raise TypeError(
                f"{handler} returned {item!r}. A lex.ui handler returns ui.goto(), ui.toast(), ui.download(), "
                "ui.refresh(), ui.scroll_to(), ui.lines(), ui.results(), ui.script(), ui.open_dialog(), a state's "
                "handler "
                "(`Other.reload`, `Other.open(key)`) or one of Reflex's own events (rx.call_script(...), "
                "rx.redirect(...)), and a job may yield ui.progress()."
            )
    return out, report


def _is_reflex_event(item: Any) -> bool:
    """One of Reflex's own events (``rx.call_script(...)``, ``rx.redirect(...)``, ``rx.set_clipboard(...)``): an event
    with no state, made on the server. A lex.ui handler hands it on as it is, in order with its other results."""
    from reflex.event import EventHandler, EventSpec

    target = item.handler if isinstance(item, EventSpec) else item
    return isinstance(target, EventHandler) and not target.state_full_name


def _is_state_handler(item: Any) -> bool:
    """Another state's handler, as a handler may hand it on: ``Other.reload`` or ``Other.open(key)``.

    Only a handler of a state; Reflex's own events (``rx.call_script``, ``rx.redirect``...) are
    :func:`_is_reflex_event`.
    """
    from reflex.event import EventHandler, EventSpec

    target = item.handler if isinstance(item, EventSpec) else item
    return isinstance(target, EventHandler) and bool(target.state_full_name)


def _check_hand_on(item: Any, *, handler: str, state: str | None) -> None:
    """Refuse, when the handler returns, a hand-on that could only fail later in the browser.

    A handler of the same state is handed on like any other: it runs as the next event, once this
    one has finished (an action that starts its own state's job, a table that refreshes itself).
    """
    from reflex.event import EventSpec

    target = item.handler if isinstance(item, EventSpec) else item
    name = getattr(target.fn, "__ui_key__", target.fn.__qualname__)
    if getattr(target.fn, "__ui_kind__", None) == "rows":
        raise TypeError(f"{handler} returned the @ui.rows handler {name}. A table reads it; to make its tables "
                        f"read again, return ui.refresh({name}).")


def _external(path: str) -> bool:
    """Whether ``path`` leaves the dashboards: anything but a path or a query (``goto`` let only http(s) through)."""
    return not path.startswith(("/", "?")) or path.startswith("//")


def to_events(items: list) -> list:
    """The Reflex events for a handler's results, in order."""
    import reflex as rx

    if RECORDER is not None:
        RECORDER.extend(items)
    events = []
    for item in items:
        if isinstance(item, Goto):
            if _external(item.path):
                from lex.lex_app.reflex.session import navigate

                events.append(navigate(item.path))
            else:
                events.append(rx.redirect(item.path, replace=item.replace))
        elif isinstance(item, Refresh):
            from lex.lex_app.reflex.ui.pages import rows_table

            events.extend(rows_table.reread_events(handlers=item.handlers))
        elif isinstance(item, Toast):
            import rfds

            extra: dict = {"description": item.description} if item.description else {}
            if item.link:
                from rfds.components.feedback import ToastAction

                label, where, outside = item.link
                extra["action"] = ToastAction(label, rx.redirect(where, is_external=outside))
            elif item.action:                   # a handler, with the button's values, as its button would send it
                from rfds.components.feedback import ToastAction

                label, handler, values = item.action
                extra["action"] = ToastAction(label, handler(*values) if values else handler)
                if item.offer:                  # a refusal's button lives as long as its toast
                    from lex.lex_app.reflex.ui.state import State

                    extra["on_dismiss"] = State.ui_offer_drop(item.offer)
            events.append(getattr(rfds.toast, item.tone)(item.message, **extra))
        elif isinstance(item, ScrollTo):
            events.append(rx.scroll_to(item.target))
        elif isinstance(item, Lines):           # outside an action or a job (a load): each line a toast
            events.extend(to_events([Toast(one.text, one.tone) for one in item.lines]))
        elif isinstance(item, Results):
            raise TypeError("ui.results() is what an action or a job returns at its end; a load shows what it read "
                            "in its page.")
        elif isinstance(item, Follow):
            raise TypeError("ui.follow() is what a @ui.load returns: the page then shows the person's run of the job "
                            "going in another tab.")
        elif isinstance(item, OpenDialog):
            raise TypeError("ui.open_dialog() is what an action or a job returns, to ask a question after its work; "
                            "a load shows what it read in its page.")
        elif isinstance(item, Script):
            events.append(rx.call_script(item.code, callback=item.callback) if item.callback is not None
                          else rx.call_script(item.code))
        elif _is_state_handler(item) or _is_reflex_event(item):
            events.append(item)
        else:
            events.append(rx.download(url=item.url, filename=item.filename, data=item.data, mime_type=item.media_type))
    return events


def message(key: str, default: str, **params: Any) -> str:
    """A standard message in the app's UI language (RFDS's translation), else ``default``."""
    try:
        from rfds.i18n import translate

        from lex.lex_app.reflex.design import format_settings

        return translate(format_settings()["ui_language"], key, default, **params)
    except Exception:  # noqa: BLE001 - a message must never fail the handler that reports a failure
        return default.format(**params) if params else default
