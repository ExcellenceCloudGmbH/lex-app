# lex.ui family J: forms inside a page's parts, rows the server gives, a search the address starts

Date 2026-12-02. Builds on families D (forms, steps), I1 (live forms) and I2 (`ui.find`), and on the final review's
rules (the server decides, values only from the server, keys bound to the tab and the person, guards learned at start
in every process, refusals by outcome, bounded memory). Tests: batch 1im, scenarios 1.1849-1.1861. Docs: `forms.md`,
`steps-and-confirmations.md`, `one-record.md`, `tables.md`.

Each gap is stated generically; the simplest design that serves it is chosen, raw Reflex stays possible, and a form,
a step, a section or a search box without the new options builds and behaves exactly as before.

## G41 A repeat row reaches a handler before the submit, and a second button acts on the form

**A row field's `on_change=`.** `ui.repeat("lines", [ui.field("item", on_change=State.item_changed), ...])` runs
`def item_changed(self, row, values)` when that field of a row changes; `row` is the row's place in
`values["lines"]` (the rows as the submit would get them: empty rows skipped). It is I1's live mechanism, one level
down: the browser still sends the whole form, never a row's name or number; the server keeps a digest of each row
field that has a handler (`<repeat>.<n>.<field>`, as the form names it) and runs the handler once per changed row, in
the rows' order. A row that is empty after the change, or past `max=`, runs nothing. The handler's event sent
straight is checked: `row` must be a whole number naming one of the rows the checked `values` hold, else nothing
runs. The handler takes `(row, values)` (refused at build otherwise); in a `ui.dialog` a row's `on_change=` is
refused (a dialog's live handlers already take the dialog's values first; one leading value is enough to learn).

Rejected: the browser sending the row's number with the event (it would name what changed); a key per row (the rows
are the person's own, they have none until saved -- G43 is the server's keyed rows).

**`ui.form(buttons=[ui.button("Save as template", State.save_template)])`.** Buttons beside the submit, each an
`@ui.action` taking only `values`, run with what the form holds now -- the form is not sent. Each value is checked as
the submit's are, by the same fields: a value that does not pass is marked at its field (under the submit's key, so
the field shows it) and the handler does not run. Nothing else is marked: no "sent", no result, the wizard step and
the files stay (a file field's staged files reach the handler and stay in the field), its refusal is a toast. The
browser sends only the form's entries (RFDS's `rfdsFormEntries`, the payload a submit sends); the server registers the
button's handler with the form's fields (`Receives(aside=<submit key>)`) when the page is built, in every process.
Refused at build: a job, a handler taking other values, the submit itself, a button with `to=`, `opens=`, `ask=`,
`confirm=` or values, and `buttons=` on a wizard (its Continue judges a step at a time).

## G42 Fields in a step and in a record section: `ui.fields`

`ui.fields([ui.field(...), ...], submit=State.handler)` is a form as a part: its fields, its submit button (named
after the handler, or `submit_label=`), its refusal above the button, `buttons=`, `missing=True` and `workspace=` as on
`ui.form`. It goes in a section (any page's, a record page's included) and in a `ui.steps` step's body. Everything a
`ui.form`'s fields do works: `on_change=` (I1), file fields read as dropped, rows, searched choices, G43's rows. It
reuses the form's registration, so the server checks exactly as for `ui.form`.

