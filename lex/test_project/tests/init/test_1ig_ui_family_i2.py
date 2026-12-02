"""lex.ui family I2: tables, pages and the rest -- a status's tone from the state, an export bound to its record or
offering a file stored earlier, record sections shown by state with heading actions, an input on each item, ticks the
server keeps, a leave before a raw page, markup in notices, the sign-in token's claims, cards with a picture and one
link, one search box for several tables, and keyboard shortcuts in a region.

Intent: what a page shows comes from the server and is checked there. A status's tone can be one a handler worked
out; an export's file belongs to the record the page's address names, and a file stored earlier is offered without the
job; a record section can come and go with the state and hold its own buttons; a tick or a choice on each item reaches
its handler with the item's key and a value the server checks against the list it holds; a table's ticks can be a field
the server sets and keeps; leaving a lex.ui page for a raw one runs its on_leave; a handler's notices may carry bold and
code but a state value never becomes markup; a handler and a rule read the claims of the token the server holds and
verified; a card shows a picture only from a safe address and may be one link; one box searches several tables, each on
the server, never one the browser names; a region's shortcuts press its buttons and never take the browser's or the
screen reader's keys. A regression shows another record's file, runs a pick for an item the state does not hold, trusts
a browser's claims, loads a picture from any address, or lets a shortcut fire with a modifier or in a text field.
Cluster 1ig -- scenarios 1.1680-1.1700. Type: U (pages built; events through ui.testing.Harness and ui.testing.run).
Covers: lex/lex_app/reflex/ui/pages/vocab.py (status tone, messages marked, each key, pick, keys),
lex/lex_app/reflex/ui/pages/exportparts.py, pages/jobparts.py (OutcomeView.load/stored/download), workspace.py
(Ending.record, drop_ending), handlers.py (export_record, the pick check), picks.py, pages/kinds.py (placed_sections),
pages/table_parts.py + pages/rows_table.py (ticked=, picture_address, search_feed), pages/declare.py
(opens_raw_pages), context.py + auth.py (claims), testing.py (params from the address, claims=), pages/cards.py,
pages/finds.py, state.py (ui_find).
Run: python -m lex pytest lex/test_project/tests/init/test_1ig_ui_family_i2.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import os
import tempfile
from types import SimpleNamespace
from unittest import mock

import pytest
import reflex as rx
from django.test import SimpleTestCase, override_settings
from reflex.compiler.compiler import compile_page

from lex import ui
from lex.lex_app.reflex import auth
from lex.lex_app.reflex._js import HERE
from lex.lex_app.reflex.ui import private, table_actions, testing, workspace
from lex.lex_app.reflex.ui.pages import declare, finds, rows_table
from lex.lex_app.reflex.ui.pages.jobparts import OutcomeView
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

REPORTS = ui.workspace("reports-1ig")
CALLS: list = []
SEEN: list = []
LEFT: list = []
MODE = {"stored": "file"}
GONE_ROWS: set = set()


class I2Fund(ui.State):
    """A fund's page: its report is prepared per fund, or offered as stored."""

    name: str = "Fund"
    tone: str = "warning"
    stage: str = "late"
    gone: bool = False
    lines: list[dict[str, str]] = [{"tone": "info", "text": "Use **Retry** or `--force`."}]
    touched: str = ""

    @ui.job(workspace=REPORTS)
    def make_report(self):
        CALLS.append(("job", self.params.get("key")))
        return ui.download(file=self.workspace(REPORTS).stage_file(f"report-{self.params.get('key')}.pdf", b"%PDF"))

    def _stored_report(self):
        CALLS.append(("stored", self.params.get("key"), self.user.id))
        self.touched = "written"                     # dropped: the method reads a copy
        if MODE["stored"] == "none":
            return None
        if MODE["stored"] == "fail":
            raise RuntimeError("the archive is down")
        return ui.download(data=b"%PDF stored", filename=f"stored-{self.params.get('key')}.pdf")

    @ui.action
    def archive(self):
        self.gone = True

    @ui.job(workspace=REPORTS)
    def make_plain(self):
        return None

    @ui.action
    def read_params(self):
        SEEN.append(dict(key=self.params.get("key"), tab=self.params.get("tab")))


class I2Guarded(ui.State):
    """A job its readers only may run: its stored file is read for them only."""

    @ui.job(workspace=REPORTS, requires=ui.permission("docs.Fund", "read"))
    def make_minutes(self):
        return ui.download(file=self.workspace(REPORTS).stage_file("minutes.pdf", b"%PDF"))

    def _stored_minutes(self):
        CALLS.append(("minutes", self.user.id))
        return ui.download(data=b"%PDF minutes", filename="minutes.pdf")


REPORT_CARD = ui.export("Report", prepare=I2Fund.make_report, record="key", stored="_stored_report")
MINUTES_CARD = ui.export("Minutes", prepare=I2Guarded.make_minutes, stored="_stored_minutes")
REPORT_KEY = "I2Fund.make_report"
MINUTES_KEY = "I2Guarded.make_minutes"


class I2Review(ui.State):
    """Documents decided one by one."""

    documents: list[dict[str, str]] = [{"id": "1", "name": "Deed", "decision": "keep", "include": ""},
                                       {"id": "2", "name": "Letter", "decision": "keep", "include": ""}]
    other: list[dict[str, str]] = []
    label: str = ""

    @ui.action
    def decide(self, key, value):
        SEEN.append(("decide", key, value))
        self.documents = [{**one, "decision": value} if one["id"] == key else one for one in self.documents]

    @ui.action
    def include(self, key, value):
        SEEN.append(("include", key, value))

    @ui.action
    def lonely(self, key, value):
        SEEN.append(("lonely", key, value))

    @ui.action
    def one_value(self, key):
        return None

    @ui.action
    def three_values(self, key, value, note=""):
        return None


class I2Pick(ui.State):
    """Rows ticked by a rule, kept by the server."""

    chosen: list[str] = ["1", "3", "9"]
    count: int = 0

    @ui.rows
    def people(self):
        rows = [{"id": "1", "name": "Ada"}, {"id": "2", "name": "Grace"}, {"id": "3", "name": "Alan"}]
        return [one for one in rows if one["id"] not in GONE_ROWS]

    @ui.action
    def by_rule(self):
        self.chosen = ["2"]

    @ui.action
    def remind(self, keys):
        SEEN.append(("remind", keys))


class I2Other(ui.State):
    chosen: list[str] = []


class I2Find(ui.State):
    """Two lists searched by one box."""

    @ui.rows
    def people(self, search):
        SEEN.append(("people", search))
        rows = [{"id": "1", "name": "Ada"}, {"id": "2", "name": "Grace"}]
        return [one for one in rows if search.lower() in one["name"].lower()]

    @ui.rows
    def orders(self):
        return [{"id": "7", "number": "Ada-7"}, {"id": "8", "number": "Bob-8"}]


class I2Tiles(ui.State):
    """A catalogue of tiles."""

    @ui.rows
    def tools(self):
        return [{"id": "1", "name": "Reports", "kind": "report", "page": ui.address(i2_tool_page, tool="1"),
                 "logo": "/static/report.png"},
                {"id": "2", "name": "Mail", "kind": "tool", "page": "/i2/not-an-address",
                 "logo": "javascript:alert(1)"},
                {"id": "3", "name": "Sync", "kind": "other", "page": ui.address(i2_tool_page, tool="3"),
                 "logo": "//elsewhere.test/x.png"},
                {"id": "4", "name": "Feed", "kind": "tool", "page": None, "logo": "https://cdn.test/feed.png"}]


