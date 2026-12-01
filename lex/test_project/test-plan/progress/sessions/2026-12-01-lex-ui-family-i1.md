---
date: 2026-12-01
clusters: [1]
tests_added: 18
suite_tally: "Batch 1if: 18 pass / 0 fail (cluster run recorded with the merge into feat/reflex-ui-lifecycle)"
---

lex.ui family I1 (G21, G22, G23, G27, G28, G29, G30, G33, G35), batch [1if](../../clusters/01-init/batches.md);
spec `docs/superpowers/specs/2026-12-01-lex-ui-family-i1-design.md`, roadmap decision 57.
- `ui.field(on_change=)` runs an `@ui.action` while the form is filled in, the server deciding what changed; on a
  file field once a drop was taken. `ui.form(missing=True)` says what is still missing, worked out on the server.
- `max_files=` up to 500, `ui.field(max_length=)` counted as typed and refused on the server, `ui.repeat(value=)`
  rows from the state.
- `ui.dialog`: a title from the state, `acknowledge=State.list` boxes counted on the server,
  `ui.summary(acknowledge=)`, `ui.open_dialog` as a handler's follow-up.
- Recorded on merging the family's branch (it had no session file of its own).
