# lex.ui batch T: the reference design as lex.ui's default look (2026-12-03)

lex.ui's pages drew RFDS's components in lex-app's navy-and-teal design (decision E13: a navy header and side
navigation, teal ticks, selected rows, current page, focus rings and secondary accents, 16px elevated cards). The
approved reference design for lex.ui (the component explainer) is a quieter product look: a near-white canvas, white
panels with a thin line, ink text, ONE blue accent, soft tinted statuses, a light navigation band with a white pill.
Batch T makes that the default look, in light and dark, without restructuring any component. Roadmap decision 73.
Tests: cluster 1, batch 1iv (1.2000-1.2006); 1bz (1.740-1.744) and 1bt (1.695, 1.704) moved to the new look.

## One place for the look

- **`lex/lex_app/reflex/look.py`** holds the tokens: `LIGHT` / `DARK` colours with the reference's names (`bg`,
  `panel`, `ink`, `muted`, `line`, `soft`, `accent`, `accent-ink`, `ok`/`ok-bg`, `warn`/`warn-bg`, `bad`/`bad-bg`,
  `info-bg`, plus `accent-hover`, `on-bad`, `thumb`), `TYPE` (Inter 15px/1.55, IBM Plex Mono, the small, caption and
  cell sizes), `SHAPE` (12/10/8/8/7/6/3/999 px), `SHADOW` (dialog, toast) and `FONTS_STYLESHEET`. No other module
  writes a colour (1.2000 checks theme.py, lex_rfds.css and every lex.ui page module).
- **`lex/lex_app/reflex/theme.py`** maps them onto RFDS's variables, Radix's indigo steps (the accent), Radix's page,
  panel, surface and font variables, and `--lex-*` copies of every token; then the rules a variable cannot express.
  The mechanism (per-mode blocks at `html:root:root`, forwarding of what RFDS re-declares on Radix elements) is
  E13's, unchanged; three more re-declared variables are forwarded (`accent-on-solid`, `accent-indicator`,
  `accent-on-indicator`).
- **`lex_tokens.py`** (lex-app's generated design tokens) is no longer read by the Reflex look; the Streamlit host
  still uses it. `design.brand_spec()` hands RFDS the look's accent, so RFDS's derived scale steps are blue too.
- **Fonts** keep lex-app's mechanism: one Google Fonts stylesheet linked in every page's head, now Inter 400-700 and
  IBM Plex Mono 400/500 (no new CDN).
- **A project's accent:** `LEX_UI_ACCENT` (and `LEX_UI_ACCENT_DARK`), a `#rrggbb` colour; its hover and tint are
  `color-mix` of it; the brand follows. Anything else is refused at compile with the way to write it (1.2005).
  Chosen over a `ui.frame(accent=)` argument: lex.ui's parts take no styling arguments, and the look is fixed at
  compile time like the other `LEX_*` settings.

## The parts (shape rules, all reading `--lex-*`)

Frame: white header with a line, a soft navigation band with muted items and a white semibold pill for the current
page (no inset bar, no dark band); cards and key-figure tiles a 1px line, 10px (tiles 8px), no elevation; buttons
7px, 5px/11px, 0.84rem 500, the primary the accent, the others white with a line, greyed at 45% opacity (also
`aria-disabled`), danger red, no hover lift; inputs a line and 7px, focus the accent with its tint as a ring; ticks
16px, 3px, a 1.5px muted edge, the accent when ticked or half-ticked; switches 28x16, the accent or the line's grey,
a round white knob; tables a line and 8px, a soft header in 0.75rem semibold muted, 0.82rem cells, soft semibold
group and total rows, a ticked row in `info-bg`, a date column's cells aligned from the start as its header is (RFDS
right-aligns date cells under a left header; the reference reads dates from the start); badges and notices the tone's words on its tint (info: the accent on
`info-bg`), notices 0.84rem at 8px/10px; chips round, the chosen one the accent; a fact's label small and muted above
its value (record header, `ui.fact`, a review's facts side by side) -- deliberate: the reference's `.kv` facts in the
record and review drawings, chosen over keeping RFDS's label-beside-value rows; steps as small boxes, done in `ok` with its
tick, current in the accent (no marker), locked faint with its lock, the number and status words kept for screen
readers only; the next bar a line above its sentence and button, no band; progress a 6px soft track; dialogs 12px,
16px inner space, a line and the reference's shadow, actions on the right; toasts the tone's tint, 8px.

Dark mode: lex-app's rule stays (decision E13, batch L V7): a page on its own opens light; inside lex-app it follows
lex-app's switch. The dark block carries the reference's dark tokens; screenshots force dark through Reflex's stored
colour mode.

The docs site's own frame (`docs_site/docs_site/theme.py`) takes the same blue for its links, accent and pills, and
the look's green for its success tone, so lex.ui's demos are not framed in teal.

## Verification

A neutral demo app (invented data, `~/.cache/lex-rigs/batchT/tdemo/`) draws every part on six pages inside the
frame -- record header and facts, key figures with tones, the four notices and a note, a grouped table with ticks,
chips, a switch filter, totals and the pager, cards with statuses, switches and actions, an export card, a stepped
tool with every field kind and a file drop, the next bar, a progress column, a queue table, an empty table, a
dialog, a review, a confirmation and toasts -- shot with `shot-safe.sh` (CPU-only, sandboxed) at 1440x1000 and
390x1000, light and dark, before and after; the reference was rendered from the explainer the same way.

## Found, not fixed here

- A `kind="status"` column in a grouped `@ui.rows` table crashes the page at phone width ("Cannot read properties
  of undefined (reading 'toLowerCase')"): the narrow card view maps a group row's missing status through the
  default tone words. Present at the base commit (`before-fund-phone.png`); the demo's phone shots use the same page
  without that column (`/t/fund-phone`), the desktop shots keep it.
- Kept as lex.ui draws them (component order or tone, not look): a dialog's buttons are primary then Cancel (the
  reference draws Cancel first), right-aligned; a refusal inside a dialog is a warning notice (the reference draws it
  red); a date field shows the locale's format.

## Round 2: the remaining differences (tests 1.2007-1.2013)

- **The 390px crash** of a grouped table with a status (or tag) column: RFDS's narrow card view draws every row,
  the group rows too, and a status column's tone was looked up in the browser with `word.toLowerCase()` on the group
  row's missing word -- "Cannot read properties of undefined (reading 'toLowerCase')", the same frontend exception the
  server logged. `vocab.toned` now makes the value text first (`meant_in_browser`, `present_in_browser`); the narrow
  view hides a group row's card of dashes (`lex_rfds.css`, keyed by `rows_table`'s `__group__` row ids).