@ui.page("/i2/funds/[key]")
def i2_fund_page():
    return ui.record(title="Fund", sections=[ui.section("Report", REPORT_CARD)])


@ui.page("/i2/tools/[tool]")
def i2_tool_page():
    return ui.record(title="Tool", sections=[ui.section("Tool", ui.text("A tool."))])


@ui.rule
def i2_admin(user, params):
    return "admin" in user.roles or "Only administrators may do this."


class I2Claims(ui.State):
    """What a handler reads of the sign-in's token."""

    @ui.action
    def who(self):
        SEEN.append((self.user.claims, self.user.roles, self.user.auth_time))

    @ui.action(requires=i2_admin)
    def purge(self):
        SEEN.append("purged")


class I2Keys(ui.State):
    """A list worked through by keys."""

    @ui.action
    def next(self):
        SEEN.append("next")

    @ui.action
    def open_current(self):
        SEEN.append("open")


class I2Leave(ui.State):
    """A lex.ui page whose leave is noted."""

    draft: str = ""

    @ui.action
    def left(self, to: str = ""):
        LEFT.append(to)


@ui.page("/i2/funds")
def i2_funds_page():
    return ui.record(title="Funds", sections=[ui.section("All", ui.text("Every fund."))])


@ui.page("/i2/draft", on_leave=I2Leave.left)
def i2_draft_page():
    return ui.record(title="Draft", sections=[ui.section("Draft", ui.text(I2Leave.draft))])


@ui.page("/i2/other")
def i2_other_page():
    return ui.record(title="Other", sections=[ui.section("Other", ui.text("Another page."))])


PAGES = ("/i2/funds/[key]", "/i2/tools/[tool]", "/i2/funds", "/i2/draft", "/i2/other")


def _finalize_pages():
    """Hand this module's pages to lex-app, as it does when the app starts (the other modules' are left as they are)."""
    others = {route: one for route, one in declare._DECLARED.items() if route not in PAGES and not one.done}
    for route in others:
        declare._DECLARED.pop(route)
    try:
        declare.finalize()
    finally:
        declare._DECLARED.update(others)


def _opener_of(events) -> str:
    """The page lex-app's opener among a page's load events names (``""`` without one)."""
    for one in events:
        if getattr(getattr(getattr(one, "handler", one), "fn", None), "__name__", "") == "ui_open":
            return str(one.args[0][1]).strip('"')
    return ""


def _real_app(*pages):
    """A real Reflex app installed by lex-app, ``pages`` added with app.add_page, then served: each page's load
    events as the backend answers them."""
    from reflex_base.registry import RegistrationContext

    from lex.lex_app.reflex.ui import leave

    with RegistrationContext.ensure_context().fork():
        app = rx.App()
        with mock.patch.object(app, "register_lifespan_task", lambda task: None), \
                mock.patch("lex.lex_app.reflex.ui.state.check_app_routes", lambda app: None), \
                mock.patch.object(declare, "_APP", None, create=True), \
                mock.patch.object(leave, "_PARTS", set(), create=True):
            declare.install(app)
            for fn, route, on_load in pages:
                app.add_page(fn, route=route, on_load=on_load)
            asgi = object()
            for one in app.api_transformer:             # the server makes the app: its transformers run
                asgi = one(asgi) if callable(one) else asgi
            from lex.lex_app.reflex.ui.state import ERROR_ROUTE

            routes = [*(route for _, route, _ in pages), ERROR_ROUTE]    # lex-app's own error page too
            return {route: list(app.get_load_events(route)) for route in routes}


def _walk(node, ancestors=()):
    """Every component under ``node`` with the components above it (a condition's branches included)."""
    yield node, ancestors
    for child in getattr(node, "children", None) or []:
        yield from _walk(child, (*ancestors, node))


def _attrs(node) -> dict:
    return getattr(node, "custom_attrs", None) or {}


async def _go(h, url):
    """The browser opens ``url``: its address, then lex-app's opener for the page declared there (its route)."""
    if h._opened:
        await h.navigate(url)
    else:
        await h.open_tab(url)
    route = testing._route_of(url.split("?")[0])
    if route in declare._DECLARED:
        await (await h.send(State, "ui_open", page=route)).wait_all()


def _session(steps, url="/", user="anna", **kwargs):
    async def scenario():
        async with testing.Harness(user=user, **kwargs) as h:
            await _go(h, url)
            result = await steps(h)
            await asyncio.sleep(0.05)
            return result

    return asyncio.run(scenario())


