"""lex.ui's look (batch T): the reference design's tokens, fonts and parts, light and dark, one blue accent.

Intent: lex.ui's default look is the approved reference design -- a near-white canvas, white panels with a thin
line, ink text, ONE blue accent for whatever marks, selects or leads, soft tinted statuses and notices, Inter at
15px/1.55 with IBM Plex Mono for code, 10-12px panels, 7px buttons and inputs, 8px tables and notices, round
badges; a light navigation band whose current page is a white pill, never a dark navy sidebar; no teal or green
accent anywhere lex.ui draws. The palette, type and shapes are written in ONE module (``look.py``) and every rule
reads them from there; dark mode is the same look on the reference's dark tokens; a project changes the accent
with ``LEX_UI_ACCENT`` (``LEX_UI_ACCENT_DARK``) and nothing else. A regression is a page that shows RFDS's teal
(a tick, a selected row, the current page, a focus ring, a link, the primary button), a navy chrome, a colour
written outside the token module, or a dark mode that falls back to the light values.

Cluster 1iv -- scenarios 1.2000-1.2018 (round 2: 1.2007-1.2013; round 3, the review: 1.2014-1.2018). Type: U.
Covers: lex/lex_app/reflex/look.py (tokens, colours, the accent override), lex/lex_app/reflex/theme.py
(lex_theme_css, component rules), lex/lex_app/reflex/design.py (lex_head_components, brand_spec),
docs_site/docs_site/theme.py (the docs frame's accent), docs_site/content/make-it-your-app/look.md.
Run: python -m lex pytest lex/test_project/tests/init/test_1iv_ui_theme_look.py -v
"""

from __future__ import annotations

import os
import re
import unittest
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import pytest

pytestmark = pytest.mark.init

_ROOT = Path(__file__).resolve().parents[4]

#: The reference design's tokens (the explainer's <style> block), light and dark.
REFERENCE = {
    "light": {"bg": "#f6f7f9", "panel": "#ffffff", "ink": "#18202b", "muted": "#5b6675", "line": "#dde2e9",
              "soft": "#eef1f5", "accent": "#2f5bd3", "accent-ink": "#ffffff", "ok": "#1f7a4d", "ok-bg": "#e3f4eb",
              "warn": "#9a5b00", "warn-bg": "#fdf1dc", "bad": "#b42318", "bad-bg": "#fde8e6", "info-bg": "#e8eefc"},
    "dark": {"bg": "#11151b", "panel": "#181e26", "ink": "#e7ebf0", "muted": "#9aa5b4", "line": "#2a323d",
             "soft": "#1f262f", "accent": "#7d9cf0", "accent-ink": "#0d1320", "ok": "#5fcf98", "ok-bg": "#16352a",
             "warn": "#f0b35a", "warn-bg": "#3a2c14", "bad": "#f2887d", "bad-bg": "#3d1c19", "info-bg": "#1c2640"},
}

#: Teal and green accents a page must not show: RFDS's brand-derived cyan and lex-app's LEX teal family.
TEALS = ("#14b4b4", "#0d9e9e", "#4fd1d1", "#25afcc", "#0b7f7f", "#0a6b6b", "#e6f6f6", "#86e3e3", "#12343a",
         "#e0f7f7", "teal")

_NO_ACCENT = {"LEX_UI_ACCENT": "", "LEX_UI_ACCENT_DARK": ""}


def _css() -> str:
    from lex.lex_app.reflex.theme import lex_theme_css

    return lex_theme_css()


def _mode_block(css: str, mode: str) -> dict[str, str]:
    from lex.lex_app.reflex.theme import SELECTORS

    start = css.index(SELECTORS[mode] + " {")
    body = css[start:css.index("}", start)]
    return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", body))


def _rule(css: str, selector_part: str) -> str:
    """The body of the first rule whose selector contains ``selector_part`` -- or, written ``"... {"``, ends with it."""
    ending = selector_part[:-1].strip() if selector_part.endswith("{") else None
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", css, flags=re.S)):
        if (selector.strip().endswith(ending)) if ending else (selector_part in selector):
            return body
    raise AssertionError(f"no rule for {selector_part!r}")


def _hex_in_code(path: Path) -> list[str]:
    """Hex colours in a module's string values, its docstrings aside (they may name the colours they explain)."""
    import ast

    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                  if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and node.body
                  and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
    return [hit for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings
            for hit in re.findall(r"#[0-9a-fA-F]{6}\b", node.value)]


