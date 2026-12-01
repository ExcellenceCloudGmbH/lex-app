# lex.ui family C — tables — design

**Date:** 2026-11-29
**Status:** Decided by the controller under the goal "make your own decisions"; the implementer refines against the code
and records every change here and in the roadmap's decision log.
**Builds on:** families A, B (dialogs, lines), D.

## 1. Purpose

A table lets people pick rows and act on them, see rows grouped and expanded, filter with chips and switches that are
remembered, and see items as cards — with the rows never stored with the state and the handler given only keys it can
trust.

## 2. Decisions

### C-1 — Selection and actions that need it

`ui.table(State.rows, columns=[...], select="many", actions=[ui.button("Send reminders", State.send, needs="many"),
ui.button("Open", State.open_one, needs="one")])`. A tick column (or a click-to-select row for `"one"`) and a
select-all box; the toolbar shows the count; an action that needs a selection is disabled with "Choose a row in the
table first." / "Choose one row." until it has one. The handler receives `keys` — the selected rows' keys, checked on
the server against the rows the table currently holds (a key not among them is refused). `select_if="can_send"` limits
which rows can be ticked. Selection belongs to the visit.

### C-2 — Grouped rows

`group_by="folder"` shows a group row per value (its count, open/closed), with `group_actions=[ui.button("Approve all",
State.approve_folder)]` receiving the group's value. `more_after=5` shows the first rows of a group with "Show N more".

### C-3 — Expandable rows

`expand=lambda row: [ui.fact(...), ...]` (lex.ui parts over the row) or `expand=State.detail_rows` (a `@ui.rows` handler
taking the row's key) opens a detail area under a row.

### C-4 — Chips, switches and remembered filters

`filters=[ui.chips("scope", {"mine": "For me", "all": "All"}, counts=State.scope_counts), ui.switch_filter("details",
"Show details")]`; `remember="browser"` keeps a table's filters and switches in the browser (per table), so a return
shows the same view. Existing `filters=` keep working.

### C-5 — Cards

`ui.cards(State.items, title="name", facts=["owner", "due"], status="state", actions=[...], toggle=ui.toggle("enabled",
State.set_enabled))` — RFDS cards in a responsive grid, rows never stored with the state (as tables), no compile-time
slot counts.

### C-6 — Column details

`ui.column(..., digits=4)` for numbers and percents; `label=` may be a state value; `ui.table(total_row=State.total)`
shows the data's own total row (instead of computed `totals=`); `sticky_header=True` with a fixed height for long
tables.

## 3. Tests and docs

Cluster 1, next free letters; each decision through public entry points (`ui.testing.rows`, Harness, page builds).
Docs: show-your-data/tables.md (selection, grouping, expand, chips, remember, column details), a cards section on the
list page.

## 4. Refinements made while building (T1-T15)

- **T1 Which tables.** The family C options that need every row -- `select=`, `actions=`, `group_by=`, `expand=`,
  chips and switches, `remember=`, `total_row=` -- are for tables over a `@ui.rows` handler; a model table (read one
  page at a time through the API) refuses them when built, saying how to read the rows in a handler. Column details
  (`digits=`, a state label, `sticky_header=`) work on both.
- **T2 Keys never come from the browser (C-1).** A toolbar button with `needs=` sends a token -- the table state's
  name -- as its handler's first value. The server takes the ticks from the table's own state (RFDS's
  `SelectionMixin.selected_ids`) and checks them against the rows the table holds now (its kept rows under its search
  and filters) and `select_if`. Refusals, before the handler runs: "Choose a row in the table first.", "Choose one
  row.", "A row you chose is no longer in the table. Check the selection and try again." (the gone ticks are
  dropped), and "This action works on the rows of its table: use it from there." for any call without its table's
  token -- a handler a table holds runs only from that table (`table_actions.given`, in `@ui.action` and `@ui.job`).
- **T3 What the handler takes.** `needs="many"`: `keys`, a list; `needs="one"`: `key`. Keys are text (RFDS's row
  ids). The handler's first parameter must have that name (checked when the table is built).
