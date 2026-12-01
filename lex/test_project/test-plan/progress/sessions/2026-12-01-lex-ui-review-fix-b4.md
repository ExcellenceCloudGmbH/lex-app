---
date: 2026-12-01
clusters: [1]
tests_added: 10
suite_tally: "Cluster 1: 1550 pass / 0 fail / 15 skipped"
---

Fix batch B4 of the lex.ui final review (form values), batch [1ho](../../clusters/01-init/batches.md).
- A number, an amount and a percent are read by one ASCII grammar (at most 30 digits before the point, 12 after,
  no exponent, no `_`): "1e10000000", which had frozen a worker, is refused at the field in under a millisecond.
- A year, a day and a date and time take one form each; a date and time is read, and its start shown, as the app's
  wall time.
- A choice whose options come from a state field holding nothing accepts nothing (unless `allow_new=True`).
- lex.ui's own event numbers, the sign-in hand-off counter and date filters take ASCII digits and ignore anything
  else instead of failing.
