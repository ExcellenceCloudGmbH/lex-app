"""Every page renders: its setup runs, every demo builds, every internal link resolves."""

import re

import pytest

from docs_site import content, nav
from docs_site.layout import route_of
from docs_site.render import render_page

SLUGS = ["index", *nav.ordered()]
ROUTES = {route_of(s) for s in SLUGS}
ANCHORS = {route_of(s): {a for _, _, a in content.load(s).headings} for s in SLUGS}


@pytest.mark.parametrize("slug", SLUGS)
def test_the_page_renders(slug):
    render_page(content.load(slug))


@pytest.mark.parametrize("slug", SLUGS)
def test_internal_links_resolve(slug):
    for target in re.findall(r"\]\((/[^)\s]*)\)", content.load(slug).source):
        path, _, frag = target.partition("#")
        if path.startswith("/md/") or path in ("/llms.txt", "/llms-full.txt"):
            continue
        assert path in ROUTES, f"{slug}: link to {target}"
        if frag:
            assert frag in ANCHORS[path], f"{slug}: no #{frag} on {path}"
    # a link to a heading of the same page: the heading must be on this page (a split page moves them)
    own = {a for _, _, a in content.load(slug).headings}
    for frag in re.findall(r"\]\(#([^)\s]+)\)", content.load(slug).source):
        assert frag in own, f"{slug}: no #{frag} on this page"


def test_the_first_dashboard_closes_a_fund():
    import sys

    from docs_site.sandbox.api import SandboxApi
    from docs_site.sandbox.models import Fund
    from docs_site.sandbox.store import Store
    from lex.lex_app.reflex.ui import testing

    render_page(content.load("start-here/first-dashboard"))
    funds = sys.modules["docs_site.pages.start_here_first_dashboard"].Funds
    api = SandboxApi(Store().tab("x"))
    testing.run(funds, "close", grants=[("docs.Fund", "edit")], api=api, pk=2)
    assert api.get(Fund, 2)["status"] == "closed"


def test_a_viewer_cannot_close_a_fund():
    import sys

    from docs_site.sandbox.api import SandboxApi
    from docs_site.sandbox.models import Fund
    from docs_site.sandbox.store import Store
    from lex.lex_app.reflex.ui import testing

    render_page(content.load("start-here/first-dashboard"))
    funds = sys.modules["docs_site.pages.start_here_first_dashboard"].Funds
    api = SandboxApi(Store().tab("x"))
    result = testing.run(funds, "close", grants=[("docs.Fund", "read")], api=api, pk=2)
    assert result.denied
    assert api.get(Fund, 2)["status"] == "investing"


@pytest.mark.parametrize("slug", SLUGS)
def test_the_code_a_reader_sees_is_the_code_that_runs(slug):
    """A setup fence that defines a class is followed by a plain copy of it, with the reader's import."""
    fences = re.findall(r"```python( exec)?\n(.*?)```", content.load(slug).source, flags=re.S)
    for index, (is_exec, code) in enumerate(fences):
        if is_exec and "class " in code:
            assert index + 1 < len(fences) and not fences[index + 1][0], f"{slug}: setup with no shown copy"
            shown = fences[index + 1][1]
            assert shown == code.replace("docs_site.sandbox.models", "myproject.models"), \
                f"{slug}: the shown copy differs from the setup that runs"


def test_all_reads_past_the_first_page():
    """The sandbox's self.api.all is lex.ui's own: page after page, ties broken on the id."""
    from docs_site.sandbox.api import SandboxApi
    from docs_site.sandbox.models import Fund
    from docs_site.sandbox.store import Store

    calls = []

    class Spy(SandboxApi):
        def list(self, model, **kwargs):
            calls.append((kwargs.get("ordering"), kwargs.get("per_page")))
            return super().list(model, **kwargs)

    api = Spy(Store().tab("all"))
    assert [r["id"] for r in api.all(Fund)] == [1, 2, 3, 4, 5, 6]
    api.all(Fund, ordering="-vintage")
    assert calls == [("id", 1000), ("-vintage,id", 1000)]
    for n in range(1100):
        api.create(Fund, {"name": f"Fund {n}", "status": "investing"})
    assert len(api.all(Fund)) == 1106
    assert len(api.all(Fund, filters={"status": "investing"})) == 1103


