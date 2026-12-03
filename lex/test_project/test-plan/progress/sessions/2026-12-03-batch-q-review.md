---
date: 2026-12-03
clusters: [1]
tests_added: 7
suite_tally: "After round 1: cluster 1 (init, initial_data included) 1962 pass / 0 fail / 15 skipped; docs site 211 pass."
---

lex.ui batch Q, review round 1, batch [1ja](../../clusters/01-init/batches.md) (1.2137-1.2143): a view of
`ui.view_as` that is lost fails closed (its record in the tab's stored state; writes refused, banner cleared, the
person told); lex.ui's reads run while viewing; a job started before a view stops writing; switching closes what is
open; file drops refused while viewing; rules get copied values and fail loudly once; row numbers are used again.
