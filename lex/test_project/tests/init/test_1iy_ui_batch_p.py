"""lex.ui batch P: five things a bare lex.ui app showed before a showcase -- a repeated crumb, facts out of line, an
empty band under a title, the accent's words in dark mode, loud links in tables.

Intent: a page a project writes with lex.ui alone reads calmly and evenly as it comes. Its breadcrumbs say a name
once: an area named as the list in it ("Investors" > "Investors") shows that name one time. The facts of a record's
header stand level across their row, with a "?" (``help=``) beside a label or without. A page with nothing under its
title -- no status, no facts, no notice showing, and a list page, which has none of these -- has no empty band
between its title and its table. The words on the accent (a primary button's, the count beside a navigation entry)
read at 4.5:1 at least in both modes with the default accent. Links in a table keep their underline (the cue that
is not colour) but draw it thin, a little off the words and quiet at rest, full and thicker on hover and focus. No
colour is written outside ``look.py``. A record whose first (or only) section is named as the page says that name
once: the section draws no heading of its own and is named by the page's title for screen readers, while its "On
this page" entry stays. A regression brings back the repeated crumb, the 4px step, the band, a primary button or
badge under 4.5:1, a table of heavy underlines, or the title said twice over the table.

Cluster 1iy -- scenarios 1.2090-1.2097 (1.2096: P6, the section heading under the title; 1.2097: review P-1, the resting underline at 3:1). Type: U (pages declared and placed; parts built; lex-app's stylesheet and
RFDS's own read; the look's colours measured).
Covers: lex/lex_app/reflex/shell.py (breadcrumbs, _same_words), lex/lex_app/reflex/ui/pages/kinds.py (Record._page:
the marked header; Record._sections and under_page_title: a first section named as the page), lex/lex_app/reflex/theme.py (component rules: facts, the header band, table links; lex_variables),
lex/lex_app/reflex/look.py (LINK, colours), docs_site/content/make-it-your-app/look.md and navigation.md.
Run: python -m lex pytest lex/test_project/tests/init/test_1iy_ui_batch_p.py -v
"""

from __future__ import annotations

import os
import pathlib
import re
from unittest.mock import patch

import pytest
import rfds
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import look, shell, theme
from lex.lex_app.reflex.ui.pages import declare
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.test_project.tests.init.test_1eb_ui_frame_nav import FrameCase

pytestmark = pytest.mark.init

ROOT = pathlib.Path(__file__).resolve().parents[4]
RFDS_CSS = pathlib.Path(rfds.__file__).resolve().parent / "styles" / "src" / "components"
_NO_ACCENT = {"LEX_UI_ACCENT": "", "LEX_UI_ACCENT_DARK": ""}


def _css() -> str:
    """lex-app's stylesheet on one line."""
    return re.sub(r"\s+", " ", theme.lex_theme_css())


def _rule(css: str, selector_part: str) -> str:
    """The declarations of the first rule whose selector holds ``selector_part``; "" without one."""
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if selector_part in selector:
            return body
    return ""


def _crumbs(route: str) -> int:
    """How many crumbs the page's trail draws."""
    return str(shell.breadcrumbs(route)).count('"data-slot":"rfds-breadcrumbs-item"')


class IyFunds(ui.State):
    """Invented investors and funds."""

    @ui.rows
    def investors(self):
        return [{"id": 1, "name": "North Ridge Capital", "fund": "Fund Alpha", "page": "/p/funds/1"}]


def _about(title):
    return ui.record(title=title, sections=[ui.section("About", ui.text("Invented."))])


