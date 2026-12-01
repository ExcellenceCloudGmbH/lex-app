---
date: 2026-12-01
clusters: [1]
tests_added: 1
suite_tally: "Cluster 1: 1507 pass / 0 fail / 15 skipped"
---

Fix round 2 of the lex.ui review's batch B1 extends batch [1hi](../../clusters/01-init/batches.md) with 1.1431. A
person change on a tab now also drops every computed var's cache. A tree that has lost its owner record is reset when
it still holds a computed value.
