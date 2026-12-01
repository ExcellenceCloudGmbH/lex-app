---
date: 2026-12-01
clusters: [1]
tests_added: 12
suite_tally: "Cluster 1: 1616 pass / 0 fail / 15 skipped"
---

Fix batch B8 of the lex.ui final review (R14, R22, R23; minor R46), batch [1hw](../../clusters/01-init/batches.md).
- `lex reflex check` reads one list of handler decorators kept beside them: `@ui.queue` is no longer reported as an
  undecorated method, and a sibling call to any kind is; the reserved names are said in full (`workspace`).
- The list API's control parameters are lex-app's alone: a model table's or grid's browser filters only on the
  model's fields, `self.api.list` refuses a control parameter as a filter and a page size under one.
- `self.api.create`/`update` send a form's values as lex-app reads them; a record's key is quoted in every path; a
  proxy's page is never shown and a 401 says the sign-in ended.
- Files staged at once share `max_mb` on disk; a dropped area's folder is deleted off the lock; ended processes are
  swept while the server runs; a vanished download is a 404.