class TestCluster01iy_Crumbs(FrameCase):
    """1.2090: an area named as the crumb after it is said once."""

    # -- 1.2090 --------------------------------------------------------
    def test_1_2090_an_area_named_as_its_list_is_one_crumb(self) -> None:
        """
        Scenario 1.2090: breadcrumbs where the navigation group has the page's name.
        Given: the area "Investors" whose listed page is titled "Investors", a record its table opens and a form its
               button leads to; the area "Portfolio" whose page is "Companies".
        When:  lex-app places the pages and draws each trail.
        Then:  the list's trail is "Investors" (one crumb, not "Investors > Investors"); the record's is "Investors"
               (a link to the list) > its title, and the form's "Investors" > "New investor" -- the area's crumb goes,
               the list's stays; an area named otherwise keeps its crumb ("Portfolio > Companies"); where each page
               sits is unchanged (its area is still "Investors").
        """
        @ui.page("/p90/investors/[key]")
        def investor():
            return _about("North Ridge Capital")

        @ui.page("/p90/investors/new")
        def new_investor():
            return _about("New investor")

        @ui.page("/p90/investors", nav="Investors")
        def investors():
            return ui.list(title="Investors", table=ui.table(IyFunds.investors, columns=["name"], open=investor),
                           actions=[ui.button("New investor", to=new_investor)])

        @ui.page("/p90/companies", nav="Portfolio")
        def companies():
            return _about("Companies")

        declare.finalize()
        self.assertEqual(_crumbs("/p90/investors"), 1, "Investors, once")
        self.assertEqual(_crumbs("/p90/investors/[key]"), 2, "Investors (the list, a link) > the record")
        self.assertIn('"/p90/investors"', str(shell.breadcrumbs("/p90/investors/[key]")), "the list is the way back")
        self.assertEqual(_crumbs("/p90/investors/new"), 2, "Investors (the list) > New investor")
        self.assertEqual(_crumbs("/p90/companies"), 2, "an area named otherwise keeps its crumb: Portfolio > Companies")
        self.assertEqual(shell.place_of("/p90/investors/[key]").area, "Investors", "the page still sits in its area")


class TestCluster01iy_Facts(SimpleTestCase):
    """1.2091: a record's facts stand level, with a "?" or without."""

    # -- 1.2091 --------------------------------------------------------
    def test_1_2091_a_facts_help_adds_no_height_to_its_label(self) -> None:
        """
        Scenario 1.2091: header facts, one with help=.
        Given: a record whose header holds "Reporting quarter" with help= and "Funds" without.
        When:  it is built, and lex-app's stylesheet read.
        Then:  the "?" is RFDS's toggletip trigger inside the fact's label; the stylesheet takes so much off the
               trigger's block (RFDS's 24px target) that it adds no height to the label's line (0.75rem at 1.55,
               18.6px): the label with a "?" is as tall as one without, and the values stand level.
        """
        built = str(ui.record(title="Today", facts=[
            ui.fact("Reporting quarter", "24 Q1", help="The quarter the figures report on."),
            ui.fact("Funds", 4, kind="number")], sections=[ui.section("About", ui.text("Invented."))]).build(
            Build(page="facts_1iy", route="/p91/today")))
        self.assertIn("rfds-toggletip-trigger", built, "the ? is RFDS's toggletip")
        body = _rule(_css(), "[data-lex-fact] .rfds-kv-label .rfds-toggletip-trigger")
        found = re.search(r"margin-block:\s*(-?\d+(?:\.\d+)?)px", body)
        self.assertIsNotNone(found, "the stylesheet sets the trigger's block margins inside a fact's label")
        line = 12 * float(look.TYPE["line-height"])      # caption 0.75rem of 16px, at the look's line height
        self.assertLessEqual(24 + 2 * float(found.group(1)), line,
                             "the trigger's box is no taller than the label's line: it pushes nothing down")


class TestCluster01iy_Band(SimpleTestCase):
    """1.2092: no empty band under a title with nothing under it."""

    # -- 1.2092 --------------------------------------------------------
    def test_1_2092_a_header_with_nothing_under_its_title_draws_no_band(self) -> None:
        """
        Scenario 1.2092: a record without status or facts, a record with facts, a list page.
        Given: ui.record(title="Investors") with one table section and no status or facts; one with facts;
               ui.list(title="Register").
        When:  they are built and lex-app's stylesheet read.
        Then:  the bare record's header slot is empty; the other's parts are one marked stack (``data-lex-head``,
               empty while none of its parts shows); the stylesheet hides RFDS's header slot (its 8px gap with it)
               when it holds nothing or that stack is empty, and a list page with nothing under its title has its
               table follow the title at 16px (RFDS's space-4), not at RFDS's 32px section gap.
        """
        bare = str(ui.record(title="Investors", sections=[ui.section("Investors", ui.table(
            IyFunds.investors, columns=["name", "fund"]))]).build(Build(page="bare_1iy", route="/p92/investors")))
        self.assertIn("rfds-object-header", bare)
        self.assertNotIn("data-lex-head", bare, "nothing in the header: no stack")
        full = str(ui.record(title="Today", facts=[ui.fact("Funds", 4, kind="number")], sections=[
            ui.section("About", ui.text("Invented."))]).build(Build(page="full_1iy", route="/p92/today")))
        self.assertIn('"data-lex-head":"true"', full.replace(" ", ""), "the header's parts, marked")
        css = _css()
        hidden = [body for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
                  if ".rfds-page-header-context:has(" in selector and ".rfds-object-header:empty" in selector
                  and "[data-lex-head]:empty" in selector]
        self.assertTrue(hidden and "display: none" in hidden[0], "an empty header slot is not drawn")
        listed = _rule(css, ".rfds-template-list-report > .rfds-page-header")
        self.assertIn("margin-block-start: calc(var(--rfds-space-4) - var(--rfds-layout-gap-section))", listed,
                      "a list's table follows its title closely")