**Step gates stay.** A `ui.fields` in a step's body holds its submit, its buttons and its fields' `on_change=`
handlers: all are placed in that step, so a step that is locked refuses each of them on the server with its reason
(family D), and a file dropped on its field while the step is locked is refused at the field with that reason (the
drop is checked against the receiving handler's gate before a byte is read). A handler held by a lockable step may
sit nowhere else, as before.

Rejected: a `ui.form` page kind allowed inside a section (its title, result, tabs and `keep=` would have no meaning
there); fields directly in a step's body without a submit (the live mechanism and the file fields are keyed by the
handler that receives the form; a setup step's submit is its Continue).

## G43 Rows the server gives, each with its own kind: `ui.field_rows`

`ui.field_rows("steps", State.steps)` is a form field whose rows come from a state field (a `list[dict]` of the
receiving handler's state, as `options=` from the state): each row `{"key", "label", "kind", "value", "required",
"options", "help"}`, `kind` one of text, number, date, year, bool, choice. Each row is drawn as its own RFDS input,
starting from its value, edited in place, and the whole form is saved in one action: the handler receives
`values["steps"]` as `{row key: typed value}` in the rows' order.

- **The server decides what each row is.** The browser names only values: `steps.<n>` and the row's key beside it
  (`steps.<n>.__key`). The submit reads the rows the state holds now, checks each value by that row's kind,
  `required` and options (`forms.clean`, the one grammar), and marks a problem at that row. A key that is not the
  server's row at that place (the rows changed after the page drew them) refuses the whole field: "These rows changed
  while you edited them. Check them and send again." -- no value is ever filed under another row.
- **Bounded:** `max=` rows are drawn (20 by default, at most 50); more rows in the state, a malformed row (unknown
  kind, a key that is not 1-64 letters, digits, `_` or `-`, a key twice) are the project's mistake: the handler does
  not run, the person reads lex-app's standard sentence, the log names the field.
- **Drawn without hooks in a loop:** a fixed number of slots, each drawing the input of its row's kind; a slot is
  keyed by its row, so new rows from the server show their own values. RFDS's inputs need a fixed name, which a
  `rx.foreach` cannot give.

Rejected: `ui.repeat` with a kind per row (its rows are the person's, added and removed; these are the server's,
fixed); a row's options searched on the server (one handler per form field; a choice among thousands belongs in its
own field).

## G44 `ui.find` from the address, and parts that follow it

- **`ui.find("Search", query="q")`**: the page's opening reads `?q=` from the address the server read for the visit,
  cuts it as the box does (200 characters), keeps it for the tab and searches the box's tables with it (as typing
  would); the box shows it. Typing writes it back to the address (`replaceState`), so a reload or a copied link keeps
  it. Another page links with `ui.link(..., to=search_page, q=...)` (the page declares `params=["q"]`). A new visit
  without `q` starts empty, as before.
- **`visible=FIND.searching`** shows a part while the box holds text; **`visible=FIND.found_in(State.rows)`** once
  that table (searched by the box, built before the part or inside it) has a match. A part following `found_in` is
  mounted while the box holds text and drawn only once the table counts rows, so the table inside it searches though
  the part is not shown yet. Both are the browser's showing, never a permission. A part that follows a box the page
  does not show, or `found_in` of a table the box does not search, is refused when the page is built; a record page's
  section keeps taking a permission or a state value.

Rejected: a state field the person's search writes (`visible=State.has_text`): the box's text is lex.ui's; a project
would need a raw handler only to mirror it.

## Ways out

Each piece stays optional: RFDS's inputs in a `ui.custom_block` with an `@ui.custom` handler, a raw `rfds.search_input`
whose handler writes a state field the tables read, and `rx.cond` on that field. A form, a step, a section, a repeat
and a search box without the new options are drawn and checked as before.

## Concerns

- No browser was started (rules): the slots of `ui.field_rows`, the button's values and the address written back are
  checked as built output and on the server through `ui.testing`.
- A `found_in` part's table reads its rows while the part is hidden (it must, to know whether it has a match).

## Fix round 1 (review J, 2026-12-02; tests 1in, 1.1862-1.1871)

- **A form's checks read the submit's state** (J-1). A `buttons=` handler, a field's `on_change=` and a row's
  `on_change=` may sit on another state than the submit; each is registered with the submit's state
  (`Receives.owner`), and its values are read against that state's `ui.field_rows` rows and state options -- what the
  form showed. Refusing such handlers at build was the alternative: simpler, but it forbids the obvious "templates on
  a state of their own", and the live handlers have the same blind spot.
- **Typing is not a new visit** (J-2, and re-review R1-1). The step-move test (`steps.only_moved`) and the reconnect
  test (`steps.same_address`) set the page's own `ui.find(query=)` parameters aside (`finds.params_of`) and compare
  the rest decoded: a step clicked before the box's script wrote the text to the address, a reconnect after it, and a
  browser's `q=Ada*` against `q=Ada%2A` are all the same visit. The box's text during a visit is the server's
  (`ui_found`), so those parameters never tell visits apart; every other parameter still does, a locked step stays
  locked (`steps.follow` judges the step) and another person still starts a visit. Round 1 kept the server's address
  copy in step with the box (`finds.carried`) instead; a click sent before the script ran still differed, so that
  copy is gone.
- **The address and the box agree** (re-review R2-1). A step click's redirect carries the boxes' text the server holds
  (`finds.with_texts`), so a click sent from a stale address never carries an old search; a same-visit opening (a
  step move, a reconnect) adopts a page `query=` parameter the address holds that differs from the box
  (`finds.adopted`), so a link to the same page with another `q` wins, in the same visit. An absent parameter keeps
  the box's text (`ui.goto("?step=x")`).
- **A row the server dropped is told** (m-1): a key sent for a slot past the state's rows refuses the whole field with
  the moved-rows sentence. **Malformed rows in a live form** (m-2) are logged and show no missing line; the submit
  refuses them with lex-app's sentence as before. **A row handler's bound** (m-3) stays `max=` runs per message (at
  most 50), documented. A rebuilt page forgets its `query=` boxes (n-1). `aside()` places nothing of its own (m-4):
  `ui.button` already shows the handler, and a lockable step elsewhere holding it is refused by its registration or
  by the submit's placement first.

