# lex.ui family H: the gaps the third adoption pass found

Date 2026-11-30. Builds on families B (reviews), C (table selection, groups, chips), F (raw Reflex beside lex.ui) and
G. Tests: batch 1hg, scenarios 1.1400-1.1411. Docs: `tables.md`, `buttons-and-links.md`, `say-what-happens.md`,
`steps-and-confirmations.md`, `one-record.md`, `your-own-reflex.md` (and a pointer in `job-options.md`).

Each gap is stated generically; the simplest safe design is chosen, and where an existing way closes a gap that way is
documented instead.

## H-1 Raw overlays beside a page

**Request.** A page may need raw dialogs (an `rfds.dialog` with a grid or a PDF frame in it) that live beside the page,
not inside a section, where their grids would count toward RFDS's four-table limit of a record page.

**Design (as built).** `overlays=[...]` on `ui.record`, `ui.list`, `ui.form` and `ui.calculation`: a list of raw
components. `Kind.build` places them in a fragment after the page and after the dialogs lex.ui collected
(`with_overlays`), so they are outside every section and `tables_in` and RFDS's object page never see them. Anything
that is not a `rx.Component` is a `TypeError` that says a part belongs in `sections=` and a lex.ui dialog is a
`ui.dialog`. Nothing new in `lex/ui.py` (`overlays=` is a keyword; the docstring table has a row). The request's
`ui.overlay(component)` was not added: a second spelling of the same placement.

## H-2 A table's job shows its progress

**Design.** `table_parts.toolbar_actions` appends, for each `@ui.job` behind a toolbar button (`needs=` or plain) or a
group action, once per job, the same `job_progress(handler)` a form's submit and `ui.export` show (RFDS's progress bar
with Stop, while `runs.running(handler)`). Group rows are rebuilt per group; the toolbar is the one place, so the group
job's progress is there too. An `@ui.action` shows none. Stop is always offered (a job stops at its next `yield`; there
is no job option to forbid it), as for a form. A table without a job builds exactly as before.

## H-3 A choice row's current button

**Design (extends what exists).** `ui.button(disabled=)` also takes a pair `(state value, "reason")`: greyed while the
value is true, with the reason (a translated sentence) as the hover text; otherwise as before. The state value is any
`rx.Var` (a comparison `Inbox.scope == "mine"` is one); a non-Var, an empty or non-text reason, a different length is a
`TypeError` that names the three accepted forms. `ui.chips` stays a table's filter (it writes the table's own
`view_chips`, which a free-standing choice cannot use), so no new component.

## H-4 Chips visible to table actions and their reviews

**Design.** A handler a table holds (toolbar `needs=`, group action) that also declares a parameter called `view` is
given `table._view()` -- the chips' and switches' values the server holds, each chip one of its declared values -- by
`table_actions.given`, in that parameter's own place, always overwriting what the click sent (the browser never names
it). Because `ReviewView.open` and the job's start both go through `given`, the review's summary receives `view` in
the job's parameter order and the review's key is bound to it: a chip changed while a review is open makes it "no
longer current". A table without chips or switches refuses such a handler at build (`view` would always be empty).
Toggles (cards) are unchanged. *Changed by the final review's fix B5 (actions-and-dialogs spec K1, K2, K8): the summary
receives the table's values by name, the key is computed by name, and a plain toolbar or row button whose handler
takes `view` is refused at build.*

## H-5 Emphasis in a sentence

