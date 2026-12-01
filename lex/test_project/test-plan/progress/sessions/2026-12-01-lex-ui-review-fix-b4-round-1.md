---
date: 2026-12-01
clusters: [1]
tests_added: 3
suite_tally: "Cluster 1: 1553 pass / 0 fail / 15 skipped"
---

The review of fix batch B4 led to fix round 1, batch [1hp](../../clusters/01-init/batches.md).
- A date and time with an offset at the edge of year 1 or 9999 is refused at its field instead of failing.
- A datetime field sent back unchanged arrives exactly as it started: seconds, fraction, and the right one of a
  repeated autumn hour.
- A table that keeps its filters in the browser ignores a hostile stored value and opens.
- 1.1472's "nothing staged" check can now fail.
