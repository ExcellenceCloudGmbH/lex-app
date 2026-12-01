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
