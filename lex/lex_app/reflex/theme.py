"""lex.ui's look over RFDS: RFDS's components, dressed in the tokens of :mod:`lex.lex_app.reflex.look`.

RFDS draws every component from its own CSS variables -- canvas, panels, text, borders, accents,
statuses, radii, type, the chrome. Left alone they give RFDS's look (a slate canvas, indigo-derived
accents, IBM Plex, a dark chrome band). This module sets every one of those variables from lex.ui's
look tokens (decision 73, which replaced E13's navy-and-teal LEX look), for the light and the dark
mode, and adds the rules a variable cannot express: the light side navigation with its white pill,
the white header, 10 px bordered cards without elevation, 7 px buttons and inputs in the design's
size, bordered tables with a soft header, tinted notices and badges, the stepper's boxes, the next
bar's line, the switch, the dialog and the toast.

Nothing here types a colour: every value is read from :mod:`look` when the app compiles. The
stylesheet is inlined in every page's head (:func:`lex.lex_app.reflex.design.lex_head_components`).
Its selectors start at ``html:root:root`` (specificity 0,2,1), so they outrank RFDS's own ``:root`` /
``.light`` / ``.dark`` rules and its brand sheet's ``:root:root`` (0,2,0) whatever order the sheets
load in.

Two RFDS mechanisms need more than a variable on the page root:

* RFDS derives its accent from Radix's ``indigo`` scale (its brand sheet rewrites that scale from
  the brand colour, nudged to pass its contrast gates). The steps the look depends on are set here
  from the accent itself (:func:`accent_scale`).
* RFDS re-declares the accent, link, focus, selection and panel variables on every Radix theme
  element, from that scale. Those (:data:`REDECLARED`) are forwarded there from a ``--lex-v-*``
  copy set per mode, so a region forced into the other mode still gets that mode's value.
"""

from __future__ import annotations

from typing import Mapping

from lex.lex_app.reflex import look

#: The look's fonts, loaded from Google Fonts as lex-app loads Inter (process-admin-general-client
#: ``src/App.css``): Inter 400-700 and IBM Plex Mono for code.
INTER_STYLESHEET = look.FONTS_STYLESHEET

MODES = ("light", "dark")


