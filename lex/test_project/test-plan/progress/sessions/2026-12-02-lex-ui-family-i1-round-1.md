---
date: 2026-12-02
clusters: [1]
tests_added: 16
suite_tally: "Cluster 1: 1759 pass / 0 fail / 15 skipped in directory, alphabetical and reversed file order (after the I2 fix round 2 merge); docs site 211 pass; 1ik 16 pass, all 16 failing at 84b4b2f7"
---

Fix round 1 of lex.ui family I1, from its review (I1-1..I1-6, M1-M11; roadmap decision 60), batch
[1ik](../../clusters/01-init/batches.md).
- A dialog listed in `overlays=` opens only as its handler's follow-up, and its submit spends the one-time key, also
  without `check=` and in a backend that only learned the page as it started; its values stay on the server.
- lex.ui's box group is `_ack`; a live form reached by a navigation runs its handlers from the first change;
  `max_length` counts a line break as one.
- The review's minors: rows past `max=`, a timer per live form, repeat cells and counters from the state, follow-ups
  matched by name, a live handler in a dialog, a review's boxes again at Confirm, a big file field's own area, a
  dialog title that is never empty.
- The init cluster passes in any file order: a `ui.testing.Harness` puts back the process's start verdicts when it
  closes.
- 1if's 1.1642 now tests that a follow-up dialog must be on the tab's page; 1.1643/1.1644 send `dialogs.TICKS`.
