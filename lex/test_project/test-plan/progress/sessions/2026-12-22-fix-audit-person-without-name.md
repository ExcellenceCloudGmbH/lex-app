---
date: 2026-12-22
clusters: [5, 6, 10]
tests_added: "8 new scenarios (6.185-6.188, 5.135-5.136, 10.218-10.219); 6.7 no longer an expected failure"
suite_tally: "the four files 6c, 6y, 5q and 10aj: 11 pass / 0 fail. The full audit and history clusters: 229 pass / 0 fail, 1 skipped, 1 expected failure (3:43)."
---

# Batches 6y, 5q and 10aj — a person without a first and last name

See [6y](../../clusters/06-audit_logging/batches.md), [5q](../../clusters/05-history/batches.md) and
[10aj](../../clusters/10-api_layer/batches.md). 6y resolves BUG-007.

lex-app names a person by first and last name. For an account with neither, that was a single space, so their changes were
recorded as `Initial Data Upload` and their audit entries had a blank author. Now the e-mail address stands in, and the
username without one. The username comes last because a sign-in through Keycloak makes it from a hash of the address.

The history, `api/user/` and the feedback widget's token had rules of their own, which put that username first. All of them
now ask `person_name`, so one person has one name everywhere.

Entries written before the fix are not changed. The history rows' user was right before as well.