def rfds_variables(mode: str) -> dict[str, str]:
    """RFDS's CSS variables for ``mode``, each set from a look token.

    The keys are RFDS's own variable names; the values come from :func:`look.colours`, ``look.TYPE`` and
    ``look.SHAPE``.
    """
    c = look.colours(mode)
    t, r = look.TYPE, look.SHAPE
    return {
        # surfaces
        "--rfds-color-bg-canvas": c["bg"],
        "--rfds-color-surface-panel": c["panel"],
        "--rfds-color-surface-raised": c["panel"],
        "--rfds-color-surface-overlay": c["panel"],
        "--rfds-color-surface-sunken": c["soft"],
        "--rfds-color-bg-subtle": c["soft"],
        "--rfds-color-bg-hover": c["soft"],
        "--rfds-color-bg-pressed": c["info-bg"],
        "--rfds-color-bg-readonly": c["soft"],
        "--rfds-color-bg-skeleton": c["soft"],
        # text and icons
        "--rfds-color-text-default": c["ink"],
        "--rfds-color-text-muted": c["muted"],
        "--rfds-color-text-placeholder": c["muted"],
        "--rfds-color-text-link": c["accent"],
        "--rfds-color-text-link-hover": c["accent-hover"],
        "--rfds-color-icon-default": c["muted"],
        "--rfds-color-icon-muted": c["muted"],
        # lines
        "--rfds-color-border-subtle": c["line"],
        "--rfds-color-border-default": c["line"],
        "--rfds-color-border-control": c["line"],
        "--rfds-color-border-control-hover": c["muted"],
        "--rfds-color-border-strong": c["muted"],
        # accent: one blue for everything that marks, selects or leads
        "--rfds-color-accent-solid": c["accent"],
        "--rfds-color-accent-solid-hover": c["accent-hover"],
        "--rfds-color-accent-indicator": c["accent"],
        "--rfds-color-accent-on-solid": c["accent-ink"],
        "--rfds-color-accent-on-indicator": c["accent-ink"],
        "--rfds-color-accent-fg": c["accent"],
        "--rfds-color-accent-bg": c["info-bg"],
        "--rfds-color-accent-bg-hover": c["info-bg"],
        "--rfds-color-accent-border": c["accent"],
        "--rfds-color-selection-bg": c["info-bg"],
        "--rfds-color-selection-bg-hover": c["info-bg"],
        "--rfds-color-selection-bar": c["accent"],
        "--rfds-color-selection-range-bg": c["info-bg"],
        "--rfds-color-selection-range-border": c["accent"],
        "--rfds-color-focus-ring": c["accent"],
        # the chrome: a white header with a line under it, ink text (no dark band)
        "--rfds-palette-brand-chrome": c["panel"],
        "--rfds-palette-brand-chrome-fg": c["ink"],
        "--rfds-color-chrome-bg": c["panel"],
        "--rfds-color-chrome-fg": c["ink"],
        "--rfds-color-chrome-fg-muted": c["muted"],
        "--rfds-color-chrome-hover": c["soft"],
        "--rfds-color-chrome-selected": c["soft"],
        "--rfds-color-chrome-border": c["line"],
        "--rfds-color-chrome-stripe": "transparent",
        # statuses: the tone's words on the tone's tint
        "--rfds-color-status-danger-fg": c["bad"],
        "--rfds-color-status-danger-bg": c["bad-bg"],
        "--rfds-color-status-danger-border": c["bad-bg"],
        "--rfds-color-status-danger-solid": c["bad"],
        "--rfds-color-status-danger-on-solid": c["on-bad"],
        "--rfds-color-status-warning-fg": c["warn"],
        "--rfds-color-status-warning-bg": c["warn-bg"],
        "--rfds-color-status-warning-border": c["warn-bg"],
        "--rfds-color-status-warning-solid": c["warn"],
        "--rfds-color-status-success-fg": c["ok"],
        "--rfds-color-status-success-bg": c["ok-bg"],
        "--rfds-color-status-success-border": c["ok-bg"],
        "--rfds-color-status-success-solid": c["ok"],
        "--rfds-color-status-info-fg": c["accent"],
        "--rfds-color-status-info-bg": c["info-bg"],
        "--rfds-color-status-info-border": c["info-bg"],
        "--rfds-color-status-info-solid": c["accent"],
        "--rfds-color-status-neutral-fg": c["muted"],
        "--rfds-color-status-neutral-bg": c["soft"],
        "--rfds-color-status-neutral-border": c["soft"],
        # tables
        "--rfds-component-table-header-bg": c["soft"],
        "--rfds-component-table-header-fg": c["muted"],
        "--rfds-component-table-row-separator": c["line"],
        "--rfds-component-table-subtotal-bg": c["soft"],
        "--rfds-component-table-total-bg": c["soft"],
        # charts: RFDS's own categorical palette stays -- it is checked for colour-blind
        # readers and read from a fixed table in the browser, never from these variables.
        "--rfds-color-chart-surface": c["panel"],
        # type and shape
        "--rfds-font-family-sans": t["sans"],
        "--rfds-font-family-mono": t["mono"],
        "--rfds-radius-md": r["control"],
        "--rfds-radius-lg": r["table"],
        "--rfds-radius-xl": r["panel"],
        "--rfds-radius-full": r["pill"],
    }


def accent_scale(mode: str) -> dict[str, str]:
    """The Radix ``indigo`` steps RFDS's accent reads, set from the look's accent for ``mode``.

    Steps 1-7 (backgrounds and borders) keep RFDS's brand-derived tints (the brand is the same accent); the
    solid, its hover, the accent text, the selection washes and the text on a solid are the look's own; Radix's
    page, panel and surface colours and its fonts are the look's too.
    """
    c = look.colours(mode)
    tint = f"color-mix(in srgb, {c['accent']} {{}}%, transparent)"
    return {
        "--indigo-8": c["accent"],
        "--indigo-9": c["accent"],
        "--indigo-10": c["accent-hover"],
        "--indigo-11": c["accent"],
        "--indigo-12": c["ink"],
        "--indigo-a3": tint.format(10),
        "--indigo-a4": tint.format(14),
        "--indigo-a5": tint.format(20),
        "--indigo-a8": tint.format(60),
        "--indigo-a11": c["accent"],
        "--indigo-contrast": c["accent-ink"],
        "--indigo-indicator": c["accent"],
        "--indigo-track": c["accent"],
        "--color-background": c["bg"],
        "--color-panel-solid": c["panel"],
        "--color-surface": c["panel"],
        "--default-font-family": look.TYPE["sans"],
        "--code-font-family": look.TYPE["mono"],
    }


