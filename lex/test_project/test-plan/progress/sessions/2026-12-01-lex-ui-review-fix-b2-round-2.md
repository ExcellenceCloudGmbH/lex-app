---
date: 2026-12-01
clusters: [1]
tests_added: 5
suite_tally: "Cluster 1: 1528 pass / 0 fail / 15 skipped"
---

The re-review of fix batch B2 led to fix round 2, batch [1hl](../../clusters/01-init/batches.md).
- lex-app no longer builds page functions on the server's event loop: under uvicorn, a page that reads the database
  is learned normally.
- The first event learns the app's pages when the server did not.
- In refusal mode, a job's `on_end=` and a review summary's `then=` still run, and so does an action a raw page
  sends.
- Embeds made outside any page are held only weakly.
