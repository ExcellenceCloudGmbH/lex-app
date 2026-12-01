---
date: 2026-12-01
clusters: [1]
tests_added: 9
suite_tally: "Cluster 1: 1595 pass / 0 fail / 15 skipped"
---

Fix batch B7 of the lex.ui final review (long work's lifecycle), batch
[1hu](../../clusters/01-init/batches.md).
- A follow (`ui.follow`) places and removes only its own running mark: a page whose tab ran the job itself while it
  followed ends with nothing marked running, and its leave reset is no longer held back.
- A `stop_on_leave` job is claimed per visit: started again in a new visit while the last run still stops, it runs.
- A `ui.calculation` run's view follows its run from the browser (a live part's 2 s ticker re-reading the page's
  load): no job, no jobs-pool thread; going from one run's address to another watches the second to its end.
- A queue's statuses stay in one process (ruled); the tab's stored running mark hides Start, Continue and Retry and
  the server refuses a queue start while it is on, so a reconnect to another process never runs rows twice. The
  start-up warning names queues and review keys too. Lines and queue rows leave with the clock and sign-out.
- Model table classes are named by a digest of what they are; a job step's merge writes all of its fields or none.