#: RFDS variables RFDS re-declares on each Radix theme element (``.radix-themes`` and every
#: ``[data-accent-color]``) from the accent scale; :func:`lex_theme_css` forwards the look's value
#: to them there.
REDECLARED = (
    "--rfds-color-surface-panel", "--rfds-color-surface-overlay", "--rfds-color-text-link",
    "--rfds-color-text-link-hover", "--rfds-color-focus-ring", "--rfds-color-accent-solid",
    "--rfds-color-accent-solid-hover", "--rfds-color-accent-fg", "--rfds-color-accent-bg",
    "--rfds-color-accent-bg-hover", "--rfds-color-accent-border", "--rfds-color-selection-bg",
    "--rfds-color-selection-bg-hover", "--rfds-color-selection-bar", "--rfds-color-selection-range-bg",
    "--rfds-color-selection-range-border", "--rfds-color-accent-on-solid", "--rfds-color-accent-indicator",
    "--rfds-color-accent-on-indicator",
)


def _forward_name(name: str) -> str:
    return "--lex-v-" + name[len("--rfds-color-"):]


def lex_variables(mode: str) -> dict[str, str]:
    """The look's tokens as ``--lex-*`` variables, for the rules RFDS has no variable for (:func:`component_rules`)."""
    c = look.colours(mode)
    out = {f"--lex-{name}": value for name, value in c.items()}
    out.update({f"--lex-r-{name}": value for name, value in look.SHAPE.items()})
    out.update({f"--lex-shadow-{name}": value for name, value in look.SHADOW.items()})
    out.update({f"--lex-link-{name}": value for name, value in look.LINK.items()})
    out.update({
        "--lex-font-size": look.TYPE["size"], "--lex-line-height": look.TYPE["line-height"],
        "--lex-font-small": look.TYPE["small"], "--lex-font-caption": look.TYPE["caption"],
        "--lex-font-cell": look.TYPE["cell"],
        # the navigation's hover: a step between the band and the pill
        "--lex-nav-hover": f"color-mix(in srgb, {c['ink']} 5%, {c['soft']})",
    })
    return out


def component_rules() -> str:
    """The rules a variable cannot express: the chrome, cards, buttons, inputs, tables, notices, steps, overlays.

    First, RFDS's re-declared variables (:data:`REDECLARED`) take the look's value on every Radix
    theme element that would otherwise derive them from the accent scale.
    """
    forwarded = "\n".join(f"  {name}: var({_forward_name(name)});" for name in REDECLARED)
    return (f'html:root:root :is(.radix-themes, [data-accent-color="indigo"]) {{\n{forwarded}\n}}\n'
            + _RULES.strip())


