---
date: 2026-12-01
clusters: [1]
tests_added: 4
suite_tally: "Cluster 1: 1586 pass / 0 fail / 15 skipped"
---

Fix batch B6, fix round 1 of the lex.ui final review (review M1-M4), batch
[1ht](../../clusters/01-init/batches.md).
- A database fault honours a sign-in only within five minutes of its last check; a binding whose sign-in ended is
  never kept signed in because its revoke could not be written.
- At most 50 bindings per person, their own oldest first; a binding an event or its job runs for is never evicted.
- Only lex.ui's own uploads are noted by the upload guard: raw Reflex upload handlers are neither counted nor held.
- RFDS's requires() is refused anywhere in a lex_event auth expression (all_of, a project's own wrapper).