- **T4 Ticks.** Every tick event (`toggle_row`, `set_selection`, `select_page`) is checked on the server the same way;
  "select every matching row" is never offered. Ticks on rows a read leaves out are dropped at each read; open,
  reopen (a new visit) and close clear them. The ticks are keys, stored with the state like the page and filters.
- **T5 The toolbar.** RFDS's `table_toolbar(actions=)` holds the actions, the "N selected" count and Clear selection;
  not RFDS's bulk bar, which replaces the whole toolbar (search, filters) while rows are ticked. RFDS greys a table's
  row actions while rows are ticked (its rule, kept).
- **T6 RFDS's builder.** A greyed tick (`select_if=`), group rows and details read on the server are drawn by RFDS's
  own data-table builder, subclassed for the call (`table_parts.data_table`); lex.ui stops with a sentence when RFDS's
  builder changes. A table without these options is RFDS's `data_table` as before.
- **T7 `needs=` buttons** take no values, `to=`, `opens=` or `disabled=`; `confirm=` and `ask=` work; a reviewed job
  is refused; such a button outside a table's toolbar is refused when built.
- **T8 Groups (C-2).** Worked out on the server from the matching, sorted rows: a group row per value in the order
  its first row comes, an empty value its own group ("Not set"); `more_after=` cuts a group with "Show N more"; which
  groups are closed or shown in full belongs to the visit and is stored like the filters (group values are where the
  person is, as a chosen filter value is). Paging goes over the listed lines; the toolbar counts the rows
  (`matching_rows`). A group action's handler takes `group`, sent as token|value and checked against the groups held.
- **T9 Details (C-3).** `expand=lambda row: [...]` is RFDS's disclosure (opened in the browser) with lex.ui parts over
  the row; the fields they read are sent with each row. `expand=State.lines` must be a `@ui.rows` of the table's own
  state taking `key` alone (a new rows signature) and needs `expand_columns=` (details are a small table); the row
  opens on the server (`toggle_detail`), its key checked; details are never stored (left out like the rows) and read
  again when missing; at most 50 detail rows, 20 open rows, and only rows of the page shown stay open.
- **T10 Chips and switches (C-4)** are values the rows handler answers -- it takes `view` -- not column filters (a
  column's values keep their dropdown). The first chip is chosen at first, a switch starts off; a value the table does
  not offer is ignored; the kept rows are keyed by the view; `counts=` is a state value `{value: count}`; 2-8 chips.
- **T11 `remember="browser"`** is one `rx.LocalStorage` field per table, named by the rows handler and a digest of the
  table's declaration (the same in every process and start), holding the dropdowns, date ranges, chips and switches
  (not the search), written at each read and recalled when the table opens, every entry checked (a filter of the
  table, an offered chip value, a bool switch, ISO days).
- **T12 Cards (C-5).** `ui.cards` is a kind of `ui.table` (same server-paged state, goes wherever a table goes: a
  section, a list page's `table=`). `actions=` is a function of the row, as `row_actions=` (the spec's list could not
  name the row); `toggle=ui.toggle(field, handler, label=)`, the handler taking `key` and `on`, the key checked; one
  RFDS card per row under `rx.foreach` in a grid that wraps (no slots), up to 6 facts formatted by kind, 24 a page.
- **T13 Column details (C-6).** `digits=` 0-12 on number, money, percent. A state `label=` is shown as it is (RFDS
  translates a header by its id, words only); an export names that column by its field. `total_row=` is a `@ui.rows`
  of the same state returning one row -- not a state value, which would be stored -- read with the rows, kept with
  them in memory, never stored, instead of `totals=`. `sticky_header=True` is already every table's (RFDS's sticky
  header in a 70vh region), so the new value is `False`: the table grows with the page.
- **T14 Rows handlers** may take `view` (with `search`, `values`) or `key` alone; lex.ui passes them by name.
- **T15 Docs:** show-your-data/tables.md (rows people tick, groups, details, chips and switches, keep the filters,
  column details), list.md (items as cards); reference groups list `cards`, `toggle`, `chips`, `switch_filter`.