# Every value is a --lex-* or --rfds-* variable; the comments name the design's part each block draws.
_RULES = """
/* type: Inter at 15px/1.55 for prose, tabular numbers wherever figures stand */
html:root:root body { font-family: var(--rfds-font-family-sans); color: var(--lex-ink); background: var(--lex-bg); }
html:root:root { --rfds-text-body-md: 400 var(--lex-font-size)/var(--lex-line-height) var(--rfds-font-family-sans);
  --rfds-text-body-md-font-size: var(--lex-font-size); --rfds-text-body-md-line-height: var(--lex-line-height); }
html:root:root :is(code, kbd, pre, samp) { font-family: var(--rfds-font-family-mono); }
html:root:root :is(.rfds-num, .rfds-value, .rfds-kv-value, .rfds-kpi-tile-value, td) { font-variant-numeric: tabular-nums; }
html:root:root :is(h1, h2, h3, .rfds-page-title, .rfds-section-title, .rfds-card-title) { color: var(--lex-ink); letter-spacing: -0.01em; }
html:root:root .rfds-page-title { font-weight: 700; }
html:root:root .rfds-section-title { font-size: 1.15rem; line-height: 1.4; font-weight: 600; }

/* the frame: a white header with a line under it, a light navigation band whose current page is a white pill */
html:root:root .rfds-header { background: var(--lex-panel); color: var(--lex-ink); box-shadow: inset 0 -1px 0 var(--lex-line); }
html:root:root .rfds-header .rfds-header-product { font-weight: 700; letter-spacing: -0.01em; }
html:root:root .rfds-side-nav { background: var(--lex-soft); border-inline-end: 1px solid var(--lex-line); padding: 12px 0; }
html:root:root .rfds-side-nav .rfds-side-nav-heading { color: var(--lex-ink); font-weight: 600; padding: 10px 18px 4px; }
html:root:root .rfds-side-nav .rfds-side-nav-link { color: var(--lex-muted); margin: 1px 10px; padding: 0 8px;
  border-radius: var(--lex-r-nav); font-size: var(--lex-font-small); min-block-size: 32px; }
html:root:root .rfds-side-nav .rfds-side-nav-link :is(svg, .rfds-side-nav-initial) { color: var(--lex-muted); }
html:root:root .rfds-side-nav .rfds-side-nav-link:hover { background-color: var(--lex-nav-hover); color: var(--lex-ink); }
html:root:root .rfds-side-nav .rfds-side-nav-link[aria-current="page"] {
  background-color: var(--lex-panel); color: var(--lex-ink); font-weight: 600; box-shadow: none; }
html:root:root .rfds-side-nav .rfds-side-nav-link[aria-current="page"] :is(svg, .rfds-side-nav-initial) { color: var(--lex-ink); }
/* an entry's icon only when its page gives one: no letter in its place while the words show (a rail the person
   collapsed keeps the letters, the only thing it would show); between 768 and 1279px the navigation stays open
   with its words, as at full width, rather than RFDS's rail of letters */
html:root:root .rfds-side-nav:not([data-rfds-collapsed="true"]) .rfds-side-nav-icon:has(> .rfds-side-nav-initial),
html:root:root .rfds-side-nav:not([data-rfds-collapsed="true"]) .rfds-side-nav-initial { display: none; }
@media (min-width: 768px) and (max-width: 1279px) {
  html:root:root .rfds-side-nav:not([data-rfds-collapsed="true"]) { inline-size: var(--rfds-size-shell-nav-expanded); }
  html:root:root .rfds-side-nav:not([data-rfds-collapsed="true"]) :is(.rfds-side-nav-label, .rfds-side-nav-badge, .rfds-side-nav-heading) {
    position: static; inline-size: auto; block-size: auto; overflow: visible; clip-path: none; white-space: normal; }
  html:root:root .rfds-side-nav:not([data-rfds-collapsed="true"]) .rfds-side-nav-link { justify-content: flex-start; padding: 0 8px; }
}
html:root:root .rfds-anchor-nav-link[aria-current] { color: var(--lex-ink); }
html:root:root .rfds-breadcrumbs { color: var(--lex-muted); }
/* a page header with nothing under its title (no status, no facts, no notice showing): no empty band -- a record's
   header slot goes, and a list's table follows its title as closely as a section's table follows its heading */
html:root:root .rfds-page-header-context:has(> .rfds-object-header:empty, > .rfds-object-header > [data-lex-head]:empty) {
  display: none; }
html:root:root .rfds-template-list-report > .rfds-page-header:not(:has(.rfds-page-header-context, .rfds-page-header-subtitle,
  .rfds-page-header-title-row)) + .rfds-list-report-content {
  margin-block-start: calc(var(--rfds-space-4) - var(--rfds-layout-gap-section)); }

/* cards and key-figure tiles: a 1px line, 10px corners, no elevation */
html:root:root :is(.rfds-card, .rfds-kpi-tile).rt-Card {
  --card-border-radius: var(--lex-r-card); border-radius: var(--lex-r-card); background-color: var(--lex-panel);
  --base-card-surface-box-shadow: 0 0 0 1px var(--lex-line);
  --base-card-surface-hover-box-shadow: 0 0 0 1px var(--lex-line);
  --base-card-surface-active-box-shadow: 0 0 0 1px var(--lex-line); box-shadow: none; }
html:root:root .rfds-kpi-tile[data-lex-stat] { border-radius: var(--lex-r-table); }
html:root:root .rfds-kpi-tile[data-lex-stat] .rfds-kpi-tile-value { font-size: 1.15rem; line-height: 1.4; font-weight: 700; }
html:root:root .rfds-kpi-tile[data-lex-stat] .rfds-kpi-tile-label { font-size: 0.72rem; }

/* buttons: 7px corners, 5px/11px, 0.84rem medium; the primary in the accent, the others white with a line */
html:root:root .rfds-button.rt-Button { border-radius: var(--lex-r-control); font-weight: 500; text-transform: none;
  font-size: var(--lex-font-small); padding-inline: 11px; box-shadow: none; transform: none; transition: none; }
html:root:root .rfds-button.rt-Button.rt-variant-solid {
  background: var(--lex-accent); color: var(--lex-accent-ink); box-shadow: inset 0 0 0 1px var(--lex-accent); }
html:root:root .rfds-button.rt-Button.rt-variant-solid:where(:not(:disabled)):hover { background: var(--lex-accent-hover); }
html:root:root .rfds-button.rt-Button.rt-variant-solid:is([data-accent-color="red"], [data-accent-color="tomato"], [data-accent-color="crimson"]) {
  background: var(--lex-bad); color: var(--lex-on-bad); box-shadow: inset 0 0 0 1px var(--lex-bad); }
html:root:root .rfds-button.rt-Button:is(.rt-variant-soft, .rt-variant-surface, .rt-variant-outline) {
  background: var(--lex-panel); color: var(--lex-ink); box-shadow: inset 0 0 0 1px var(--lex-line); }
html:root:root .rfds-button.rt-Button:is(.rt-variant-soft, .rt-variant-surface, .rt-variant-outline):where(:not(:disabled)):hover {
  background: var(--lex-soft); }
html:root:root .rfds-button.rt-Button:is(.rt-variant-soft, .rt-variant-surface, .rt-variant-outline):is([data-accent-color="red"], [data-accent-color="tomato"]) {
  color: var(--lex-bad); }
html:root:root .rfds-button.rt-Button.rt-variant-ghost { color: var(--lex-ink); }
html:root:root .rfds-button.rt-Button.rt-variant-ghost:where(:not(:disabled)):hover { background: var(--lex-soft); }
html:root:root .rfds-button.rt-Button:is(:disabled, [aria-disabled="true"]) { opacity: 0.45; }
html:root:root .rfds-button.rt-Button.rt-variant-solid:is(:disabled, [aria-disabled="true"]) {
  background: var(--lex-accent); color: var(--lex-accent-ink); }
html:root:root .rfds-button.rt-Button:is(.rt-variant-soft, .rt-variant-surface, .rt-variant-outline):is(:disabled, [aria-disabled="true"]) {
  background: var(--lex-panel); color: var(--lex-ink); box-shadow: inset 0 0 0 1px var(--lex-line); }
html:root:root .rfds-icon-button.rt-IconButton { border-radius: var(--lex-r-control); }

/* inputs: a 1px line, 7px corners, white; focus in the accent */
html:root:root :is(.rt-TextFieldRoot, .rt-TextAreaRoot, .rt-SelectTrigger) { border-radius: var(--lex-r-control);
  background-color: var(--lex-panel); box-shadow: inset 0 0 0 1px var(--lex-line); --text-field-focus-color: var(--lex-accent); }
html:root:root :is(.rt-TextFieldRoot, .rt-TextAreaRoot):focus-within,
html:root:root .rt-SelectTrigger:focus-visible { outline: 2px solid var(--lex-accent); outline-offset: 1px;
  box-shadow: inset 0 0 0 1px var(--lex-accent); }
html:root:root :is(.rt-TextFieldInput, .rt-TextAreaInput) { font-size: var(--lex-font-small); }
html:root:root .rfds-upload-zone { border: 1.5px dashed var(--lex-line); border-radius: var(--lex-r-card);
  background: transparent; color: var(--lex-muted); font-size: var(--lex-font-small); }

/* a tick: 16px, 3px corners, a muted 1.5px edge; ticked or half-ticked in the accent */
html:root:root .rt-BaseCheckboxRoot { --checkbox-size: 16px; }
html:root:root .rt-BaseCheckboxRoot::before { border-radius: var(--lex-r-tick); background-color: var(--lex-panel);
  box-shadow: inset 0 0 0 1.5px var(--lex-muted); }
html:root:root .rt-BaseCheckboxRoot:is([data-state="checked"], [data-state="indeterminate"])::before {
  background-color: var(--lex-accent); box-shadow: inset 0 0 0 1.5px var(--lex-accent); }
html:root:root .rt-BaseCheckboxIndicator { color: var(--lex-accent-ink); }

/* a switch: 28x16, the accent when on, the line's grey when off, a white knob */
html:root:root .rt-SwitchRoot { --switch-height: 16px; --switch-width: 28px; --switch-thumb-inset: 2px; }
html:root:root .rt-SwitchRoot::before { background: var(--lex-line); box-shadow: none; border-radius: var(--lex-r-pill); }
html:root:root .rt-SwitchRoot[data-state="checked"]::before { background: var(--lex-accent); }
html:root:root .rt-SwitchThumb { background: var(--lex-thumb); box-shadow: none; border-radius: var(--lex-r-pill); }

/* tables: a 1px line around them, 8px corners; the header soft, muted 0.75rem semibold; group rows soft and
   semibold; a ticked row in the accent's tint; every figure tabular */
html:root:root .rfds-data-table-table.rt-TableRoot { border-radius: var(--lex-r-table); box-shadow: inset 0 0 0 1px var(--lex-line);
  --table-row-box-shadow: inset 0 -1px var(--lex-line); background: var(--lex-panel); overflow: hidden; }
html:root:root .rfds-data-table-table.rt-TableRoot .rt-TableRootTable { --table-row-background-color: var(--lex-panel); }
html:root:root .rfds-data-table :is(th.rt-TableColumnHeaderCell, .rfds-data-table-header) { background-color: var(--lex-soft);
  color: var(--lex-muted); font-size: var(--lex-font-caption); font-weight: 600; }
html:root:root .rfds-data-table .rfds-sort-button { color: var(--lex-muted); font-size: var(--lex-font-caption); font-weight: 600; }
html:root:root .rfds-data-table td.rt-TableCell { font-size: var(--lex-font-cell); }
/* a date column reads from the start, as its header does (RFDS draws date cells right-aligned under a left header) */
html:root:root .rfds-data-table td.rfds-cell-date { text-align: start; }
html:root:root .rfds-data-table .rfds-group-row > td { background-color: var(--lex-soft); font-weight: 600; }
html:root:root .rfds-data-table :is(tr[data-selected="true"], tr[aria-selected="true"]) > td { background-color: var(--lex-info-bg); }
/* "3 selected · Clear": the count in semibold, Clear a link in the accent */
html:root:root [data-lex-selected="count"] { font-weight: 600; color: var(--lex-ink); }
html:root:root [data-lex-selected="dot"] { color: var(--lex-muted); }
html:root:root .rfds-button.rt-Button[data-lex-selected="clear"] { color: var(--lex-accent); background: transparent;
  box-shadow: none; padding-inline: 0; min-inline-size: 0; text-decoration: underline; text-underline-offset: 2px;
  font-weight: 400; }
html:root:root .rfds-data-table :is(.rfds-total, .rfds-subtotal) > * { background-color: var(--lex-soft); font-weight: 600;
  box-shadow: inset 0 1px 0 var(--lex-line); }

/* badges and chips: round; a chip chosen is the accent */
html:root:root .rfds-lozenge[data-rfds-tone="info"] { background: var(--lex-info-bg); color: var(--lex-accent); }
html:root:root .rfds-lozenge[data-rfds-tone="success"] { background: var(--lex-ok-bg); color: var(--lex-ok); }
html:root:root .rfds-lozenge[data-rfds-tone="warning"] { background: var(--lex-warn-bg); color: var(--lex-warn); }
html:root:root .rfds-lozenge[data-rfds-tone="danger"] { background: var(--lex-bad-bg); color: var(--lex-bad); }
html:root:root .rfds-lozenge:is([data-rfds-tone="neutral"], :not([data-rfds-tone])) { background: var(--lex-soft); color: var(--lex-muted); }
html:root:root .rfds-chip { border: 1px solid var(--lex-line); border-radius: var(--lex-r-pill); padding: 2px 10px;
  font-size: 0.78rem; background: var(--lex-panel); color: var(--lex-ink); box-shadow: none; }
html:root:root .rfds-chip[aria-pressed="true"] { background: var(--lex-accent); border-color: var(--lex-accent); color: var(--lex-accent-ink); }
html:root:root .rfds-chip[aria-pressed="true"] svg { color: var(--lex-accent-ink); }

/* notices: the tone's words on its tint, 8px corners */
html:root:root .rfds-inline-message { border-radius: var(--lex-r-message); box-shadow: none; }
html:root:root .rfds-inline-message[data-rfds-tone="info"] { background: var(--lex-info-bg); color: var(--lex-accent); }
html:root:root .rfds-inline-message[data-rfds-tone="success"] { background: var(--lex-ok-bg); color: var(--lex-ok); }
html:root:root .rfds-inline-message[data-rfds-tone="warning"] { background: var(--lex-warn-bg); color: var(--lex-warn); }
html:root:root .rfds-inline-message[data-rfds-tone="danger"] { background: var(--lex-bad-bg); color: var(--lex-bad); }
html:root:root .rfds-inline-message :is(.rfds-inline-message-text, .rt-CalloutText, .rt-CalloutIcon) { color: inherit; }
html:root:root .rfds-inline-message[data-lex-notice] { padding: 8px 10px; }
html:root:root .rfds-inline-message[data-lex-notice] :is(.rfds-inline-message-body, .rfds-inline-message-text, .rt-CalloutText) {
  font-size: var(--lex-font-small); line-height: var(--lex-line-height); }

/* a fact (ui.fact, a record's header, a review's summary): its label small and muted above its value */
html:root:root [data-lex-fact] .rfds-kv-item { display: flex; flex-direction: column; align-items: flex-start; gap: 1px; }
html:root:root [data-lex-fact] .rfds-kv-label { font-size: var(--lex-font-caption); color: var(--lex-muted); min-inline-size: 0;
  inline-size: auto; padding: 0; }
html:root:root [data-lex-fact] .rfds-kv-value { font-weight: 600; font-variant-numeric: tabular-nums; padding: 0; margin: 0; }
/* a label's "?" adds no height to the label's line: labels and values stand level across the row, with a "?" or
   without (the button keeps its 24px target, drawn over the line's leading) */
html:root:root [data-lex-fact] .rfds-kv-label .rfds-toggletip-trigger { margin-block: -6px; }
/* Radix's value starts with an empty marker that RFDS's 4px gap pushes the value off its label's edge */
html:root:root :is([data-lex-fact], :is(.rt-DialogContent, .rt-AlertDialogContent) .rfds-form > .rfds-key-value:first-child) .rfds-kv-value::before {
  content: none; }

/* progress: a 6px soft track, the accent filling it */
html:root:root .rt-ProgressRoot { --progress-height: 6px; border-radius: 3px; background: var(--lex-soft); box-shadow: none; }
html:root:root .rt-ProgressIndicator { background: var(--lex-accent); border-radius: 3px; }

/* steps: boxes with a line, 8px corners; done in the ok colour, the current one in the accent, locked faint */
html:root:root .rfds-stepper { gap: 6px; }
html:root:root .rfds-stepper-step { border: 1px solid var(--lex-line); border-radius: var(--lex-r-table); padding: 5px 10px;
  font-size: 0.8rem; background: var(--lex-panel); flex: 0 0 auto; inline-size: auto; }
html:root:root .rfds-stepper-step :is(.rfds-stepper-button, .rfds-stepper-label) { text-decoration: none; font-size: 0.8rem; }
html:root:root .rfds-stepper-step { align-items: center; }
html:root:root .rfds-stepper-step .rfds-stepper-button { min-block-size: 0; }
html:root:root .rfds-stepper-marker { inline-size: 14px; block-size: 14px; margin: 0; -webkit-mask-size: 14px 14px; mask-size: 14px 14px; }
html:root:root .rfds-stepper-step[data-rfds-status="current"] > .rfds-stepper-marker { display: none; }
html:root:root :is(.rfds-stepper-status, .rfds-stepper-number) { position: absolute; inline-size: 1px; block-size: 1px; overflow: hidden;
  clip-path: inset(50%); white-space: nowrap; }
html:root:root .rfds-stepper-step[data-rfds-status="complete"] { color: var(--lex-ok); }
html:root:root .rfds-stepper-step[data-rfds-status="complete"] :is(svg, .rfds-stepper-label, .rfds-stepper-button) { color: var(--lex-ok); }
html:root:root .rfds-stepper-step[data-rfds-status="current"] { border-color: var(--lex-accent); color: var(--lex-accent); font-weight: 600; }
html:root:root .rfds-stepper-step[data-rfds-status="current"] :is(svg, .rfds-stepper-label, .rfds-stepper-button) { color: var(--lex-accent); }
/* a locked step: muted words (5.8:1 light, 6.7:1 dark) with its lock; never faded below 4.5:1 -- it stays pressable
   to say why it is locked */
html:root:root .rfds-stepper-step[data-rfds-status="locked"] { color: var(--lex-muted); }
html:root:root .rfds-stepper-step[data-rfds-status="locked"] :is(.rfds-stepper-label, .rfds-stepper-button, .rfds-stepper-marker) {
  color: var(--lex-muted); }

/* the next bar: a line above it, its sentence and its button on one line, no band of its own */
html:root:root .rfds-form-actions[data-lex-next-bar] { background: var(--lex-bg); box-shadow: none;
  border-block-start: 1px solid var(--lex-line); padding: 10px 0; justify-content: space-between; }

/* dialogs: 12px corners, a line, lifted with a soft shadow; toasts: the tone's tint, 8px corners */
html:root:root .rt-DialogContent, html:root:root .rt-AlertDialogContent { border-radius: var(--lex-r-panel);
  box-shadow: 0 0 0 1px var(--lex-line), var(--lex-shadow-dialog); background: var(--lex-panel); }
html:root:root :is(.rt-DialogTitle, .rt-AlertDialogTitle) { font-size: 1rem; font-weight: 600; }
html:root:root :is(.rt-DialogContent, .rt-AlertDialogContent) .rfds-form-actions:not([data-lex-next-bar]) { justify-content: flex-end; }
/* a footer lex.ui draws (forms.footer): Cancel and the other buttons first, the primary last -- a dialog's on the
   right, a form's other buttons on the left and its primary at the right end */
html:root:root .rfds-form-actions[data-lex-footer="dialog"], html:root:root .rfds-confirm-footer { justify-content: flex-end; }
html:root:root .rfds-form-actions[data-lex-footer="form"] > :last-child:not(:only-child) { margin-inline-start: auto; }
html:root:root :is(.rt-DialogContent, .rt-AlertDialogContent) .rfds-section-title { font-size: 0.9rem; }
/* a review's facts: side by side, each label small and muted above its value */
html:root:root :is(.rt-DialogContent, .rt-AlertDialogContent) .rfds-form > .rfds-key-value:first-child .rt-DataListRoot {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 10px; inline-size: 100%; }
html:root:root :is(.rt-DialogContent, .rt-AlertDialogContent) .rfds-form > .rfds-key-value:first-child .rfds-kv-item {
  display: flex; flex-direction: column; align-items: flex-start; gap: 1px; grid-column: auto; }
html:root:root :is(.rt-DialogContent, .rt-AlertDialogContent) .rfds-form > .rfds-key-value:first-child .rfds-kv-label {
  font-size: var(--lex-font-caption); color: var(--lex-muted); min-inline-size: 0; padding: 0; }
html:root:root :is(.rt-DialogContent, .rt-AlertDialogContent) .rfds-form > .rfds-key-value:first-child .rfds-kv-value {
  font-weight: 600; padding: 0; margin: 0; }
html:root:root [data-sonner-toast] { border-radius: var(--lex-r-message); box-shadow: var(--lex-shadow-toast);
  font-size: var(--lex-font-small); font-weight: 500; border: 0; padding: 8px 12px; }
/* a toast's close, when it has one: a plain x on the right inside it, in the toast's colour */
html:root:root [data-sonner-toast]:has([data-close-button]) { padding-inline-end: 34px; }
html:root:root [data-sonner-toaster] [data-sonner-toast] [data-close-button] { left: auto; right: 8px; top: 50%;
  transform: translateY(-50%); background: transparent; border: 0; color: inherit; inline-size: 20px; block-size: 20px; }
html:root:root [data-sonner-toaster] [data-sonner-toast] :is([data-content], [data-title], [data-description], [data-icon]) {
  color: inherit; font-size: var(--lex-font-small); }
html:root:root [data-sonner-toast][data-type="success"] { background: var(--lex-ok-bg); color: var(--lex-ok); }
html:root:root [data-sonner-toast][data-type="info"] { background: var(--lex-info-bg); color: var(--lex-accent); }
html:root:root [data-sonner-toast][data-type="warning"] { background: var(--lex-warn-bg); color: var(--lex-warn); }
html:root:root [data-sonner-toast][data-type="error"] { background: var(--lex-bad-bg); color: var(--lex-bad); }

/* links in a table: the underline stays (the cue besides the colour), thin, a little off the words and quiet at rest,
   so a column of links reads calmly; on hover and focus it is the link's full colour and thicker */
html:root:root .rfds-data-table :is(a.rfds-link, .rfds-row-link, .rfds-identity-button) { text-decoration-line: underline;
  text-decoration-thickness: var(--lex-link-line); text-underline-offset: var(--lex-link-offset);
  text-decoration-color: color-mix(in srgb, currentColor var(--lex-link-rest), transparent); }
html:root:root .rfds-data-table :is(a.rfds-link, .rfds-row-link, .rfds-identity-button):is(:hover, :focus-visible) {
  text-decoration-color: currentColor; text-decoration-thickness: var(--lex-link-strong); }

/* focus and links in the accent */
html:root:root :is(.rfds-button, .rfds-icon-button, .rfds-chip, .rfds-side-nav-link, a):focus-visible {
  outline: 2px solid var(--lex-accent); outline-offset: 2px; }
html:root:root :is(.rfds-page-title, #rfds-page-title):focus-visible { outline: none; }
"""


