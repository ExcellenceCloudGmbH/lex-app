---
date: 2026-12-01
clusters: [1]
tests_added: 9
suite_tally: "Cluster 1: 1537 pass / 0 fail / 15 skipped"
---

Fix batch B3 of the lex.ui final review (server checks), batch [1hm](../../clusters/01-init/batches.md).
- A refusal is decided by its outcome, never by its words: a dialog's check that refuses with an empty sentence
  keeps the dialog closed, and an empty refusal says its title or "This cannot be done." everywhere.
- A step's `locked=`/`done=` and a choice's `options=` from the state are a field or a computed var; anything else
  is refused when the page is built. `opened=` never reports a title guessed from an expression.
- `ui.confirm(acknowledge=)` is accepted only on an `@ui.action` or `@ui.job`.
