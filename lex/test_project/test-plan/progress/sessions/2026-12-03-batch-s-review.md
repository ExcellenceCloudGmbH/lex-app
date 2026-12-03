---
date: 2026-12-03
clusters: [1]
tests_added: 3
suite_tally: "Cluster 1 (lex/test_project/tests/init, initial_data included): 1873 pass / 0 fail / 15 skipped; 1iw 21 pass; docs site 211 pass"
---

lex.ui batch S merged into feat/reflex-ui-lifecycle with batch T's review round, then the three Minors of review S,
batch [1iw](../../clusters/01-init/batches.md) (1.2048-1.2050).
- A guarded page's answer belongs to the connection it was given on: a reload waits for a fresh one.
- A `lex_page` requirement that is no permission string is refused when declared; every guarded page is answered.
- A page load reads the person's grants once; RFDS's copy is filled in the same event.
