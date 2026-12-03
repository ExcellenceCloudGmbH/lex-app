# lex.ui batch N: forms, field rows, files and four small parts (2026-12-03)

A pass over an internal tool found what a lex.ui form, a `ui.field_rows` step list and a file field could not do, and
three changes it had to take back until lex.ui could: the live "Still missing:" line, typed input lost on a reload,
and the 50-row cap of `ui.repeat`. Each item below is a general lex.ui capability with neutral examples; raw Reflex
stays possible for anything else. Tests: cluster 1, batch 1ix (1.2051-1.2089; 1iy from 1.2090 is a parallel polish
batch). Roadmap decision 75. The look stays batch T's: no colour is written here, every rule reads the look's
tokens or RFDS's.

The rules every item keeps: the server decides; a value the handler gets comes from the server (what the person
typed is checked there, never trusted); what is kept for a person is bound to the tab, the person and the page;
a refusal is decided by its outcome, in words; memory is bounded.

## Already done (verified, skipped)

- **G52** `ui.job_progress(..., stop=False)` (batch S, S17) -- 1.2046 passes on this branch.
- **G53** `@ui.job(on_end=)` without `workspace=` (batch S, S17) -- 1.2046.

## Forms and field rows

- **G54 A row edited in a dialog.** `ui.field_rows(key, rows, opens=EDIT)` (or `opens={"people": PEOPLE, ...}`) and a
  row `{"kind": "dialog"}` (with `"dialog": "people"` when several): the row draws its label and its value as a
  button (the value is the button's words; empty, the dialog's title) that opens the dialog for that row -- the
  row's key is the dialog's first value, checked against the rows the state holds (family K's keyed opening). The
  dialog's submit writes the row's `value` in the state; the form never sends a dialog row's value: the handler
  gets the value the state holds, checked like any row (`required` refuses a blank one at the row, "Fill this
  in."). Built once over the rows (a foreach on the rows' grid, as `beside=`), so one dialog serves every row.
  Chosen over a per-slot button (one dialog drawn per slot) and over leaving it to `beside=` (the button would stand
  beside an input instead of being the row).
- **G55 A row's choice that keeps the person's own text.** A choice row with `"allow_new": True` is RFDS's combobox
  that offers what was typed; the handler gets the option's value, or the text as typed (spaces collapsed, at most
  200 characters). Chosen over an "Other" option that reveals a second field: one control, the same as
  `ui.field(allow_new=True)`.
- **G56 A server check drawn at its field.** `ui.Refuse(message, fields={"email": "...", "steps.valuation": "..."})`
  raised by a form's submit, a dialog's submit or a button beside the submit marks each named field (a field's key;
  a `ui.field_rows` row as `"<rows key>.<row key>"`, found among the rows the state holds) as the field's own
  problem, as a kind's check does; the message (default "Check the marked fields.") stays above the submit. A name
  the form does not hold is logged and dropped -- a refusal never marks what is not there.
- **G57 "Save and continue".** `ui.form(guard="save")`: the leave question offers Save and continue, Discard and
  Back to editing. Save and continue sends the form (its submit, exactly as the button) and leaves only once it
  succeeded (`ui_sent` moved); a refusal or a problem keeps the person on the form, the leave forgotten. Discard
  leaves and drops the form's draft (G60). A reload or a closed tab still gets the browser's own question (a browser
  offers no third answer). An `@ui.action` submit only (a job's success comes later) and not on a wizard: refused at
  build, in words. `guard=True` keeps its two answers. lex-app's own guard component (`_js/lex_forms.jsx`).
- **G58 A side button on a half-filled form, and "Still missing:".** `ui.button("Save draft", State.save_draft,
  needs=["title"])` in `buttons=`: the button's values are checked by each field's kind, but only the fields it
  names must be filled (the others may be empty, a repeat may have no rows); without `needs=` it judges as the
  submit (as before). So fields may be `required=True` for the submit while a draft button runs on a half-filled
  form, and `ui.form(missing=True)` (built in family J) names the required fields not filled as the person types.
  Chosen over a field-level `required_for=`: the button says what it needs, in one place.
- **G59 Enter does not send.** `ui.form(enter_submits=False)` / `ui.fields(..., enter_submits=False)`: Enter in a
  one-line input does nothing; the submit button and a text area's Enter behave as before.
- **G60 A draft that survives a reload.** `ui.form(draft=True)`: what the person types is sent to the server 800 ms
  after their last change and kept as a `ui.private` value would be -- in this process's memory, never in the
  state Reflex stores, never in the browser's storage -- bound to the tab, the person and the page's address
  (`State._ui_drafts`, `keep=True`, 60 minutes idle, 8 hours at most, at most 10 forms per tab, 256 KB each). The
  next visit of the same address in the same tab by the same person draws the form from it. It is dropped when the
  form is sent with success, on Discard (G57), when the person signs out, when another person signs in on the tab,
  and with every rule of `ui.private`. Never kept: files (a file field starts empty: the person drops them again --
  said in the docs), a choice searched on the server (only what the server offered may be chosen), and a field
  marked `ui.field(..., draft=False)`. `ui.private` fields: a draft holds only what was typed into the form, and a
  value as sensitive as a private field (a one-time code, an identity number) is marked `draft=False`, so it is
  kept nowhere -- not in the browser either. Restored values are what the person typed; the submit checks them
  like any input. Only names the form holds are kept (a name of another form, or none, is dropped).
- **R1 `ui.repeat` without a hidden cap.** `max=` takes up to 500 rows (was 50); without it 20 rows are drawn as
  before. A full repeat says so beside its Add button ("At most 20 rows."), and the server refuses more in words
  ("At most 20 rows.") as before. Chosen over drawing rows in a loop of the browser: the rows' inputs keep their
  state in hooks of the page, which a loop cannot hold; each row drawn costs page size, so the app sets the cap.

## Files

- **G61 A size limit that follows a value.** `ui.field(kind="file", max_mb=State.limit_mb)`: a field of the
  receiving handler's state (another field's `on_change=` sets it), read on the server when a drop starts and
  again when the form is sent (a file larger than the limit now is refused at the field); the hint shows the
  current limit.
- **G62 A check of the whole file.** `ui.field(kind="file", check_file=fn)`: `fn(file, held)` runs once a file has
  arrived whole (inside the size limit, which stops the upload before more is read); `file` is a `ui.StagedFile`
  with `.sha256` (worked out as the chunks arrived: nothing is read again or held in memory) and `held` the files
  the field already holds (this drop's before it included). `None` takes it; a sentence or a `ui.Refuse` refuses
  the drop at the field. A duplicate by content: `"Already added." if file.sha256 in {one.sha256 for one in held}`.
- **G63 Each file handed on as it arrives.** `ui.field(kind="file", max_files=20, one_by_one=True)`: each file of a
  drop becomes the field's as soon as it has arrived (the server lists it, under the tab's lock, while the next one
  arrives), so a live form's `on_change=` runs with the files held so far and a job it starts reads one while more
  come. A later file's problem refuses that file only; the ones before it stay (the drop is no longer all or
  nothing, which is why it is asked for). Chosen over a per-file handler of its own: the field's `on_change=` is
  already the place a dropped file is handed on, checked like a press.

