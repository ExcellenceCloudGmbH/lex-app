---
date: 2026-12-01
clusters: [1]
tests_added: 10
suite_tally: "Cluster 1: 1582 pass / 0 fail / 15 skipped"
---

Fix batch B6 of the lex.ui final review (grants, session robustness, safe targets), batch
[1hs](../../clusters/01-init/batches.md).
- `lex_event(auth=access.requires(access.permission(Model, scope)))` grants by lex-app's Keycloak grants, fresh or
  on a page left open; RFDS's `requires()` (roles a lex-app sign-in never carries) is refused when written; grants
  are refreshed before RFDS's policy; a token without a subject never gets another user's last grants.
- The binding cache keeps no made-up handle and at most 10,000 bindings; a database fault keeps the known person
  or refuses one event with a toast, never the sign-in. An upload reaches a tab only with that tab's sign-in.
- `current_record` and the record dashboard read only for a user granted read on the model.
- One rule for every address a browser is sent to (`links.safe_target`): a path, a query of the page or http(s).
