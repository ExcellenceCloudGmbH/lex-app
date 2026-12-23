"""How a calculation on a Celery worker leaves its record, and the process that waited for it.

Intent
------
Where a calculation runs is no matter for its record: after a run that failed or was cancelled the record holds the state,
the reason and what the calculation had set until then, with Celery as without it. The process that started the run waits
for it with a copy of the record from before. It must not store that copy: the worker has stored the end already, and where
it has not (it died, or was never reached) the state and the reason are all that is missing.

A worker is another process. Here a task gets copies of its arguments, as through the broker, and a list of running
calculations of its own; Celery runs it at once.

Cluster 8o -- scenarios 8.186-8.192. Type: I.
Covers: lex/core/models/CalculationModel.py (calculate_hook, _end_run_on_worker),
        lex/lex_app/celery_tasks.py (CallbackTask).
Run: python -m lex pytest lex/test_project/tests/celery_async/test_8o_end_of_a_run_on_a_worker.py -v
"""

from __future__ import annotations

import os
import pickle
from unittest import mock

import pytest
from celery.app.task import Task
from celery.backends.base import DisabledBackend
from celery.exceptions import TaskRevokedError

from lex.core.models.CalculationModel import CalculationCancelled, CalculationModel
from lex.core.signals.ActiveCalculationStateStore import ActiveCalculationStateStore
from lex.lex_app.celery import app as celery_app
from lex.lex_app.celery_tasks import FireAndForget
from lex.test_project.tests._e2e_test_case import E2ETestCase

from .models import ALL_MODELS, AuditCeleryChild, AuditDecoratedFailingCalc, AuditReferringCalc, AuditUndecoratedCalc

pytestmark = pytest.mark.celery_async

RUNNING, ERROR, CANCELLED = CalculationModel.IN_PROGRESS, CalculationModel.ERROR, CalculationModel.CANCELLED


def _on_a_worker(task, args=None, kwargs=None, **options):
    """``Task.apply_async`` with a worker that is done at once."""
    args, kwargs = pickle.loads(pickle.dumps((args or (), kwargs or {})))
    with mock.patch.object(ActiveCalculationStateStore, "_state_map", {}), \
            mock.patch.object(type(task), "backend", DisabledBackend(app=celery_app)):
        return task.apply(args, kwargs, throw=False)


