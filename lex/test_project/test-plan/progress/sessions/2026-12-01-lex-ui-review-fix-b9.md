---
date: 2026-12-01
clusters: [1]
tests_added: 10
suite_tally: "Cluster 1: 1626 pass / 0 fail / 15 skipped"
---

Fix batch B9 of the lex.ui final review (R27, R28, R29, R30, R31; minor R42, R50), batch
[1hx](../../clusters/01-init/batches.md).
- An open row's details are read again whenever the rows are (reread, `ui.refresh`, reopen, every live refresh);
  a failed live refresh is logged with the reference it shows.
- A self-searching handler's rows are kept once per search shown, not per search typed.
- Every exported column has its own header ("Currency (Commit)", "Value (2)"); `group_cells=` functions get
  Decimals and dates.
- Group rows are keyed by a digest; tick, group and dropdown values of any length are checked against the rows,
  never cut; the header tick sends and counts only the page's tickable rows; a tags search folds accents;
  `OutcomeView.load` keeps only `workspace=` jobs.