- **Footers:** every footer lex.ui draws goes through `forms.footer`: Cancel and the other buttons (Back, a form's own)
  first, the primary last. A dialog's footer sits on the right; a form's other buttons stay left and its primary at
  the right end, as the reference's `.sticky`. Cancel is `type="button"`, so Enter still sends through the submit.
- **Refusals:** a value refused inside a form or a dialog (`forms._refusal`) is RFDS's danger message, red; a refused
  press (a toast, a page) stays amber. look.md states the rule.
- **Selection toolbar:** "N selected · Clear" (Clear a link-like button still named "Clear selection" for a screen
  reader); the first action on the ticked rows is the primary button.
- **Navigation:** the doubled "Fund Alpha"/"Fund Beta" were the demo's own pages titled alike. An entry shows an icon
  only when its page gives one: no letter while the words show; between 768 and 1279px the navigation stays open with
  its words instead of RFDS's rail of letters; a rail the person collapsed keeps the letters (its only content).
- **Toasts:** the close is a plain x on the right inside the toast, in its colour.
- **Dark danger button:** dark words on the light red (`on-bad` #11151b on #f2887d, 7.5:1; light mode 6.6:1).

Kept as they are, as the lead asked: sort arrows, the hidden step number, the locale's date format.

## Round 3: review T (tests 1.2014-1.2018; 1.2014-1.2029 reserved for this batch)

- **T-1 locked steps:** the 70% opacity is gone (3.07:1 light, 3.97:1 dark); the words and the lock are the muted
  colour (5.8:1, 6.7:1). A locked step stays pressable to say why it is locked, so the disabled-control exemption does
  not apply.
- **T-2 a project's accent:** without `LEX_UI_ACCENT_DARK`, `look.dark_accent_from` lightens `LEX_UI_ACCENT` in 5%
  steps towards white until it reads at 4.5:1 on the dark panel and canvas and its buttons' words read at 4.5:1 on it
  (`#7a3ed6` -> `#a278e2`). In each mode the words on the accent are white or the look's ink, whichever reads better
  (`look.ink_on`). A colour the project names that stays under 4.5:1 -- `LEX_UI_ACCENT` on the light panel,
  `LEX_UI_ACCENT_DARK` on the dark one, or under its buttons' words -- is used as given and logged once
  (`lex.ui.look`, naming the setting and the ratio); the app still starts. Chosen over refusing at compile: the
  setting is a brand colour a project may be held to, and the log names the cost.
- **m-1 inputs' focus:** a 2px outline in the accent (5.9:1 light, 5.6:1 dark on the panel), as every button's.
- **m-2 grouped tables on a phone:** the table builder's `card` draws a group row as a heading card (its tick, its
  toggle with the name and count -- a closed group opens from there --, its `group_actions=`, its `group_cells=`) and
  "Show N more" as a card; round 2's hiding is gone.
- **m-3 fonts:** unchanged (Google Fonts, as lex-app); look.md says so and how a deployment self-hosts.
