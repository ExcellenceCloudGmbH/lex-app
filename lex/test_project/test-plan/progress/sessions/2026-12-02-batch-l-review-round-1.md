---
date: 2026-12-02
clusters: [1]
tests_added: 4
suite_tally: "Cluster 1: 1805 pass / 0 fail / 15 skipped (alphabetical, as pytest collects the directory); 1ir+1is+1it 16 pass; docs site 211 pass"
---

lex.ui batch L, review round 1 (review L: L-1, m-1..m-3), batch [1it](../../clusters/01-init/batches.md).
- Every field kind with a state value, in every form lex.ui draws, compiles with each state declared where it is
  read; every client state lex.ui draws goes through `held_in_browser`. L-1's flags (field_rows, a dialog) were reads
  in mount effects of components that declare the state: no crash, confirmed in a browser; the compile check now
  tells such a read from a render-time one.
- `ui.column(related=)`: a field the person may not see, a failing function and an unreadable record keep the name;
  sort and search stay the key's and the model's own text columns, documented.
