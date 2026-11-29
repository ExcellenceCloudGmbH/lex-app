# lex.ui family D — forms and steps — design

**Date:** 2026-11-29
**Status:** Decided by the controller under the goal "make your own decisions"; the implementer refines against the code
and records every change here and in the roadmap's decision log.
**Builds on:** families A and B (same branch); `ui.workspace` (staged files).

## 1. Purpose

A form takes any input a tool needs — files, repeating rows, fields that depend on each other, a value chosen or newly
typed — and a tool page can walk the person through steps, without hand-written upload handlers, staging, step
counters or guards.

## 2. Decisions

### D-1 — A file field

`ui.field("statement", kind="file", accept=[".pdf"], max_mb=20, max_files=1, check=check_pdf)`. The browser sends the
file in chunks (Reflex's chunked upload); lex.ui stages it into a workspace area of the form's state — the form's
`workspace=` if given, else lex.ui's own per-tab area for forms — never into Reflex's public upload folder. The field
shows RFDS's drop zone, a progress bar while it arrives, the staged files with Remove, and each problem in words
(too large, wrong kind, too many, `check` refused). `check(name, head: bytes) -> str | None` returns a sentence to refuse
(e.g. a PDF signature check). The submit handler receives `values["statement"]` as a `ui.StagedFile` (a list when
`max_files` > 1). A new visit or a submitted form clears them. `ui.preview(file)` shows a staged PDF or image inline
through the owner-only download route (inline disposition).

### D-2 — Repeating rows

`ui.repeat("holders", [ui.field("name"), ui.field("share", kind="number")], min=1, max=None, add_label="Add a
holder")`. The person adds and removes rows; with `grow=True` a new empty row appears when the last is typed into.
The handler receives `values["holders"]` as a list of dicts. Each row's fields are checked like any field.

### D-3 — Fields that depend on another field

`ui.field("other_reason", visible_when=("reason", "other"))` shows a field only while another field has that value
(decided in the browser, also checked on the server: a hidden field's value is dropped). `options=` of a field may be a
`@ui.rows` handler that reads `self.values` (the form's current values) so a choice narrows another.

### D-4 — Choose or add new

`ui.field("company", options=State.companies, allow_new=True)`: the person picks a match or keeps what they typed; the
handler receives `{"value": ..., "new": bool}`.

### D-5 — Dates, help, and the unsaved-changes guard

`kind="date"` (and `"datetime"`) on `ui.field` with RFDS's date input, returned as `date`/`datetime`. `help=` from
family A. `ui.form(guard=True)`: leaving the page with unsent changes asks "Leave without sending?" (the browser's
leave prompt and lex-app's in-app navigation).

### D-6 — Steps on a tool page

`ui.steps([ui.step("Choose the plan", body=[...], done=State.plan_done), ui.step("Review", body=[...],
locked=State.why_review_locked)], query="step", bar=ui.next_bar(State.next_sentence, ui.button(...)))`. The step list
shows each step's done mark and a locked step's reason; only the open step's body is shown; the open step is kept in
the address (`?step=`); a locked step cannot be opened (checked on the server too). `bar=` is RFDS's sticky action bar
at the page's bottom: one sentence and one primary button, both from the state. Distinct from a form wizard's
`ui.step` fields, which stay as they are (the same `ui.step` name takes `body=` for page steps and fields for wizard
steps; a mix is refused at build).

## 3. Tests and docs

Cluster 1, next free letters; each decision through public entry points (uploads through Reflex's upload handler
with a test client or the Harness's upload path). Docs: let-people-act/forms.md (file, repeat, depends, allow_new,
date, guard), steps-and-confirmations.md (page steps and bar).