class TestCluster01iy_AccentWords(SimpleTestCase):
    """1.2093: the words on the default accent read at 4.5:1 in both modes."""

    # -- 1.2093 --------------------------------------------------------
    def test_1_2093_a_primary_button_and_a_nav_count_read_at_4_5_to_1_in_both_modes(self) -> None:
        """
        Scenario 1.2093: the default accent, light and dark.
        Given: no LEX_UI_ACCENT; the primary button's rule (lex-app's) and the navigation count's (RFDS's own).
        When:  the colours each draws with are read and measured.
        Then:  the primary button draws the accent's words on the accent, the count RFDS's on-solid on its solid,
               which lex-app sets from the same two tokens; each pair reads at 4.5:1 at least in each mode
               (measured in a browser 2026-12-03: 5.90:1 light, 6.97:1 dark, both parts) -- no colour fixed for it.
        """
        css = _css()
        button = _rule(css, ".rfds-button.rt-Button.rt-variant-solid")
        self.assertIn("background: var(--lex-accent)", button)
        self.assertIn("color: var(--lex-accent-ink)", button)
        badge = re.sub(r"\s+", " ", (RFDS_CSS / "navigation.css").read_text())
        count = _rule(badge, ".rfds-side-nav-badge")
        self.assertIn("background-color: var(--rfds-color-accent-solid)", count, "RFDS's count on the solid")
        self.assertIn("color: var(--rfds-color-accent-on-solid)", count)
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if "rfds-side-nav-badge" in selector:
                self.assertNotRegex(body, r"(^|;)\s*(color|background)", "lex-app keeps RFDS's colours for the count")
        with patch.dict(os.environ, _NO_ACCENT):
            for mode in theme.MODES:
                c, rf = look.colours(mode), theme.rfds_variables(mode)
                with self.subTest(mode=mode):
                    self.assertGreaterEqual(look.contrast(c["accent-ink"], c["accent"]), look.TEXT_CONTRAST,
                                            "a primary button's words")
                    self.assertEqual((rf["--rfds-color-accent-solid"], rf["--rfds-color-accent-on-solid"]),
                                     (c["accent"], c["accent-ink"]), "the count's colours are the accent's")
                    self.assertIn("--rfds-color-accent-on-solid", theme.REDECLARED,
                                  "forwarded where RFDS re-declares it, so the count keeps the look's value")


