"""lex.ui's parts drawn as their design draws them: a table's toolbar on one line, status words in the tone their
meaning has, a queue drawn as a table, cards with paired facts, switches and fields that line up.

Intent: the design (the lex.ui explainer's drawings, RFDS's own components) puts a table's filters, chips, switch,
row count and actions on ONE line, each control with its name beside it, on the line's centre; shows "Done" green,
"Waiting" amber, "Failed" red and "Running" blue without the page listing them; sorts a right-aligned column with
the mark after its words; draws a queue's rows as any table's; gives a card its facts as label and value. The
project writes no styling for any of it (the roadmap's rule: no styling arguments, no class names). A regression
stacks a dropdown's name over it (two bare "All" side by side, every control at a different height), greys every
status, draws the queue as a bare grid, or lists a card's facts as one column of words.
Cluster 1ic -- scenarios 1.1601-1.1607 (above the 1.1564-1.1581 range taken in flight on feat/reflex-ui-lifecycle
by 1ia/1ib, so the two branches merge without a clash). Type: U.
Covers: lex/lex_app/reflex/ui/pages/tables.py (_toolbar), lex/lex_app/reflex/ui/pages/table_parts.py (views_bar,
filter_row, the group row's toggle), lex/lex_app/reflex/ui/pages/vocab.py (MEANINGS, meant, toned, status),
lex/lex_app/reflex/ui/pages/queueparts.py (QueueTable), lex/lex_app/reflex/ui/pages/cards.py (_draw),
lex/lex_app/reflex/ui/pages/live.py (bar), lex/lex_app/reflex/ui/pages/forms.py (the file field),
lex/lex_app/reflex/_js/lex_rfds.css (through lex_head_components).
Run: python -m lex pytest lex/test_project/tests/init/test_1ic_ui_drawn_as_designed.py -v
"""

from __future__ import annotations

import re

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.design import lex_head_components
from lex.lex_app.reflex.ui.pages.parts import Build

pytestmark = pytest.mark.init


class LookFunds(ui.State):
    """Funds, filtered by a column, by chips and by a switch."""

    stage: str = "running"

    @ui.rows
    def funds(self, view):
        return [{"id": 1, "name": "Alder", "status": "Done", "currency": "EUR", "amount": 10},
                {"id": 2, "name": "Birch", "status": "investing", "currency": "USD", "amount": 20}]

    @ui.rows
    def plain(self):
        return [{"id": 1, "name": "Alder", "status": "Done", "amount": 10, "watched": True}]

    @ui.rows
    def items(self):
        return [{"id": n, "name": f"Item {n}", "amount": n * 10} for n in (1, 2)]

    @ui.queue(rows="items")
    def read_one(self, row):
        return "ok"

    @ui.action
    def watch(self, key, on):
        return None

    @ui.action
    def open_one(self, key):
        return None

    @ui.action
    def approve(self, group):
        return None

    @ui.action
    def check(self, values):
        return None


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _css() -> str:
    """lex-app's stylesheet as every page's head carries it (quotes as the page has them: none needed here)."""
    return "\n".join(str(one) for one in lex_head_components())


def _one_line(css: str) -> str:
    return re.sub(r"\s+", " ", css.replace("\\n", " "))


