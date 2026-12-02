---
date: 2026-12-02
clusters: [1]
tests_added: 1
suite_tally: "Cluster 1: 1804 pass / 0 fail / 15 skipped (the init directory, alphabetical); 1io 15 pass; docs site 211 pass"
---

lex.ui family K, fix round 2 (re-review R1-1; roadmap decision 69), batch [1io](../../clusters/01-init/batches.md)
extended (1.1888).
- A `@ui.rows` table's cell button acts only on a row the table holds for this tab and person: its handler, and its
  dialog's opening and submit, checked by the table's own `row_key` (as a table's held actions), with or without
  `check=`. A cell's button on a model table is refused at build.
