"""lex.ui's feedback parts: a status and a message in the tone a state value names, a list of messages, a note,
a help "?", and key figures.

Intent: every page says what is happening in the same few RFDS parts, so a project writes no rx.cond over tones,
no hand-made notice lists, no styled caption text and no KPI markup. A status from a state value follows the very
rule a table's status column does. None of them takes a styling argument. A regression shows a tone the value does
not have, a raw value where a word was given, hides a notice list's lines, or lets a "?" fall into a menu where it
cannot be seen.
Cluster 1fo -- scenarios 1.1199-1.1204. Type: U.
Covers: lex/lex_app/reflex/ui/pages/vocab.py (status tones=/words=, toned, message tone from state, messages, note,
help, stat, stats, help= on fact and button), lex/lex_app/reflex/ui/pages/kinds.py (section help=, stats in a
row), lex/lex_app/reflex/ui/pages/tables.py (status column on the same rule).
Run: python -m lex pytest lex/test_project/tests/init/test_1fo_ui_feedback_parts.py -v
"""

from __future__ import annotations

import inspect

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui.pages.parts import Build, PageError

pytestmark = pytest.mark.init

CTX = Build(page="board", route="/board")


class Board(ui.State):
    """Values a page shows."""

    stage: str = "open"
    outcome: str = "warning"
    lines: list[dict[str, str]] = []
    net: float = 0.0
    funds: int = 0
    vintage: str = ""

    @ui.action
    def send(self):
        return None

    @ui.action
    def save(self, values):
        return None

    @ui.rows
    def orders(self):
        return [{"id": 1, "name": "First order", "stage": "open"}]


def _built(part) -> str:
    return str(part.build(CTX))