def test_all_refuses_more_than_it_holds(monkeypatch):
    import pytest

    from docs_site.sandbox.api import SandboxApi
    from docs_site.sandbox.models import Fund
    from docs_site.sandbox.store import Store
    from lex import ui
    from lex.lex_app.reflex.ui import context

    monkeypatch.setattr(context, "ALL_LIMIT", 5)
    with pytest.raises(ui.Refuse, match="There are 6 funds here, more than can be shown at once"):
        SandboxApi(Store().tab("all")).all(Fund)


def test_no_page_copies_a_paging_helper():
    """Every record is self.api.all; a page that pages by hand shows the reader the old way."""
    for path in sorted(content.CONTENT.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        assert "def every(" not in text and "every(self.api" not in text, path.name


def test_the_dialog_example_checks_and_renames():
    """The dialogs page's example runs as written, through its dialog: the check refuses a closed fund, the submit
    renames; rename sent straight, or for a fund closed while the dialog was open, runs nothing."""
    import asyncio
    import sys

    from docs_site.sandbox.api import SandboxApi
    from docs_site.sandbox.models import Fund
    from docs_site.sandbox.store import Store
    from lex.lex_app.reflex.ui import review, testing
    from lex.lex_app.reflex.ui.pages import dialogs
    from lex.lex_app.reflex.ui.state import State

    render_page(content.load("let-people-act/dialogs"))
    page = sys.modules["docs_site.pages.let_people_act_dialogs"]
    renaming = page.Renaming
    ident = next(one for one, declared in dialogs._OPENED.items() if declared is page.RENAME)
    api = SandboxApi(Store().tab("dialog"))
    review.clear()
    before = api.get(Fund, 2)["name"]

    async def scenario():
        async with testing.Harness(grants=[("docs.Fund", "edit")], api=api) as h:
            await h.open_tab()
            await (await h.send(State, "ui_dialog", dialog=ident, args=[1]))       # Northbridge Growth I is closed
            closed = (await h._state(State)).ui_asking
            await (await h.send(renaming, "rename", pk=1, values={"name": "Forced"}))   # sent straight
            await (await h.send(State, "ui_dialog", dialog=ident, args=[2]))
            opened = ((await h._state(State)).ui_asking, (await h.fields(renaming))["name"])
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"name": "Renamed fund"})).wait_all()
            await asyncio.sleep(0.05)
            await (await h.send(State, "ui_dialog", dialog=ident, args=[2]))
            api.update(Fund, 2, {"status": "closed"})                              # closed while the dialog is open
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"name": "Too late"})).wait_all()
            await asyncio.sleep(0.05)
            return closed, opened, [o.message for o in h.outcomes if o.kind == "refused"]

    closed, opened, refused = asyncio.run(scenario())
    assert closed == ""
    assert opened == (ident, before), "the check filled the field with the fund's name"
    assert api.get(Fund, 1)["name"] == "Northbridge Growth I", "rename sent straight ran nothing"
    assert api.get(Fund, 2)["name"] == "Renamed fund", "the dialog renamed; the late one ran nothing"
    assert "Northbridge Growth I is closed: its name stays." in refused
    assert "This dialog is no longer current. Open it again." in refused
    assert "Renamed fund is closed: its name stays." in refused


