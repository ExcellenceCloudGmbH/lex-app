"""lex.ui family H, the gaps the third adoption pass found: overlays beside a page, a table job's progress, a choice
row's current button, the chips a table's actions read, emphasis in a sentence, a summary that re-plans elsewhere, a
hand-registered raw page, a progress cell.

Intent: a page may need raw dialogs beside it that are no part of any section; a job a table starts shows its progress
where the person pressed it; the button of the current choice greys itself from a state value; a toolbar or group
action, and the review of one, read the chips the person chose from the server, never from the browser; a help or a
text may carry bold and code and nothing else; a summary hands on events to another state only once its review is open;
a raw page added by hand can use ui.asks and ui.opens with its own code unchanged; a group row may show a share as a
bar. A regression counts an overlay's grid as a page table, shows no progress for a table's job, takes `view` from the
browser, reads HTML in a sentence as markup, runs a handed-on event for a refused review, or leaves a hand-made page
without its dialogs.
Cluster 1hg -- scenarios 1.1400-1.1411. Type: U.
Covers: lex/lex_app/reflex/ui/pages/kinds.py (overlays=), pages/table_parts.py (job progress, view check),
table_actions.py (view), pages/vocab.py (disabled pair, marked), review.py (summary then=), pages/jobparts.py
(ReviewView.open), pages/declare.py (raw_build), pages/tables.py (progress column), _js/lex_rfds.css.
Run: python -m lex pytest lex/test_project/tests/init/test_1hg_ui_adoption_gaps_2.py -v
"""

from __future__ import annotations

import asyncio
import threading

import pytest
import reflex as rx
import rfds
from django.test import SimpleTestCase
from reflex.compiler.compiler import compile_page

from lex import ui
from lex.lex_app.reflex._js import HERE
from lex.lex_app.reflex.ui import handlers, leave, private, review, runs, table_actions, testing, workspace
from lex.lex_app.reflex.ui.pages import jobparts, rows_table, tables
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.test_project.tests.init.models import UiRegionReport

pytestmark = pytest.mark.init

SEEN: list = []
SENT: list = []
SLOW, SLOW_STARTED = threading.Event(), threading.Event()
REPLANNED: list = []
STALE = "This review is no longer current. Open it again."
ROWS = [{"id": 1, "name": "Ada", "folder": "x", "done": 0.25}, {"id": 2, "name": "Grace", "folder": "x", "done": 0.75},
        {"id": 3, "name": "Alan", "folder": "y", "done": None}]


class Tool(rx.State):
    """A raw Reflex state of a tool page: the summary of a review re-plans into it."""

    plan: str = ""

    @rx.event
    def replan(self, ident: str):
        REPLANNED.append(ident)
        self.plan = f"plan for {ident}"


class ShipState(ui.State):
    """People to ship: a table with chips, and actions that read them."""

    scope: str = "mine"

    @ui.rows
    def people(self, view):
        return [row for row in ROWS if view["scope"] == "all" or row["id"] != 3]

    @ui.action
    def mark(self, keys, view):
        SEEN.append(("mark", keys, dict(view)))

    @ui.action
    def mark_group(self, group, view):
        SEEN.append(("group", group, dict(view)))

    @ui.action
    def close(self, key):
        SEEN.append(("close", key))

    @ui.action
    def record_values(self, values):
        SEEN.append(("values", dict(values)))

    @ui.action
    def plain_mark(self, keys):
        SEEN.append(("plain", keys))

    def _send_summary(self, keys, view):
        SEEN.append(("summary", keys, dict(view)))
        return [ui.fact("Scope", view["scope"])]

    @ui.job(confirm=ui.review("Send them", summary="_send_summary"))
    def send(self, keys, view):
        SENT.append(("send", list(keys), dict(view)))

    @ui.job
    def export(self, keys):
        SENT.append(("export", list(keys)))

    @ui.job
    def export_group(self, group):
        SENT.append(("export_group", group))

    def _tool_summary(self, ident: str):
        return ui.summary(ui.fact("Item", ident), then=[Tool.replan(ident)])

    @ui.job(confirm=ui.review("Replan", summary="_tool_summary", summary_writes=True))
    def replan_it(self, ident: str):
        SENT.append(("replan_it", ident))

    @ui.job(confirm=ui.review("Replan read-only", summary="_tool_summary"))
    def replan_read_only(self, ident: str):
        SENT.append(("replan_read_only", ident))

    def _failing_summary(self, ident: str):
        if ident:
            raise RuntimeError("the other system is away")
        return ui.summary(then=[Tool.replan(ident)])

    @ui.job(confirm=ui.review("Replan failing", summary="_failing_summary", summary_writes=True))
    def replan_failing(self, ident: str):
        SENT.append(("replan_failing", ident))

    def _slow_summary(self, ident: str):
        SLOW_STARTED.set()
        SLOW.wait(5)
        return ui.summary(ui.fact("Item", ident), then=[Tool.replan(ident)])

    @ui.job(confirm=ui.review("Replan slowly", summary="_slow_summary", summary_writes=True))
    def replan_slow(self, ident: str):
        SENT.append(("replan_slow", ident))


