---
date: 2026-12-02
clusters: [1]
tests_added: 1
suite_tally: "Cluster 1: 1805 pass / 0 fail / 15 skipped (the init directory, alphabetical); 1io 16 pass; docs site 211 pass"
---

lex.ui family K, fix round 3 (re-review R2-1; roadmap decision 70), batch [1io](../../clusters/01-init/batches.md)
extended (1.1889).
- A table cell's button is checked by the table's own key (`key="code"`), and by `row["id"]`, the same key in the
  browser; it was fixed to `id`.
