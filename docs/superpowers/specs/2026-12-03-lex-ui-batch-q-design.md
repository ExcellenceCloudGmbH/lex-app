# lex.ui batch Q: a job's own words, rules across fields, a repeat drawn once, viewing as someone (2026-12-03)

A pass over an internal tool kept three things raw or capped (G78-G80): a job's hold named by the first button that
runs it, a "Still missing:" line that cannot say "the deadline is after the date", and a repeat whose every row slot
is drawn into the compiled page (tens of KB a slot, megabytes at 200 rows). Each item below is a
general lex.ui capability with neutral examples; raw Reflex stays possible for anything else. An addendum (G81-G83)
asked for an administrator's "view as", a user-menu entry that opens a dialog and a button in the frame's banner. Tests:
cluster 1, batch 1ja (1.2126-1.2136). Roadmap decision 78. The look stays batch T's: nothing visible changes, no colour is written.

The rules every item keeps: the server decides; a value a handler gets comes from the server (what the person typed is
checked there, never trusted); what is kept for a person is bound to the tab, the person and the page; memory is
bounded.

## G78: `@ui.job(words=)`

`@ui.job(exclusive=True, words="Sending the plan")` (and `@ui.action(words=)`, which takes the same hold with
`exclusive=True`): the job's own words, used wherever lex.ui names a running handler -- the page's hold
(`ui_exclusive["words"]`, so `ui.hold.words(self)` and `ui.hold.shown` in raw code), the line under the page's header,
the greyed buttons' reason, the refusals of `exclusive=`, `limit=`, `claim=` and a review ("Sending the plan is
running. Try again when it has finished."), the workspace's operation label, and the job's bar while it has said
nothing (`ui.job_progress`). Without it nothing changes: the first button's words, else the handler's name.

- One mechanism: `runs.words_of` already named a job for all of these; declared words are written into its table when
  the handler is declared and a button never overwrites them (`runs.declare_words`). A state mixin's copy of the
  handler is declared again under the state's name, as its other options are.
- Checked when declared: text on one line, at most 120 characters (a phrase said inside a sentence).
- Chosen over a `ui.running(...)` sentence per page (what the tool wrote by hand): the words belong to the job, so every
  page that runs it says the same.

## G79: rules across fields in "Still missing:"

`ui.check(words, holds, fields=[...])` in `ui.form(checks=[...])` or `ui.fields(checks=[...])`:

```python
ui.form(..., missing=True, checks=[
    ui.check("A deadline after the meeting", lambda values: values["deadline"] > values["held_on"],
             fields=["deadline", "held_on"]),
    ui.check("A title for each item that is sent",
             lambda values: not values["sent"] or all(row["title"] for row in values["items"]),
             fields=["sent", "items"]),
])
```

- **Judged by the server, on values it read.** `holds(values)` gets the form's values as the submit does (each read by
  its field's own rules). It is judged only once each field in `fields=` holds a value that passed its own rules: an
  empty field is "Still missing:" by itself, a wrong one is marked by its kind, so a rule compares without guarding
  against `None`. A box's `False` is a value; an empty repeat is not.
- **At the press** (the submit; a side button judged as the submit), a rule that does not hold is marked at the first
  of its fields in its words -- as a field's own problem, so a wizard opens that field's step -- and the handler does
  not run. A side button with `needs=` judges only the rules whose fields it all needs (a draft is saved with the dates
  in either order; "Check the dates" is stopped).
- **Live** (`missing=True`): after the empty required fields, each rule not kept is listed in its own words. The server
  keeps keys only (`ui_missing`: `check.<n>`), the page words them, as it words fields by their labels. In a wizard, only
  a rule whose fields are all in the steps reached.
- A rule that raises is the project's mistake: logged, and the form is not taken (fail closed); it is listed live too.
- Checked when the page is built: each name in `fields=` is a field of the form; `holds` takes the values alone; the
  words are text; `checks=` holds only `ui.check`s.
- Not in `ui.dialog`: a dialog's `check=` handler already judges the whole dialog on the server.
- Chosen over a `ui.field(after=)` family of comparisons: one function says any rule (dates, a row's column needed by
  another field's choice), and the words are the app's. Chosen over sentences returned at run time: the line keeps
  keys only, and the page's words are translated as the rest of the form's.

## G80: a repeat's rows drawn once

`ui.repeat` drew every slot up to its cap into the page, each hidden until added: the compiled page grew by the whole
row for each slot (measured below). Now the row is drawn once and the browser draws it for each row it lists.

- **The list.** The browser already held the shown rows' numbers (`lexRows`) and the next number (`lexNext`); the rows
  are now `rx.foreach` over that list. Chosen over a list the server keeps: Add and Remove stay instant and need no
  round trip, and a row number carries nothing the server trusts -- the server reads only the names sent
  (`items.<n>.<field>`, n of at most three digits), checks every row's fields by their kinds, refuses past the cap in
  words and reads no further. Row numbers are never reused: a row's typed text belongs to its number (React keys the row
  by it), so removing a row in the middle keeps the others' input.
