---
date: 2026-12-22
clusters: [14]
tests_added: "12 new scenarios (14.87-14.98), batch 14m"
suite_tally: "queries, crud_api and exports together: 201 pass, 7 xfail, 0 fail (SQLite). Batch 14m also runs on PostgreSQL 18: 10 pass, 7 xfail. Without the fix 8 of its 10 passing tests fail on both databases"
---

# Batch 14m: pages of a sorted list repeat and lose no rows

[Batch 14m](../../clusters/14-queries/batches.md). The grid added the primary key to its order
only when there was no sort. Sorted by a column with repeated values, PostgreSQL may arrange equal
rows differently for every page, so some rows came twice and others never. Every paged order now
ends with a unique key: the primary key for rows, the group's own column for groups.

SQLite keeps equal rows in place, so the tests read the ORDER BY of the page query as well as the
rows. On PostgreSQL 18, 14.87 also fails on the rows themselves without the fix.

14.97 and 14.98 record BUG-059: a field that `permission_read` hides on some rows only still
influences totals, groups, pivots, filters and ordering.
