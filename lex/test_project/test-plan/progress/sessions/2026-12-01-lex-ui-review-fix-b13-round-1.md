---
date: 2026-12-01
clusters: [1]
tests_added: 1
suite_tally: "Cluster 1: 1742 pass / 0 fail / 15 skipped (after merging the visual branch, families I1 and I2 with its fix round); docs site 211 pass, also with PROJECT_ROOT an empty no_project"
---

Fix round 1 of the lex.ui final review's batch B13, from its review (I-1, m-1, m-2, m-3), batch
[1ij](../../clusters/01-init/batches.md).
- The docs CI's empty project is named `no_project`: its folder name is the project's Django app label.
- Stop only for a job whose own run can stop: a loop over a generator method of the state is no yield.
- "When not to use it" and "The way out to raw Reflex" on the remaining docs pages.
- 1ad's renumbered tests carry their scenario numbers in their method names.