class TestCluster01ig_FamilyI2(SimpleTestCase):
    """Cluster 1ig: lex.ui family I2."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        _finalize_pages()

    def setUp(self) -> None:
        workspace.clear()
        private.clear()
        CALLS.clear()
        SEEN.clear()
        LEFT.clear()
        MODE["stored"] = "file"
        GONE_ROWS.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": self.dir.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(workspace.clear)

    # -- 1.1680 G20 -----------------------------------------------------------------------------------------------
    def test_1_1680_a_status_takes_its_tone_from_the_state(self) -> None:
        """
        Scenario 1.1680 (G20): ui.status(word, tone=State.tone).
        Given: a status whose word and tone are both state values, one with a fixed word and words= for codes.
        When:  each is built and compiled; then a state tone with tones= is declared.
        Then:  the badge's tone is matched in the browser over the five tones (any other value: neutral), the word is
               the state value, an empty word shows nothing; tones= with a state tone is refused (two sources); a fixed
               tone builds RFDS's badge as before.
        """
        ctx = Build(page="i2_status", route="/i2/status")
        shown = ui.status(I2Fund.stage, tone=I2Fund.tone, words={"late": "Late"})
        _, module = compile_page("/i2/status", ui.record(title="Fund", status=shown, sections=[
            ui.section("Notes", ui.text("x"))]).build(ctx))
        self.assertIn("tone", module)
        for tone in ("info", "success", "warning", "danger", "neutral"):
            self.assertIn(f'"{tone}"', module, f"the {tone} badge is drawn for that value")
        self.assertIn('"Late"', module, "a code's word")
        fixed = str(ui.status("Open", tone=I2Fund.tone).build(ctx))
        self.assertIn("tone", fixed)
        with self.assertRaises(ValueError) as both:
            ui.status(I2Fund.stage, tone=I2Fund.tone, tones={"late": "warning"})
        self.assertIn("not both", str(both.exception))
        self.assertIn("rfds-lozenge", str(ui.status("Open", tone="success").build(ctx)))

    # -- 1.1681 G36 -----------------------------------------------------------------------------------------------
    def test_1_1681_a_handlers_notices_carry_bold_and_code_only_when_marked(self) -> None:
        """
        Scenario 1.1681 (G36): ui.messages(lines, marked=True).
        Given: a state's lines holding `**Retry**` and a `` `--force` ``; the same lines without marked=; a fixed list.
        When:  each is built.
        Then:  marked lines are split in the browser on the two marks and drawn as strong and code elements marked for
               lex-app's stylesheet, everything else as text; unmarked lines are never split; a fixed list with
               marked=True draws the marks from the written sentence; marked= takes True or False only.
        """
        ctx = Build(page="i2_messages", route="/i2/messages")
        marked = str(ui.messages(I2Fund.lines, marked=True).build(ctx))
        self.assertIn(".split(", marked)
        self.assertIn("data-lex-strong", marked)
        self.assertIn("data-lex-code", marked)
        self.assertIn("slice(2, -2)", marked)
        # a piece is markup only where split() put a match, for bold and for code alike (review M1)
        self.assertRegex(marked, r"% 2 === 1 && \(\w+\)\.startsWith\('\*\*'\)")
        self.assertRegex(marked, r"% 2 === 1 && \(\w+\)\.startsWith\('`'\)")
        self.assertNotRegex(marked, r"[^1] && \(\w+\)\.startsWith\('\*\*'\)")
        self.assertNotIn("dangerouslySetInnerHTML", marked, "a line is never HTML")
        plain = str(ui.messages(I2Fund.lines).build(ctx))
        self.assertNotIn(".split(", plain)
        self.assertNotIn("data-lex-strong", plain)
        fixed = str(ui.messages([{"tone": "info", "text": "Press **Send**."}], marked=True).build(ctx))
        self.assertIn("data-lex-strong", fixed)
        with self.assertRaises(TypeError):
            ui.messages(I2Fund.lines, marked="yes")

    # -- 1.1682 G24 -----------------------------------------------------------------------------------------------
    def test_1_1682_an_exports_file_belongs_to_the_record_shown(self) -> None:
        """
        Scenario 1.1682 (G24): ui.export(record="key").
        Given: the report card on /i2/funds/[key], bound to `key`.
        When:  anna prepares the report on fund 7; the card reads its outcome there; she opens fund 8 and the card
               reads again; she asks for the download there; she goes back to fund 7.
        Then:  on fund 7 the card offers report-7.pdf; on fund 8 nothing of fund 7 is shown and the file is removed
               from the area (Download says it is no longer there); back on fund 7 there is nothing to offer either
               (dropped, not hidden) until the card offers what is stored.
        """
        ui.record(title="Fund", sections=[ui.section("Report", REPORT_CARD)]).build(
            Build(page="i2_fund", route="/i2/funds/[key]"))
        MODE["stored"] = "none"

        async def steps(h):
            await (await h.send(I2Fund, "make_report")).wait_all()
            await (await h.send(OutcomeView, "load", key=REPORT_KEY)).wait_all()
            on_seven = dict((await h._state(OutcomeView)).endings).get(REPORT_KEY)
            area = workspace.find(REPORTS.name, tab=h.token, owner="anna")
            files_before = [one.name for one in area.files]
            await _go(h, "/i2/funds/8")             # the same page on another record: the card reads again
            on_eight = dict((await h._state(OutcomeView)).endings).get(REPORT_KEY)
            files_after = [one.name for one in area.files]
            h.results.clear()
            await (await h.send(OutcomeView, "download", key=REPORT_KEY)).wait_all()
            refused = [str(getattr(one, "message", one)) for one in h.results]
            await _go(h, "/i2/funds/7")
            back = dict((await h._state(OutcomeView)).endings).get(REPORT_KEY)
            return on_seven, files_before, on_eight, files_after, refused, back

        on_seven, before, on_eight, after, refused, back = _session(steps, url="/i2/funds/7")
        self.assertEqual(on_seven["status"], "done")
        self.assertEqual(on_seven["file"]["name"], "report-7.pdf")
        self.assertEqual(before, ["report-7.pdf"])
        self.assertIsNone(on_eight, "another record's outcome is not shown")
        self.assertEqual(after, [], "and its file is removed")
        self.assertTrue(any("no longer there" in one for one in refused), refused)
        self.assertIsNone(back)
        self.assertEqual(CALLS.count(("job", "7")), 1)

    # -- 1.1701 G24 -----------------------------------------------------------------------------------------------
    def test_1_1701_a_page_without_the_record_leaves_the_file(self) -> None:
        """
        Scenario 1.1701 (G24, review I2-2): only the card's page on another record drops the file.
        Given: report-7.pdf prepared on /i2/funds/7.
        When:  the person opens the list /i2/funds (no record), a tool page /i2/tools/3 (no card), then fund 7 again.
        Then:  the file stays in the area on both pages, and back on fund 7 the card offers it.
        """
        MODE["stored"] = "none"

        async def steps(h):
            await (await h.send(OutcomeView, "load", key=REPORT_KEY)).wait_all()
            await (await h.send(I2Fund, "make_report")).wait_all()
            area = workspace.find(REPORTS.name, tab=h.token, owner="anna")
            files = []
            for url in ("/i2/funds", "/i2/tools/3"):
                await _go(h, url)
                await (await h.send(OutcomeView, "load")).wait_all()
                files.append([one.name for one in area.files])
            await _go(h, "/i2/funds/7")
            await (await h.send(OutcomeView, "load")).wait_all()
            return files, dict((await h._state(OutcomeView)).endings).get(REPORT_KEY)

        files, back = _session(steps, url="/i2/funds/7")
        self.assertEqual(files, [["report-7.pdf"], ["report-7.pdf"]])
        self.assertEqual(back["file"]["name"], "report-7.pdf")

    # -- 1.1702 G24 -----------------------------------------------------------------------------------------------
    def test_1_1702_a_record_bound_export_outside_a_page_lex_app_builds_is_refused(self) -> None:
        """
        Scenario 1.1702 (G24, re-review R1-2): `ui.embed(ui.export(..., record="key"))` in a page added with
        `app.add_page(fn)`, which lex-app does not build, has no page to show the record on.
        Given: the report card bound to `key`.
        When:  it is built with no page's route or address (as a plain app.add_page page learns it), then in a
               `ui.raw_build` page's build (an address).
        Then:  the first is a PageError saying to hand the page over with ui.raw_build or a lex_page, or to leave
               record= out; the second builds and its route is the page the card drops another record's file on.
        """
        from lex.lex_app.reflex.ui import handlers

        with self.assertRaises(PageError) as refused:
            ui.export("Report", prepare=I2Fund.make_report, record="key").build(Build(page="i2_plain"))
        self.assertIn("ui.raw_build", str(refused.exception))
        self.assertIn("leave `record=` out", str(refused.exception))
        ui.export("Report", prepare=I2Fund.make_report, record="key").build(
            Build(page="i2_raw", address="/i2/raw-funds/[key]"))
        self.assertIn("/i2/raw-funds/[key]", handlers._EXPORT_ROUTES[REPORT_KEY])

    # -- 1.1683 G24 (harness) -------------------------------------------------------------------------------------
    def test_1_1683_a_tabs_parameters_come_from_its_address(self) -> None:
        """
        Scenario 1.1683 (G24): ui.testing reads a tab's page parameters from its address, as a browser's router.
        Given: a declared page /i2/funds/[key].
        When:  a handler reads self.params on /i2/funds/7?tab=notes, then on /i2/funds/8; then with params= given.
        Then:  it reads key "7" and tab "notes", then key "8"; params= wins over the address.
        """
        ui.record(title="Fund", sections=[ui.section("Report", REPORT_CARD)]).build(
            Build(page="i2_fund", route="/i2/funds/[key]"))

        async def steps(h):
            await (await h.send(I2Fund, "read_params")).wait_all()
            await h.navigate("/i2/funds/8")
            await (await h.send(I2Fund, "read_params")).wait_all()

        _session(steps, url="/i2/funds/7?tab=notes")
        _session(lambda h: h.send(I2Fund, "read_params"), url="/i2/funds/7", params={"key": "given"})
        self.assertEqual(SEEN[:2], [{"key": "7", "tab": "notes"}, {"key": "8", "tab": None}])
        self.assertEqual(SEEN[2]["key"], "given")

    # -- 1.1684 G25 -----------------------------------------------------------------------------------------------
    def test_1_1684_a_file_stored_earlier_is_offered_without_the_job(self) -> None:
        """
        Scenario 1.1684 (G25): ui.export(stored="_stored_report").
        Given: the report card on fund 7 with nothing prepared, and a stored report.
        When:  the card opens (its load hands on the stored read); it opens again; anna downloads.
        Then:  the stored method ran once, as anna, for fund 7, and the job never; the card offers stored-7.pdf as
               done; what the method assigned to the state was dropped; Download hands out the staged file.
        """
        ui.record(title="Fund", sections=[ui.section("Report", REPORT_CARD)]).build(
            Build(page="i2_fund", route="/i2/funds/[key]"))

        async def steps(h):
            await (await h.send(OutcomeView, "load", key=REPORT_KEY)).wait_all()
            first = dict((await h._state(OutcomeView)).endings).get(REPORT_KEY)
            await (await h.send(OutcomeView, "load", key=REPORT_KEY)).wait_all()
            touched = (await h._state(I2Fund)).touched
            h.results.clear()
            await (await h.send(OutcomeView, "download", key=REPORT_KEY)).wait_all()
            return first, touched, [getattr(one, "filename", None) for one in h.results]

        first, touched, downloads = _session(steps, url="/i2/funds/7")
        self.assertEqual(CALLS, [("stored", "7", "anna")], "read once, as the person, for the record shown")
        self.assertEqual(first["status"], "done")
        self.assertEqual(first["file"]["name"], "stored-7.pdf")
        self.assertEqual(touched, "", "the method's writes are dropped")
        self.assertEqual(downloads, ["stored-7.pdf"])

    # -- 1.1685 G25 -----------------------------------------------------------------------------------------------
    def test_1_1685_a_stored_file_is_read_under_the_jobs_rules(self) -> None:
        """
        Scenario 1.1685 (G25): the stored read runs as the job would, and a failure is the card's outcome.
        Given: the minutes card (its job requires docs.Fund:read) and the report card whose stored read fails, or
               finds nothing.
        When:  bob, without the grant, opens the minutes card; anna, with it, opens it; the report card opens while
               the archive is down; then on another fund while nothing is stored.
        Then:  bob's card reads nothing (the method never ran for him); anna's offers minutes.pdf; the failure is a
               failed outcome with a reference, never the exception's words; nothing stored offers Prepare (no
               outcome) and is asked again on the next open, not in a loop.
        """
        ui.record(title="Minutes", sections=[ui.section("Minutes", MINUTES_CARD)]).build(
            Build(page="i2_minutes", route="/i2/minutes"))
        ui.record(title="Fund", sections=[ui.section("Report", REPORT_CARD)]).build(
            Build(page="i2_fund", route="/i2/funds/[key]"))

        async def card(h, key):
            await (await h.send(OutcomeView, "load", key=key)).wait_all()
            await asyncio.sleep(0.05)
            return dict((await h._state(OutcomeView)).endings).get(key)

        bob = _session(lambda h: card(h, MINUTES_KEY), url="/i2/minutes", user="bob")
        anna = _session(lambda h: card(h, MINUTES_KEY), url="/i2/minutes", grants=["docs.Fund:read"])
        self.assertIsNone(bob)
        self.assertEqual(anna["file"]["name"], "minutes.pdf")
        self.assertEqual(CALLS, [("minutes", "anna")])
        MODE["stored"] = "fail"
        failed = _session(lambda h: card(h, REPORT_KEY), url="/i2/funds/7")
        self.assertEqual(failed["status"], "failed")
        self.assertTrue(failed["reference"])
        self.assertNotIn("archive is down", failed["message"])
        MODE["stored"] = "none"
        CALLS.clear()

        async def twice(h):
            first = await card(h, REPORT_KEY)
            return first, await card(h, REPORT_KEY)

        self.assertEqual(_session(twice, url="/i2/funds/8"), (None, None))
        self.assertEqual(CALLS, [("stored", "8", "anna")] * 2, "asked once per open, never in a loop")

    # -- 1.1686 G25 -----------------------------------------------------------------------------------------------
    def test_1_1686_the_stored_option_is_checked_where_it_is_written_and_where_it_is_sent(self) -> None:
        """
        Scenario 1.1686 (G25): what stored= and record= take, and what a browser may name.
        Given: exports declared with a public method name, a handler, a name no method has, a record= that is not a
               name, and a job bound to two record parameters.
        When:  each is declared (and built); then a browser sends OutcomeView.stored for a job without stored=.
        Then:  each is refused saying what to write; the browser's event reads nothing.
        """
        for wrong in (dict(stored="stored_report"), dict(stored=I2Fund.archive), dict(record="fund key")):
            with self.subTest(wrong=wrong), self.assertRaises(TypeError):
                ui.export("Report", prepare=I2Fund.make_report, **wrong)
        with self.assertRaises(ValueError):
            ui.export("Report", prepare=I2Fund.make_report, record="fund")
        missing = ui.export("Minutes", prepare=I2Guarded.make_minutes, stored="_stored_minutes")
        with mock.patch.dict("lex.lex_app.reflex.ui.handlers._EXPORT_STORED", {MINUTES_KEY: "_nothing_here"}):
            with self.assertRaises(PageError) as none:
                missing.build(Build(page="i2_missing", route="/i2/missing"))
        self.assertIn("names no method", str(none.exception))

        async def steps(h):
            await (await h.send(OutcomeView, "stored", key="I2Fund.make_plain")).wait_all()
            await (await h.send(OutcomeView, "stored", key="ExportState.build_zip")).wait_all()
            area = workspace.find(REPORTS.name, tab=h.token, owner="anna")
            return workspace.ending_of(area, "I2Fund.make_plain"), list(h.outcomes)

        ending, outcomes = _session(steps, url="/i2/funds/7")
        self.assertEqual(CALLS, [])
        self.assertIsNone(ending, "a job without stored= is never read for a stored file")
        self.assertEqual([one for one in outcomes if one.kind != "ok"], [])

    # -- 1.1687 G26 -----------------------------------------------------------------------------------------------
    def test_1_1687_a_record_section_is_shown_by_the_state(self) -> None:
        """
        Scenario 1.1687 (G26): ui.record(sections=[ui.section(..., visible=State.flag)]).
        Given: a record page whose "Closed" section shows while I2Fund.gone, and "Details" always.
        When:  it is built (anchor navigation), and with tabs=True.
        Then:  the "Closed" section and its "On this page" entry are each under a condition on I2Fund.gone; "Details"
               is under none; with tabs a state value on a later tab hides that tab as before.
        """
        page = ui.record(title="Fund", sections=[
            ui.section("Details", ui.text("x")),
            ui.section("Closed", ui.message("This fund has been archived."), visible=I2Fund.gone)]).build(
            Build(page="i2_sections", route="/i2/sections"))
        conditioned = {}
        for node, above in _walk(page):
            attrs = _attrs(node)
            ident = str(getattr(node, "id", "") or "").strip('"')
            if attrs.get("data-slot") == "rfds-section" or attrs.get("data-rfds-target"):
                name = ident or attrs.get("data-rfds-target")
                kind = "section" if attrs.get("data-slot") == "rfds-section" else "entry"
                conditioned[(name, kind)] = any("gone" in str(getattr(one, "cond", "")) for one in above)
        self.assertTrue(conditioned[("closed", "section")], conditioned)
        self.assertTrue(conditioned[("closed", "entry")], conditioned)
        self.assertFalse(conditioned[("details", "section")])
        ui.record(title="Fund", tabs=True, sections=[
            ui.section("Details", ui.text("x")), ui.section("Closed", ui.text("y"), visible=I2Fund.gone)]).build(
            Build(page="i2_sections_tabs", route="/i2/sections-tabs"))

    # -- 1.1688 G26 -----------------------------------------------------------------------------------------------
    def test_1_1688_a_record_section_holds_buttons_in_its_heading(self) -> None:
        """
        Scenario 1.1688 (G26): ui.section(..., actions=[...]) on a record page.
        Given: a record page whose "Details" section has an "Archive" button.
        When:  it is built with anchor navigation, then with tabs=True.
        Then:  the button sits in the section's header (RFDS's section actions slot), after its heading; in a tab it
               sits at the top of the tab; a text in actions= is refused.
        """
        def build(tabs):
            return ui.record(title="Fund", tabs=tabs, sections=[
                ui.section("Details", ui.text("x"), actions=[ui.button("Archive", I2Fund.archive)]),
                ui.section("Other", ui.text("y"))]).build(Build(page="i2_heading", route="/i2/heading"))

        header = next(node for node, _ in _walk(build(False))
                      if _attrs(node).get("data-slot") == "rfds-section-header" and "Archive" in str(node))
        slots = [_attrs(child).get("data-slot") for child in header.children]
        self.assertEqual(slots[-1], "rfds-section-actions")
        self.assertIn("Archive", str(header.children[-1]))
        self.assertIn("Archive", str(build(True)))
        with self.assertRaises(PageError):
            ui.record(title="Fund", sections=[ui.section("Details", ui.text("x"), actions=[ui.text("no")])]).build(
                Build(page="i2_heading", route="/i2/heading"))

    # -- 1.1689 G31 -----------------------------------------------------------------------------------------------
    def test_1_1689_a_pick_reaches_its_handler_with_a_key_and_value_the_server_checked(self) -> None:
        """
        Scenario 1.1689 (G31): ui.each(I2Review.documents, ..., key="id") with ui.pick on each item.
        Given: the page built (a choice "Decision" keep/drop and a tick "Include" per document); two documents.
        When:  the browser sends decide("2", "drop"); decide("9", "drop") (no such item); decide("1", "burn") (no
               such option); include("1", "yes") (a tick's value is a bool); include("2", True).
        Then:  the first and the last run with the item's key as text; the others are refused in words and their
               handler never runs; the built page sends each item's own key. A further value sent with a press never
               reaches the body -- a picked handler takes exactly the key and the value, which 1.1690 holds at build;
               this only shows the press does not get past it.
        """
        page = ui.record(title="Review", sections=[ui.section("Documents", ui.each(
            I2Review.documents, lambda doc: ui.pick(doc["name"], I2Review.decide, value=doc["decision"],
                                                    options={"keep": "Keep", "drop": "Drop"}), key="id"),
            ui.each(I2Review.documents, lambda doc: ui.pick("Include", I2Review.include, value=doc["include"]),
                    key="id"))]).build(Build(page="i2_review", route="/i2/review"))
        compiled = str(page)
        self.assertIn("decide", compiled)
        self.assertIn('["id"]', compiled)

        async def steps(h):
            refusals = []
            for handler, key, value in (("decide", "2", "drop"), ("decide", "9", "drop"), ("decide", "1", "burn"),
                                        ("include", "1", "yes"), ("include", "2", True)):
                h.results.clear()
                await (await h.send(I2Review, handler, key=key, value=value)).wait_all()
                refusals.append([str(getattr(one, "message", "")) for one in h.results])
            return refusals, list((await h._state(I2Review)).documents)

        async def extra(h):
            h.results.clear()
            await (await h.send(I2Review, "decide", key="1", value="drop", note="forged")).wait_all()
            return [str(getattr(one, "message", "")) for one in h.results]

        refusals, documents = _session(steps, url="/i2/review")
        self.assertEqual(SEEN, [("decide", "2", "drop"), ("include", "2", True)])
        try:
            forged = _session(extra, url="/i2/review")
        except Exception:  # noqa: BLE001 - Reflex refusing the unknown argument outright is as good
            forged = ["refused by Reflex"]
        self.assertEqual(len(SEEN), 2, "a value beyond the key and the value never reaches the body (review M2)")
        self.assertTrue(forged)
        self.assertEqual(refusals[1], ["This item is no longer here."])
        self.assertEqual(refusals[2], ["That choice is not offered."])
        self.assertEqual(refusals[3], ["That choice is not offered."])
        self.assertEqual([one["decision"] for one in documents], ["keep", "drop"])

    # -- 1.1690 G31 -----------------------------------------------------------------------------------------------
    def test_1_1690_a_pick_is_refused_where_its_key_cannot_be_checked(self) -> None:
        """
        Scenario 1.1690 (G31): where ui.pick and ui.each(key=) may be written.
        Given: a pick outside a keyed each; a keyed each over a value that is no state field; a pick whose handler
               is no action, or takes one value; a handler given keys from two lists.
        When:  each is declared or built.
        Then:  each is refused saying what to write.
        """
        ctx = Build(page="i2_pick_wrong", route="/i2/pick-wrong")
        with self.assertRaises(PageError) as outside:
            ui.record(title="R", sections=[ui.section("S", ui.each(
                I2Review.documents, lambda doc: ui.pick("Include", I2Review.lonely, value=doc["include"])))]).build(ctx)
        self.assertIn("outside a keyed `ui.each`", str(outside.exception))
        with self.assertRaises(PageError):
            ui.record(title="R", sections=[ui.section("S", ui.each(
                [{"id": "1"}], lambda doc: ui.text("x"), key="id"))]).build(ctx)
        with self.assertRaises(TypeError):
            ui.pick("Go", I2Fund.make_report, value=I2Fund.name)
        with self.assertRaises(TypeError):
            ui.pick("Go", I2Review.one_value, value=I2Fund.name)
        with self.assertRaises(TypeError):
            ui.pick("Go", I2Review.three_values, value=I2Fund.name)
        ui.record(title="R", sections=[ui.section("S", ui.each(
            I2Review.documents, lambda doc: ui.pick("Include", I2Review.lonely, value=doc["include"]), key="id"))]
        ).build(ctx)
        with self.assertRaises(TypeError) as two:
            ui.record(title="R", sections=[ui.section("S", ui.each(
                I2Review.other, lambda doc: ui.pick("Include", I2Review.lonely, value=doc["include"]), key="id"))]
            ).build(Build(page="i2_pick_other", route="/i2/pick-other"))
        self.assertIn("already", str(two.exception))

    # -- 1.1691 G32 -----------------------------------------------------------------------------------------------
    def test_1_1691_a_tables_ticks_are_a_field_the_server_sets_and_keeps(self) -> None:
        """
        Scenario 1.1691 (G32): ui.table(..., select="many", ticked=I2Pick.chosen).
        Given: chosen holds "1", "3" and "9" (no such row); three rows.
        When:  the table opens; the person ticks row 2; a handler sets chosen to ["2"] (its tables read again); the
               person clears the ticks.
        Then:  the table opens with 1 and 3 ticked and the field keeps only those; the tick on 2 is written back;
               the handler's choice is the table's ticks; clearing empties the field.
        """
        table = ui.table(I2Pick.people, columns=["name"], select="many", ticked=I2Pick.chosen,
                         actions=[ui.button("Remind", I2Pick.remind, needs="many")])
        table.build(Build(page="i2_ticks", route="/i2/ticks", caption="People"))
        state = rows_table._CACHE_BY_TABLE[table]

        async def steps(h):
            seen = []

            async def look():
                seen.append((sorted((await h._state(state)).selected_ids), list((await h._state(I2Pick)).chosen)))

            await (await h.send(state, "open"))
            await look()
            await (await h.send(state, "toggle_row", row_id="2"))
            await look()
            await (await h.send(I2Pick, "by_rule")).wait_all()
            await asyncio.sleep(0.1)
            await (await h.send(state, "reread"))
            await look()
            await (await h.send(state, "clear_selection"))
            await look()
            await (await h.send(state, "toggle_row", row_id="1"))
            await (await h.send(state, "toggle_row", row_id="3"))
            GONE_ROWS.add("3")                              # row 3 goes; the table's kept rows expire
            rows_table.forget_rows(tab=h.token)
            await (await h.send(I2Pick, "remind", keys=table_actions.TOKEN + state.get_full_name())).wait_all()
            await look()
            return seen

        seen = _session(steps, url="/i2/ticks")
        self.assertEqual(seen[0], (["1", "3"], ["1", "3"]))
        self.assertEqual(seen[1], (["1", "2", "3"], ["1", "3", "2"]))
        self.assertEqual(seen[2], (["2"], ["2"]))
        self.assertEqual(seen[3], ([], []))
        self.assertEqual(seen[4], (["1"], ["1"]), "a refused action drops the gone row from the field too (M3)")
        self.assertNotIn(("remind", ["1", "3"]), SEEN)

    # -- 1.1692 G32 -----------------------------------------------------------------------------------------------
    def test_1_1692_ticked_takes_a_list_field_of_the_rows_state(self) -> None:
        """
        Scenario 1.1692 (G32): what ticked= takes.
        Given: ticked= without select=, a field of another state, a field that is no list of text, a model table.
        When:  each table is built.
        Then:  each is refused saying what to write.
        """
        ctx = Build(page="i2_ticks_wrong", route="/i2/ticks-wrong", caption="People")
        for wrong in (dict(ticked=I2Pick.chosen), dict(select="many", ticked=I2Other.chosen),
                      dict(select="many", ticked=I2Pick.count)):
            with self.subTest(wrong=sorted(wrong)), self.assertRaises(PageError):
                ui.table(I2Pick.people, columns=["name"], **wrong).build(ctx)
        with self.assertRaises(TypeError):
            ui.table(I2Pick.people, columns=["name"], select="many", ticked=["1"])

    # -- 1.1693 G34 -----------------------------------------------------------------------------------------------
    def test_1_1693_a_raw_page_sends_lex_apps_opener(self) -> None:
        """
        Scenario 1.1693 (G34): lex-app adds ui.State.ui_open(route) to the load events of every page the app holds.
        Given: a real Reflex app installed by lex-app, a raw page added with app.add_page (with an on_load of its
               own), one that sends ui_open already, a ui.raw_build page, lex-app's own signing-out and not-found
               pages, and lex-app's error page.
        When:  the server makes the app (its transformers run).
        Then:  the raw page's load events end with ui_open("/i2raw"), after its own; the page that sent it keeps one;
               the raw_build page gets it; lex-app's own pages are left as lex-app made them (no on_leave beside a
               sign-out).
        """
        from lex.lex_app.reflex import app as lex_app_module
        from lex.lex_app.reflex.ui.state import ERROR_ROUTE

        def raw_page():
            return rx.text("raw")

        from lex.lex_app.reflex import shell

        def tools_page():
            return rx.text("tools")

        events = _real_app((raw_page, "/i2raw", I2Leave.left),
                           (raw_page, "/i2opened", State.ui_open("/i2opened")),
                           (ui.raw_build(tools_page, route="/i2tools"), "/i2tools", None),
                           (lex_app_module._signing_out, "/i2logout", None),
                           (shell.not_found_page, "/i2missing", None))

        def names(found):
            return [getattr(getattr(getattr(one, "handler", one), "fn", None), "__name__", "") for one in found]

        self.assertEqual(names(events["/i2raw"]), ["left", "ui_open"])
        self.assertEqual(_opener_of(events["/i2raw"]), "/i2raw")
        self.assertEqual(names(events["/i2opened"]), ["ui_open"])
        self.assertEqual(names(events["/i2tools"]), ["ui_open"], "a ui.raw_build page is a project's page too (R1-1)")
        self.assertNotIn("ui_open", names(events["/i2logout"]))
        self.assertNotIn("ui_open", names(events["/i2missing"]))
        self.assertNotIn("ui_open", names(events[ERROR_ROUTE]))

    # -- 1.1694 G34 -----------------------------------------------------------------------------------------------
    def test_1_1694_a_raw_page_between_two_pages_runs_on_leave_and_the_reset_follows(self) -> None:
        """
        Scenario 1.1694 (G34, review I2-1): A -> a raw page -> B.
        Given: lex.ui page /i2/draft (on_leave=I2Leave.left) holding a draft; a raw page /i2raw whose opener is the
               one lex-app added to it when the app was served; lex.ui page /i2/other.
        When:  the tab opens /i2/draft, types a draft, opens /i2raw (sending the load events the backend answers), then
               /i2/other; and, in another tab, /i2/draft -> /i2raw -> /i2/draft.
        Then:  on_leave runs once, at the raw page, given its address; the draft is kept while the tab is on the raw
               page (lex.ui does not know what it shows) and reset once it opens /i2/other; back on /i2/draft itself
               nothing of the page is reset (the page the tab shows).
        """
        def raw_page():
            return rx.text("raw")

        raw = _opener_of(_real_app((raw_page, "/i2raw", None))["/i2raw"])
        self.assertEqual(raw, "/i2raw", "lex-app added the opener")

        async def steps_to(h, last):
            await h.set_fields(I2Leave, draft="typed")
            await h.navigate("/i2raw")
            await (await h.send(State, "ui_open", page=raw)).wait_all()
            await asyncio.sleep(0.05)
            on_raw = (await h._state(I2Leave)).draft
            await _go(h, last)
            await asyncio.sleep(0.05)
            return on_raw, (await h._state(I2Leave)).draft

        on_raw, after = _session(lambda h: steps_to(h, "/i2/other"), url="/i2/draft")
        self.assertEqual(LEFT, ["/i2raw"])
        self.assertEqual(on_raw, "typed", "on the raw page: nothing reset yet")
        self.assertEqual(after, "", "on /i2/other: the left page's state is reset")
        LEFT.clear()
        on_raw, back = _session(lambda h: steps_to(h, "/i2/draft"), url="/i2/draft")
        self.assertEqual((on_raw, back), ("typed", "typed"), "back on the page itself: nothing of it is reset")

    # -- 1.1695 G37 -----------------------------------------------------------------------------------------------
    def test_1_1695_a_handler_and_a_rule_read_the_tokens_claims(self) -> None:
        """
        Scenario 1.1695 (G37): self.user.claims, .roles, .auth_time; a @ui.rule over user.roles.
        Given: the person's token holds realm role "admin", the app's client role "editor" and an auth_time.
        When:  a handler reads them; the rule-guarded purge is pressed with them and without them.
        Then:  the handler sees a copy of the claims, the roles realm first then the client's, the sign-in time in UTC;
               without claims it sees {} / [] / None; purge runs with the admin role only.
        """
        from oauth2_authcodeflow.conf import settings

        claims = {"sub": "anna", "auth_time": 1764590400, "realm_access": {"roles": ["admin"]},
                  "resource_access": {"i2-client": {"roles": ["editor", "admin"]},
                                      "other-client": {"roles": ["root"]}}}
        with override_settings(OIDC_RP_CLIENT_ID="i2-client"):
            self.assertEqual(settings.OIDC_RP_CLIENT_ID, "i2-client")
            testing.run(I2Claims, "who", claims=claims)
        testing.run(I2Claims, "who")
        self.assertEqual(SEEN[0][0], claims)
        self.assertEqual(SEEN[0][1], ["admin", "editor"])
        self.assertEqual(SEEN[0][2], datetime.datetime(2025, 12, 1, 12, 0, tzinfo=datetime.timezone.utc))
        self.assertEqual(SEEN[1], ({}, [], None))
        SEEN.clear()
        allowed = testing.run(I2Claims, "purge", claims=claims)
        refused = testing.run(I2Claims, "purge", claims={"realm_access": {"roles": ["viewer"]}})
        self.assertEqual(SEEN, ["purged"])
        self.assertFalse(allowed.denied)
        self.assertTrue(refused.denied or refused.refused)
        with self.assertRaises(TypeError):
            testing.Harness(claims=["admin"])

    # -- 1.1696 G37 -----------------------------------------------------------------------------------------------
    def test_1_1696_the_claims_are_the_servers_verified_tokens(self) -> None:
        """
        Scenario 1.1696 (G37): auth.claims_of, which lex-app's own session resolver reads.
        Given: the token the server holds for a sign-in.
        When:  its claims are read twice while it is valid; a token that does not verify; no token; an expired one.
        Then:  verified once and kept (a copy each time); one that fails gives {}; none gives {}; an expired token is
               not kept; lex-app's resolver reads the session's own token, never an argument.
        """
        import time

        valid = {"sub": "anna", "exp": time.time() + 600, "realm_access": {"roles": ["admin"]}}
        calls = []

        def verify(token):
            calls.append(token)
            if token == "bad":
                raise ValueError("invalid_signature")
            return dict(valid) if token != "old" else {**valid, "exp": time.time() - 5}

        with mock.patch("oauth2_authcodeflow.jwt_validation.validate_access_token", verify), \
                mock.patch.dict(auth._CLAIMS, clear=True):
            first = asyncio.run(auth.claims_of("t1"))
            first["realm_access"]["roles"].append("changed")
            second = asyncio.run(auth.claims_of("t1"))
            bad = asyncio.run(auth.claims_of("bad"))
            asyncio.run(auth.claims_of("bad"))
            none = asyncio.run(auth.claims_of(""))
            asyncio.run(auth.claims_of("old"))
            asyncio.run(auth.claims_of("old"))
        self.assertEqual(second["realm_access"]["roles"], ["admin"], "a copy each time")
        self.assertEqual(calls.count("t1"), 1)
        self.assertEqual((bad, none), ({}, {}))
        self.assertEqual(calls.count("bad"), 1, "a token that failed is not verified again at once (M7)")
        self.assertEqual(calls.count("old"), 2, "an expired token is never kept")

        from lex.lex_app.reflex import session as sessions
        from lex.lex_app.reflex.ui import context

        state = SimpleNamespace(router=SimpleNamespace(session=SimpleNamespace(client_token="tab"), url="/",
                                                       page=SimpleNamespace(params={})))

        async def held(digest):
            return "server-token"

        async def read(token):
            return {"token": token}

        with mock.patch.object(sessions, "binding_digest", lambda target: "d"), \
                mock.patch.object(sessions, "profile", lambda target: {"sub": "anna"}), \
                mock.patch.object(sessions, "access_token_of", held), mock.patch.object(auth, "claims_of", read):
            resolved = asyncio.run(context._default_resolve(state))
            self.assertEqual(asyncio.run(resolved.claims()), {"token": "server-token"})

    # -- 1.1697 G38 -----------------------------------------------------------------------------------------------
    def test_1_1697_a_card_shows_a_safe_picture_an_icon_and_is_one_link(self) -> None:
        """
        Scenario 1.1697 (G38): ui.cards(icon=, picture=, open=).
        Given: tiles with an icon by their kind, a picture field (an app path, a script address, a host-relative
               address, an https address) and an open field (two addresses, a plain text, nothing).
        When:  the rows reach the browser through the cards' own rules; the cards are built and compiled.
        Then:  only the app path and the https picture are kept; only an address opens a card (anything else is "");
               the title is the card's one link, marked for the stretched-link rule lex-app's stylesheet holds, the
               picture is decorative; an unknown icon or a wrong field is refused.
        """
        tiles = ui.cards(I2Tiles.tools, title="name", icon=("kind", {"report": "file-text", "tool": "wrench"}),
                         picture="logo", open="page")
        rows = testing.rows(I2Tiles.tools, table=tiles)
        self.assertEqual([row["logo"] for row in rows], ["/static/report.png", "", "", "https://cdn.test/feed.png"])
        self.assertEqual([row["page"] for row in rows], ["/i2/tools/1", "", "/i2/tools/3", ""])
        built = ui.cards(I2Tiles.tools, title="name", icon=("kind", {"report": "file-text", "tool": "wrench"}),
                         picture="logo", open="page").build(Build(page="i2_tiles", route="/i2/tiles"))
        _, module = compile_page("/i2/tiles", built)
        self.assertIn("data-lex-card-link", module)
        self.assertIn("data-lex-card-open", module)
        self.assertIn('alt:""', module.replace(" ", ""))
        css = (HERE / "lex_rfds.css").read_text(encoding="utf-8")
        self.assertIn("[data-lex-card-link]::after", css)
        with self.assertRaises(ValueError):
            ui.cards(I2Tiles.tools, title="name", icon="no-such-icon-anywhere")
        with self.assertRaises(ValueError):
            ui.cards(I2Tiles.tools, title="name", open="the page")

    # -- 1.1698 G39 -----------------------------------------------------------------------------------------------
    def test_1_1698_one_box_searches_several_tables_each_on_the_server(self) -> None:
        """
        Scenario 1.1698 (G39): FIND = ui.find(...); ui.table(..., search=FIND) twice.
        Given: a page with the box and two tables, one whose handler searches itself, one matched on its columns.
        When:  both tables open; the box sends "ada"; a feed no build registered is sent; a 300-character text; a
               table opens after the search.
        Then:  both tables search: the handler is asked for "ada", the other keeps its matching rows; neither draws a
               box of its own; the unknown feed does nothing; the text is cut to 200 characters; the late table
               starts with the box's text.
        """
        find = ui.find("Search people and orders")
        people = ui.table(I2Find.people, columns=["name"], search=find)
        orders = ui.table(I2Find.orders, columns=["number"], search=find)
        ctx = Build(page="i2_find", route="/i2/find", caption="Rows")
        page = ui.record(title="Directory", sections=[ui.section("Search", find), ui.section("People", people),
                                                      ui.section("Orders", orders)]).build(ctx)
        feed = find.feed(ctx)
        slot = '"data-slot":"rfds-search-input"'
        self.assertEqual(str(page).count(slot), str(find.build(ctx)).count(slot), "the tables draw no box of their own")
        self.assertIn("ui_find", str(page))
        people_state, orders_state = rows_table._CACHE_BY_TABLE[people], rows_table._CACHE_BY_TABLE[orders]

        async def steps(h):
            await (await h.send(people_state, "open"))
            await (await h.send(orders_state, "open"))
            await (await h.send(State, "ui_find", feed=feed, text="ada")).wait_all()
            shown = ([r["name"] for r in (await h._state(people_state)).page_rows],
                     [r["number"] for r in (await h._state(orders_state)).page_rows])
            await (await h.send(State, "ui_find", feed="find-nothing", text="bob")).wait_all()
            unknown = (await h._state(people_state)).query
            await (await h.send(State, "ui_find", feed=feed, text="x" * 300)).wait_all()
            cut = len((await h._state(orders_state)).query)
            kept = len(dict((await h._state(State)).ui_found)[feed])
            await (await h.send(State, "ui_find", feed=feed, text="bob")).wait_all()
            await (await h.send(orders_state, "close"))
            await (await h.send(orders_state, "open"))
            late = (await h._state(orders_state)).query
            await _go(h, "/i2/other")                    # a new visit: the box starts empty
            return shown, unknown, (cut, kept), late, dict((await h._state(State)).ui_found)

        shown, unknown, cut, late, after_visit = _session(steps, url="/i2/find")
        self.assertEqual(shown, (["Ada"], ["Ada-7"]))
        self.assertIn(("people", "ada"), SEEN)
        self.assertEqual(unknown, "ada")
        self.assertEqual(cut, (200, 200), "the box's own text is cut too")
        self.assertEqual(after_visit, {})
        self.assertEqual(late, "bob")
        self.assertIn(feed, finds._FEEDS)

    # -- 1.1699 G40 -----------------------------------------------------------------------------------------------
    def test_1_1699_shortcuts_press_a_regions_buttons_and_never_the_browsers_keys(self) -> None:
        """
        Scenario 1.1699 (G40): ui.keys(part, keys={...}, label=...).
        Given: a list with ArrowDown and Enter shortcuts and a letter.
        When:  it is built and compiled; then keys of the browser and the screen reader are declared.
        Then:  the region is a labelled group saying its shortcuts; its handler ignores a key with Ctrl, Alt, Meta or
               Shift, in a field, a list box or a menu, and Enter on a control; it presses the region's own button,
               never a disabled one; the buttons call their handlers as a click would; Tab, Escape, Space, Home, a
               combination and a key named twice are refused; a key needs a button with a handler.
        """
        region = ui.keys(ui.each(I2Review.documents, lambda doc: ui.text(doc["name"])),
                         keys={"ArrowDown": ui.button("Next", I2Keys.next), "Enter": ui.button("Open",
                                                                                                I2Keys.open_current),
                               "N": ui.button("Next again", I2Keys.next)}, label="Documents")
        built = ui.record(title="Inbox", sections=[ui.section("Documents", region)]).build(
            Build(page="i2_keys", route="/i2/keys"))
        _, module = compile_page("/i2/keys", built)
        flat = module.replace(" ", "")
        self.assertIn('"aria-keyshortcuts":"ArrowDownEnterN"', flat)
        for needed in ("e.ctrlKey", "e.altKey", "e.metaKey", "e.shiftKey", "input, textarea, select", "listbox",
                       "key === 'Enter'", "button.disabled", "data-lex-key", "open_current", "data-rfds-hotkey-region",
                       "=== 'off'", "shortcuts"):
            self.assertIn(needed, module, needed)
        twice = ui.record(title="Inbox", sections=[ui.section("Two lists", *[ui.keys(
            ui.text("x"), keys={"Enter": ui.button("Open", I2Keys.open_current)}, label="Documents") for _ in (1, 2)])]
        ).build(Build(page="i2_keys_twice", route="/i2/keys-twice"))
        ids = [str(getattr(node, "id", "")).strip('"') for node, _ in _walk(twice)
               if _attrs(node).get("data-rfds-hotkey-region")]
        self.assertEqual(len(ids), 2)
        self.assertEqual(len(set(ids)), 2, "two regions of one label get two ids (R1-3)")
        self.assertEqual(ids[1], ids[0] + "-2")
        labelled = [node for node, _ in _walk(twice) if "aria-label" in _attrs(node)
                    and "Documents" in str(_attrs(node)["aria-label"])]
        self.assertEqual(len(labelled), 2, "each region names its part once, never its inner element too")
        for wrong in ("Tab", "Escape", " ", "Home", "PageDown", "ctrl+s", "F5", "ab"):
            with self.subTest(key=wrong), self.assertRaises(ValueError):
                ui.keys(ui.text("x"), keys={wrong: ui.button("Go", I2Keys.next)}, label="List")
        with self.assertRaises(ValueError):
            ui.keys(ui.text("x"), keys={"a": ui.button("Go", I2Keys.next), "A": ui.button("Go", I2Keys.next)},
                    label="List")
        with self.assertRaises(TypeError):
            ui.keys(ui.text("x"), keys={"Enter": ui.link("Go", href="https://example.com")}, label="List")
        with self.assertRaises(TypeError):
            ui.keys(ui.text("x"), keys={"Enter": ui.button("Go", I2Keys.next)}, label="")

    # -- 1.1700 G40 -----------------------------------------------------------------------------------------------
    def test_1_1700_a_shortcuts_button_keeps_its_server_rules(self) -> None:
        """
        Scenario 1.1700 (G40): a key presses the same button a click would.
        Given: a region whose Enter presses a button of the rule-guarded purge.
        When:  it is built; then purge is sent as its button sends it, with and without the admin role.
        Then:  the region builds with the button's own event; the rule decides on the server: purge runs for the
               admin only.
        """
        built = str(ui.keys(ui.text("x"), keys={"Enter": ui.button("Purge", I2Claims.purge)}, label="List").build(
            Build(page="i2_keys_rule", route="/i2/keys-rule")))
        self.assertIn("purge", built)
        testing.run(I2Claims, "purge", claims={"realm_access": {"roles": ["admin"]}})
        testing.run(I2Claims, "purge")
        self.assertEqual(SEEN, ["purged"])