**Choice: minimal markup, not parts.** `**bold**` and `` `code` `` in a *written* sentence of `ui.help` (lines, and
`help=`'s tip) and `ui.text`, parsed by `vocab.marked`: a pair needs at least one character inside, no nesting, an
unpaired mark stays as written. Each piece is a sentence of its own for the translation (so a marked piece should be a
word or a name); the marks become `strong` / `code` elements carrying `data-lex-strong` / `data-lex-code`, styled in
`_js/lex_rfds.css` with RFDS's semibold weight and mono face (no class name in the project). Everything else is text
(React escapes it): `<b>`, `&`, a link. A state value (a `Var`) is never parsed, so typed data cannot emphasise
anything. A sentence with no mark builds exactly as before. Parts (`ui.strong`, `ui.code`) would have needed a new
part kind each and a way to mix them in a sentence; the markup is two regular expressions.

## H-6 A summary that re-plans into another state

**Design.** `ui.summary(*parts, then=[...])` with `ui.review(summary_writes=True)`: `then=` holds a state's handler
(a raw `rx.State`'s, or an `@ui.action` of another state) or one of Reflex's own events, validated as a lex.ui handler's
hand-on is (`results._is_state_handler` / `_is_reflex_event`; a `@ui.rows` handler refused). `ReviewView.open` runs
them (`results.to_events`) only after the review really opened -- after the key, the merge and the dialog state -- and
never when the summary fails, the review is cancelled or superseded while the summary ran, or the review does not
declare `summary_writes=True` (then the toast says so and nothing runs). A summary still writes only the job's own
state; another lex.ui state is written by the action it hands on. The alternative (documenting `self.state(Other)`
inside a summary) does not work: a summary's draft refuses other states.

## H-7 A hand-registered raw page

**Design.** `ui.raw_build(fn, *, route)` returns the function to give `app.add_page`: it runs `fn` under a raw build as a
`lex_page` is built (`raw.page_body`, dialogs of `ui.opens`/`ui.asks` placed after the body), learns the built page
(`leave.learn_raw`) and registers the route for learning in every process (`leave.raw_page`). The page function is
unchanged, so this keeps the project's code as it is: only the registration line wraps it. Access control, chrome and
navigation stay with the project (it registered the page itself). Wrong arguments (not callable, a route without a
slash) are refused. The alternative (re-declare the page as a `@ui.page` with a `ui.custom_block` body) stays
documented as the other way.

## H-8 A progress cell

RFDS has `progress_bar`, so: a column `kind="progress"` (a share from 0 to 1) drawn as the bar named by the column's
heading, sortable, an empty cell shows RFDS's empty mark, a value outside 0..1 is cut; the same renderer draws a group
row's `group_cells=` function result under that column. The first column cannot be one (it names the row); `totals=` and
`"sum"` refuse it (not numeric); an export holds the share as `ratio`. No new `group_cells` word: a group's share is a
function of its rows, like any other computed cell.

## Concerns

- H-5's markup translates piecewise; a sentence with marks in a language whose word order moves them is translated per
  piece.
- H-2's Stop is offered for every job: lex.ui has no "not stoppable" job option.
- H-8's bar is checked as built output and on the server's group cell; its look was not seen in a browser (rules).

## Final review fix B12 (binding; batches 1id 1.1582-1.1594, 1ie 1.1608-1.1617)

The Minor groups R47, R48, R49, R52, R56, R57 and the parked Minor findings of the B2/B3/B7/B8/B11 reviews.

- X1. A build refuses what could never work: `ui.repeat(min=)` above the rows drawn (20 without `max=`); a
  `ui.reveal` naming no hidden section of its page, and a hidden section nothing on its page reveals (checked once
  per page build in `Kind.build`; a record page, which has no hidden section, so refuses a reveal); a model table
  given any row option (`group_actions=`, `select_if=`, `more_after=`, `group_tick=`, `group_cells=`,
  `group_label=`, `expand_columns=` join the list); a frame banner whose tone, values or `visible=` is a state value.
- X2. RFDS's four-table limit counts data tables only: a `ui.cards` part counts none.
- X3. Ids are a part's own. A section title that slugs to nothing ("История") takes `section-<digest of its
  words>`, never its position, so `ui.reveal`/`ui.scroll_to` find it by title alone (a record page's anchors change
  for such titles). A second table (or cards) over the same `@ui.rows` handler on one page gets `-2`, as a second
  section of one title does; `ui.scroll_to(handler)` reaches the first (it names no table state, so the plan's
  "state name in the id" was not taken: it would have broken `ui.scroll_to`).
- X4. A revealed section scrolls itself into view when it is drawn (`on_mount`), since `ui_reveal`'s update arrives
  before the section exists; `ui_reveal` scrolls from the server only for a section already shown.
- X5. Repeated controls are named for screen readers: each row a group "Row {n}" and its Remove "Remove row {n}" (n:
  its place among the rows shown, worked out in the browser); a staged file's Remove "Remove {file}". Visible words
  are unchanged (layout is the visual branch's).
- X6. Stop only when the job can stop (S10-DC1, as the reviewer framed it): its body yields, or names `progress`
  (calls `self.progress`, also from a nested function or a callback it hands a library) -- `runs.can_stop`. This
  holds wherever a job's progress shows (a form, an export card, a table). A table's progress covers the dialog a
  toolbar button opens (`runs_handler`); its bar, until a message comes, and its Stop (for screen readers) are named
  after the job (`runs.words_of`). A plain page button still shows only its spinner; the docs no longer say the table
  does "as a page's button does".
- X7. A progress cell holding no number ("n/a", "50%") shows the empty mark (`isNaN(Number(x))`). A percent written
  `40` is still cut to 100%: documented, not warned.
- X8. Marks are read only at a sentence's own level, never inside `{...}` (a plural or select stays one message);
  `**` touching a letter or digit outside is no mark (`2**10`); a code piece is literal, never translated (`{name}`
  in it is filled). `ui.stat(help=)`, a form field's `help=` and a review summary's texts stay plain (their RFDS props
  take a string): said in the docs rather than drawn.
- X9. `lex reflex add` writes its title, nav and route as Python literals (`repr`) and a one-line docstring; a route
  outside `/[\w\-/\[\]]*` is refused.
- X10. A dialog check's hand-ons are dropped however it ends (B3 N4).
- X11. A `stop_on_leave` start that waits for the last visit's run shows as running with the progress message
  `runs.WAITING` ("Waiting for the last run to stop", translated in the bar) until the wait ends (B7 n-1).
- X12. `_ui_drafting`/`_ui_holding` entries are `runs.held` stamps (name, process, time): the next page open's sweep
  drops those of a process that ended (and unstamped ones), and `_ui_holding` entries older than
  `runs.HOLDING_SECONDS` (120 s); a sweep that cleared anything runs the waiting resets (B7 n-2).
- X13. A key of only dots is sent `%2E` (B8 R1); `format` and `api_key` are control parameters (B8 N1).
- X14. From the B11 review: `ui.testing` writes the router as the app does (`/index` for `/`, `/404` for a path no
  page has, the route's values in the page's params, `-` in a query key as `_`); NaN and Infinity are sent as `None`
  (a browser's `JSON.stringify`); a handler with positional-only parameters is refused a button (Reflex hands values
  by name); the plain `rfds.data_table` build takes the builder swap's lock too. Upload visit check (U4) pinned: it
  refuses before a byte is read (the end-of-drop visit check alone already left nothing staged).
- X15. `follow.running_elsewhere`'s own-tab exclusion is equivalent through the public entry (`follow._own`
  refuses the same follow): kept as depth; 1.1616 pins the property.
- X16. From the B12 review (fix round 1, batch 1ii): the reveal/hidden pair check runs before a page's dialogs are
  placed (placing them cleared what the parts noted, so any page with a dialog skipped it; m-1). A sweep that found a
  dead process's marks runs the waiting resets only once the tab's page is known -- after `leave.on_open` for a new
  visit, so a page the person comes back to keeps its states (m-2). `runs.can_stop` also follows the state's own
  methods the body names, three calls deep: `return self._steps()` of a generator method and a helper calling
  `self.progress` stop, so they show Stop (m-4; ruled over "document `yield from` only": the runner already stops
  them, hiding Stop was the defect). A code piece's `{name}` is filled in place, never sent for translation (n-1).
  `HOLDING_SECONDS` is pinned (n-2). The harness sends a catch-all route's segments as `state.js` does: `splat`, a
  list, nothing for an empty optional one (n-3). Docs: the Stop rule on every page that shows Stop (m-3), the
  positional-only refusal (n-4).
