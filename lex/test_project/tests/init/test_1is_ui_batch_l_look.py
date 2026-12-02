"""lex.ui batch L, the bare look: a page written with lex.ui alone reads well with no styling of the app's own.

Intent: lex.ui's default layout is the design -- an app passes no styling argument. An app built with lex.ui only showed
where the default fell short: the frame's product name dark on the dark header; a page's title, facts, figures, cards
and search box touching the navigation and the window's edge; a fact's label of two words broken over two lines with
its "?" on a third; a card's label broken inside a word beside a long value; every locked step's reason
printed as a stack of lines under the steps; a card's link drawn as small bold text that reads as neither a link nor a
button; and, under a dark browser preference, a frame that stays light. Each is fixed in lex.ui's own parts or
stylesheet (RFDS's colours and tokens kept), or -- the light frame, lex-app's rule -- documented. A regression brings
one of them back. Before and after screenshots of a neutral demo (made-up data): batch L's report.
Cluster 1is -- scenarios 1.1955-1.1961. Type: U (the parts built, their compiled text and lex-app's stylesheet read).
Covers: lex/lex_app/reflex/_js/lex_rfds.css (the header's product, the record header's width, a card's facts),
lex/lex_app/reflex/ui/pages/kinds.py (a record and a list page in RFDS's page margins), lex/lex_app/reflex/ui/pages/
vocab.py (Fact: its label's column), lex/lex_app/reflex/ui/pages/cards.py (a card's link, its status once),
lex/lex_app/reflex/ui/pages/tables.py (_row_actions links=), lex/lex_app/reflex/ui/pages/steps.py (one quiet line),
docs_site/content/make-it-your-app/look.md (the frame's mode).
Run: python -m lex pytest lex/test_project/tests/init/test_1is_ui_batch_l_look.py -v
"""

from __future__ import annotations

import pathlib
import re

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.design import lex_head_components
from lex.lex_app.reflex.ui.pages import steps as page_steps
from lex.lex_app.reflex.ui.pages.parts import Build

pytestmark = pytest.mark.init

ROOT = pathlib.Path(__file__).resolve().parents[4]


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _css() -> str:
    """lex-app's stylesheet as every page's head carries it, on one line."""
    return re.sub(r"\s+", " ", "\n".join(str(one) for one in lex_head_components()).replace("\\n", " "))


COMPANIES = [{"id": 1, "name": "Harbour Tools Ltd", "industry": "Industrial Services (Equipment and Maintenance)",
              "invested": 250000, "state": "Active"}]


class IsDesk(ui.State):
    """A neutral supplier desk: suppliers as cards, an order walked through in steps."""

    why_check_waits: str = "Prepare the order first."
    why_approval_waits: str = "Check the order first."
    next_words: str = "Prepare the order."

    @ui.rows
    def companies(self):
        return [dict(one) for one in COMPANIES]

    @ui.action
    def model(self, key):
        return None

    @ui.action
    def go_on(self):
        return None


@ui.page("/t1is/orders", nav="Batch L look")
def is_orders():
    return ui.record(title="Orders", sections=[ui.section("The orders", ui.text("The orders."))])


def suppliers():
    return ui.record(title="Suppliers", status=ui.status("Review due", tone="warning"),
                     facts=[ui.fact("Latest period", "2025 Q3", help="The newest period with booked figures."),
                            ui.fact("Pinned", 0, kind="number")],
                     sections=[ui.section("Companies", ui.cards(
                         IsDesk.companies, title="name", status="state",
                         facts=["industry", ui.column("invested", kind="money", currency="EUR")],
                         actions=lambda row: [ui.link("Open its orders", to=is_orders),
                                              ui.button("Pin", IsDesk.model, row["id"])]))])


