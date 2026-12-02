# lex.ui family I2: tables, pages and the rest (G20, G24-G26, G31, G32, G34, G36-G40)

Date 2026-12-01. Builds on families A (lifecycle, `ui.messages`), C (selection, cards), E (`ui.export`), F (raw pages),
H (markup) and the final review's fix rounds (B1-B11). Tests: batch 1ig, scenarios 1.1680-1.1749. Docs:
`say-what-happens.md`, `tools.md`, `one-record.md`, `list.md`, `tables.md`, `on-open.md`, `permissions.md`,
`clicks.md`, `testing.md`.

Each gap is stated generically and gets the simplest safe design. The final review's rules hold for everything added:
every value checked on the server, guards learned when the app starts in every process, refusals decided by outcome,
keys bound to the tab and the person, no id the browser names trusted, bounded memory. A part or option left out builds
and behaves exactly as before. Drawing changes are kept small (a separate polish branch reworks toolbars, badges and
cards): what is added is behaviour, drawn with RFDS's own parts.

## G20 A status's tone from the state

**Need.** A badge whose word and tone both come from a read: `tones=` maps fixed values to tones, but the tone a
handler worked out cannot be given.

**Design.** `ui.status(word, tone=State.tone)`: `tone=` also takes a state value holding a tone, as `ui.message(tone=)`
does; a value that is no tone shows neutral (one `rx.match` over the five tones). `words=` still names a code's word.
`tones=` with a state `tone=` is refused (two sources for one tone). A fixed `tone=` builds exactly as before.

## G24 An export bound to the record shown

**Need.** A page that shows one of many records (`/funds/[key]`) offers a file prepared for record A on record B's
page, because a job's outcome belongs to the tab and the person.

**Design.** `ui.export(..., record="key")` names the page parameter that says which record the page shows. The job's
start keeps the value of that parameter as the server read the start event's router data (`self.params`, the
address the person's browser reports; it decides only which of the person's own files is shown) with its outcome (`workspace.Ending.record`). The card offers the file, and shows the
outcome, only while the page shows that same record; when the card opens on another record, the outcome and its file
are dropped (the file removed from the area). A run still going when the person moves on is shown on the new page
until it ends, then dropped as above (the outcome belongs to the record it was started for). Without `record=` nothing
changes. `ui.testing`'s harness now reads a tab's page parameters from its address as a browser's router does (route
segments and the query; `params=` given to the harness still wins), so a test opens `/funds/7`, then `/funds/8`.

## G25 Offering a file stored earlier

