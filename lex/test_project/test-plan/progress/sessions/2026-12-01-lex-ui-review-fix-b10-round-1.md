---
date: 2026-12-01
clusters: [1]
tests_added: 5
suite_tally: "Cluster 1: 1657 pass / 0 fail / 15 skipped"
---

Fix round 1 of batch B10 of the lex.ui final review (review I-1, I-2, m-1, m-2, m-3), batch
[1ib](../../clusters/01-init/batches.md).
- A guarded form's navigation waits on the server until the page has re-taken the form's snapshot (a script waits
  two frames and calls back `State.ui_go`); an unguarded form's goes at once; only navigations wait.
- `expand=` details are a loop for the fixed-words check; the refusal names a Var label readably; a button's values
  bind as Reflex binds them (keyword-only parameters; `*args` refused).