- **Names per row.** RFDS takes a field's name and ids as literal text (they name its hint and error elements), so the
  row is built with a placeholder in their place (`ROW_SLOT`) and the row renders with the number written in: every
  quoted string holding it becomes `"items." + String(number) + ".topic"` (`_Numbered`). The field's name, its ids,
  the key its problem is looked up by (`ui_invalid`), its draft's key, a counter's id and a datetime's carried value all
  follow. Code names that hold it (Reflex's refs of an id) stay as they are; such a ref is shared by the rows and lex.ui
  reads none.
- **What the browser holds of a row** (a choice, a box, a date, money, a percent): one store per field, `{row number:
  value}`, read as that row's entry or the field's start until the person changes it (`_RowHeld`). A store's hooks read
  no row: they stand outside the browser's loop, and the test asserts no hook does. A row's own mount event would also
  stand outside the loop, so a row never has one: going back to the start (a dialog opening again, the state value the
  rows follow, a draft drawn) empties every store with the rows, once for all.
- **Kept:** per-row server checks and problems, the cap (`max=`, up to 500; said beside Add), `min=`, `grow=`,
  `visible_when=` inside a row, `value=` rows, `on_change=` per row, `needs=`, drafts (a row's draft value by its
  name; the rows a draft lists, numbers below 1000), a dialog's reset, screen readers' "Row 2". Files and searched
  choices stay out of a row, refused when declared (a file goes beside the rows), as before.
- **Changed:** Add is greyed by the rows shown, not by the numbers used: removing a row frees its place. The cap's
  ceiling stays 500: it bounds what one send carries and what a live form digests every 300 ms, no longer the page.
  The default stays 20 (the app sets the cap).
- **No opt-in kept.** Every check above holds in the loop; the pre-drawn mode was removed rather than kept behind a
  flag.

### Measured: the compiled page, before (db012ec6) and after

`compile_page` of a form with a subject and a repeat whose row holds nine kinds (text with `max_length=`, a date,
money, a fixed choice, a box, a field shown by the choice, a date and time, several choices, a text area), `grow=True`,
`missing=True` (bytes of the page's module):

| rows (`max=`) | before | after |
| --- | --- | --- |
| 20 | 739,508 | 68,614 |
| 200 | 7,231,624 | 68,790 |
| 500 | 18,124,356 | 68,790 |

About 36 KB a slot for this row before (a row of fewer kinds weighs less, about 14 KB); nothing a slot after.

### How the browser side was checked

The compiled page is parsed by node in the tests (1.2129), and the row's names, problem keys and draft keys read from
it (1.2130). A neutral demo (`~/.cache/lex-rigs/batchQ/qdemo`, an invented meeting agenda) was run and driven in
CPU-only headless Chrome (sandboxed, no GPU): rows added, typed into, picked, ticked, removed in the middle, sent,
refused per row, drawn again from a draft. See "Verification" below.

## G81: viewing the app as someone else (`ui.view_as`)

Security-critical: the acting person must never widen anything. Today only the test hook `context.set_resolver`
changes who acts, and it replaces the signed-in person outright -- not what a project may do.

- **Two people, one decides.** `ui.view_as(may=fn, writes=False)`, once at module level. `fn(user, person)` -- the
  signed-in user (permissions, roles, claims, as a `@ui.rule` gets them) and a `ui.Person(id, name, username=,
  email=)` -- returns `True`, else `False` or the refusal's sentence. `self.user`, its token, its claims and its
  permissions stay the signed-in person's: every `requires=`, every rule, every call of `self.api` is answered for
  them. The acting person carries no permission and no token, so it can only narrow what is shown (a project's reads
  that follow `ui.view_as.person()`), never widen what is reached.
- **Begun only by a handler.** `ui.view_as.begin(self, person)` in an `@ui.action`'s body, after `may=` allowed it on
  the server; `ui.view_as.end(self)`. No event takes the acting person from the browser; `State.ui_viewing` (the
  name, for the banner) is set only by lex.ui and decides nothing. Viewing as yourself is refused.
- **Asked again at every event.** Before every lex.ui handler (`handlers._session`, the one place that resolves who
  acts) the kept person is read and `may=` asked again (on a worker thread, with the user's permissions read first, as
  rules are). Once it no longer allows: reads run with nobody acting (the signed-in person's own view), writes are
  refused until the view is ended -- the way back still runs.
- **Read-only.** While viewing, every `@ui.action` and `@ui.job` is refused on the server before its body ("You are
  viewing the app as Anna Berg: nothing can be changed."), except `@ui.action(while_viewing=True)` (the way back, a
  view's own controls); every write through `self.api` (`create`, `update`, `delete`, `calculate`, a stand-in's too)
  is refused as well, inside any handler, loads included. `writes=True` lets the project allow writes while viewing.
  Direct database writes are the project's to guard (documented).
- **The tab stays the signed-in person's.** The person is kept as a `ui.private` value of lex.ui's state (the store
  drafts use): in this process's memory, bound to the tab and the signed-in person's id, an hour unused, eight hours
  at most, never in the state Reflex stores. Another tab of the same person views as themselves; another person
  signing in on the tab finds nothing (the private store refuses another owner), and the page's opener resets the
  shown name. Private values, drafts, runs and holds keep using the signed-in person's id (`context.user_id_of`),
  untouched.
- `ui.view_as.person()` in a body; `ui.view_as.shown` (the name) and `ui.view_as.said` ("Viewing the app as …") in the
  browser.
- Chosen over a public `set_resolver`: replacing the session would hand the acting person the signed-in person's
  token, or the other way round. Chosen over the acting person's own permissions (fetched for them): the signed-in
  person never gains the acting person's grants either, so viewing is the intersection by construction.

## G82: a user-menu entry that opens a dialog

`ui.frame(user_menu=[ui.link(...), ui.button("Change password", opens=PASSWORD)])`: a `ui.button` in the user menu is
drawn as `ui.menu` draws one (`Button.menu_entry`): it opens its dialog, asks first (`confirm=`) or runs its handler,
checked on the server as any lex.ui button; it is drawn for the users its handler's `requires=` grants (the frame's
decided entries, as a header button); its dialog is placed beside the frame on every page.

## G83: a button in the banner

`ui.frame(banner=..., banner_action=ui.button("Exit", Support.stop_viewing))`: one button in RFDS's banner (its
`actions=`), drawn for the users its handler's `requires=` grants and checked on the server as any button; its dialog
(if it opens one) beside the banner. It needs `banner=`. The banner's sentence may be `ui.view_as.said`: shown only
while the tab views the app as someone.

## Left

Nothing of G78-G83.

Observed, not changed (the same at db012ec6): in the demo's development server, Reflex's server-side render of a page
fails with a stack overflow once a heavy page was loaded in a browser, until the server restarts; and a live form's
change sends did not reach the server when driven by the headless browser (only the start), on the base commit too.
Neither touches what this batch changed; the server-side tests cover the live line.

## Verification

See the batch's session file (`progress/sessions/2026-12-03-batch-q.md`) for tallies.

## Review round 1 (review-Q.md: 1 Critical, 2 Important, 5 Minor; tests 1.2137-1.2143)

- **Q-1 (Critical), Q-3, Q-4: a view fails closed.** The view's record moved from one process's private store to the
  tab's own stored state (`State._ui_view`: a backend field, stored with the state, never sent to the browser), so it
  survives a reconnect to another worker. It holds the person, the signed-in person's id, their sign-in (binding) and
  when the view began and was last used; an hour idle and eight hours at most, judged from it. Another person's record
  is dropped. A record that cannot be resolved -- past its times, unreadable, `may=` no longer
  granting or failing, another sign-in -- ends the view: it becomes an "ended" mark, reads run with nobody acting, the
  banner clears at once, and the person's next write is refused once in words ("Viewing the app as Anna Berg has
  ended: nothing was changed. Try again to act as yourself."); the way back still runs. A record that cannot be
  reached at all, or a tab whose signed-in person is unknown, refuses every write ("cannot be checked") and runs reads
  with nobody acting. The reviewer's probe (the process's private store and keys emptied mid-view) now finds the view
  intact: the write is refused and the banner rightly stays, since the view is still in force; the banner clears when
  the view itself is lost (1.2137, 1.2138).
