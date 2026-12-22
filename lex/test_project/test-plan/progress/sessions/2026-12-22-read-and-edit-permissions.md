---
date: 2026-12-22
clusters: [2, 4, 5, 6, 13, 14]
tests_added: "137 new scenarios (2.135-2.138, 2.143-2.181, 4.280-4.282, 5.130-5.139, 6.189-6.197, 13.53-13.79, 14.87-14.131), batches 2o, 2p, 2q, 2r, 4ai, 5p, 6z, 13k, 13l, 14m, 14n, 14o and 14p"
suite_tally: "see the pull request: the last run covers clusters 1 to 14 on SQLite and on PostgreSQL 18"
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

[Batch 14o](../../clusters/14-queries/batches.md) covers BUG-061: in a history table every version is
judged by its own values. The fix is the one made on the history branch; the tests ask the grid, the GET
list, a filtered request, `as_of` and a record's own history, in both directions.

[Batch 13k](../../clusters/13-exports/batches.md) resolves BUG-062. An export holds the records and fields
the caller may both read and export. A cell is blank where its record hides the field, as the per-record
mask did before; a grid export leaves out a column no record shows, as its uniform mask did. A record that
may be read but not exported keeps its keys, as 4.40 pins.

[Batch 14p](../../clusters/14-queries/batches.md) and [batch 4ai](../../clusters/04-permissions/batches.md)
resolve BUG-063 to BUG-066, found in the review of batch 14n: records hidden by an overridden `can_read`,
names an export's filter tree accepted, what the global search looks at, and the SharePoint file endpoints.
An order by a model's own relation key works again, and a request judges the records of a model once.

[Batch 2o](../../clusters/02-crud_api/batches.md) resolves BUG-067 to BUG-071: what `permission_edit` decides
about a change, and what a refusal, a link and an audit entry tell. 6.52 now also reads what the entries of a
failed batch say.

[Batch 5p](../../clusters/05-history/batches.md) resolves BUG-072 and BUG-073: the corrections of a version,
serializers and models with code of their own, and models whose key is not called `id`.

[Batch 13l](../../clusters/13-exports/batches.md) resolves BUG-074: an export column is a field, a property, what a
serializer gives out, or a method the model names in `lex_export_methods`. BUG-075 and BUG-076 are in batch 2o: a rule in
`can_read`, and records of inheriting models.

[Batch 2p](../../clusters/02-crud_api/batches.md) resolves BUG-077: a serializer's field is judged by the model field its
`source` names. [Batch 6z](../../clusters/06-audit_logging/batches.md) resolves BUG-078: what an audit entry says beside
its payload, also in exports. 13.74 to 13.79 add to batch 13l, among them BUG-079.

[Batch 2q](../../clusters/02-crud_api/batches.md) resolves BUG-080: a related record is judged by its own rule however a
serializer shows it. It also sends whole forms back through `@add_permission_checks`, and reads audit entries of models
whose serializer can't be built without a request.

[Batch 2r](../../clusters/02-crud_api/batches.md) resolves BUG-082: an update keeps the key of its record. 6.196, 6.197 and
14.130 ask for what the frontend asks for by itself, among it the entries of one record in the audit log.
