"""ui.menu, ui.reveal and ui.section(hidden=True): a "More" menu and panels shown on demand.

Intent: a tool page keeps rare actions behind "More" and shows a corrections panel only when asked. Written by hand
that is a dropdown with its entries, a flag per panel, a show handler, a close handler and a scroll. With ui.menu and
ui.reveal they are declared; which panels are shown is lex.ui's own, per visit. A regression shows a hidden panel
before it is asked for, keeps it shown on the next visit, loses an entry's handler or question, or lets a page's
actions hold a second menu RFDS already draws.
Cluster 1fy -- scenarios 1.1238-1.1240. Type: U.
Covers: lex/lex_app/reflex/ui/pages/vocab.py (Menu, menu, Reveal, reveal), lex/lex_app/reflex/ui/pages/kinds.py
(section hidden=, titled, fixed, Kind._buttons), lex/lex_app/reflex/ui/state.py (ui_reveal, ui_conceal,
ui_revealed, ui_open).
Run: python -m lex pytest lex/test_project/tests/init/test_1fy_ui_menu_reveal.py -v
"""

from __future__ import annotations

import asyncio

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

CTX = Build(page="tool")


class ToolPage(ui.State):
    """A tool with rare actions."""

    @ui.action
    def export(self):
        return None

    @ui.action
    def purge(self):
        return None

    @ui.rows
    def rows(self):
        return [{"id": 1, "name": "One"}]

    @ui.action
    def check(self, values):
        return None