- **Q-2.** While viewing, lex.ui's reads run: a dialog's `check=` and `load=` (`dialogs.reads`), a field's
  `on_change=`, loads, tables and searches; every other action and job is refused unless `while_viewing=True`, whose
  docstring now says its body may change state and the database and only `self.api` writes are refused. `self.api`
  writes ask the tab's record at the write, so a job started before the view is refused once it began. `begin` and
  `end` close the open dialog and end every one-time key of the tab (`review.forget_tab`). navigation.md lists what is
  not guarded: the ORM, `@ui.custom` and raw Reflex handlers, `LexApi` used directly, `self.api._call`.
- **Q-5** a rule gets copies of the values' dicts, lists and tuples; **Q-6** a failing rule is logged once per form
  opening (tab and visit, bounded); **Q-7** Add and `grow=` take the lowest number no shown row holds, Add stops only at
  the cap, Remove remembers the number (`lexGone`) and forgets the browser's values for it, and a number used again
  starts as a new row (verified in the demo: row 1 removed and added again starts empty and unticked); **Q-8** a file
  dropped while viewing is refused at the field.

## Dialogs: BUG-O1, G84-G86 (tests 1.2144-1.2148)

- **BUG-O1.** A `ui.Refuse` of a `once=True` dialog's `@ui.job` submit was classified as a toast (a job's dialog
  closes when the job starts, so `_in_place` sent job refusals to toasts), and the written dialog then said "Done.". A
  once dialog does not close: when the open dialog was written by this handler (`forms.written_by`), the refusal is
  recorded as the form's (`forms.refused`) and stands in the dialog; no toast.
