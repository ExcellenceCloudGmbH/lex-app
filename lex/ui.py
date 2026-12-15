"""lex.ui: plain synchronous handlers for Reflex dashboards.

    from lex import ui

    class Tickets(ui.State):
        @ui.rows
        def open_tickets(self):
            return self.api.all(Ticket, filters={"status": "open"})

        @ui.action
        def approve(self, ticket_id: int):
            self.api.update(Ticket, ticket_id, {"status": "approved"})

        @ui.job
        def export(self):
            for done, part in enumerate(parts(self.user), start=1):
                build(part)
                yield ui.progress(done / 10, "Building")

    @ui.page("/tickets", nav="Support", requires=ui.read(Ticket))
    def tickets():
        return ui.list(title="Open tickets",
                       table=ui.table(Tickets.open_tickets, columns=["title", "customer"], search=True))

    @ui.page("/funds/[key]", requires=ui.read(Fund))
    def fund():
        return ui.record(
            title=FundState.name,
            load=FundState.open,
            facts=[ui.fact("Vintage", FundState.vintage)],
            sections=[ui.section("Notes", ui.each(FundState.notes, lambda note: ui.text(note)),
                                 load=FundState.load_notes)],
            actions=[ui.button("Export", FundState.export)],
        )

**Handlers and returns**

==========================  =====================================================
``ui.State``                base class of a page state: ``self.user`` (``.permissions``; ``.claims``,
                            ``.roles``, ``.auth_time`` of the sign-in's token, verified), ``self.api``,
                            ``self.tab_id`` (the browser tab, for a project's per-tab store),
                            ``self.params``, ``self.can()``, ``self.state()``; in a job
                            ``self.progress(fraction, message)``, also from a library's thread
                            (the one part of ``self`` safe there)
``@ui.load``                fills the page when it opens
``@ui.action``              a short handler, under about a second
``@ui.rows``                a table's rows, as a list of dicts; read-only, read as the user
``ui.goto/toast/download``  what a handler returns; ``ui.download(file=area.stage_file(...))``
                            offers a staged file; ``ui.toast(link=ui.link(...))`` offers to
                            open something; ``ui.refresh(State.rows)`` makes the tables of
                            another state read again; ``ui.scroll_to("Errors")`` brings a
                            section (by its title) or ``ui.scroll_to(State.rows)`` a table into view;
                            ``ui.toast(action=ui.button("Undo", State.undo, key))`` runs a handler;
                            Reflex's own events (``rx.call_script``, ``rx.redirect``) are handed on
``ui.open_dialog``          a ``ui.dialog`` opened after the handler, as a follow-up question:
                            ``return ui.open_dialog(NOTIFY, key)``, its check and key a button's;
                            the page holds it (a button's ``opens=``, or ``overlays=[NOTIFY]``)
``ui.script``               a script the browser runs after the handler; ``callback=`` a handler
                            that gets its value
``ui.lines/line``           what a run has to say, a line each: all success is one toast, else the
                            lines show under the button's section until its next run or visit
``ui.results``              what happened to each item of a run, in a dialog after it (and with a
                            ``@ui.job(workspace=)``'s outcome)
``ui.Refuse``               an expected refusal, shown in its own words (``title=`` heads it): in
                            a form above its submit button, elsewhere as a toast
``ui.ApiError``             lex-app's API refused a call (``.status``, ``.denied``,
                            ``.detail``); uncaught, it is shown to the user
``ui.NotFound``             raised in a load: lex-app's not-found page for that address
``self.api``                lex-app's API as the user: ``list/get/create/update/delete``;
                            ``all(Model, filters=)`` every record, page after page (at most
                            10,000; more is refused in words), for a ``@ui.rows`` table (``fields=``
                            keeps those fields and always the key, ``id``); and for
                            a calculation ``calculate(Model, pk)`` (as the Calculate button),
                            ``log(Model, pk)`` (its newest run's log); ``file(Model, pk, field)``
                            a record's file, downloaded as the user
``requires=``               ``ui.read/create/edit/delete(Model)``, ``ui.permission()``,
                            ``ui.signed_in``, a project's ``@ui.rule`` -- needed to query the
                            database directly; on every handler, and on a page, whose tables
                            read only for users it grants
``@ui.rule``                a project's own access rule: ``def rule(user, params)`` returns True,
                            False or the refusal's sentence; asked on the server once per event
``ui.running/failed/        a handler's status, for views; ``ui.cancel`` is the
progress_of/cancel``        event of a Cancel button
``ui.loaded``               whether a load has finished since the page opened
``ui.private``              a state field kept in the server's memory only, for its user, for a
                            while: ``_report: dict = ui.private()``; a ``@ui.rows`` handler reads
                            it, a computed var may not; raw code: ``ui.private.read(state, "_report")``
``ui.testing``              run a handler in a unit test: ``run``, ``rows`` (a table's rows),
                            ``search`` (what a searched field offers), ``GONE`` (a private value
                            gone), ``lex_api(client)`` (``self.api`` answered by lex-app's views)
==========================  =====================================================

**Page structure**

==========================  =====================================================
``@ui.page``                where a page lives: its route, its area of the navigation (``nav=``),
                            who may see it. lex-app's frame heads it with its breadcrumbs: the
                            area, the listed page that opens it, the page. The navigation lists
                            only what the user may open, decided on the server when a page opens.
                            Left for another page, what it showed goes back to its defaults
                            (``keep=True`` keeps it; ``on_leave=`` an action run first); a load or
                            table still reading after 30 s (``slow_after=``) says so, with Try again
``ui.keep``                 a state a leave never resets: ``ui.keep(Filters)``, or ``@ui.keep`` above it
``ui.frame``                lex-app's frame for this project, set once in the dashboard module.
                            Navigation: ``nav={"Orders": [], "Help": [ui.link(...)],
                            "Favourites": favourites}`` the areas in order -- ``[]`` its pages,
                            links after them, or a function of the user for the user's own links
                            -- and ``nav_footer=``. Header: ``logo=``, ``logo_label=``,
                            ``search=`` (a page taking one query parameter), ``actions=`` (the
                            parts at the top right: links, buttons, statuses, custom blocks),
                            ``user_menu=`` (links, and buttons: ``ui.button("Change password",
                            opens=PASSWORD)``), ``sign_out=``. Denied pages: ``denied=``,
                            ``request_access=``, ``denied_as_missing=True``. Other: ``banner=``
                            (with ``banner_action=ui.button("Exit", ...)``, checked on the server),
                            ``opened=``. A value it shows is fixed or a function of the user,
                            ``def waiting(user)``, called on the server when a page opens
``@ui.dashboard``           a page that is not a route (the project's ``main()``)
``ui.record/list/form``     the page kinds: named slots, placed by lex-app (``ui.list`` is
                            left out of ``import *``, which would hide Python's ``list``)
``ui.calculation``          the page of a lex-app calculation model: a form for a run's inputs
                            (created and started as the user), the run while it goes, its
                            result, the past runs; ``?run=<key>`` is one run. A field of the run
                            is written as the model's: ``RegionReport.orders``. The page's
                            ``requires=`` guards its handlers too
``ui.section``              a titled part of a page (a sentence, or a state value where it has a
                            heading of its own); ``load=`` makes it load on its own; ``actions=``
                            buttons in its heading; ``collapsed=True`` closes it until the user
                            opens it, and mounts what it holds then (a table reads at once); ``tabs=True``
                            on ``ui.record`` or a ``ui.form``'s result shows one section at a time;
                            ``hidden=True`` keeps it off the page until ``ui.reveal(title)``; ``live=10``
                            reads its load again every 10 s while watched ("Pause updates"); on
                            ``ui.record`` ``visible=State.flag`` shows it (and its entry) by state
``ui.address``              a page's address, for a row that leads to a page of its own
==========================  =====================================================

**Parts**

==========================  =====================================================
``ui.text/fact/status/      what fills the slots; none takes a styling argument. In lex-app's
message/column/             frame a ``ui.link`` is an entry: ``icon=``, ``badge=`` (a count),
button/link``               ``requires=`` (drawn only for users who meet it, decided on the
                            server); ``@ui.page(nav=, badge=)`` too. ``ui.status(State.stage,
                            tones={...}, words={...})`` and ``ui.message(tone=State.tone)`` take
                            the tone from a state value, as a table's status column does
``ui.messages``             several notices a handler writes: a list of ``{"tone", "text"}``
                            (``marked=True``: ``**bold**``, `` `code` ``, ``- `` lists, ``_captions_``,
                            ```` ``` ```` blocks drawn, never markup); ``ui.status(word,
                            tone=State.tone)`` a tone a handler worked out
``ui.note/help``            a small muted line; a "?" that opens an explanation (``help=`` on a
                            fact, a button, a section or a stat puts it beside them; ``ui.help``
                            is left out of ``import *``, which would hide Python's ``help``)
``ui.stat/stats``           key figures: RFDS's KPI tile; several in a row are one metrics bar;
                            ``note=`` a line under the figure, ``wide=True`` two columns
``ui.each/switch``          repetition and choice (an item's function may return a list: the item's
                            group; with ``key=`` a button whose first value is the item's key runs only
                            for an item the state holds); ``visible=`` on every component
                            decides what is shown, never what is allowed
``ui.pick``                 a tick or a choice on each item of ``ui.each(..., key="id")``: its handler
                            gets the item's key and the value, both checked on the server
``ui.keys``                 shortcuts in a region: Enter, arrows, a letter press its ``ui.button``s
``ui.menu/reveal``          RFDS's menu button of buttons, links and reveals (``icon=``: an icon button
                            named by its words); ``ui.reveal`` shows a
                            hidden section and scrolls to it
``ui.lines_of``             the ``ui.lines`` of a handler, where a page does not place them itself
``ui.preview``              a staged PDF or image in the page, to its owner only
==========================  =====================================================

**Forms, dialogs, confirm, steps**

==========================  =====================================================
``ui.form(keep=True)``      the result is still there when the user comes back: what its
                            state and its tables' states hold stays across visits
``ui.field/step``           a form's inputs, and a wizard's steps; the handler gets ``values``.
                            ``options=`` a ``@ui.rows`` handler searches on the server as the user
                            types (taking ``values``, narrowed by the form's choices); it may return
                            ``ui.matches(rows, note="Showing 3 of 40.")`` (a line under the field), its
                            rows ``"group"`` (headings), ``"note"`` (a second line) and ``"disabled"``
                            (the reason: drawn disabled, refused on the server in those words).
                            ``ui.button(confirm=, ask=)`` asks before its handler runs.
                            ``kind="file"`` (``accept=``, ``max_mb=``, ``max_files=``, ``check=``):
                            sent in chunks into a workspace area, the handler gets ``ui.StagedFile``;
                            ``visible_when=("reason", "other")``; ``allow_new=True`` keeps what was
                            typed. ``ui.form(guard=True)`` asks before unsent input is left;
                            ``ui.form(workspace=)`` is where its files go. ``on_change=`` an action
                            run with the form's values as the field changes (a file: once dropped);
                            ``max_length=`` counted as typed; ``ui.form(missing=True)`` a "Still
                            missing:" line worked out on the server. A file field: ``max_mb=State.limit``
                            (read on the server), ``check_file=fn`` (the whole file, ``.sha256``),
                            ``one_by_one=True``. ``ui.form(guard="save")`` Save and continue / Discard /
                            Back to editing; ``draft=True`` what was typed kept on the server for the tab,
                            person and page across a reload (never files; ``ui.field(draft=False)``);
                            ``enter_submits=False``; ``ui.Refuse(fields={...})`` the server's findings at
                            their fields
``ui.check``                a rule across fields, judged on the server: ``ui.form(checks=[ui.check("A
                            deadline after the date", lambda values: values["deadline"] > values["date"],
                            fields=["deadline", "date"])])`` -- at the press marked at its first field,
                            with ``missing=True`` listed in "Still missing:"; judged once its fields hold
                            values that passed their own rules
``ui.repeat``               rows of the same fields, added and removed: a list of dicts;
                            ``value=`` the rows a state value holds; a row's field takes
                            ``on_change=`` (``def item_changed(self, row, values)``); the row is drawn
                            once, for the rows the browser lists, so ``max=`` (up to 500) costs no page
``ui.field_rows``           rows the server gives, each its own kind (a date, a choice, a text...),
                            edited in place, checked per row: ``{row key: value}``; ``beside=`` parts in
                            each row's line, ``"hidden": True`` a row still saved but not shown;
                            ``"allow_new": True`` a choice keeping typed text; ``opens=DIALOG`` and a row of
                            the kind ``"dialog"``: its value a button opening the dialog for that row
                            (one dialog may serve several rows lists); a row's ``"finding"`` drawn at it;
                            ``headings=``, ``zebra=True``; ``visible=State.flag`` read at the send
``ui.fields``               a form as a part: in a section or a step of ``ui.steps``, whose lock
                            refuses its handlers and its drops; ``ui.form(buttons=[...])`` and
                            ``ui.fields(buttons=)`` act on what the form holds without sending it
                            (``ui.button(..., needs=["title"])``: only those fields must be filled);
                            ``guard=True`` / ``"save"`` the leave question, without a page heading
``ui.confirm``              ``confirm=ui.confirm("Delete this draft?", body=[...], irreversible=True,
                            acknowledge=[...])``: what will happen, and boxes the server counts
``ui.dialog``               a dialog declared once with its body, ``fields=``, ``submit=`` and a
                            ``check=`` run on the server first; ``ui.button(..., opens=EDIT)``; its
                            title a state value; ``acknowledge=State.findings`` boxes the check works out;
                            ``ui.button(item["region"], item["id"], opens=CHOOSE)`` a value as its button.
                            Its body and ``fields=`` may hold ``ui.button("Read again", State.read)``
                            (runs with the dialog's values, without sending it) and notes between fields;
                            ``load=`` reads what it is about once open (a job off the tab's lock, its
                            progress in the dialog); ``once=True`` its submit runs once per opening and
                            what happened (``ui.results``) stays in it; ``submit=`` without fields is a
                            confirmation the server runs; ``submit_label=`` may be a state value;
                            ``disabled=(State.flag, "reason")`` holds the submit back (refused on the
                            server too); ``cancel_label=`` Cancel's words; ``on_dismiss=`` an action run
                            when it is dismissed unsent; ``enter_submits=False``; ``name="deadline"``
                            read as ``self.dialog_name`` by its handlers (from the server: one handler,
                            several dialogs); ``stays_open=True`` its job submit runs with it open, a
                            refusal standing in it
``ui.steps/next_bar``       a page walked through in steps: ``ui.step(title, body=[...], done=,
                            locked=)``, the open one in the address (``?step=``), a locked one
                            refused on the server; a sticky bar with the next action
==========================  =====================================================

**Tables and cards**

==========================  =====================================================
``ui.table``                rows from a model (``where=``) or a ``@ui.rows`` handler; ``search=``,
                            ``filters=``, ``export=``, ``totals=`` (``totals_of_all=True``: of
                            every row, whatever the search leaves), ``row_actions=``,
                            ``choose_columns=``, ``page_size=`` (up to 200; the pager shows
                            only when the rows do not fit one page). The rows shown reach the
                            browser and are never stored with the state (Redis, disk).
                            ``select=`` ticks rows for ``actions=[ui.button(..., needs=)]`` (keys
                            checked on the server); ``group_by=``, ``expand=``, ``total_row=``,
                            ``remember="browser"``, ``sticky_header=``, ``live=10`` (read again while
                            watched); ``group_cells=`` a group row's sums, counts or values,
                            ``group_label=`` its second line, ``group_tick=True`` a tick per group
                            (with ``select="many"``);
                            ``ui.column(hidden=True)`` (shown from the Columns menu),
                            ``ui.column(visible=State.flag)``; ``ticked=State.chosen`` keeps the
                            ticks in a ``list[str]`` field a handler may set (checked against the rows)
``ui.find``                 one search box for several tables of a page (``search=FIND`` on each);
                            ``query="q"`` starts from the address; ``visible=FIND.searching`` or
                            ``FIND.found_in(State.rows)`` follow it (``otherwise=`` a line where
                            nothing was found); ``ui.column(tag="records")`` a tag beside a cell's text
``ui.chips/switch_filter``  a table's choices the rows handler reads as ``view``: chips (with
                            counts) and a switch, in ``filters=[...]``; a switch's
                            ``visible_when=("queue", "open")`` for one chip, ``hidden="{count} closed
                            hidden"`` what an empty table hides
``ui.cards/toggle``         items as cards in a grid (title, facts, status, actions, a switch),
                            read and paged on the server like a table's rows; ``icon=``,
                            ``picture=``, ``open=`` (the whole card is one link)
==========================  =====================================================

**Long work**

==========================  =====================================================
``@ui.job``                 long work with progress; the user keeps working. ``limit=2``: at
                            most two runs at once in each server process, for all users (one
                            user may hold both); a further press is refused. ``exclusive=True``
                            (also on an action): one at a time on its page, the other buttons
                            greyed "... is running."; ``latest=True``: a new start
                            stops the running one, and only the newest writes; ``opens_after=NEXT``
                            the ``ui.dialog`` it opens after it, built wherever the job runs;
                            ``words="Sending the plan"`` (also on an action) what its hold, its
                            working line, its refusals and its bar call it, not its first button
``ui.progress``             what a job yields
``ui.job_progress``         a job's bar (its message, Stop) where the page places it: for a job another
                            handler starts (a load handing on, a field's ``on_change=``);
                            ``stop=False`` for a job that only watches other work
``ui.Stopped``              raised into a job's body at its next yield once it was stopped; catch it
                            to record what was not reached, then return a sentence or re-raise
``ui.review/summary``       ``@ui.job(confirm=ui.review("Send the plan", summary="_plan_summary",
                            acknowledge=[...], type_word="SEND", snapshot=True))``: the job's
                            buttons open a review of facts the server computed; Confirm runs it
                            exactly once, with ``reviewed=`` what was shown; nothing starts it
                            without a confirmed review. ``summary=`` is the name of a method of the
                            job's own state, or a plain function; never a handler. It may return
                            any value parts and ``skipped=``; ``note=ui.field(...)`` asks a note.
                            ``snapshot=True`` without ``workspace=``: a value up to 64 KB kept with the
                            review's own key
``@ui.queue``               one function run for each row of a ``@ui.rows`` source, a row at a time,
                            each row's status kept (Waiting, Running, Done, Failed in words, Stopped)
                            outside the stored state; ``ui.queue_table`` shows them with Start, Stop and
                            Retry (``confirm=`` asks first)
``ui.outcome``              the latest outcome of a ``@ui.job(workspace=)``: done, failed (with its
                            reference), stopped (with the job's words) or interrupted by a restart
``ui.export``               a card that prepares a file with a ``@ui.job(workspace=)`` and offers it: Prepare,
                            progress, Download (the staged file, its person only), Prepare again;
                            ``record="key"`` bound to the record shown, ``stored="_method"`` a file
                            stored earlier, offered without running the job
``ui.follow``               what a ``@ui.load`` returns to show the person's run of a job going in another
                            tab (running, progress, Stop) until it ends; then the load runs again
``ui.workspace``            a tool's working data on the server, for one tab and person:
                            ``SYNC = ui.workspace("sync", idle_minutes=30, max_hours=8, max_mb=200)``
                            at module level; ``self.workspace(SYNC)`` in any handler is a dict-like
                            area (``.get``, ``.drop()``, ``.claim(name)``, ``.stage_file``); gone on the
                            ``ui.private`` rules, never while a claim holds it or a job pins it
``ui.area_of/               a workspace's area from raw code: ``ui.area_of(SYNC, self)`` in a raw
area_for_request``          handler; ``await ui.area_for_request(SYNC, request)`` in a raw route
                            (lex-app's session cookie and the tab's token; ``None`` when nothing)
``ui.StagedFile``           what ``area.stage_file(name, data)`` returns, and what a file field
                            hands the handler: ``.name``, ``.size``, ``.staged``, ``.area``,
                            ``.open()``, ``.read()``
==========================  =====================================================

**Ways out**

==========================  =====================================================
``@ui.custom``              a raw Reflex handler, marked for review
``ui.hold``                 raw code takes, sees and gives back lex.ui's per-page hold (``exclusive=True``'s):
                            ``async with ui.hold(self, "Saving") as ticket``; ``ui.hold.shown`` in the browser
``ui.custom_block``         a raw component, marked for review with its reason
``ui.reflex_page``          a page written in raw Reflex, as somewhere a link may lead;
                            ``nav=``, ``title=`` list it in an area of the navigation, ``visible=``
                            (a permission or a rule) shows that entry only to users who meet it --
                            lex-app does not guard a raw page
``ui.embed``                the other way round: any one lex.ui part (or a ``ui.form``) inside a
                            raw Reflex page, with its dialogs; in a ``lex_page`` its lines and steps
                            have their place
``ui.opens/asks``           the events a raw component's ``on_click`` takes to open a ``ui.dialog``
                            or ask before a handler (``confirm=``, ``ask=``, a job's review): the
                            dialog drawn by lex.ui, the server's rules a ``ui.button``'s
``ui.raw_build``            a raw page registered by hand (``app.add_page``), built as a ``lex_page``
                            is, so ``ui.opens/asks`` work in it: its function stays as written
``overlays=``               on ``ui.record/list/form/calculation``: raw components (a raw dialog with
                            a grid in it) drawn beside the page, not counted as its tables
``ui.PageError``            a page declared wrongly: says the page, the slot, what to write
==========================  =====================================================

**Viewing as someone**

==========================  =====================================================
``ui.view_as``              an administrator views the app as another person, read-only:
                            ``ui.view_as(may=fn)`` once (``fn(user, person)`` -> True, asked on the
                            server at the start and at every event); ``ui.view_as.begin(self,
                            ui.Person(id, name))`` / ``.end(self)`` in an action; ``.person()`` who is
                            acting, in a body; ``.shown`` / ``.said`` for the browser. ``self.user``, its
                            token and permissions stay the signed-in person's, so does the tab; actions,
                            jobs and ``self.api``'s writes are refused while viewing (``writes=True`` allows
                            them; ``@ui.action(while_viewing=True)`` runs, for the way back)
``ui.Person``               who is acting: ``id``, ``name`` (``username``, ``email``); no permissions
==========================  =====================================================

Import this module only in the Reflex process: it defines Reflex states.
"""

