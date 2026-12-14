---
date: 2026-12-14
clusters: [1]
tests_added: 2
suite_tally: "After round 3: cluster 1 (init, initial_data included) 1975 pass / 0 fail / 15 skipped; docs site 211 pass."
---

lex.ui batch Q, review round 3, batch [1ja](../../clusters/01-init/batches.md) (1.2155-1.2156): a dismissal that
arrives while a `@ui.job` dialog submit is between its send and its run skips `on_dismiss=`, and the write happens
once; the docs say that `disabled=` refuses its submit wherever that handler is used, and that a kept view record
refuses writes until `end` runs or the state expires.
