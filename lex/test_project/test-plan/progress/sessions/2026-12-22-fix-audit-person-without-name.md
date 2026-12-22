---
date: 2026-12-22
clusters: [6]
tests_added: "4 new scenarios (6.176-6.179); 6.7 no longer an expected failure"
suite_tally: "6w and 6c: 7 pass / 0 fail. Nine test files around it (6a, 6c, 6i, 6s, 6v, 6w, 10ae, 4ab, 5j) pass; the full audit cluster was not run."
---

# Batch 6w — a person without a first and last name

See [6w](../../clusters/06-audit_logging/batches.md). It resolves BUG-007.

lex-app names a person by first and last name. For an account with neither, that was a single space, so their changes were
recorded as `Initial Data Upload` and their audit entries had a blank author. Now the e-mail address stands in, and the
username without one. The username comes last because a sign-in through Keycloak makes it from a hash of the address.

Entries written before the fix are not changed. The history rows' user was right before as well.