Review rulings (batch 1gr, 1.1308-1.1316):

- **R1 (I-1) A failed read of a table's rows is the action's failure.** `table_actions.given` raising anything but a
  refusal (the rows handler failing while the keys are checked) is caught in `@ui.action` as `forms.receive`'s
  failures are, and in `@ui.job` under its lock: a classified toast with a reference; nothing runs.
- **R2 (I-2a) Held handlers keyed by route.** `table_actions._HELD` is `{handler: {(route, table): kind}}`;
  `_build_page` calls `table_actions.forget(route)` beside `steps.forget`, so a page compiled again holds only what
  it holds now. A part without a route counts as `part:<name>`.
- **R3 (I-2b) A handler a table holds lives only in its table.** Every placement outside a table (`steps.placed`: a
  button, a form's submit, a dialog's check and submit) is recorded per route (`table_actions._PLAIN`); a table's
  own buttons are built with `Build.table_held`. A handler both held by a table (toolbar action, group action, card
  switch) and placed elsewhere refuses the second build, in either order: "give the other use a handler of its
  own". Documented in `ui.toggle`, `ui.table`'s docstring and tables.md / list.md.
- **R4 (M3)** The kept filters' name digests only what the table declares (its columns' fields and kinds, its
  dropdown and date filters, its chips and switches), never code objects or paths: the same in every process.
- **R5 (M4)** The kept entry carries a 12-character digest of the signed-in person's id; an entry of another person
  is ignored (a sign-out clears nothing in the browser, but the entry no longer applies).
- **R6 (M5)** The builder swap checks that RFDS's `data_table` uses `_Builder` and that a row is its main row and its
  detail row, and is serialised by a lock.
- **R7 (M6)** `confirm=` and `ask=` on a `needs=` button: tested; a form handler's spinner was keyed by the keys after
  the swap -- it is now keyed by the token its button sent (action and job).
- **R8 (M7)** A rows handler taking `key` as a table's or cards' rows, one taking `view` on a table without chips or
  switches, and a searched field's options taking either are refused when built; `ui.testing.rows(view=, key=)`.
- **R9 (M8)** `ui.chips` says two to eight; `ui.toggle`'s docstring says when not and the way out; a card's switch is
  named by its label and the card's title; a table's switches are named per table; the model-table refusal names
  the model and why.
- **R10 (M9)** Given lines on 1.1291, 1.1295, 1.1296, 1.1299, 1.1301, 1.1302, 1.1307; a token of a table that does
  not hold the handler is refused (1.1315).

## 5. Follow-ups (made with family E, batch 1gs, 1.1317-1.1319)

- **F1 The builder swap is re-entrant.** `table_parts._SWAP` is a `threading.RLock`: a table drawn while another
  table's drawing holds the swap in the same thread (a table inside a table's parts) no longer waits on itself and
  stops the compile. Other threads still wait their turn (1.1317).
- **F2 Two holds, two names.** In `@ui.action` the table's local is `held_by_table` (as in `@ui.job`), apart from the
  exclusive `held` it was shadowed by; an exclusive action a table holds gets its keys and frees the page (1.1318).
- **F3 The person digest is keyed.** `RememberRows._who` is HMAC-SHA256 of the user id keyed with the server's
  secret -- Django's `SECRET_KEY`, lex-app's; a process without one uses a random key of its own, so kept filters then
  last for that process -- cut to 12 characters as before. Only the server can make it; entries kept under the old
  bare SHA-256 digest no longer match and simply stop applying (1.1319).

## 6. Final cross-family review (batch 1gx 1.1348)

- A rows table's state class is named by the rows handler and a digest of the table as declared, never a counter:
  the same name in every process whatever order its pages are built in (actions-and-dialogs spec, F2).
- Docs: a new `SECRET_KEY` makes every kept-filters entry start afresh once (the person digest is keyed with it).
- Final re-review C-1: the digest of the table as declared is now process-stable for a `show=` (or any) function
  whose code holds a set literal, and for a bound method (no address): `data.stable` encodes code objects and sets
  in a fixed order (actions-and-dialogs spec, "Final re-review rulings").