from lex.lex_app.reflex.data import LexApiError as ApiError
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.guard import create, delete, edit, permission, read, rule, signed_in
from lex.lex_app.reflex.ui.handlers import Stopped, action, custom, hold, job, load
from lex.lex_app.reflex.ui.leave import keep
from lex.lex_app.reflex.ui.pages.calculation import calculation
from lex.lex_app.reflex.ui.pages.cards import cards
from lex.lex_app.reflex.ui.pages.declare import dashboard, embed, page, raw_build
from lex.lex_app.reflex.ui.pages.dialogs import dialog
from lex.lex_app.reflex.ui.pages.exportparts import export
from lex.lex_app.reflex.ui.pages.finds import find
from lex.lex_app.reflex.ui.pages.forms import check, field, field_rows, fields, form, repeat, step
from lex.lex_app.reflex.ui.pages.jobparts import job_progress, outcome
from lex.lex_app.reflex.ui.pages.frame import frame
from lex.lex_app.reflex.ui.pages.links import address, reflex_page
from lex.lex_app.reflex.ui.pages.kinds import list_ as list  # noqa: A001 - ui.list is the page kind
from lex.lex_app.reflex.ui.pages.kinds import record, section
from lex.lex_app.reflex.ui.pages.parts import PageError
from lex.lex_app.reflex.ui.pages.queueparts import queue_table
from lex.lex_app.reflex.ui.pages.raw import asks, opens
from lex.lex_app.reflex.ui.pages.steps import next_bar, steps
from lex.lex_app.reflex.ui.pages.table_parts import chips, switch_filter, toggle
from lex.lex_app.reflex.ui.pages.tables import column, table
from lex.lex_app.reflex.ui.pages.vocab import help_ as help  # noqa: A001 - ui.help is the part
from lex.lex_app.reflex.ui.pages.vocab import (button, confirm, custom_block, each, fact, keys, lines_of, link, menu,
                                               message, messages, note, pick, preview, reveal, stat, stats, status,
                                               switch, text)
