---
date: 2026-12-02
clusters: [1]
tests_added: 4
suite_tally: "Cluster 1: 1803 pass / 0 fail / 15 skipped (the init directory, alphabetical); 1io 14 pass; docs site 211 pass"
---

lex.ui family K, fix round 1 (review K; roadmap decision 68), batch [1io](../../clusters/01-init/batches.md) extended
(1.1884-1.1887).
- A keyed item's `opens=` button opens its dialog, and its submit runs, only for an item the list holds (K-1).
- A keyed list's handler placed anywhere else stops the build, naming both places (K-2); `picks.forget` on rebuild.
- `otherwise=` fills `{text}` only; hidden rows documented as reaching the browser.
- The family K session's tally (1777/14) came from a file list that left out `init/initial_data/`; replaced here
  by this round's run of the whole directory.
