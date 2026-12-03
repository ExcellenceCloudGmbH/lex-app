# lex.ui batch S: what a bare lex.ui app showed the day before a showcase (2026-12-03)

An example app built only with lex.ui (no raw Reflex, no styling) was shot page by page the day before a showcase.
Eighteen findings (S1-S18), priority 1 (bugs a viewer sees) first. Each was reproduced first -- a cluster test through
the public entry point, a compile of the built parts, or a neutral demo page in a CPU-only sandboxed browser -- then
fixed. Tests: cluster 1, batch 1iw (1.2030-1.2047; 1.2014-1.2029 stay reserved for batch T's fix round). Roadmap
decision 74. The look stays batch T's: no colour is written here, every rule reads the look's tokens or RFDS's.

## Priority 1: bugs a viewer sees

- **S1 A guarded page judged before the grants arrived.** `lex_page` wrapped a page with `requires=` in RFDS's
  `can()`, which reads the browser's copy of the grants (`AccessState.ui_permissions`): empty on the first draw and
  until `AccessState.load` came back -- a person holding every grant read "Access denied (HTTP 403)" for a second, and
  the navigation (decided on the server, `ui_frame_open`) showed "Overview" alone until the frame was decided.
  - The opener (`State._ui_start`) now answers every guarded page -- permissions as well as rules -- in `ui_access`,
    from the person's grants (`_page_permitted`, the source every handler uses). `lex_page` draws a guarded page as
    `_decided(route, can(...)(body))`: the page once the server said yes, the notice once it said no, and until then
    `shell.deciding_notice()`, a quiet skeleton (never the page, never a refusal). RFDS's `can()` stays inside: both
    must grant -- nothing is loosened.
  - `LexAccessState.load` fills RFDS's copy of the grants in its own event (it still hands on to `AccessState.load`),
    so the browser's check has its grants before the opener (the last load event) answers yes.
  - An answer belongs to its page's visit: the opener drops every other page's answer, so a page shown again waits for
    a new answer rather than showing itself on an old one.
  - `State.ui_frame_decided` (reset for another person) marks the frame decided for this person; until then a guarded
    area of the side navigation is a placeholder (`data-lex-nav-deciding`), not missing.
  - Chosen over showing the page on the browser's grants alone (what failed) and over dropping RFDS's check (the
    server's decision would then be the only one; keeping both costs nothing). A reload of a tab that holds a "yes"
    from the same visit still shows the page until the opener answers again; another person on the tab never sees it
    (the session middleware starts the tree over).
- **S2 `@ui.dashboard` on a skeleton forever.** Not reproduced in a real browser: the demo's overview rendered within
  2 s (`realtime.js`, Playwright under bwrap). The screenshot rig's Chrome renders with `--virtual-time-budget`, which
  races past answers that arrive on the socket: a page whose load lands after its own round trips never shows. The
  overview had one round trip more than a `@ui.page`: its `rx.match` waited for `LexDashboardState.resolve` before
  drawing `main()`, which only then mounted and started its load. `LexDashboardState.overview` (no model in the
  address, false until the address is known) now draws `main()` with the page; a model's or a record's view still
  waits for `resolve` (its access is decided there). The rig's demo keeps the page busy with a chain of fetches, as
  batch T's did, so loads land before a shot.
- **S3 Date columns showed "--" for ISO date-times.** `data.local_day` turns a date-time (text with an offset, an
  aware `datetime`) into its day in lex-app's time zone (`settings.TIME_ZONE`, set by `LEX_TIME_ZONE`); one without an
  offset is the day it says. A `@ui.rows` table's and a model table's date columns are sent as days; a state value in
  a `ui.fact`/`ui.stat` of `kind="date"` is worked out in the browser the same way (`vocab.day_in_browser`, tested in
  node), a constant on the server.
- **S4 `fields=` dropped `id`.** `self.api.list/all(fields=)` always keeps the record's key (`id`, `pk` and the
  model's own pk name, `context.record_keys`); the docs sandbox's stand-in does the same.
- **S5 "0 results" and the rounding note while rows load.** `tables.until_read` draws RFDS's row count and its
  rounding note only once the table's `loaded_at` is set (RFDS's parts found by class, `pages/tree.py`).
- **S6 Breadcrumbs.** A record opened by the address its row carries (`open="page"`, `ui.cards(open=)`) is reached
  from no part lex.ui can see while it builds: `declare._route_parent` places it under the listed page whose route its
  own extends (`/companies/[key]` under `/companies`). A calculation run's crumb is lex-app's name of the record, else
  its value in the past runs' first column, else "Run 3" -- never the bare key.

## Priority 2: a consistent, clean look

- **S7** A `kind="name"` column had a fixed 240 px: a long name wrapped onto three lines while short columns stood wide.
  Now no fixed width; short columns (RFDS's `rfds-num`: numbers, amounts, shares, dates) are `inline-size: 1%`, as
  wide as their content; the row's name (the first column) keeps `min(12rem, 30vw)`. RFDS's own `min_width`
  column option is not drawn by its header, so the rule is the stylesheet's.
- **S8** `vocab.digits_of`: a whole number shows no decimals, decided per value (in the browser for a state value) in a
  number column without `digits=`, a fact and a stat. A money stat under 1,000 is drawn whole ("€0") in the tile's
  compact style; money columns and facts keep their currency's decimals (a column of amounts lines up).
- **S9** A step's first button (not a danger, not a link) is its primary when no form and no next bar lead
  (`steps._lead_button`); a danger beside a page header's primary is RFDS's danger outlined (`Button.quiet`,
  `vocab.quiet_danger`), the theme's outline-red rule.
- **S10** A calculation's new-run form uses the page's full width (`Form._page(width=)`), in line with "Past runs".
- **S11** The toolbar keeps `filters=` in the order written (`Table.filter_order`).
- **S12** A field taking one file: "Drag a file here or choose one", "Choose a file", "One file, up to 5 MB"
  (`forms.one_file`, RFDS's zone reworded in place).
- **S13** A header status is marked `data-lex-header-status` and hidden below 520 px; key figures say their count
  (`data-lex-stats-of`) and wrap evenly by a container query (4 / 2+2 / 1; 6 / 3+3 / 2+2+2).
- **S14** A card's top row does not wrap: the title takes the room, the status keeps its size top right; a card
  fills its row's height.
- **S15** A section's `help=` "?" stands right after its title (`kinds.help_after_title`, a record's sections too); a
  progress cell drops RFDS's visible label (the bar keeps its accessible name).
- **S16** `tree.search_box`: the clear "x" only while the box holds text -- the header's, a table's, a grid's, a find.
- **S17** `ui.job_progress(..., stop=False)`; `on_end=` runs after every end of a started run, with or without
  `workspace=` (the ending is recorded only with one).
- **S18** `State.ui_failed_refused` (via `runs.note_failed`) and a table's `refused_read` tell a refusal from a
  failure: a part refused in place is amber (warning), a failure with its reference red. Press refusals stay amber
  toasts, value refusals in forms red.

## Verification

Neutral demo (`~/.cache/lex-rigs/batchS/sdemo`, invented funds), served from the base commit's copy and from the
fix, shot with `shot-safe.sh` (CPU-only, sandboxed) at 1440 and 390: `~/.cache/lex-rigs/batchS/shots/before-*`,
`after-*`. Each test of 1iw fails against the base commit's source (the test file mounted over it).

## Review S: the three Minors (tests 1.2048-1.2050)

- **m-1 A reload waits for a fresh answer.** `State.ui_access_for` holds the connection (`router.session.session_id`)
  the guarded page's answer was given on; `shell._granted` counts the answer only on that connection. A reload or a
  reconnect hydrates the stored "yes" on a new connection, so the page shows its loading state until the opener
  answers again (`State._ui_decide`, also run on a step-only move of a reloaded page). The navigation's placeholder
  keeps its own rule (`ui_frame_decided`): its entries are links, every page decides itself.
- **m-2 Always an answer.** `lex_page` refuses a requirement that is no permission string when the page is declared,
  and the opener answers every page whose registry entry has permissions or rules: the browser's list and the
  server's can no longer disagree.
- **m-3 The grants once.** `LexAccessState.load` fills RFDS's `AccessState` in its own event and hands nothing on:
  one read of the grants per page load (1bt 1.701 moved).