from lex.lex_app.reflex.ui.private import private
from lex.lex_app.reflex.ui.queues import queue
from lex.lex_app.reflex.ui.results import (NotFound, Refuse, download, follow, goto, line, lines, open_dialog, progress,
                                          refresh, results, script, scroll_to, toast)
from lex.lex_app.reflex.ui.review import review, summary
from lex.lex_app.reflex.ui.rows import matches, rows
from lex.lex_app.reflex.ui.runs import cancel, failed, loaded, progress_of, running
from lex.lex_app.reflex.ui.state import State
from lex.lex_app.reflex.ui.viewing import Person, view_as
from lex.lex_app.reflex.ui.workspace import StagedFile, area_for_request, area_of, workspace

__all__ = [
    "ApiError", "NotFound", "PageError", "Person", "Refuse", "StagedFile", "State", "Stopped", "action", "address",
    "area_for_request", "area_of", "asks", "button", "calculation", "cancel", "cards", "check", "chips", "column",
    "confirm", "create", "custom", "custom_block", "dashboard", "delete", "dialog", "download", "each", "edit", "embed",
    "export", "fact", "failed", "field", "field_rows", "fields", "find", "follow", "form", "frame", "goto", "hold",
    "job", "job_progress", "keep", "keys", "line", "lines", "lines_of", "link", "load", "loaded", "matches", "menu",
    "message", "messages", "next_bar", "note",
    "open_dialog", "opens", "outcome", "page", "permission", "pick", "preview", "private", "progress", "progress_of",
    "queue", "queue_table", "raw_build", "read", "record", "reflex_page", "refresh", "repeat", "results", "reveal",
    "review", "rows", "rule", "running", "script", "scroll_to", "section", "signed_in", "stat", "stats", "status",
    "step", "steps", "summary", "switch", "switch_filter", "table", "testing", "text", "toast", "toggle", "view_as",
    "workspace",
]
