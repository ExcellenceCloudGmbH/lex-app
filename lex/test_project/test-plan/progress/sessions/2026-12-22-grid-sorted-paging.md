---
date: 2026-12-22
clusters: [4, 14]
tests_added: "26 new scenarios (14.87-14.112), batches 14m and 14n"
suite_tally: "queries, crud_api, exports and permissions on SQLite: 398 pass, 1 fail (4.92, the global search, which needs PostgreSQL and fails the same without the change), test_4n not collected (reflex_enterprise is not installed). Batches 14m and 14n on PostgreSQL 18: all pass"
---

# Batches 14m and 14n: whole pages, and fields hidden on some records

[Batch 14m](../../clusters/14-queries/batches.md). The grid added the primary key to its order
only when there was no sort. Sorted by a column with repeated values, PostgreSQL may arrange equal
rows differently for every page, so some rows came twice and others never. Every paged order now
ends with a unique key: the primary key for rows, the group's own column for groups. SQLite keeps
equal rows in place, so the tests read the ORDER BY of the page query as well as the rows.

[Batch 14n](../../clusters/14-queries/batches.md) resolves BUG-059. A list may use a field to
filter, order, group, pivot or total only when the caller may read it on every record they may
read. The read filter's own pass over the records collects the answer, once per request, and a
request that uses no such field reads what it read before. Eight older tests that count value lists
per record now switch `LEX_SEC_FILTERS` off, because the default refuses those columns.
