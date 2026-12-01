---
date: 2026-12-01
clusters: [1, 8]
tests_added: 3
suite_tally: "1ih 3 pass / 0 fail (all three failed at 14d79280); docs site 210 pass; test_plan_aggregates 13 pass; the whole cluster after the B12 fix round that follows: see 2026-12-01-lex-ui-review-fix-b12-round-1.md"
---

Fix batch B13 of the lex.ui final review, the last (R54, R55, R60), batch
[1ih](../../clusters/01-init/batches.md).
- A `@ui.rows` table whose filtered column holds more than 50 values shows its rows: that column's dropdown is left
  out with one logged warning, a choice on it is let go, the dropdown returns under 50 (R60, decision S6-DC2).
- Docs (R54): every older core part's page says when not to use it and the way out to raw Reflex (S8-9); the S8,
  S6-17, S10-9 and parked docs findings; full docstrings for the guard helpers, `ui.workspace`, `ui.testing`; the
  docs sandbox refuses what `self.api.list` refuses; the docs-site CI sets `PROJECT_ROOT`.
- Test plan (R55): `test_plan_aggregates.py validate` reads two-letter files and is clean. 1dg and cluster 8's
  8aa-8ad recorded; 1ad's two colliding batches renumbered by a fixed offset (1.247-1.302 -> 1.1753-1.1808, the
  theme follower's 1.283-1.294 -> 1.1809-1.1820); letters ic, if, ig reserved for the branches holding them; twenty
  stale "Tests landed" counts corrected; the families A-F sessions written
  ([A, B, D](2026-11-29-lex-ui-families-a-b-d.md), [C, E, F](2026-11-30-lex-ui-families-c-e-f.md)).
