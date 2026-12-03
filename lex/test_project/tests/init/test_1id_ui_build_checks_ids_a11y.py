"""lex.ui final review, fix batch B12: what a page build refuses, the ids it gives, what screen readers hear, a table
job's Stop, a progress cell, the markup of a sentence and the scaffold's escaping.

Intent: a page that cannot work never builds: rows that could never be sent (`min=` above the rows drawn), a reveal
that names no hidden section or a hidden section nothing reveals, a model table given a row option it ignores, a
frame banner whose tone, values or visibility come from a state no page loads for the frame. RFDS's four-table limit
counts data tables only, never cards. Every id a page gives is its own: a hidden section whose title has no Latin
letters is found by its title, not by its position, and two tables over one rows handler have two ids, each live
ticker watching its own; a revealed section scrolls into view once it is drawn. Repeated controls say which row or
file they belong to. A table's job shows Stop only when it can stop (it yields, or calls self.progress), named after
the job; a dialog's job started from the toolbar shows its progress too. A progress cell holding something that is
no number shows RFDS's empty mark. Bold and code are never read inside a plural or a select, never between digits,
and code is never sent for translation. `lex reflex add` writes valid Python whatever its title, nav and route hold.
A regression accepts a dead button, reveals several sections at once, scrolls nowhere, hides a row's identity,
shows a Stop that does nothing, draws a 0% bar for "n/a", breaks a translated sentence, or writes broken code.
Cluster 1id -- scenarios 1.1582-1.1594. Type: U (pages built; ui_reveal through ui.testing.Harness).
Covers: lex/lex_app/reflex/ui/pages/forms.py (repeat, Repeat.control, FileField's list, job_progress),
lex/lex_app/reflex/ui/pages/kinds.py (Kind.build, Section.titled, section_anchor, table_id, _section_ids, tables_in),
lex/lex_app/reflex/ui/pages/vocab.py (Reveal.click, marked, Stat), lex/lex_app/reflex/ui/state.py (ui_reveal),
lex/lex_app/reflex/ui/pages/table_parts.py (model_refusals, _job_progress), lex/lex_app/reflex/ui/pages/tables.py
(_share_bar, the table's id), lex/lex_app/reflex/ui/pages/cards.py (the cards' id), lex/lex_app/reflex/ui/pages/
frame.py (_banner), lex/lex_app/reflex/ui/runs.py (can_stop), lex/lex_app/reflex/scaffold.py (render).
Run: python -m lex pytest lex/test_project/tests/init/test_1id_ui_build_checks_ids_a11y.py -v
"""

from __future__ import annotations

import asyncio
import re

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import scaffold
from lex.lex_app.reflex.ui import runs, testing
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State
from lex.test_project.tests.init.models import UiFundBook

pytestmark = pytest.mark.init


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


class B12Desk(ui.State):
    """A tool page's state: rows, actions and jobs of each kind."""

    tone: str = "warning"
    shown: bool = True
    region: str = ""

    @ui.rows
    def lines(self):
        return [{"id": 1, "name": "Line", "done": 0.5}]

    @ui.action
    def go(self, values):
        self.region = str(values.get("name") or "")

    @ui.action
    def mark(self, keys):
        self.region = "marked"

    @ui.action
    def mark_group(self, group):
        self.region = str(group)

    @ui.job
    def export_plain(self, keys):
        self.region = "exported"

    @ui.job
    def export_stepwise(self, keys):
        yield ui.progress(0.5, "Half")

    @ui.job
    def export_reported(self, keys):
        self.progress(0.5, "Half")

    @ui.job
    def send_note(self, values):
        yield ui.progress(0.5, "Half")


NOTE = ui.dialog("Send a note", fields=[ui.field("note", required=True)], submit=B12Desk.send_note)


def _tool(result, actions=()):
    return ui.form(title="Tool", fields=[ui.field("name")], submit=B12Desk.go, result=result, actions=actions)