def test_the_exclusive_example_says_how_it_went():
    """The jobs page's exclusive job holds its page while it runs and ends with its two lines (toasts here)."""
    import asyncio
    import sys

    from docs_site.sandbox.api import SandboxApi
    from docs_site.sandbox.store import Store
    from lex.lex_app.reflex.ui import testing
    from lex.lex_app.reflex.ui.state import State

    render_page(content.load("long-running-work/jobs"))
    statements = sys.modules["docs_site.pages.long_running_work_jobs"].Statements

    async def scenario():
        async with testing.Harness(api=SandboxApi(Store().tab("jobs"))) as h:
            await h.open_tab()
            job = await h.send(statements, "send_all")
            await asyncio.sleep(0.2)
            held = dict((await h._state(State)).ui_exclusive)
            await (await h.send(statements, "recount"))
            await job.wait_all()
            return held, dict((await h._state(State)).ui_lines), [t.message for t in h.results if hasattr(t, "tone")]

    held, lines, toasts = asyncio.run(scenario())
    assert held["words"] == "Send statements"
    assert toasts[0] == "Send statements is running. Try again when it has finished."
    # This site's pages are raw Reflex pages (ui.embed): lex.ui does not know them, so the lines are toasts.
    assert toasts[1:] == ["6 statements sent.", "One investor has no address on file."]
    assert lines == {}


def test_the_file_example_takes_a_pdf_and_refuses_another_file(tmp_path, monkeypatch):
    """The forms page's file example runs as written: a PDF dropped through Reflex's upload route is staged in the
    statements workspace and handed to the handler; a file that is not a PDF is refused at the field."""
    import asyncio
    import sys

    from lex.lex_app.reflex.ui import testing, workspace
    from lex.lex_app.reflex.ui.state import State

    monkeypatch.setenv("LEX_UI_WORKSPACE_DIR", str(tmp_path / "ws"))
    workspace.clear()
    render_page(content.load("let-people-act/forms"))
    page = sys.modules["docs_site.pages.let_people_act_forms"]
    statements = page.Statements
    pdf = b"%PDF-1.7\n" + b"x" * 400

    async def scenario():
        async with testing.Harness() as h:
            await h.open_tab()
            await h.upload(statements.check_statement, "statement", {"notes.pdf": b"plain text " * 40})
            refused = dict((await h._state(State)).ui_invalid)
            await h.upload(statements.check_statement, "statement", {"march.pdf": pdf})
            await (await h.send(statements, "check_statement", values={"month": "2026-03-01"}))
            return refused, await h.fields(statements)

    refused, fields = asyncio.run(scenario())
    assert "notes.pdf is not a PDF." in refused.values()
    assert fields["summary"] == f"march.pdf, {len(pdf):,} bytes, for March 2026."
    assert fields["statement"].name == "march.pdf"


def test_the_steps_example_refuses_a_locked_step_and_moves_on():
    """The steps page's example runs as written: Send is refused while the plan is not reviewed; choosing and
    approving move the page on through the address, within one visit."""
    import asyncio
    import sys

    from lex import ui
    from lex.lex_app.reflex.ui import testing
    from lex.lex_app.reflex.ui.pages.parts import Build
    from lex.lex_app.reflex.ui.state import State

    render_page(content.load("let-people-act/steps-and-confirmations"))
    page = sys.modules["docs_site.pages.let_people_act_steps_and_confirmations"]
    plan = page.Plan
    source = content.load("let-people-act/steps-and-confirmations").source
    declared = source.split('@ui.page("/plans/send", nav="Plans")\n', 1)[1].split("```", 1)[0]
    scope = {"ui": ui, "Plan": plan}
    exec(compile(declared, "<steps example>", "exec"), scope)       # the page function as the reader writes it
    scope["send_plan"]().build(Build(page="send_plan", route="/plans/send"))

    async def scenario():
        async with testing.Harness() as h:
            async def open_at(url):
                await h.navigate(url)
                await (await h.send(State, "ui_open", page="/plans/send"))
                return dict((await h._state(State)).ui_steps)["/plans/send"]

            first = await open_at("/plans/send")
            visit = int((await h._state(State)).ui_visit)
            locked = await open_at("/plans/send?step=send")
            await (await h.send(plan, "send"))                  # sent straight while its step is locked
            refused = [o.message for o in h.outcomes if o.kind == "refused"]
            assert refused == ["Review the plan first."], refused
            await (await h.send(plan, "choose", plan="north"))
            await (await h.send(plan, "approve"))
            sent = await open_at("/plans/send?step=send")
            return first, locked, sent, visit, int((await h._state(State)).ui_visit)

    first, locked, sent, visit, after = asyncio.run(scenario())
    assert (first, locked, sent) == ("choose-the-plan", "choose-the-plan", "send")
    assert visit == after



