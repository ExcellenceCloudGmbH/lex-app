"""The look for Reflex dashboards: RFDS's components in lex.ui's look, generated from its tokens.

Intent: a Reflex dashboard is part of lex-app -- opened from its Analytics tab, framed beside its
own screens -- so it has to look like one product, not like RFDS's stock theme. Every colour, the
type, the radii and the chrome come from one token module, for the light and the dark mode. Since
batch T (decision 73) that module is lex.ui's look (``lex/lex_app/reflex/look.py``): a light
canvas, white panels, one blue accent, a white header and a light navigation band with a white
pill; before it, decision E13 dressed RFDS in lex-app's navy-and-teal tokens. Pages open in light
mode, as lex-app does, and never follow the operating system. A regression is a dashboard that
reads as another product -- RFDS's slate canvas and indigo-cyan accent, a different font -- which is
what the first cut shipped, because RFDS's brand sheet outranked the overrides.

Cluster 1bz -- scenarios 1.740-1.744 (moved to the new look by batch T; 1iv covers the look's parts). Type: U.
Covers: lex/lex_app/reflex/theme.py, lex/lex_app/reflex/look.py, lex/lex_app/reflex/design.py
(lex_head_components, brand_spec), lex/lex_app/reflex/config.py (default_color_mode),
lex/lex_app/reflex/_js/lex_rfds.css.
Run: python -m lex pytest lex/test_project/tests/init/test_1bz_reflex_lex_look.py -v
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import pytest

from lex.lex_app.reflex import look, theme

pytestmark = pytest.mark.init

_DECLARATION = re.compile(r"(--[\w-]+)\s*:\s*([^;]+);")


def _blocks(css: str) -> dict[str, dict[str, str]]:
    """``selector -> {variable: value}`` for each top-level rule of ``css`` (no nesting needed here)."""
    out: dict[str, dict[str, str]] = {}
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        out.setdefault(" ".join(selector.split()), {}).update(dict(_DECLARATION.findall(body)))
    return out


def _hex_literals_in_code(path: Path) -> list[str]:
    """Hex colours in the module's string values (its docstrings may name colours they explain)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                  if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and node.body
                  and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
    return [hit for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings
            for hit in re.findall(r"#[0-9a-fA-F]{3,8}\b", node.value)]


def _rfds_css() -> str:
    import rfds

    return (Path(rfds.__file__).parent / "styles" / "generated" / "rfds.css").read_text(encoding="utf-8")


class TestCluster01bz_Tokens(TestCase):
    """1.740: every value is the look's token, in both modes."""

    # -- 1.740 ---------------------------------------------------------
    def test_1_740_every_colour_type_and_radius_is_a_look_token(self) -> None:
        """
        Scenario 1.740: the dashboards' design is the look's tokens, light and dark.
        Given: the look's tokens (lex/lex_app/reflex/look.py).
        When:  the theme's variables are built for each mode.
        Then:  the canvas, surfaces, text, lines, accent, statuses, chrome, table header, font
               and radii are the tokens' values for that mode; the theme module types no colour
               itself; and a changed token changes the stylesheet with no other edit.
        """
        for mode in theme.MODES:
            c = look.COLOURS[mode]
            v = theme.rfds_variables(mode)
            expected = {
                "--rfds-color-bg-canvas": c["bg"],
                "--rfds-color-surface-panel": c["panel"],
                "--rfds-color-text-default": c["ink"],
                "--rfds-color-text-muted": c["muted"],
                "--rfds-color-text-link": c["accent"],
                "--rfds-color-border-default": c["line"],
                "--rfds-color-accent-solid": c["accent"],
                "--rfds-color-focus-ring": c["accent"],
                "--rfds-color-status-danger-fg": c["bad"],
                "--rfds-color-status-success-bg": c["ok-bg"],
                "--rfds-color-chrome-bg": c["panel"],
                "--rfds-color-chrome-fg": c["ink"],
                "--rfds-component-table-header-bg": c["soft"],
                "--rfds-font-family-sans": look.TYPE["sans"],
                "--rfds-radius-lg": look.SHAPE["table"],
            }
            for name, value in expected.items():
                self.assertEqual(v[name], value, f"{mode}: {name} is not the look's token")
            self.assertEqual(theme.lex_variables(mode)["--lex-r-card"], look.SHAPE["card"])
        self.assertNotEqual(theme.rfds_variables("light")["--rfds-color-bg-canvas"],
                            theme.rfds_variables("dark")["--rfds-color-bg-canvas"], "each mode has its own canvas")
        self.assertIn("Inter", theme.rfds_variables("light")["--rfds-font-family-sans"])

        self.assertEqual(_hex_literals_in_code(Path(theme.__file__)), [], "colours come from the tokens only")

        with patch.dict(look.LIGHT, {"bg": "#abcdef"}):
            self.assertIn("--rfds-color-bg-canvas: #abcdef;", theme.lex_theme_css())


