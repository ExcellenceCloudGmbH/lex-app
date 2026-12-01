# lex.ui family G: the gaps the second adoption pass found

Date 2026-11-30. Builds on families B (reviews, `ui.stat`/`ui.help` from A), C (table selection and group actions).
Tests: batch 1hf, scenarios 1.1382-1.1391. Docs: `tables.md`, `steps-and-confirmations.md`, `say-what-happens.md`
(and a line in `job-options.md`).

## G-1 A reviewed job on a table's rows or group

**Request.** `@ui.job(confirm=ui.review(...))` may be a table's `needs="one"` / `needs="many"` toolbar action or a
group action. Pressing it opens the review with the rows the server checked, never the table's token; the key binds
to that exact set; the job runs with the same rows, checked again as it starts.

**Scope.** Only these two places change; a `ui.dialog`/`ui.form` submit, a toast action and a toggle still refuse a
reviewed job (`review.no_review_here`), and a button's own `confirm=`/`ask=` on a reviewed job stays refused.

**Design (as built).**

- The build refusals in `table_parts.checked` (group actions) and `table_parts.rows_options` (`needs=`) go. The click
  still sends the table's token (a `needs=` button) or `token|group` (a group action) as `ReviewView.open`'s `args`.
- `ReviewView.open` asks `table_actions.given` for the rows, under the state's lock, exactly as the job will at its
  start: `keys` (`chosen_keys`), `key` or `group` (`group_value`). A refusal (nothing ticked, a row gone) is a toast
  and no dialog. The summary is called with the job's parameters in order (`keys` / `key` / `group`) and the key's
  call is `call_key` of those values. The dialog's stored `args` stay the token: Confirm starts the job with it.
- The job's wrapper takes the rows from the table again (`given`), then binds the review to *that* call
  (`review_call`), so a key armed for one selection cannot start another, and a changed selection is "This review is
  no longer current. Open it again.". A row that went between review and Confirm is refused by `chosen_keys`
  ("A row you chose is no longer in the table. ..."); the review's key and snapshot end with the refusal.
- Order of keys is the order of ticks: the same rows ticked in another order is another call (the review is refused,
  never run with something else).

## G-2 A summary that writes its own state

**Request.** A review's summary may also write fields of its own state that the page shows.

**Design (simplest safe).** The summary already runs as a handler-like body on a working copy (`workcopy.Draft`) of
the job's state, and its writes were dropped. `ui.review(..., summary_writes=True)` merges the changed fields of that
copy into the live state, once, as the review opens (`workcopy.merge`), after the key is issued and only when the
review really opens: a summary that fails, or a review cancelled/superseded while it ran, writes nothing. Without
the option nothing changes (read-only). Only the job's own state is merged; a summary cannot reach another state's
fields (a `Draft` refuses them). The summary may still return `ui.summary(*parts, value=...)`; there is no separate
`plan=` argument: what the page shows is a field the summary sets (`self.plan = ...`). Cost: a write to a field the
live state changed meanwhile overwrites it (only the fields the summary changed are written).

## G-3 `ui.stat(tone=)`

RFDS's `kpi_tile` has no tone. `tone` is `None` or `"success"`/`"warning"`/`"danger"`/`"info"` (RFDS's status tones
without neutral), or a state value. The tile carries it as `data-lex-stat-tone` (no class name in the project) and
lex-app's stylesheet (`_js/lex_rfds.css`, inlined in every page) sets the tile value's colour to RFDS's
`--rfds-color-status-<tone>-fg` token; a state value that is no tone matches no rule and the figure stays plain.

## G-4 `ui.help(parts)`

`ui.help` takes a sentence (as before), a list of lines (a paragraph each), a `ui.text`, `ui.note` or `ui.each`
(over a state list), or a list mixing them. Anything else (a fact, a button) is a `TypeError` naming what is
allowed; an empty list is a `ValueError`. `help=` on other parts is still a sentence.

## Concerns

- The request named `plan=` inside `ui.summary(...)`; it was read as the state field the summary writes, not an
  argument.
- A summary of a table-action review takes the job's parameters positionally in the job's order; it should name them as
  the job does. *Done by the final review's fix B5 (actions-and-dialogs spec K2): it receives them by name.*