class TestCluster01fo_FeedbackParts(SimpleTestCase):
    """Cluster 1fo: feedback parts."""

    def _has(self, text: str, *needles: str) -> None:
        for needle in needles:
            with self.subTest(needle=needle):
                self.assertTrue(needle in text, f"the built part has {needle}")

    def test_01_1199_a_status_takes_its_tone_from_the_value(self):
        """
        Scenario 1.1199: ui.status(value, tones=, words=) chooses tone and word per value, as a table's column does
        Given: Board.stage with tones open -> info, late -> warning and words Open, Late; a table whose status column
               has the same tones
        When: both are built; and ui.status("Open", tone="info") as before
        Then: each value's case has its tone and its translated word; any other value is neutral as it is; the
              table's column has the same cases; the fixed form is unchanged (one lozenge, no match); a fixed value
              with tones= takes its tone; tone= with tones=, a tone outside the five and words that are no dict are
              refused
        """
        tones, words = {"open": "info", "late": "warning"}, {"open": "Open", "late": "Late"}
        built = _built(ui.status(Board.stage, tones=tones, words=words))
        self._has(built, 'case JSON.stringify("open")', 'case JSON.stringify("late")', '"data-rfds-tone":"info"',
                  '"data-rfds-tone":"warning"', '"data-rfds-tone":"neutral"', 'rfdsI18n.t("Open", "Open"',
                  'rfdsI18n.t("Late", "Late"')
        table = str(ui.table(Board.orders, columns=["name", ui.column("stage", kind="status", tones=tones)]).build(CTX))
        self._has(table, 'case JSON.stringify("open")', 'case JSON.stringify("late")', '"data-rfds-tone":"warning"')
        fixed = _built(ui.status("Open", tone="info"))
        self._has(fixed, '"data-rfds-tone":"info"', 'rfdsI18n.t("Open", "Open"')
        self.assertFalse("switch (" in fixed, "the fixed form is one lozenge")
        self._has(_built(ui.status("late", tones=tones, words=words)), '"data-rfds-tone":"warning"',
                  'rfdsI18n.t("Late", "Late"')
        with self.assertRaises(ValueError):
            ui.status(Board.stage, tone="info", tones=tones)
        with self.assertRaises(ValueError) as bad_tone:
            ui.status(Board.stage, tones={"open": "blue"})
        self.assertIn("tones=", str(bad_tone.exception))
        with self.assertRaises(TypeError):
            ui.status(Board.stage, words=["Open"])

    def test_02_1200_a_message_takes_its_tone_from_the_state(self):
        """
        Scenario 1.1200: ui.message(text, tone=<state value>) shows the tone the value names, neutral otherwise
        Given: Board.outcome holds a tone
        When: ui.message("Checked.", tone=Board.outcome) is built
        Then: there is a case for each of info, success, warning, danger with RFDS's inline message in that tone,
              and a neutral one for any other value; a fixed tone outside the five is still refused
        """
        built = _built(ui.message("Checked.", tone=Board.outcome))
        self._has(built, "outcome_rx_state_", 'rfdsI18n.t("Checked.", "Checked."', '"data-rfds-tone":"neutral"',
                  *(f'case JSON.stringify("{tone}")' for tone in ("info", "success", "warning", "danger")))
        with self.assertRaises(ValueError):
            ui.message("Checked.", tone="blue")

    def test_03_1201_messages_show_one_notice_per_line(self):
        """
        Scenario 1.1201: ui.messages(State.lines) shows each {"tone", "text"} as an RFDS inline message, in order
        Given: Board.lines, a list a handler writes; and a fixed list of two lines
        When: they are built
        Then: the state's list is repeated in the browser, each line's text shown as it is in its line's tone, and
              nothing is drawn while the list is empty; the fixed lines are translated in their tones; a line
              without text or with another tone, and something that is no list, are refused
        """
        built = _built(ui.messages(Board.lines))
        self._has(built, "Array.prototype.map.call(", "lines_rx_state_", '?.["text"]', '?.["tone"]',
                  "lines_rx_state_.length", '"data-slot":"rfds-inline-message"')
        fixed = _built(ui.messages([{"tone": "success", "text": "12 rows read."},
                                    {"tone": "warning", "text": "2 rows have no date."}]))
        self._has(fixed, 'rfdsI18n.t("12 rows read."', '"data-rfds-tone":"success"', '"data-rfds-tone":"warning"')
        self.assertLess(fixed.index("12 rows read."), fixed.index("2 rows have no date."), "in order")
        self.assertFalse("inline-message" in _built(ui.messages([])), "an empty list shows nothing")
        for wrong in ([{"tone": "success"}], [{"tone": "blue", "text": "x"}], "12 rows read."):
            with self.subTest(wrong=wrong), self.assertRaises((TypeError, ValueError)):
                ui.messages(wrong)

    def test_04_1202_a_note_and_a_help(self):
        """
        Scenario 1.1202: ui.note is RFDS's hint line; ui.help is RFDS's toggletip
        Given: a note and a help sentence
        When: they are built
        Then: the note is the muted hint text RFDS gives a field, translated, its value filled; the help is a "?"
              (RFDS's help icon) named "Help" that opens the translated sentence; neither takes a styling argument
        """
        note = _built(ui.note("Figures in thousands of {currency}.", currency="EUR"))
        self._has(note, 'className:"rfds-field-hint"', 'rfdsI18n.t("Figures in thousands of {currency}."',
                  '"currency": "EUR"')
        tip = _built(ui.help("Net of fees, before carried interest."))
        self._has(tip, "rfds-toggletip", 'rfdsI18n.t("Help", "Help"',
                  'rfdsI18n.t("Net of fees, before carried interest."')
        for part in (ui.note, ui.help):
            with self.subTest(part=part.__name__):
                self.assertEqual(list(inspect.signature(part).parameters), ["sentence", "visible", "values"],
                                 "a sentence, who sees it, its values: nothing that styles it")

    def test_05_1203_help_beside_a_fact_a_button_a_section(self):
        """
        Scenario 1.1203: help= puts the "?" beside a fact's label, a button and a section's heading
        Given: a fact, a button, a titled section and a record page's section, each with help=; a form field with
               help=; a page whose third action has help=
        When: they are built
        Then: each has RFDS's toggletip named "About <its label>"; the section's sits right after its title, on its
              line (batch S, S15), the record section's too; the field keeps its hint line under the input; the third
              action, which
              RFDS shows in a menu, is refused with what to do
        """
        fact = _built(ui.fact("Vintage", Board.vintage, help="The year of the first close."))
        self._has(fact, "rfds-toggletip", 'rfdsI18n.t("About {subject}"', 'rfdsI18n.t("Vintage", "Vintage"',
                  'rfdsI18n.t("The year of the first close."', "rfds-kv-label")
        button = _built(ui.button("Send", Board.send, help="Sends the plan to the bank."))
        self._has(button, "rfds-toggletip", 'rfdsI18n.t("Send", "Send"', 'rfdsI18n.t("Sends the plan to the bank."')
        section = _built(ui.section("Notes", ui.text("Mine."), help="Only your own notes."))
        self._has(section, "rfds-section-title", '"data-lex-titled":"true"', "rfds-toggletip",
                  'rfdsI18n.t("Only your own notes."')
        record = str(ui.record(title="Fund", sections=[ui.section("Notes", ui.text("Mine."),
                                                                  help="Only your own notes.")]).build(CTX))
        self._has(record, "rfds-toggletip", 'rfdsI18n.t("Only your own notes."')
        form = str(ui.form(title="Edit", submit=Board.save, fields=[ui.field("name", help="As on the contract.")])
                   .build(CTX))
        self._has(form, "rfds-field-hint", 'rfdsI18n.t("As on the contract."')
        crowded = ui.record(title="Fund", sections=[ui.section("Notes", ui.text("Mine."))],
                            actions=[ui.button("Send", Board.send), ui.button("Check", Board.send),
                                     ui.button("Close", Board.send, help="Closes the fund.")])
        with self.assertRaises(PageError) as menu:
            crowded.build(CTX)
        self.assertIn("help=", str(menu.exception))

    def test_06_1204_key_figures(self):
        """
        Scenario 1.1204: ui.stat is RFDS's KPI tile; several in a row are one metrics bar
        Given: a money stat with help=, a stats group of two, a section holding two stats then a text, seven stats
        When: they are built
        Then: a stat is RFDS's KPI tile with its label and its help behind RFDS's info "?"; ui.stats is one
              metrics bar named by its label holding its tiles; two stats in a row in a section are one metrics bar;
              seven in one row are refused (RFDS holds six); an unknown kind, currency= without money and a stats
              list of other parts are refused
        """
        tile = _built(ui.stat("Net asset value", Board.net, kind="money", currency="EUR", help="After fees."))
        self._has(tile, "rfds-kpi-tile", 'rfdsI18n.t("Net asset value", "Net asset value"', "rfds-toggletip",
                  'rfdsI18n.t("After fees."')
        group = _built(ui.stats([ui.stat("Funds", Board.funds), ui.stat("Net", Board.net, kind="money")],
                                label="Fund figures"))
        self._has(group, "rfds-metrics-bar", '"data-rfds-count":"2"', 'rfdsI18n.t("Fund figures", "Fund figures"')
        self.assertEqual(group.count("rfds-kpi-tile rfds-kpi-tile-md"), 2)
        row = _built(ui.section("Figures", ui.stat("Funds", Board.funds), ui.stat("Net", Board.net, kind="money"),
                                ui.text("As of today.")))
        self.assertEqual(row.count('"data-slot":"rfds-metrics-bar"'), 1, "stats in a row are one bar")
        with self.assertRaises(PageError) as seven:
            ui.stats([ui.stat(f"Figure {n}", Board.funds) for n in range(7)]).build(CTX)
        self.assertIn("at most 6", str(seven.exception))
        with self.assertRaises(ValueError):
            ui.stat("Funds", Board.funds, kind="bool")
        with self.assertRaises(ValueError):
            ui.stat("Funds", Board.funds, currency="EUR")
        with self.assertRaises(TypeError):
            ui.stats([ui.fact("Funds", Board.funds)])