JOB = f"{__name__}.ShipState"
CHIPS = ui.chips("scope", {"mine": "For me", "all": "All"})


def ship_table(**more):
    options = dict(select="many", group_by="folder", filters=[CHIPS], actions=[
        ui.button("Mark", ShipState.mark, needs="many"), ui.button("Send", ShipState.send, needs="many"),
        ui.button("Export", ShipState.export, needs="many")], group_actions=[
        ui.button("Mark folder", ShipState.mark_group), ui.button("Export folder", ShipState.export_group)])
    options.update(more)
    return ui.table(ShipState.people, columns=["name"], **options)


def _built(table=None, route="/ship"):
    table = table or ship_table()
    text = str(table.build(Build(page="ship", route=route, caption="Ship")))
    return text, rows_table._CACHE_BY_TABLE[table]


def _token(state, rest: str = "") -> str:
    return table_actions.TOKEN + state.get_full_name() + rest


def _session(steps, route="/ship"):
    async def scenario():
        async with testing.Harness(user="anna") as h:
            await h.open_tab(route)
            return await steps(h)

    return asyncio.run(scenario())


async def _open_table(h, state):
    await (await h.send(state, "open"))


async def _tick(h, state, *keys):
    for key in keys:
        await (await h.send(state, "toggle_row", row_id=key))


async def _open_review(h, job, args, dialog="ship-review"):
    await (await h.send(jobparts.ReviewView, "open", dialog=dialog, job=f"{JOB}.{job}", args=args)).wait_all()
    return await h._state(jobparts.ReviewView)


def _tags(component) -> list:
    """Every element tag in a built component, in order."""
    found: list = []

    def walk(one):
        tag = getattr(one, "tag", None)
        if tag:
            found.append(tag)
        for child in getattr(one, "children", None) or ():
            walk(child)

    walk(component)
    return found


def _lex_tags(component, attr: str) -> list:
    """The text of every element carrying the data attribute ``attr``."""
    out: list = []

    def walk(one):
        if getattr(one, "custom_attrs", None) and attr in one.custom_attrs:
            out.append(str(one))
        for child in getattr(one, "children", None) or ():
            walk(child)

    walk(component)
    return out


class Pages(ui.State):
    """A state for the page kinds below."""

    flag: str = "mine"
    items: list[str] = []

    @ui.rows
    def lines(self):
        return [{"id": 1, "name": "Line"}]


def _line_table():
    return ui.table(Pages.lines, columns=["name"])


