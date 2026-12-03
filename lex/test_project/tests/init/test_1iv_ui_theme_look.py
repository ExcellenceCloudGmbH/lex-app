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

Cluster 1iv -- scenarios 1.2000-1.2006. Type: U.
Covers: lex/lex_app/reflex/look.py (tokens, colours, the accent override), lex/lex_app/reflex/theme.py
(lex_theme_css, component rules), lex/lex_app/reflex/design.py (lex_head_components, brand_spec),
docs_site/docs_site/theme.py (the docs frame's accent), docs_site/content/make-it-your-app/look.md.
Run: python -m lex pytest lex/test_project/tests/init/test_1iv_ui_theme_look.py -v
"""

from __future__ import annotations

import os
import re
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
               boxes with a line, done in the ok colour, the current one in the accent, locked ones faint; the next
               bar is a line above its sentence and button, no band; a switch is 28x16, the accent when on, the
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
        self.assertIn("opacity: 0.7", _rule(rules, '.rfds-stepper-step[data-rfds-status="locked"] {'))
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
        Then:  the accent, its hover and its tint (selected rows, the info notice) follow the project's colour in
               both modes (the dark mode the dark one when given), the brand handed to RFDS is it, and every other
               colour stays the reference's; a value that is no #rrggbb colour is refused with the way to write it.
        """
        from lex.lex_app.reflex.design import brand_spec

        with patch.dict(os.environ, {"LEX_UI_ACCENT": "#7A3ED6", "LEX_UI_ACCENT_DARK": ""}):
            css = _css()
            brand = brand_spec().primary.lower()
        light, dark = _mode_block(css, "light"), _mode_block(css, "dark")
        self.assertEqual((light["--rfds-color-accent-solid"], dark["--rfds-color-accent-solid"]), ("#7a3ed6", "#7a3ed6"))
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