**Need.** A report generated yesterday (a record's file) should be offered by the same card without running the job
again; for a job that writes, running it again is not the same action.

**Design.** `ui.export(..., stored="_stored_report")` names a method of the job's own state (a plain method, never a
handler, as `ui.review(summary=)`). When the card opens and offers no prepared file (for this record, with `record=`),
lex.ui calls it on the server, as the person and under the job's `requires=`, on a read-only copy of the state (what it
assigns is dropped). It returns `None` (nothing stored: Prepare shows) or `ui.download(data=..., filename=...)` (or a
`ui.download(file=)` staged in the job's own area): the file is staged in the job's area and recorded as the job's
outcome ("Stored earlier."), so the card shows it ready, with Download and Prepare again; Download is the export's own
(a fresh link, the person's own file). It runs in a background event the card's load hands on (`OutcomeView.stored`),
which takes only keys of exports declared with `stored=` and reads nothing else from the browser. A failure is logged
with a reference and shown as the card's failed outcome with Prepare again. The method is called again only when the
card opens with nothing offered, so a stored file is read once per area and record.

## G26 Record sections shown by state, with heading actions

**Need.** A record page's sections take a permission as `visible=` only and no heading actions; content that replaces
the page after a press ("this record has gone") has to be a toast and a redirect.

**Design.** On `ui.record`, a section's `visible=` also takes a state value: in anchor navigation the section and its
"On this page" entry are drawn only while it is true (the same walk over RFDS's built page `hide_tabs` does for tabs;
RFDS changing its markup stops the build with a sentence, never a section silently shown). `actions=[...]` (buttons,
links, menus, reveals) sit in the section's heading (RFDS's section actions slot); with `tabs=True` the tab is the
heading, so they sit at the top of the tab. `visible=` decides what is shown, never what is allowed: a handler keeps its
own `requires=`. A state value is still refused for the first tab (the page opens on it).

## G31 Inputs on each item of `ui.each`

**Need.** Per-item decisions (a tick, a choice per document) bound to a handler with the item's key.

**Design.** `ui.each(State.items, render, key="id")` names the items' key field; inside `render`, `ui.pick(label,
State.decide, value=item["decision"], options={"keep": "Keep", "drop": "Drop"})` is a select (or, without `options=`,
a tick box) whose change sends `decide(key, value)`. The server learns, as the page is built (at the start, in every
process), that `decide` takes its key from `State.items` (a list field of a state, checked at build) and its value from
those options: before the body runs, the key must be the key of an item the state holds now and the value one of the
options (a tick: a bool), or the press is refused in words ("This item is no longer here.", "That choice is not
offered.") and nothing runs. A handler is held by one list only (a second, different one is refused at build); the
check applies wherever the handler is pressed from. `ui.pick` is drawn only inside a keyed `ui.each` (refused
elsewhere); its handler is a `@ui.action` taking two values.

## G32 A table's ticks set and kept by the server

**Need.** Rows pre-ticked by a rule, ticks that survive a reload and drive counts: today a table's ticks are only the
person's selection for an action.

**Design.** `ui.table(..., select="many", ticked=State.chosen)`: `ticked=` is a `list[str]` field of the rows
handler's own state. The table's ticks are that field: each read of the rows takes them from it (a handler may set it:
preselection; the state keeps it across reloads), only keys of rows the table holds and may tick (`select_if=`), at
most `max_selected`; each tick the person makes is written back to it, checked as every tick is. A toolbar action still
gets its keys from the table, checked against its rows. A tick on a row a search or filter hides is dropped, as for any
table. Without `ticked=` a table's ticks belong to the visit as before.

## G34 `on_leave=` before a raw page

**Need.** Leaving a lex.ui page for a raw page added with `app.add_page` runs nothing: `ui_open` is lex-app's.

**Design.** When the server makes the app (and at a first event when it did not), lex-app adds `ui.State.ui_open(route)`
to the `on_load` of every page the app holds that does not send it already (an `app.add_page` or `@rx.page` page;
never lex-app's own error page). It is added to the backend's load events only: the page's code is unchanged, nothing
is compiled again. A raw page is no page lex.ui knows: opening it is a leave of the lex.ui page, so that page's
`on_leave` runs; nothing is reset (a leave to a page lex.ui does not know resets nothing, decision 11), and the visit
ends as it does for any page (a `stop_on_leave` job stops).

## G36 Markup in `ui.messages`

**Need.** A handler's lines with `**bold**` and `` `code` ``, as `ui.text` draws a written sentence.

**Design.** `ui.messages(lines, marked=True)`: each line's text is split in the browser on the same two marks
`vocab.marked` reads (a pair round at least one character, no nesting, an unpaired mark as written) and drawn as text
nodes, `strong` and `code` (the same `data-lex-strong` / `data-lex-code` lex-app's stylesheet styles); every other
character is text, never markup (React escapes it). Opt-in, because a line a handler writes may hold someone's data:
without `marked=True` a line is plain text as before. A fixed list with `marked=True` goes through `vocab.marked`.

## G37 The sign-in token's claims

**Need.** A page guarded by an identity-provider role, or showing the last sign-in, needs the access token's claims;
a lex.ui handler and a `@ui.rule` see the user's names and permissions only.

**Design.** `self.user.claims` (a copy of the claims), `self.user.roles` (realm roles and this client's roles) and
`self.user.auth_time` (a UTC datetime or `None`), in a handler body, a `@ui.rule` and a function of the user lex-app's
frame calls. The claims are those of the access token the server holds for the sign-in (never one a browser sends),
verified with the identity provider's keys (`validate_access_token`) and cached by the token's digest (bounded, never
past the token's expiry); a token that cannot be verified gives no claims, so a rule over a role refuses. A rule is
the way into `requires=`: `@ui.rule def admin(user, params): return "admin" in user.roles`. `ui.testing` takes
`claims=` (harness, `h.tab`, `h.sign_in`, `run`).

## G38 Cards with an icon or a picture, and a card that is one link

**Design.** `ui.cards(..., icon=, picture=, open=)`. `icon=` is an RFDS icon name for every card, or `(field, {value:
icon})` by a row's value (an unknown value: none); decorative (the title names the card). `picture=` names a row field
holding an image address: kept only when it is a path of the app (`/...`, not `//`) or an `https://` address, checked on
the server as the rows are wired (anything else is dropped), drawn decorative (`alt=""`). `open=` names a row field
holding a `ui.address(...)`: the card's title is the link (one tab stop, its words the link's name), and the whole card
is its target through the stretched-link pattern (lex-app's stylesheet); the card's own controls (actions, toggle)
stay above it and keep their own keyboard behaviour. A field that holds no address draws a plain title.

## G39 One search field for several sections

**Design.** `FIND = ui.find("Search people and orders")` is a part (a search box) and a table's `search=`: every
`ui.table`/`ui.cards` given `search=FIND` on the page is searched by that box as the person types (250 ms debounce), each
on the server as its own search is (a handler taking `search`, or the table's text columns); such a table draws no box
of its own. The box sends `State.ui_find(feed, text)`; the server looks the feed up in what the build registered for
the page (never a table the browser names), cuts the text to 200 characters, keeps it for the tab (a table that mounts
later starts with it) and hands each table its `set_query`.

## G40 Keyboard shortcuts in a region

**Design.** `ui.keys(part, keys={"ArrowDown": ui.button("Next", S.next), "Enter": ui.button("Open", S.open)},
label="Documents")`: the part drawn inside a labelled region (`role="group"`, `aria-keyshortcuts`); while the focus is
inside it, a key presses its button -- the same button, with every server rule a button has (its handler's guards,
`exclusive=`, its dialog). Only Enter, the four arrows and single letters or digits are accepted (refused at build:
Tab, Escape, Space, Home/End, Page keys, function keys, anything with a modifier), and a key never acts when Ctrl, Alt
or Meta is held, inside a text field, select or editable element, or (Enter) on a control that Enter already operates:
the browser's and the screen reader's keys stay theirs. The buttons are drawn hidden in the region (the docs page lists
the keys beside the part, as a project should).

## Fix round 1 (review of b017f357; roadmap decision 59)

- **I2-1 (G34) A leave through a raw page.** Opening a page lex.ui does not know is a leave of the lex.ui page before
  it: its `on_leave` runs there. Its reset is owed (`State._ui_leave_owed`) and made when the tab next opens a page
  lex.ui knows -- minus that page's own states, as any leave (`leave.on_open`). Back on the left page itself nothing
  is reset. Scenario 1.1694 now goes A -> raw -> B with the opener lex-app added in a real served app.
- **I2-2 (G24) Which page drops a record's file.** The card's pages are learned as they are built
  (`handlers._EXPORT_ROUTES`). Only the card's own page on another record drops the outcome and its file. Any other
  page -- a list, a page without the card -- neither shows it nor drops it (scenario 1.1701).
- **M5 (G24) What the record is.** The record is the page parameter as the server read the start event's router data,
  which the person's browser reports. It decides only which of the person's own files is shown; nothing crosses
  people (the area is the tab's and the person's).
- **I2-3 (G25) The docs example.** `self.api.file` gives `{"data": bytes}` or `{"url": ...}`, and refuses with 404 when
  there is none. The tools page's example reads `found["data"]`, returns `None` for 404 and for a storage URL, and runs
  in the docs tests against the sandbox (which now answers `file()` for a fund's report).
- **I2-4** The docs layout test expects six API tags on the tables page, `ui.find` among them.
- **M1 (G36)** The browser splits on the marks and treats as markup only the pieces at odd places: what the pattern
  matched, exactly as `vocab.marked` reads a written sentence.
- **M2 (G31)** A picked handler takes exactly the key and the value (refused at build otherwise). Any further or
  missing argument is refused ("That choice is not offered.").
- **M3 (G32)** A toolbar action refused for a gone row writes the remaining ticks back to the `ticked=` field.
- **M4 (G40) Why not RFDS's `hotkeys`.** RFDS's binding prevents the default of every key it matches. Enter on a
  focused button inside the region would no longer press that button, and RFDS cannot tell a list from a control
  under the focus. So `ui.keys` keeps its own key handler and reuses the rest of RFDS:
  - its `hotkey_region` (labelled, a stop of the mod+F6 cycle);
  - its reserved-key list (`is_reserved`, refused at build);
  - the person's single-key preference `rfds.shortcuts`: "off" turns letters and digits off. "region" and "on" leave
    them on, since the handler acts only with the focus in the region.

  Inside the region, the arrows that press a button do not also scroll the page.
- **M7 (G37)** A token that fails verification is answered with no claims for 30 s before it is verified again.
- **M9 (G34)** lex-app's own pages (signing out, the error and not-found pages) get no opener: `/logout` signs out, and
  no `on_leave` runs beside it.
- **M6, M8, M10** Tests strengthened, each checked by reverting its code:
  - 1.1698: the box's own 200-character cut, and its reset on a new visit;
  - 1.1694: the opener lex-app added;
  - 1.1686: a job without `stored=`.

  Two docstrings name the right scenarios, and the picture check's comment says what it lets through.

## Fix round 2 (re-review of 3a4619f2; roadmap decision 61)

- **R1-1 (G34)** lex-app's own pages are named exactly: `_signing_out`, `not_found_page` and the error page carry
  `__lex_own_page__`, and only they (and the error and 404 routes) get no opener. Every project page gets one, a
  `ui.raw_build` page (whose wrapper is lex-app's code) included; scenario 1.1693 holds both.
- **R1-2 (G24)** A `record=` card must know the page that shows the record. Built where lex-app knows no page -- a
  `ui.embed` in a page added with a plain `app.add_page(fn)` -- it is refused at build, saying to hand the page over
  with `ui.raw_build` or a `lex_page`, or to leave `record=` out (1.1702). It is refused rather than guessed, because
  that page's route is not known when lex-app learns it.
- **R1-3 (G40)** Two `ui.keys` regions with the same words get distinct ids on a page: `-2` and so on, in build order,
  the same in every process. RFDS's region names the part once; the inner element that takes the focus says the keys
  only.
- **R1-4** 1.1681 checks that the bold and the code condition each decide by the piece's place. 1.1689 says what it
  shows: the guarantee about further values is 1.1690's build refusal. Each new check fails with its hunk reverted.
