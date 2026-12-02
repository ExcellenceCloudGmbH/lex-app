---
date: 2026-12-02
clusters: [1]
tests_added: 13
suite_tally: "Cluster 1: 1777 pass / 0 fail / 15 skipped (alphabetical file order); 1im 13 pass; docs site 211 pass"
---

lex.ui family J (G41-G44; roadmap decision 63), batch [1im](../../clusters/01-init/batches.md).
- A `ui.repeat` row's field runs a handler for the row that changed; `ui.form(buttons=)` acts on what the form holds
  without sending it.
- `ui.fields` puts a form in a section or a `ui.steps` step, whose lock refuses its handlers and its file drops.
- `ui.field_rows` edits rows the server gives, each its own kind, checked per row against the state's rows.
- `ui.find(query=)` starts from the address; `visible=FIND.searching` / `FIND.found_in(...)` follow the box.