class TestCluster01iv_Tokens(TestCase):
    """1.2000-1.2001: the reference's tokens, in one place, in both modes."""

    # -- 1.2000 --------------------------------------------------------
    def test_2000_the_stylesheet_carries_the_reference_tokens_light_and_dark(self) -> None:
        """
        Scenario 1.2000: every page's stylesheet holds the reference design's colours, per mode.
        Given: no project accent set.
        When:  the stylesheet every page carries is generated.
        Then:  the light block's canvas, panels, text, lines, soft band, accent, statuses and their tints are the
               reference's light values and the dark block's the reference's dark values (not the light ones);
               the look's tokens are exposed as --lex-* variables in both; and the token module is the one place a
               colour is written (the theme module, the embedded stylesheet and lex.ui's parts type none).
        """
        from lex.lex_app.reflex import look

        with patch.dict(os.environ, _NO_ACCENT):
            css = _css()
        for mode, ref in REFERENCE.items():
            block = _mode_block(css, mode)
            wanted = {"--rfds-color-bg-canvas": "bg", "--rfds-color-surface-panel": "panel",
                      "--rfds-color-text-default": "ink", "--rfds-color-text-muted": "muted",
                      "--rfds-color-border-default": "line", "--rfds-color-bg-subtle": "soft",
                      "--rfds-color-accent-solid": "accent", "--rfds-color-accent-on-solid": "accent-ink",
                      "--rfds-color-text-link": "accent", "--rfds-color-focus-ring": "accent",
                      "--rfds-color-selection-bg": "info-bg", "--rfds-color-status-success-fg": "ok",
                      "--rfds-color-status-success-bg": "ok-bg", "--rfds-color-status-warning-fg": "warn",
                      "--rfds-color-status-warning-bg": "warn-bg", "--rfds-color-status-danger-fg": "bad",
                      "--rfds-color-status-danger-bg": "bad-bg", "--rfds-color-status-info-bg": "info-bg",
                      "--rfds-component-table-header-bg": "soft"}
            for variable, token in wanted.items():
                self.assertEqual(block[variable].lower(), ref[token], f"{mode}: {variable} is not the reference's {token}")
            for token, value in ref.items():
                self.assertEqual(block[f"--lex-{token}"].lower(), value, f"{mode}: --lex-{token}")
        self.assertEqual({k: v for k, v in look.LIGHT.items() if k in REFERENCE["light"]}, REFERENCE["light"])
        self.assertEqual({k: v for k, v in look.DARK.items() if k in REFERENCE["dark"]}, REFERENCE["dark"])

        written = {str(path): _hex_in_code(path) for path in [_ROOT / "lex/lex_app/reflex/theme.py",
                                                               *sorted((_ROOT / "lex/lex_app/reflex/ui/pages").glob("*.py"))]}
        written["lex_rfds.css"] = re.findall(r"#[0-9a-fA-F]{6}\b",
                                             (_ROOT / "lex/lex_app/reflex/_js/lex_rfds.css").read_text(encoding="utf-8"))
        self.assertEqual({p: found for p, found in written.items() if found}, {},
                         "a colour is written outside the look's token module")

    # -- 1.2001 --------------------------------------------------------
    def test_2001_no_teal_accent_anywhere_lex_ui_draws(self) -> None:
        """
        Scenario 1.2001: the accent is the reference's blue everywhere; no teal or green accent is left.
        Given: the stylesheet, RFDS's brand, and the docs site's frame around lex.ui's demos.
        When:  they are generated.
        Then:  no teal value (lex-app's LEX teal family, RFDS's brand-derived cyan) appears in the stylesheet or the
               embedded layout; the ticks, the selected rows' tint, the current page, the focus ring, links, the
               primary button, a chosen chip and progress read the accent (or its tint); the brand handed to RFDS
               is the accent; the docs frame's link, accent and pill are the same blue and its success tone the
               look's green, not teal.
        """
        from lex.lex_app.reflex._js import HERE
        from lex.lex_app.reflex.design import brand_spec

        with patch.dict(os.environ, _NO_ACCENT):
            css = _css().lower()
            brand = brand_spec().primary.lower()
        css += (HERE / "lex_rfds.css").read_text(encoding="utf-8").lower()
        for teal in TEALS:
            self.assertNotIn(teal, css, f"{teal} is still drawn")
        self.assertEqual(brand, REFERENCE["light"]["accent"])
        with patch.dict(os.environ, _NO_ACCENT):
            rules = _css()
        light = _mode_block(rules, "light")
        for variable in ("--rfds-color-accent-indicator", "--rfds-color-selection-bar", "--rfds-color-focus-ring",
                         "--indigo-9", "--indigo-indicator", "--indigo-track"):
            self.assertEqual(light[variable].lower(), REFERENCE["light"]["accent"], variable)
        self.assertIn("var(--lex-accent)", _rule(rules, '.rt-BaseCheckboxRoot:is([data-state="checked"]'))
        self.assertIn("var(--lex-info-bg)", _rule(rules, 'tr[data-selected="true"]'))
        self.assertIn("var(--lex-accent)", _rule(rules, '.rfds-chip[aria-pressed="true"]'))
        self.assertIn("var(--lex-accent)", _rule(rules, ".rt-ProgressIndicator"))
        self.assertIn("var(--lex-accent)", _rule(rules, ".rfds-button.rt-Button.rt-variant-solid"))

        docs = (_ROOT / "docs_site/docs_site/theme.py").read_text(encoding="utf-8").lower()
        for teal in TEALS[:-1]:
            self.assertNotIn(teal, docs, f"the docs frame still draws {teal}")
        self.assertIn('"accent": "#2f5bd3"', docs)


