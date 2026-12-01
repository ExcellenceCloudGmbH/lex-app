---
date: 2026-11-30
clusters: [1]
tests_added: 87
suite_tally: "Cluster 1: 1450 pass / 0 fail / 15 skipped (derived: 1363 + these 87; the family F fix round's session then records 1457)"
---

lex.ui's component roadmap, families C, E and F, as batches in
[batches.md](../../clusters/01-init/batches.md). Written 2026-12-01 (lex.ui review B13, S9-10): the batches were
in the shards, their session record was not.

- **Family C, tables** - batches 1gl-1gs, scenarios 1.1288-1.1319, 32 tests: column details, `total_row=`,
  selection with toolbar actions, groups, row details, chips and switches, remembered filters, cards, and the
  review rulings and follow-ups.
- **Family E, long work** - batches 1gt-1gy, scenarios 1.1320-1.1356, 37 tests: `@ui.queue` and
  `ui.queue_table`, live sections and tables, `ui.follow`, `ui.export`, and the review and final-review rulings.
- **Family F, raw Reflex and lex.ui together** - batches 1gz-1hd, scenarios 1.1357-1.1374, 18 tests:
  `ui.opens`/`ui.asks`, `ui.embed` of any part, raw code reaching lex.ui's server pieces, raw events handed on,
  group cells and hidden columns. Its fix round is
  [2026-11-30-lex-ui-family-f-fix-round](2026-11-30-lex-ui-family-f-fix-round.md).
