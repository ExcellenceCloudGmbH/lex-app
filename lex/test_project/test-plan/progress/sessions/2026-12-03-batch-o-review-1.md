---
date: 2026-12-03
clusters: [1]
tests_added: 7
suite_tally: "Cluster 1 (lex/test_project/tests/init, initial_data included): 1942 pass / 0 fail / 15 skipped; 1iz 18 pass (six of the seven new fail at e5e017a7, 1.2122 is a guard); docs site 211 pass"
---

lex.ui batch O, review round 1 (review-O.md: 0 Critical, 1 Important, 6 Minor), batch
[1iz](../../clusters/01-init/batches.md), 1.2117-1.2123.
- O-1: a `once=True` write spends its opening's key and ends every armed start of its submit when it is recorded; the
  write refuses a written opening -- a job write started in the window runs once.
- O-2: a dialog reads from its load's dispatch (`ui_dialog_reading`), not from the load's start.
- O-3, O-4: a disabled option is refused as typed text too; only digests are stored, never its reason.
- O-5: `opens_after=` is built for a form's and a dialog's submit, a dialog's button and its load.
- O-6: the process-wide snapshot cap is pinned; O-7: a reviewed value is never pickled past its limit.
