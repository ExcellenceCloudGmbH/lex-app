---
date: 2026-12-01
clusters: [1]
tests_added: 1
suite_tally: "Cluster 1: 1679 pass / 0 fail / 15 skipped"
---

Fix round 1 of lex.ui family I2 (review I2-1..I2-4, M1-M10), batch [1ig](../../clusters/01-init/batches.md); roadmap
decision 56.
- A leave through a raw page owes the left lex.ui page's reset until the tab opens a page lex.ui knows.
- A record-bound export's file is dropped only by its card's own page on another record.
- The stored= docs example reads `self.api.file`'s `{"data"}` and runs in the docs-site tests; the layout test counts
  `ui.find`'s tag.
- `ui.keys` uses RFDS's hotkey region, reserved keys and the person's single-key preference; a picked handler takes
  exactly the key and the value; the browser's mark split decides by the match's place; a failed claims verification
  is kept 30 s; lex-app's own pages get no opener.
