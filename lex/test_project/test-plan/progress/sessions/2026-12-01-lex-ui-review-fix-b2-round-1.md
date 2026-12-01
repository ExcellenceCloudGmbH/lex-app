---
date: 2026-12-01
clusters: [1]
tests_added: 7
suite_tally: "Cluster 1: 1523 pass / 0 fail / 15 skipped"
---

The review of fix batch B2 led to fix round 1, batch [1hk](../../clusters/01-init/batches.md).
- A documented `ui.raw_build` page now builds under Reflex's own compile: routes are compared as Reflex keys them.
- Every page the app holds is learned in every server process, `app.add_page` and `@rx.page` pages included. This
  happens when the server makes the app, and again on a reconnect.
- Once a page fails as the app starts, a lex.ui handler that no page shows is refused.
- A backend keeps no page tree.
- A table embedded outside the page function is refused on a page with `requires=`.
- One test starts a backend in its own process, as production does.