class TestCluster01iv_Type(TestCase):
    """1.2002: the fonts and the type scale."""

    # -- 1.2002 --------------------------------------------------------
    def test_2002_inter_and_plex_mono_are_declared_and_loaded_at_the_references_sizes(self) -> None:
        """
        Scenario 1.2002: Inter for text, IBM Plex Mono for code, at the reference's sizes.
        Given: a page's head as lex-app builds it.
        When:  the head components are built.
        Then:  Inter (400/500/600/700) and IBM Plex Mono are loaded through lex-app's existing font mechanism
               (Google Fonts, as lex-app loads Inter); the sans and mono families of RFDS and Radix are Inter and
               IBM Plex Mono; body text is 15px with 1.55 line height; numbers in tables, facts and key figures
               are tabular; table headers are 0.75rem semibold.
        """
        from lex.lex_app.reflex.design import lex_head_components
        from lex.lex_app.reflex.theme import INTER_STYLESHEET

        self.assertTrue(INTER_STYLESHEET.startswith("https://fonts.googleapis.com/css2?"))
        for family in ("family=Inter:wght@400;500;600;700", "family=IBM+Plex+Mono"):
            self.assertIn(family, INTER_STYLESHEET)
        rendered = " ".join(str(h.render()) for h in lex_head_components()).replace("&amp;", "&")
        self.assertIn(INTER_STYLESHEET, rendered, "the fonts' stylesheet is linked in every page's head")
        block = _mode_block(_css(), "light")
        self.assertTrue(block["--rfds-font-family-sans"].startswith('"Inter"'))
        self.assertTrue(block["--rfds-font-family-mono"].startswith('"IBM Plex Mono"'))
        self.assertEqual(block["--default-font-family"], block["--rfds-font-family-sans"])
        self.assertEqual((block["--lex-font-size"], block["--lex-line-height"]), ("15px", "1.55"))
        rules = _css()
        self.assertIn("--rfds-text-body-md: 400 var(--lex-font-size)/var(--lex-line-height)", rules)
        self.assertIn("font-variant-numeric: tabular-nums", _rule(rules, ".rfds-kpi-tile-value, td)"))
        header = _rule(rules, "th.rt-TableColumnHeaderCell")
        self.assertIn("font-size: var(--lex-font-caption)", header)
        self.assertIn("font-weight: 600", header)
        self.assertEqual(_mode_block(rules, "light")["--lex-font-caption"], "0.75rem")


class TestCluster01iv_Parts(TestCase):
    """1.2003-1.2004: the parts drawn as the reference draws them."""

    # -- 1.2003 --------------------------------------------------------
    def test_2003_frame_cards_buttons_inputs_tables_and_badges_take_the_references_shapes(self) -> None:
        """
        Scenario 1.2003: the frame and the everyday parts have the reference's shapes and colours.
        Given: the generated stylesheet.
        When:  the rules for the frame, cards, buttons, inputs, tables and badges are read.
        Then:  the header is white with a line; the navigation a soft band with muted items and a white, semibold
               pill for the current page (no dark band, no bar); cards and tiles a 1px line and 10px corners
               without elevation; buttons 7px corners, 11px inner space, 0.84rem medium, the primary the accent
               and the others white with a line, a greyed one at 45% opacity; inputs a line, 7px corners; tables a
               line and 8px corners, the header soft, group rows soft and semibold, a date column's cells aligned
               as its header; badges and chips round.
        """
        rules = _css()
        light = _mode_block(rules, "light")
        self.assertEqual(light["--rfds-color-chrome-bg"].lower(), REFERENCE["light"]["panel"])
        self.assertIn("var(--lex-soft)", _rule(rules, ".rfds-side-nav {"))
        current = _rule(rules, '.rfds-side-nav-link[aria-current="page"] {')
        for part in ("background-color: var(--lex-panel)", "color: var(--lex-ink)", "font-weight: 600", "box-shadow: none"):
            self.assertIn(part, current)
        self.assertIn("color: var(--lex-muted)", _rule(rules, ".rfds-side-nav .rfds-side-nav-link {"))
        card = _rule(rules, ":is(.rfds-card, .rfds-kpi-tile).rt-Card")
        self.assertIn("0 0 0 1px var(--lex-line)", card)
        self.assertIn("border-radius: var(--lex-r-card)", card)
        button = _rule(rules, ".rfds-button.rt-Button {")
        for part in ("border-radius: var(--lex-r-control)", "font-weight: 500", "padding-inline: 11px",
                     "font-size: var(--lex-font-small)"):
            self.assertIn(part, button)
        self.assertIn("inset 0 0 0 1px var(--lex-line)", _rule(rules, ".rt-variant-soft, .rt-variant-surface, .rt-variant-outline) {"))
        self.assertIn("opacity: 0.45", _rule(rules, '.rfds-button.rt-Button:is(:disabled, [aria-disabled="true"]) {'))
        field = _rule(rules, ":is(.rt-TextFieldRoot, .rt-TextAreaRoot, .rt-SelectTrigger) {")
        self.assertIn("border-radius: var(--lex-r-control)", field)
        self.assertIn("inset 0 0 0 1px var(--lex-line)", field)
        table = _rule(rules, ".rfds-data-table-table.rt-TableRoot {")
        self.assertIn("border-radius: var(--lex-r-table)", table)
        self.assertIn("background-color: var(--lex-soft); font-weight: 600", _rule(rules, ".rfds-group-row > td"))
        self.assertIn("text-align: start", _rule(rules, "td.rfds-cell-date {"),
                      "a date column's cells follow its header (RFDS heads it from the start)")
        self.assertIn("var(--lex-r-pill)", _rule(rules, ".rfds-chip {"))
        from lex.lex_app.reflex import look

        self.assertEqual((look.SHAPE["panel"], look.SHAPE["card"], look.SHAPE["control"], look.SHAPE["table"],
                          look.SHAPE["message"], look.SHAPE["pill"]), ("12px", "10px", "7px", "8px", "8px", "999px"))

    # -- 1.2004 --------------------------------------------------------
    def test_2004_notices_steps_switches_progress_dialogs_and_toasts_take_the_references_look(self) -> None:
        """
        Scenario 1.2004: what tells the person something reads in its tone, in the reference's shapes.
        Given: the generated stylesheet.
        When:  the rules for notices, badges, steps, the next bar, switches, progress, facts, dialogs and toasts
               are read.
        Then:  a notice and a badge are the tone's words on its tint (info: the accent on its tint); steps are
               boxes with a line, done in the ok colour, the current one in the accent, locked ones muted
               (1.2014); the next bar is a line above its sentence and button, no band; a switch is 28x16, the accent when on, the
               line's grey when off; progress a 6px soft track filled by the accent; a fact's label sits small and
               muted above its value; a dialog has 12px corners and a soft shadow; a toast the tone's tint.
        """
        rules = _css()
        for tone, (fg, bg) in {"info": ("accent", "info-bg"), "success": ("ok", "ok-bg"),
                               "warning": ("warn", "warn-bg"), "danger": ("bad", "bad-bg")}.items():
            for part in (f'.rfds-inline-message[data-rfds-tone="{tone}"]', f'.rfds-lozenge[data-rfds-tone="{tone}"]'):
                body = _rule(rules, part)
                self.assertIn(f"background: var(--lex-{bg})", body, part)
                self.assertIn(f"color: var(--lex-{fg})", body, part)
        self.assertIn("border: 1px solid var(--lex-line)", _rule(rules, ".rfds-stepper-step {"))
        self.assertIn("color: var(--lex-ok)", _rule(rules, '.rfds-stepper-step[data-rfds-status="complete"] {'))
        self.assertIn("border-color: var(--lex-accent)", _rule(rules, '.rfds-stepper-step[data-rfds-status="current"] {'))
        self.assertIn("color: var(--lex-muted)", _rule(rules, '.rfds-stepper-step[data-rfds-status="locked"] {'))
        bar = _rule(rules, ".rfds-form-actions[data-lex-next-bar] {")
        self.assertIn("border-block-start: 1px solid var(--lex-line)", bar)
        self.assertIn("box-shadow: none", bar)
        switch = _rule(rules, ".rt-SwitchRoot {")
        self.assertIn("--switch-height: 16px", switch)
        self.assertIn("--switch-width: 28px", switch)
        self.assertIn("var(--lex-accent)", _rule(rules, '.rt-SwitchRoot[data-state="checked"]::before'))
        self.assertIn("var(--lex-line)", _rule(rules, ".rt-SwitchRoot::before {"))
        self.assertIn("--progress-height: 6px", _rule(rules, ".rt-ProgressRoot {"))
        self.assertIn("flex-direction: column", _rule(rules, "[data-lex-fact] .rfds-kv-item"))
        self.assertIn("color: var(--lex-muted)", _rule(rules, "[data-lex-fact] .rfds-kv-label"))
        dialog = _rule(rules, ".rt-DialogContent, html:root:root .rt-AlertDialogContent {")
        self.assertIn("border-radius: var(--lex-r-panel)", dialog)
        self.assertIn("var(--lex-shadow-dialog)", dialog)
        self.assertIn("background: var(--lex-ok-bg); color: var(--lex-ok)", _rule(rules, '[data-sonner-toast][data-type="success"]'))


