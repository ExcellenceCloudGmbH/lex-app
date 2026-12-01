---
date: 2026-12-01
clusters: [1]
tests_added: 1
suite_tally: "Cluster 1: 1680 pass / 0 fail / 15 skipped"
---

Fix round 2 of lex.ui family I2 (re-review R1-1..R1-4), batch [1ig](../../clusters/01-init/batches.md); roadmap
decision 57.
- lex-app's own pages are marked and only they get no opener; a `ui.raw_build` page gets it again.
- A `record=` export built where lex-app knows no page is refused at build.
- Two `ui.keys` regions of one label get distinct ids; the part is named once.
- 1.1681 and 1.1689 assert what they claim.
