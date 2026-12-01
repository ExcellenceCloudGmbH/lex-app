---
date: 2026-12-01
clusters: [1]
tests_added: 9
suite_tally: "Cluster 1: 1604 pass / 0 fail / 15 skipped"
---

Fix batch B7 of the lex.ui final review, fix round 1, batch [1hv](../../clusters/01-init/batches.md).
- A follow is marked once per visit, however often its load runs again (a reconnect, Try again).
- A calculation run view ticks its own read (`watch`), paused unless a shown run goes; a failed or refused reading
  is said in the view with the last values kept; a live refresh never ends the visit on the error page.
- One `stop_on_leave` run of a job per tab: a new visit's start waits for the last one, or is refused in words.
- A left page's state is reset after every write: a job's through `self.state(...)`, and its `on_end`'s (S3-11).
