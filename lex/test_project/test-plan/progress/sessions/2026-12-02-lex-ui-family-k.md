---
date: 2026-12-02
clusters: [1]
tests_added: 10
suite_tally: "Cluster 1: 1777 pass / 0 fail / 14 skipped (alphabetical file order); 1io 10 pass; docs site 211 pass"
---

lex.ui family K (G45-G49; roadmap decision 67), batch [1io](../../clusters/01-init/batches.md).
- `ui.job_progress(State.job)` places a job's bar (message, Stop) for a job another handler starts.
- `ui.each` may return a list (an item's group); in a keyed list a button whose first value is the item's key runs
  only for an item the state holds now.
- `ui.field_rows(beside=)` draws parts beside each row's input; a row's `"hidden": True` is still saved and checked.
- A button labelled with an item's value opens a shared `ui.dialog`, also as a table cell (`show=`).
- `FIND.found_in(rows, otherwise=)` says nothing was found; `ui.column(tag=)` puts a tag beside a cell's text.