class TestCluster01bz_Precedence(TestCase):
    """1.741: the stylesheet wins over RFDS's own, wherever RFDS sets a variable."""

    # -- 1.741 ---------------------------------------------------------
    def test_1_741_lex_values_outrank_rfds_and_reach_every_radix_element(self) -> None:
        """
        Scenario 1.741: the look's values apply over RFDS's, in either load order.
        Given: RFDS's stylesheet (``:root`` / ``.light`` / ``.dark``), its brand sheet
               (``:root:root``), and its re-declaration of the accent variables on every Radix
               theme element.
        When:  the stylesheet is generated.
        Then:  each mode's block starts at ``html:root:root`` (outranking ``:root:root``) and also
               covers regions forced into that mode; every variable RFDS re-declares on Radix
               elements that the theme gives a value of its own is forwarded there from a
               per-mode copy, and every other one RFDS derives from an accent step this theme sets -- so an RFDS release that re-declares one more
               fails here instead of quietly showing its own colour.
        """
        css = theme.lex_theme_css()
        blocks = _blocks(css)
        light = blocks[theme.SELECTORS["light"]]
        dark = blocks[theme.SELECTORS["dark"]]
        for selector in (theme.SELECTORS["light"], theme.SELECTORS["dark"]):
            for part in selector.split(","):
                self.assertTrue(part.strip().startswith("html:root:root"), part)
        self.assertIn("html:root:root .dark", theme.SELECTORS["dark"], "a forced-dark region gets dark values")
        self.assertIn("html:root:root .light", theme.SELECTORS["light"])
        self.assertLess(css.index(theme.SELECTORS["light"]), css.index(theme.SELECTORS["dark"]),
                        "dark comes last, so the dark html wins over its own light root rule")

        forwarding = blocks['html:root:root :is(.radix-themes, [data-accent-color="indigo"])']
        for name in theme.REDECLARED:
            forward = "--lex-v-" + name[len("--rfds-color-"):]
            self.assertEqual(forwarding[name], f"var({forward})")
            self.assertEqual(light[forward], light[name], f"light {forward}")
            self.assertEqual(dark[forward], dark[name], f"dark {forward}")

        match = re.search(r"\.radix-themes, \[data-accent-color\]:where\([^)]*\)\) \{([^}]*)\}", _rfds_css())
        self.assertIsNotNone(match, "RFDS's accent re-declaration block was not found")
        scale_steps = {name.replace("--indigo-", "--accent-") for name in theme.accent_scale("light")
                       if name.startswith("--indigo-")}
        scale_steps.add("--accent-contrast")  # set as --indigo-contrast
        ours = theme.rfds_variables("light")
        for name, value in _DECLARATION.findall(match.group(1)):
            if name in ours:  # a value of our own: RFDS's re-declaration would hide it unless forwarded
                self.assertIn(name, theme.REDECLARED, f"RFDS re-declares {name}; forward the look's value")
                continue
            used = re.findall(r"var\((--[\w-]+)\)", value)
            self.assertTrue(used and all(u in scale_steps for u in used),
                            f"RFDS re-declares {name}: {value} -- forward it or set the step it reads")


class TestCluster01bz_Accent(TestCase):
    """1.742: the accent is the look's accent itself."""

    # -- 1.742 ---------------------------------------------------------
    def test_1_742_the_accent_scale_is_the_look_accent_not_rfds_adjusted_brand(self) -> None:
        """
        Scenario 1.742: RFDS's accent reads the look's accent, not its gate-adjusted version.
        Given: RFDS's brand sheet, which rebuilds Radix's indigo scale from the brand colour and
               nudges it to pass its contrast gates.
        When:  the accent scale is built for each mode.
        Then:  the solid is the mode's accent exactly, its hover the accent's hover, the accent
               text the accent, text on a solid the accent's ink, and Radix's page, panel and
               surface backgrounds the tokens' canvas and panel; the brand passed to RFDS is
               the light accent.
        """
        from lex.lex_app.reflex.design import brand_spec

        for mode in theme.MODES:
            c = look.COLOURS[mode]
            scale = theme.accent_scale(mode)
            self.assertEqual((scale["--indigo-9"], scale["--indigo-10"], scale["--indigo-11"]),
                             (c["accent"], c["accent-hover"], c["accent"]), mode)
            self.assertEqual(scale["--indigo-contrast"], c["accent-ink"], mode)
            self.assertEqual((scale["--color-background"], scale["--color-panel-solid"], scale["--color-surface"]),
                             (c["bg"], c["panel"], c["panel"]), mode)
            self.assertIn(c["accent"], scale["--indigo-a3"], f"{mode}: the selection wash is the accent's tint")
        self.assertEqual(brand_spec().primary.lower(), look.LIGHT["accent"])
        self.assertEqual(theme.mode_variables("light")["--indigo-9"], look.LIGHT["accent"], "the scale is in the mode block")


