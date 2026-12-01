---
date: 2026-12-01
clusters: [1]
tests_added: 3
suite_tally: "Cluster 1: 1540 pass / 0 fail / 15 skipped"
---

The review of fix batch B3 led to fix round 1, batch [1hn](../../clusters/01-init/batches.md).
- A file field's check takes the file only when it returns `None`; a returned or raised `ui.Refuse` refuses it in its
  words.
- A dialog's check that hands its decision on to another handler keeps the dialog closed, and the log says so.
- A test now fails when the dialog's decision is read from the failure text again.