def test_the_selection_example_sends_the_ticked_rows():
    """The tables page's selection example runs as written: a closed fund's row cannot be ticked, the action gets
    the ticked keys (checked on the server), and the one-row action refuses two."""
    import asyncio
    import sys

    from docs_site.sandbox.api import SandboxApi
    from docs_site.sandbox.store import Store
    from lex import ui
    from lex.lex_app.reflex.ui import table_actions, testing
    from lex.lex_app.reflex.ui.pages import rows_table
    from lex.lex_app.reflex.ui.pages.parts import Build

    render_page(content.load("show-your-data/tables"))
    reminders = sys.modules["docs_site.pages.show_your_data_tables"].Reminders
    table = ui.table(reminders.rows, columns=["investor", "fund"], select="many", select_if="open",
                     actions=[ui.button("Send reminders", reminders.remind, needs="many"),
                              ui.button("Show the one", reminders.show_one, needs="one")])
    table.build(Build(page="reminders", caption="Reminders"))
    state = rows_table._CACHE_BY_TABLE[table]
    token = table_actions.TOKEN + state.get_full_name()

    async def scenario():
        async with testing.Harness(api=SandboxApi(Store().tab("select"))) as h:
            await h.open_tab()
            await (await h.send(state, "open"))
            for key in ("1", "3", "4"):                 # commitment 1 is to the closed fund
                await (await h.send(state, "toggle_row", row_id=key))
            ticked = list((await h._state(state)).selected_ids)
            await (await h.send(reminders, "remind", keys=token))
            await (await h.send(reminders, "show_one", key=token))
            return ticked, [t.message for t in h.results if hasattr(t, "tone")], \
                [o.message for o in h.outcomes if o.kind == "refused"]

    ticked, toasts, refused = asyncio.run(scenario())
    assert ticked == ["3", "4"]
    assert toasts[0] == "2 reminders sent."
    assert refused == ["Choose one row."]


def test_the_cards_example_switches_a_card():
    """The list page's cards example runs as written: a card's switch runs watch with its key, and the cards read
    their rows again."""
    import asyncio
    import sys

    from docs_site.sandbox.api import SandboxApi
    from docs_site.sandbox.store import Store
    from lex import ui
    from lex.lex_app.reflex.ui import table_actions, testing
    from lex.lex_app.reflex.ui.pages import rows_table
    from lex.lex_app.reflex.ui.pages.parts import Build

    render_page(content.load("show-your-data/list"))
    watched = sys.modules["docs_site.pages.show_your_data_list"].WatchedFunds
    cards = ui.cards(watched.rows, title="name", facts=["vintage"], toggle=ui.toggle("watched", watched.watch))
    cards.build(Build(page="funds", caption="Funds"))
    state = rows_table._CACHE_BY_TABLE[cards]
    token = table_actions.TOKEN + state.get_full_name()

    async def scenario():
        async with testing.Harness(api=SandboxApi(Store().tab("cards"))) as h:
            await h.open_tab()
            await (await h.send(state, "open"))
            await (await h.send(watched, "watch", key=f"{token}|5", on=True))
            await asyncio.sleep(0.05)
            return [row["name"] for row in (await h._state(state)).page_rows if row["watched"]]

    assert asyncio.run(scenario()) == ["Cedar Venture III", "Northbridge Growth II"]



def test_the_queue_example_checks_each_row_and_fails_the_large_ones(monkeypatch):
    """The jobs page's queue example runs as written: every row is checked in order, the two commitments above the
    limit fail with the example's sentence, and the rest are done."""
    import asyncio
    import sys
    import time

    from docs_site.sandbox.api import SandboxApi
    from docs_site.sandbox.store import Store
    from lex import ui
    from lex.lex_app.reflex.ui import testing
    from lex.lex_app.reflex.ui.pages.parts import Build
    from lex.lex_app.reflex.ui.pages.queueparts import QueueView

    render_page(content.load("long-running-work/jobs"))
    checks = sys.modules["docs_site.pages.long_running_work_jobs"].Checks
    ui.queue_table(checks.check_one, columns=["investor"]).build(Build(page="checks", caption="Checks"))
    monkeypatch.setattr(time, "sleep", lambda seconds: None)

    async def scenario():
        async with testing.Harness(api=SandboxApi(Store().tab("queue"))) as h:
            await h.open_tab()
            await (await h.send(checks, "check_one")).wait_all()
            return dict((await h._state(QueueView)).queues)["Checks.check_one"]

    shown = asyncio.run(scenario())
    assert (shown["done"], shown["failed"]) == (4, 2)
    assert sorted(row["_words"] for row in shown["rows"] if row["_status"] == "failed") == \
        ["Above the single-commitment limit."] * 2