class TestCluster01iv_Override(TestCase):
    """1.2005: a project's accent."""

    # -- 1.2005 --------------------------------------------------------
    def test_2005_a_project_changes_the_accent_with_lex_ui_accent_and_nothing_else(self) -> None:
        """
        Scenario 1.2005: ``LEX_UI_ACCENT`` (and ``LEX_UI_ACCENT_DARK``) change the accent, and only it.
        Given: a project that sets ``LEX_UI_ACCENT=#7a3ed6`` (and in a second run also ``LEX_UI_ACCENT_DARK``).
        When:  the stylesheet and RFDS's brand are built.
        Then:  the accent, its hover and its tint (selected rows, the info notice) follow the project's colour (the
               dark mode the dark one when given, else one worked out from it: 1.2015), the brand handed to RFDS is
               it, and every other colour stays the reference's; a value that is no #rrggbb colour is refused with
               the way to write it.
        """
        from lex.lex_app.reflex.design import brand_spec

        with patch.dict(os.environ, {"LEX_UI_ACCENT": "#7A3ED6", "LEX_UI_ACCENT_DARK": ""}):
            css = _css()
            brand = brand_spec().primary.lower()
        light, dark = _mode_block(css, "light"), _mode_block(css, "dark")
        self.assertEqual(light["--rfds-color-accent-solid"], "#7a3ed6")
        self.assertNotEqual(dark["--rfds-color-accent-solid"], REFERENCE["dark"]["accent"], "the dark accent follows it")
        self.assertEqual(brand, "#7a3ed6")
        self.assertIn("#7a3ed6", light["--rfds-color-selection-bg"])
        self.assertIn("#7a3ed6", light["--rfds-color-accent-solid-hover"])
        self.assertEqual(light["--rfds-color-bg-canvas"], REFERENCE["light"]["bg"])
        self.assertEqual(dark["--rfds-color-status-success-fg"], REFERENCE["dark"]["ok"])
        self.assertNotIn(REFERENCE["light"]["accent"], css)

        with patch.dict(os.environ, {"LEX_UI_ACCENT": "#7a3ed6", "LEX_UI_ACCENT_DARK": "#b79cf5"}):
            dark = _mode_block(_css(), "dark")
        self.assertEqual(dark["--rfds-color-accent-solid"], "#b79cf5")

        with patch.dict(os.environ, {"LEX_UI_ACCENT": "purple"}):
            with self.assertRaisesRegex(ValueError, r"LEX_UI_ACCENT='purple'.*#rrggbb"):
                _css()


