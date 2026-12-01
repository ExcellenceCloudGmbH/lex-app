---
date: 2026-12-01
clusters: [1]
tests_added: 3
suite_tally: "Cluster 1: 1572 pass / 0 fail / 15 skipped"
---

Fix round 1 of fix batch B5 of the lex.ui final review, batch [1hr](../../clusters/01-init/batches.md).
- The same reviewed job event sent twice while the first start waits for its claim is ignored; the first runs.
- A Confirm told "... is running" because the job's own run goes is a toast only, never left as the job's failure.
- A plain table button that passes `view` itself builds; tables.md's before/after example sits after its list.