def test_the_export_example_prepares_then_offers_the_file(tmp_path, monkeypatch):
    """The tools page's export example runs as written: Prepare stages the CSV, the file waits on the card, and
    Download hands out a link to it."""
    import asyncio
    import sys
    import time

    from docs_site.sandbox.api import SandboxApi
    from docs_site.sandbox.store import Store
    from lex.lex_app.reflex.ui import results, testing
    from lex.lex_app.reflex.ui.pages.jobparts import OutcomeView

    monkeypatch.setenv("LEX_UI_WORKSPACE_DIR", str(tmp_path))
    render_page(content.load("long-running-work/tools"))
    statements = sys.modules["docs_site.pages.long_running_work_tools"].Statements
    monkeypatch.setattr(time, "sleep", lambda seconds: None)

    async def scenario():
        async with testing.Harness(api=SandboxApi(Store().tab("export"))) as h:
            await h.open_tab()
            await (await h.send(statements, "build_csv")).wait_all()
            sent = [one for one in h.results if isinstance(one, results.Download)]
            await (await h.send(OutcomeView, "load", key="Statements.build_csv"))
            ending = dict((await h._state(OutcomeView)).endings)["Statements.build_csv"]
            await (await h.send(OutcomeView, "download", key="Statements.build_csv"))
            return sent, ending, [one for one in h.results if isinstance(one, results.Download)]

    sent, ending, downloads = asyncio.run(scenario())
    assert sent == []
    assert ending["status"] == "done" and ending["file"]["name"] == "commitments.csv"
    assert [one.filename for one in downloads] == ["commitments.csv"]


def test_the_stored_report_example_offers_the_file_kept_earlier(tmp_path, monkeypatch):
    """The tools page's record-bound export runs as written: on fund 2's page the card offers the report the fund
    kept (self.api.file's {"data": ...}) without running the job; its Download hands that file out."""
    import asyncio
    import sys

    from docs_site.sandbox.api import SandboxApi
    from docs_site.sandbox.store import Store
    from lex import ui
    from lex.lex_app.reflex.ui import results, testing
    from lex.lex_app.reflex.ui.pages.jobparts import OutcomeView
    from lex.lex_app.reflex.ui.pages.parts import Build

    monkeypatch.setenv("LEX_UI_WORKSPACE_DIR", str(tmp_path))
    render_page(content.load("long-running-work/tools"))
    report = sys.modules["docs_site.pages.long_running_work_tools"].FundReport
    ui.export("Report", prepare=report.make_report, record="key", stored="_stored_report").build(
        Build(page="fund", route="/funds/[key]"))
    key = "FundReport.make_report"

    async def scenario():
        async with testing.Harness(api=SandboxApi(Store().tab("stored")), params={"key": "2"}) as h:
            await h.open_tab("/funds/2")
            await (await h.send(ui.State, "ui_open", page="/funds/[key]")).wait_all()
            await (await h.send(OutcomeView, "load", key=key)).wait_all()
            ending = dict((await h._state(OutcomeView)).endings).get(key)
            await (await h.send(OutcomeView, "download", key=key))
            return ending, [one for one in h.results if isinstance(one, results.Download)]

    ending, downloads = asyncio.run(scenario())
    assert ending is not None and ending["status"] == "done", ending
    assert ending["file"]["name"] == "fund-2-report.txt"
    assert [one.filename for one in downloads] == ["fund-2-report.txt"]
