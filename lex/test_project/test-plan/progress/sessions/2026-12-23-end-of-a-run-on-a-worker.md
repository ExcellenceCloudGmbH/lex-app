---
date: 2026-12-23
clusters: [8]
tests_added: "7 new scenarios (8.186-8.192), batch 8o"
suite_tally: "celery_async, test_8o: 7 pass / 0 fail"
---

# Batch 8o: the record after a run on a Celery worker

[Batch 8o](../../clusters/08-celery_async/batches.md). After a calculation that failed on a worker its record showed ERROR
without a reason, and without what the calculation or anybody else had stored during the run. The worker had stored all of it.
Then the process that waited for the run saved its own copy of the record, from before the run.

It now stores the state and the reason alone, and only where no end is stored. The worker also stores what the calculation
had set on the record without saving it, because a failed run without Celery keeps that too. Where the database refuses those
values, the state and the reason are stored without them.

A field that both the run and somebody else changed gets the run's value, as without Celery. In v2.5.0 a failed
run that nobody waited for left the other person's value.

8.148 expected the write of a failed run to be gone and called that a rollback. Its model is not atomic, so nothing was rolled
back: it was this fault. The test now expects the write to stay, and the columns it is about to be unchanged, as before.

It was seen with a real worker on v2.5.0, and gone with this change.