class TestCluster01id_BuildChecksIdsA11y(SimpleTestCase):
    """Cluster 1id: fix batch B12 of the final review (R47, R48, R49, R52, R56, R57)."""

    # -- 1.1582 --------------------------------------------------------------------------------------------------------
    def test_01_1582_rows_that_could_never_be_sent_are_refused(self):
        """
        Scenario 1.1582: ui.repeat(min=) above the rows drawn without max= (S5-8)
        Given: a repeat without max=, which draws 20 rows
        When: it is declared with min=25, min=21 and min=20
        Then: min=25 and min=21 are refused, saying the form draws 20 rows and to give max=; min=20 is taken
        """
        for low in (25, 21):
            with self.subTest(min=low), self.assertRaises(TypeError) as refused:
                ui.repeat("holders", [ui.field("name")], min=low)
            self.assertIn("20", str(refused.exception))
            self.assertIn("max=", str(refused.exception))
        self.assertEqual(ui.repeat("holders", [ui.field("name")], min=20).min, 20)

    # -- 1.1583 --------------------------------------------------------------------------------------------------------
    def test_02_1583_a_reveal_and_its_hidden_section_come_in_pairs(self):
        """
        Scenario 1.1583: a reveal naming no hidden section, a hidden section nothing reveals (S5-11)
        Given: a tool whose result has a hidden "Corrections" section
        When: it is built with a reveal of "Corrections"; with a reveal of "Correction" (a typo); with no reveal
        Then: the pair builds; the typo is refused naming the reveal's title and the hidden sections on the page;
              the hidden section without a reveal is refused naming it
        """
        hidden = ui.section("Corrections", ui.text("Fix the rows."), hidden=True)
        good = _tool([ui.section("Summary", ui.text("Done."), actions=[ui.reveal("Corrections")]), hidden])
        self.assertIn("ui_reveal", _text(good.build(Build(page="tool", route="/b12/tool"))))
        typo = _tool([ui.section("Summary", ui.text("Done."), actions=[ui.reveal("Correction")]), hidden])
        with self.assertRaises(PageError) as named:
            typo.build(Build(page="tool", route="/b12/tool"))
        self.assertIn("Correction", str(named.exception))
        self.assertIn("`Corrections`", str(named.exception))
        alone = _tool([ui.section("Summary", ui.text("Done.")), hidden])
        with self.assertRaises(PageError) as never:
            alone.build(Build(page="tool", route="/b12/tool"))
        self.assertIn("Corrections", str(never.exception))
        self.assertIn("ui.reveal", str(never.exception))
        on_record = ui.record(title="Tool", sections=[ui.section("Details", ui.text("x"))],
                              actions=[ui.reveal("Corrections")])
        with self.assertRaises(PageError):
            on_record.build(Build(page="record", route="/b12/record"))

    # -- 1.1584 --------------------------------------------------------------------------------------------------------
    def test_03_1584_a_title_without_latin_letters_has_an_id_of_its_own(self):
        """
        Scenario 1.1584: section ids for titles that slug to nothing (S5-10)
        Given: a tool whose result has two hidden sections, "История" and "Исправления", each with its reveal
        When: it is built, and ui.scroll_to names each title
        Then: each section's id is what its reveal sends and what ui.scroll_to targets; the two ids differ and
              neither is positional ("section-1"); the same title gives the same id in every build
        """
        result = [ui.section("Summary", ui.text("Done."), actions=[ui.reveal("История"), ui.reveal("Исправления")]),
                  ui.section("История", ui.text("a"), hidden=True),
                  ui.section("Исправления", ui.text("b"), hidden=True)]
        text = _text(_tool(result).build(Build(page="tool", route="/b12/tool")))
        first, second = ui.scroll_to("История").target, ui.scroll_to("Исправления").target
        self.assertNotEqual(first, second)
        for anchor in (first, second):
            with self.subTest(anchor=anchor):
                self.assertNotRegex(anchor, r"^section-\d+$", "an id from the title, not its position")
                self.assertIn(f'id:"{anchor}"', text, "the section carries it")
                self.assertIn(f'ui_reveal", ({{ ["section"] : "{anchor}" }})', text, "its reveal sends it")
                self.assertIn(f'.includes("{anchor}")', text, "it shows on its own id only")
        self.assertEqual(ui.scroll_to("История").target, first, "the same in every build")

    # -- 1.1585 --------------------------------------------------------------------------------------------------------
    def test_04_1585_a_revealed_section_scrolls_once_it_is_drawn(self):
        """
        Scenario 1.1585: the reveal's scroll (S5-12)
        Given: a hidden section
        When: it is built; ui_reveal is sent for it; then sent again while it shows
        Then: the drawn section scrolls itself into view when it mounts; the first reveal sends the browser no
              scroll (the section does not exist yet when the update arrives); a reveal of a section already shown
              scrolls to it
        """
        text = _text(_tool([ui.section("Summary", ui.text("Done."), actions=[ui.reveal("Corrections")]),
                            ui.section("Corrections", ui.text("x"), hidden=True)]).build(
            Build(page="tool", route="/b12/tool")))
        mounted = text[text.index('.includes("corrections")'):]
        self.assertIn('getElementById("corrections")', mounted, "the section scrolls itself when drawn")

        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab()
                h.events.clear()
                await (await h.send(State, "ui_reveal", section="corrections")).wait_all()
                first = [str(event.payload) for event in h.events]
                h.events.clear()
                await (await h.send(State, "ui_reveal", section="corrections")).wait_all()
                again = [str(event.payload) for event in h.events]
                return first, again

        first, again = asyncio.run(scenario())
        self.assertFalse([one for one in first if "scrollIntoView" in one], "nothing to scroll to yet")
        self.assertTrue([one for one in again if "scrollIntoView" in one and "corrections" in one])

    # -- 1.1586 --------------------------------------------------------------------------------------------------------
    def test_05_1586_a_model_table_refuses_every_row_option(self):
        """
        Scenario 1.1586: row options on a table read from a model through the API (S6-6)
        Given: a model table
        When: it is given group_actions=, select_if=, more_after=, group_tick=, group_cells=, group_label= or
              expand_columns=, each on its own
        Then: each is refused naming the option and saying to read the rows in a @ui.rows handler; without them
              it builds
        """
        options = {"group_actions=": {"group_actions": [ui.button("Mark", B12Desk.mark_group)]},
                   "select_if=": {"select_if": "open"}, "more_after=": {"more_after": 5},
                   "group_tick=": {"group_tick": True}, "group_cells=": {"group_cells": {"size": "sum"}},
                   "group_label=": {"group_label": lambda row: ui.text("x")},
                   "expand_columns=": {"expand_columns": ["name"]}}
        for word, given in options.items():
            with self.subTest(option=word), self.assertRaises(PageError) as refused:
                ui.table(UiFundBook, columns=["name"], **given).build(Build(page="funds", route="/b12/funds"))
            self.assertIn(f"`{word}`", str(refused.exception))
            self.assertIn("@ui.rows", str(refused.exception))
        ui.table(UiFundBook, columns=["name"]).build(Build(page="funds", route="/b12/funds"))

    # -- 1.1587 --------------------------------------------------------------------------------------------------------
    def test_06_1587_cards_are_not_counted_among_a_record_pages_tables(self):
        """
        Scenario 1.1587: RFDS's limit of four data tables on a record page (S6-7)
        Given: a record page with four tables and a cards part
        When: it is built; then with a fifth table
        Then: four tables and cards build (RFDS counts no grid for cards); five tables are refused
        """
        tables = [ui.section(f"Part {n}", ui.table(B12Desk.lines, columns=["name"])) for n in range(4)]
        cards = ui.section("Cards", ui.cards(B12Desk.lines, title="name"))
        ui.record(title="Desk", sections=[*tables, cards]).build(Build(page="desk", route="/b12/desk"))
        with self.assertRaises(PageError) as five:
            ui.record(title="Desk", sections=[*tables, ui.section("Fifth", ui.table(B12Desk.lines, columns=["name"]))
                                              ]).build(Build(page="desk", route="/b12/desk"))
        self.assertIn("5 tables", str(five.exception))

    # -- 1.1588 --------------------------------------------------------------------------------------------------------
    def test_07_1588_two_tables_over_one_rows_handler_have_two_ids(self):
        """
        Scenario 1.1588: table ids (S6-14)
        Given: a record page with two live tables over the same @ui.rows handler
        When: it is built
        Then: the two tables have different ids, each live ticker watches its own table's id; the first keeps the
              id ui.scroll_to(handler) targets
        """
        page = ui.record(title="Desk", sections=[
            ui.section("Open", ui.table(B12Desk.lines, columns=["name"], live=5)),
            ui.section("All", ui.table(B12Desk.lines, columns=["name", "done"], live=7))])
        text = _text(page.build(Build(page="desk", route="/b12/desk")))
        first = ui.scroll_to(B12Desk.lines).target
        ids = re.findall(r'id:"(' + re.escape(first) + r'[^"]*)"', text)
        self.assertEqual(len(ids), 2, ids)
        self.assertEqual(ids[0], first, "ui.scroll_to(handler) reaches the first table")
        self.assertNotEqual(ids[0], ids[1])
        watched = re.findall(r'const lexId = "([^"]*)"', text)
        self.assertEqual(sorted(watched), sorted(ids), "each ticker watches its own table")

    # -- 1.1589 --------------------------------------------------------------------------------------------------------
    def test_08_1589_the_frames_banner_takes_no_state_value(self):
        """
        Scenario 1.1589: ui.frame(banner=) (S7-9)
        Given: banners whose tone, a value of the sentence or visibility is a state value
        When: the frame is configured with each
        Then: each is refused saying the frame's values are fixed or a function of the user
        """
        for banner in (ui.message("The import is late.", tone=B12Desk.tone),
                       ui.message("The import of {region} is late.", region=B12Desk.region),
                       ui.message("The import is late.", visible=B12Desk.shown)):
            with self.subTest(banner=banner), self.assertRaises(TypeError) as refused:
                ui.frame(banner=banner)
            self.assertIn("state value", str(refused.exception))

    # -- 1.1590 --------------------------------------------------------------------------------------------------------
    def test_09_1590_repeated_controls_say_which_row_or_file_they_belong_to(self):
        """
        Scenario 1.1590: accessibility of repeated controls (S5-13)
        Given: a form with rows of holders and a file field
        When: it is built
        Then: each row is a group named "Row <its place among the rows shown>", its Remove named "Remove row <n>";
              each staged file's Remove is named after the file
        """

        class FilesDesk(ui.State):
            @ui.action
            def send(self, values):
                pass

        page = ui.form(title="Account", submit=FilesDesk.send, fields=[
            ui.repeat("holders", [ui.field("holder"), ui.field("share", kind="percent")], max=3),
            ui.field("scan", kind="file", accept=[".pdf"])])
        text = _text(page.build(Build(page="account", route="/b12/account")))
        # Moved by batch Q (1ja, G80): the row is drawn once, for each row the browser lists.
        self.assertEqual(text.count('rfdsI18n.t("Row {number}", "Row {number}"'), 1, "each row's group is named")
        self.assertEqual(text.count('rfdsI18n.t("Remove row {number}", "Remove row {number}"'), 1)
        self.assertEqual(text.count('role:"group"'), 1)
        self.assertIn(".indexOf(number_rx_state_)", text, "the number is the row's place among those shown")
        self.assertIn('rfdsI18n.t("Remove {file}", "Remove {file}"', text, "a file's Remove names it")

    # -- 1.1591 --------------------------------------------------------------------------------------------------------
    def test_10_1591_the_scaffold_writes_valid_python_whatever_it_is_given(self):
        """
        Scenario 1.1591: lex reflex add's title, nav and route (S7-6)
        Given: a title and a nav holding a quote, a backslash and a newline
        When: each block is written with them; then with routes holding a quote, a space or code
        Then: each module compiles and holds the title and the nav as given; each such route is refused
        """
        title, nav = 'Funds "live" \\ now\nand later', "Desk's \"nav\""
        for block in scaffold.BLOCKS:
            with self.subTest(block=block):
                _, source = scaffold.render(block, "Fund", title=title, nav=nav)
                compiled = compile(source, f"{block}.py", "exec")
                if block != "object_page":          # a record dashboard names no title or nav in its code
                    self.assertIn(title, _consts(compiled), "the title as given")
                    self.assertIn(nav, _consts(compiled), "the nav as given")
        for route in ('/x"); import os  #', "/two words", "/x\nimport os"):
            with self.subTest(route=route), self.assertRaises(ValueError):
                scaffold.render("list_report", "Fund", route=route)
        _, fine = scaffold.render("overview", "Fund", route="/funds/[key]/overview-2")
        compile(fine, "fine.py", "exec")

    # -- 1.1592 --------------------------------------------------------------------------------------------------------
    def test_11_1592_a_tables_job_shows_stop_only_when_it_can_stop(self):
        """
        Scenario 1.1592: a table's job progress (S10-5)
        Given: a table whose toolbar starts a plain job, a job that yields, a job that calls self.progress, and a
               button opening a dialog whose submit is a job
        When: it is built
        Then: the yielding job, the reporting job and the dialog's job each show their progress with a Stop named
              after the job; the plain job shows its progress and no Stop (it could not stop)
        """
        table = ui.table(B12Desk.lines, columns=["name"], select="many", actions=[
            ui.button("Export plainly", B12Desk.export_plain, needs="many"),
            ui.button("Export stepwise", B12Desk.export_stepwise, needs="many"),
            ui.button("Export reported", B12Desk.export_reported, needs="many"),
            ui.button("Note", opens=NOTE)])
        text = _text(table.build(Build(page="desk", route="/b12/desk", caption="Desk")))
        for job, stops in ((B12Desk.export_plain, False), (B12Desk.export_stepwise, True),
                           (B12Desk.export_reported, True), (B12Desk.send_note, True)):
            key = runs.key_of(job)
            with self.subTest(job=key):
                self.assertIn(f'ui_progress_rx_state_?.["{key}"]', text, "its progress is shown")
                self.assertEqual(f'ui_cancel", ({{ ["key"] : "{key}" }})' in text, stops)
        self.assertIn('rfdsI18n.t("Stop {job}", "Stop {job}"', text, "Stop is named after its job")
        self.assertTrue(runs.can_stop(B12Desk.export_stepwise))
        self.assertTrue(runs.can_stop(B12Desk.export_reported))
        self.assertFalse(runs.can_stop(B12Desk.export_plain))

    # -- 1.1593 --------------------------------------------------------------------------------------------------------
    def test_12_1593_a_progress_cell_that_is_no_number_shows_the_empty_mark(self):
        """
        Scenario 1.1593: a progress column's cell (S10-8)
        Given: a table with a progress column
        When: it is built
        Then: a cell is drawn as a bar only when it holds a number (Number(x) is not NaN), else RFDS's empty mark
        """
        text = _text(ui.table(B12Desk.lines, columns=["name", ui.column("done", kind="progress")]).build(
            Build(page="desk", route="/b12/desk", caption="Desk")))
        self.assertRegex(text, r"!== '' && !isNaN\(Number\(", "a value that is no number is no bar")
        self.assertIn("rfds-empty", text.lower().replace("_", "-"), "the empty mark otherwise")

    # -- 1.1594 --------------------------------------------------------------------------------------------------------
    def test_13_1594_marks_are_never_read_inside_a_plural_between_digits_or_sent_as_code_for_translation(self):
        """
        Scenario 1.1594: the edges of a sentence's marks (S10-6)
        Given: a plural holding **bold** in its branches; "2**10 and 3**2"; a sentence with `--force`
        When: each is built as ui.text
        Then: the plural is one message, untouched (no strong element, never split); the powers are no bold; the
              code piece is drawn as written, never sent to translation; marks at the sentence's level still work
        """
        ctx = Build(page="t", route="/t")
        plural = "{count, plural, one {**one** row} other {**#** rows}}"
        built = _text(ui.text(plural, count=3).build(ctx))
        self.assertNotIn("data-lex-strong", built)
        self.assertEqual(built.count("rfdsI18n.t("), 1, "one message")
        powers = _text(ui.text("Take 2**10 and 3**2 now.").build(ctx))
        self.assertNotIn("data-lex-strong", powers)
        code = _text(ui.text("Run it with `--force` now.").build(ctx))
        self.assertIn("data-lex-code", code)
        self.assertNotIn('rfdsI18n.t("--force"', code, "code is literal")
        self.assertIn('"--force"', code)
        both = _text(ui.text("**{count}** rows, {count, plural, one {# **row**} other {# rows}} in all.",
                             count=3).build(ctx))
        self.assertEqual(both.count("data-lex-strong"), 1, "the mark outside the plural is read, the inner one not")


def _consts(code) -> list:
    """Every constant of a compiled module and the code objects in it."""
    found: list = []
    for one in code.co_consts:
        if hasattr(one, "co_consts"):
            found.extend(_consts(one))
        else:
            found.append(one)
    return found
