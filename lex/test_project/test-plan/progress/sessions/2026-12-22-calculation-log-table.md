---
date: 2026-12-22
clusters: [15]
tests_added: "12 new scenarios (15.90-15.101), batch 15s"
suite_tally: "cluster 15: 103 pass"
---

# Batch 15s: the calculation log follows the read rights of its record

[Batch 15s](../../clusters/15-calculation_logging/batches.md) resolves BUG-081. The table `calculationlog` shows a log where
the calculation-log tree and its PDFs show it. The three ask one function, which judges each model once for all of its records
that have a log.
