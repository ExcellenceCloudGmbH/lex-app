---
date: 2026-11-30
clusters: [1]
tests_added: 10
suite_tally: "Cluster 1: 1497 pass / 0 fail / 15 skipped"
---

The lex.ui final review's fix batch B1 landed as batch [1hh](../../clusters/01-init/batches.md): identity on the tab
is the server's (an anonymous page load gets no state; another person's first event starts the tab's state tree over
and ends its runs and process stores), every `/auth/*` page escapes what it echoes and carries its own security
headers, `/auth/logout` signs out only on the dashboard's own POST, and one host registry (`LEX_INSTANCE_HOSTS`)
decides the sign-in, the event socket's origins and who may frame a dashboard.
