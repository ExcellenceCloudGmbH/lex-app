---
date: 2026-11-29
clusters: [1]
tests_added: 102
suite_tally: "Cluster 1: 1363 pass / 0 fail / 15 skipped (derived: 1261 of 2026-11-28 + these 102; recorded 2026-12-01)"
---

lex.ui's component roadmap, families A, B and D, as batches in
[batches.md](../../clusters/01-init/batches.md). Written 2026-12-01 (lex.ui review B13, S9-10): the batches were
in the shards, their session record was not.

- **Family A, page lifecycle and feedback** - batches 1fm-1fq, scenarios 1.1186-1.1212, 27 tests: a page drops
  what it showed when the tab opens another, a slow load says so with Try again, the feedback parts, `ui.NotFound`,
  and the leave reset as reviewed.
- **Family B, actions and dialogs** - batches 1fr-1ga, scenarios 1.1213-1.1250, 38 tests: `ui.dialog`,
  `ui.confirm`, a richer `ui.review` and `ui.results`, `exclusive=`, `ui.lines`, `latest=`, a toast's button,
  `ui.menu`/`ui.reveal`, and the review and re-review rulings.
- **Family D, forms and steps** - batches 1gb-1gk, scenarios 1.1251-1.1287, 37 tests: the file field and its
  preview, `ui.repeat`, `visible_when=`, `allow_new=`, `guard=True`, page steps, and the review rulings.
