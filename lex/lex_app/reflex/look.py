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
``stripe``  every second row of zebra rows (``ui.field_rows(zebra=True)``): apart from the canvas and the panel; the ink
            and the muted words read at 4.5:1 on it (light 13.3 and 4.7:1, dark 13.4 and 6.4:1); against the canvas and the panel
            1.16 and 1.24:1 light, 1.15 and 1.05:1 dark
``on-bad``  text on a danger button (dark text in dark mode: 4.5:1 at least); ``thumb`` a switch's knob
========== =====================================================================================

A project changes the accent with ``LEX_UI_ACCENT`` (the light mode's, a ``#rrggbb`` colour) and, optionally,
``LEX_UI_ACCENT_DARK`` (the dark mode's). Without the dark one, the dark accent is worked out from the light one:
lightened in steps until it reads at 4.5:1 on the dark panel. In each mode the words on the accent (a primary
button's) are white or ink, whichever reads better; the tint and hover follow from the accent. A colour a project
names that cannot read at 4.5:1 as text (on its mode's panel) is used as given, with one warning in the log when the
app starts, naming the setting and its ratio. Everything else is the design's and stays.
"""

from __future__ import annotations

import logging
import os
import re

#: The light mode's colours (the design's own values).
LIGHT: dict[str, str] = {
    "bg": "#f6f7f9", "panel": "#ffffff", "ink": "#18202b", "muted": "#5b6675", "line": "#dde2e9", "soft": "#eef1f5",
    "accent": "#2f5bd3", "accent-ink": "#ffffff", "accent-hover": "#2649b0",
    "ok": "#1f7a4d", "ok-bg": "#e3f4eb", "warn": "#9a5b00", "warn-bg": "#fdf1dc",
    "bad": "#b42318", "bad-bg": "#fde8e6", "on-bad": "#ffffff", "info-bg": "#e8eefc", "thumb": "#ffffff",
    "stripe": "#e5e7eb",
}

#: The dark mode's colours.
DARK: dict[str, str] = {
    "bg": "#11151b", "panel": "#181e26", "ink": "#e7ebf0", "muted": "#9aa5b4", "line": "#2a323d", "soft": "#1f262f",
    "accent": "#7d9cf0", "accent-ink": "#0d1320", "accent-hover": "#9bb3f4",
    "ok": "#5fcf98", "ok-bg": "#16352a", "warn": "#f0b35a", "warn-bg": "#3a2c14",
    "bad": "#f2887d", "bad-bg": "#3d1c19", "on-bad": "#11151b", "info-bg": "#1c2640", "thumb": "#ffffff",
    "stripe": "#1c222b",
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

#: A link's underline (its cue besides the colour): at rest thin, a little off the words and quiet -- the link's own
#: colour at ``rest`` strength -- so a table of links reads calmly; on hover and focus the full colour, thicker. In a
#: table the link's colour beside the other cells' ink is under 3:1, so the underline is the cue: ``rest`` is the
#: lowest strength at which it reads at 3:1 (WCAG 1.4.11) on the panel, the soft band and a ticked row's tint
#: (``info-bg``) in both modes (72%: 3.36, 3.12 and 3.07:1 light, 3.93, 3.69 and 3.65:1 dark; review P, P-1).
LINK: dict[str, str] = {"line": "1px", "strong": "2px", "offset": "0.22em", "rest": "72%"}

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


#: The contrast text needs (WCAG AA, normal text): a link, the accent's words, a primary button's words.
TEXT_CONTRAST = 4.5

_log = logging.getLogger("lex.ui.look")
_WARNED: set[tuple[str, str, str]] = set()


def luminance(colour: str) -> float:
    """WCAG's relative luminance of a ``#rrggbb`` colour."""
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(one: str, other: str) -> float:
    """WCAG's contrast ratio of two ``#rrggbb`` colours (1 to 21)."""
    high, low = sorted((luminance(one), luminance(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _towards_white(colour: str, share: float) -> str:
    channels = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(c + (255 - c) * share):02x}" for c in channels)


def dark_accent_from(light: str) -> str:
    """The dark mode's accent worked out from the light one: lightened in steps of 5% towards white until it reads
    at 4.5:1 on the dark panel and canvas, as links and the accent's words need, and a primary button's words (white
    or ink, :func:`ink_on`) read at 4.5:1 on it."""
    for step in range(21):
        candidate = _towards_white(light, step / 20)
        if (min(contrast(candidate, DARK["panel"]), contrast(candidate, DARK["bg"])) >= TEXT_CONTRAST
                and contrast(ink_on(candidate), candidate) >= TEXT_CONTRAST):
            return candidate
    return "#ffffff"


def ink_on(accent: str) -> str:
    """The words on the accent (a primary button's): white or ink, whichever reads better."""
    white, ink = LIGHT["accent-ink"], LIGHT["ink"]
    return white if contrast(white, accent) >= contrast(ink, accent) else ink


def _warn_once(setting: str, colour: str, what: str, ratio: float) -> None:
    """One warning per setting, colour and finding for the process: when the app starts, not on every page."""
    if (setting, colour, what) in _WARNED:
        return
    _WARNED.add((setting, colour, what))
    _log.warning("%s=%s reads at %.2f:1 %s; text needs %.1f:1. lex.ui uses it as given.",
                 setting, colour, ratio, what, TEXT_CONTRAST)


def colours(mode: str) -> dict[str, str]:
    """The colours of ``mode`` (``"light"`` or ``"dark"``), with a project's accent (``LEX_UI_ACCENT``,
    ``LEX_UI_ACCENT_DARK``) applied as the module's docstring says."""
    out = dict(COLOURS[mode])
    light = _accent_from_env("LEX_UI_ACCENT")
    if mode == "light":
        accent, setting = light, "LEX_UI_ACCENT"
    else:
        named = _accent_from_env("LEX_UI_ACCENT_DARK")
        if named:
            accent, setting = named, "LEX_UI_ACCENT_DARK"
        else:
            accent, setting = (dark_accent_from(light) if light else None), None
    if accent:
        words = ink_on(accent)
        if setting is not None:
            on_panel = contrast(accent, out["panel"])
            if on_panel < TEXT_CONTRAST:
                _warn_once(setting, accent, f"on the {mode} panel", on_panel)
            if contrast(words, accent) < TEXT_CONTRAST:
                _warn_once(setting, accent, "under a primary button's words", contrast(words, accent))
        mix = "black" if mode == "light" else "white"
        out.update({
            "accent": accent,
            "accent-ink": words,
            "accent-hover": f"color-mix(in srgb, {accent} 82%, {mix})",
            "info-bg": f"color-mix(in srgb, {accent} {12 if mode == 'light' else 22}%, {out['panel']})",
        })
    return out


__all__ = ["COLOURS", "DARK", "FONTS_STYLESHEET", "LIGHT", "LINK", "SHADOW", "SHAPE", "TEXT_CONTRAST", "TYPE", "colours",
           "contrast", "dark_accent_from", "ink_on", "luminance"]