class TestCluster01ic_DrawnAsDesigned(SimpleTestCase):
    """Cluster 1ic: the parts look as their design draws them."""

    def test_01_1601_a_tables_filters_stand_on_one_line_each_named_beside_it(self):
        """
        Scenario 1.1601: the table's toolbar, as the design's one row
        Given: a table filtering a column (a dropdown), chips and a switch, and search
        When: it is built
        Then: the toolbar is lex's (marked, so lex-app's stylesheet centres it); the dropdown, the chips and the switch
              are one RFDS filter bar, in that order; the dropdown's name and the chips' name stand beside them
              (RFDS's side label, so a dropdown's "All" reads "Status: All" and is never a second bare "All" beside
              the chips'); the switch keeps its words beside itself, without RFDS's side column; the stylesheet puts
              the toolbar's parts and the filter bar's on their centre line, a side-labelled field in a row, and a
              one-line switch on its words' centre
        """
        table = ui.table(LookFunds.funds, columns=["name", ui.column("status", kind="status")], search=True,
                         filters=["status", ui.chips("currency", {"all": "All", "EUR": "Euro"}),
                                  ui.switch_filter("closed", "Show closed")])
        text = _text(table.build(Build(page="look", route="/t1ic/toolbar", caption="Funds")))
        self.assertIn('"data-lex-toolbar":"true"', text)
        self.assertEqual(text.count('className:"rfds-filter-bar"'), 1, "one filter bar holds every filter")
        bar = text[text.index('className:"rfds-filter-bar"'):]
        order = [bar.index(needle) for needle in ('"data-rfds-component":"select"', '"data-lex-chips":"currency"',
                                                  '"data-rfds-component":"switch"')]
        self.assertEqual(order, sorted(order), "the dropdown, then the chips, then the switch")
        self.assertRegex(bar, r'"data-rfds-component":"select","data-rfds-label-position":"side"')
        self.assertIn('"data-rfds-label-position":"side"},jsx("span",{"aria-hidden":"true",className:"rfds-field-label"}',
                      bar.replace(" ", ""), "the chips' name, shown beside them as a dropdown's")
        self.assertRegex(bar, r'"data-rfds-component":"switch","data-rfds-label-position":"top"')
        css = _one_line(_css())
        for needle in ("html .rfds-table-toolbar[data-lex-toolbar] :is(.rfds-table-toolbar-start,",
                       "html .rfds-table-toolbar[data-lex-toolbar] .rfds-filter-bar { align-items: center; }",
                       "display: inline-flex; flex-direction: row; align-items: center;",
                       "html .rfds-check:not(:has(.rfds-check-description)) { align-items: center; }"):
            with self.subTest(needle=needle):
                self.assertIn(needle, css)

    def test_02_1602_a_status_word_takes_the_tone_its_meaning_has(self):
        """
        Scenario 1.1602: status tones by meaning, the page's tones first
        Given: status words of every meaning, a word with none, a page's tones= and an explicit tone=
        When: ui.status is built for each, and a table's status column without tones=
        Then: each is a pill marked for lex-app's stylesheet; "Done"/"Approved" are success, "Waiting"/"PENDING" warning, "Failed" danger, "In_Progress" info (case,
              "_" and "-" do not matter), "investing" neutral; tones= wins ("open" neutral, though "open" means info)
              and an explicit tone= is kept; a state value and a table's column look the meaning up in the browser,
              drawing one badge per tone (not one per word); tone= with tones= is still refused
        """
        ctx = Build(page="look", route="/t1ic/status")
        expected = {"Done": "success", "Approved": "success", "Waiting": "warning", "PENDING": "warning",
                    "Failed": "danger", "In_Progress": "info", "investing": "neutral"}
        for word, tone in expected.items():
            with self.subTest(word=word):
                drawn = str(ui.status(word).build(ctx))
                self.assertIn(f'"data-rfds-tone":"{tone}"', drawn)
                self.assertIn('"data-lex-status":"true"', drawn, "marked for the design's pill")
        self.assertIn('"data-rfds-tone":"neutral"', str(ui.status("open", tones={"open": "neutral"}).build(ctx)))
        self.assertIn('"data-rfds-tone":"danger"', str(ui.status("Done", tone="danger").build(ctx)))
        live = str(ui.status(LookFunds.stage).build(ctx))
        column = _text(ui.table(LookFunds.plain, columns=["name", ui.column("status", kind="status")]).build(
            Build(page="look", route="/t1ic/status-table", caption="Funds")))
        for drawn in (live, column):
            with self.subTest(drawn=drawn[:40]):
                self.assertIn('"in progress": "info"', drawn, "the meanings, looked up in the browser")
                self.assertIn('.toLowerCase().replaceAll("_", " ").replaceAll("-", " ")', drawn)
                for tone in ("success", "warning", "danger", "info", "neutral"):
                    self.assertIn(f'"data-rfds-tone":"{tone}"', drawn)
                self.assertLess(drawn.count('"data-rfds-tone":"success"'), 4, "one badge per tone, not per word")
        with self.assertRaises(ValueError):
            ui.status(LookFunds.stage, tone="info", tones={"open": "info"})

    def test_03_1603_table_headers_cells_and_group_rows_as_designed(self):
        """
        Scenario 1.1603: a table's headers, cells and group rows
        Given: lex-app's stylesheet and a grouped table with a group action
        When: the stylesheet is read and the table built
        Then: a right-aligned (number) header keeps its sort mark after its words, on their centre line; a cell keeps
              a number on one line (a text cell wraps between its words, batch M); a group row is a soft band whose name, opened by a
              chevron turned while closed, stands in line with the rows' first column
        """
        css = _one_line(_css())
        for needle in ("html .rfds-data-table th.rfds-num .rfds-sort-button { flex-direction: row; }",
                       "html .rfds-data-table .rfds-sort-button { align-items: center; }",
                       # batch M (V9): a text cell wraps between its words before the table scrolls; a number
                       # keeps its one line (1iu 1.1972)
                       "html .rfds-data-table tbody td.rfds-cell.rfds-num:not(.rfds-detail-cell) { white-space: nowrap; }",
                       "html .rfds-data-table .rfds-group-row > td { background-color: var(--rfds-color-bg-subtle); }",
                       "[data-lex-group-toggle][aria-expanded=",
                       "margin-inline-start: calc(-1 * var(--rfds-size-density-control-padding-x));"):
            with self.subTest(needle=needle):
                self.assertIn(needle, css)
        table = ui.table(LookFunds.items, columns=["name", ui.column("amount", kind="number")], group_by="name",
                         group_actions=[ui.button("Approve", LookFunds.approve)])
        text = _text(table.build(Build(page="look", route="/t1ic/groups", caption="Items")))
        toggle = text[text.index('"data-lex-group-toggle":"true"'):]
        self.assertIn("ChevronDown", toggle[:1500], "the group's toggle carries its chevron")

    def test_04_1604_a_queue_is_drawn_as_a_table(self):
        """
        Scenario 1.1604: ui.queue_table, as RFDS's data table
        Given: a queue over rows with a name and an amount
        When: its table is built
        Then: the rows stand in RFDS's data table frame (its scroll region, Radix's table root, header and body), the
              amount's header is a number's (right-aligned, as its cells), every header cell has the cells' padding;
              "n of m done" stands before the buttons on one line, as a toolbar's count
        """
        text = _text(ui.queue_table(LookFunds.read_one, columns=["name", ui.column("amount", kind="number")]).build(
            Build(page="look", route="/t1ic/queue", caption="Items")))
        for needle in ('className:"rfds-data-table"', 'className:"rfds-data-table-scroll"',
                       'className:"rt-TableRoot rt-r-size-1 rt-variant-surface"', 'className:"rt-TableHeader"',
                       'className:"rt-TableBody"', 'className:"rt-TableCell rt-TableColumnHeaderCell rfds-num"'):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertNotIn("rfds-detail-table", text, "not the compact table of a row's details")
        self.assertNotIn('className:"rt-TableColumnHeaderCell"', text, "no header cell without the cells' padding")
        self.assertLess(text.index('"data-lex-queue-count":"true"'), text.index("Start"),
                        "how far the run is, then the buttons")

    def test_05_1605_a_card_pairs_its_facts_and_lines_up_its_parts(self):
        """
        Scenario 1.1605: ui.cards, as the design's card
        Given: cards with facts, a status, a switch and an action
        When: they are built
        Then: the title, then the status and switch together on the right; the facts as RFDS's card facts (label and
              value, two columns, in lex-app's stylesheet); the actions marked so the first one's words line up with
              the card's text; two cards side by side from 16rem each
        """
        cards = ui.cards(LookFunds.plain, title="name", facts=[ui.column("amount", kind="number")],
                         status=ui.column("status", kind="status"),
                         actions=lambda row: [ui.button("Open", LookFunds.open_one, row["id"])],
                         toggle=ui.toggle("watched", LookFunds.watch, label="Watch"))
        text = _text(ui.section("Funds", cards).build(Build(page="look", route="/t1ic/cards", caption="Funds")))
        for needle in ('className:"rfds-card-title"', '"data-lex-card-actions":"true"', 'className:"rfds-dt-card-fact"',
                       "minmax(min(100%, 16rem), 1fr)"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertNotIn("rfds-check-row", text, "the switch row draws no rule under itself")
        css = _one_line(_css())
        # batch L (V4): the label column keeps its words whole; the value takes the rest and wraps there
        for needle in ("html [data-lex-card] dl { display: grid; grid-template-columns: minmax(min-content, "
                       "max-content) minmax(0, 1fr);",
                       "html [data-lex-card] dd { margin: 0; text-align: end;",
                       "html [data-lex-card-actions] > .rfds-button.rt-variant-ghost:first-child {"):
            with self.subTest(needle=needle):
                self.assertIn(needle, css)

    def test_06_1606_a_live_parts_switch_and_a_file_field_line_up(self):
        """
        Scenario 1.1606: "Pause updates" and a file field
        Given: a table that reads again every 10 seconds, and a form with a file field
        When: they are built
        Then: "Pause updates" keeps its words beside itself (no side column pushing it right); the drop zone is as
              wide as the form, its words on one line, inside a dashed border with its parts centred
        """
        live = _text(ui.table(LookFunds.items, columns=["name"], live=10).build(
            Build(page="look", route="/t1ic/live", caption="Items")))
        self.assertRegex(live, r'"data-rfds-component":"switch","data-rfds-label-position":"top"')
        self.assertNotIn('"data-rfds-label-position":"side"', live)
        form = _text(ui.form(title="Check", submit=LookFunds.check, fields=[
            ui.field("scan", kind="file", accept=[".pdf"])]).build(Build(page="look-file", route="/t1ic/file")))
        self.assertRegex(form, r'"data-rfds-component":"file_upload","data-rfds-label-position":"top","data-rfds-mode":'
                               r'[^}]*"data-rfds-width":"full"')
        self.assertIn("html .rfds-field:has(~ [data-lex-files]) .rfds-upload-zone { border-style: dashed;",
                      _one_line(_css()), "the drop zone's dashed border, as the design draws it")

    def test_07_1607_a_record_page_its_key_figures_and_notices_take_the_designs_measures(self):
        """
        Scenario 1.1607: a record page, key figures, notices and status pills, at the design's measures
        Given: lex-app's stylesheet, key figures in a row, a message and a slow notice's words
        When: they are built and the stylesheet read
        Then: a record page measures its own width and, below 52rem, shows "On this page" above its sections (no
              rail squeezing the tables); its header's facts take the header's width; a key figure's label line is as
              tall as one with a "?"; the figures are marked tiles in a marked bar (side by side from 7rem, 8px apart,
              RFDS's 8px radius, the label in the caption size); a message is RFDS's compact notice, marked (8px
              radius, 8px/12px inner space); a status pill has round ends, the caption size and no icon -- every
              measure an RFDS token, every colour RFDS's
        """
        ctx = Build(page="look", route="/t1ic/figures")
        figures = str(ui.stats([ui.stat("Rows", 12), ui.stat("Amount", 1300000, kind="money", currency="EUR")]).build(ctx))
        self.assertIn('"data-lex-stats":"true"', figures)
        self.assertEqual(figures.count('"data-lex-stat":"true"'), 2)
        said = str(ui.message("Rows read.", tone="success").build(ctx))
        self.assertIn('"data-lex-notice":"true"', said)
        self.assertIn("rfds-inline-message-compact", said)
        css = _one_line(_css())
        for needle in ("html .rfds-object-layout { container-type: inline-size; }",
                       "@container (max-width: 52rem) { html .rfds-object-main:has(> .rfds-object-nav) { "
                       "grid-template-columns: minmax(0, 1fr); } }",
                       "html .rfds-object-header > * { flex: 1 1 100%; min-inline-size: 0; }",
                       "html .rfds-kpi-tile-label { min-block-size: var(--rfds-size-target-min); }",
                       "html .rfds-metrics-bar[data-lex-stats] { grid-template-columns: repeat(auto-fit, minmax(7rem, 1fr)); "
                       "gap: var(--rfds-space-2); }",
                       "html .rfds-kpi-tile[data-lex-stat] { padding: var(--rfds-space-2) var(--rfds-space-3); "
                       "border-radius: var(--rfds-radius-lg);",
                       "html .rfds-inline-message[data-lex-notice] { border-radius: var(--rfds-radius-lg);",
                       "html .rfds-lozenge[data-lex-status] { border-radius: var(--rfds-radius-full);",
                       "html .rfds-lozenge[data-lex-status] > :not(.rfds-lozenge-label) { display: none; }"):
            with self.subTest(needle=needle):
                self.assertIn(needle, css)
