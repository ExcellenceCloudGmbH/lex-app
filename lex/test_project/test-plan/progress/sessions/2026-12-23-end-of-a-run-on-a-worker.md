---
date: 2026-12-23
clusters: [8]
tests_added: "18 new scenarios (8.186-8.203), batch 8o"
suite_tally: "celery_async + unit/calculation: 204 pass / 0 fail, 7 skipped; calculations + crud_api + audit_logging + calculation_logging: 546 pass / 0 fail"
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

A second fault: the API refused to calculate a record again after a run that succeeded on a worker, unless some page was open.
The process that waited kept the run in its list of running calculations. It now takes it off when the record shows the end. Where nobody
waited, the run's own audit entry says whether it is over, or the record does (CANCELLED, ABORTED). What an earlier run still
has to say after the next one has started no longer reaches the record.

If the process that waits can't read the result, for example because the database of the results is out of reach, the record used
to end in ERROR while the worker went on. The record now stays in progress until the worker stores the end, and Stop reaches the
run until then.

The recovery also ends the audit entry of a run that was stopped and whose worker is gone (8.197). It stayed open before, and
Calculate could be refused after an edit of the record. It ends the entry also when the edit came first; an entry that has ended
keeps its end.

Two presses at the very same moment can still start two runs, as before.

Both seen with a real worker on v2.5.0, and gone with this change.