class TestCluster01hg_AdoptionGaps2(SimpleTestCase):
    """Cluster 1hg: family H."""

    def setUp(self):
        review.clear()
        workspace.clear()
        private.clear()
        SEEN.clear()
        SENT.clear()
        REPLANNED.clear()

    def test_01_1400_overlays_sit_beside_a_page_and_are_not_page_tables(self):
        """
        Scenario 1.1400 (H-1): overlays= on a record page
        Given: a record page whose sections hold four tables (RFDS's limit), and a raw dialog holding a lex.ui table
        When: the page is built and compiled with the dialog as overlays=, and a fifth table is put in a section
        Then: the page compiles -- the dialog is drawn beside the page and its table is not the page's fifth; the
              fifth table in a section is still refused; a part given as an overlay is refused saying what goes there
        """
        ctx = Build(page="order", route="/orders/[key]")
        four = [ui.section("Lines", _line_table(), _line_table()), ui.section("Invoices", _line_table()),
                ui.section("Payments", _line_table())]
        viewer = rx.box(rx.text("viewer-marker"), _line_table().build(Build(page="viewer", route="/orders/[key]")),
                        id="viewer")
        page = ui.record(title="Order", sections=four, overlays=[viewer]).build(ctx)
        compile_page("/orders/[key]", page)
        self.assertIn("viewer-marker", str(page))
        with self.assertRaises(PageError):
            ui.record(title="Order", sections=[*four, ui.section("More", _line_table())]).build(ctx)
        with self.assertRaises(TypeError) as caught:
            ui.record(title="Order", sections=four, overlays=[ui.text("no")])
        self.assertIn("raw Reflex components", str(caught.exception))
        self.assertIn("sections=", str(caught.exception))

    def test_02_1401_every_page_kind_takes_overlays_and_places_them_once(self):
        """
        Scenario 1.1401: overlays= on a list, a form, a record and a calculation page
        Given: a raw component with a marker
        When: ui.list, ui.form, ui.record and ui.calculation are built with it as overlays=, and one without
        Then: the marker is in the built page once for each, after the page's own parts; a page without overlays
              has none
        """
        marker = lambda: rx.box(rx.text("overlay-marker"))  # noqa: E731
        ctx = Build(page="p", route="/p")
        built = {
            "list": ui.list(title="People", table=_line_table(), overlays=[marker()]).build(ctx),
            "form": ui.form(title="Send", fields=[ui.field("name")], submit=ShipState.record_values,
                            overlays=marker()).build(Build(page="f", route="/f")),
            "record": ui.record(title="One", sections=[ui.section("A", ui.text("a"))],
                                overlays=[marker()]).build(Build(page="r", route="/r")),
            "calculation": ui.calculation(UiRegionReport, title="Hg report",
                                          fields=[ui.field("region"), ui.field("year", kind="year")],
                                          overlays=[marker()]).build(Build(page="c", route="/hg/calc", requires=())),
        }
        for name, component in built.items():
            with self.subTest(kind=name):
                text = str(component)
                self.assertEqual(text.count("overlay-marker"), 1)
                self.assertGreater(text.index("overlay-marker"), text.index("rfds-page-header"),
                                   "after the page's own parts")
        plain = ui.record(title="One", sections=[ui.section("A", ui.text("a"))]).build(Build(page="r", route="/r"))
        self.assertNotIn("overlay-marker", str(plain))

    def test_03_1402_a_job_started_from_a_table_shows_its_progress_in_the_toolbar(self):
        """
        Scenario 1.1402 (H-2): the toolbar of a table with jobs
        Given: a table whose toolbar has a needs="many" action, a job and a plain action, and a group job
        When: it is built
        Then: the job's progress bar is in the toolbar for each job -- the toolbar's and the group's -- once for
              each, bound to that job's progress; these plain jobs (they neither yield nor call self.progress)
              have no Stop, which they could not obey (B12, S10-5: 1id 1.1592 pins Stop for a job that can stop);
              a table with only actions has neither
        """
        text, _ = _built()
        self.assertIn("progress_bar", text.lower().replace("-", "_").replace("progressbar", "progress_bar"))
        self.assertNotIn("ui_cancel", text, "a plain job cannot stop: no Stop")
        self.assertIn("ui_progress", text)
        for job in (ShipState.export, ShipState.export_group):
            key = runs.key_of(job).replace(".", "_").lower()
            self.assertIn(key, text.replace(".", "_").replace("-", "_").lower(), "each job's progress is its own")
        only_actions = str(ui.table(ShipState.people, columns=["name"], select="many", filters=[CHIPS], actions=[
            ui.button("Mark", ShipState.mark, needs="many")]).build(Build(page="s", route="/s", caption="S")))
        self.assertNotIn("Stop", only_actions)
        self.assertNotIn("ui_progress", only_actions)

    def test_04_1403_a_choice_button_greys_itself_while_a_state_value_holds(self):
        """
        Scenario 1.1403 (H-3): disabled=(state value, reason)
        Given: a state field holding the shown choice
        When: three buttons are built with disabled=(State.scope == "mine", "This is shown."), a plain reason
              and a field of reasons; and a pair with an empty reason, a non-state value, a bool are written
        Then: the pair disables the button by the state value and says the reason when it holds; the other forms
              build as before; each wrong pair is refused saying what disabled= takes
        """
        ctx = Build(page="p", route="/p")
        pair = str(ui.button("For me", ShipState.plain_mark, "1", disabled=(ShipState.scope == "mine",
                                                                           "This is shown.")).build(ctx))
        self.assertIn("This is shown.", pair)
        self.assertRegex(pair, r"scope")
        self.assertIn("disabled", pair)
        plain = str(ui.button("Mine", ShipState.plain_mark, "1", disabled="Not now.").build(ctx))
        self.assertIn("Not now.", plain)
        free = str(ui.button("Free", ShipState.plain_mark, "1").build(ctx))
        self.assertNotIn("This is shown.", free)
        for wrong in ((True, "reason"), (ShipState.scope == "mine", ""), (ShipState.scope == "mine",),
                      (ShipState.scope == "mine", 3), True):
            with self.subTest(wrong=repr(wrong)), self.assertRaises(TypeError) as caught:
                ui.button("X", ShipState.plain_mark, "1", disabled=wrong)
            self.assertIn("takes why it cannot be pressed", str(caught.exception))

    def test_05_1404_a_toolbar_and_group_action_read_the_chips_from_the_server(self):
        """
        Scenario 1.1404 (H-4): view for table actions
        Given: a table with chips whose toolbar action and group action take `view`; Ada and Grace ticked
        When: the chip is "all" and the actions are pressed (the click names the table), then a forged event sends
              its own view
        Then: the handlers got {"scope": "all"} -- what the server holds -- and never the forged one; a handler
              without `view` is given only its rows
        """
        _, state = _built()

        async def steps(h):
            await _open_table(h, state)
            await (await h.send(state, "set_chip", name="scope", value="all"))
            await _tick(h, state, "1", "2")
            await (await h.send(ShipState, "mark", keys=_token(state))).wait_all()
            await (await h.send(ShipState, "mark_group", group=_token(state, "|x"))).wait_all()
            await (await h.send(ShipState, "mark", keys=_token(state), view={"scope": "forged"})).wait_all()

        _session(steps)
        self.assertEqual(SEEN, [("mark", ["1", "2"], {"scope": "all"}), ("group", "x", {"scope": "all"}),
                                ("mark", ["1", "2"], {"scope": "all"})])

    def test_06_1405_a_review_summary_and_its_key_see_the_chips(self):
        """
        Scenario 1.1405 (H-4): the review of a table's action knows the chips
        Given: a reviewed job taking keys and view, Ada ticked, the chip "mine"
        When: the review opens, the chip is changed to "all", and Confirm is pressed
        Then: the summary got view {"scope": "mine"}; the job does not run (the review is no longer current: it was
              of another view); a review opened and confirmed under one view runs with that view
        """
        _, state = _built()

        async def steps(h):
            await _open_table(h, state)
            await _tick(h, state, "1")
            view = await _open_review(h, "send", [_token(state)])
            facts = [(f["label"], f["value"]) for f in view.facts]
            await (await h.send(state, "set_chip", name="scope", value="all"))
            await (await h.send(jobparts.ReviewView, "confirm")).wait_all()
            first = list(SENT)
            await _open_review(h, "send", [_token(state)])
            await (await h.send(jobparts.ReviewView, "confirm")).wait_all()
            return facts, first

        facts, first = _session(steps)
        self.assertEqual(facts, [("Scope", "mine")])
        self.assertEqual(SEEN[0], ("summary", ["1"], {"scope": "mine"}))
        self.assertEqual(first, [], "the review was of another view: nothing ran")
        self.assertEqual(SENT, [("send", ["1"], {"scope": "all"})])

    def test_07_1406_view_needs_a_table_with_chips(self):
        """
        Scenario 1.1406: a table action that takes `view` on a table without chips or switches
        Given: the same table without filters=[ui.chips(...)]
        When: it is built
        Then: it is refused saying view is what the chips choose and to add them or take no view
        """
        with self.assertRaises(PageError) as caught:
            ship_table(filters=[]).build(Build(page="ship", route="/ship", caption="Ship"))
        self.assertIn("takes `view`", str(caught.exception))
        self.assertIn("ui.chips", str(caught.exception))

    def test_08_1407_a_sentence_carries_bold_and_code_and_nothing_else(self):
        """
        Scenario 1.1407 (H-5): ui.text and ui.help markup
        When: ui.text("Use **Retry** or `--force` now.") and a ui.help with the same line are built, and a text with
              <b>, & and a link-like markup
        Then: bold is a strong element and code a code element, each marked for lex-app's stylesheet (RFDS's
              semibold and mono tokens), the words between them plain; HTML in a sentence is text, never an
              element; the stylesheet styles both marks
        """
        ctx = Build(page="t", route="/t")
        text = ui.text("Use **Retry** or `--force` now.").build(ctx)
        self.assertEqual([tag for tag in _tags(text) if tag in ("strong", "code")], ["strong", "code"])
        self.assertEqual(len(_lex_tags(text, "data-lex-strong")), 1)
        self.assertEqual(len(_lex_tags(text, "data-lex-code")), 1)
        helped = ui.help(["Use **Retry** or `--force`.", "Second line."]).build(ctx)
        self.assertIn("strong", _tags(helped))
        self.assertIn("code", _tags(helped))
        html = ui.text("Open <b>this</b> & [that](http://x) <script>").build(ctx)
        self.assertEqual([tag for tag in _tags(html) if tag in ("b", "script", "a")], [])
        self.assertEqual(_lex_tags(html, "data-lex-strong"), [])
        css = (HERE / "lex_rfds.css").read_text(encoding="utf-8")
        self.assertIn("[data-lex-strong]", css)
        self.assertIn("var(--rfds-font-family-mono)", css)

    def test_09_1408_marks_are_read_in_written_sentences_only_and_unpaired_marks_stay(self):
        """
        Scenario 1.1408: where markup is not read
        Given: a state value holding "**x**" and sentences with an unpaired ** and an empty pair
        When: they are built as ui.text
        Then: the state value is shown as it is, no element; an unpaired mark and an empty pair stay as written;
              a sentence without a mark builds exactly as before
        """
        ctx = Build(page="t", route="/t")
        shown = ui.text(Pages.flag).build(ctx)
        self.assertNotIn("strong", _tags(shown))
        for sentence in ("Cost is **high.", "Nothing in **** or `` here."):
            with self.subTest(sentence=sentence):
                built = ui.text(sentence).build(ctx)
                self.assertEqual([tag for tag in _tags(built) if tag in ("strong", "code")], [])
                self.assertIn(f'rfdsI18n.t("{sentence}", "{sentence}"', str(built), "one message, as written")
        plain = ui.text("Plain words.").build(ctx)
        self.assertEqual(str(plain), str(rx.text(rfds.t("Plain words.", "Plain words."))))

    def test_10_1409_a_summary_hands_events_on_only_once_the_review_is_open(self):
        """
        Scenario 1.1409 (H-6): ui.summary(then=) with summary_writes=True
        Given: a job whose summary returns ui.summary(fact, then=[Tool.replan(ident)]); the same without
              summary_writes; and one whose summary fails
        When: each review opens
        Then: the writing one opens and the raw state's handler ran once with the item (the tool state holds the
              plan); the read-only one is refused with a toast and nothing ran; the failing one told the person in a
              toast and nothing ran; a review cancelled while its summary works hands nothing on; a then= of
              something that is not an event is refused where it is written
        """
        async def steps(h):
            view = await _open_review(h, "replan_it", ["A"])
            opened = view.asking
            plan = (await h._state(Tool)).plan
            await (await h.send(jobparts.ReviewView, "cancel", open=False))
            ran = list(REPLANNED)
            await _open_review(h, "replan_read_only", ["B"])
            h.results.clear()
            failing = await _open_review(h, "replan_failing", ["C"])
            told = [(getattr(one, "message", ""), getattr(one, "tone", "")) for one in h.results]
            SLOW.clear()
            slow = await h.send(jobparts.ReviewView, "open", dialog="ship-review", job=f"{JOB}.replan_slow",
                                args=["D"])
            await asyncio.to_thread(SLOW_STARTED.wait, 5)
            await (await h.send(jobparts.ReviewView, "cancel", open=False)).wait_all()
            SLOW.set()
            await slow.wait_all()
            return opened, plan, ran, failing.asking, told, (await h._state(jobparts.ReviewView)).asking

        opened, plan, ran, failing, told, cancelled = _session(steps, route="/")
        self.assertTrue(opened)
        self.assertEqual(ran, ["A"])
        self.assertEqual(plan, "plan for A")
        self.assertEqual(failing, "", "the failing review did not open")
        self.assertTrue([one for one in told if one[1] in ("warning", "danger", "error") and one[0]], told)
        self.assertEqual(cancelled, "", "the cancelled review stays closed")
        self.assertEqual(REPLANNED, ["A"], "the read-only, the failing and the cancelled review handed nothing on")
        for wrong in ("later", 3, ShipState.people):
            with self.subTest(wrong=repr(wrong)), self.assertRaises(TypeError):
                ui.summary(then=[wrong])

    def test_11_1410_a_hand_registered_raw_page_uses_asks_and_opens(self):
        """
        Scenario 1.1410 (H-7): ui.raw_build
        Given: a raw page function, written for app.add_page, whose button's on_click is ui.asks(...)
        When: it is called as it is (nothing builds it), then through ui.raw_build(fn, route=...), and raw_build is
              given a non-function and a route without a slash
        Then: called as it is, it is refused saying a page is being built; built through raw_build its dialog is placed
              beside what it returns and the function itself is unchanged; the page is learned for its route;
              wrong arguments are refused
        """
        def hand_page():
            return rx.box(rfds.button("Close", on_click=ui.asks(ShipState.close, "x", confirm="Close it?")))

        with self.assertRaises(TypeError) as plain:
            hand_page()
        self.assertIn("while lex-app builds a page", str(plain.exception))
        try:
            page = ui.raw_build(hand_page, route="/handmade")
            self.assertEqual(page.__name__, "hand_page")
            # Learned at once, before anything builds the page: a production server never compiles it (B2, 1.1435).
            self.assertIsNotNone(leave._PAGES.get("/handmade"), "the page is learned for its route")
            self.assertIn(ShipState.get_full_name(), leave._PAGES["/handmade"].states, "from what its function built")
            built = page()
            self.assertIn("Close it?", str(built), "the question's dialog is drawn beside the page")
        finally:
            leave._RAW.pop("/handmade", None)
            leave._PAGES.pop("/handmade", None)
            handlers._PAGES.pop("/handmade", None)
        for args, kwargs in (((3,), {"route": "/x"}), ((hand_page,), {"route": "x"})):
            with self.subTest(args=repr(args)), self.assertRaises((TypeError, ValueError)):
                ui.raw_build(*args, **kwargs)

    def test_12_1411_a_progress_column_draws_a_bar_in_rows_and_group_cells(self):
        """
        Scenario 1.1411 (H-8): ui.column(kind="progress")
        Given: a grouped table whose "done" column is kind="progress", the group's cell a function of its rows
        When: it is built, a progress column is put first, and a group's cell is worked out
        Then: the cell is RFDS's progress bar named by the column, an empty cell shows RFDS's empty mark; the group
              row carries its share; the first column may not be one; an export holds the share as a ratio
        """
        table = ui.table(ShipState.people, columns=["name", ui.column("done", kind="progress", label="Done")],
                         select="many", group_by="folder", filters=[CHIPS],
                         group_cells={"done": lambda rows: sum(r["done"] or 0 for r in rows) / len(rows)})
        text = str(table.build(Build(page="ship", route="/ship", caption="Ship")))
        self.assertIn("Math.min(100", text, "the cell's share is cut to 0..100 for RFDS's bar")
        self.assertIn("Done", text)
        self.assertIn("data-lex-group-cell", text, "the group row's own cell is the same bar")
        self.assertEqual(tables._EXPORT_KIND["progress"], "ratio")
        state = rows_table._CACHE_BY_TABLE[table]

        async def steps(h):
            await _open_table(h, state)
            return await h._state(state)

        live = _session(steps)
        cells = {row["_group"]: row["_cells"] for row in live.page_rows if row.get("_row_kind") == "group"}
        self.assertEqual(cells["x"]["done"], 0.5)
        with self.assertRaises(PageError) as first:
            ui.table(ShipState.people, columns=[ui.column("done", kind="progress"), "name"]).build(
                Build(page="ship", route="/ship", caption="Ship"))
        self.assertIn("first column", str(first.exception))
