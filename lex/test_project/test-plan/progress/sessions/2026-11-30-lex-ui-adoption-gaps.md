---
date: 2026-11-30
clusters: [1]
tests_added: 18
suite_tally: "Cluster 1: 1475 pass / 0 fail / 15 skipped"
---

Family G landed as batch [1hf](../../clusters/01-init/batches.md): a reviewed job may be a table's `needs=` or group
action (the review gets the server-checked rows, its key binds to them and they are checked again at the start),
`ui.review(summary_writes=True)` lets a summary write its own state as the review opens, `ui.stat(tone=)` and
`ui.help` made of lines, text or a state list.

Fix round 1: the key is bound to the rows in sorted order and to the table, the review's end is asserted through the
public entry point, and the untested table-action paths (forged group, no key, another table, spent key, `needs="one"`
with two ticks) are covered; `ui.help` checks what a `ui.each` makes; a summary may not write `ui_` fields.
