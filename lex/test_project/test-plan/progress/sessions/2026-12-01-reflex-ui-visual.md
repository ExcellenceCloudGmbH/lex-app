---
date: 2026-12-01
clusters: [1]
tests_added: 7
suite_tally: "Cluster 1: 1646 pass / 0 fail / 15 skipped"
---

The lex.ui visual pass, batch [1ic](../../clusters/01-init/batches.md). Every lex.ui part is now drawn like the lex.ui
explainer's drawings, while keeping RFDS's colours:
- A table's filters, chips, switch, row count and actions sit on one centred line, and every control's name stands
  beside it.
- A status word without `tones=` takes the tone its meaning has, and is drawn as a pill.
- A queue is drawn as a table. A card shows its facts as label and value pairs.
- Switches, file fields, key figures, notices, group rows, number headers and record pages follow the drawings,
  using RFDS tokens.
