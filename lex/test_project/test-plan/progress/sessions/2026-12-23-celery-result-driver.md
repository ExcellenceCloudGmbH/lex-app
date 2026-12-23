---
date: 2026-12-23
clusters: [8]
tests_added: "3 new scenarios (8.183-8.185), batch 8n"
suite_tally: "8n 3 pass (all 3 fail on v2.5.0); celery_async on PostgreSQL 178 pass, 7 skip (opt-in broker and recovery-beat tests), 0 fail"
---

# Batch 8n: Celery's result store names its driver

[Batch 8n](../../clusters/08-celery_async/batches.md). `settings.CELERY_RESULT_BACKEND` was `db+postgresql://...`, with
no driver. SQLAlchemy 2.1 answers that with psycopg, and lex-app installs psycopg2 only. With `CELERY_ACTIVE` on, a
worker stopped at start and the web process failed before it sent the task, so each calculation ended in ERROR with
"No module named 'psycopg'". The address now names psycopg2.

The broker tests of 8k did not see it, because they keep results in Redis as well. 8n loads the driver from lex-app's own
settings with the installed packages, so the next pin of SQLAlchemy or psycopg2 that does not fit fails there.

A `CELERY_RESULT_BACKEND` in the environment is read by Celery itself and wins over the setting. lex-app does not touch it,
so an address without a driver there fails as before.