class TestCluster01iv_Docs(TestCase):
    """1.2006: the look and its tokens are documented."""

    # -- 1.2006 --------------------------------------------------------
    def test_2006_the_look_page_documents_the_tokens_dark_mode_and_the_accent_override(self) -> None:
        """
        Scenario 1.2006: "Your app's look" says what the look is and how a project changes its accent.
        Given: the docs site's page make-it-your-app/look.md.
        When:  it is read.
        Then:  it names the token module, lists every reference token with its light and dark value, the fonts and
               the shapes, says how dark mode follows lex-app, and shows LEX_UI_ACCENT / LEX_UI_ACCENT_DARK; it no
               longer describes the navy header and side navigation.
        """
        from lex.lex_app.reflex import look

        page = (_ROOT / "docs_site/content/make-it-your-app/look.md").read_text(encoding="utf-8")
        self.assertIn("lex/lex_app/reflex/look.py", page)
        for mode in ("light", "dark"):
            for token, value in REFERENCE[mode].items():
                self.assertIn(f"`{token}`", page)
                self.assertIn(value, page.lower(), f"{mode} {token}")
        for words in ("Inter", "IBM Plex Mono", "15px", "LEX_UI_ACCENT", "LEX_UI_ACCENT_DARK", "dark"):
            self.assertIn(words, page)
        for name, value in look.SHAPE.items():
            if name in ("panel", "card", "control", "table", "pill"):
                self.assertIn(value, page, name)
        self.assertNotIn("navy", page.lower())


# -- round 2 (1.2007-1.2013): the remaining differences from the reference ----------------------------------------
_STATE: list = []


def _calls_state():
    """A grouped table's state for 1.2007, 1.2009 and 1.2010 (made-up calls), made once."""
    if not _STATE:
        from lex import ui

        class TeeCalls(ui.State):
            @ui.rows
            def calls(self):
                return [{"id": 1, "investor": "North Pension Trust", "folder": "Q4", "state": "Waiting", "kind": "Call",
                         "amount": 250000},
                        {"id": 2, "investor": "Cedar Holdings", "folder": "Q3", "state": "Overdue", "kind": "Fee",
                         "amount": 45000}]

            @ui.action
            def remind(self, keys):
                return None

            @ui.action
            def remind_group(self, group):
                return None

            @ui.action
            def open_one(self, key):
                return None

        _STATE.append(TeeCalls)
    return _STATE[0]


def _built_table(**options) -> str:
    from lex import ui
    from lex.lex_app.reflex.ui.pages.parts import Build

    state = _calls_state()
    table = ui.table(state.calls, columns=["investor", ui.column("kind", kind="tag"),
                                           ui.column("state", kind="status", tones={"Waiting": "warning"})],
                     **options)
    component = table.build(Build(page="calls", route="/tee-calls", caption="Calls"))
    return str(component) + "\n".join(component._get_all_hooks())