def _block(selector: str, values: Mapping[str, str]) -> str:
    lines = "\n".join(f"  {name}: {value};" for name, value in values.items())
    return f"{selector} {{\n{lines}\n}}"


#: Where each mode's variables apply: the page's own mode on ``html``, and any region RFDS forces
#: into one (``rfds.forced_dark`` / ``forced_light`` mark it with the mode's class). The doubled
#: ``:root`` outranks RFDS's brand sheet (``:root:root``).
SELECTORS = {
    "light": "html:root:root, html:root:root .light, html:root:root .light-theme",
    "dark": "html:root:root.dark, html:root:root .dark, html:root:root .dark-theme",
}


def mode_variables(mode: str) -> dict[str, str]:
    """Every variable one mode's block sets: RFDS's, the accent scale, the look's, and the forwards."""
    rfds = rfds_variables(mode)
    return {**rfds, **accent_scale(mode), **lex_variables(mode),
            **{_forward_name(name): rfds[name] for name in REDECLARED}}


def lex_theme_css() -> str:
    """The stylesheet: both modes' variables, then the look's component rules."""
    blocks = [_block(SELECTORS[mode], mode_variables(mode)) for mode in MODES]
    return "/* lex.ui's look over RFDS -- generated from lex.lex_app.reflex.look by lex.lex_app.reflex.theme. */\n" + "\n".join(
        [*blocks, component_rules()]
    )


__all__ = ["INTER_STYLESHEET", "MODES", "REDECLARED", "SELECTORS", "accent_scale", "component_rules",
           "lex_theme_css", "lex_variables", "mode_variables", "rfds_variables"]
