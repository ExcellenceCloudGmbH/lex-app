---
date: 2026-12-01
clusters: [1]
tests_added: 9
suite_tally: "Cluster 1: 1516 pass / 0 fail / 15 skipped"
---

Final review fix batch B2 is batch [1hj](../../clusters/01-init/batches.md). Everything lex-app builds is now learned as
the app starts, in every server process: `main()`, the models' dashboard hooks, the frame's header and the
`ui.raw_build` pages join the `@ui.page` and raw pages. A part that fails then is logged, and what it held is refused.
Tables embedded in a `@ui.page` follow its `requires=`, and `ui.opens` works in `ui.each`. The tests simulate a
production backend that never compiles. Test 1.1410 now asserts the learning it named.