class TestCluster01bz_Components(TestCase):
    """1.743: the chrome, cards and buttons of the look."""

    # -- 1.743 ---------------------------------------------------------
    def test_1_743_header_navigation_cards_and_buttons_are_the_looks(self) -> None:
        """
        Scenario 1.743: the rules variables cannot express draw the look's parts.
        Given: the look's header, side navigation, cards and buttons.
        When:  the component rules are generated.
        Then:  the header is the panel colour with a line under it and no RFDS stripe; the side
               navigation the soft band with muted items, its current page a white pill in ink,
               semibold, without RFDS's bar; cards and key-figure tiles bordered with a 1px line,
               without elevation; buttons 7 px, medium weight, never uppercase, never lifting on
               hover; the primary button the accent with its ink; focus the accent, and the page
               title no outline.
        """
        rules = theme.component_rules()
        self.assertRegex(rules, r"\.rfds-header \{ background: var\(--lex-panel\);[^}]*inset 0 -1px 0 var\(--lex-line\)")
        self.assertRegex(rules, r"\.rfds-side-nav \{ background: var\(--lex-soft\);")
        self.assertRegex(rules, r'\.rfds-side-nav-link\[aria-current="page"\] \{\s*background-color: var\(--lex-panel\);'
                                r'[^}]*color: var\(--lex-ink\);[^}]*font-weight: 600;[^}]*box-shadow: none;')
        self.assertIn("--base-card-surface-box-shadow: 0 0 0 1px var(--lex-line);", rules)
        self.assertIn("border-radius: var(--lex-r-card);", rules)
        self.assertRegex(rules, r"\.rfds-button\.rt-Button \{ border-radius: var\(--lex-r-control\); font-weight: 500; "
                                r"text-transform: none;[^}]*transform: none;")
        self.assertNotIn("translateY(-1px)", rules)
        self.assertRegex(rules, r"\.rt-variant-solid \{\s*background: var\(--lex-accent\); color: var\(--lex-accent-ink\);")
        self.assertRegex(rules, r":focus-visible \{\s*outline: 2px solid var\(--lex-accent\);")
        self.assertIn(":is(.rfds-page-title, #rfds-page-title):focus-visible { outline: none; }", rules)

        light, dark = theme.lex_variables("light"), theme.lex_variables("dark")
        self.assertEqual((light["--lex-panel"], light["--lex-accent"]), (look.LIGHT["panel"], look.LIGHT["accent"]))
        self.assertEqual((dark["--lex-panel"], dark["--lex-accent"]), (look.DARK["panel"], look.DARK["accent"]))
        self.assertEqual((light["--lex-r-card"], light["--lex-r-control"]), ("10px", "7px"))
        self.assertEqual(theme.rfds_variables("light")["--rfds-color-chrome-stripe"], "transparent")


class TestCluster01bz_Pages(TestCase):
    """1.744: every page carries the look and opens light."""

    # -- 1.744 ---------------------------------------------------------
    def test_1_744_pages_load_the_fonts_and_the_theme_and_open_in_light_mode(self) -> None:
        """
        Scenario 1.744: the look is on every page, and the mode is lex-app's.
        Given: a project's Reflex config and app built by lex-app.
        When:  the config is read and the head components are built.
        Then:  pages open in light mode (not the operating system's); the head loads Inter (and
               IBM Plex Mono) from Google Fonts and inlines the generated theme followed by the
               embedded layout; the embedded layout file carries no colours of its own.
        """
        from lex.lex_app.reflex.config import lex_config
        from lex.lex_app.reflex.design import lex_head_components

        self.assertEqual(lex_config().default_color_mode, "light")

        heads = lex_head_components()
        rendered = [str(h.render()) for h in heads]
        self.assertTrue(any(theme.INTER_STYLESHEET in r for r in rendered), "the fonts are loaded")
        self.assertIn("family=Inter", theme.INTER_STYLESHEET)
        style = heads[-1]
        css = "".join(str(child.render()) for child in style.children)
        self.assertIn("--rfds-color-bg-canvas", css)
        self.assertIn(".lex-embedded .rfds-shell-body", css)
        self.assertLess(css.index("--rfds-color-bg-canvas"), css.index(".lex-embedded"))

        from lex.lex_app.reflex._js import HERE

        embedded = (HERE / "lex_rfds.css").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b", embedded), [], "colours live in the theme only")