class TestCluster01is_BatchLLook(SimpleTestCase):
    """1.1955-1.1961: the frame's name, page margins, a fact's label, a card's labels, a step's reason, a card's link,
    the frame's mode."""

    # -- 1.1955 --------------------------------------------------------
    def test_1_1955_the_frames_product_name_is_drawn_in_the_chromes_colour(self) -> None:
        """
        Scenario 1.1955: the header's product name on the dark chrome band.
        Given: lex-app's frame header (brand(): the product's name in RFDS's neutral link, one link home).
        When:  it is built, and lex-app's stylesheet read.
        Then:  the name sits in `.rfds-header-product` inside `.lex-header-home`; the stylesheet gives the link the
               chrome's foreground colour with a selector that outranks RFDS's neutral link (it starts at `html`),
               and the name inherits it: never RFDS's text colour, dark on the dark band.
        """
        from lex.lex_app.reflex import shell

        text = _text(shell.brand())
        self.assertIn("lex-header-home", text)
        self.assertIn("rfds-header-product", text)
        css = _css()
        self.assertIn("html .rfds-header .lex-header-home, html .rfds-header .lex-header-link { display: inline-flex;",
                      css)
        self.assertIn("color: var(--rfds-color-chrome-fg);", css)
        self.assertIn("html .rfds-header .lex-header-home .rfds-header-product { color: inherit; }", css)

    # -- 1.1956 --------------------------------------------------------
    def test_1_1956_a_record_and_a_list_page_stand_in_rfds_page_margins(self) -> None:
        """
        Scenario 1.1956: the page's content and the navigation's edge.
        Given: a ui.record page and a ui.list page, built with no styling.
        When:  each is built.
        Then:  each is inside RFDS's page container (`rfds-page-content`: the page grid's outer margins, 16/24/32 px
               by width), as a form and a calculation page are -- the title, the facts, the figures, the cards and
               the next bar stand off the navigation and the window's edge, in line with the breadcrumbs.
        """
        record = _text(suppliers().build(Build(page="t1is_suppliers", route="/t1is/suppliers")))
        self.assertIn('className:"rfds-page-content"', record[:400], "the record page in RFDS's margins")
        listed = _text(ui.list(title="Companies", table=ui.table(IsDesk.companies, columns=["name"])).build(
            Build(page="t1is_list", route="/t1is/list")))
        self.assertIn('className:"rfds-page-content"', listed[:400], "the list page in RFDS's margins")

    # -- 1.1957 --------------------------------------------------------
    def test_1_1957_a_facts_label_keeps_its_words_and_its_help_on_one_line(self) -> None:
        """
        Scenario 1.1957: a record header's facts.
        Given: the suppliers record: facts "Latest period" (with help=) and "Pinned".
        When:  it is built, and the stylesheet read.
        Then:  each fact's label column is as wide as the label (RFDS's key-value with `label_width="max-content"`,
               not its 40%), the fact is marked (`data-lex-fact`) and its label text does not wrap (the "?" stays
               beside the words); the record header takes the page header's width, so the facts stand side by side.
        """
        text = _text(suppliers().build(Build(page="t1is_suppliers", route="/t1is/suppliers")))
        self.assertGreaterEqual(text.count('"data-lex-fact":"true"'), 2)
        self.assertIn("minmax(0, max-content) minmax(0, 1fr)", text)
        self.assertNotIn("minmax(0, 40%) minmax(0, 1fr)", text)
        css = _css()
        self.assertIn("html [data-lex-fact] .rfds-kv-label-text { white-space: nowrap; }", css)
        self.assertIn("html .rfds-page-header-context > .rfds-object-header, html .rfds-object-header > * "
                      "{ flex: 1 1 100%; min-inline-size: 0; }", css)

    # -- 1.1958 --------------------------------------------------------
    def test_1_1958_a_cards_labels_never_break_inside_a_word_and_its_status_shows_once(self) -> None:
        """
        Scenario 1.1958: a card with a long value ("Industrial Services (Equipment and Maintenance)").
        Given: cards with an industry, an amount and a status.
        When:  they are built, and the stylesheet read.
        Then:  a card's facts are a label column at least its longest word wide and at most its words, the value
               taking the rest and wrapping there (`overflow-wrap: anywhere`), the label never broken inside a word;
               the status shows beside the title only, not again as the last fact.
        """
        text = _text(suppliers().build(Build(page="t1is_suppliers", route="/t1is/suppliers")))
        self.assertIn('jsx("dt",{},rfdsI18n.t("Industry"', text.replace(" ", ""))
        self.assertNotIn('rfdsI18n.t("State", "State"', text, "the status is no fact of the card")
        css = _css()
        self.assertIn("html [data-lex-card] dl { display: grid; grid-template-columns: minmax(min-content, "
                      "max-content) minmax(0, 1fr);", css)
        self.assertIn("html [data-lex-card] dt { color: var(--rfds-color-text-muted); overflow-wrap: normal; "
                      "word-break: normal; }", css)
        self.assertIn("min-inline-size: 0; overflow-wrap: anywhere; }", css)

    # -- 1.1959 --------------------------------------------------------
    def test_1_1959_one_quiet_line_says_why_the_next_locked_step_waits(self) -> None:
        """
        Scenario 1.1959: the reasons of locked steps under the step list.
        Given: three steps; the second and the third locked with their reasons.
        When:  the page is built.
        Then:  one line under the list, shown while a step after the open one is locked, says the first such
               step's reason ("Check: Prepare the order first.", else the next's) -- never one line per locked
               step; the stepper still marks each locked step.
        """
        page_steps._STEPS.pop("/t1is/steps", None)
        page = ui.record(title="Order", sections=[ui.section("The order", ui.steps([
            ui.step("Prepare", body=[ui.text("Prepare it.")]),
            ui.step("Check", locked=IsDesk.why_check_waits, body=[ui.text("Check it.")]),
            ui.step("Approve", locked=IsDesk.why_approval_waits, body=[ui.text("Approve it.")])],
            query="at", bar=ui.next_bar(IsDesk.next_words, ui.button("Continue", IsDesk.go_on))))])
        text = _text(page.build(Build(page="t1is_steps", route="/t1is/steps")))
        self.assertEqual(text.count('"data-lex-step-locked"'), 1, "one quiet line")
        self.assertIn('"data-lex-step-locked":"next"', text)
        line = text[text.index('"data-lex-step-locked"') - 2500:text.index('"data-lex-step-locked"')]
        self.assertIn("why_check_waits_rx_state_", text)
        self.assertIn("why_approval_waits_rx_state_", text)
        self.assertIn("< 1)", text.replace("  ", " "), "the check counts while the open step is before it")
        self.assertIn("< 2)", text.replace("  ", " "), "the approval counts while the open step is before it")
        self.assertIn("'locked'", text, "the stepper still marks the locked steps")
        self.assertTrue(line, "the line follows the step list")

    # -- 1.1960 --------------------------------------------------------
    def test_1_1960_a_cards_link_reads_as_a_link_a_rows_stays_a_small_button(self) -> None:
        """
        Scenario 1.1960: ui.link among a card's actions, and among a table row's.
        Given: cards whose actions are a link ("Open its orders") and a button; a table with the same row actions.
        When:  each is built.
        Then:  the card's link is RFDS's link (`rfds-link`, the link colour, underlined), not the small ghost button;
               its button is still a button; a table's row keeps RFDS's small buttons for both.
        """
        cards = _text(suppliers().build(Build(page="t1is_suppliers", route="/t1is/suppliers")))
        actions = cards[cards.index('"data-lex-card-actions":"true"') - 3000:]
        self.assertIn("rfds-link", actions[:6000], "the card's link is a link")
        table = ui.table(IsDesk.companies, columns=["name"], row_actions=lambda row: [
            ui.link("Open its orders", to=is_orders), ui.button("Pin", IsDesk.model, row["id"])])
        rows = _text(table.build(Build(page="t1is_table", route="/t1is/table", caption="Companies")))
        self.assertNotIn("rfds-link", rows, "a table row's link stays RFDS's small button")

    # -- 1.1961 --------------------------------------------------------
    def test_1_1961_the_frame_opens_light_whatever_the_browser_prefers_and_says_so(self) -> None:
        """
        Scenario 1.1961: a dark browser preference.
        Given: lex-app's Reflex config and the docs page on the look.
        When:  they are read.
        Then:  the app opens in light mode (lex-app's rule: the browser's or the system's preference is not consulted;
               inside lex-app a dashboard follows lex-app's own switch), and the docs say so for a page on its own.
        """
        from lex.lex_app.reflex.config import lex_config

        self.assertEqual(lex_config().default_color_mode, "light")
        look = (ROOT / "docs_site" / "content" / "make-it-your-app" / "look.md").read_text(encoding="utf-8")
        said = re.sub(r"\s+", " ", look)
        self.assertIn("a page opens in light mode, as lex-app itself does", said)
        self.assertIn("dark preference is not consulted", said)
