---
date: 2026-12-02
clusters: [1]
tests_added: 1
suite_tally: "Cluster 1: 1788 pass / 0 fail / 15 skipped (alphabetical file order); 1im+1in 24 pass; docs site 211 pass"
---

lex.ui family J, re-review R1-1, batch [1in](../../clusters/01-init/batches.md) extended with 1.1872.
- A step clicked before a search reached the address keeps the visit: the step-move and reconnect tests set the
  page's own `ui.find(query=)` parameters aside; everything else in the address still counts.
