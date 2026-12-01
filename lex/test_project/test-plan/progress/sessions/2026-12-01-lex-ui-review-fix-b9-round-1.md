---
date: 2026-12-01
clusters: [1]
tests_added: 3
suite_tally: "Cluster 1: 1639 pass / 0 fail / 15 skipped"
---

Fix round 1 of batch B9 of the lex.ui final review (review I-1, m-1, m-2), batch
[1hz](../../clusters/01-init/batches.md).
- A browser's row ids are told apart with a set and bounded before and while they are read (a list longer than
  twice the table's tick limit, more distinct ids than it, more than 1,000,000 characters): no event is quadratic.
- A model table's dropdown value is at most 1,000 characters (`data.CHOICE_MOST`); a longer one is ignored.
