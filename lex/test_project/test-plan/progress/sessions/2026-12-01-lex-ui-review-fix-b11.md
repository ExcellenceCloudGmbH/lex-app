---
date: 2026-12-01
clusters: [1]
tests_added: 13
suite_tally: "Cluster 1: 1652 pass / 0 fail / 15 skipped (reversed and shuffled file orders: 1630 pass / 0 fail / 14 skipped each)"
---

Batch B11 of the lex.ui final review (R35, R36, R38), batch [1ia](../../clusters/01-init/batches.md).
- `ui.testing` behaves as a browser tab does: a fresh tab per `Harness`/`run`/`rows`/`search`, forgotten when the
  next one opens; `run` awaits every hand-on; arguments cross JSON; the router's token is the tab id and the page
  its route; one Harness at a time, with `h.tab(user=...)` and `h.sign_in(...)`; `h.events`, `h.sent` and
  `result.events` are public; a grant without its scope is refused.
- The suite runs in any file order: a harness's forked registry is merged back on close ("Invalid path"), the E2E
  helper builds the URLconf under its converter patch, 1.980 no longer leaves a declared page behind.
- The 1.1316 rewrite through public entry points found a real race: RFDS's data-table builder was read outside the
  swap's lock, so two builds at once could leave lex.ui's builder in place; it is read under the lock now.