## 7. Final review, fix batch B8: the data layer and the check (batch 1hw, 1.1529-1.1540; 2026-12-01)

Findings S2-5, S2-10a, S8-6 (R14), S4-2 (R22), S4-3, S4-12, S4-14a (R23), S4-7, S4-8, S4-14b/c/e (R46).

- **B8-1 One list of handler decorators, beside them.** `context.HANDLER_DECORATORS` (`action`, `job`, `load`,
  `rows`, `custom`, `queue`) is what `lex reflex check` reads (`checks._ui_handlers`), for the undecorated-method
  error, the sibling-call error and its own message; the reserved names stay `context.RESERVED`, and the check's
  docstring and the three docs pages name all eight (`workspace` was missing). A new handler kind is added there.
- **B8-2 The list API's control parameters are lex-app's alone.** `data.control_params()` is the API's
  `RESERVED_QUERY_PARAMS` plus `pk_only`. What a browser sends a model table or grid (`ui.table(Model)`, a raw
  `lex_table`/`lex_grid`) filters only on names that start at one of the model's fields (`data.api_fields`: field
  names, their columns, `pk`; set on the state class from the model, outside the class-name key, so no name
  changes) and never on a control parameter, with or without `!`: `apply_filter`/`set_filter` refuse it
  (`ValueError`, as a `ui.table`'s `choice_fields` already did), `set_choice` and `open` ignore it, and
  `filter_params`/`scope_params` drop it as the last guard. Downstream (B8 review N3): a raw `lex_table` whose
  header filter names a `columns=` key that is not a field of the model now raises `ValueError` when it is set
  (before, a chip that filtered nothing). `LexApi.list` takes `page`/`per_page` of 1 or more and
  refuses a control parameter among `params` (lex-app's own code never sends one); `self.api.list(filters=)` refuses
  one in words (`ValueError`). Ruled against the plan's "append page/perPage/ordering last": with no second copy
  possible the order no longer matters, and the existing query pins (1bu) stay.
- **B8-3 Writes are sent as lex-app reads them.** `LexApi.create`/`update` send `data.api_value(data)`: a Decimal as
  its digits, a date, a date and time and a time in ISO 8601, a UUID as text, a record as its key, mappings and lists
  value by value. Unlike `wire_value` (for the browser) it has no `str()` fallback: anything else -- a
  `ui.StagedFile`, a project's object -- is a `TypeError` naming the type, and a non-finite number a `ValueError`,
  before anything is sent.
- **B8-4 A key is one path segment.** `get`, `update`, `delete` and `calculate` (its run id too) quote the key with
  `quote(str(pk), safe="")`: `/`, `?`, `#` and `..` never reach another record or drop a query (a record page's
  `?pk=`, a calculation's run id).
- **B8-5 Refusals in words for people.** A 4xx whose body is not JSON (a proxy's page) is `ApiError(detail=None)`
  with the body's first 500 characters in `.text` for the log; the person reads "This request was refused ({status}
  {phrase}). Try again; if it happens again, tell your administrator." A 401 is "Your sign-in has ended. Sign in
  again, then try once more." (kind `denied`, logged as a warning). lex-app's own JSON words are shown as before.
- **B8-6 Files staged at the same time share `max_mb`.** Each `Staging.write` counts its part toward the area's
  room under the lock before writing it, together with what the area's other files being staged have written
  (`Area._arriving`); the part that would pass the room is refused (`ui.Refuse`, the area's sentence), so the disk
  never holds more than `max_mb` for the area. `commit` and `abort` release the count (abort after the part file is
  gone). Ruled over "one drop per field at a time": two fields of one form may still receive at once.
- **B8-7 Deleting is off the lock and off the loop.** A dropped area's folder is renamed aside under the lock (it is
  gone from its place at once) and deleted on a daemon thread; `sweep_dirs` deletes on a thread too and runs from
  the heartbeat every `runs.SWEEP_DIRS_SECONDS` (300) besides at start-up, so a process that ended just before this
  one started is swept once its folder is past the heartbeat's lifetime.
- **B8-8 A vanished download is a 404.** The download and preview routes answer through a `FileResponse` that sends
  the same empty 404 when the file goes before the answer starts (after it started, the connection ends).
- **B8-9 Two `max_mb` units, documented, not unified.** A workspace's `max_mb` counts MiB, a file field's MB;
  changing either would move limits existing projects set. workspace.md and forms.md say which is which.
- Searched for every other place a browser's input reaches the API: a record page's `?pk=` (`LexRecordState.record`)
  and a calculation's run id go through B8-4; a raw table's `set_choice` (which bypassed `_store_filter`) through
  B8-2; `self.api.file`/`log` send the key as a query value (encoded by the client). `lex_view`'s frame address is
  the browser's own request to lex-app's frontend, not a server call.

## 8. Final review, fix batch B9: tables (batch 1hx, 1.1541-1.1550; 2026-12-01)

Findings S6-1..S6-5, S6-8, S6-9, S6-10, S6-11, S6-12, S6-15, S6-16, S3-7 (groups R27-R31, R42, R50) and decision
challenge S6-DC1 (docs now). Rulings:

- **B9-1 Details are read with the rows.** One `_new_rows()` -- used by `reread` (a handler of the state,
  `ui.refresh`), `reopen`, every `live=` refresh and a chip or switch change -- forgets the kept rows, the totals of
  all rows, and the open rows' details and detail errors, keeping which rows are open; `_details_shown` then reads
  every open row again. A detail read that failed is tried again on the next read. A live refresh that fails
  unexpectedly is classified (`rows.describe`): logged with a reference, the reference shown in the live error.
- **B9-2 A self-searching handler's rows are kept once per search shown.** When `_all` keeps the rows of a search,
  it drops the same tab's, person's, table's and view's entries of any other search; the unsearched entry stays
  (what `totals_of_all` sums). At most two entries per table and tab.
- **B9-3 Every exported column under its own header.** `_export_columns` keeps "Currency" for one currency column
  (no change for existing tables), names each after its amount ("Currency (Commit)") when there are several or a
  column is itself labelled "Currency", and gives a repeated label " (2)", " (3)" -- never another column's own
  label. Ruled over refusing shared labels at build: a table that shows two "Value" columns is valid.
- **B9-4 `group_cells=` functions get the server's values.** Ruled over the fix plan's docs-only R30 (the
  controller's scope): before the call the group's rows are converted back from wire text by column kind --
  number, money, percent text to `Decimal` (an `int`/`float` stays as given), `date` ISO text to `date`, `datetime`
  to `datetime`; text that is no number or date stays text. Not the handler's raw rows: keeping a second copy of
  every row would double what B9-2 bounds. Other fields (the currency field, `select_if`, `group_by`) stay as the
  table holds them. A group action still gets the group's value as text (S6-11: documented).
- **B9-5 Ids of any length.** Group and "Show more" rows are keyed by a 16-hex digest of the value (the value stays
  in `_group`); the tick events take ids through lex.ui's own `_ids` (a list, text or numbers, at most
  `max_selected`) with no length cap -- every id is checked against the table's rows, so a row key over RFDS's 128
  characters ticks, and the page tick's non-row ids are dropped, not fatal. `toggle_group`, `show_all` and
  `tick_group` lose the 200-character cut; the first two check the value against the groups the table holds now
  (a closed group may always be opened again), so nothing unbounded is stored.
- **B9-6 The header tick counts the rows that may be ticked.** A `select="many"` table keeps `page_tickable` (the
  page's data rows `select_if=` allows; not stored), and lex.ui's builder draws RFDS's header tick from it: it sends
  only those ids and shows fully ticked when they all are (grouped and `select_if=` tables; a plain table keeps
  RFDS's own).
- **B9-7 Browser-named values are checked, not cut.** A rows table's dropdown takes a value only when the column
  holds it (any length; a made-up value is ignored and nothing is stored); `remember="browser"` recalls a choice of
  any length (the whole entry stays bounded by 64,000 characters). A search with a tags column folds as RFDS's
  search does (`fold`: case, accents, ß). `OutcomeView.load` keeps only keys of jobs declared with `workspace=`.
- **B9-8 Documented, not changed** (fix plan §4): `total_row=` is the data's total and ignores the table's search
  and filters (say so in its label); a date filter uses the day the value carries (UTC for a stored datetime); a
  group action acts on the whole group -- the handler narrows as the table does, `view` gives the chips (S6-DC1;
  an opt-in `keys` for group handlers is a later family's feature).
- Searched for other places a table part works on browser-shaped rows or cuts an id: `_sum`, totals, choices and
  the date filter work on wire rows by design (exact decimal text, ISO days); `group_label=` and `expand=lambda`
  are drawn in the browser from the row's fields; cards draw only. Cuts: the remembered choice's 200 (B9-7), the
  group events' 200 (B9-5), RFDS's 128 in the tick events (B9-5). Left: a model table's dropdown value goes to the
  API as a filter (B8's field allow-list) unchecked against values; `ui_reveal`'s 200-character cut on a section
  id lex.ui makes itself (ids are short digests); search texts' 200 (a search, not an id).

**Fix round 1 (review of B9: I-1, m-1, m-2; batch 1hz, 1.1561-1.1563).**

- **B9-9 The work one event may cost is bounded, not each id** (I-1, a regression of B9-5): `_ids` tells ids apart
  with a set (time in the list's length; the list version was quadratic: 40,000 ids held the event loop ~5.5 s), refuses
  a list longer than twice `max_selected` before looking at any id, stops as soon as more than `max_selected`
  distinct ids are taken, and bounds all ids together to `IDS_TEXT_MOST` (1,000,000 characters, a socket frame).
  One id of any length is still ticked as the data has it.
- **B9-10 A model table's dropdown value is bounded** (m-1): `data.CHOICE_MOST` (1,000 characters) -- far past any
  model value a dropdown offers, short of a megabyte stored with the state and sent to the API; a longer value is
  ignored. Ruled 1,000 rather than the plan's 200: B9-7 takes a rows table's 250-character value its column holds,
  and a model's text field may hold one as long. The membership check stays a rows table's (B9-7).
- m-2: the comment above `REMEMBERED_MOST` no longer names the removed 200-character cut.

## 9. Final review, fix batch B13: a crowded filter, the docs and the plan (batch 1ih, 1.1750-1.1752; 2026-12-01)

Decision challenge S6-DC2 (R60), accepted by the controller; findings S6-17 and S8-1..S8-10 for the tables pages.

- **B13-1 Too many values drop one dropdown, never the table.** A `@ui.rows` table whose filtered column holds more
  than `MAX_CHOICES` (50) values showed "Something went wrong" for the whole table once the data grew. Now that
  column's dropdown is left out (`crowded`, a list on the table's state; the toolbar draws each rows table's dropdown
  under `rx.cond(crowded.contains(name))`, so nothing shifts before the first read), the rows show, and a warning
  names the rows handler and the column once per table and column in the process (not on every read, a live table
  reads every few seconds). A choice made on the column while it offered a dropdown is let go at the read that finds
  it crowded -- filters and the chosen value both -- so no row stays hidden by a filter the person cannot see or
  clear; the other dropdowns keep theirs. The dropdown comes back at the first read with 50 values or fewer.
  Ruled over "the first 50 values with a note": a partial list invites a choice that is not there. A model table is
  unaffected: its dropdowns are a field's fixed choices.
- **B13-2 Docs:** the private-table sentence of "What reaches the browser" names what is stored after all (ticked and
  open rows' keys, chosen values, group values; S6-17, decision T8); control keys are refused when the browser sets
  them and left out otherwise (B8 review N2); a reviewed table job's summary gets the server's rows, never what the
  browser sent (S8-10); when a rows handler runs again names success only (S8-7); the cards' toggle rereads because
  its handler is the cards' own state's (S6-17). The cards' switch stays `rx.switch` drawn with RFDS's class and
  slot (S6-17): swapping it for `rfds.switch` inside `rx.foreach` needs a look in a browser, which this batch could
  not take.

