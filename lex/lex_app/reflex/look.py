"""lex.ui's look: the one place its colours, type and shapes are written (batch T, decision 73).

A quiet, light product look: a near-white canvas, white panels with a thin line, ink text, one blue accent for
what marks, selects or leads (the primary button, a tick, the current step, a link, the focus ring), and soft
tinted words for statuses and notices. The side navigation is a light band whose current page is a white pill;
there is no dark chrome and no teal anywhere. The dark mode is the same look on a dark canvas.

:mod:`lex.lex_app.reflex.theme` turns these tokens into RFDS's (and Radix's) CSS variables and the few rules a
variable cannot express; no other module writes a colour. The names follow the design's own:

========== =====================================================================================
``bg``     the page's canvas
``panel``  cards, tables, dialogs, the header
``ink``    text
``muted``  secondary text: labels, hints, the navigation's items, table headers
``line``   borders and row separators
``soft``   the navigation band, table headers, group rows, tracks, neutral badges
``accent`` the primary button, ticks, the current step, links, focus, progress
``accent-ink``  text on the accent
``ok`` / ``warn`` / ``bad``  a status's words, with ``*-bg`` its tint
``info-bg``  the accent's tint: an info notice, a selected row, the accent's soft badge
``on-bad``  text on a danger button (dark text in dark mode: 4.5:1 at least); ``thumb`` a switch's knob
========== =====================================================================================

A project changes the accent with ``LEX_UI_ACCENT`` (the light mode's, a ``#rrggbb`` colour) and
``LEX_UI_ACCENT_DARK`` (the dark mode's; without it the light one is used): the accent's tint and hover then
follow from it. Everything else is the design's and stays.
"""

from __future__ import annotations

import os
import re

#: The light mode's colours (the design's own values).
LIGHT: dict[str, str] = {
    "bg": "#f6f7f9", "panel": "#ffffff", "ink": "#18202b", "muted": "#5b6675", "line": "#dde2e9", "soft": "#eef1f5",
    "accent": "#2f5bd3", "accent-ink": "#ffffff", "accent-hover": "#2649b0",
    "ok": "#1f7a4d", "ok-bg": "#e3f4eb", "warn": "#9a5b00", "warn-bg": "#fdf1dc",
    "bad": "#b42318", "bad-bg": "#fde8e6", "on-bad": "#ffffff", "info-bg": "#e8eefc", "thumb": "#ffffff",
}

#: The dark mode's colours.
DARK: dict[str, str] = {
    "bg": "#11151b", "panel": "#181e26", "ink": "#e7ebf0", "muted": "#9aa5b4", "line": "#2a323d", "soft": "#1f262f",
    "accent": "#7d9cf0", "accent-ink": "#0d1320", "accent-hover": "#9bb3f4",
    "ok": "#5fcf98", "ok-bg": "#16352a", "warn": "#f0b35a", "warn-bg": "#3a2c14",
    "bad": "#f2887d", "bad-bg": "#3d1c19", "on-bad": "#11151b", "info-bg": "#1c2640", "thumb": "#ffffff",
}

COLOURS: dict[str, dict[str, str]] = {"light": LIGHT, "dark": DARK}

#: Type: Inter for text (400/500/600/700) at 15px with 1.55 line height, IBM Plex Mono for code; numbers tabular.
TYPE: dict[str, str] = {
    "sans": '"Inter", system-ui, -apple-system, "Segoe UI", sans-serif',
    "mono": '"IBM Plex Mono", ui-monospace, Menlo, monospace',
    "size": "15px",
    "line-height": "1.55",
    "small": "0.84rem",      # buttons, inputs, notices
    "caption": "0.75rem",    # table headers, labels, badges
    "cell": "0.82rem",       # table cells
}

#: Shapes: panels and dialogs 12px, cards and tiles 10px, tables and notices 8px, buttons and inputs 7px,
#: badges and chips round.
SHAPE: dict[str, str] = {
    "panel": "12px", "card": "10px", "table": "8px", "message": "8px", "control": "7px", "nav": "6px",
    "tick": "3px", "pill": "999px",
}

#: Shadows: a dialog lifted off the page, a toast a little.
SHADOW: dict[str, str] = {"dialog": "0 12px 32px rgba(0, 0, 0, 0.12)", "toast": "0 6px 18px rgba(0, 0, 0, 0.08)"}

#: The fonts' stylesheet: Inter and IBM Plex Mono, the weights the look uses.
FONTS_STYLESHEET = ("https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700"
                    "&family=IBM+Plex+Mono:wght@400;500&display=swap")

_HEX = re.compile(r"#[0-9a-fA-F]{6}")


def _accent_from_env(name: str) -> str | None:
    value = (os.getenv(name) or "").strip()
    if not value:
        return None
    if not _HEX.fullmatch(value):
        raise ValueError(f"{name}={value!r}: write the accent as a #rrggbb colour, e.g. {name}=#7a3ed6")
    return value.lower()


def colours(mode: str) -> dict[str, str]:
    """The colours of ``mode`` (``"light"`` or ``"dark"``), with a project's accent (``LEX_UI_ACCENT``) applied."""
    out = dict(COLOURS[mode])
    light = _accent_from_env("LEX_UI_ACCENT")
    accent = (_accent_from_env("LEX_UI_ACCENT_DARK") or light) if mode == "dark" else light
    if accent:
        mix = "black" if mode == "light" else "white"
        out.update({
            "accent": accent,
            "accent-hover": f"color-mix(in srgb, {accent} 82%, {mix})",
            "info-bg": f"color-mix(in srgb, {accent} {12 if mode == 'light' else 22}%, {out['panel']})",
        })
    return out


__all__ = ["COLOURS", "DARK", "FONTS_STYLESHEET", "LIGHT", "SHADOW", "SHAPE", "TYPE", "colours"]
