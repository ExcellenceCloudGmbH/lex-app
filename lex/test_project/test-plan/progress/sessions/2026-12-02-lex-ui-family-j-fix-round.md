---
date: 2026-12-02
clusters: [1]
tests_added: 10
suite_tally: "Cluster 1: 1787 pass / 0 fail / 15 skipped (alphabetical file order); 1in 10 pass; docs site 211 pass"
---

lex.ui family J, fix round 1 (review J), batch [1in](../../clusters/01-init/batches.md).
- A form's button, and a field's or a row's `on_change=`, on another state than the submit are checked against the
  submit's rows and options.
- Typing in a `ui.find(query=)` box keeps the visit: the next step moved and a reconnect lose nothing.
- A row the server dropped refuses the field; malformed rows in a live form are logged, never raised.
