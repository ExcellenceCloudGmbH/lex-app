"""Cluster: design system — the vendored LEX -> RFDS / Reflex bridge (`LEX-1886`).

Verifies that `lex_rfds_theme.py` and `rfds-bridge.css` stay structurally symmetric across light
and dark modes, agree with canonical `lex_tokens.TOKENS`, and build valid `BrandSpec` kwargs when
`rfds` is installed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys
import types

import pytest

from lex.lex_app import design_system
from lex.lex_app.design_system import lex_rfds_theme, lex_tokens

pytestmark = pytest.mark.design_system


def test_brand_constants_match_lex_tokens() -> None:
    light = lex_tokens.TOKENS["light"]
    assert lex_rfds_theme.LEX_BRAND_PRIMARY == light["color"]["navy"]["700"] == "#283C50"
    assert lex_rfds_theme.LEX_BRAND_SECONDARY == light["color"]["teal"]["500"] == "#14B4B4"
    assert lex_rfds_theme.LEX_HEADER_GRADIENT == light["gradient"]["header"]
    assert lex_rfds_theme.LEX_CTA_GRADIENT == light["gradient"]["cta"]


def test_rfds_css_vars_symmetric_and_synced_with_tokens() -> None:
    assert set(lex_rfds_theme.RFDS_CSS_VARS) == {"light", "dark"}
    light_vars = lex_rfds_theme.RFDS_CSS_VARS["light"]
    dark_vars = lex_rfds_theme.RFDS_CSS_VARS["dark"]
    assert set(light_vars) == set(dark_vars)
    assert light_vars["--rfds-color-bg-canvas"] == lex_tokens.TOKENS["light"]["color"]["bg"]["canvas"]
    assert dark_vars["--rfds-color-bg-canvas"] == lex_tokens.TOKENS["dark"]["color"]["bg"]["canvas"]
    assert light_vars["--rfds-color-chrome-fg-muted"] == lex_tokens.TOKENS["light"]["sidenav"]["dim"]


def test_ag_grid_theme_params_symmetric() -> None:
    assert set(lex_rfds_theme.AG_GRID_THEME_PARAMS) == {"light", "dark"}
    assert set(lex_rfds_theme.AG_GRID_THEME_PARAMS["light"]) == set(
        lex_rfds_theme.AG_GRID_THEME_PARAMS["dark"]
    )
    assert lex_rfds_theme.AG_GRID_THEME_PARAMS["light"]["accentColor"] == "#14B4B4"
    assert lex_rfds_theme.AG_GRID_THEME_PARAMS["dark"]["accentColor"] == "#14B4B4"


def test_rfds_bridge_css_matches_vendored_stylesheet() -> None:
    css_path = Path(design_system.__file__).resolve().parent / "rfds-bridge.css"
    assert css_path.is_file()
    css_text = css_path.read_text(encoding="utf-8")
    assert css_text == lex_rfds_theme.RFDS_BRIDGE_CSS
    assert "@layer lex.tokens" in css_text
    assert "--rfds-palette-brand-chrome: #283C50;" in css_text


def test_lex_brand_spec_and_plugin_kwargs(monkeypatch: pytest.MonkeyPatch) -> None:
    @dataclass
    class FakeBrandSpec:
        primary: str
        secondary: str
        collision_policy: str = "neutralize"

    fake_rfds = types.ModuleType("rfds")
    fake_plugin = types.ModuleType("rfds.plugin")
    fake_plugin.BrandSpec = FakeBrandSpec  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "rfds", fake_rfds)
    monkeypatch.setitem(sys.modules, "rfds.plugin", fake_plugin)

    spec = lex_rfds_theme.lex_brand_spec()
    assert spec == FakeBrandSpec(
        primary="#283C50", secondary="#14B4B4", collision_policy="neutralize"
    )
    kwargs = lex_rfds_theme.lex_rfds_plugin_kwargs(include_ag_grid=True)
    assert kwargs["brand"] == spec
    assert kwargs["include_ag_grid"] is True