- **G84 `ui.dialog(disabled=(State.flag, "reason"))`.** The submit is greyed with the reason while the state value
  holds (combined with `load=`'s "Still checking."), and `State.ui_dialog_submit` reads the value on the server at the
  send and refuses in the reason's words, before the check and the key. The value must be a field or computed var of a
  state (`state_field`), and the dialog needs `submit=`; both checked when declared.
- **G85 `cancel_label="Keep editing"`.** Cancel's words; a non-empty sentence.
- **G86 `on_dismiss=State.drop_hold`.** An `@ui.action` taking nothing, run when the dialog is dismissed unsent:
  `State.ui_ask_close(False)` (Cancel, the X, Escape) and a page opened while it is open (the opener closes the
  dialog). Not after a successful send (which closes the dialog itself) nor after a `once=True` write. Chosen over
  handing it the dialog's values: what it drops is in the server's state, and an action that takes nothing cannot be
  pointed at another record by a browser.

## Review round 2 (review-Q-r1.md: 2 Important, 3 Minor; tests 1.2149-1.2154)

- **I-r1-1.** `disabled=` is read where the dialog's submit runs, whatever reached it: the action and job wrappers ask
  `dialogs.held_back` (every built dialog whose submit is the handler and whose flag holds) before the body, so the
  submit's event sent straight is refused in the reason's words too. Chosen over requiring `check=`, which would only
  hide a plain dialog's path.
- **I-r1-2.** A dismissal never follows a write: `State._ui_dismissed` skips `on_dismiss=` while the submit runs, and
  otherwise ends the submit's armed, unspent start on the tab for the person (`review.cancel_armed`) before it returns
  the handler, so a send queued before the dismissal runs nothing. `on_dismiss=` needs a keyed submit -- `check=`, or
  a dialog only `ui.open_dialog` opens -- refused at build otherwise, as `once=True` is.
- **M-r1-1.** A process without the `ui.view_as` declaration that finds a view record for the signed-in person refuses
  writes ("cannot be checked") and keeps the record, never clearing it; its banner still shows the name.
- **M-r1-2.** Remove also sends `State.ui_row_removed(key, form, rows, number)`, which drops that row's field problems
  (`ui_invalid`) and its live digests (`_ui_live_seen`): names only, the tab's own marks.
- **M-r1-3.** A dialog's `check=` is a read only while it runs as the check (`handlers._AS_CHECK`, set by
  `run_check`); pressed on a page it is refused while viewing like any action. A dialog's `load=` is guarded (it runs
  only from its dialog), so it is a read wherever it runs.

## Review round 3 (review-Q-r2.md: 0 Critical, 0 Important, 1 Minor and 2 notes; tests 1.2155-1.2156)

- **M-r2-1.** A `@ui.job` submit spends its key outside the tab's lock and is marked running only once it has its place
  and claim, so a dismissal in between found neither an armed key nor a running mark. `State.ui_dialog_submit` now marks
  a job submit as sending for the tab and the person (`review.mark_sending`) before arming its key; the start that
  spends the key takes the mark in the same step (`review.spend_bound`), and the job's end -- refused, failed, stopped
  or done, after its running mark goes -- ends it (`review.end_sending`). `State._ui_dismissed` ends the armed, unspent
  starts first (which also ends the marks no start took), then skips `on_dismiss=` while a mark is left. Chosen over
  having the job re-check that its dialog is still open: that would refuse a send the person already made, and the
  dismissal would still have to know which outcome won. An action submit needs no mark: it runs under the tab's lock.
- **`disabled=` reaches beyond the dialog.** Kept (it over-refuses, which is safe) and documented: dialogs.md and
  `ui.dialog`'s docstring say it refuses its submit wherever that handler is used, a form's submit elsewhere included,
  so such a dialog wants a submit of its own.
- **A kept record ends only by `end`.** Kept (fail-closed by design) and documented: navigation.md and `ui.view_as`'s
  docstring say a process without the declaration refuses writes until `end` runs or the state expires.