class TestCluster01iy_Links(SimpleTestCase):
    """1.2094: a table's links keep a quiet underline, strong on hover and focus."""

    # -- 1.2094 --------------------------------------------------------
    def test_1_2094_links_in_a_table_have_a_quiet_underline_strong_on_hover_and_focus(self) -> None:
        """
        Scenario 1.2094: a table whose "fund" column opens each row's page.
        Given: ui.table(rows, columns=[..., ui.column("fund", open="page")]).
        When:  it is built and lex-app's stylesheet read.
        Then:  the cell is RFDS's link inside the data table; the stylesheet keeps its underline (the cue that is
               not colour) at look.LINK's thin line and offset, in the link's own colour at look.LINK's rest
               strength; on hover and on keyboard focus the underline is the link's full colour at the strong
               line; every value comes from look.py (``--lex-link-*``), no colour is written.
        """
        built = str(ui.table(IyFunds.investors, columns=["name", ui.column("fund", open="page")]).build(
            Build(page="links_1iy", route="/p94/investors", caption="Investors")))
        self.assertIn("rfds-data-table", built)
        self.assertIn("rfds-link", built, "the cell is a link")
        css = _css()
        rest = _rule(css, ".rfds-data-table :is(a.rfds-link, .rfds-row-link, .rfds-identity-button) ")
        self.assertIn("text-decoration-line: underline", rest, "the underline stays")
        self.assertIn("text-decoration-thickness: var(--lex-link-line)", rest)
        self.assertIn("text-underline-offset: var(--lex-link-offset)", rest)
        self.assertIn("text-decoration-color: color-mix(in srgb, currentColor var(--lex-link-rest), transparent)", rest)
        strong = _rule(css, ":is(a.rfds-link, .rfds-row-link, .rfds-identity-button):is(:hover, :focus-visible)")
        self.assertIn("text-decoration-color: currentColor", strong)
        self.assertIn("text-decoration-thickness: var(--lex-link-strong)", strong)
        self.assertNotRegex(rest + strong, r"#[0-9a-fA-F]{3,6}\b|rgba?\(", "no colour written")
        variables = theme.lex_variables("light")
        self.assertEqual({k: variables[f"--lex-link-{k}"] for k in look.LINK}, look.LINK, "the values are look.py's")
        self.assertLess(float(look.LINK["line"].rstrip("px")), float(look.LINK["strong"].rstrip("px")),
                        "thinner at rest than on hover")
        self.assertLess(float(look.LINK["rest"].rstrip("%")), 100, "quieter at rest")


class TestCluster01iy_Docs(SimpleTestCase):
    """1.2095: the docs say it."""

    # -- 1.2095 --------------------------------------------------------
    def test_1_2095_the_docs_describe_the_crumb_the_band_and_the_links(self) -> None:
        """
        Scenario 1.2095: the look and navigation pages of the docs site.
        Given: docs_site/content/make-it-your-app/navigation.md and look.md.
        When:  they are read.
        Then:  the navigation page's trails say an area named as its list once (``Orders / A-1007``, never
               ``Orders / Orders``); the look page says facts stand level, a page with nothing under its title has
               no empty band, and a table's links keep a quiet underline that is strong on hover and focus.
        """
        content = ROOT / "docs_site" / "content" / "make-it-your-app"
        navigation = (content / "navigation.md").read_text()
        self.assertNotIn("Orders / Orders", navigation)
        self.assertIn("`Orders / A-1007`", navigation)
        look_md = re.sub(r"\s+", " ", (content / "look.md").read_text())
        for said in ("stand level", "no empty band", "quiet underline"):
            with self.subTest(said=said):
                self.assertIn(said, look_md)


def _headings(built: str) -> int:
    """How many section headings a built page draws."""
    return built.count('className:"rt-Heading rfds-section-title') + built.count('className:"rfds-section-title')


def _record(*sections, title="Investors", **more) -> str:
    return str(ui.record(title=title, sections=list(sections), **more).build(
        Build(page="untitled_1iy", route="/p96/investors")))


