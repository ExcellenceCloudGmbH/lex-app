---
date: 2026-12-02
clusters: [1]
tests_added: 5
suite_tally: "Cluster 1: 1764 pass / 0 fail / 15 skipped (alphabetical file order); 1il 5 pass"
---

Fix round 2 of lex.ui family I1, from its re-review (R1-1..R1-4; roadmap decision 62), batch
[1il](../../clusters/01-init/batches.md).
- A check-less follow-up dialog opens through another page's button only with the values written in the page; a
  button passing page values is refused at build.
- A dialog's live handler runs only for the dialog open in the tab, for its person, with the server's values.
- A dialog's guarded submit runs without its values in `ui_running`; the pending follow-up is tested bound to its
  person.