## Four small parts

- **G64 One operation at a time, raw and lex.ui.** `ui.hold(ui_state, "Saving the plan")` -- a context manager
  for a raw handler holding the tab's lock -- takes lex.ui's per-page hold (the one `exclusive=True` takes): it
  yields True when taken (lex.ui's buttons on the page grey "Saving the plan is running."), False when another holds
  it; `ui.hold.words(ui_state)` says what holds it ("" when nothing). A raw component reads `ui.hold.shown`, the
  holder's words in the browser. lex.ui's own exclusive runs and the raw ones see each other.
- **G65 An icon-only menu.** `ui.menu("Page actions", [...], icon="ellipsis")`: RFDS's icon button opens the menu;
  the words are its accessible name and tooltip.
- **G66 A key figure's note and a wider tile.** `ui.stat(..., note="Above last year", wide=True)`: RFDS's footnote
  under the figure; a wide tile spans two columns of the metrics bar.
- **G67 A tool's lists, captions and preformatted lines.** `ui.messages(..., marked=True)` also draws, inside a
  line, lines starting with `- ` as a list, a line `_like this_` as a caption, and lines between two ```` ``` ````
  as preformatted text; every other character is still text (React escapes it), never markup.

## Two more (G69, G70)

- **G69 A dialog's check that refuses and offers a way on.** Verified rather than built: a `ui.dialog(check=)` runs
  its check as a press (`handlers.run_check`), so batch M's `ui.Refuse(..., action=ui.button("Reload page", ...))`
  already reaches its toast with the button by its place (`State.ui_offered`), and the server runs the declared
  handler. Pinned by 1.2066 and documented on the dialogs page.
- **G70 An e-mail field.** `ui.field("email", kind="email")`: RFDS's text input as `type="email"`,
  `inputmode="email"`, `autocomplete="email"` (the e-mail keyboard and saved addresses); the server checks the shape
  -- a local part of at most 64 characters, one `@`, a domain of two labels or more (253 at most), no spaces, no
  `..` -- and keeps it trimmed, as typed; otherwise "Enter an e-mail address, such as name@example.com.", in the
  words style of the other kinds. Whether an address reaches anyone is not known here (documented). Chosen over a
  stricter RFC 5322 grammar: what people type is checked, not every quoted form a standard allows.

## How it was checked

Each item has a cluster test through its public entry point (1ix, 1.2051-1.2067), written first and failing against
the base commit's source; browser-side logic that the tests cannot drive in Reflex's processor (Enter, the blocks of
a marked line, Save and continue's verdict) is run by node from the very source the page uses. A neutral demo
(`~/.cache/lex-rigs/batchN/ndemo`, invented events and meetings) was shot before (the base commit, the same pages
without the new arguments) and after, CPU-only and sandboxed (`~/.cache/lex-rigs/batchN/shots`).

## Left

Nothing of G52-G70 and R1 (G68 was not given to this batch). Known limits, documented: a reload or a closed tab gets the browser's own leave question
(two answers); a draft keeps no files and no searched choice; a repeat's rows are drawn in the page, so its cap
weighs on the page's size.

## Review round 1 (review-N.md: 0 Critical, 6 Important, 14 Minor; tests 1.2068-1.2085)

- **I-1 A draft belongs to one address, in the browser too.** Every ask is answered (`State.ui_draft_ask(form,
  path)`): the address's draft, or `null`, which empties the browser's slot. The slot is keyed by the form and the
  page's path (`lexDraftSlot`), the fields read the slot of the path shown, the keeper asks again on every move
  (`useLocation`) and forgets its slot when unmounted. Two records of one route never share a draft.
- **I-2 A late keep is ignored.** A keep carries the form's sends and its address; the server drops one older than
  the last send (`ui_sent`) or of another address. The keeper stops its timer on submit and on a send, and a timer
  that fires after a move is dropped in the browser too.
- **I-3 Save and continue never hangs.** The blocked move is let go at once (`blocker.reset()`) and remembered; the
  form is sent; the page leaves for it only when `ui_sent` moves (`useNavigate`). Any other answer, the person
  typing, a new block, or 15 s (a real timer) forget it -- nothing waits on the blocker, so no click is swallowed.
  The decisions are `lexSaveStep`, run by node. Chosen over a server nonce: the browser never depends on an answer
  it might not get (a busy refusal is a toast and changes nothing in the form).
- **I-4 `ui.hold` tickets.** `take` returns `{"page", "key"}` (a uuid in the key) or `None`; `release(state,
  ticket)` frees that hold on that page only; the tab opening another page drops raw holds of the others
  (`handlers.raw_holds_left`); the tab's end ends them with its state. `async with ui.hold(self, words) as ticket`
  takes and gives back under the tab's lock itself in a background handler (`StateProxy`), so the documented form
  works there; the docs show it, and the two halves across `async with self` sections with `finally`.
- **I-5** The job, dialog and side-button paths of `ui.Refuse(fields=)`, sign-out, ten drafts a tab, a following
  limit's ceiling, `check_file` refusing mid-drop and the Save-and-continue machine have tests.
- **I-6** Only a `ui.Refuse` marks a field (`isinstance`); `mark_fields` reads a dict of texts only.
- Minors: each draft has its own times -- an hour since last kept or drawn from, eight hours since first kept
  (M-2); a following limit that is no finite positive number takes no file, "No file can be added now." (M-3);
  `max_mb=(State.value, ceiling)` names the ceiling, which also sizes the area (M-4); a check cut off removes its
  file (M-5); `one_by_one` refuses the bad file and the ones after it, documented (M-6); a dialog row's button
  opens only for a row of that kind and name (`picks.Held.where`, M-7); no control or invisible format character
  in an e-mail (M-8); only `- ` first on a line is a list item, as documented (M-9); a draft reads the form as its
  submit does (`rfdsFormEntries`) and skips `draft=False` names in the browser (M-10); 5,000 names a draft, a
  repeat at its cap included (M-11); input typed before a draft arrives wins (M-12); the repeat's stale comment
  gone, its default (20) and ceiling (500) documented -- R1's default stays 20 by choice (page weight), to confirm
  with the requester (M-13); `ui.stat(note=)` checked when declared (M-14); the rows' legend spaced from the first
  row (M-15).

## Review round 2 (review-N-r1.md; tests 1.2086-1.2089)

- **R-1** An ask is answered for the address the browser asked for (`drafts.of(state, key, path)`), never the tab's
  last opened address: the form's ask is queued before the navigation's opener. Safe: the store is the tab's and the
  person's own, so a path only chooses among their drafts.
- **R-2** (reverses round 1's brief) A raw hold is no longer freed when the page is left: one at a time holds across
  navigation, as for lex.ui's own runs. A forgotten hold ends with the context manager's `finally`, the tab's end,
  or lex.ui's sweep of a gone process. `raw_holds_left` removed; docs say so.
- **R-3** Save and continue counts only its own send: pressed while an earlier send runs (`running`), it waits for that
  answer and only then sends, so an earlier success never leaves. A blocked Back goes back (`navigate(-1)`), a
  replace replaces (`lexGoArgs`).
- **R-4** One address source in the browser: `window.location.pathname` for the slot, the fields and the keeps
  (React Router's location only triggers a new ask). The server files and finds a draft under the path the browser
  names, and accepts it when it ends with the router's address (a base path).

## Review round 3 (review-N-r2.md; tests 1.2098-1.2101; 1.2090-1.2097 are batch P's 1iy)

- **N2-1, N2-2** A raw hold names the process that took it (`"boot": runs.BOOT`, kept on the server, never shown to
  the browser). The sweep asks about that process and frees the hold only when it is gone; raw holds are left out
  of the rule that frees a page when some run of a gone process was cleared. A hold left by a dead process is freed
  with no other run in the tab; a live one survives the clearing of an unrelated dead run.
- **N2-3** A draft path is at most 2,048 characters, starts with "/" and holds no control character; the app's known
  base path (Reflex's `frontend_path`) is taken off its start instead of matching a suffix, so "/" is exact.
- **N2-4** A blocked Back or Forward is replayed the way it went, worked out from React Router's history index
  (`lexPopDelta`); when the way is unknown the person stays on the form, never sent the wrong way (documented).
