---
date: 2026-11-30
clusters: [1]
tests_added: 9
suite_tally: "Cluster 1: 1506 pass / 0 fail / 15 skipped"
---

The review of fix batch B1 led to fix round 1, batch [1hi](../../clusters/01-init/batches.md). A run of the last
person is now kept off the tab on every path, also from another backend process. An anonymous session runs no event.
The `GET /auth/logout` page's button signs out by a per-session token and goes on to Keycloak. The owner record is
written by every event. The tab's shared-state links end with the person, and an empty subject counts as nobody. One
host registry now reads both `LEX_INSTANCE_HOSTS` and the `LEX_<ROLE>_HOSTS` lists.