def _node(expression: str) -> str:
    import shutil
    import subprocess

    if shutil.which("node") is None:
        raise unittest.SkipTest("node is needed to run the browser's expression")
    done = subprocess.run(["node", "-e", f"const r_rx_state_ = {{}}; console.log(JSON.stringify({expression}));"],
                          capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise AssertionError(f"the browser's expression threw: {done.stderr.strip().splitlines()[-1:]}")
    return done.stdout.strip()


class TestCluster01iv_Round2Tables(TestCase):
    """1.2007, 1.2010: a grouped table's statuses in the narrow view; the selection toolbar."""

    # -- 1.2007 --------------------------------------------------------
    def test_2007_a_status_word_the_row_does_not_carry_draws_nothing_instead_of_throwing(self) -> None:
        """
        Scenario 1.2007: a grouped table with a status and a tag column, drawn narrow (a phone).
        Given: a status column (the narrow view draws every row as a card -- its group rows too, which carry no
               status, so the row's value is undefined there).
        When:  the browser works out the word's tone and whether there is a word, for a row without the field.
        Then:  it gets "neutral" and "no word" -- it never calls toLowerCase on undefined ("Cannot read properties of
               undefined (reading 'toLowerCase')", which took the whole page down at 390px); every toLowerCase the
               table draws reads a value made text first; and the narrow view draws a group row as the group's own
               card, not a card of dashes (its heading card: 1.2017).
        """
        text = _built_table(group_by="folder")
        lowered = re.findall(r"(.{0,40})\.toLowerCase\(\)", text)
        self.assertTrue(lowered, "the status column looks its word's tone up in the browser")
        for before in lowered:
            self.assertTrue(before.endswith('?? "")'), f"toLowerCase on a value that may be missing: {before!r}")

        import reflex as rx

        from lex.lex_app.reflex.ui.pages import vocab

        missing = rx.Var(_js_expr='r_rx_state_?.["state"]', _var_type=str)
        self.assertEqual(_node(str(vocab.meant_in_browser(missing))), '"neutral"')
        self.assertEqual(_node(str(vocab.present_in_browser(missing))), "false")
        waiting = rx.Var(_js_expr='"Waiting"', _var_type=str)
        self.assertEqual(_node(str(vocab.meant_in_browser(waiting))), '"warning"')
        self.assertEqual(_node(str(vocab.present_in_browser(waiting))), "true")

        # The narrow view draws a group row as the group's own card (1.2017), never RFDS's card of dashes.
        self.assertIn('"data-lex-group-card"', re.sub(r"\s+", "", text))

    # -- 1.2010 --------------------------------------------------------
    def test_2010_the_selection_toolbar_reads_n_selected_clear_and_its_first_action_is_primary(self) -> None:
        """
        Scenario 1.2010: a table whose rows are ticked.
        Given: select="many" and two actions on the ticked rows.
        When:  the table is built.
        Then:  the toolbar says "{count} selected · Clear" -- Clear a link-like button named "Clear selection" for a
               screen reader -- and the first action on the ticked rows is the primary (blue) button, the second a
               plain one; the look draws the count semibold and Clear in the accent.
        """
        from lex import ui

        state = _calls_state()
        text = _built_table(select="many", actions=[ui.button("Remind", state.remind, needs="many"),
                                                    ui.button("Open", state.open_one, needs="one")])
        flat = re.sub(r"\s+", "", text)
        self.assertIn("Clear selection", text, "Clear keeps its full name for a screen reader")
        for marker in ('"data-lex-selected":"clear"', '"data-lex-selected":"dot"'):
            self.assertIn(marker, flat)
        intents = re.findall(r'"data-rfds-intent":"(\w+)"', flat)
        self.assertEqual(intents.count("primary"), 1, f"one primary action on the ticked rows: {intents}")
        self.assertLess(flat.index("Remind"), flat.index("Open"))
        rules = _css()
        self.assertIn("font-weight: 600", _rule(rules, '[data-lex-selected="count"]'))
        self.assertIn("color: var(--lex-accent)", _rule(rules, '[data-lex-selected="clear"]'))


class TestCluster01iv_Round2Footers(TestCase):
    """1.2008-1.2009: a dialog's and a form's buttons; a value refused in place."""

    # -- 1.2008 --------------------------------------------------------
    def test_2008_cancel_and_the_other_buttons_come_first_the_primary_last_on_the_right(self) -> None:
        """
        Scenario 1.2008: every footer lex.ui draws -- a dialog's, an ask's, a confirmation's, a review's, a results
        dialog's, a form's and a step's fields.
        Given: lex.ui's page modules.
        When:  a footer is drawn.
        Then:  it goes through forms.footer, which puts the other buttons (Cancel, Back, a form's own) first and the
               primary last, marked as a dialog's or a form's footer; no page module calls RFDS's form_actions
               directly (the next bar aside); a dialog's footer sits on the right and a form's primary at the right
               end, as the reference draws them.
        """
        import rfds

        from lex.lex_app.reflex.ui.pages import forms

        drawn = re.sub(r"\s+", "", str(forms.footer(rfds.button("Save", type="submit", intent="primary"),
                                                    rfds.button("Cancel"), dialog=True)))
        self.assertLess(drawn.index("Cancel"), drawn.index("Save"))
        self.assertIn('"data-lex-footer":"dialog"', drawn)
        self.assertIn('"data-lex-footer":"form"', re.sub(r"\s+", "", str(forms.footer(rfds.button("Send")))))
        pages = _ROOT / "lex/lex_app/reflex/ui/pages"
        direct = {path.name: len(re.findall(r"\bform_actions\(", path.read_text(encoding="utf-8")))
                  for path in pages.glob("*.py")}
        self.assertEqual({name: n for name, n in direct.items() if n and name not in ("forms.py", "steps.py")}, {})
        self.assertEqual(direct["forms.py"], 1, "forms.footer is the one place a footer is drawn")
        for module, calls in (("dialogs.py", 3), ("jobparts.py", 2)):
            self.assertGreaterEqual(len(re.findall(r"\bfooter\(", (pages / module).read_text(encoding="utf-8"))),
                                    calls, module)
        rules = _css()
        self.assertIn("justify-content: flex-end", _rule(rules, '.rfds-form-actions[data-lex-footer="dialog"]'))
        self.assertIn("margin-inline-start: auto", _rule(rules, '[data-lex-footer="form"] > :last-child'))

    # -- 1.2009 --------------------------------------------------------
    def test_2009_a_value_refused_in_a_form_or_dialog_is_red_a_refused_press_stays_amber(self) -> None:
        """
        Scenario 1.2009: a refusal shown where the person can put it right, and one that ends a press.
        Given: a handler's last refusal in a form or a dialog.
        When:  it is drawn.
        Then:  it is RFDS's danger message (red, "alert"), never the warning; look.md says the rule: red for a value
               refused inside a form or a dialog, amber for a refused press (a toast, a page).
        """
        from lex.lex_app.reflex.ui.pages import forms

        drawn = str(forms._refusal(_calls_state().remind))
        self.assertIn('"danger"', drawn)
        self.assertNotIn('"warning"', drawn)
        page = re.sub(r"\s+", " ", (_ROOT / "docs_site/content/make-it-your-app/look.md").read_text(encoding="utf-8"))
        self.assertIn("refused inside a form or a dialog", page)
        self.assertIn("amber", page)


class TestCluster01iv_Round2Chrome(TestCase):
    """1.2011-1.2013: the navigation's entries, a toast's close, the dark danger button."""

    # -- 1.2011 --------------------------------------------------------
    def test_2011_a_navigation_entry_shows_an_icon_only_when_its_page_gives_one(self) -> None:
        """
        Scenario 1.2011: the frame's navigation, at full width and as wide as a laptop's.
        Given: pages declared with and without icon=.
        When:  the navigation is drawn.
        Then:  an entry without an icon shows no letter in its place while its words show; between 768 and 1279px
               the navigation stays open with its words instead of RFDS's rail of letters; only a rail the person
               collapsed keeps them.
        """
        rules = _css()
        self.assertIn("display: none",
                      _rule(rules, '.rfds-side-nav:not([data-rfds-collapsed="true"]) .rfds-side-nav-initial'))
        medium = rules[rules.index("@media (min-width: 768px) and (max-width: 1279px)"):][:900]
        self.assertIn("inline-size: var(--rfds-size-shell-nav-expanded)", medium)
        self.assertIn("clip-path: none", medium)

    # -- 1.2012 --------------------------------------------------------
    def test_2012_a_toasts_close_sits_on_the_right_inside_it(self) -> None:
        """
        Scenario 1.2012: a long-lived toast with its close.
        Given: RFDS's toasts (sonner), whose close is a circle at the top-left corner.
        When:  the look's rules are read.
        Then:  the close is a plain x in the toast's colour, on the right inside it, and the toast leaves room for it.
        """
        rules = _css()
        close = _rule(rules, "[data-sonner-toast] [data-close-button]")
        for part in ("left: auto", "right: 8px", "background: transparent", "border: 0", "color: inherit"):
            self.assertIn(part, close)
        self.assertIn("padding-inline-end", _rule(rules, "[data-sonner-toast]:has([data-close-button])"))

    # -- 1.2013 --------------------------------------------------------
    def test_2013_a_danger_buttons_words_read_at_4_5_to_1_in_both_modes(self) -> None:
        """
        Scenario 1.2013: the danger button, light and dark.
        Given: the look's colours.
        When:  the danger button's words are drawn on its colour.
        Then:  their contrast is at least 4.5:1 in both modes (dark mode: dark words on the light red), and the rule
               draws them in that colour.
        """
        from lex.lex_app.reflex import look

        def luminance(colour: str) -> float:
            channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
            return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

        for mode in ("light", "dark"):
            c = look.COLOURS[mode]
            high, low = sorted((luminance(c["bad"]), luminance(c["on-bad"])), reverse=True)
            self.assertGreaterEqual((high + 0.05) / (low + 0.05), 4.5, mode)
        self.assertIn("color: var(--lex-on-bad)", _rule(_css(), '.rt-variant-solid:is([data-accent-color="red"]'))


# -- round 3 (1.2014-1.2018): the review's findings (review-T: T-1, T-2, m-1, m-2, m-3) -------------------------------
class TestCluster01iv_Round3Contrast(TestCase):
    """1.2014-1.2016: a locked step's words, a project's accent in both modes, an input's focus."""

    # -- 1.2014 --------------------------------------------------------
    def test_2014_a_locked_steps_words_read_at_4_5_to_1_with_its_lock(self) -> None:
        """
        Scenario 1.2014: a locked step (review T-1).
        Given: the look's colours, light and dark.
        When:  a locked step is drawn.
        Then:  its words are the muted colour at full strength -- no opacity fading them under 4.5:1 (it stays
               pressable, to say why it is locked) -- reading at 4.5:1 or more on the panel in both modes, and its lock
               is drawn in that colour.
        """
        from lex.lex_app.reflex import look

        rules = _css()
        locked = _rule(rules, '.rfds-stepper-step[data-rfds-status="locked"] {')
        self.assertIn("color: var(--lex-muted)", locked)
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", rules, flags=re.S)):
            if 'data-rfds-status="locked"' in selector:
                self.assertNotIn("opacity", body, selector)
        self.assertIn(".rfds-stepper-marker", rules[rules.index('[data-rfds-status="locked"] :is('):][:200])
        for mode in ("light", "dark"):
            c = look.COLOURS[mode]
            self.assertGreaterEqual(look.contrast(c["muted"], c["panel"]), 4.5, mode)

    # -- 1.2015 --------------------------------------------------------
    def test_2015_a_project_accent_reads_at_4_5_to_1_in_both_modes_or_the_log_says_so(self) -> None:
        """
        Scenario 1.2015: a project's accent (review T-2).
        Given: LEX_UI_ACCENT=#7a3ed6 alone; then a very light accent (#c9dcff); then a too-dark LEX_UI_ACCENT_DARK.
        When:  the stylesheet is built.
        Then:  for #7a3ed6 the dark accent is worked out (lightened until 4.5:1 on the dark panel and canvas) and every
               button's words are white or ink, whichever reads at 4.5:1, in both modes -- nothing is logged; a light
               accent gets ink words and is used as given, with one warning naming LEX_UI_ACCENT and its ratio, and the
               stylesheet is still built; a too-dark LEX_UI_ACCENT_DARK is named the same way; look.md says exactly
               this.
        """
        from lex.lex_app.reflex import look

        look._WARNED.clear()
        with patch.dict(os.environ, {"LEX_UI_ACCENT": "#7a3ed6", "LEX_UI_ACCENT_DARK": ""}):
            with self.assertNoLogs("lex.ui.look", level="WARNING"):
                css = _css()
                modes = {mode: look.colours(mode) for mode in ("light", "dark")}
        self.assertNotEqual(modes["dark"]["accent"], "#7a3ed6")
        for mode, c in modes.items():
            self.assertGreaterEqual(look.contrast(c["accent"], c["panel"]), 4.5, mode)
            self.assertGreaterEqual(look.contrast(c["accent"], c["bg"]), 4.5, mode)
            self.assertIn(c["accent-ink"], (look.LIGHT["accent-ink"], look.LIGHT["ink"]))
            self.assertGreaterEqual(look.contrast(c["accent-ink"], c["accent"]), 4.5, mode)
            block = _mode_block(css, mode)
            self.assertEqual((block["--rfds-color-accent-solid"], block["--rfds-color-accent-on-solid"]),
                             (c["accent"], c["accent-ink"]), mode)

        look._WARNED.clear()
        with patch.dict(os.environ, {"LEX_UI_ACCENT": "#c9dcff", "LEX_UI_ACCENT_DARK": ""}):
            with self.assertLogs("lex.ui.look", level="WARNING") as said:
                css = _css()
            light = look.colours("light")
        self.assertEqual(light["accent"], "#c9dcff", "used as given")
        self.assertEqual(light["accent-ink"], look.LIGHT["ink"], "ink reads better on a light accent")
        warned = [line for line in said.output if "LEX_UI_ACCENT=#c9dcff" in line]
        self.assertEqual(len(warned), 1, said.output)
        self.assertRegex(warned[0], r"reads at 1\.\d\d:1 on the light panel; text needs 4\.5:1")
        self.assertIn("--rfds-color-accent-solid: #c9dcff;", css)

        look._WARNED.clear()
        with patch.dict(os.environ, {"LEX_UI_ACCENT": "#7a3ed6", "LEX_UI_ACCENT_DARK": "#2f2a6e"}):
            with self.assertLogs("lex.ui.look", level="WARNING") as said:
                _css()
        self.assertTrue(any("LEX_UI_ACCENT_DARK=#2f2a6e" in line and "on the dark panel" in line
                            for line in said.output), said.output)
        look._WARNED.clear()

        page = re.sub(r"\s+", " ", (_ROOT / "docs_site/content/make-it-your-app/look.md").read_text(encoding="utf-8"))
        for words in ("Without `LEX_UI_ACCENT_DARK`", "until it reads at 4.5:1 on the dark panel",
                      "white or the look's ink, whichever reads better", "one warning to its log when it starts",
                      "The app still starts"):
            self.assertIn(words, page)

    # -- 1.2016 --------------------------------------------------------
    def test_2016_an_inputs_focus_is_a_2px_accent_outline_at_3_to_1(self) -> None:
        """
        Scenario 1.2016: a focused field (review m-1).
        Given: a text field, a text area and a choice.
        When:  one has the focus.
        Then:  a 2px outline in the accent shows it, as a button's focus does, and the accent reads at 3:1 or more
               against the panel in both modes (the old ring was the accent's tint, 1.16:1).
        """
        from lex.lex_app.reflex import look

        focus = _rule(_css(), ".rt-SelectTrigger:focus-visible {")
        self.assertIn("outline: 2px solid var(--lex-accent)", focus)
        self.assertNotIn("info-bg", focus)
        for mode in ("light", "dark"):
            c = look.COLOURS[mode]
            self.assertGreaterEqual(look.contrast(c["accent"], c["panel"]), 3, mode)


class TestCluster01iv_Round3Narrow(TestCase):
    """1.2017-1.2018: a grouped table on a phone; where the fonts come from."""

    # -- 1.2017 --------------------------------------------------------
    def test_2017_a_group_is_a_heading_card_in_the_narrow_view_with_its_toggle_cells_and_actions(self) -> None:
        """
        Scenario 1.2017: a grouped table drawn as cards (a phone; review m-2).
        Given: group_by=, group_cells= (a sum), group_tick=True and a group action.
        When:  the table is built.
        Then:  the narrow view draws each group row as a heading card -- its tick, its toggle with the group's name and
               count (so a closed group can be opened), its action and its own cell -- and "Show N more" as a card of
               its own; no rule hides a group row's card any more.
        """
        from lex import ui
        from lex.lex_app.reflex._js import HERE
        from lex.lex_app.reflex.ui.pages.parts import Build

        state = _calls_state()
        table = ui.table(state.calls, columns=["investor", ui.column("amount", kind="number"),
                                               ui.column("state", kind="status")],
                         group_by="folder", group_cells={"amount": "sum"}, select="many", group_tick=True,
                         group_actions=[ui.button("Remind the group", state.remind_group)])
        component = table.build(Build(page="calls", route="/tee-calls-grouped", caption="Calls"))
        text = re.sub(r"\s+", "", str(component) + "\n".join(component._get_all_hooks()))
        cards = text[text.index("rfds-dt-cards"):]
        for marker, why in (('"data-lex-group-card"', "the heading card"),
                            ('"data-lex-group-toggle"', "its toggle"),
                            ('"data-lex-group-tick"', "its tick"),
                            ('"data-lex-group-cell"', "its own cell"),
                            ("Remindthegroup", "its action"),
                            ('"data-lex-group-more-card"', "Show N more")):
            with self.subTest(why=why):
                self.assertIn(marker, cards)
        embedded = (HERE / "lex_rfds.css").read_text(encoding="utf-8")
        self.assertNotRegex(embedded, r"__group__[^{}]*\{[^}]*display:\s*none")

    # -- 1.2018 --------------------------------------------------------
    def test_2018_look_md_says_where_the_fonts_come_from_and_how_to_self_host(self) -> None:
        """
        Scenario 1.2018: the fonts' origin (review m-3, documented only).
        Given: "Your app's look".
        When:  it is read.
        Then:  it says the fonts load from Google Fonts and how a deployment that must not contact Google serves them
               itself.
        """
        page = re.sub(r"\s+", " ", (_ROOT / "docs_site/content/make-it-your-app/look.md").read_text(encoding="utf-8"))
        self.assertIn("loaded from Google Fonts (fonts.googleapis.com)", page)
        self.assertIn("Self-hosting is not a setting yet", page)
        self.assertIn("@font-face", page)