def _text(component: rx.Component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


class TestCluster01fy_MenuReveal(SimpleTestCase):
    """Cluster 1fy: ui.menu, ui.reveal and hidden sections."""

    def test_01_1238_a_menu_holds_buttons_links_and_reveals(self):
        """
        Scenario 1.1238: ui.menu("More", [...]) is RFDS's menu button with one entry per item
        Given: a menu of Export (a handler), Purge (a dangerous handler with a question), a link and a reveal, in a
               section; the same menu in a section's actions=
        When: they are built
        Then: RFDS's menu with the trigger "More" and four entries: Export sends its handler, Purge opens its
              question, the link redirects, the reveal sends State.ui_reveal("corrections"); in a page's actions,
              in a table row, or with items that are not entries, a menu is refused saying what to write
        """
        more = ui.menu("More", [ui.button("Export", ToolPage.export),
                                ui.button("Purge", ToolPage.purge, tone="danger", confirm="Purge the tool?"),
                                ui.link("Help", href="https://example.com/help"), ui.reveal("Corrections")])
        text = _text(ui.embed(ui.section("Tool", more), name="tool"))
        for needle in ('rfdsI18n.t("More", "More"', '"data-slot":"rfds-menu-content"', 'rfdsI18n.t("Export", "Export"',
                       "tool_page.export", 'rfdsI18n.t("Purge the tool?", "Purge the tool?"', "https://example.com/help",
                       'ui_reveal", ({ ["section"] : "corrections" })'):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertEqual(text.count('"data-slot":"rfds-menu-item"'), 4)
        in_heading = _text(ui.embed(ui.section("Tool", ui.text("x"), actions=[more]), name="tool"))
        self.assertIn('"data-slot":"rfds-menu-content"', in_heading)

        with self.assertRaises(PageError) as in_page:
            ui.dashboard(lambda: ui.record(title="Tool", sections=[ui.section("Details", ui.text("x"))],
                                           actions=[ui.button("Export", ToolPage.export), more]))()
        self.assertIn("Give the page its entries directly", str(in_page.exception))
        with self.assertRaises(PageError) as in_row:
            _text(ui.embed(ui.table(ToolPage.rows, columns=["name"], row_actions=lambda row: [
                ui.menu("More", [ui.button("Export", ToolPage.export)])]), name="tool"))
        self.assertIn("returned `ui.menu`", str(in_row.exception))
        for bad in ([], [ui.text("x")], "x"):
            with self.subTest(bad=bad):
                with self.assertRaises(TypeError):
                    ui.menu("More", bad)

    def test_02_1239_a_hidden_section_shows_when_revealed_and_hides_again(self):
        """
        Scenario 1.1239: ui.section(hidden=True) is off the page until ui.reveal(title) shows it, per visit
        Given: a hidden section "Corrections" with a table
        When: it is built; ui_reveal("corrections") is sent; ui_conceal; ui_reveal again, then a new visit
        Then: the section is drawn only while ui_revealed holds its id, with a Close that sends ui_conceal; the
              reveal adds the id and scrolls to it; the Close removes it; a new visit hides it again
        """
        built = _text(ui.embed(ui.section("Corrections", ui.text("Fix the rows."), hidden=True), name="tool"))
        for needle in ('ui_revealed_rx_state_.includes("corrections")', 'ui_conceal", ({ ["section"] : "corrections"',
                       'rfdsI18n.t("Close", "Close"', 'id:"corrections"'):
            with self.subTest(needle=needle):
                self.assertIn(needle, built)

        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab()
                await (await h.send(State, "ui_reveal", section="corrections"))
                shown = list((await h._state(State)).ui_revealed)
                await (await h.send(State, "ui_conceal", section="corrections"))
                closed = list((await h._state(State)).ui_revealed)
                await (await h.send(State, "ui_reveal", section="corrections"))
                await (await h.send(State, "ui_open", page="/other-1fy"))
                visit = list((await h._state(State)).ui_revealed)
                return shown, closed, visit, list(h.updates)

        shown, closed, visit, updates = asyncio.run(scenario())
        self.assertEqual((shown, closed, visit), (["corrections"], [], []))

    def test_03_1240_hidden_and_reveal_refuse_what_cannot_work(self):
        """
        Scenario 1.1240: where a hidden section cannot be, and a reveal in a page's actions
        Given: a record page with a hidden section; a hidden section titled by a state value or also collapsed; a
               reveal without a title; a tool (a form with a hidden result section) whose actions are Export and a
               reveal; a record page with such actions, which has no hidden section to reveal
        When: each is declared or built
        Then: the record's hidden section, the state title and collapsed= are refused with what to write; the empty
              reveal is refused; the tool's reveal is a button beside Export sending State.ui_reveal; the record's
              reveal names no hidden section and is refused (B12, S5-11)
        """
        with self.assertRaises(PageError) as on_record:
            ui.dashboard(lambda: ui.record(title="Tool", sections=[
                ui.section("Corrections", ui.text("x"), hidden=True)]))()
        self.assertIn("always lists its sections", str(on_record.exception))
        for call, words in ((lambda: ui.section(State.ui_visit, ui.text("x"), hidden=True), "needs a fixed title"),
                            (lambda: ui.section("A", ui.text("x"), hidden=True, collapsed=True), "leave collapsed= out"),
                            (lambda: ui.section("A", hidden="yes"), "hidden=) takes True or False"),
                            (lambda: ui.reveal(""), "ui.reveal() takes the title")):
            with self.subTest(words=words):
                with self.assertRaises(TypeError) as caught:
                    call()
                self.assertIn(words, str(caught.exception))
        actions = [ui.button("Export", ToolPage.export), ui.reveal("Corrections", label="Show corrections")]
        page = _text(ui.dashboard(lambda: ui.form(
            title="Tool", fields=[ui.field("name")], submit=ToolPage.check, actions=actions,
            result=[ui.section("Details", ui.text("x")), ui.section("Corrections", ui.text("y"), hidden=True)]))())
        self.assertIn('rfdsI18n.t("Show corrections", "Show corrections"', page)
        self.assertIn('ui_reveal", ({ ["section"] : "corrections" })', page)
        with self.assertRaises(PageError) as dead:
            ui.dashboard(lambda: ui.record(title="Tool", sections=[ui.section("Details", ui.text("x"))],
                                           actions=actions))()
        self.assertIn("names no hidden section", str(dead.exception))