class TestCluster01iy_SectionUnderTitle(SimpleTestCase):
    """1.2096: a first section named as the page draws no heading of its own."""

    # -- 1.2096 --------------------------------------------------------
    def test_1_2096_a_first_section_named_as_the_page_says_its_name_once(self) -> None:
        """
        Scenario 1.2096: ui.record(title="Investors") whose first or only section is ui.section("Investors", table).
        Given: that record with one section; with a second section "Documents"; a record whose sections are named
               otherwise; one whose second section is named as the page; one whose first such section has help=;
               the same record with tabs=True.
        When:  each is built.
        Then:  the single (or first) section named as the page draws no heading -- the page's title says it -- and
               is named by the page's title (``aria-labelledby="rfds-page-title"``, RFDS's h1), never left unnamed;
               with several sections the "On this page" list keeps an entry for every section and the other
               sections keep their headings; a section named otherwise, a later one named as the page, one whose
               "?" stands after its heading and a tab keep theirs.
        """
        table = ui.table(IyFunds.investors, columns=["name", "fund"])
        alone = _record(ui.section("Investors", table))
        self.assertEqual(_headings(alone), 0, "the page's title says it once")
        compact = alone.replace(" ", "")
        self.assertIn('"aria-labelledby":"rfds-page-title"', compact, "the section is named by the page's title")
        self.assertNotIn('"aria-labelledby":"investors-title"', compact, "never by a heading that is not drawn")

        both = _record(ui.section("Investors", table), ui.section("Documents", ui.text("Invented.")))
        self.assertEqual(_headings(both), 1, "Documents keeps its heading")
        self.assertEqual(both.count('className:"rfds-anchor-nav-link"'), 2, "On this page lists both sections")
        self.assertIn('"aria-labelledby":"rfds-page-title"', both.replace(" ", ""))

        others = _record(ui.section("Holders", table), ui.section("Documents", ui.text("Invented.")))
        self.assertEqual(_headings(others), 2, "sections named otherwise keep their headings")
        later = _record(ui.section("Documents", ui.text("Invented.")), ui.section("Investors", table))
        self.assertEqual(_headings(later), 2, "only the first section is said by the title")
        helped = _record(ui.section("Investors", table, help="Everyone who committed to a fund."))
        self.assertEqual(_headings(helped), 1, "a section whose ? stands after its heading keeps it")
        tabbed = _record(ui.section("Investors", table), ui.section("Documents", ui.text("Invented.")), tabs=True)
        self.assertNotIn('"aria-labelledby":"rfds-page-title"', tabbed.replace(" ", ""), "a tab is its own heading")
        record_md = re.sub(r"\s+", " ", (ROOT / "docs_site" / "content" / "show-your-data" / "one-record.md").read_text())
        self.assertIn("draws no heading of its own", record_md, "the record page's docs say it")


def _over(colour: str, ground: str, share: float) -> str:
    """``colour`` at ``share`` strength drawn over ``ground``: what ``color-mix(in srgb, colour N%, transparent)``
    shows on that ground."""
    one = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
    two = [int(ground[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(a * share + b * (1 - share)):02x}" for a, b in zip(one, two))


#: The grounds a table link stands on: the table's panel, the soft band (group and total rows) and a ticked row's
#: tint (``info-bg``), where people work.
LINK_GROUNDS = ("panel", "soft", "info-bg")

#: WCAG 1.4.11: the visual information that identifies a component, at 3:1 against what is next to it.
NON_TEXT_CONTRAST = 3.0


class TestCluster01iy_UnderlineContrast(SimpleTestCase):
    """1.2097: a table link's resting underline reads at 3:1 -- it is the cue, the colour is not enough."""

    # -- 1.2097 --------------------------------------------------------
    def test_1_2097_a_resting_underline_reads_at_3_to_1_and_is_no_stronger_than_it_needs(self) -> None:
        """
        Scenario 1.2097: the resting underline of a link in a table, light and dark (review P, P-1).
        Given: the default accent; look.LINK["rest"], the underline's strength at rest; the panel, the soft band and a
               ticked row's tint.
        When:  the underline's colour on each ground is worked out from look.py's tokens and measured.
        Then:  the link's colour against the ink of the other cells is under 3:1 (so the underline is the cue); the
               underline reads at 3:1 at least against the panel, the soft band and a ticked row in both modes; and one percent
               less would not on one of them -- the lowest strength that holds, so the underline stays quiet.
        """
        rest = float(look.LINK["rest"].rstrip("%")) / 100
        with patch.dict(os.environ, _NO_ACCENT):
            colours = {mode: look.colours(mode) for mode in theme.MODES}
        for mode, c in colours.items():
            with self.subTest(mode=mode, what="colour alone"):
                self.assertLess(look.contrast(c["accent"], c["ink"]), NON_TEXT_CONTRAST,
                                "the link's colour beside the cells' ink is no cue of its own: the underline is")
            for ground in LINK_GROUNDS:
                with self.subTest(mode=mode, ground=ground):
                    ratio = look.contrast(_over(c["accent"], c[ground], rest), c[ground])
                    self.assertGreaterEqual(ratio, NON_TEXT_CONTRAST,
                                            f"the resting underline on the {mode} {ground}: {ratio:.2f}:1")
        weaker = min(look.contrast(_over(c["accent"], c[ground], rest - 0.01), c[ground])
                     for c in colours.values() for ground in LINK_GROUNDS)
        self.assertLess(weaker, NON_TEXT_CONTRAST, "the lowest strength that holds 3:1, so the underline stays quiet")