class TestCluster08o_EndOfARunOnAWorker(E2ETestCase):
    """8.186-8.192: the record after a run that did not succeed."""

    e2e_models = [*ALL_MODELS, AuditUndecoratedCalc, AuditDecoratedFailingCalc, AuditCeleryChild, AuditReferringCalc]

    def _run(self, calculate, *, celery=True, send=_on_a_worker) -> AuditUndecoratedCalc:
        """The record as it is stored after its calculation ``calculate(record)`` has raised."""
        row = AuditUndecoratedCalc.objects.create(name="Run")
        with mock.patch.object(AuditUndecoratedCalc, "calculate", calculate), mock.patch.object(Task, "apply_async", send), \
                mock.patch.dict(os.environ, {"CELERY_ACTIVE": str(celery).lower()}):
            row.is_calculated = RUNNING
            with self.assertRaises(Exception):
                row.save()
        return AuditUndecoratedCalc.objects.get(pk=row.pk)

    # -- 8.186 ------------------------------------------------------------------------------
    def test_8_186_a_failed_run_leaves_the_same_with_celery_and_without(self) -> None:
        """
        Scenario 8.186: a calculation sets a field of its record, saves it or not, and then fails or is cancelled.
        Given: the same record and calculation, with Celery and without.
        When:  it is calculated.
        Then:  each time the record holds the state, the reason and the field, and its history ends with just that.
        """
        for error, state in ((ValueError("the reason"), ERROR), (CalculationCancelled("the reason"), CANCELLED)):
            for saved in (True, False):
                def calculate(record):
                    record.result = 7
                    if saved:
                        record.save()
                    raise error

                for celery in (False, True):
                    with self.subTest(state=state, saved=saved, celery=celery):
                        row = self._run(calculate, celery=celery)
                        self.assertEqual((row.is_calculated, row.result), (state, 7))
                        self.assertIn("the reason", row.calculation_error_message)
                        ends = [past for past in row.history.all() if past.is_calculated == state]
                        self.assertEqual([(past.result, "the reason" in past.calculation_error_message) for past in ends], [(7, True)])

    # -- 8.187 ------------------------------------------------------------------------------
    def test_8_187_a_task_of_its_own_keeps_what_it_stored(self) -> None:
        """
        Scenario 8.187: the same for a ``calculate`` with ``@lex_shared_task``, which is a task of its own.
        Given: a calculation that saves a result and fails.
        When:  it runs on a worker.
        Then:  the record holds the result, ERROR and the reason.
        """
        row = AuditDecoratedFailingCalc.objects.create(name="Run")
        with mock.patch.object(Task, "apply_async", _on_a_worker), mock.patch.dict(os.environ, {"CELERY_ACTIVE": "true"}):
            row.is_calculated = RUNNING
            with self.assertRaises(Exception):
                row.save()
        row = AuditDecoratedFailingCalc.objects.get(pk=row.pk)
        self.assertEqual((row.is_calculated, row.result), (ERROR, 1))
        self.assertIn("failing on purpose", row.calculation_error_message)

    # -- 8.188 ------------------------------------------------------------------------------
    def test_8_188_somebody_elses_change_during_the_run_stays(self) -> None:
        """
        Scenario 8.188: somebody renames the record while it is calculated on a worker, and the run does not succeed.
        Given: a calculation during which the name is changed; it sets the result and fails, is cancelled, or is lost with
               its worker (Celery then runs no callback).
        When:  it is over.
        Then:  the record has the new name, the state and a reason.
        """
        def during(error):
            def calculate(record):
                AuditUndecoratedCalc.objects.filter(pk=record.pk).update(name="Theirs")
                record.result = 7
                raise error
            return calculate

        for error, state in ((ValueError("the reason"), ERROR), (CalculationCancelled("the reason"), CANCELLED)):
            with self.subTest(state):
                row = self._run(during(error))
                self.assertEqual((row.name, row.result, row.is_calculated), ("Theirs", 7, state))

        def lost(task, *args, **options):
            AuditUndecoratedCalc.objects.update(name="Theirs")
            raise ConnectionError("no broker")

        with self.subTest("the worker stored nothing"):
            row = self._run(during(None), send=lost)
            self.assertEqual((row.name, row.is_calculated), ("Theirs", ERROR))
            self.assertIn("no broker", row.calculation_error_message)

    # -- 8.189 ------------------------------------------------------------------------------
    def test_8_189_a_stopped_run_keeps_what_stop_wrote(self) -> None:
        """
        Scenario 8.189: Stop is pressed while the calculation runs on a worker, which has stored a result by then.
        Given: Stop has written CANCELLED and its reason; Celery tells the waiting process that the task was revoked.
        When:  that process ends the run.
        Then:  the record keeps the result, CANCELLED and the reason of Stop, and its history has no further entry.
        """
        def stopped(task, *args, **options):
            row = AuditUndecoratedCalc.objects.get()
            row.result, row.is_calculated, row.calculation_error_message = 7, CANCELLED, "stopped by Ada"
            row.save(skip_hooks=True)
            result = mock.Mock(id="task")
            result.get.side_effect = TaskRevokedError("revoked")
            return result

        row = self._run(lambda record: None, send=stopped)
        self.assertEqual((row.result, row.is_calculated, row.calculation_error_message), (7, CANCELLED, "stopped by Ada"))
        self.assertEqual([past.is_calculated for past in row.history.all()].count(CANCELLED), 1)

    # -- 8.190 ------------------------------------------------------------------------------
    def test_8_190_a_value_the_database_refuses_does_not_hide_the_end(self) -> None:
        """
        Scenario 8.190: a calculation sets a value its field cannot hold, and nobody waits for the run.
        Given: a name that is too long, or a word where a number belongs.
        When:  the run fails on the worker for that reason; it was started within ``FireAndForget``.
        Then:  the record is in ERROR with a reason, and keeps the value it had.
        """
        for field, value in (("name", "n" * 300), ("result", "not a number")):
            def calculate(record):
                setattr(record, field, value)

            with self.subTest(field):
                row = AuditUndecoratedCalc.objects.create(name="Run")
                with mock.patch.object(AuditUndecoratedCalc, "calculate", calculate), mock.patch.object(
                        Task, "apply_async", _on_a_worker), mock.patch.dict(os.environ, {"CELERY_ACTIVE": "true"}), FireAndForget():
                    row.is_calculated = RUNNING
                    row.save()
                row = AuditUndecoratedCalc.objects.get(pk=row.pk)
                self.assertEqual((row.is_calculated, row.name, row.result), (ERROR, "Run", 0))
                self.assertTrue(row.calculation_error_message)

    # -- 8.191 ------------------------------------------------------------------------------
    def test_8_191_whatever_cannot_be_stored_the_end_is(self) -> None:
        """
        Scenario 8.191: something fails while the end of a failed run is written.
        Given: a calculation that refers its record to a new one and is taken back with it, so the reference leads nowhere;
               or pages that cannot be told of the end.
        When:  the run fails on the worker; nobody waits for it, or somebody does.
        Then:  the record is in ERROR with the reason, and refers to nothing.
        """
        for case in ("a reference taken back", "nobody can be told"):
            for waited in (False, True):
                with self.subTest(case, waited=waited):
                    model = AuditReferringCalc if case == "a reference taken back" else AuditDecoratedFailingCalc
                    row = model.objects.create(name="Run")
                    with mock.patch.object(Task, "apply_async", _on_a_worker), mock.patch.dict(os.environ, {"CELERY_ACTIVE": "true"}), \
                            mock.patch("lex.lex_app.celery_tasks.update_calculation_status",
                                       side_effect=ConnectionError if case == "nobody can be told" else None):
                        row.is_calculated = RUNNING
                        if waited:
                            with self.assertRaises(Exception):
                                row.save()
                        else:
                            with FireAndForget():
                                row.save()
                    row = model.objects.get(pk=row.pk)
                    self.assertEqual((row.is_calculated, getattr(row, "child_id", None)), (ERROR, None))
                    self.assertIn("the reason" if model is AuditReferringCalc else "failing on purpose", row.calculation_error_message)

    # -- 8.192 ------------------------------------------------------------------------------
    def test_8_192_an_end_that_is_stored_stays(self) -> None:
        """
        Scenario 8.192: the process that waits loses its connection to the results.
        Given: by then the worker has stored SUCCESS with the result, or Stop has stored CANCELLED.
        When:  that process ends the run.
        Then:  the record keeps the state and the result, and gets no reason of a failure.
        """
        for state in (CalculationModel.SUCCESS, CANCELLED):
            def lost(task, *args, **options):
                AuditUndecoratedCalc.objects.filter(is_calculated=RUNNING).update(is_calculated=state, result=7)
                result = mock.Mock(id="task")
                result.get.side_effect = ConnectionError("no results")
                return result

            with self.subTest(state):
                row = self._run(lambda record: None, send=lost)
                self.assertEqual((row.is_calculated, row.result, row.calculation_error_message), (state, 7, ""))
