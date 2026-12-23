---
date: 2026-12-23
clusters: [7, 8]
tests_added: "7 new scenarios (7.279-7.283, 8.204-8.205), batches 7y and 8p"
suite_tally: "calculations + celery_async + unit/calculation: 439 pass / 0 fail, 7 skipped; audit_logging + crud_api + calculation_logging + signals_ws + history: 449 pass / 0 fail, 1 skipped, 2 xfailed"
---

# Batches 7y and 8p: the reason a record shows is its last run's

[Batch 7y](../../clusters/07-calculations/batches.md), [batch 8p](../../clusters/08-celery_async/batches.md). Nothing ever took
`calculation_error_message` or `error_message` off a record. After a run that failed or was stopped, a later success still
showed the old reason, for example "Calculation cancelled by user". Only scheduled jobs cleared it (7.277).

A new run now clears both fields where it starts: where the server marks the record, and where code saves it IN_PROGRESS, on its
own or inside another calculation. They get the value a new record has. The history keeps the reason at the run it belongs to.

A value that code puts there in the very save that starts the run is cleared too, except on a new record. What `calculate`
itself sets stays, as before. Records that already show an old reason lose it with their next run.
